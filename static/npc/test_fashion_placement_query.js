const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {create,position}=require('./fashion_placement_query.js');
const source=JSON.parse(fs.readFileSync(path.join(__dirname,'../mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_books_skills.json')));
const temporary=JSON.parse(fs.readFileSync(path.join(__dirname,'../mall/fashion_resources/236576dce2314172a51f36a00cf33a63_buff_skills.json')));
const rows=[...source.conditions.skills.rows,...temporary.conditions.skills.rows];
const skill=source.conditions.skills.rows.find(r=>r.id===20200822);
function fixture(id=20200822){
 const skill=rows.find(r=>r.id===id);
 const mem=new Map(),calls=[];
 function put(address,bytes){address=BigInt(address);for(const [i,b]of Uint8Array.from(bytes).entries())mem.set(address+BigInt(i),b);}
 function raw(address,hex){put(address,Buffer.from(hex,'hex'));}
 function q(address,value){const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(value));put(address,b);}
 function u(address,value){const b=Buffer.alloc(4);b.writeUInt32LE(value);put(address,b);}
 function str(address,text){put(address,Buffer.from(text+'\0'));}
 const world=0x7000000000n,manager=world+0x1000n,buckets=world+0x2000n,node=world+0x3000n;
 const entities=world+0x4000n,table=world+0x5000n,provider=world+0x6000n;
 q(0x6ee5058n,world);q(0x67ef350n,provider);put(provider+0x225n,[0]);
 const terrain=world+0x8000n,terrainVT=world+0x9000n,physics=world+0xa000n,scenes=world+0xb000n,scene=world+0xc000n;
 q(0x67ef348n,0n);q(provider+0x98n,terrain);q(terrain,terrainVT);q(terrainVT,0x1811e60n);
 q(0x67ef578n,physics);q(physics+0x68n,scenes);q(physics+0x70n,scenes+8n);q(scenes,scene);q(scene,terrainVT);
 q(world+0x190n,manager);q(world+0x78n,entities);q(world+0x2f8n,table);
 q(table+0x78n,world+0x7000n);q(table+0x80n,world+0x7288n);q(table+0x88n,world+0x7288n);
 q(manager+0x98n,buckets);u(manager+0xa0n,1);q(buckets,node);u(node,id);q(node+8n,BigInt(skill.definition));
 raw(BigInt(skill.definition),skill.raw_hex);
 const expression=skill.functions.SelectPositionFunc,header=Buffer.from(expression.header,'hex');
 const frameStart=header.readBigUInt64LE(0x50);raw(BigInt(expression.pointer),expression.header);
 const cells=[];
 for(const frame of expression.frames){
  const fr=Buffer.from(frame.raw,'hex'),address=frameStart+BigInt(frame.index*0x30);put(address,fr);
  for(const [label,offset]of [['conditions',0],['operations',0x18]]){
   const begin=fr.readBigUInt64LE(offset);
   for(const cell of frame[label]){
    const bytes=Buffer.from(cell.raw,'hex'),at=begin+BigInt(cell.index*0x28);put(at,bytes);
    str(bytes.readBigUInt64LE(0),cell.operation_name);
    const args=bytes.readBigUInt64LE(0x10);
    for(const arg of cell.arguments){const b=Buffer.from(arg.raw,'hex');put(args+BigInt(arg.index*16),b);str(b.readBigUInt64LE(8),arg.value);}
    if(label==='conditions'&&cell.index===0)cells.push(at);
   }
  }
 }
 raw(0x1b24350n,'488bc45556574154415541564157488d');raw(0x1b26510n,'40554883ec608339010f297424400f29');
 let results=[1,1],mutate=null;
 const io={read:(p,n)=>Uint8Array.from({length:n},(_,i)=>mem.get(p+BigInt(i))??0),
  call:(va,bytes,cell)=>{calls.push({va,bytes:Buffer.from(bytes),cell});if(mutate)mutate(calls.length);return results[calls.length-1];}};
 return {reader:create(io,0x400000n),io,put,q,u,calls,cells,world,manager,table,node,provider,terrain,terrainVT,physics,scenes,scene,skill,
  results:value=>results=value,mutate:value=>mutate=value};
}
test('actual captured condition cells use original two-pointer ABI and physical XYZ',()=>{
 for(const id of [20200822,20162010,20162022,20162501,20182863,20201310,20182667,20182601,20200743,20201205,20201206,20201208,20201209,20201210,20201211,20201212,20201213,20201214,20201215,20182876,20162610,20162720,20164130,20164140,20182822,20162040,20182790,20201287,20200803,20201281,20201284,20201466,20201577,20201797,20200961]){
  const f=fixture(id),point=[100.25,-200.5,1234];assert.deepEqual(f.reader.query(id,point),{known:true,cylinder_ok:true,summon_ok:true});
  assert.equal(f.calls.length,2);
  for(const [i,c]of f.calls.entries()){
   assert.equal(c.cell,f.cells[i]);assert.equal(c.bytes.length,0x48);assert.equal(c.bytes.readUInt32LE(0),1);
   assert.equal(c.bytes.readBigUInt64LE(8),0n);assert.deepEqual([0x28,0x2c,0x30].map(at=>c.bytes.readFloatLE(at)),point);
  }
  assert.deepEqual(f.calls.map(c=>c.va),[0x1b24350,0x1b26510]);
 }
});
test('picnic props use their own selection limit and original placement predicates',()=>{
 const data=JSON.parse(fs.readFileSync(path.join(__dirname,'../mall/fashion_resources/fashion_picnic_original_actions.json')));
 for(const [id,base] of [[20182877,20201206],[20182878,20200961],[20182885,20201206],[20182886,20201206],[20182887,20182667]]){
  const f=fixture(base),definition=BigInt(f.skill.definition),row=data.rows[id];
  f.u(f.node,id);f.u(definition,id);f.u(definition+0x10cn,row.selection.distanceMax);
  const args=Buffer.from(f.io.read(f.cells[0]+0x10n,8)).readBigUInt64LE();
  for(const [index,arg] of row.functions.SelectPositionFunc.frames[0].conditions[0].arguments.entries()){
   const address=0x7600000000n+BigInt(index*64);
   f.q(args+BigInt(index*16+8),address);f.put(address,Buffer.from(arg.value+'\0'));
  }
  assert.deepEqual(f.reader.query(id,[100,200,3000]),{known:true,cylinder_ok:true,summon_ok:true});
  assert.deepEqual(f.calls.map(c=>[c.va,c.cell]),[[0x1b24350,f.cells[0]],[0x1b26510,f.cells[1]]]);
 }
});
test('the three knight summons call only their original legal-summon predicate',()=>{
 for(const id of [20201911,20201912,20201913]){
  const f=fixture(id),point=[100.25,-200.5,1234];
  f.put(0x1b24350n,[0]);
  assert.deepEqual(f.reader.query(id,point),{known:true,cylinder_ok:null,summon_ok:true});
  assert.deepEqual(f.calls.map(c=>[c.va,c.cell]),[[0x1b26510,f.cells[0]]]);
  assert.deepEqual([0x28,0x2c,0x30].map(at=>f.calls[0].bytes.readFloatLE(at)),point);
  const runtimeCase=runtime(id);
  runtimeCase.f.results([0]);
  runtimeCase.dispatch(runtimeCase.job());runtimeCase.tick();
  assert.deepEqual(runtimeCase.f.calls.map(c=>c.va),[0x1b26510]);
  const result=runtimeCase.out.find(v=>v.kind==='fashion_placement_result');
  assert.equal(result.known,true);assert.equal(result.cylinder_ok,null);assert.equal(result.summon_ok,false);
 }
});
test('original cylinder-only graphs call their exact cell',()=>{
 for(const id of [20182781,20200716,20201311,20200709,20200714,20162407,20182846,20182872,20182662,20182813,20182800,
                  20200902,20200914,20200918,20201591,20201621,20201731,20201736,20201758,20201759,20201760,20201761,20201762,
                  20201813,20201850,1109950])for(const flag of [0,1])for(const answer of [0,1]){
  const f=fixture(id);f.put(f.provider+0x225n,[flag]);f.q(f.world+0x78n,0n);f.q(f.world+0x2f8n,0n);f.results([answer]);
  assert.deepEqual(f.reader.query(id,[100,200,3000]),{known:true,cylinder_ok:!!answer,summon_ok:null});
  assert.equal(f.calls.length,1);assert.equal(f.calls[0].va,0x1b24350);assert.equal(f.calls[0].cell,f.cells[0]);
  assert.equal(f.calls[0].bytes.readBigUInt64LE(8),0n);assert.equal(f.calls[0].bytes.readFloatLE(0x30),3000);
 }
});
test('Wenxin and teeterboard check only their original cylinder conditions',()=>{
 const evidence=JSON.parse(fs.readFileSync(path.join(__dirname,'../learning/wenxin_tree_native_20261119.json')));
 const teeterboard=JSON.parse(fs.readFileSync(path.join(__dirname,'../mall/fashion_resources/teeterboard_placement_original.json')));
 const cases=[...[202207143,202207148].map(id=>[id,evidence.skill_rows[id].fields.SelectPositionFunc.frames[0]]),
              ...[20182624,20182646].map(id=>[id,teeterboard.rooms[id].root.functions.SelectPositionFunc.frames[0]])];
 for(const [id,original] of cases)for(const allowed of [0,1]){
  const f=fixture(20201311);
  f.u(f.node,id);f.u(BigInt(f.skill.definition),id);
  const array=Buffer.from(f.io.read(f.cells[0]+0x10n,8)).readBigUInt64LE();
  for(const [index,arg]of original.conditions[0].arguments.entries()){
   const address=0x7600000000n+BigInt(index*64);
   f.q(array+BigInt(index*16+8),address);
   f.put(address,Buffer.from(arg.value+'\0'));
  }
  f.results([allowed]);
  assert.deepEqual(f.reader.query(id,[100,200,3000]),{known:true,cylinder_ok:!!allowed,summon_ok:null});
  assert.deepEqual(f.calls.map(c=>[c.va,c.cell]),[[0x1b24350,f.cells[0]]]);
 }
});
test('actual terrain receiver and physics manager must exist before original invocation',()=>{
 for(const change of [f=>f.q(f.provider+0x98n,0n),f=>f.q(f.terrain,0n),
  f=>{f.put(f.provider+0x225n,[1]);f.q(0x67ef578n,0n);},
  f=>{f.put(f.provider+0x225n,[1]);f.q(f.physics+0x70n,f.scenes-8n);}]){
  const f=fixture(20162407);change(f);assert.throws(()=>f.reader.query(20162407,[1,2,3]));assert.equal(f.calls.length,0);
 }
});
test('alternate terrain receiver and valid empty physics scene retain exact native boolean',()=>{
 let f=fixture(20200902);const alt=f.world+0xd000n;f.q(0x67ef348n,alt);f.q(alt+0x38n,f.terrain);f.q(f.provider+0x98n,0n);
 assert.equal(f.reader.query(20200902,[1,2,3]).cylinder_ok,true);
 f=fixture(20200914);f.put(f.provider+0x225n,[1]);f.q(f.physics+0x68n,0n);f.q(f.physics+0x70n,0n);f.results([0]);
 assert.deepEqual(f.reader.query(20200914,[1,2,3]),{known:true,cylinder_ok:false,summon_ok:null});
});
test('original false results remain false for both terrain provider branches',()=>{
 for(const flag of [0,1])for(const result of [[0,1],[1,0],[0,0]]){
  const f=fixture();f.put(f.provider+0x225n,[flag]);f.results(result);
  assert.deepEqual(f.reader.query(20200822,[1,2,3]),{known:true,cylinder_ok:!!result[0],summon_ok:!!result[1]});
 }
});
test('wrong native signature never calls a callback',()=>{
 const f=fixture();f.put(0x1b24350n,[0x90]);assert.throws(()=>f.reader.query(20200822,[1,2,3]),/build mismatch/);assert.equal(f.calls.length,0);
});
test('missing world, missing loaded NPC definitions and corrupt hash are unknown',()=>{
 for(const change of [f=>f.q(0x6ee5058n,0n),f=>f.q(f.table+0x78n,0n),f=>f.u(f.manager+0xa0n,0)]){
  const f=fixture();change(f);assert.throws(()=>f.reader.query(20200822,[1,2,3]));assert.equal(f.calls.length,0);
 }
});
test('wrong original parameter, negation and selector are rejected',()=>{
 for(const change of [f=>{const a=Buffer.from(f.io.read(f.cells[0]+0x10n,8)).readBigUInt64LE();f.q(a,1n);},
  f=>{const p=Buffer.from(f.io.read(f.cells[0]+0x28n,8)).readBigUInt64LE();f.put(p,Buffer.from('Bad\0'));},
  f=>f.u(BigInt(skill.definition)+0xb8n,5)]){
  const f=fixture();change(f);assert.throws(()=>f.reader.query(20200822,[1,2,3]));assert.equal(f.calls.length,0);
 }
});
test('resource mutation during callback discards the observation',()=>{
 const f=fixture();f.mutate(()=>f.q(0x6ee5058n,f.world+0x100n));
 assert.throws(()=>f.reader.query(20200822,[1,2,3]),/source changed/);assert.equal(f.calls.length,1);
});
test('cyclic lookup and unsupported skill cannot become successful placement',()=>{
 const f=fixture();f.u(f.node,99);f.q(f.node+16n,f.node);assert.throws(()=>f.reader.query(20200822,[1,2,3]),/chain bounds/);
 assert.throws(()=>fixture().reader.query(20200823,[1,2,3]),/Unsupported/);
});
test('non-boolean native result and malformed physical coordinates are rejected',()=>{
 const f=fixture();f.results([2,1]);assert.throws(()=>f.reader.query(20200822,[1,2,3]),/boolean result/);
 for(const p of [[NaN,1,2],[Infinity,1,2],[true,1,2],[1,2],[-2147483648,0,0]])assert.throws(()=>position(p));
});
function runtime(id=20200822){
 const vm=require('node:vm'),f=fixture(id),handlers=new Map(),out=[];
 let active={scene:'a'.repeat(32),actor:'281475032260659',map_id:10001},ticks=0,next=0x7100000000n;
 let samplePoint=[100,200,1234],sampleSequence=0;
 class Pointer{
  constructor(address){this.address=BigInt(address);}
  add(value){return new Pointer(this.address+BigInt(value));}
  toString(){return '0x'+this.address.toString(16);}
  readByteArray(n){return Uint8Array.from(f.io.read(this.address,n)).buffer;}
  writeByteArray(bytes){f.put(this.address,bytes);}
 }
 const sandbox={Process:{getModuleByName:name=>{assert.equal(name,'WuXia_Client_dx12.exe');return {base:new Pointer(0x400000n)};}},
  ptr:address=>new Pointer(address),Memory:{alloc:n=>{assert.equal(n,0x48);const p=new Pointer(next);next+=0x1000n;return p;}},
  NativeFunction:function(address,type,args){
   assert.equal(type,'uint8');assert.equal(JSON.stringify(args),JSON.stringify(['pointer','pointer']));
   return (scratch,cell)=>f.io.call(Number(address.address),f.io.read(scratch.address,0x48),cell.address);
  },recv:(type,callback)=>handlers.set(type,callback),send:payload=>out.push(JSON.parse(JSON.stringify(payload))),
  __offlineNpcTerrainTick:()=>ticks++,__offlineNpcTerrainPlacementContext:()=>active,
  __offlineNpcTerrainPlacementSample:()=>({...active,physical_position:samplePoint.slice(),placement_sequence:++sampleSequence})};
 const ctx=vm.createContext(sandbox);
 for(const name of ['fashion_placement_query.js','fashion_placement_bridge.js'])vm.runInContext(fs.readFileSync(path.join(__dirname,name),'utf8'),ctx);
 return {f,out,job:(id='1'.repeat(32))=>({scene:'a'.repeat(32),actor:'281475032260659',map_id:10001,
  request_id:id,skill_id:f.skill.id,position:[100,200,1234]}),
  dispatch:job=>handlers.get('fashion_placement_query')({payload:job}),tick:()=>sandbox.__offlineNpcTerrainTick(),
  context:value=>active=value,ticks:()=>ticks,sample:value=>samplePoint=value,
  sampleCount:()=>sampleSequence,sampleHook:value=>sandbox.__offlineNpcTerrainPlacementSample=value};
}
test('actual runtime wrapper calls the two native ABIs once per original tick',()=>{
 for(const id of [20200822,20162010,20162022,20182863,20201310,20182667,20182601]){
  const r=runtime(id);r.f.results([1,1,1,1]);r.sample([0,0,0]);r.dispatch(r.job());r.dispatch(r.job('2'.repeat(32)));
  assert.equal(r.f.calls.length,0);r.tick();assert.equal(r.f.calls.length,2);assert.equal(r.ticks(),1);
  r.tick();assert.equal(r.f.calls.length,4);assert.equal(r.out.filter(v=>v.kind==='fashion_placement_result').length,2);
  assert.equal(r.f.calls[0].cell,r.f.cells[0]);assert.equal(r.f.calls[0].bytes.readFloatLE(0x30),1234);
 }
});
test('runtime retains original false while resource absence is explicitly unknown',()=>{
 let r=runtime();r.f.results([0,1]);r.dispatch(r.job());r.tick();let result=r.out.find(v=>v.kind==='fashion_placement_result');
 assert.equal(result.known,true);assert.equal(result.cylinder_ok,false);assert.equal(result.summon_ok,true);
 r=runtime();r.f.q(0x6ee5058n,0n);r.dispatch(r.job());r.tick();result=r.out.find(v=>v.kind==='fashion_placement_result');
 assert.equal(result.known,false);assert.equal(result.cylinder_ok,null);assert.equal(r.f.calls.length,0);
});
test('runtime rejects malformed jobs and drops queries after source scope changes',()=>{
 const r=runtime();r.dispatch({...r.job(),skill_id:20200823});r.tick();assert.equal(r.f.calls.length,0);
 r.dispatch(r.job());r.context({scene:'b'.repeat(32),actor:'281475032260659',map_id:10001});r.tick();
 assert.equal(r.f.calls.length,0);assert.equal(r.out.filter(v=>v.kind==='fashion_placement_result').length,0);
});
test('actual self runtime wrapper reports one predicate and never invokes the summon callback',()=>{
 for(const id of [20162407,20182781,20182800,20201592,20201621,20201632,20201731,20201736,20201758,20201759,20201850]){
  const r=runtime(id);r.dispatch(r.job());r.tick();
  const result=r.out.find(v=>v.kind==='fashion_placement_result');
  assert.equal(result.known,true);assert.equal(result.cylinder_ok,true);assert.equal(result.summon_ok,null);
  assert.equal(r.f.calls.length,1);assert.equal(r.f.calls[0].va,0x1b24350);
  assert.equal(result.sample_sequence,2);assert.equal(r.sampleCount(),2);
 }
});
test('selected-player cylinders use the requested target pivot and echo its identity',()=>{
 for(const id of [20182663,20201218,20201677,20182836,20162400,332000050,332000140,
                  20201737,20201738,20201739,20201740,20201741,20201742,20201743,20201744,20201745,20201746,
                  20201748,20201749,20201750,20201751,20201752,20201753,20201754,20201755,20201756,20201757]){
  const r=runtime(id),job=r.job();
  r.sample([20,30,1500]);
  r.dispatch(job);r.dispatch({...job,target_actor:job.actor});r.tick();
  assert.equal(r.f.calls.length,0);
  const target='281475032260660';
  r.dispatch({...job,target_actor:target});r.tick();
  assert.deepEqual(r.f.calls.map(v=>v.va),[0x1b24350]);
  assert.deepEqual([0x28,0x2c,0x30].map(at=>r.f.calls[0].bytes.readFloatLE(at)),job.position);
  const result=r.out.find(v=>v.kind==='fashion_placement_result');
  assert.equal(result.known,true);assert.equal(result.cylinder_ok,true);assert.equal(result.summon_ok,null);
  assert.equal(result.target_actor,target);assert.equal(result.sample_sequence,2);
 }
});
test('self summons bracket both native predicates with the same fresh origin',()=>{
 for(const id of [20200743,20201205,20201211,20201481])for(const summon of [0,1]){
  const r=runtime(id);r.f.results([1,summon]);r.dispatch(r.job());r.tick();
  const result=r.out.find(v=>v.kind==='fashion_placement_result');
  assert.deepEqual(r.f.calls.map(v=>v.va),[0x1b24350,0x1b26510]);
  assert.equal(result.known,true);assert.equal(result.cylinder_ok,true);
  assert.equal(result.summon_ok,!!summon);assert.equal(result.sample_sequence,2);
 }
 const r=runtime(20200743);
 r.f.mutate(count=>{if(count===2)r.sample([101,200,1234]);});
 r.dispatch(r.job());r.tick();
 const result=r.out.find(v=>v.kind==='fashion_placement_result');
 assert.equal(result.known,false);assert.equal(result.summon_ok,null);
 assert.equal(r.f.calls.length,2);
});
test('self query forces actual origin before the callback instead of accepting the 200ms cached point',()=>{
 const r=runtime(20162407);r.dispatch(r.job());r.sample([101,200,1234]);r.tick();
 const result=r.out.find(v=>v.kind==='fashion_placement_result');
 assert.equal(result.known,false);assert.equal(result.cylinder_ok,null);assert.equal(r.f.calls.length,0);
});
test('self movement during native observation or missing fresh position cannot grant',()=>{
 let r=runtime(20162407);r.f.mutate(()=>r.sample([101,200,1234]));r.dispatch(r.job());r.tick();
 assert.equal(r.out.find(v=>v.kind==='fashion_placement_result').known,false);assert.equal(r.f.calls.length,1);
 r=runtime(20162407);r.sampleHook(undefined);r.dispatch(r.job());r.tick();
 assert.equal(r.out.find(v=>v.kind==='fashion_placement_result').known,false);assert.equal(r.f.calls.length,0);
});
