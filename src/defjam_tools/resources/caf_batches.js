const $=id=>document.getElementById(id);
let index, page=0, busy=false;
const selected=new Map(),key=r=>r.asset+':'+r.revision,pretty=s=>s.replaceAll('_',' ');
function error(e){$('error').hidden=false;$('error').textContent=e.message||String(e);}
async function api(path,body,token){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Workshop-Token':token},body:JSON.stringify(body)});const d=await r.json();if(!r.ok){const e=new Error(d.error||r.statusText);e.status=r.status;throw e;}return d;}
function all(){return index.batches.flatMap(b=>b.items.map(r=>({...r,batch:b.id,batch_label:b.label})));}
function filtered(){const q=$('search').value.toLowerCase();return all().filter(r=>($('batch').value==='all'||r.batch===$('batch').value)&&($('status').value==='all'||r.inspection_status===$('status').value)&&[r.name,r.resource,r.asset].join(' ').toLowerCase().includes(q));}
function visible(){const size=Number($('size').value);return filtered().slice(page*size,(page+1)*size);}
function actions(){const n=selected.size;$('queue').textContent=`Queue selected in CAF (${n})`;$('queue').disabled=busy||!n;$('manifest').disabled=busy||!n;for(const id of ['select-page','clear','batch','search','status','size','refresh','previous','next'])$(id).disabled=busy;}
function text(tag,value,cls){const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;return e;}
function draw(){const rows=filtered(),size=Number($('size').value);page=Math.min(page,Math.max(0,Math.ceil(rows.length/size)-1));$('cards').replaceChildren();
 for(const row of visible()){
  const card=text('article','', 'card'),title=text('div','', 'title'),check=document.createElement('input');check.type='checkbox';check.disabled=!row.available||busy;check.checked=selected.has(key(row));check.setAttribute('aria-label','Select '+row.name);check.onchange=()=>{check.checked?selected.set(key(row),row):selected.delete(key(row));actions();};title.append(check,text('h2',row.name));card.append(title,text('p',row.resource,'meta'));
  if(row.image_url){const image=document.createElement('img');image.src=row.image_url;image.alt='Restored '+row.name;image.loading='lazy';card.append(image);}else card.append(text('p',row.reason,'unavailable'));
  const badges=text('div','','badges');badges.append(text('span','3D: '+pretty(row.inspection_status),'badge '+row.inspection_status),text('span','Art: '+pretty(row.art_status),'badge'));card.append(badges,text('p',row.revision||'No generated revision','meta'),text('p',row.asset,'meta'));
  if(row.inspection_notes)card.append(text('p',row.inspection_notes,'notes'));
  const links=text('div','','links');if(row.caf_url){const a=text('a','Inspect in CAF ↗');a.href=row.caf_url;a.target='caf-inspector';links.append(a);}const original=text('a','Original 2D review ↗');original.href=row.review_url;original.target='_blank';original.rel='noopener';links.append(original);card.append(links);$('cards').append(card);
 }
 const scope=all().filter(r=>$('batch').value==='all'||r.batch===$('batch').value),counts=s=>scope.filter(r=>r.inspection_status===s).length;
 $('summary').textContent=`${rows.length} textures shown · ${scope.filter(r=>r.available).length} CAF-ready · ${counts('pending')} pending · ${counts('inspected')} inspected · ${counts('needs_work')} need work · ${counts('unavailable')} unavailable/held`;
 $('page').textContent=`Page ${page+1} / ${Math.max(1,Math.ceil(rows.length/size))}`;actions();$('previous').disabled=busy||page===0;$('next').disabled=busy||(page+1)*size>=rows.length;
}
async function refresh(){const old=$('batch').value;index=await api('/api/caf/batches');$('batch').replaceChildren(new Option('All batches','all'),...index.batches.map(b=>new Option(b.label,b.id)));const requested=new URLSearchParams(location.search).get('batch');$('batch').value=[...$('batch').options].some(o=>o.value===old)?old:index.batches.some(b=>b.id===requested)?requested:index.batches[0]?.id||'all';draw();}
async function queueSelected(){busy=true;draw();$('error').hidden=true;let completed=0;const rows=[...selected.values()];
 try{
  // Complete the whole selection's read-only preflight before the first write.
  const c=await api('/api/caf/catalog');if(c.corpus_id!==index.corpus_id)throw Error('CAF corpus changed; reload before queueing.');
  const fresh=await api('/api/caf/batches');const valid=new Map(fresh.batches.flatMap(b=>b.items).filter(r=>r.available).map(r=>[key(r),r]));
  for(const r of rows){if(valid.get(key(r))?.sha256!==r.sha256||!c.revisions[r.asset]?.some(v=>v.id===r.revision&&v.sha256===r.sha256))throw Error('Revision or mapping changed: '+r.name);const response=await fetch('/api/caf/image/'+r.asset+'/'+r.revision);if(!response.ok)throw Error('Cannot read pinned PNG: '+r.name);const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',await response.arrayBuffer()))].map(v=>v.toString(16).padStart(2,'0')).join('');if(hash!==r.sha256)throw Error('PNG checksum changed: '+r.name);}
  for(const r of rows){let saved;
   for(let attempt=0;attempt<3;attempt++){const current=await api('/api/caf/catalog');try{saved=await api('/api/caf/state',{action:'queue',version:current.state.version,asset:r.asset,revision:r.revision},current.token);break;}catch(e){if(e.status!==409||attempt===2)throw e;}}
   if(!saved.queue.some(q=>q.asset===r.asset&&q.revision===r.revision&&q.sha256===r.sha256))throw Error('Queue pin differs: '+r.name);selected.delete(key(r));completed++;$('submission').textContent=`Queued ${completed}/${rows.length}. Existing notes and inspection results retained.`;
  }
 }catch(e){error(new Error(`${completed}/${rows.length} queued. Remaining selection retained. ${e.message}`));}
 finally{busy=false;try{await refresh();}catch(e){error(e);draw();}}
}
$('queue').onclick=queueSelected;$('refresh').onclick=()=>refresh().catch(error);
for(const id of ['batch','search','status','size'])$(id).addEventListener(id==='search'?'input':'change',()=>{page=0;draw();});
$('select-page').onclick=()=>{for(const r of visible())if(r.available)selected.set(key(r),r);draw();};$('clear').onclick=()=>{selected.clear();draw();};$('previous').onclick=()=>{page--;draw();window.scrollTo(0,0);};$('next').onclick=()=>{page++;draw();window.scrollTo(0,0);};
$('manifest').onclick=()=>{const manifest={batch:'caf-selection',corpus_id:index.corpus_id,items:[...selected.values()].map(({asset,revision,sha256})=>({asset,revision,sha256}))};const url=URL.createObjectURL(new Blob([JSON.stringify(manifest,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='caf-selection.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
window.addEventListener('focus',()=>{if(index&&!busy)refresh().catch(error);});
refresh().catch(error);
