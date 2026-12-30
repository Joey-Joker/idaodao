// Pure helper, no autorun. Parent owns any observation. No native calls,
// attachment, hooks, writes, UI actions or invented attribute assignments.
function readTopRatingPanelSnapshot(base) {
  const at=va=>base.add(va-0x400000);
  const record=(p,i)=>{const q=p.add(0x948+i*13);return {type:q.readU8(),basic:q.add(1).readS32(),merged:q.add(5).readS32(),transformable:q.add(9).readS32()};};
  const result={kind:'native_top_rating_panel',read_only:true,evidence:'static/combat/TOP_RATING_PANEL_AUDIT.txt'};
  try {
    const cache=at(0x67efa30).readPointer();
    if(cache.isNull())throw Error('Self base cache not initialized');
    const hi=(cache.add(0x10).readU32()^0xa59cf5b6)>>>0,lo=(cache.add(0x14).readU32()^0xa59cf5b6)>>>0;
    result.actor_hex='0x'+hi.toString(16).padStart(8,'0')+lo.toString(16).padStart(8,'0');
    result.base_cache=String(cache);result.revision=cache.add(8).readU32();
    result.records={};for(const id of [91,99,160,161])result.records[id]=record(cache,id);
    result.exact_native_loads={self_branch_gongli_116d:cache.add(0x116d).readS32(),self_branch_zhanli_117a:cache.add(0x117a).readS32()};
    const show=at(0x67f0730).readPointer();
    result.show=show.isNull()?null:{pointer:String(show),value:show.add(8).readS32(),self_selector:show.add(12).readS32(),other_selector:show.add(16).readS32()};
    // Native331ACE0: manager+98 bucket vector / +A0 bucket count;
    // 8B4C70 compares key pointer; node+0 key,+8 value,+10 next.
    const manager=at(0x67f0dd8).readPointer(),keys={self_player_panel:at(0x68a1600),information_panel:at(0x6908120)};
    if(manager.isNull())throw Error('UI manager unavailable');
    const count=manager.add(0xa0).readU32(),buckets=manager.add(0x98).readPointer();
    if(count===0||count>65536||buckets.isNull())throw Error('UI map bounds');
    result.manager=String(manager);result.ui_bucket_count=count;
    const seen=new Set(),found={};
    for(let i=0;i<=count;i++) {
      let node=buckets.add(i*8).readPointer();
      while(!node.isNull()&&!seen.has(String(node))) {
        seen.add(String(node));if(seen.size>131072)throw Error('UI node bounds');
        for(const [name,key] of Object.entries(keys))if(node.readPointer().equals(key))found[name]=node.add(8).readPointer();
        node=node.add(16).readPointer();
      }
    }
    result.visited_ui_nodes=seen.size;
    result.ui_panels={};
    for(const [name,container] of Object.entries(found)) {
      if(container.isNull())continue;
      if(name==='self_player_panel') {
        result.ui_panels[name]={container:String(container),vtable:String(container.readPointer()),cached_revision_13c:container.add(0x13c).readU32()};
      } else {
        const child=container.add(0x118).readPointer();
        result.ui_panels[name]={container:String(container),container_mode_158:container.add(0x158).readS32(),child:String(child)};
        if(!child.isNull())result.ui_panels[name].child_fields={mode_128:child.add(0x128).readU8(),self_branch_129:child.add(0x129).readU8(),override_flag_12a:child.add(0x12a).readU8(),override_value_12c:child.add(0x12c).readS32(),cached_revision_134:child.add(0x134).readU32(),raw_flags_128_130:Array.from(new Uint8Array(child.add(0x128).readByteArray(8)))};
      }
    }
  } catch(error) {result.error=String(error);}
  return result;
}
