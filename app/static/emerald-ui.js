(function(){
  'use strict';
  const root=document.documentElement,body=document.body;
  const $=id=>document.getElementById(id);
  const theme=()=>root.dataset.uiMode||(root.dataset.theme==='dark'?'dark':'light');
  function applyTheme(mode){if(mode==='light'||mode==='dark')root.dataset.uiMode=mode;}
  window.addEventListener('storage',e=>{if(e.key==='acis-ui-mode'){if(e.newValue)applyTheme(e.newValue);else delete root.dataset.uiMode;}});
  document.querySelector('form[data-company-theme]')?.addEventListener('submit',()=>{try{localStorage.removeItem('acis-ui-mode');}catch(_){}});
  if(root.classList.contains('workspace-embedded')){
    if(location.pathname==='/settings-page'){try{const p=parent.document.documentElement;if(p.dataset.theme!==root.dataset.theme){p.dataset.theme=root.dataset.theme;parent.document.querySelectorAll('iframe.workspace-frame').forEach(f=>{try{f.contentDocument.documentElement.dataset.theme=root.dataset.theme;}catch(_){}});}}catch(_){}}
    document.addEventListener('keydown',e=>{
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
        try{if(parent.AcisUI?.search){e.preventDefault();parent.AcisUI.search();}}catch(_){}
      }
    });
    // Search links point to expandable details; open the record without mutating it.
    if(/^#doc-\d+$/.test(location.hash)){
      const detail=$(location.hash.slice(1));
      if(detail){detail.open=true;requestAnimationFrame(()=>detail.scrollIntoView({block:'center'}));}
    }
    return;
  }
  if(body.dataset.acisAuth!=='1')return;
  const sidebar=$('sidebar'),toggle=$('toggle'),dialog=$('global-search'),query=$('global-query'),results=$('global-results');
  const closeNav=()=>{body.classList.remove('navopen');toggle?.setAttribute('aria-expanded','false');};
  const openNav=()=>{body.classList.add('navopen');toggle?.setAttribute('aria-expanded','true');};
  toggle?.addEventListener('click',()=>body.classList.contains('navopen')?closeNav():openNav());
  $('nav-scrim')?.addEventListener('click',closeNav);
  sidebar?.querySelectorAll('a').forEach(a=>a.addEventListener('click',closeNav));
  function collapse(on){
    root.classList.toggle('sidebar-collapsed',on);
    $('sidebar-collapse')?.setAttribute('aria-label',on?'Tampilkan sidebar':'Ringkas sidebar');
    try{localStorage.setItem('acis-sidebar-collapsed',on?'1':'0');}catch(_){}
  }
  $('sidebar-collapse')?.addEventListener('click',()=>collapse(!root.classList.contains('sidebar-collapsed')));
  sidebar?.querySelectorAll('summary').forEach(el=>el.addEventListener('click',e=>{
    if(innerWidth>900&&root.classList.contains('sidebar-collapsed')){e.preventDefault();collapse(false);el.parentElement.open=true;}
  }));
  $('theme-toggle')?.addEventListener('click',()=>{
    const mode=theme()==='dark'?'light':'dark';applyTheme(mode);
    try{localStorage.setItem('acis-ui-mode',mode);}catch(_){}
    document.querySelectorAll('iframe.workspace-frame').forEach(f=>{try{f.contentDocument.documentElement.dataset.uiMode=mode;}catch(_){}});
  });
  document.querySelectorAll('[data-open-group]').forEach(btn=>btn.addEventListener('click',()=>{
    const name=btn.dataset.openGroup,group=[...sidebar.querySelectorAll('[data-group]')].find(g=>g.dataset.group===name);
    if(name&&group){openNav();group.open=true;group.scrollIntoView({block:'nearest'});}
    else openNav();
  }));
  function updateActive(url){
    const path=new URL(url,location.href).pathname;
    sidebar?.querySelectorAll('a[href]').forEach(a=>{
      const on=new URL(a.href).pathname===path&&!a.classList.contains('pro-locked');
      a.classList.toggle('active',on);if(on)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
    });
    sidebar?.querySelectorAll('.nav-group').forEach(g=>{
      const on=!!g.querySelector('a.active');g.classList.toggle('is-current',on);
      if(on)g.open=true;
    });
    document.querySelectorAll('.mobile-nav a,.mobile-nav button').forEach(el=>{
      const on=el.href?new URL(el.href).pathname===path:el.dataset.openGroup==='Laporan'&&(path.startsWith('/reports/')||path==='/subledger');
      el.classList.toggle('active',on);
      if(on)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');
    });
  }
  window.addEventListener('acis:workspace-change',e=>updateActive(e.detail.url));
  updateActive(window.AcisWorkspace?.activeUrl||location.href);
  const links=[...sidebar.querySelectorAll('a[href]')].filter(a=>!a.closest('.pro-locked')).map(a=>({
    label:a.textContent.trim().replace(/^[▦♙♧▣▥↙↗▤◉↶⇄⊞≡↔✓◎◐ⓘ★☷]+\s*/,''),description:a.closest('[data-group]')?.dataset.group||'Menu',url:a.getAttribute('href')
  }));
  const closeSearch=()=>{if(dialog?.open){if(typeof dialog.close==='function')dialog.close();else dialog.removeAttribute('open');}};
  let debounce,controller,generation=0;
  function appendGroup(title,list){
    if(!list.length)return;
    const heading=document.createElement('div');heading.className='search-section';heading.textContent=title;results.append(heading);
    list.forEach(item=>{
      const a=document.createElement('a');a.className='search-result';
      const url=new URL(item.url,location.href);if(url.origin!==location.origin)return;
      a.href=url.pathname+url.search+url.hash;
      const label=document.createElement('strong'),desc=document.createElement('small');label.textContent=item.label;desc.textContent=item.description||'';a.append(label,desc);
      a.addEventListener('click',closeSearch);results.append(a);
    });
  }
  function note(msg){const p=document.createElement('div');p.className='search-empty';p.textContent=msg;results.append(p);}
  function renderSearch(){
    clearTimeout(debounce);controller?.abort();const id=++generation;
    const q=query.value.trim(),match=q.toLocaleLowerCase('id-ID');
    results.replaceChildren();
    const matches=links.filter(l=>(l.label+' '+l.description).toLocaleLowerCase('id-ID').includes(match)).slice(0,q?12:8);
    appendGroup('Menu',matches);
    if(q.length<2){if(!matches.length)note('Tidak ada menu yang cocok.');return;}
    debounce=setTimeout(async()=>{
      controller=new AbortController();
      try{
        const r=await fetch('/ui/search?q='+encodeURIComponent(q),{credentials:'same-origin',signal:controller.signal,cache:'no-store'});
        if(!r.ok)throw Error('search');
        const data=await r.json();if(id!==generation)return;
        appendGroup('Transaksi',data.results||[]);
        if(!(data.results||[]).length&&!matches.length)note('Tidak ditemukan. Coba nomor transaksi lain.');
      }catch(e){if(id===generation&&e.name!=='AbortError')note('Pencarian transaksi belum tersedia. Coba kembali.');}
    },200);
  }
  function openSearch(){if(!dialog||dialog.open)return;closeNav();if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');query.value='';renderSearch();query.focus();}
  $('global-search-open')?.addEventListener('click',openSearch);
  $('global-search-close')?.addEventListener('click',closeSearch);
  query?.addEventListener('input',renderSearch);
  dialog?.addEventListener('close',()=>{controller?.abort();clearTimeout(debounce);++generation;});
  dialog?.addEventListener('click',e=>{if(e.target===dialog)closeSearch();});
  document.addEventListener('keydown',e=>{
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openSearch();}
    if(e.key==='Escape')closeNav();
    if(dialog?.open&&e.key==='ArrowDown'&&document.activeElement===query){e.preventDefault();results.querySelector('a')?.focus();}
    if(dialog?.open&&document.activeElement?.classList.contains('search-result')&&['ArrowDown','ArrowUp'].includes(e.key)){
      e.preventDefault();const options=[...results.querySelectorAll('a')],i=options.indexOf(document.activeElement);(options[i+(e.key==='ArrowDown'?1:-1)]||query).focus();
    }
  });
  // Keyboard shortcut also works while focused inside an open transaction iframe.
  window.AcisUI={
    search:openSearch,
    back(){
      if(dialog?.open){closeSearch();return true;}
      if(body.classList.contains('navopen')){closeNav();return true;}
      const profile=document.querySelector('.profile-menu[open]');if(profile){profile.open=false;return true;}
      return window.AcisWorkspace?.back()||false;
    }
  };
  $('mobile-back')?.addEventListener('click',()=>{if(!window.AcisUI.back())window.AcisWorkspace?.notice('Tidak ada menu sebelumnya.');});
  document.addEventListener('click',e=>{const profile=document.querySelector('.profile-menu[open]');if(profile&&!profile.contains(e.target))profile.open=false;});
})();
