import assert from 'node:assert/strict';
import {chooseSelection,findSelection,selectionForChoice,previewHairHidden} from '../../src/defjam_tools/resources/caf_wardrobe.js';
const selection=(item,style,color)=>({item,style,color,palette:'default'});
const garment={id:'77',colors:[
  {id:'0',fittings:[{id:'0',selection:selection('12:1',2,4)},{id:'2',selection:selection('12:3',1,4)}]},
  {id:'1',fittings:[{id:'0',selection:selection('12:1',2,7)},{id:'2',selection:selection('12:3',1,7)}]},
  {id:'2',fittings:[{id:'0',selection:selection('12:1',2,9)}]}
]};
const before=JSON.stringify(garment);
const chosen=chooseSelection(garment,'1','2');
assert.deepEqual(chosen.fitting.selection,selection('12:3',1,7));
assert.equal(findSelection([garment],chosen.fitting.selection).color.id,'1');
assert.equal(chooseSelection(garment,'2','2').fitting.id,'0'); // only available styles
assert.equal(chooseSelection(garment).color.id,'0');
assert.equal(chooseSelection({colors:[]}),null);
assert.equal(findSelection([garment],selection('12:3',0,7)),null);
const alias={...garment,id:'alias'};
assert.equal(findSelection([garment,alias],chosen.fitting.selection,'alias').garment.id,'alias');
assert.equal(findSelection([garment],{...chosen.fitting.selection,palette:'pl03'}).garment.id,'77');
assert.equal(JSON.stringify(garment),before);
const duplicate={id:'duplicate',colors:[{id:'0',fittings:[{id:'0',selection:selection('12:1',0,1),aliases:[selection('12:1',1,1)]}]}]};
assert.equal(findSelection([duplicate],selection('12:1',1,1)).garment.id,'duplicate');
const oldAlias={...selection('12:1',1,1),palette:'pl03'};
assert.equal(selectionForChoice(chooseSelection(duplicate),oldAlias),oldAlias);
assert.deepEqual(selectionForChoice(chosen,selection('12:1',2,4)),chosen.fitting.selection);

// Both closed cap fits hide only the hairstyle at draw time. Alias IDs, design,
// palette and body build never alter the saved selection; open bandanas keep hair.
for(const fit of ['0037','0038'])for(const build of 'ABCDEF'){
  const groups=[{id:'15',items:[{id:'15:alias',model:`V2CP_141_${fit}_${build}`}]}];
  const outfit={build,slots:{'5':selection('5:0',0,0),'15':selection('15:alias',1,1),'20':selection('20:6',0,0),'21':selection('21:2',0,0)}};
  const saved=JSON.stringify(outfit);assert.equal(previewHairHidden(outfit,groups),true);assert.equal(JSON.stringify(outfit),saved);
  delete outfit.slots['20'];assert.equal(previewHairHidden(outfit,groups),false);
}
for(const model of ['V2CP_141_0018_C','V2CP_141_0026_C','V2CP_141_0039_C','OTHER']){
  assert.equal(previewHairHidden({slots:{'15':selection('hat',0,0),'20':selection('hair',0,0)}},[{id:'15',items:[{id:'hat',model}]}]),false);
}
assert.equal(previewHairHidden({slots:{'20':selection('hair',0,0)}},[]),false);
