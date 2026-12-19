const assert=require('node:assert/strict');
const N=require('../app/static/number-format.js');
const cases=[
 ['9.0000','qty','9','9'],['9.5000','qty','9,5','9.5'],
 ['0.0001','qty','0,0001','0.0001'],['-9.2500','qty','-9,25','-9.25'],
 ['10000.0000','qty','10000','10000'],['1250000.50','money','1.250.000,50','1250000.5'],
 ['1000.00','money','1.000','1000'],['9999999999999999.99','money','9.999.999.999.999.999,99','9999999999999999.99'],
 ['1e-4','qty','0,0001','0.0001'],['-0.0000','qty','0','0']
];
for(const [input,kind,display,canonical] of cases){
 assert.equal(N.canonicalToDisplay(input,kind),display);
 assert.equal(N.toCanonical(display,kind),canonical);
}
assert.equal(N.toCanonical('9.25','qty'),'9.25');
assert.equal(N.toCanonical('1,23456','qty'),null);
assert.equal(N.toCanonical('1.250,123','money'),null);
assert.equal(N.toCanonical('Rp 1000','money'),null);
assert.equal(N.toCanonical('1.000','money'),'1000');
assert.equal(N.toCanonical('10000000000000000','money'),null);
assert.equal(N.editingDisplay('1250000,','money'),'1.250.000,');
assert.equal(N.money(999999999999999999n),'Rp 9.999.999.999.999.999,99');
assert.equal(N.roundDiv(5n,2n),3n);
console.log('Numeric JS cases passed:',cases.length+9);
