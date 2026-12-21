/* v2.9: same-origin workspace tabs. Unsaved forms live in their own iframe DOM;
 * no sensitive form values are written to localStorage/sessionStorage.
 */
(() => {
  'use strict';
  const MAX_TABS=12;
  function eligible(value,base,origin){
    try{
      const u=new URL(value,base);
      if(u.origin!==origin || (u.searchParams.has('format')&&u.searchParams.get('format')!=='html'))return null;
      const path=u.pathname;
      if(path==='/' || /^\/(documents\/[a-z_]+|masters\/[a-z_]+(?:\/\d+)?|reports\/[a-z_]+|transactions|subledger|access|audit-trail|print-design|settings-page|settings\/(cutoff|plan|upgrade))\/?$/.test(path)){
        return u;
      }
    }catch(_){}
    return null;
  }
  function cleanUrl(u){return u.pathname+u.search+u.hash;}
  if(typeof module==='object' && module.exports){module.exports={eligible,cleanUrl,MAX_TABS};return;}

  const search=document.getElementById('party-filter');
  if(search){
    const groups=[...document.querySelectorAll('.party-group')],empty=document.getElementById('party-filter-empty');
    const filter=()=>{
      const q=search.value.trim().toLocaleLowerCase('id-ID');let matches=0;
      groups.forEach(g=>{g.hidden=!g.dataset.partySearch.toLocaleLowerCase('id-ID').includes(q);if(!g.hidden)matches++;});
      if(empty)empty.hidden=!groups.length||matches>0;
    };
    search.addEventListener('input',filter);
  }
  if(document.body.dataset.acisAuth!=='1')return;
  const origin=location.origin,base=location.href;
  let frame=null;
  try{if(window.frameElement?.dataset.acisWorkspace==='1')frame=window.frameElement;}catch(_){}
  const isLink=e=>!e.defaultPrevented&&e.button===0&&!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey;
  function linkURL(e){
    if(!isLink(e))return null;
    const a=e.target.closest?.('a[href]');
    if(!a||a.hasAttribute('data-billing-refresh')||a.hasAttribute('download')||(a.target&&a.target!=='_self'))return null;
    const href=a.getAttribute('href');
    if(!href||href.startsWith('#'))return null;
    return eligible(a.href,location.href,origin);
  }
  if(frame){
    const parentAPI=()=>{try{return window.parent.AcisWorkspace;}catch(_){return null;}};
    const dirty=new Set(),pending=new Set(),completed=new WeakSet();
    let leaving=false;
    const sync=()=>{const forms=[...dirty];const ref=forms[forms.length-1]?.querySelector('[name=number]')?.value?.trim()||'';parentAPI()?.setState(frame,dirty.size>0,pending.size>0,ref.slice(0,45));};
    window.AcisWorkspaceChild={allowLeave(){leaving=true;}};
    function mark(form){if(form?.matches('.transaction-form')&&!completed.has(form)){dirty.add(form);sync();}}
    document.addEventListener('input',e=>{if(e.target.name)mark(e.target.closest('form'));});
    document.addEventListener('change',e=>{if(e.target.name||e.target.type==='date')mark(e.target.closest('form'));});
    document.addEventListener('click',e=>{
      if(e.target.closest?.('.add-line,.remove-line,.counter-add,.counter-remove'))mark(e.target.closest('form'));
      const u=linkURL(e),api=parentAPI();
      if(u&&api){e.preventDefault();api.open(cleanUrl(u));}
    });
    window.addEventListener('beforeunload',e=>{
      if(!leaving&&(dirty.size||pending.size)){e.preventDefault();e.returnValue='';}
    });
    function status(form,message,kind){
      let el=form.querySelector('.workspace-form-status');
      if(!el){el=document.createElement('p');el.className='workspace-form-status';el.setAttribute('role','status');form.prepend(el);}
      el.className='workspace-form-status '+(kind||'');
      el.textContent=message;
      if(kind==='error')el.scrollIntoView({block:'nearest'});
    }
    // Submit through the normal existing server endpoint. Validation errors stay
    // in this frame so the original data and dynamic rows are not discarded.
    document.addEventListener('submit',async e=>{
      const form=e.target;
      if(e.defaultPrevented||!(form instanceof HTMLFormElement))return;
      if(!form.matches('.transaction-form')||form.method.toLowerCase()!=='post'){
        if((dirty.size||pending.size)&&!confirm('Ada isian transaksi belum selesai di tab ini. Lanjutkan dan muat ulang tab?'))e.preventDefault();
        else leaving=true;
        return;
      }
      e.preventDefault();
      if(pending.has(form)||completed.has(form))return;
      const target=new URL(form.action,location.href);
      if(target.origin!==origin)return;
      dirty.add(form);pending.add(form);sync();
      const controls=[...form.querySelectorAll('button,input,select,textarea')];
      const old=controls.map(b=>b.disabled);
      status(form,'Menyimpan transaksi…');
      try{
        // new FormData runs v2.8 numeric canonicalization; the server receives
        // the same names/values as a standard form POST, including repeated rows.
        const data=new FormData(form);
        controls.forEach(b=>b.disabled=true);
        const response=await fetch(target.href,{method:'POST',body:new URLSearchParams(data),credentials:'same-origin',headers:{Accept:'application/json'},cache:'no-store'});
        const next=eligible(response.url,location.href,origin);
        if(!response.ok||!response.redirected||!next){
          let message='Transaksi belum dapat disimpan. Periksa kembali isian.';
          try{const parsed=await response.json();if(typeof parsed.detail==='string')message=parsed.detail;else if(Array.isArray(parsed.detail))message=parsed.detail.map(v=>v.msg).join('; ');}catch(_){}
          if(response.status===401||new URL(response.url,location.href).pathname==='/login')message='Sesi login berakhir. Buka halaman login kembali sebelum menyimpan.';
          if(response.status>=500)message='Server mengalami masalah. Periksa daftar transaksi sebelum mencoba menyimpan ulang.';
          status(form,message,'error');return;
        }
        dirty.delete(form);completed.add(form);status(form,'Transaksi berhasil disimpan dan tercatat.','ok');
        parentAPI()?.notice('Transaksi berhasil disimpan.');
        if(!dirty.size&&pending.size===1){
          leaving=true;
          pending.delete(form);sync();
          // GET redirect was already followed by fetch. The next GET refreshes the
          // panel, and the parent notice preserves confirmation after the flash.
          location.replace(response.url);
        }else{
          status(form,'Tersimpan. Selesaikan form lain di tab ini atau buka tab baru untuk transaksi berikutnya.','ok');
        }
      }catch(_){
        status(form,'Koneksi terputus atau respons tidak diterima. Periksa daftar transaksi sebelum mencoba kembali agar tidak mencatat dua kali.','error');
      }finally{
        pending.delete(form);sync();
        if(!completed.has(form))controls.forEach((b,i)=>b.disabled=old[i]);
      }
    });
    sync();
    return;
  }

  // The outer page provides the existing sidebar/header; each open menu has an
  // independent real same-origin browsing context. Switching never reloads it.
  const initial=eligible(location.href,base,origin),main=document.querySelector('.app>main');
  if(!initial||!main)return;
  const originalTitle=main.querySelector('h1')?.textContent||'Aciscounting';
  const oldStatus=main.querySelector('[role=status]')?.textContent||'';
  const bar=document.createElement('div');bar.className='workspace-tabs';
  const tablist=document.createElement('div');tablist.className='workspace-tablist';tablist.setAttribute('role','tablist');tablist.setAttribute('aria-label','Tab kerja');
  const add=document.createElement('button');add.type='button';add.className='workspace-new';add.textContent='+ Tab baru';add.title='Buka tab lain untuk menu yang aktif';
  bar.append(tablist,add);
  const message=document.createElement('div');message.className='workspace-message';message.setAttribute('role','status');message.hidden=true;
  const area=document.createElement('div');area.className='workspace-frame-area';
  main.replaceChildren(bar,message,area);main.classList.add('workspace-main');document.body.classList.add('workspace-shell');
  let active=null,nextId=0,noticeTimer;const tabs=[],visits=[];
  const byFrame=frame=>tabs.find(t=>t.frame===frame);
  const current=()=>tabs.find(t=>t.id===active);

  function notice(text){
    clearTimeout(noticeTimer);message.textContent=text;message.hidden=false;
    noticeTimer=setTimeout(()=>{message.hidden=true;},5000);
  }
  function refresh(t){
    t.label.textContent=t.title+(t.ref?' · '+t.ref:'');
    t.dot.hidden=!t.dirty&&!t.saving;
    t.dot.textContent=t.saving?'◌':'●';
    t.select.title=t.label.textContent+(t.saving?' · sedang menyimpan':t.dirty?' · belum disimpan':'');
    t.select.setAttribute('aria-label',t.select.title);
    t.close.disabled=t.saving;
  }
  function activate(t,push=true,remember=true){
    if(!t)return;
    if(remember && active!==null && active!==t.id){visits.push(active);if(visits.length>100)visits.shift();}
    active=t.id;
    for(const each of tabs){
      const on=each.id===active;each.frame.hidden=!on;each.item.classList.toggle('active',on);
      each.select.setAttribute('aria-selected',String(on));each.select.tabIndex=on?0:-1;
    }
    window.dispatchEvent(new CustomEvent("acis:workspace-change",{detail:{url:t.url}}));
    t.item.scrollIntoView({block:'nearest',inline:'nearest'});
    if(push){
      try{history.pushState({acisTab:t.id},'',t.url);}catch(_){}
    }
  }
  function close(t){
    if(t.saving){notice('Tunggu hingga penyimpanan selesai.');return;}
    if(t.dirty&&!confirm('Tutup tab '+t.title+'? Isian yang belum disimpan akan hilang.'))return;
    try{t.frame.contentWindow.AcisWorkspaceChild?.allowLeave();}catch(_){}
    const i=tabs.indexOf(t),was=t.id===active;
    t.frame.remove();t.item.remove();tabs.splice(i,1);
    if(!tabs.length){const home=document.querySelector('.sidebar a[href="/"]');open(home?'/':new URL(t.url,location.href).pathname,true);return;}
    if(was)activate(tabs[Math.max(0,i-1)]);
  }
  function open(value,force=false,first=false,title=''){
    const u=eligible(value,location.href,origin);if(!u)return;
    const url=cleanUrl(u);
    if(!force){
      const old=tabs.find(t=>t.url===url);
      if(old){if(old.id!==active)activate(old);return;}
    }
    if(tabs.length>=MAX_TABS){notice('Maksimal '+MAX_TABS+' tab. Tutup tab yang tidak diperlukan.');return;}
    const t={id:++nextId,key:url,url,title:title||u.pathname.split('/').pop().replace(/_/g,' ')||'Dashboard',dirty:false,saving:false,ref:''};
    const item=document.createElement('div');item.className='workspace-tab';
    const select=document.createElement('button');select.type='button';select.className='workspace-select';select.setAttribute('role','tab');select.id='work-tab-'+t.id;
    const dot=document.createElement('span');dot.className='workspace-dot';dot.hidden=true;dot.setAttribute('aria-hidden','true');
    const label=document.createElement('span');label.className='workspace-label';
    const x=document.createElement('button');x.type='button';x.className='workspace-close';x.textContent='×';x.setAttribute('aria-label','Tutup tab');
    select.append(dot,label);item.append(select,x);tablist.append(item);
    const f=document.createElement('iframe');f.className='workspace-frame';f.dataset.acisWorkspace='1';f.title=t.title;
    f.id='work-panel-'+t.id;f.setAttribute('role','tabpanel');f.setAttribute('aria-labelledby',select.id);select.setAttribute('aria-controls',f.id);
    Object.assign(t,{item,select,dot,label,close:x,frame:f});tabs.push(t);
    select.addEventListener('click',()=>{if(active!==t.id)activate(t);});
    x.addEventListener('click',()=>close(t));
    select.addEventListener('keydown',e=>{
      if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;
      e.preventDefault();const i=tabs.indexOf(t);const next=tabs[(i+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length];activate(next);next.select.focus();
    });
    f.addEventListener('load',()=>{
      try{
        const loc=f.contentWindow.location;
        if(loc.pathname==='/login'){location.assign('/login');return;}
        const actual=eligible(loc.href,location.href,origin);
        if(actual)t.url=cleanUrl(actual);
        t.title=f.contentDocument.querySelector('main h1')?.textContent||t.title;
        f.title=t.title;
        // Fresh real document = fresh input state; its child script will mark edits.
        if(!f.contentWindow.AcisWorkspaceChild){t.dirty=false;t.saving=false;t.ref='';}refresh(t);
        if(active===t.id){history.replaceState({acisTab:t.id},'',t.url);window.dispatchEvent(new CustomEvent("acis:workspace-change",{detail:{url:t.url}}));}
      }catch(_){}
    });
    f.src=u.href;area.append(f);refresh(t);activate(t,!first);
    if(first)history.replaceState({acisTab:t.id},'',t.url);
  }
  window.AcisWorkspace={
    open:(value,force=false)=>open(value,force),
    setState:(frame,dirty,saving,ref='')=>{const t=byFrame(frame);if(t){t.dirty=dirty;t.saving=saving;t.ref=ref;refresh(t);}},
    notice,
    get activeUrl(){return current()?.url||location.pathname;},
    hasUnsaved:()=>tabs.some(t=>t.dirty||t.saving),
    isSaving:()=>tabs.some(t=>t.saving),
    back(){
      while(visits.length){
        const previousId=visits.pop();const previous=tabs.find(t=>t.id===previousId);
        if(previous&&previous.id!==active){activate(previous,true,false);return true;}
      }
      if(new URL(current()?.url||location.href,location.href).pathname!=='/'&&document.querySelector('.sidebar a[href="/"]')){
        if(tabs.length>=MAX_TABS&&!tabs.some(t=>new URL(t.url,location.href).pathname==='/'))return false;
        const home=tabs.find(t=>new URL(t.url,location.href).pathname==='/');
        if(home)activate(home,true,false);else{open('/');visits.pop();}
        return true;
      }
      return false;
    }
  };
  document.addEventListener('click',e=>{const u=linkURL(e);if(u){e.preventDefault();open(cleanUrl(u));}});
  document.addEventListener('submit',e=>{if(e.target.action&&new URL(e.target.action,location.href).pathname==='/logout'&&tabs.some(t=>t.saving||t.dirty)){if(tabs.some(t=>t.saving)||!confirm('Ada transaksi belum disimpan. Tetap keluar?'))e.preventDefault();}});
  add.addEventListener('click',()=>{
    const t=current();if(!t)return;
    const u=new URL(t.url,location.href);
    if(/^\/documents\//.test(u.pathname))open(u.pathname,true);
    else open(t.url,true);
  });
  window.addEventListener('popstate',e=>{
    const t=tabs.find(x=>x.id===e.state?.acisTab);
    if(t){if(visits[visits.length-1]===t.id)visits.pop();activate(t,false,false);}
    else if(current())history.replaceState({acisTab:current().id},'',current().url);
  });
  window.addEventListener('beforeunload',e=>{
    if(tabs.some(t=>t.dirty||t.saving)){e.preventDefault();e.returnValue='';}
  });
  open(cleanUrl(initial),true,true,originalTitle);
  if(oldStatus.trim())notice(oldStatus.trim());
})();
