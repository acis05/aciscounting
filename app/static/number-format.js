/* v2.8: Indonesian display, canonical decimal submission.
 * Never convert the stored/submitted decimal string through a JS Number.
 * JS Number is used only for the existing on-screen calculation preview.
 */
(function(root, factory) {
  const api=factory();
  if(typeof module==='object' && module.exports)module.exports=api;
  else root.AcisNumbers=api;
})(typeof globalThis==='object'?globalThis:this, function(){
  'use strict';
  const quantities=new Set(['qty','qty[]','single_qty','opening_qty']);
  const amounts=new Set(['price','price[]','discount[]','invoice_discount','debit[]','credit[]','amount','counter_amount[]','single_amount','opening_balance','opening_unit_cost','sale_price','asset_cost','asset_residual']);
  const ready=new WeakSet(), forms=new WeakSet(), extraErrors=new WeakMap(), invalidPastes=new WeakMap();
  const kindFor=name=>quantities.has(name)?'qty':amounts.has(name)?'money':null;
  const grouping=n=>n.replace(/\B(?=(\d{3})+(?!\d))/g,'.');
  const limit=kind=>kind==='qty'?4:2;
  function decimalString(value) {
    const text=String(value ?? '').trim();
    if(text==='')return '';
    const m=/^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(text);
    if(!m || !(m[2]||m[3]))return null;
    const exp=Number(m[4]||0);
    if(!Number.isInteger(exp)||Math.abs(exp)>100)return null;
    const whole=m[2]||'', frac=m[3]||'', digits=whole+frac, point=whole.length+exp;
    let integer, decimal;
    if(point<=0){integer='0';decimal='0'.repeat(-point)+digits;}
    else if(point>=digits.length){integer=digits+'0'.repeat(point-digits.length);decimal='';}
    else {integer=digits.slice(0,point);decimal=digits.slice(point);}
    integer=integer.replace(/^0+(?=\d)/,'')||'0';
    decimal=decimal.replace(/0+$/,'');
    return (m[1]==='-'&&(integer!=='0'||decimal)?'-':'')+integer+(decimal?'.'+decimal:'');
  }
  function canonicalToDisplay(value,kind) {
    const canonical=decimalString(value);
    if(canonical===null)return String(value??'');
    if(!canonical)return '';
    const [whole,frac='']=canonical.split('.');
    const sign=whole.startsWith('-')?'-':'',integer=sign?whole.slice(1):whole;
    return sign+(kind==='money'?grouping(integer):integer)+(frac?','+(kind==='money'?frac.padEnd(2,'0'):frac):'');
  }
  function lexical(value,kind) {
    const text=String(value??'').trim();
    return kind==='money'?text.replace(/\./g,''):text.replace(/\./g,',');
  }
  function toCanonical(value,kind) {
    const raw=lexical(value,kind);
    if(!raw)return '';
    if(!/^-?\d*(?:,\d*)?$/.test(raw)||!/[0-9]/.test(raw))return null;
    const frac=(raw.split(',')[1]||'');
    if(frac.length>limit(kind))return null;
    const exact=decimalString(raw.replace(',','.'));
    if(exact===null)return null;
    const whole=exact.split('.')[0].replace('-','');
    if(whole.length>18-limit(kind))return null;
    return exact;
  }
  function editingDisplay(raw,kind) {
    raw=lexical(raw,kind);
    if(!/^-?\d*(?:,\d*)?$/.test(raw))return null;
    const [whole,frac]=raw.split(',');
    const sign=whole.startsWith('-')?'-':'',integer=sign?whole.slice(1):whole;
    return sign+(kind==='money'?grouping(integer):integer)+(frac!==undefined?','+frac:'');
  }
  function validation(input) {
    if(!ready.has(input))return true;
    const kind=input.dataset.numericKind,value=input.value,canonical=toCanonical(value,kind);
    let error='';
    if(invalidPastes.get(input)===value)error='Format nominal tidak valid. Gunakan contoh 1.250.000,50.';
    else if(value.trim()&&(canonical===null||canonical===''))error=kind==='qty'?'Qty tidak valid (maksimal 4 angka desimal).':'Nominal tidak valid (maksimal 2 angka desimal; gunakan koma).';
    else if(canonical!==null&&canonical!==''){
      const n=Number(canonical);
      if(input.dataset.numericMin!==''&&n<Number(input.dataset.numericMin))error='Nilai minimum '+canonicalToDisplay(input.dataset.numericMin,kind)+'.';
      else if(input.dataset.numericMax!==''&&n>Number(input.dataset.numericMax))error='Nilai maksimum '+canonicalToDisplay(input.dataset.numericMax,kind)+'.';
    }
    input.setCustomValidity(error||extraErrors.get(input)||'');
    return !error;
  }
  function setExtraValidity(input,message) {
    extraErrors.set(input,message);
    if(ready.has(input))validation(input);else input.setCustomValidity(message);
  }
  function setValue(input,value) {
    if(!input)return;
    invalidPastes.delete(input);
    input.value=ready.has(input)?canonicalToDisplay(value,input.dataset.numericKind):String(value??'');
    if(ready.has(input))validation(input);
  }
  function readNumber(input) {
    if(!input)return 0;
    const canonical=ready.has(input)?toCanonical(input.value,input.dataset.numericKind):input.value;
    return Number(canonical)||0;
  }
  // Integer-scaled money/qty for exact previews; submission stays decimal strings.
  function scaled(input,places=2) {
    if(!input)return 0n;
    const text=ready.has(input)?toCanonical(input.value,input.dataset.numericKind):decimalString(input.value);
    if(!text)return 0n;
    const sign=text.startsWith('-')?-1n:1n;
    const [whole,frac='']=text.replace(/^-/,'').split('.');
    if(frac.length>places)return 0n;
    return sign*BigInt(whole+frac.padEnd(places,'0'));
  }
  function scaledString(value,places=2) {
    const sign=value<0n?'-':'',digits=(value<0n?-value:value).toString().padStart(places+1,'0');
    return sign+(places?digits.slice(0,-places)+'.'+digits.slice(-places):digits);
  }
  function money(value) {
    const [whole,frac]=scaledString(value,2).split('.');
    const sign=whole.startsWith('-')?'-':'',integer=sign?whole.slice(1):whole;
    return 'Rp '+sign+grouping(integer)+','+frac;
  }
  function roundDiv(n,d) {
    if(d<=0n)return 0n;
    return n<0n?-roundDiv(-n,d):(n+d/2n)/d;
  }
  function bindForm(form) {
    if(!form||forms.has(form))return;
    forms.add(form);
    form.addEventListener('formdata',event=>{
      // Repeated names (item quantities, prices, debit/credit, etc.) retain row order.
      const byName=new Map();
      for(const input of form.elements){
        if(!ready.has(input)||!input.name||input.matches(':disabled'))continue;
        const list=byName.get(input.name)||[];
        const canonical=toCanonical(input.value,input.dataset.numericKind);
        list.push(canonical===null?input.value:canonical);
        byName.set(input.name,list);
      }
      for(const [name,values] of byName){
        event.formData.delete(name);
        values.forEach(value=>event.formData.append(name,value));
      }
    });
  }
  function enhance(input) {
    const kind=kindFor(input.name);
    if(!kind||ready.has(input)||typeof FormDataEvent==='undefined')return input;
    // Clone templates can already be text fields; clone retains min/max metadata.
    const canonical=input.type==='number'?input.value:null;
    if(input.type==='number'){
      input.dataset.numericMin=input.min||'';
      input.dataset.numericMax=input.max||'';
      input.type='text';
      input.removeAttribute('min');input.removeAttribute('max');input.removeAttribute('step');
    }else if(!input.dataset.numericKind)return input;
    ready.add(input);input.dataset.numericKind=kind;
    input.inputMode='decimal';input.autocomplete='off';
    input.classList.add('localized-number');
    input.title=kind==='qty'?'Contoh: 9 atau 9,5 (maks. 4 desimal)':'Contoh: 1.250.000 atau 1.250.000,50 (desimal dengan koma)';
    if(canonical!==null)input.value=canonicalToDisplay(canonical,kind);
    input.addEventListener('input',()=>{
      invalidPastes.delete(input);
      const old=input.value,caret=input.selectionStart??old.length;
      const units=lexical(old.slice(0,caret),kind).length;
      const formatted=editingDisplay(old,kind);
      if(formatted!==null&&formatted!==old){
        input.value=formatted;
        let pos=0,count=0;
        while(pos<formatted.length&&count<units){
          if(kind!=='money'||formatted[pos]!=='.')count++;
          pos++;
        }
        input.setSelectionRange(pos,pos);
      }
      validation(input);
    });
    input.addEventListener('blur',()=>{
      if(validation(input)){
        const v=toCanonical(input.value,kind);
        if(v!==null)input.value=canonicalToDisplay(v,kind);
      }
    });
    // When a whole amount is pasted, accept Indonesian grouping or an
    // unambiguous canonical decimal (e.g. 1250.50). A dot + 3 digits is
    // always a thousands separator for money; do not guess other formats.
    input.addEventListener('paste',event=>{
      if(kind!=='money'||!event.clipboardData)return;
      if(input.value && !(input.selectionStart===0&&input.selectionEnd===input.value.length))return;
      const raw=event.clipboardData.getData('text').trim();
      const local=/^-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(raw);
      const canonical=/^-?\d+\.\d{1,2}$/.test(raw);
      if(local||canonical){
        event.preventDefault();
        input.value=canonical&&!local?canonicalToDisplay(raw,kind):raw;
        input.dispatchEvent(new Event('input',{bubbles:true}));
      }else{
        event.preventDefault();
        input.value=raw;invalidPastes.set(input,raw);
        input.setCustomValidity('Format nominal tidak valid. Gunakan contoh 1.250.000,50.');
      }
    });
    bindForm(input.form);validation(input);
    return input;
  }
  return {kindFor,decimalString,canonicalToDisplay,toCanonical,editingDisplay,enhance,setValue,readNumber,setExtraValidity,validation,scaled,scaledString,money,roundDiv};
});
