// Passive bounded reads only. Preserve any existing achievement data before full initialization.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>b.add(va-0x400000),m=at(0x67efaa8).readPointer();
 const point=m.add(0x98).readU32(),money=m.add(0x9c).readU32();
 const p=m.add(0x40).readPointer(),e=m.add(0x48).readPointer(),n=e.sub(p).toInt32()/8;
 if(!Number.isInteger(n)||n<0||n>7000)throw Error('completed bound '+n);
 const completed=Array.from({length:n},(_,i)=>({id:p.add(i*8).readU32(),value:p.add(i*8+4).readU32()}));
 const levels=[],head=m.add(0xb8),todo=[head.add(16).readPointer()],seen=new Set();
 while(todo.length){const q=todo.pop();if(q.isNull()||q.equals(head)||seen.has(String(q)))continue;seen.add(String(q));if(seen.size>32)throw Error('levels bound');
  const row=q.add(40).readPointer();levels.push({index:q.add(32).readS32(),raw:Array.from(new Uint8Array(row.readByteArray(12)))});todo.push(q.readPointer(),q.add(8).readPointer());}
 const buckets=m.add(0x78).readPointer(),bucket_count=m.add(0x80).readU32(),counters=[],visited=new Set();
 if(bucket_count<1||bucket_count>65536)throw Error('counters bucket bound '+bucket_count);
 const sentinel=buckets.add(bucket_count*8).readPointer();
 for(let i=0;i<bucket_count;i++){let q=buckets.add(i*8).readPointer();let chain=0;
  while(!q.isNull()&&!q.equals(sentinel)&&!visited.has(String(q))){if(++chain>5700||visited.size>=5700)throw Error('counter node bound');visited.add(String(q));counters.push({id:q.readU32(),value:q.add(8).readU64().toString()});q=q.add(16).readPointer();}}
 send({kind:'achievement_cache_before_init',pointer:String(m),ready:m.add(8).readU8(),queue_count:m.add(0x20).readS32(),global_gate:at(0x67ec3bc).readS32(),point,money,completed,levels,counters,counter_bucket_count:bucket_count,layout_source:'1F06420,1F0A5C0,1F08870,1F08A10,1F08BB0,1F0A6E0'});
})();
