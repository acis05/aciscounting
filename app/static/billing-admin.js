/* Visible-tab polling only. No background push or email is implied. */
(() => {
 const pending=document.getElementById('billing-review-count'),late=document.getElementById('billing-overdue-count');
 if(!pending||!late)return;
 let last=Number(pending.textContent)||0,normalTitle=document.title;
 async function refresh(){
  if(document.hidden)return;
  try{
   const r=await fetch('/platform-admin/billing/count',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});
   if(!r.ok)return;
   const c=await r.json();if(!Number.isInteger(c.pending)||!Number.isInteger(c.overdue))return;
   if(c.pending>last){
    const msg=document.getElementById('billing-new-notice');
    if(msg){msg.hidden=false;msg.textContent='Ada bukti pembayaran baru. Muat ulang daftar untuk melihat permintaan terbaru.';}
   }
   pending.textContent=String(c.pending);late.textContent=String(c.overdue);
   document.title=c.pending?'('+c.pending+') '+normalTitle:normalTitle;last=c.pending;
  }catch(_){}
 }
 setInterval(refresh,30000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
})();
