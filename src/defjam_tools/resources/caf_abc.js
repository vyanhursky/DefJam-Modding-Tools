import * as THREE from '/vendor/three.module.min.js';
import {OrbitControls} from '/vendor/controls/OrbitControls.js';
import {previewHairHidden} from '/caf-wardrobe.js';
const $=id=>document.getElementById(id), sides=['a','b','c'];
const state={views:[],syncing:false,generation:0,data:null,catalog:null,current:null,scene:null,direction:1};
function error(e){$('error').textContent=e.message||String(e);$('error').hidden=false;}
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Workshop-Token':state.catalog.token},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.error||'CAF study request failed');return d;}
function paint(){for(const v of state.views)if(v.host.clientWidth&&v.host.clientHeight)v.renderer.render(v.scene,v.camera);}
function makeView(side){
 const host=$('model-'+side),scene=new THREE.Scene(),renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.NoToneMapping;renderer.setClearColor(0,0);host.append(renderer.domElement);renderer.domElement.setAttribute('aria-label',side.toUpperCase()+' study fighter canvas');
 const camera=new THREE.PerspectiveCamera(35,1,.01,1000),controls=new OrbitControls(camera,renderer.domElement);camera.position.set(0,7,23);controls.target.set(0,7,0);controls.zoomSpeed=.45;controls.minDistance=.3;controls.maxDistance=200;controls.update();scene.add(new THREE.HemisphereLight(0xffffff,0x647358,2));const lamp=new THREE.DirectionalLight(0xffffff,2);lamp.position.set(-10,25,20);scene.add(lamp);scene.add(new THREE.GridHelper(36,18,0x5b684c,0x303e2c));const v={side,host,scene,renderer,camera,controls,root:null,textures:{}};
 controls.addEventListener('change',()=>{if(state.syncing)return;state.syncing=true;for(const other of state.views)if(other!==v){other.camera.position.copy(camera.position);other.controls.target.copy(controls.target);other.controls.update();}state.syncing=false;paint();});
 new ResizeObserver(()=>{const w=host.clientWidth,h=host.clientHeight;if(!w||!h)return;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();paint();}).observe(host);
 renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();error(Error('3D context lost. Reload this read-only study.'));});return v;
}
function clearView(v){if(v.root){v.scene.remove(v.root);v.root.traverse(o=>{if(o.isMesh){o.geometry.dispose();o.material.dispose();}});}Object.values(v.textures).forEach(t=>t.dispose());v.root=null;v.textures={};}
function material(texture,mesh,cutout){const options={map:texture,alphaMap:cutout||null,alphaTest:cutout ? 0.5 : 0,transparent:cutout?false:mesh.transparent,side:THREE.FrontSide};return $('lighting').value==='unlit'?new THREE.MeshBasicMaterial(options):new THREE.MeshStandardMaterial({...options,roughness:.85,metalness:0});}
function preset(kind){
 if(!state.scene)return;
 const points=state.scene.meshes.filter(m=>m.slot===state.current.slot).flatMap(m=>m.positions);if(!points.length)return;const box=[0,1].map(side=>[0,1,2].map(axis=>(side?Math.max:Math.min)(...points.map(p=>p[axis])))),min=box[0],max=box[1],center=new THREE.Vector3(...min.map((n,i)=>(n+max[i])/2));let h=max[1]-min[1],w=max[0]-min[0];
 if(kind==='waist'){if(state.current.slot==='12'){center.y=max[1]-h*.48;h=Math.min(4.5,h*.70);w=Math.min(6,w);}else{center.y=max[1]-Math.min(1.1,h*.15);h=Math.min(3.2,h*.45);w=Math.min(5,w);}}
 if(kind==='front')state.direction=1;if(kind==='back')state.direction=-1;
 const aspect=Math.min(...state.views.map(v=>v.camera.aspect)),distance=Math.max(h,w/(aspect||1),max[2]-min[2])/(2*Math.tan(THREE.MathUtils.degToRad(35/2)))*1.12;
 state.syncing=true;for(const v of state.views){v.camera.position.copy(center).add(new THREE.Vector3(0,0,state.direction*Math.max(distance,1)));v.controls.target.copy(center);v.controls.update();}state.syncing=false;paint();
}
function study(){return state.data.studies.find(s=>s.id===$('study').value);}
function viewMode(){const atlas=$('view').value==='atlas';$('panes').classList.toggle('atlas-mode',atlas);$('panes').classList.toggle('pixels',$('pixels').checked);$('pixels').disabled=!atlas;for(const id of ['front','back','waist','fit','lighting'])$(id).disabled=atlas;paint();}
async function selectCase(){
 const generation=++state.generation,entry=study()?.cases.find(c=>c.asset===$('sample').value);if(!entry)return;$('error').hidden=true;$('panes').classList.add('pending');$('panes').setAttribute('aria-busy','true');$('status').textContent='Loading all three exact revisions…';
 if(!entry.available){error(Error(entry.reason));$('status').textContent='This pinned study is unavailable.';return;}
 let loaded=[];
 try{
  const request=revision=>api('/api/caf/scene',{outfit:entry.outfit,compare:{asset:entry.asset,a:'original',b:revision},scale:4});
  // Existing read-only scene API, unchanged state schema. No outfit/session saves.
  const ab=await request(entry.current.revision),ac=await request(entry.new.revision);
  if(generation!==state.generation)return;
  if(!ab.compared_on_model||!ac.compared_on_model||JSON.stringify(ab.meshes)!==JSON.stringify(ac.meshes))throw Error('A/B/C must share the same mapped source geometry.');
  const urls={a:ab.textures.a,b:ab.textures.b,c:ac.textures.b},maps={a:{},b:{},c:{}},loader=new THREE.TextureLoader();
  const results=await Promise.allSettled(sides.flatMap(side=>Object.entries(urls[side]).map(async([atlas,url])=>{const t=await loader.loadAsync(url);t.flipY=false;t.colorSpace=atlas.startsWith('cutout-')?THREE.NoColorSpace:THREE.SRGBColorSpace;t.wrapS=t.wrapT=THREE.ClampToEdgeWrapping;t.anisotropy=8;maps[side][atlas]=t;loaded.push(t);})));
  const failed=results.find(r=>r.status==='rejected');if(failed)throw failed.reason;
  if(generation!==state.generation){loaded.forEach(t=>t.dispose());return;}
  for(const v of state.views){clearView(v);v.textures=maps[v.side];v.root=new THREE.Group();for(const mesh of ab.meshes){if(previewHairHidden(entry.outfit,state.catalog.groups)&&mesh.slot==='20')continue;const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(mesh.positions.flat(),3));g.setAttribute('normal',new THREE.Float32BufferAttribute(mesh.normals.flat(),3));g.setAttribute('uv',new THREE.Float32BufferAttribute(mesh.uv.flat(),2));g.setIndex(mesh.indices);const o=new THREE.Mesh(g,material(v.textures[mesh.atlas],mesh,mesh.cutout?v.textures[mesh.cutout]:null));v.root.add(o);}v.scene.add(v.root);}
  loaded=[];state.scene=ab;state.current=entry;$('waist').textContent=entry.slot==='12'?'Chest / print detail':'Waist / stitching';$('description').textContent=entry.name+' · '+entry.resource;$('pin-a').textContent=`Original ${entry.dimensions.join('×')} · ${entry.original_sha256.slice(0,12)}`;$('pin-b').textContent=entry.current.revision+' · '+entry.current.sha256.slice(0,12);$('pin-c').textContent=entry.new.revision+' · '+entry.new.sha256.slice(0,12);for(const side of sides)$('image-'+side).src=entry.images[side];$('caf-link').href=entry.caf_url;$('status').textContent=`Three exact versions · same fighter geometry · linked cameras · ${ab.vertices.toLocaleString()} vertices`;preset('fit');$('panes').classList.remove('pending');$('panes').setAttribute('aria-busy','false');paint();
 }catch(e){loaded.forEach(t=>t.dispose());if(generation===state.generation){error(e);$('status').textContent='Study could not load · previous views are dimmed.';}}
}
function selectStudy(){const cases=study()?.cases||[];$('sample').replaceChildren(...cases.map(c=>new Option(c.name,c.asset)));return selectCase();}
async function main(){
 state.views=sides.map(makeView);[state.catalog,state.data]=await Promise.all([api('/api/caf/catalog'),api('/api/caf/abc')]);if(!state.data.studies.length){$('status').textContent='No pinned A/B/C studies have been prepared.';return;}
 $('study').replaceChildren(...state.data.studies.map(s=>new Option(s.label,s.id)));const requested=new URLSearchParams(location.search).get('study');if(state.data.studies.some(s=>s.id===requested))$('study').value=requested;
 $('study').onchange=()=>selectStudy().catch(error);$('sample').onchange=()=>selectCase().catch(error);$('view').onchange=viewMode;$('pixels').onchange=viewMode;for(const kind of ['front','back','waist','fit'])$(kind).onclick=()=>preset(kind);
 $('lighting').onchange=()=>{for(const v of state.views)if(v.root)v.root.traverse(o=>{if(o.isMesh){const old=o.material;o.material=material(old.map,{transparent:old.transparent},old.alphaMap);old.dispose();}});paint();};
 let scrolling=false;for(const side of sides)$('atlas-'+side).addEventListener('scroll',()=>{if(scrolling)return;scrolling=true;const from=$('atlas-'+side);for(const other of sides)if(other!==side){$('atlas-'+other).scrollLeft=from.scrollLeft;$('atlas-'+other).scrollTop=from.scrollTop;}scrolling=false;});
 viewMode();await selectStudy();
}
main().catch(error);
