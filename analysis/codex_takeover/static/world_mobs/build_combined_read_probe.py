"""Compose a pure script for the parent-owned resource reader; never execute it."""
from pathlib import Path
import argparse,json
HERE=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=HERE/'read_combined_world_mob_resources.js');args=parser.parse_args()
    ids=json.loads((HERE/'native_definition_request.json').read_text(encoding='utf-8'))['ids']
    maps=(HERE/'read_all_map_config.js').read_text(encoding='utf-8')
    npc=r'''
(() => {
  const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
  const safe=f=>{try{return f();}catch(e){return null;}};
  const text=p=>{const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<4096;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);throw Error('NPC string bounds');};
  const hex=p=>Array.from(new Uint8Array(p.readByteArray(0x288)),v=>v.toString(16).padStart(2,'0')).join('');
  const wanted=new Set(REQUESTED_IDS),found=new Set();
  const world=at(0x6ee5058).readPointer();
  if(world.isNull())throw Error('No original world');
  const table=world.add(0x2f8).readPointer();
  if(table.isNull())throw Error('No original NpcTable');
  const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer(),count=end.sub(begin).toInt32()/0x288;
  if(!Number.isInteger(count)||count<1||count>200000)throw Error('NpcTable bounds');
  send({kind:'world_mob_npc_header',read_only:true,world:String(world),table:String(table),begin:String(begin),count,stride:0x288,requested_ids:[...wanted]});
  let rows=[];
  for(let i=0;i<count;i++){
    const p=begin.add(i*0x288),id=p.readU32();if(!wanted.has(id))continue;
    if(found.has(id))throw Error('Duplicate current native NPC ID');found.add(id);
    rows.push({id,source_index:i,source_address:String(p),raw_hex:hex(p),
      symbol:safe(()=>text(p.add(8))),name:safe(()=>text(p.add(0x10))),title:safe(()=>text(p.add(0x18))),
      gender:p.add(0x20).readS32(),level:p.add(0x24).readS32(),attribute_template_id:p.add(0x28).readS32(),
      type:p.add(0x30).readS32(),show_type:p.add(0x34).readS32(),avatar_id:p.add(0xc4).readS32(),
      offset_z:p.add(0xc8).readFloat(),scale_xy:p.add(0xe0).readFloat(),scale_z:p.add(0xe4).readFloat(),
      hide_condition:safe(()=>text(p.add(0x190))),interactive_type:p.add(0x1f4).readS32(),
      use_position_directly:p.add(0x228).readU8(),custom_face:p.add(0x240).readU8(),
      custom_career:p.add(0x244).readS32(),custom_gender:p.add(0x248).readS32(),custom_fashion_set:p.add(0x24c).readS32(),
      selectable:p.add(0x27c).readU8()});
  }
  send({kind:'world_mob_npc_batch',rows});
  send({kind:'world_mob_npc_done',read_only:true,requested_count:wanted.size,count:found.size,missing:[...wanted].filter(id=>!found.has(id)),
    unavailable_original_server_fields:['max_hp','camp','nature'],
    field_evidence:'Existing native reflection4937284..493e448/read_npc_definitions.js. No proved HP/camp/nature offsets in client NpcProperty, so none are guessed.'});
})();
'''.replace('REQUESTED_IDS',json.dumps(ids))
    combined='// Pure combined MapConfig and exact NPC resource read. Never hooks or nativecalls.\n(() => {\nlet ok=true;\n'
    for label,code in [('mapconfig',maps),('npc',npc)]:
        combined+='try {\n'+code+'\n} catch(e) {ok=false;send({kind:"world_mob_combined_error",stage:'+json.dumps(label)+',error:String(e)});}\n'
    combined+='send({kind:"world_mob_combined_done",read_only:true,ok});\n})();\n'
    path=args.output;path.write_text(combined,encoding='utf-8')
    print(json.dumps({'script':str(path),'npc_ids':len(ids),'complete_kind':'world_mob_combined_done','execution':'Not executed; parent-owned reader only.'},ensure_ascii=False))
if __name__=='__main__':main()
