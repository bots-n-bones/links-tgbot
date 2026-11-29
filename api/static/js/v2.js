const feedback=document.getElementById('feedback');
function message(text){feedback.hidden=false;feedback.textContent=text;}
async function api(url,body={},method='POST'){
  const response=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const result=await response.json();if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:JSON.stringify(result));return result;
}
function payload(form){const body=Object.fromEntries(new FormData(form));
  for(const input of form.querySelectorAll('[type=checkbox]'))body[input.name]=input.checked;
  for(const input of form.querySelectorAll('[type=number]'))body[input.name]=Number(input.value);
  if('tags'in body)body.tags=body.tags.split(',').map(t=>t.trim()).filter(Boolean);
  for(const key of ['date_from','date_to'])if(!body[key])delete body[key];return body;
}
for(const form of document.querySelectorAll('form[data-api]'))form.addEventListener('submit',async e=>{
  e.preventDefault();const button=form.querySelector('button');button.disabled=true;message('Working…');
  try{const r=await api(form.dataset.api,payload(form),form.dataset.method||'POST');
    if(form.dataset.api==='/api/channels/parse')location.href=`/channels/parse/${r.id}/results`;else location.reload();
  }catch(err){message(err.message);button.disabled=false;}
});
for(const button of document.querySelectorAll('[data-action],[data-hide]'))button.addEventListener('click',async()=>{
  button.disabled=true;message('Working…');try{const r=await api(button.dataset.action||button.dataset.hide,
    button.dataset.hide?{is_hidden:true}:{},button.dataset.hide?'PATCH':'POST');
    if(r.message)message(r.message);else if(button.dataset.action?.endsWith('/research')){
      const m=button.dataset.action.match(/\/links\/(\d+)\/([^/]+)\/research/);location.href=`/links/${m[1]}/${m[2]}`;
    }else location.reload();
  }catch(err){message(err.message);}finally{button.disabled=false;}
});
document.getElementById('scope').addEventListener('change',async e=>{try{await api('/api/scope',{scope:e.target.value});location.href='/'+(location.pathname.split('/')[1]||'posts');}catch(err){message(err.message);}});
document.getElementById('ask')?.addEventListener('submit',async e=>{e.preventDefault();message('Searching…');try{const r=await api('/api/ask',payload(e.target));document.getElementById('answer').textContent=r.answer;feedback.hidden=true;}catch(err){message(err.message);}});
document.documentElement.dataset.theme=localStorage.getItem('bnb-theme')||'light';
document.getElementById('theme').onclick=()=>{const theme=document.documentElement.dataset.theme==='night'?'light':'night';document.documentElement.dataset.theme=theme;localStorage.setItem('bnb-theme',theme);};
if(document.querySelector('[data-state=pending],[data-state=processing],[data-state=scraping],[data-state=analyzing]'))setTimeout(()=>{if(!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName))location.reload();},5000);
