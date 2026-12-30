'use strict';
// Dependency-injected native model only, never a live client or native call.
const assert=require('node:assert/strict'),path=require('node:path');
const u=require(path.resolve(__dirname,'../../identity_supply_ui_hooks.js'));
const fs=require('node:fs'),crypto=require('node:crypto');
let tests=0;
function test(name,fn){fn();tests++;process.stdout.write('ok '+name+'\n');}
function fixture(change={}){
 let now=10000,main=true,appends=0,refreshes=0,released=0;
 const native={actor:'281475032260659',scene:'a'.repeat(32),map_id:10011,npc:'900100001',shop_id:3023,cohort:'world:1:table:1',alive:true,ready:true};
 const context={actor:native.actor,scene:native.scene,map_id:native.map_id,npc:native.npc,shop_id:3023,revision:'b'.repeat(64),issued_at_ms:now,expires_at_ms:now+2000,notice_queued_verified:true,caption_verified:false};
 const sources=new Map(u.RULES.map(r=>[r.shelf_id,{shelf_id:r.shelf_id,template_id:r.template_id,money_type:r.source_money,
  cost_param1:r.source_price,cost_range:r.source_range,item_cost_ids:[...r.item_cost_ids],shop_ids:[...r.shop_ids],
  raw_source_sha:r.raw_source_sha,bound:r.source_bound,pack_num:1,other_costs_empty:true,conditions_empty:true,source_id:'source:'+r.shelf_id}]));
 const original=Array.from({length:13},(_,i)=>({shelf_id:100+i,source_id:'original:'+i,shop_id:3023}));
 let members=structuredClone(original);
 const adapter={current:()=>({...native}),mainThread:()=>main,guardABI:()=>!change.badABI,
  readSource:id=>{if(change.readThrows)throw Error('source read');return structuredClone(sources.get(id));},
  inspectCache:()=>({cohort:native.cohort,members:structuredClone(members)}),
  prepareShadow:(source,rule,label)=>({shelf_id:rule.shelf_id,source_id:source.source_id,shadow_id:'shadow:'+rule.shelf_id,money_type:1,price:rule.price,cost_range:0,item_cost_ids:[],label}),
  append:(cache,shadow,rule)=>{if(change.failAppend===appends+1)throw Error('append injected');appends++;members.push({shelf_id:rule.shelf_id,source_id:shadow.shadow_id,shop_id:3023});return true;},
  refresh:()=>{refreshes++;return !change.failRefresh;},label:(cache,label)=>label===u.LABEL&&!change.labelUnproven,
  restoreOwnedTail:(cache,before,shadows)=>{if(change.refuseRestore)return false;
   assert.deepEqual(members.slice(0,before.length),before);
   assert(members.slice(before.length).every((m,i)=>m.source_id===shadows[i].shadow_id));members=structuredClone(before);return true;},
  referencesAny:shadows=>members.some(m=>shadows.some(s=>m.source_id===s.shadow_id)),release:()=>{released++;},
 };
 const events=[],engine=u.createCandidate({adapter,clock:()=>now,emit:e=>events.push(e)});
 return {engine,adapter,context,native,sources,original,events,get members(){return members;},
  counts:()=>({appends,refreshes,released}),advance:n=>{now+=n;},thread:v=>{main=v;}};
}
test('strict fixed price and no4156 route',()=>{
 assert.equal(u.RULES.find(r=>r.shelf_id===2225).price,5000);assert.equal(u.RULES.find(r=>r.shelf_id===2225).daily,10);
 assert(!u.RULES.some(r=>r.shelf_id===4156));assert.equal(u.ABI.append.va,0x32f3000);assert.equal(u.ABI.caption_consumer,null);
});
test('all four actual captured original definitions and bound0 rod validate',()=>{
 const old=JSON.parse(fs.readFileSync(path.join(__dirname,'activity_resources_20261101_101219.json'),'utf8')).snapshot.identity_supplies.rows;
 const escort=JSON.parse(fs.readFileSync(path.join(__dirname,'activity_resources_20261101_175115.json'),'utf8')).snapshot.escort_supplies.shelves.rows;
 for(const r of u.RULES){const captured=(r.shelf_id===2225?escort:old).find(x=>x.source.shelf_id===r.shelf_id);assert(captured);
  const s=captured.source,c=s.costs[0],raw=Buffer.from(captured.raw,'hex');
  const actual={shelf_id:s.shelf_id,template_id:s.item_id,money_type:c.money_type,cost_param1:c.cost_param1,cost_range:c.cost_range,
   item_cost_ids:c.cost_param2,shop_ids:s.shop_ids,bound:s.bound,pack_num:s.pack_num,source_id:'actual:'+s.shelf_id,
   raw_source_sha:crypto.createHash('sha256').update(raw).digest('hex'),
   other_costs_empty:s.costs.slice(1).every(v=>v.money_type===0&&v.cost_param1===0&&v.cost_param2.length===0),
   conditions_empty:s.show_condition===''&&s.buy_condition===''&&s.time_limit_condition===0&&s.confirm_condition===''};
  assert.equal(u.validSource(actual,r),true,'actual shelf '+r.shelf_id);assert.equal(raw.readInt32LE(0x120),r.source_bound);
 }
 assert.equal(u.RULES.find(r=>r.shelf_id===4022).source_bound,0);
});
test('no context no main thread no native mutations',()=>{
 const f=fixture();assert.equal(f.engine.tick().ready,false);f.engine.setContext(f.context);f.thread(false);
 assert.equal(f.engine.tick().ready,false);assert.equal(f.counts().appends,0);assert.deepEqual(f.members,f.original);
});
test('scope actor npc map shop and TTL rejected',()=>{
 for(const patch of[{actor:'2'},{npc:'3'},{map_id:10012},{shop_id:4063},{scene:'c'.repeat(32)},{expires_at_ms:20000},{extra:1},{notice_queued_verified:false},{caption_verified:true}]){
  const f=fixture();assert.equal(f.engine.setContext({...f.context,...patch}),false);assert.equal(f.engine.tick().ready,false);assert.equal(f.counts().appends,0);
 }
 const f=fixture();f.engine.setContext(f.context);f.advance(2000);assert.equal(f.engine.tick().ready,false);assert.equal(f.counts().appends,0);
});
test('source hash currency param vectors membership mismatch rejected',()=>{
 for(const patch of[{raw_source_sha:'0'.repeat(64)},{money_type:19},{cost_param1:80},{item_cost_ids:[]},{shop_ids:[4063]},{bound:0},{conditions_empty:false}]){
  const f=fixture();Object.assign(f.sources.get(2225),patch);f.engine.setContext(f.context);
  assert.equal(f.engine.tick().ready,false);assert.equal(f.counts().appends,0);assert.deepEqual(f.members,f.original);
 }
});
test('append four with original13 intact; repeated ticks never duplicate',()=>{
 const f=fixture();f.engine.setContext(f.context);const r=f.engine.tick();assert.equal(r.ready,true);assert.equal(r.live_screen_verified,false);
 assert.deepEqual(f.members.slice(0,13),f.original);assert.equal(f.members.length,17);assert.equal(f.counts().appends,4);
 assert.equal(f.engine.tick().already_ready,true);assert.equal(f.counts().appends,4);
 const found=f.engine.lookup(2225,'source:2225',0x191b754);assert(found);assert.equal(found.price,5000);
 assert.equal(f.engine.lookup(2225,'source:2225',0x1234),null);assert.equal(f.engine.lookup(4156,'source:4156',0x191b754),null);
 assert.equal(f.engine.lookup(2225,'other',0x191b754),null);
});
test('partial append failure rolls back preserving original13',()=>{
 const f=fixture({failAppend:3});f.engine.setContext(f.context);assert.equal(f.engine.tick().ready,false);
 assert.equal(f.counts().appends,2);assert.deepEqual(f.members,f.original);assert.equal(f.engine.status().active,false);
});
test('notice ACK adapter refusal never reports ready and rolls back',()=>{
 const f=fixture({labelUnproven:true});f.engine.setContext(f.context);assert.equal(f.engine.tick().ready,false);
 assert.deepEqual(f.members,f.original);assert(!f.events.some(e=>e.reason==='candidate_ready'));
});
test('expiry revoke lookup immediate; cleanup only next main tick',()=>{
 const f=fixture();f.engine.setContext(f.context);assert(f.engine.tick().ready);f.engine.revoke();
 assert.equal(f.engine.lookup(2225,'source:2225',0x191b754),null);f.thread(false);assert.equal(f.engine.tick().ready,false);assert.equal(f.members.length,17);
 f.thread(true);assert.equal(f.engine.tick().ready,false);assert.deepEqual(f.members,f.original);assert.equal(f.counts().released,1);
});
test('source changes revoke and rollback no stale ready',()=>{
 const f=fixture();f.engine.setContext(f.context);assert(f.engine.tick().ready);f.sources.get(2225).money_type=19;
 assert.equal(f.engine.lookup(2225,'source:2225',0x191b754),null);assert.equal(f.engine.tick().ready,false);assert.deepEqual(f.members,f.original);
});
test('failed restore pins shadows; never pretends ready',()=>{
 const f=fixture({failRefresh:true,refuseRestore:true});f.engine.setContext(f.context);assert.equal(f.engine.tick().ready,false);
 assert.equal(f.engine.status().phase,'poisoned');assert.equal(f.engine.status().pinned_cohorts,1);
 assert.equal(f.counts().released,0);assert.equal(f.engine.tick().ready,false);assert.equal(f.counts().appends,4);
});
test('lookup adapter errors never escape native interceptor',()=>{
 const change={},f=fixture(change);f.engine.setContext(f.context);assert(f.engine.tick().ready);change.readThrows=true;
 assert.equal(f.engine.lookup(2225,'source:2225',0x191b754),null);assert.equal(f.engine.status().phase,'revoked');
});
test('cohort required; scope disappearing between probes fails closed',()=>{
 const f=fixture();delete f.native.cohort;assert.equal(f.engine.setContext(f.context),false);
 const g=fixture();assert(g.engine.setContext(g.context));let reads=0;
 g.adapter.current=()=>++reads===1?{...g.native}:null;
 assert.equal(g.engine.tick().ready,false);assert.equal(g.counts().appends,0);
});
test('pointer identity changes revoke; non-main lookup denied',()=>{
 const f=fixture();f.engine.setContext(f.context);assert(f.engine.tick().ready);f.thread(false);
 assert.equal(f.engine.lookup(2225,'source:2225',0x191b754),null);f.thread(true);
 f.sources.get(2225).source_id='source:new-address';assert.equal(f.engine.tick().ready,false);
 assert.deepEqual(f.members,f.original);
});
process.stdout.write(tests+' candidate model tests passed; no live/native verification\n');
