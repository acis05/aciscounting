/* v3.0: Optional read-only price history in purchase forms. No transaction values are changed. */
(() => {
  'use strict';
  const asMinor=(N,v)=>N.scaled({value:String(v)});
  function priceDifference(N,display,last){
    const raw=N.toCanonical(display,'money');
    return raw===null||raw===''?null:asMinor(N,raw)-asMinor(N,last);
  }
  if(typeof module==='object'&&module.exports){module.exports={asMinor,priceDifference};return;}
  if(document.body.dataset.acisPriceIntelligence!=='1'||!window.AcisNumbers)return;
  const N=window.AcisNumbers, forms=[...document.querySelectorAll('.transaction-form')].filter(f=>/^\/documents\/purchase(?:\/\d+\/edit)?\/?$/.test(new URL(f.action,location.href).pathname));
  const states=new WeakMap();
  const minor=v=>asMinor(N,v);
  function dateOf(form){
    const input=form.querySelector('[name="date"]');
    return input?.closest('.date-entry')?.querySelector('input[type=date]')?.value || (input?.type==='date'?input.value:'');
  }
  function append(parent,tag,text,cls){
    const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;parent.append(el);return el;
  }
  function compare(state){
    state.delta.textContent='';
    if(!state.result?.latest_gross)return;
    const difference=priceDifference(N,state.price.value,state.result.latest_gross);
    if(difference===null)return;
    state.delta.textContent=difference===0n?'Harga satuan sama dengan pembelian terakhir.':
      (difference>0n?'Lebih mahal ':'Lebih murah ')+N.money(difference>0n?difference:-difference)+' per unit dibanding harga kotor terakhir.';
    state.delta.className='price-delta '+(difference>0n?'analysis-warn':difference<0n?'analysis-good':'muted');
  }
  function reset(state){
    state.token++;state.result=null;state.panel.hidden=true;state.panel.replaceChildren();
    state.button.textContent='Cek riwayat harga';state.button.disabled=false;state.button.setAttribute('aria-expanded','false');
  }
  async function load(state,form){
    const item=state.item.value,end=dateOf(form);
    if(!item||!end){state.panel.hidden=false;state.panel.replaceChildren();append(state.panel,'p','Pilih barang dan tanggal faktur yang valid terlebih dahulu.','muted');return;}
    const token=++state.token;
    state.button.disabled=true;state.button.textContent='Memuat…';state.button.setAttribute('aria-expanded','true');
    state.panel.hidden=false;state.panel.replaceChildren();append(state.panel,'p','Mengambil riwayat harga…','muted');
    const exclude=new URL(form.action,location.href).pathname.match(/\/purchase\/(\d+)\/edit/);
    const params=new URLSearchParams({item_id:item,end,exclude_id:exclude?exclude[1]:'0'});
    try{
      const response=await fetch('/analytics/price_quote?'+params,{headers:{Accept:'application/json'},credentials:'same-origin',cache:'no-store'});
      if(!response.ok)throw Error();
      const data=await response.json();
      if(token!==state.token||!state.panel.isConnected)return;
      state.result=data;state.panel.replaceChildren();
      append(state.panel,'strong','Riwayat 365 hari terakhir');
      if(exclude)append(state.panel,'small','Faktur yang sedang diedit tidak dihitung dalam ringkasan ini.','muted');
      if(data.count){
        append(state.panel,'p','Harga satuan kotor terakhir: '+N.money(minor(data.latest_gross)),'price-history-main');
        append(state.panel,'small',data.latest_supplier+' · '+data.latest_date,'muted');
        append(state.panel,'p','Terendah kotor: '+N.money(minor(data.low_gross)));
        append(state.panel,'p','Terakhir bersih: '+N.money(minor(data.latest_net))+' (setelah diskon, sebelum PPN)');
        state.delta=append(state.panel,'p','','price-delta');compare(state);
        const list=append(state.panel,'div','','price-supplier-list');
        for(const sup of data.suppliers){
          const line=append(list,'div','');
          append(line,'small',sup.supplier+' · '+sup.date);
          append(line,'strong',N.money(minor(sup.gross)));
        }
        if(data.skipped)append(state.panel,'small',data.skipped+' faktur tidak dapat dihitung.','analysis-warn');
      }else{
        append(state.panel,'p','Belum ada faktur pembelian yang dapat dibandingkan.','muted');
        if(data.skipped)append(state.panel,'small',data.skipped+' faktur tidak dapat dihitung.','analysis-warn');
      }
      const link=document.createElement('a');link.textContent='Lihat perbandingan lengkap →';
      link.href='/reports/price_intelligence?'+new URLSearchParams({item_id:item,start:data.start,end:data.end});state.panel.append(link);
    }catch(_){
      if(token!==state.token)return;
      state.panel.replaceChildren();append(state.panel,'p','Riwayat belum dapat dimuat. Cek koneksi atau hak akses, lalu coba kembali.','analysis-warn');
    }finally{
      if(token===state.token){state.button.disabled=false;state.button.textContent='Tutup riwayat harga';}
    }
  }
  function wire(form){
    const body=form.querySelector('.line-body');if(!body)return;
    function scan(){
      for(const tr of body.rows){
        if(states.has(tr))continue;
        const price=tr.querySelector('[name="price[]"]'),item=tr.querySelector('[name="item_id[]"]');
        if(!price||!item)continue;
        const td=price.closest('td'),button=append(td,'button','Cek riwayat harga','ghost price-history-toggle');
        button.type='button';button.setAttribute('aria-expanded','false');
        const panel=append(td,'div','','price-history-panel');panel.hidden=true;panel.setAttribute('aria-live','polite');
        const state={price,item,button,panel,token:0,result:null};states.set(tr,state);
        button.addEventListener('click',()=>{if(!panel.hidden){reset(state);return;}load(state,form);});
        item.addEventListener('change',()=>reset(state));
        price.addEventListener('input',()=>{if(state.result?.count)compare(state);});
      }
    }
    scan();new MutationObserver(scan).observe(body,{childList:true});
    form.addEventListener('input',e=>{if(e.target.name==='date')for(const tr of body.rows){const st=states.get(tr);if(st)reset(st);}});
    form.addEventListener('change',e=>{if(e.target.name==='date'||(e.target.type==='date'&&e.target.closest('.date-entry')?.querySelector('[name="date"]')))for(const tr of body.rows){const st=states.get(tr);if(st)reset(st);}});
  }
  forms.forEach(wire);
})();
