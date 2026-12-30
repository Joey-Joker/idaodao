'use strict';
const assert=require('node:assert/strict');
const {validContext,validDamageJob,makePlayerSample}=require('./npc/terrain_bridge.js');
const context={scene:'scene1',actor:'281474976727841',map_id:10001};
assert(validContext(context));
assert.equal(validContext({...context,actor:'18446744073709551616'}),false);
assert.equal(validContext({...context,actor:'0'}),false);
assert.equal(validContext({...context,actor:123}),false);
assert.equal(makePlayerSample(context,'other',[1,2,3],2,0),null);
assert.equal(makePlayerSample(context,context.actor,[NaN,2,3],2,0),null);
assert.equal(makePlayerSample(context,context.actor,[1,2,3],3,0),null);
assert.equal(makePlayerSample(context,context.actor,[2147483648,2,3],2,0),null);
assert.deepEqual(makePlayerSample(context,context.actor,[269465.5,362800.75,11189.5],2,0),{
 kind:'npc_player_sample',...context,position:[269465,362800,5594,0],physical_position:[269465.5,362800.75,11189.5],z_factor:2
});
assert.deepEqual(makePlayerSample(context,context.actor,[-1.9,-2.1,-6.9],2,1).position,[-1,-2,-3,1]);
assert.deepEqual(makePlayerSample(context,context.actor,[1,2,3.9],1,255).position,[1,2,3,255]);
for(const layer of [undefined,null,true,-1,256,1.5,'1',NaN])
 assert.equal(makePlayerSample(context,context.actor,[1,2,3],2,layer),null);
const hit={target:'562949953425775',amount:1967,critical:false};
assert(validDamageJob({...context,hits:[hit]},context));
assert(!validDamageJob({...context,scene:'stale',hits:[hit]},context));
assert(!validDamageJob({...context,hits:[{...hit,amount:0}]},context));
assert(!validDamageJob({...context,hits:[{...hit,target:'18446744073709551616'}]},context));
console.log('NPC player sample: identity, range and height-scale conversion passed.');
