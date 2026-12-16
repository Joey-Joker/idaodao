'use strict';
const assert=require('node:assert/strict');
const bridge=require('../../native_fumo_entry_bridge.js');
const {V,GUARDS,LABEL_KEY,createBridge,install,bootstrap,entryPlan}=bridge;
const scope={actor:'281474976711315',scene:'session:scene',map_id:10001,world:'world1',player:'player1'};
function fake(){
 const calls=[],logs=[],listeners=[],env={calls,logs,listeners,scope:{...scope},thread:5,guardFail:false,ready:true,
  nativeHost:{},nativeBase:'0x140000000',flush(){},
  codeBytes(va){return this.guardFail?'00':GUARDS.find(g=>g[0]===va)[1];},
  log(v){logs.push(v);},threadId(){return this.thread;},
  owner(){return {ok:this.ready,scope:{...this.scope},reason:'not_ready'};},
  checkCall(panel,call){calls.push('check');assert.equal(panel,'parent');assert.equal(call.root,'parent+a0');assert.equal(call.argc,1);assert.equal(call.method,'SetButtonBarFilter');},
  readIds(array){calls.push('read');return array.map(v=>v.title_id);},
  localize(key){calls.push('localize');assert.equal(key,LABEL_KEY);return '天心铸';},
  append(panel,array,index,label,beforeWrite){calls.push('construct');assert.equal(label,'天心铸');assert.equal(index,array.length);beforeWrite();calls.push('append');array.push({title_id:5,label});},
  attach(va,cb){calls.push('attach');const listener={va,cb,detached:false,detach(){this.detached=true;}};listeners.push(listener);return listener;}
 };return env;
}
const original=(include8=false)=>[1,6,7,...(include8?[8]:[])].map(id=>({title_id:id,label:'native:'+id}));
const call=array=>({caller:V.callerReturn,root:'parent+a0',method:'SetButtonBarFilter',argc:1,array});
let tests=0;
function test(name,fn){fn();tests++;console.log('PASS',name);}
test('original list + Fumo preserves references, order, equipment-gated8 and repeated opens',()=>{
 for(const include8 of [false,true]){
  const e=fake(),b=createBridge(e),a=original(include8),prefix=a.slice(),ticket=b.beginBuilder('parent');
  assert.deepEqual(b.invoke(call(a)),{ok:true,duplicate:false});
  assert.deepEqual(a.map(v=>v.title_id),include8?[1,6,7,8,5]:[1,6,7,5]);
  prefix.forEach((v,i)=>assert.equal(a[i],v));
  assert.deepEqual(e.calls,['check','read','localize','construct','append','read']);
  assert.deepEqual(b.invoke(call(a)),{ok:true,duplicate:true});
  assert.equal(e.calls.filter(v=>v==='append').length,1);
  b.endBuilder(ticket);assert.equal(b.invoke(call(original())).reason,'unrelated_call');
  const next=b.beginBuilder('parent'),newArray=original(include8);assert.equal(b.invoke(call(newArray)).ok,true);b.endBuilder(next);
  assert.equal(e.logs.filter(v=>v.kind==='fumo_entry_bridge_entry_appended').length,2);
  assert.equal(e.logs[0].runtime_ui_verified,false);
 }
});
test('unowned/unready/wrong caller/root/argc reject without append',()=>{
 const e=fake(),b=createBridge(e),a=original();assert.equal(b.invoke(call(a)).ok,false);
 e.ready=false;assert.equal(b.beginBuilder('parent'),null);e.ready=true;
 b.beginBuilder('parent');assert.equal(b.invoke({...call(a),caller:0x123}).reason,'unrelated_call');
 assert.equal(b.invoke({...call(a),root:'foreign'}).ok,false);assert.equal(b.disabled(),true);
 assert(!e.calls.includes('append'));
 const x=fake(),c=createBridge(x);c.beginBuilder('parent');assert.equal(c.invoke({...call(original()),argc:2}).ok,false);assert(!x.calls.includes('append'));
});
test('scope and original-thread boundaries',()=>{
 for(const key of ['actor','scene','map_id','world','player']){
  const e=fake(),b=createBridge(e);b.beginBuilder('parent');e.scope[key]=key==='map_id'?10002:'other';
  assert.equal(b.invoke(call(original())).reason,'scope_changed');assert(!e.calls.includes('append'));
 }
 const e=fake(),b=createBridge(e);b.beginBuilder('parent');e.thread=6;
 assert.equal(b.invoke(call(original())).reason,'unrelated_call');assert(!e.calls.includes('append'));
});
test('scope changed during object construction refuses write',()=>{
 const e=fake();e.append=function(p,a,i,l,before){this.scope.map_id=10002;before();throw Error('must_not_reach');};
 const b=createBridge(e);b.beginBuilder('parent');assert.equal(b.invoke(call(original())).ok,false);assert(b.disabled());assert(!e.calls.includes('append'));
});
test('guards/changed list/localization/member and append failure never report success',()=>{
 const cases=[
  e=>{e.guardFail=true;},
  e=>{e.readIds=()=>[1,7];},
  e=>{e.readIds=()=>[1,6,7,7];},
  e=>{e.localize=()=>LABEL_KEY;},
  e=>{e.localize=()=>'';},
  e=>{e.append=()=>{throw Error('GFx_new_tab_members');};},
  e=>{e.append=()=>{};}
 ];
 for(const setup of cases){const e=fake(),b=createBridge(e);setup(e);b.beginBuilder('parent');assert.equal(b.invoke(call(original())).ok,false);assert(b.disabled());assert(!e.logs.some(v=>v.kind==='fumo_entry_bridge_entry_appended'));}
});
test('reentrant call cannot append twice; end old ticket cannot clear another builder',()=>{
 const e=fake(),b=createBridge(e);let nested;
 const append=e.append;e.append=function(p,a,i,l,f){nested=b.invoke(call(a));append.call(this,p,a,i,l,f);};
 const first=b.beginBuilder('parent');assert.equal(b.beginBuilder('parent'),null);
 const a=original();assert(b.invoke(call(a)).ok);assert.equal(nested.reason,'invoke_reentry');
 b.endBuilder(first);const second=b.beginBuilder('parent');b.endBuilder(first);assert(b.invoke(call(original())).ok);b.endBuilder(second);
});
test('guard failure zero attach; successful install only two original hooks',()=>{
 const e=fake();e.guardFail=true;assert.throws(()=>install(e),/code_guard/);assert.equal(e.listeners.length,0);assert.equal(e.calls.length,0);
 e.guardFail=false;install(e);assert.deepEqual(e.listeners.map(x=>x.va),[V.builder,V.invoke]);
 const cb=e.listeners[0].cb,context={};cb.onEnter.call(context,['parent']);e.callInfo=(self,args)=>args[0];
 const a=original();e.listeners[1].cb.onEnter.call({},[call(a)]);assert.equal(a.length,4);cb.onLeave.call(context);
});
test('partial hook installation detaches builder',()=>{
 const e=fake(),attach=e.attach;e.attach=function(va,cb){if(va===V.invoke)throw Error('attach_failed');return attach.call(this,va,cb);};
 assert.throws(()=>install(e),/attach_failed/);assert(e.listeners[0].detached);
});
test('bounded unpack retry does not call native or attach until signatures are ready',()=>{
 const e=fake(),queue=[];e.guardFail=true;const state=bootstrap(e,(fn,delay)=>{assert.equal(delay,100);queue.push(fn);});
 assert.equal(state.attempts(),1);assert.equal(e.calls.length,0);e.guardFail=false;queue.shift()();
 assert(state.done());assert.equal(e.listeners.length,2);assert.equal(queue.length,0);
 const x=fake(),pending=[];x.guardFail=true;const timeout=bootstrap(x,fn=>pending.push(fn));
 while(pending.length)pending.shift()();assert(timeout.done());assert.equal(timeout.attempts(),900);assert.equal(x.calls.length,0);assert.equal(x.logs[0].kind,'fumo_entry_bridge_unavailable');
});
test('plan rejects unknown/duplicate list and skips pre-existing5',()=>{
 assert.deepEqual(entryPlan([1,6,7,5]),{append:false});assert.throws(()=>entryPlan([0,1,6,7]));assert.throws(()=>entryPlan([1,6,7,7]));
});
console.log('TOTAL',tests);
