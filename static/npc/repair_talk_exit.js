// Offline CEF lifecycle repair, applied only after the original consumer returns.
// No direct state writes, UI calls, packet fabrication or actor creation.
// Original CE5 success calls ManPlayer::SetState(1,STATE_TALK=8). Original CEF
// only hides the matching NPC panel; offline missing follow-up leaves state8.
(function () {
 'use strict';
 function createLifecycle(deps) {
  let epoch=0,serial=0,session=null,inFlight=null,busy=false;
  const same=(a,b)=>a&&b&&a.world===b.world&&a.player===b.player;
  const talking=c=>c&&c.available&&c.mainState===8&&c.validPlayer&&c.validTalkState;
  function invalidate(reason) {
   epoch++;session=null;inFlight=null;
   if(deps.emit)deps.emit({kind:'npc_talk_exit_invalidated',reason});
  }
  return {
   invalidate,
   begin(npc,error) {
    // A newer CE5 supersedes the previous conversation, including failed CE5.
    serial++;session=null;inFlight=null;
    if(error!==0)return null;
    const before=deps.current();
    return before?{npc,before,epoch,serial}:null;
   },
   begun(ticket) {
    if(!ticket||ticket.epoch!==epoch||ticket.serial!==serial)return;
    const current=deps.current();
    if(!same(ticket.before,current)||!talking(current))return;
    session={npc:ticket.npc,identity:current,epoch,serial};
    if(deps.emit)deps.emit({kind:'npc_talk_exit_session',npc:ticket.npc,player:current.player});
   },
   ending(npc) {
    if(!session||session.npc!==npc)return null;
    const ticket=session;
    session=null;inFlight=ticket; // Consume before original CEF: repeat-safe.
    return ticket;
   },
   ended(ticket) {
    if(!ticket||inFlight!==ticket||busy)return;
    inFlight=null;
    if(ticket.epoch!==epoch||ticket.serial!==serial)return;
    const current=deps.current();
    if(!same(ticket.identity,current)||!talking(current))return;
    busy=true;
    try {
     deps.release(current); // Proven original native setter, never write E3C.
     const after=deps.current();
     if(deps.emit)deps.emit({kind:'npc_talk_exit_released',npc:ticket.npc,player:current.player,
      from_state:8,to_state:after&&same(current,after)?after.mainState:null});
    } finally {busy=false;}
   }
  };
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={createLifecycle};return;}
 if(globalThis.__offlineNpcTalkExitInstalled)return;
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const guards=[
  [0x1d1bc70,'488bc455574156488bec4883ec6048c7'], // CE5, arg0 decoded selector+body
  [0x1d1bfd0,'40534883ec20488bd9488b0df84dad04'], // CEF, arg0 decoded selector+body
  [0x1a708e0,'48895c2408574883ec20418bd8488bf9'], // ManPlayer virtual388
  [0x1e9e1b0,'4055535657415441564157488bec4883'], // NPC dialog Show(bool)
  [0x1d4f150,'8954241055565741564157488bec4883']  // Request sender, arg1 mid
 ];
 const bytes=p=>Array.from(new Uint8Array(p.readByteArray(16))).map(v=>v.toString(16).padStart(2,'0')).join('');
 for(const [va,expected] of guards){
  const actual=bytes(at(va));
  if(actual!==expected){send({kind:'npc_talk_exit_guard_failed',address:'0x'+va.toString(16),expected,actual});return;}
 }
 const originalSetState=new NativeFunction(at(0x1a708e0),'void',['pointer','int','int']);
 function current() {
  const world=at(0x6ee5058).readPointer();if(world.isNull())return null;
  const player=world.add(0x130).readPointer();if(player.isNull())return null;
  const vt=player.readPointer(),state=player.add(0xe48).readPointer();
  return {world:String(world),player:String(player),mainState:player.add(0xe3c).readS32(),
   available:player.add(0xe91).readU8()===0,
   validPlayer:vt.equals(at(0x54aee18))&&vt.add(0x388).readPointer().equals(at(0x1a708e0)),
   validTalkState:!state.isNull()&&state.readPointer().equals(at(0x54ad220))};
 }
 const lifecycle=createLifecycle({current,release:c=>originalSetState(ptr(c.player),1,3),emit:send});
 const listeners=[];
 function failure(where,e){send({kind:'npc_talk_exit_error',where,error:String(e)});lifecycle.invalidate('error');}
 try {
  listeners.push(Interceptor.attach(at(0x1d1bc70),{
   onEnter(args){this.ticket=null;try{
    const packet=args[0];if(packet.readU32()!==0xce5)return;
    if((packet.add(10).readU8()&15)!==2){lifecycle.invalidate('nonordinary_npc_talk');return;}
    this.ticket=lifecycle.begin(String(packet.add(4).readU64()),packet.add(0xc).readS32());
   }catch(e){failure('CE5_enter',e);}},
   onLeave(){try{lifecycle.begun(this.ticket);}catch(e){failure('CE5_leave',e);}}
  }));
  listeners.push(Interceptor.attach(at(0x1d1bfd0),{
   onEnter(args){this.ticket=null;try{
    const packet=args[0];if(packet.readU32()!==0xcef)return;
    this.ticket=lifecycle.ending(String(packet.add(4).readU64()));
   }catch(e){failure('CEF_enter',e);}},
   onLeave(){try{lifecycle.ended(this.ticket);}catch(e){failure('CEF_leave',e);}}
  }));
  listeners.push(Interceptor.attach(at(0x1e9e1b0),{
   onEnter(args){this.ticket=null;try{
    if(args[1].toInt32()!==0)return;
    const npc=String(args[0].add(0x110).readU64());
    this.ticket=lifecycle.ending(npc);
    if(this.ticket)send({kind:'npc_talk_exit_panel_closed',npc});
   }catch(e){failure('panel_hide_enter',e);}},
   onLeave(){try{lifecycle.ended(this.ticket);}catch(e){failure('panel_hide_leave',e);}}
  }));
  listeners.push(Interceptor.attach(at(0x1d4f150),{
   onEnter(args){try{if(args[1].toUInt32()===0x320)lifecycle.invalidate('scene_enter_request');}
    catch(e){failure('scene_enter',e);}}
  }));
 }catch(e){for(const listener of listeners)listener.detach();send({kind:'npc_talk_exit_install_failed',error:String(e)});return;}
 globalThis.__offlineNpcTalkExitInstalled=true;
 globalThis.__offlineNpcTalkExitInvalidate=()=>lifecycle.invalidate('host_scene_reset');
 send({kind:'npc_talk_exit_ready',version:2,ce5:'0x1d1bc70',cef:'0x1d1bfd0',panel_hide:'0x1e9e1b0',setter:'0x1a708e0',talk_state:8,idle_state:3});
})();
