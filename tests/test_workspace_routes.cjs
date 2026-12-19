const assert=require('node:assert/strict');
const {eligible,cleanUrl,MAX_TABS}=require('../app/static/workspace.js');
const origin='https://app.aciscounting.id',base=origin+'/documents/sale';
for(const [url,ok] of [
 ['/',true],['/documents/sale',true],['/documents/purchase?view=list#doc-8',true],
 ['/masters/coa/123',true],['/reports/payables?start=2026-01-01',true],
 ['/reports/receivables?format=xlsx',false],['/reports/balance?format=pdf',false],
 ['/reports/balance?format=html',true],['/settings/plan',true],['/settings/cutoff',true],
 ['/logout',false],['/documents/sale/1/delete',false],['/print/sale/3',false],
 ['https://other.example/documents/sale',false],['javascript:alert(1)',false],
 ['//other.example/reports/balance',false],['/login',false]
]){
 assert.equal(Boolean(eligible(url,base,origin)),ok,url);
}
assert.equal(cleanUrl(eligible('/documents/purchase?view=list#doc-8',base,origin)),'/documents/purchase?view=list#doc-8');
assert.equal(MAX_TABS,12);
console.log('Workspace route allowlist, URL serialization and tab limit passed.');
