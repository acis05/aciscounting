/* v2.8: searchable forms, multi-warehouse invoices and localized numeric entry. */
(() => {
  'use strict';
  const num = v => Number(v) || 0;
  const N = window.AcisNumbers;
  // Static amount fields must be enhanced before any totals are calculated.
  document.querySelectorAll('input[type=number][name]').forEach(N.enhance);
  const money=N.money;
  const min=(a,b)=>a<b?a:b,max=(a,b)=>a>b?a:b;

  // Native date picker plus free typing. Server stores canonical ISO dates.
  function dateISO(value) {
    const t = value.trim();
    let m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(t), y, mo, d;
    if (m) [, y, mo, d] = m;
    else {
      m = /^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$/.exec(t);
      if (!m) return '';
      [, d, mo, y] = m;
    }
    const test = new Date(0);
    test.setUTCFullYear(+y, +mo - 1, +d);
    if (+y < 1 || test.getUTCFullYear() !== +y || test.getUTCMonth() !== +mo - 1 || test.getUTCDate() !== +d) return '';
    return y.padStart(4,'0') + '-' + mo.padStart(2,'0') + '-' + d.padStart(2,'0');
  }
  const prettyDate = iso => iso ? iso.split('-').reverse().join('/') : '';
  document.querySelectorAll('input[type=date][name]').forEach(picker => {
    const input = document.createElement('input');
    input.type = 'text'; input.name = picker.name; input.required = picker.required;
    input.value = prettyDate(picker.value); input.placeholder = 'DD/MM/YYYY';
    input.autocomplete = 'off'; input.setAttribute('aria-label', picker.closest('label')?.childNodes[0]?.textContent?.trim() || 'Tanggal (DD/MM/YYYY)');
    const wrap = document.createElement('span'); wrap.className = 'date-entry';
    picker.before(wrap); wrap.append(input, picker); picker.removeAttribute('name'); picker.required = false;
    picker.setAttribute('aria-label','Pilih tanggal dari kalender'); picker.title = 'Pilih tanggal';
    function sync() {
      const val = input.value.trim(), iso = dateISO(val);
      input.setCustomValidity((val && !iso) ? 'Tanggal tidak valid. Gunakan DD/MM/YYYY atau YYYY-MM-DD.' :
        iso && ((picker.min && iso < picker.min) || (picker.max && iso > picker.max)) ? 'Tanggal di luar batas yang diizinkan.' : '');
      picker.value = iso;
    }
    input.addEventListener('input',sync);
    input.addEventListener('blur',() => {sync(); if (picker.value) input.value = prettyDate(picker.value);});
    picker.addEventListener('change',() => {input.value = prettyDate(picker.value); sync();});
    sync();
  });

  // Search dropdown choices without changing the selected value or the submitted field.
  const searchFields = new Set(['party_id','warehouse_id','line_warehouse_id[]','item_id[]','single_item_id','item_id','supplier_id','to_warehouse','opening_warehouse','account[]','line_party_id[]','control_account','cash_bank_account','counter_account[]','bank','invoice_id','source_id','salesman_id','account_id','adjustment_account','inventory_account','cogs_account','income_account','expense_account','unit']);
  function refreshSearch(select) {
    const query = (select._searchInput?.value || '').toLocaleLowerCase('id-ID').trim();
    for (const opt of select.options) {
      const excluded = opt.dataset.excluded === '1';
      const match = !query || opt.textContent.toLocaleLowerCase('id-ID').includes(query);
      opt.hidden = excluded || (!match && !opt.selected && opt.value !== '');
      opt.disabled = excluded;
    }
  }
  function searchable(select) {
    if (!searchFields.has(select.name) || select._searchInput) return;
    const wrap = document.createElement('span'); wrap.className = 'select-search';
    const input = document.createElement('input'); input.type = 'search'; input.placeholder = 'Cari pilihan…';
    input.className = 'choice-search'; input.autocomplete = 'off'; input.setAttribute('aria-label','Cari pilihan ' + select.name.replace('[]',''));
    select.before(wrap); wrap.append(input,select); select._searchInput = input;
    input.addEventListener('input',() => refreshSearch(select));
    input.addEventListener('keydown',e => {if (e.key === 'Enter') {e.preventDefault(); select.focus();}});
    select.addEventListener('change',() => {input.value=''; refreshSearch(select);});
    refreshSearch(select);
  }

  // List search matches actual data cells, not the text of nested draft edit forms.
  if (/^\/(masters\/|documents\/|transactions|reports\/|subledger|audit-trail|access)/.test(location.pathname)) {
    document.querySelectorAll('main table:not(.item-table):not(.party-ledger)').forEach(table => {
      if (table.closest('form, .analysis-detail') || table.parentElement.closest('table')) return;
      const rows = [...table.rows].filter(r => r.cells.length > 1 && r.cells[0].tagName === 'TD');
      const texts = rows.map(row => [...row.cells].filter(c => !c.querySelector('form,details,button,.detail-link')).map(c => c.textContent).join(' ').toLocaleLowerCase('id-ID'));
      const wrap = document.createElement('div'); wrap.className='table-search';
      const input = document.createElement('input'); input.type='search'; input.placeholder='Cari kode, nomor, nama atau data…'; input.setAttribute('aria-label','Cari data pada tabel');
      const count = document.createElement('small'); count.className='muted'; count.setAttribute('aria-live','polite');
      wrap.append(input,count);
      const scroll = table.parentElement.classList.contains('scroll') ? table.parentElement : table;
      scroll.before(wrap);
      function run() {
        const q=input.value.trim().toLocaleLowerCase('id-ID');
        let found=0;
        rows.forEach((r,i)=>{r.hidden=!texts[i].includes(q);if(!r.hidden)found++;});
        count.textContent=q ? found+' dari '+rows.length+' data' : rows.length+' data';
      }
      input.addEventListener('input',run);run();
    });
  }

  const el = document.getElementById('form-options');
  const opts = el ? JSON.parse(el.textContent) : null;
  const makeOption = (value, label) => new Option(label, value);
  function select(name, items, key, selected, placeholder='Pilih…', emptyValue='') {
    const x = document.createElement('select'); x.name=name;
    x.add(makeOption(emptyValue,placeholder));
    items.forEach(item=>x.add(makeOption(item[key],item.name)));
    x.value=String(selected ?? emptyValue);
    if (x.selectedIndex<0) x.value=emptyValue;
    return x;
  }
  function number(name, value, min='0', step='0.01') {
    const input=document.createElement('input');
    input.type='number';input.name=name;input.min=min;input.step=step;input.value=value ?? 0;
    return input;
  }
  function appendCell(row, node) {
    const td=row.insertCell();td.append(node);if(node.tagName==='INPUT'&&node.type==='number')N.enhance(node);return td;
  }
  function kindOf(form) {return new URL(form.action,location.href).pathname.split('/')[2];}
  function updateParty(row, saved) {
    const account=row.querySelector('[name="account[]"]'), party=row.querySelector('[name="line_party_id[]"]');
    const typ=opts.accounts.find(a=>a.code===account.value)?.type;
    const current=saved ?? party.value;
    party.replaceChildren(makeOption('0','— Tidak ada —'));
    const source=typ==='receivable'?opts.customers:typ==='payable'?opts.suppliers:[];
    source.forEach(p=>party.add(makeOption(p.id,p.name)));
    party.value=String(current || 0);
    if(party.selectedIndex<0)party.value='0';
    party.setCustomValidity(source.length && party.value==='0' ? 'Pilih pelanggan/pemasok.' : '');
    refreshSearch(party);
  }
  function addLine(form, data={}) {
    const body=form.querySelector('.line-body'); if(!body || !opts)return;
    const tr=body.insertRow(), journal=kindOf(form)==='journal';
    if(journal) {
      const a=select('account[]',opts.accounts,'code',data.account);
      const party=select('line_party_id[]',[],'id',0,'— Tidak ada —','0');
      appendCell(tr,a);appendCell(tr,party);
      const dr=number('debit[]',data.debit),cr=number('credit[]',data.credit);
      appendCell(tr,dr);appendCell(tr,cr);
      updateParty(tr,data.party_id);
      a.addEventListener('change',()=>updateParty(tr,0));
      party.addEventListener('change',()=>updateParty(tr,party.value));
      for(const input of [dr,cr]) input.addEventListener('input',()=>{
        const both=N.readNumber(dr)>0&&N.readNumber(cr)>0;
        N.setExtraValidity(dr,both?'Isi debit atau kredit saja.':'');N.setExtraValidity(cr,both?'Isi debit atau kredit saja.':'');
      });
    } else {
      const item=select('item_id[]',opts.items,'id',data.item_id);item.required=true;
      const wh=select('line_warehouse_id[]',opts.warehouses,'id',data.warehouse_id || 0,'Gunakan gudang default','0');
      const qty=number('qty[]',data.qty??1,'0.0001','0.0001');qty.required=true;
      const price=number('price[]',data.price);price.required=true;
      const discount=number('discount[]',data.discount);
      const tax=select('tax_rate[]',[{id:11,name:'11%'},{id:12,name:'12%'}],'id',data.tax_rate??0,'0%','0');
      // Old payload stores PPN as decimal string, e.g. "11.00".
      tax.value=String(num(data.tax_rate));
      [item,wh,qty,price,discount,tax].forEach(node=>appendCell(tr,node));
      const total=tr.insertCell();total.className='line-total';total.textContent=money(0n);
      item.addEventListener('change',()=>{
        const info=opts.items.find(x=>String(x.id)===item.value);
        if(info && kindOf(form)==='sale')N.setValue(price,info.sale_price||0);
        calc(form);
      });
    }
    const remove=document.createElement('button');remove.type='button';remove.className='ghost remove-line';remove.textContent='×';remove.setAttribute('aria-label','Hapus baris');
    appendCell(tr,remove);tr.querySelectorAll('select').forEach(searchable);
    calc(form);
  }
  function calc(form) {
    if(kindOf(form)==='journal'){
      let dr=0n,cr=0n;
      form.querySelectorAll('.line-body tr').forEach(tr=>{dr+=N.scaled(tr.querySelector('[name="debit[]"]'));cr+=N.scaled(tr.querySelector('[name="credit[]"]'));});
      const total=form.querySelector('.journal-total');
      if(total)total.textContent='Debit: '+money(dr)+' · Kredit: '+money(cr)+' · Selisih: '+money(dr-cr);
      return;
    }
    const rows=[...form.querySelectorAll('.line-body tr')].map(row=>{
      const v=(name,places=2)=>N.scaled(row.querySelector('[name="'+name+'[]"]'),places);
      const base=N.roundDiv(v('qty',4)*v('price'),10000n)-v('discount');
      return {row,base:max(0n,base),rate:v('tax_rate',0)};
    });
    const eligible=rows.reduce((n,r)=>n+r.base,0n),disc=N.scaled(form.querySelector('[name=invoice_discount]'));
    let remaining=min(eligible,max(0n,disc)),total=0n;
    rows.forEach((r,i)=>{
      const allocated=i===rows.length-1?remaining:min(remaining,eligible?N.roundDiv(max(0n,disc)*r.base,eligible):0n);
      remaining-=allocated;
      const net=max(0n,r.base-allocated),value=net+N.roundDiv(net*r.rate,100n);
      total+=value; r.row.querySelector('.line-total').textContent=money(value);
    });
    const grand=form.querySelector('.grand-total');if(grand)grand.textContent=money(total);
  }
  document.querySelectorAll('.transaction-form').forEach(form=>{
    const body=form.querySelector('.line-body');if(!body || !opts)return;
    let saved=[];try{saved=JSON.parse(body.dataset.lines||'[]');}catch(e){}
    if(kindOf(form)==='journal'){
      const span=document.createElement('p');span.className='journal-total';
      form.querySelector('.add-line').after(span);
    }
    (saved.length?saved:kindOf(form)==='journal'?[{},{}]:[{}]).forEach(d=>addLine(form,d));
    form.querySelector('.add-line')?.addEventListener('click',()=>addLine(form));
    form.addEventListener('input',()=>calc(form));
    form.addEventListener('change',()=>calc(form));
    form.addEventListener('click',e=>{
      if(e.target.closest('.remove-line')&&body.rows.length>1){e.target.closest('tr').remove();calc(form);}
    });
    form.addEventListener('submit',e=>{
      if(kindOf(form)==='journal')return;
      const defaultWh=form.querySelector('[name=warehouse_id]')?.value;
      for(const row of body.rows){
        const item=opts.items.find(x=>String(x.id)===row.querySelector('[name="item_id[]"]').value);
        if(item?.type==='goods' && !num(row.querySelector('[name="line_warehouse_id[]"]').value) && !num(defaultWh)){
          e.preventDefault();alert('Pilih gudang untuk '+item.name+'.');return;
        }
      }
    });
  });

  document.querySelectorAll('.counter-accounts').forEach(box=>{
    const lines=box.querySelector('.counter-lines'), template=lines.querySelector('.counter-row')?.cloneNode(true);
    const update=()=>{
      const total=lines.querySelectorAll('[name="counter_amount[]"]');
      const sum=[...total].reduce((n,x)=>n+N.scaled(x),0n);
      box.querySelector('.counter-total').textContent=money(sum);
      const main=box.closest('form')?.querySelector('[name=amount]');
      if(main){main.readOnly=true;N.setValue(main,N.scaledString(sum));}
    };
    box.querySelector('.counter-add')?.addEventListener('click',()=>{
      if(!template || lines.children.length>=100)return;
      const copy=template.cloneNode(true);copy.querySelector('[name="counter_amount[]"]').value='';
      lines.append(copy);copy.querySelectorAll('input[name]').forEach(N.enhance);copy.querySelectorAll('select').forEach(searchable);update();
    });
    lines.addEventListener('click',e=>{
      if(e.target.closest('.counter-remove')&&lines.querySelectorAll('.counter-row').length>1){e.target.closest('.counter-row').remove();update();}
    });
    lines.addEventListener('input',update);lines.addEventListener('change',update);
    box.closest('form')?.addEventListener('submit',update);update();
  });

  document.querySelectorAll('.outstanding-invoice').forEach(select=>{
    const form=select.closest('form'),party=form.querySelector('[name=party_id]'),amount=form.querySelector('[name=amount]'),control=form.querySelector('[name=control_account]');
    const filter=()=>{
      [...select.options].forEach(o=>{if(o.value)o.dataset.excluded=party?.value && o.dataset.party===party.value?'0':'1';});
      if(select.selectedOptions[0]?.dataset.excluded==='1')select.value='';
      refreshSearch(select);
    };
    const sync=(setAmount)=>{
      const opt=select.selectedOptions[0];
      if(!opt?.value)return;
      if(setAmount&&amount)N.setValue(amount,opt.dataset.remaining);
      if(control&&opt.dataset.control){control.value=opt.dataset.control;refreshSearch(control);}
    };
    party?.addEventListener('change',()=>{filter();if(amount)N.setValue(amount,'');});
    select.addEventListener('change',()=>sync(true));filter();sync(false);
  });
  document.querySelectorAll('select').forEach(searchable);
})();

// v2.5: View is required before any write/post permission.
document.querySelectorAll('[data-permission-row]').forEach(row=>{
  const view=row.querySelector('[data-action="view"]');
  if(!view || view.dataset.locked==='1')return;
  const others=[...row.querySelectorAll('input[data-action]:not([data-action="view"])')];
  function update(){
    others.forEach(input=>{
      if(input.dataset.locked==='1')return;
      if(!view.checked)input.checked=false;
      input.disabled=!view.checked;
    });
  }
  view.addEventListener('change',update);
  update();
});

// v2.6: edit/detail links open the form directly, without changing stored data.
(() => {
  const id=location.hash.slice(1);
  if(/^doc-\d+$/.test(id)){
    const detail=document.getElementById(id);
    if(detail && detail.tagName==='DETAILS'){detail.open=true;detail.scrollIntoView({block:'nearest'});}
  }
})();
