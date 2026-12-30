// Prepared passive observation only. Parent controls attach and any native replay.
// Interceptor hooks only original guarded bytes; no native calls, replacements,
// memory writes, generated requests, inventory edits or automatic replay.
// Limit:240 seconds,100 observation events. Optional BAG_SORT_ACTOR decimal RID.
(() => {
 const module=Process.getModuleByName('WuXia_Client_dx12.exe'),base=module.base;
 const at=va=>base.add(va-0x400000),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 const wanted=globalThis.BAG_SORT_ACTOR===undefined?null:String(globalThis.BAG_SORT_ACTOR);
 const listeners=[];let events=0,stopped=false,stopQueued=false,timer=null;
 const calls={};
 function finish(reason){if(stopped)return;stopped=true;if(timer!==null)clearTimeout(timer);for(const l of listeners)safe(()=>l.detach());send({kind:'bag_overflow_trace_done',reason,events,calls});}
 function emit(value){if(stopped||events>=100)return;events++;send({...value,timeMs:Date.now(),ordinal:events});if(events>=100&&!stopQueued){stopQueued=true;setTimeout(()=>finish('event_limit'),0);}}
 function va(p){const m=Process.findModuleByAddress(p);return {address:String(p),module:m===null?null:m.name,va:m!==null&&m.base.equals(base)?'0x'+p.sub(base).add(0x400000).toString(16):null};}
 const trace=context=>safe(()=>Thread.backtrace(context,Backtracer.ACCURATE).slice(0,16).map(va));
 function find(table,key,is64){
  const n=table.add(0x18).readU32(),b=table.add(0x10).readPointer();
  if(n<1||n>100000)throw Error('registry bounds');
  const bucket=Number(BigInt(String(key))%BigInt(n)),sentinel=b.add(n*8).readPointer();
  let p=b.add(bucket*8).readPointer();const seen=new Set();
  while(!p.isNull()&&!p.equals(sentinel)&&seen.size<1000&&!seen.has(String(p))){seen.add(String(p));if(String(is64?p.readU64():p.readU32())===String(key))return p.add(8).readPointer();p=p.add(0x10).readPointer();}
  return null;
 }
 function item(im,id){
  if(id===0||id===0xffffffff)return null;
  const n=im.add(0x38).readU32(),b=im.add(0x30).readPointer();if(n<1||n>100000)throw Error('item hash bounds');
  const sentinel=b.add(n*8).readPointer(),seen=new Set();let q=b.add((id%n)*8).readPointer();
  while(!q.isNull()&&!q.equals(sentinel)&&seen.size<1000&&!seen.has(String(q))){seen.add(String(q));if(q.readU32()===id){const p=q.add(8).readPointer();return {pointer:String(p),runtimeId:p.add(0x14).readU32(),guid:p.add(0x18).readU64().toString(),template:p.add(0x20).readU32(),container:p.add(0x44).readU8(),position:p.add(0x48).readS32(),nativeSlot:p.add(0x4c).readS32(),flags:p.add(0x38).readU8()};}q=q.add(0x10).readPointer();}return null;
 }
 function state(){
  const world=at(0x6ee5058).readPointer(),unit=world.add(0x130).readPointer(),rid=unit.add(0x508).readU64().toString();
  if(wanted!==null&&rid!==wanted)return {filtered:true,actor:rid};
  const table=at(0x64396a8).readPointer().add(6*8).readPointer(),bag=find(table,rid,true);
  if(bag===null)return {actor:rid,component:null};
  const b=bag.add(0x10).readPointer(),e=bag.add(0x18).readPointer(),size=e.sub(b).toInt32()/4;
  if(!Number.isInteger(size)||size<0||size>10000)throw Error('native vector bounds');
  const im=world.add(0x128).readPointer(),ui=at(0x67ef868).readPointer(),ub=ui.add(0x48).readPointer(),ue=ui.add(0x50).readPointer(),un=ue.sub(ub).toInt32()/8;
  const positions=[0,1,31,32,33],slots=positions.map(pos=>{const k=pos+51;if(k>=size)return {bagPosition:pos,outside:true};const id=b.add(k*4).readU32();return {bagPosition:pos,nativeIndex:k,runtimeId:id,item:safe(()=>item(im,id))};});
  const cells=positions.map(pos=>safe(()=>{if(!Number.isInteger(un)||un<0||un>10000||pos>=un)return {index:pos,outside:true};const p=ub.add(pos*8).readPointer();return p.isNull()?{index:pos,null:true}:{index:pos,pointer:String(p),type10:p.add(0x10).readS32(),gridIndex18:p.add(0x18).readS32(),empty38:p.add(0x38).readU8(),raw50:hex(p,0x50)};}));
  return {actor:rid,unit:String(unit),component:String(bag),nativeSize:size,current:(bag.add(0x28).readU32()^0xa59cf5b6)|0,maximum:(bag.add(0x2c).readU32()^0xa59cf5b6)|0,slots,cells};
 }
 function body(p,length){
  const action=p.readU8();if(action!==5)return null;
  if(length<0x50e)throw Error('short native action5 struct:'+length);
  const mergeCount=p.add(2).readU32(),swapCount=p.add(0x306).readU32();
  if(mergeCount>128||swapCount>128)throw Error('native sort counts');
  const merges=Array.from({length:mergeCount},(_,i)=>{const x=p.add(6+i*6);return {sourceU16:x.readU16(),destinationU16:x.add(2).readU16(),countU16:x.add(4).readU16()};});
  const swaps=Array.from({length:swapCount},(_,i)=>{const x=p.add(0x30a+i*4);return {firstU16:x.readU16(),secondU16:x.add(2).readU16()};});
  return {pointer:String(p),nativeBytes:length,action,container:p.add(1).readU8(),mergeCount,merges,swapCount,swaps,callback:p.add(0x50a).readS32(),raw50e:hex(p,0x50e)};
 }
 function observe(vaValue,expected,label,callbacks){const p=at(vaValue),actual=safe(()=>hex(p,expected.length/2));if(actual!==expected){send({kind:'bag_overflow_trace_guard_skip',label,va:'0x'+vaValue.toString(16),expected,actual});return;}listeners.push(Interceptor.attach(p,callbacks));send({kind:'bag_overflow_trace_hook_ready',label,va:'0x'+vaValue.toString(16),expected});}
 function enter(label,args,ctx,ret,detail){calls[label]=(calls[label]||0)+1;const s=safe(state);if(s.filtered===true)return false;emit({kind:'bag_overflow_trace_enter',label,caller:va(ret),state:s,detail,backtrace:trace(ctx)});return true;}
 observe(0x1e751f0,'48894c2408555356','auto_overflow',{
  onEnter(a){if(stopped)return;this.active=enter('auto_overflow',a,this.context,this.returnAddress,{panel:String(a[0])});},
  onLeave(r){if(this.active&&!stopped)emit({kind:'bag_overflow_trace_leave',label:'auto_overflow',result:String(r),state:safe(state)});}
 });
 observe(0x1e75a80,'488bc44489482044','sort_plan',{
  onEnter(a){if(stopped)return;this.active=enter('sort_plan',a,this.context,this.returnAddress,{out:String(a[0]),items:String(a[1]),count:a[2].toInt32(),offset:a[3].toInt32()});},
  onLeave(r){if(this.active&&!stopped)emit({kind:'bag_overflow_trace_leave',label:'sort_plan',result:String(r),state:safe(state)});}
 });
 observe(0x1d4f150,'8954241055565741','client_sender',{
  onEnter(a){if(stopped||a[1].toUInt32()!==0x3e80)return;const d=safe(()=>body(a[2],a[3].toUInt32()));if(d===null)return;enter('client_sender',a,this.context,this.returnAddress,d);}
 });
 // Guarded original auto-overflow send site, used even when the central sender
 // was already legitimately detoured by the owned offline transport hook.
 observe(0x1e75598,'41b90e0500004c8d442460','auto_overflow_send_site',{
  onEnter(a){if(stopped)return;const d=safe(()=>body(this.context.rsp.add(0x60),0x50e));enter('auto_overflow_send_site',a,this.context,this.returnAddress,d);}
 });
 timer=setTimeout(()=>finish('timeout'),240000);
 send({kind:'bag_overflow_trace_ready',requestedActor:wanted,durationSeconds:240,eventLimit:100,hooks:listeners.length});
})();
