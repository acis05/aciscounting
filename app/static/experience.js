/* Onboarding telemetry observes actions, not input values or financial data. */
(()=>{'use strict';
 const module=document.body.dataset.experienceModule,csrf=document.body.dataset.experienceCsrf;
 if(!module||!csrf)return;
 const device=/Android.*\bwv\b/i.test(navigator.userAgent)?'android':matchMedia('(pointer: coarse)').matches||/Android|iPhone|iPad|Mobile/i.test(navigator.userAgent)?'mobile':'desktop';
 function send(event){
  const body=new URLSearchParams({event,module,device,csrf});
  fetch('/experience/event',{method:'POST',credentials:'same-origin',body,keepalive:true,headers:{Accept:'application/json'}}).catch(()=>{});
 }
 let viewed=false;const seen=()=>{if(viewed||document.visibilityState==='hidden')return;viewed=true;send('view');document.removeEventListener('visibilitychange',seen);};
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',seen,{once:true});else seen();
 document.addEventListener('visibilitychange',seen);
 let started=false;
 function start(e){
  if(started||!e.isTrusted)return;
  if(!e.target?.closest?.('form.transaction-form,form[data-easy-form],form[action^="/masters/"],form[action="/settings/cutoff"]'))return;
  started=true;send('start');
 }
 document.addEventListener('input',start);document.addEventListener('change',start);
})();
