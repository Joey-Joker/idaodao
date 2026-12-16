// Pure read of shipped CommodityTable. No native calls, hooks or writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
function vec(p){const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/4;if(!Number.isInteger(n)||n<0||n>256)throw Error('vector bounds '+n);return Array.from({length:n},(_,i)=>b.add(i*4).readS32());}
function str(p){try{const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;return n>=0&&n<=65536?q.readUtf8String(n):null;}catch(e){return null;}}
try{
 const world=at(0x6ee5058).readPointer(),table=world.add(0xca0).readPointer();
 if(table.isNull())throw Error('CommodityTable is null');
 const b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x1e0;
 if(!Number.isInteger(n)||n<0||n>100000)throw Error('CommodityTable bounds '+n);
 send({kind:'mall_commodity_table',world:String(world),table:String(table),count:n,stride:0x1e0});
 let rows=[];
 for(let i=0;i<n;i++){
  const p=b.add(i*0x1e0);
  rows.push({id:p.readU32(),item_ids:vec(p.add(0x30)),item_counts:vec(p.add(0x48)),price:p.add(0x60).readS32(),price_type:p.add(0x64).readS32(),is_free:p.add(0x68).readU8(),use_discount:p.add(0x6c).readS32(),discount:p.add(0x70).readS32(),bound:p.add(0x78).readU8(),item_name:str(p.add(0xb8)),item_tips:str(p.add(0xc8)),personal_limit_count:p.add(0xfc).readS32(),buy_condition:str(p.add(0x108)),buy_exec:str(p.add(0x128)),off_sell:p.add(0x139).readU8(),step_price_id:p.add(0x158).readS32(),show_in_store:p.add(0x17a).readU8(),show_in_store_client:p.add(0x17b).readU8(),raw_words:Array.from({length:120},(_,j)=>p.add(j*4).readU32())});
  if(rows.length===100){send({kind:'mall_commodity_batch',rows});rows=[];}
 }
 if(rows.length)send({kind:'mall_commodity_batch',rows});
 send({kind:'mall_commodity_done',count:n});
}catch(e){send({kind:'mall_commodity_error',error:String(e)});send({kind:'mall_commodity_done',failed:true});}
})();
