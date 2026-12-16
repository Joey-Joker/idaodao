// Bounded observation only: no native calls, argument changes, or memory writes.
{
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),hooks=[];
 let count=0,done=false,timer;
 const finish=()=>{if(done)return;done=true;for(const h of hooks)h.detach();send({kind:'skill_description_trace_done',calls:count});};
 const raw=p=>{const b=[];if(!p.isNull())for(let i=0;i<4096;i++){const c=p.add(i).readU8();if(!c)break;b.push(c);}return b;};
 const txt=p=>{try{const b=raw(p);return p.isNull()||!b.length?'':p.readUtf8String(b.length);}catch(e){return String(e);}};
 const eastl=p=>txt((p.add(15).readU8()&128)?p.readPointer():p);
 for(const [va,name] of [[0x196a330,'skill_tooltip_entry'],[0x19a3270,'lua_tooltip_call']]){
  hooks.push(Interceptor.attach(at(va),{onEnter(a){
   this.name=name;let input;
   try{if(name==='lua_tooltip_call'){input=eastl(a[0]);if(!input.includes('SkillTips')){this.log=false;return;}}}catch(e){input=String(e);}
   if(count===0){clearTimeout(timer);timer=setTimeout(finish,45000);}
   this.log=count++<60;if(!this.log)return;
   send({kind:'skill_description_enter',name,caller:String(this.returnAddress.sub(base).add(0x400000)),args:[String(a[0]),String(a[1]),String(a[2]),String(a[3])],input});
  },onLeave(ret){if(this.log)send({kind:'skill_description_leave',name,result:String(ret)});}}));
 }
 const modules=Process.enumerateModules().filter(x=>/lua/i.test(x.name));
 send({kind:'skill_description_trace_ready',modules:modules.map(x=>({name:x.name,base:String(x.base)})),waitSeconds:600,activeSeconds:45});
 hooks.push(Interceptor.attach(at(0x2107a10),{onEnter(){this.log=[0x19a2a0c,0x19a32a2].some(v=>this.returnAddress.equals(at(v)));},onLeave(r){if(!this.log)return;let error,hex;try{const p=(r.add(15).readU8()&128)?r.readPointer():r;hex=raw(p).map(x=>x.toString(16).padStart(2,'0')).join('');error=txt(p);}catch(e){error=String(e);}send({kind:'skill_description_script_error',error,hex});}}));
 for(const mod of modules){const p=mod.findExportByName('lua_pcall');if(!p)continue;
  let errors=0;hooks.push(Interceptor.attach(p,{onEnter(a){this.state=a[0];},onLeave(r){if(r.toInt32()&&errors++<12)send({kind:'skill_description_lua_error',status:r.toInt32(),state:String(this.state)});}}));
 }
 timer=setTimeout(finish,600000);
}
