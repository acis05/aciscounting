/* Test formatter event wiring and exact FormData conversion without a browser runtime. */
const assert=require('node:assert/strict');
const N=require('../app/static/number-format.js');
global.FormDataEvent=class extends Event {constructor(data){super('formdata');this.formData=data;}};
class MockForm extends EventTarget{
 constructor(){super();this.elements=[];}
 data(){
  const fd=new FormData();
  this.elements.filter(e=>!e.disabled).forEach(e=>fd.append(e.name,e.value));
  this.dispatchEvent(new FormDataEvent(fd));return fd;
 }
}
class MockInput extends EventTarget{
 constructor(form,name,value='',min='',disabled=false){
  super();Object.assign(this,{form,name,value,min,max:'',disabled,type:'number',dataset:{},classList:{add(){}},selectionStart:value.length,selectionEnd:value.length});form.elements.push(this);
 }
 matches(selector){return selector===':disabled'&&this.disabled;}
 removeAttribute(){}
 setCustomValidity(msg){this.error=msg;}
 setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b;}
 fill(value){this.value=value;this.selectionStart=this.selectionEnd=value.length;this.dispatchEvent(new Event('input'));}
 blur(){this.dispatchEvent(new Event('blur'));}
 paste(value){this.selectionStart=0;this.selectionEnd=this.value.length;const event=new Event('paste',{cancelable:true});event.clipboardData={getData:()=>value};this.dispatchEvent(event);}
}
let f=new MockForm();
let q1=N.enhance(new MockInput(f,'qty[]','9.0000','0.0001')), q2=N.enhance(new MockInput(f,'qty[]','3.7500','0.0001'));
let price1=N.enhance(new MockInput(f,'price[]','1250000.50','0')), price2=N.enhance(new MockInput(f,'price[]','2500000.00','0'));
assert.equal(q1.value,'9');assert.equal(q2.value,'3,75');assert.equal(price1.value,'1.250.000,50');
q1.fill('9.1250');q1.blur();assert.equal(q1.value,'9,125');q1.fill('9,12345');assert(q1.error);q1.fill('0');assert(q1.error);q1.fill('2,5');assert.equal(q1.error,'');
price1.fill('1250000,50');assert.equal(price1.value,'1.250.000,50');assert.equal(price1.error,'');
assert.deepEqual(f.data().getAll('qty[]'),['2.5','3.75']);assert.deepEqual(f.data().getAll('price[]'),['1250000.5','2500000']);
price2.paste('1000.25');assert.equal(price2.value,'1.000,25');price2.paste('1.250.000,75');assert.equal(price2.value,'1.250.000,75');price2.paste('1.2.3');price2.blur();assert(price2.error);
price2.fill('1500000');assert.equal(price2.error,'');
assert.equal(N.scaled(price1),125000050n);assert.equal(N.scaled(q1,4),25000n);
let disabled=N.enhance(new MockInput(f,'price[]','123','0',true));assert.equal(f.data().getAll('price[]').length,2);
let form2=new MockForm(), dr=N.enhance(new MockInput(form2,'debit[]','0','0'));
dr.fill('9999999999999999,99');assert.equal(N.scaled(dr),999999999999999999n);assert.equal(form2.data().get('debit[]'),'9999999999999999.99');
N.setExtraValidity(dr,'Isi debit atau kredit saja.');assert(dr.error);N.setExtraValidity(dr,'');assert.equal(dr.error,'');dr.fill('1,234');assert(dr.error);N.setExtraValidity(dr,'');assert(dr.error);
let form3=new MockForm(), total=N.enhance(new MockInput(form3,'amount','0','0.01'));total.readOnly=true;N.setValue(total,'1500000.75');assert.equal(total.value,'1.500.000,75');assert.equal(form3.data().get('amount'),'1500000.75');
console.log('Formatter event and FormData tests passed (mock DOM).');
