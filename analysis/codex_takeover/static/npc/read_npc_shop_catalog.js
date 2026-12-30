// Pure bounded read of original ShopItem. No hooks, native calls or writes.
// world+558:1CB9A55; stShopItem reflection4C5BE2C..4C5FCD2.
// Actual stride2A0 proved by DAB1BB idiv2A0 and DAB22D imul2A0;
// the reflected fields end earlier than the native element storage.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),world=at(0x6ee5058).readPointer();
 const wanted=new Set(globalThis.NPC_SHOP_IDS||[3013,3014,3015,3023,3024,3025,3026]);
 function vec(p,kind='i'){const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/4;if(!Number.isInteger(n)||n<0||n>4096)throw Error('resource vector bounds '+n);return Array.from({length:n},(_,i)=>kind==='f'?b.add(i*4).readFloat():b.add(i*4).readS32());}
 function pointerString(p){const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<4096;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);throw Error('resource string bounds');}
 function sso(p){const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;if(n<0||n>4096)throw Error('resource SSO bounds');return q.readUtf8String(n);}
 const safe=f=>{try{return f();}catch(e){return null;}};
 try{
  const manager=world.add(0x558).readPointer(),b=manager.add(0x78).readPointer(),e=manager.add(0x80).readPointer(),total=e.sub(b).toInt32()/0x2a0;
  if(!Number.isInteger(total)||total<0||total>1000000)throw Error('ShopItem table bounds '+total);
  send({kind:'npc_shop_table',manager:String(manager),total_count:total,stride:0x2a0,shop_ids:[...wanted]});
  let rows=[],filtered=0;
  for(let i=0;i<total;i++){
   const p=b.add(i*0x2a0),shops=vec(p.add(0x208));if(!shops.some(id=>wanted.has(id)))continue;filtered++;
   rows.push({shelf_id:p.readU32(),item_id:p.add(4).readU32(),teji:[p.add(8).readS32(),p.add(12).readS32()],shop_ids:shops,
    costs:[0x10,0x50,0x90].map(off=>({money_type:p.add(off).readS32(),cost_param1:p.add(off+4).readS32(),price_param1:vec(p.add(off+8)),cost_range:p.add(off+0x20).readS32(),cost_param2:vec(p.add(off+0x28))})),
    add_stock_money_type:p.add(0xd0).readS32(),add_stock_cost_param1:p.add(0xd4).readS32(),show_condition:safe(()=>pointerString(p.add(0xd8))),buy_condition:safe(()=>pointerString(p.add(0xe0))),
    time_limit_condition:p.add(0xe8).readS32(),buy_condition_tips:safe(()=>pointerString(p.add(0xf8))),confirm_condition:safe(()=>pointerString(p.add(0x108))),confirm_description:safe(()=>pointerString(p.add(0x110))),
    bound:p.add(0x120).readU8(),default_buy_num:p.add(0x124).readS32(),max_buy_num:p.add(0x128).readS32(),limited:p.add(0x12c).readU8(),
    refresh_start:safe(()=>sso(p.add(0x130))),refresh_end:safe(()=>sso(p.add(0x140))),refresh_mode:p.add(0x150).readS32(),refresh_parameter:safe(()=>sso(p.add(0x158))),
    init_num:p.add(0x168).readS32(),refresh_min:p.add(0x16c).readS32(),refresh_max:p.add(0x170).readS32(),inventory_max:p.add(0x174).readS32(),
    personal_limit:p.add(0x190).readS32(),combine_limit:p.add(0x194).readU8(),combine_limit_cfg:p.add(0x198).readS32(),personal_inventory_max:p.add(0x19c).readS32(),
    group_id:p.add(0x1b0).readS32(),random_weight:p.add(0x1b4).readFloat(),reference_price:p.add(0x1b8).readU8(),pack_num:p.add(0x1bc).readS32(),
    family_stock:vec(p.add(0x1c0)),suit_subitems:vec(p.add(0x1d8)),bond_price:vec(p.add(0x1f0),'f'),labels:vec(p.add(0x220)),sort_order:p.add(0x23c).readS32(),
    name:safe(()=>sso(p.add(0x250))),discount_tip:safe(()=>sso(p.add(0x260))),levelup_tip:safe(()=>sso(p.add(0x270))),sale_end:safe(()=>sso(p.add(0x280)))});
   if(rows.length===100){send({kind:'npc_shop_batch',rows});rows=[];}
  }
  if(rows.length)send({kind:'npc_shop_batch',rows});
  send({kind:'npc_shop_done',total_count:total,filtered_count:filtered});
 }catch(e){send({kind:'npc_shop_error',error:String(e)});}
})();
