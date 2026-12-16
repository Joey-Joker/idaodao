'use strict';
const assert=require('node:assert/strict');
const {createLifecycle}=require('./npc/repair_talk_exit.js');
function fixture(){
 let state={world:'world1',player:'player1',available:true,validPlayer:true,validTalkState:true,mainState:8};
 const calls=[],events=[];
 const life=createLifecycle({current:()=>state&&{...state},release:c=>{calls.push(c);state.mainState=3;},emit:e=>events.push(e)});
 return {life,calls,events,get state(){return state;},set state(v){state=v;},start(npc='npc1'){const t=life.begin(npc,0);life.begun(t);}};
}
{
 const f=fixture();f.start();const t=f.life.ending('npc1');
 assert.equal(f.calls.length,0,'must wait for original CEF onLeave');
 f.life.ended(t);assert.equal(f.calls.length,1);assert.equal(f.state.mainState,3);
 f.state.mainState=8;f.life.ended(t);f.life.ended(f.life.ending('npc1'));assert.equal(f.calls.length,1,'duplicate CEF has no effect');
}
{
 const f=fixture();f.life.ended(f.life.ending('npc1'));assert.equal(f.calls.length,0,'no captured CE5 session');
 f.start();f.life.ended(f.life.ending('other'));assert.equal(f.calls.length,0,'different NPC');
 f.life.ended(f.life.ending('npc1'));assert.equal(f.calls.length,1,'other NPC did not consume session');
}
for(const mutation of [s=>s.player='player2',s=>s.world='world2',s=>s.mainState=4,s=>s.available=false,s=>s.validPlayer=false,s=>s.validTalkState=false]){
 const f=fixture();f.start();const t=f.life.ending('npc1');mutation(f.state);f.life.ended(t);assert.equal(f.calls.length,0,'identity/state gate');
}
{
 const f=fixture();f.start();const t=f.life.ending('npc1');f.life.invalidate('scene_enter_request');f.life.ended(t);assert.equal(f.calls.length,0,'scene switch');
}
{
 const f=fixture();f.start();const old=f.life.ending('npc1');f.start('npc2');f.life.ended(old);assert.equal(f.calls.length,0,'newer talk supersedes in-flight CEF');
 f.life.ended(f.life.ending('npc2'));assert.equal(f.calls.length,1);
}
{
 const f=fixture();const t=f.life.begin('npc1',0);f.life.invalidate('scene_enter_request');f.life.begun(t);
 f.life.ended(f.life.ending('npc1'));assert.equal(f.calls.length,0,'CE5 across scene switch');
 f.life.begun(f.life.begin('npc1',-1));f.life.ended(f.life.ending('npc1'));assert.equal(f.calls.length,0,'failed CE5');
}
console.log('NPC talk exit: original-consumer ordering, repeat, NPC, identity, scene and state guards passed.');
