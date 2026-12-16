// Pure current MapUI resource/cache read. No hooks, calls, or memory writes.
// 256FBA0 MapUiInstTable manager+50/vector78, stride58; 25709C0
// DesignerStats map cache manager+30/buckets+38, node-next20/vector08..10,
// record stride38. Field names proven by parser256FF60..257049C.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;if(n<0||n>4096)return null;return n?(t&128?p.readPointer():p).readUtf8String(n):'';}
try{
 const m=at(0x67f06b0).readPointer(),table=m.add(0x50).readPointer();let markers=[];let total=null;
 if(!table.isNull()){const b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x58;total=n;if(!Number.isInteger(n)||n<0||n>100000)throw Error('MapUiInstTable bounds '+n);for(let i=0;i<n;i++){const p=b.add(i*0x58);if(p.readS32()===10001)markers.push({map_id:p.readS32(),instance_id:p.add(4).readS32(),strings:[8,0x18,0x28,0x38].map(o=>safe(()=>sso(p.add(o)))),tail_words:[0x48,0x4c,0x50,0x54].map(o=>p.add(o).readS32()),raw_words:Array.from({length:22},(_,j)=>p.add(j*4).readU32())});}}
 send({kind:'npc_map_markers',manager:String(m),table:String(table),total,map_id:10001,rows:markers});
 const n=m.add(0x38).readU32(),b=m.add(0x30).readPointer();if(n<1||n>100000)throw Error('DesignerStats buckets '+n);const sentinel=b.add(n*8).readPointer();let p=b.add((10001%n)*8).readPointer(),seen=new Set(),node=null;
 while(!p.isNull()&&!p.equals(sentinel)&&!seen.has(String(p))&&seen.size<1000){seen.add(String(p));if(p.readS32()===10001){node=p;break;}p=p.add(0x20).readPointer();}
 let rows=[];if(node){const start=node.add(8).readPointer(),end=node.add(0x10).readPointer(),count=end.sub(start).toInt32()/0x38;if(!Number.isInteger(count)||count<0||count>100000)throw Error('DesignerStats records '+count);for(let i=0;i<count;i++){const q=start.add(i*0x38);rows.push({instance_id:q.readS32(),object_id:q.add(4).readS32(),unknown_8:q.add(8).readS32(),npc_id:q.add(0xc).readS32(),position_xy:[q.add(0x10).readFloat(),q.add(0x14).readFloat()],instance_name:safe(()=>sso(q.add(0x18))),object_type:safe(()=>sso(q.add(0x28))),raw_words:Array.from({length:14},(_,j)=>q.add(j*4).readU32())});}}
 send({kind:'npc_designer_stats',map_id:10001,cacheNode:node?String(node):null,count:rows.length,rows});
}catch(e){send({kind:'npc_map_marker_failed',error:String(e)});}
})();
