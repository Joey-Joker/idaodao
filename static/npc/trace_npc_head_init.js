// Passive, bounded three-site probe. Never invokes native code or changes a value.
// Sources: head update 1A1F170, pre-enable gate 1A1F6B0, label enable 24D1CC0.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}},units=new Map(),labels=new Map(),stats={};
function lookup(m,rid){const n=m.add(0xa0).readU32(),b=m.add(0x98).readPointer();if(n<1||n>100000)return null;const end=b.add(n*8).readPointer();let p=b.add(Number(BigInt(rid)%BigInt(n))*8).readPointer();const seen=new Set();while(!p.isNull()&&!p.equals(end)&&!seen.has(String(p))&&seen.size<1000){seen.add(String(p));if(p.readU64().toString()===rid)return p.add(8).readPointer();p=p.add(0x10).readPointer();}return null;}
function snap(u){const v=u.add(0x578).readPointer(),control=u.add(0x34d0).readPointer();return {label9:u.add(0x609).readU8(),setup8:u.add(0x608).readU8(),viewC28:safe(()=>v.add(0xc28).readU8()),view2C:safe(()=>v.add(0x2c).readU8()),view17D9:safe(()=>v.add(0x17d9).readU8()),stateE48:String(u.add(0xe48).readPointer()),unavailableE91:u.add(0xe91).readU8(),control6A8:control.isNull()?null:safe(()=>control.add(0x6a8).readS32()),c50:u.add(0xc50).readU8(),flags:u.add(0xbc4).readU32()};}
function va(p){return '0x'+p.sub(base).add(0x400000).toString(16);}
function note(key,data){stats[key]=(stats[key]||0)+1;if(stats[key]<=5)send(Object.assign({kind:'npc_head_init_trace',event:key,count:stats[key]},data));}
function hook(v,hex,cb){const p=at(v),bytes=new Uint8Array(p.readByteArray(hex.length/2)),actual=Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('');if(actual!==hex)throw Error('Signature mismatch '+v.toString(16)+':'+actual);Interceptor.attach(p,cb);}
try{const world=at(0x6ee5058).readPointer(),m=world.add(0x78).readPointer();for(const rid of globalThis.NPC_HEAD_RIDS||['726611441560162','829136233986616']){const u=lookup(m,rid);if(u&&!u.isNull())units.set(String(u),rid);}const p=world.add(0x130).readPointer();if(!p.isNull())units.set(String(p),'player');for(const [u,rid] of units)labels.set(String(ptr(u).add(0x600)),rid);
const globals={mode180:at(0x67ed180).readU8(),masterD0:safe(()=>at(0x67ed3e0).readPointer().add(0xd0).readU8()),filter152:at(0x67ed152).readU8(),gameState2400:String(world.add(0x2400).readPointer())};
hook(0x1a1f170,'488bc4555657415441554156415748',{onEnter(args){this.rid=units.get(String(args[0]));if(!this.rid)return;this.unit=args[0];note(this.rid+':update_enter',{rid:this.rid,caller:va(this.returnAddress),state:safe(()=>snap(this.unit)),globals});},onLeave(){if(this.rid)note(this.rid+':update_leave',{rid:this.rid,state:safe(()=>snap(this.unit))});}});
hook(0x1a1f6b0,'84db0f84761f0000',{onEnter(){const u=this.context.rsi,rid=units.get(String(u));if(rid)note(rid+':before_enable_gate',{rid,bl:this.context.rbx.and(255).toUInt32(),state:safe(()=>snap(u))});}});
hook(0x24d1cc0,'40534883ec20488bd984d20f',{onEnter(args){const rid=labels.get(String(args[0]));if(rid)note(rid+':label_enable',{rid,enabled:args[1].and(255).toUInt32(),caller:va(this.returnAddress)});}});
send({kind:'npc_head_init_trace_ready',units:Object.fromEntries(units),globals});setTimeout(()=>send({kind:'npc_head_init_trace_summary',stats}),15000);
}catch(e){send({kind:'npc_head_init_trace_error',error:String(e)});}
})();
