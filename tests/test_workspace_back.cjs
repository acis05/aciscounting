const assert=require('node:assert/strict');
const vm=require('node:vm'), fs=require('node:fs');
class Element{
 constructor(){this.children=[];this.dataset={};this.listeners={};this.classList={add(){},toggle(){}};this.contentWindow={};}
 setAttribute(){} addEventListener(k,f){this.listeners[k]=f;} append(...els){this.children.push(...els);}
 replaceChildren(...els){this.children=els;} scrollIntoView(){} remove(){} querySelector(){return {textContent:'Dashboard'};}
}
const origin='https://app.aciscounting.id',main=new Element(),body=new Element(),listeners={};
body.dataset.acisAuth='1';
const location={origin,href:origin+'/'};
const document={body,querySelector(s){return s==='.app>main'?main:s.includes('href="/">')?null:s.includes('href="/"')?new Element():null;},getElementById(){return null;},createElement(){return new Element();},addEventListener(){}};
const history={pushState(state,_,url){location.href=new URL(url,origin).href;},replaceState(state,_,url){location.href=new URL(url,origin).href;}};
const window={addEventListener(k,f){listeners[k]=f;},dispatchEvent(){}};
vm.runInNewContext(fs.readFileSync(require.resolve('../app/static/workspace.js'),'utf8'),{document,window,location,history,URL,CustomEvent:class{},setTimeout,clearTimeout,confirm:()=>true});
const api=window.AcisWorkspace;
assert.equal(api.activeUrl,'/');
api.open('/documents/purchase');
const frame=main.children[2].children[1];api.setState(frame,true,false,'PB-123');
api.open('/documents/sale');
assert.equal(api.activeUrl,'/documents/sale');
assert.equal(api.hasUnsaved(),true);
assert.equal(api.back(),true);
assert.equal(api.activeUrl,'/documents/purchase');
assert.equal(api.hasUnsaved(),true);
assert.equal(api.back(),true);
assert.equal(api.activeUrl,'/');
assert.equal(api.back(),false);
api.setState(frame,false,true);
assert.equal(api.isSaving(),true);
api.setState(frame,false,false);
assert.equal(api.hasUnsaved(),false);
console.log('Workspace back preserves live tabs and tracks unsaved/saving states.');
