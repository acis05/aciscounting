/* Run after render_number_fixtures.py; requires Playwright and local Chromium. */
const {chromium}=require('playwright');
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
const fixtures=process.argv[2];const root=path.resolve(__dirname,'..');
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox','--disable-dev-shm-usage']});
 try{
  const p=await b.newPage();let errors=[],posted=null;p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
  await p.route('http://acis.test/**',async r=>{
   const url=new URL(r.request().url());
   if(r.request().method()==='POST'){posted=new URLSearchParams(r.request().postData());return r.fulfill({contentType:'text/html',body:'OK'});}
   if(url.pathname.startsWith('/documents/')||url.pathname.startsWith('/masters/'))return r.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(fixtures,(url.pathname.startsWith('/masters')?'master':url.pathname.split('/')[2])+'.html'))});
   if(url.pathname==='/static/workspace.js')return r.fulfill({contentType:'application/javascript',body:''});
   if(url.pathname.startsWith('/static/')&&/\.(js|css)$/.test(url.pathname))return r.fulfill({contentType:url.pathname.endsWith('.js')?'application/javascript':'text/css',body:fs.readFileSync(root+'/app'+url.pathname)});
   return r.fulfill({status:404,body:''});
  });
  const go=async kind=>{await p.goto('http://acis.test/'+(kind==='master'?'masters/item/31':'documents/'+kind));await p.waitForSelector('input.localized-number',{state:'attached'});};
  const form=()=>p.locator('.transaction-form').first();
  const edit=()=>p.locator('.transaction-form').last();
  const values=async (f,name)=>f.evaluate((e,n)=>new FormData(e).getAll(n),name);
  for(const kind of ['sale','purchase','sale_return','purchase_return']){
   await go(kind);let f=form();const q=f.locator('[name="qty[]"]'),price=f.locator('[name="price[]"]');
   assert.equal(await q.inputValue(),'1');
   await q.fill('9.0000');await q.blur();assert.equal(await q.inputValue(),'9');
   await q.fill('9,1250');await q.blur();assert.equal(await q.inputValue(),'9,125');
   await q.fill('9,12345');assert.equal(await q.evaluate(e=>e.checkValidity()),false);
   await q.fill('2,5');await price.fill('1250000,50');assert.equal(await price.inputValue(),'1.250.000,50');
   const discount=f.locator('[name="discount[]"]');await discount.fill('1250,25');
   assert.deepEqual(await values(f,'qty[]'),['2.5']);assert.deepEqual(await values(f,'price[]'),['1250000.5']);assert.deepEqual(await values(f,'discount[]'),['1250.25']);
   assert((await f.locator('.line-total').textContent()).includes('3.123.751,00'));
   await f.locator('.add-line').click();await f.locator('[name="qty[]"]').last().fill('3,75');await f.locator('[name="price[]"]').last().fill('2000000');
   assert.deepEqual(await values(f,'qty[]'),['2.5','3.75']);assert.deepEqual(await values(f,'price[]'),['1250000.5','2000000']);
   assert((await p.locator('#transaction-list').textContent()).includes('9 × AC Toshiba'));
   await p.locator('#transaction-list details summary').first().click();
   assert.equal(await edit().locator('[name="qty[]"]').inputValue(),'9');assert.equal(await edit().locator('[name="price[]"]').inputValue(),'1.250.000,50');
   if(kind==='sale'){
    await f.locator('[name="item_id[]"]').first().selectOption('31');assert.equal(await price.first().inputValue(),'1.250.000,50');
   }
   console.log(kind,'new/edit, exact form data and dynamic rows OK');
  }
  for(const kind of ['cash_in','cash_out','bank_in','bank_out']){
   await go(kind);const f=form();let a=f.locator('[name="counter_amount[]"]');
   await a.fill('1250000,50');await f.locator('.counter-add').click();await a.last().fill('250000,25');
   assert.equal(await f.locator('[name="amount"]').inputValue(),'1.500.000,75');
   assert.deepEqual(await values(f,'counter_amount[]'),['1250000.5','250000.25']);
   assert.deepEqual(await values(f,'amount'),['1500000.75']);
   assert(await f.locator('[name="amount"]').evaluate(x=>x.readOnly));
   await f.locator('.counter-remove').last().click();assert.equal(await f.locator('[name="amount"]').inputValue(),'1.250.000,50');
   await p.locator('#transaction-list details summary').first().click();
   assert.equal(await edit().locator('[name="counter_amount[]"]').first().inputValue(),'1.500.000,50');
   console.log(kind,'readonly total/add/remove/edit OK');
  }
  await go('journal');let f=form();let dr=f.locator('[name="debit[]"]'),cr=f.locator('[name="credit[]"]');
  await dr.first().fill('9999999999999999,99');await cr.last().fill('9999999999999999,99');
  assert((await f.locator('.journal-total').textContent()).includes('9.999.999.999.999.999,99'));
  assert.deepEqual(await values(f,'debit[]'),['9999999999999999.99','0']);
  await cr.first().fill('1');assert.equal(await dr.first().evaluate(x=>x.checkValidity()),false);await cr.first().fill('0');assert(await dr.first().evaluate(x=>x.checkValidity()));
  console.log('journal exact large amounts and cross-field validity OK');
  for(const kind of ['sale_receipt','purchase_payment']){
   await go(kind);f=form();await f.locator('[name=party_id]').selectOption(kind==='sale_receipt'?'11':'12');await f.locator('[name=invoice_id]').selectOption(kind==='sale_receipt'?'9':'10');
   assert.equal(await f.locator('[name=amount]').inputValue(),kind==='sale_receipt'?'1.250.000,50':'2.500.000,25');
   await f.locator('[name=amount]').fill('150000,25');assert.deepEqual(await values(f,'amount'),['150000.25']);
   await p.locator('#transaction-list details summary').first().click();assert.equal(await edit().locator('[name=amount]').inputValue(),'250.000,25');
   console.log(kind,'autofill and edit OK');
  }
  for(const kind of ['transfer','adjust']){
   await go(kind);f=form();await f.locator('[name=single_qty]').fill(kind==='adjust'?'-9,1250':'9,1250');await f.locator('[name=single_qty]').blur();assert.equal(await f.locator('[name=single_qty]').inputValue(),kind==='adjust'?'-9,125':'9,125');assert.deepEqual(await values(f,'single_qty'),[kind==='adjust'?'-9.125':'9.125']);
   if(kind==='adjust'){await f.locator('[name=single_amount]').fill('1500000,50');assert.deepEqual(await values(f,'single_amount'),['1500000.5']);}
   await p.locator('#transaction-list details summary').first().click();assert.equal(await edit().locator('[name=single_qty]').inputValue(),'9');
   console.log(kind,'quantity and adjustment OK');
  }
  await go('master');let opening=p.locator('[name=opening_qty]');assert.equal(await opening.inputValue(),'9');assert.equal(await p.locator('[name=opening_unit_cost]').inputValue(),'1.250.000,50');assert.equal(await p.locator('[name=sale_price]').inputValue(),'1.250.000,50');
  console.log('master opening balance and unit cost OK');
  // Actual native form submit, not just FormData constructed programmatically.
  await go('purchase');f=form();await f.locator('[name=number]').fill('PB-TEST');await f.locator('[name=party_id]').selectOption('12');await f.locator('[name="item_id[]"]').selectOption('31');await f.locator('[name="line_warehouse_id[]"]').selectOption('21');
  await f.locator('[name="qty[]"]').fill('2,5');await f.locator('[name="price[]"]').fill('1250000,50');await f.locator('[name="discount[]"]').fill('0');
  await f.locator('button[type=submit], button:not([type])').last().click();await p.waitForFunction(()=>document.body.textContent==='OK');
  assert.equal(posted.get('qty[]'),'2.5');assert.equal(posted.get('price[]'),'1250000.5');
  assert.equal(errors.length,0,errors.join('\n'));
  console.log('Native POST canonical numeric values, no JS errors.');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exit(1)});
