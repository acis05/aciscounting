(()=>{'use strict';
 const form=document.querySelector('[data-easy-form]');
 if(form){
  form.querySelectorAll('input[type=number]').forEach(input=>window.AcisNumbers?.enhance(input));
  const el=n=>form.elements.namedItem(n);const read=n=>{const input=el(n);if(!input)return 0;const v=window.AcisNumbers?.readNumber?.(input);return Number(v??input.value)||0;};
  const fmt=n=>new Intl.NumberFormat('id-ID',{style:'currency',currency:'IDR',maximumFractionDigits:2,minimumFractionDigits:0}).format(n);
  function refresh(){
   for(const section of form.querySelectorAll('[data-show]')){
    const rule=section.dataset.show;let visible;
    if(rule==='goods')visible=el('item')?.selectedOptions[0]?.dataset.type==='goods';
    else{const [field,value]=rule.split(':');visible=el(field)?.value===value;}
    section.hidden=!visible;
    for(const input of section.querySelectorAll('input,select')){input.disabled=!visible;input.required=visible&&['customer_name','service_name','warehouse','cash_bank_account'].includes(input.name);}
   }
   const amount=el('kind').value==='sale'?read('qty')*read('price')*(1+read('tax_rate')/100):read('amount');
   document.getElementById('easy-total').textContent=fmt(amount);
  }
  el('item')?.addEventListener('change',()=>{const price=el('item').selectedOptions[0]?.dataset.price;if(price!==undefined&&el('price')){
   if(window.AcisNumbers?.setValue)window.AcisNumbers.setValue(el('price'),price);else el('price').value=price;
  }});
  form.addEventListener('submit',()=>{const submit=form.querySelector('button[type=submit]');if(submit){submit.disabled=true;submit.textContent='Menyimpan…';}});
  form.addEventListener('input',refresh);form.addEventListener('change',refresh);
  document.addEventListener('DOMContentLoaded',refresh);refresh();
 }
 document.querySelector('.print-demo')?.addEventListener('click',()=>window.print());
})();
