// Render fixtures first (see README_UPDATE_v2.9.md). Requires Playwright/Chromium.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const fixtures=process.argv[2],root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 try{
  const page=await browser.newPage(); const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let post=null;let allowSave=false;
  await page.route('http://acis.test/**',async route=>{
   const u=new URL(route.request().url());
   if(route.request().method()==='POST'){
    post=new URLSearchParams(route.request().postData());
    if(!allowSave)return route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({detail:'Nomor dokumen sudah digunakan.'})});
    return route.fulfill({status:303,headers:{location:'/documents/purchase?view=list'}});
   }
   if(u.pathname==='/ui/search')return route.fulfill({contentType:'application/json',body:JSON.stringify({results:[{label:'PB-EXAMPLE',description:'Faktur Pembelian',url:'/documents/purchase?view=list#doc-111'}]})});
   if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(fixtures,'dashboard.html'))});
   if(u.pathname.startsWith('/documents/'))return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(fixtures,u.pathname.split('/')[2]+'.html'))});
   if(u.pathname.startsWith('/static/')&&/\.(js|css)$/.test(u.pathname))return route.fulfill({contentType:u.pathname.endsWith('.js')?'application/javascript':'text/css',body:fs.readFileSync(root+'/app'+u.pathname)});
   return route.fulfill({status:404,body:''});
  });
  await page.goto('http://acis.test/documents/purchase');
  const panel=()=>page.frameLocator('iframe.workspace-frame:not([hidden])');
  const form=()=>panel().locator('.transaction-form').first();
  await form().locator('[name=number]').fill('PB-UNSAVED');
  await form().locator('[name=party_id]').selectOption('12');
  await form().locator('[name="item_id[]"]').selectOption('31');
  await form().locator('[name="line_warehouse_id[]"]').selectOption('21');
  await form().locator('[name="qty[]"]').fill('2,5');
  await form().locator('[name="price[]"]').fill('1250000,50');
  assert.equal(await page.locator('.workspace-tab.active .workspace-dot').textContent(),'●');
  await page.evaluate(()=>AcisWorkspace.open('/documents/sale'));
  await form().locator('[name=number]').fill('PJ-UNSAVED');
  assert.equal(await page.evaluate(()=>AcisWorkspace.hasUnsaved()),true);
  assert.equal(await page.evaluate(()=>AcisUI.back()),true);
  assert.equal(await form().locator('[name=number]').inputValue(),'PB-UNSAVED');
  await page.locator('.workspace-select').first().click();
  assert.equal(await form().locator('[name=number]').inputValue(),'PB-UNSAVED');
  assert.equal(await form().locator('[name="qty[]"]').inputValue(),'2,5');
  await page.locator('.workspace-new').click();
  await form().locator('[name=number]').fill('PB-SECOND');
  assert.equal(await page.locator('.workspace-tab').count(),3);
  await page.locator('.workspace-select').first().click();
  assert.equal(await form().locator('[name=number]').inputValue(),'PB-UNSAVED');
  await form().locator('button[type=submit],button:not([type])').last().click();
  await form().locator('.workspace-form-status.error').waitFor();
  assert.equal(post.get('qty[]'),'2.5');
  assert.equal(post.get('price[]'),'1250000.5');
  assert.equal(await form().locator('[name=number]').inputValue(),'PB-UNSAVED');
  allowSave=true;
  await form().locator('button[type=submit],button:not([type])').last().click();
  await page.locator('.workspace-message').filter({hasText:'Transaksi berhasil disimpan'}).waitFor();
  await page.locator('.workspace-select').nth(1).click();
  assert.equal(await form().locator('[name=number]').inputValue(),'PJ-UNSAVED');
  page.once('dialog',d=>d.dismiss());
  await page.locator('.workspace-close').nth(1).click();
  assert.equal(await page.locator('.workspace-tab').count(),3);
  page.once('dialog',d=>d.accept());
  await page.locator('.workspace-close').nth(1).click();
  assert.equal(await page.locator('.workspace-tab').count(),2);
  assert.equal(errors.length,0,errors.join('\n'));
  console.log('Workspace: switching, independent forms, rejected/save POST, unsaved close passed.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
