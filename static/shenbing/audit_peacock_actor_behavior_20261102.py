"""Bounded original actor behavior/76C9 audit; no live or production writes."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE/'static'),str(CORE)]
import current_listen_static as n

SPANS=(
 ('C9_actor_projection',0x2c96980,0x50),
 ('actor_update_owned_arrays',0x1a18139,0x19c),
 ('resolve_behavior_and_equipped_reward_predicate',0x2c90680,0x234),
 ('actor_behavior_add_remove',0x1a3c150,0x17a),
 ('behavior_resource_domain',0x19fed5b,0x7d),
 ('C6_success_dispatch',0x2c96900,0x22))

def build():
 catp=HERE/'catalog.json';catalog=json.loads(catp.read_text(encoding='utf8'))
 table=catalog['tables']['ShenbingLevelPttTable'];table=list(table.values())if isinstance(table,dict)else table
 god=next(r for r in table if r['m_nShenbingLevelId']==1316)
 prior=next(r for r in table if r['m_nShenbingLevelId']==1312)
 rewards=json.loads((HERE/'reward_catalog.json').read_text(encoding='utf8'))['rewards']
 rewards=list(rewards.values())if isinstance(rewards,dict)else rewards
 reward=next(r for r in rewards if r['id']==prior['m_nRewardId'])
 if(god['m_nShenbingId']!=13 or god['m_nShenbingLevel']!=16 or god['m_nBuffBehaviorId']!=300067 or
    prior['m_nRewardId']!=41025 or reward['item_ids']!=[6100205]):raise ValueError('Exact original Peacock links required')
 guards=((0x2c9699d,'488b5104b901000000'),(0x2c969b0,'488d570c41b82d450000488d8814140000'),
  (0x1a181c4,'4183bf1414000000'),(0x1a181d2,'498dbf18140000'),
  (0x1a1822f,'e84c842701'),(0x2c906f3,'8b88f4000000890f'),
  (0x1a3c1e5,'e8062bfcff'),(0x19fed80,'488b8898030000'),(0x19fed87,'e83467ec02'))
 for va,raw in guards:
  if n.rd(va,len(raw)//2)!=bytes.fromhex(raw):raise ValueError('Original behavior chain guard changed '+hex(va))
 anchors=[];lines=[]
 for name,va,size in SPANS:
  raw=n.rd(va,size);instructions=[];lines.append(name+' '+hex(va)+' bytes'+hex(size))
  for ins in n.MD.disasm(raw,va):
   note=[]
   for op in ins.operands:
    if op.type==3 and ins.reg_name(op.mem.base)=='rip':
     dest=ins.address+ins.size+op.mem.disp;text=n.string(dest)
     if text:note.append(hex(dest)+' '+text)
   instructions.append(dict(va=hex(ins.address),bytes=ins.bytes.hex(),op=ins.mnemonic,args=ins.op_str,notes=note))
   lines.append(f'{ins.address:08x} {ins.bytes.hex()} {ins.mnemonic} {ins.op_str}'+(' ; '+';'.join(note)if note else''))
  anchors.append(dict(name=name,start=hex(va),size=size,sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex(),instructions=instructions))
 listing='\n'.join(lines)+'\n';(HERE/'peacock_actor_behavior_native_20261102.txt').write_text(listing,encoding='utf8')
 from shenbing_protocol import build_shenbing_native_image,ShenbingState
 image=build_shenbing_native_image(281475032260659,(ShenbingState(13,16),))
 if struct.unpack_from('<iii',image,8)!=(1,13,16):raise ValueError('Original C9 actor count/id/level projection mismatch')
 d=dict(schema='source-bound-peacock-actor-BuffBehavior-domain-20261102-v1',read_only=True,no_live_operations=True,
  original_exe_sha256=hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),
  retained_dump_sha256=hashlib.sha256(n.DUMP).hexdigest(),listing_sha256=hashlib.sha256(listing.encode()).hexdigest(),
  sources=[dict(path=str(p.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in
   (catp,HERE/'reward_catalog.json',CORE/'shenbing_protocol.py',CORE/'static/current_listen_static.py',HERE/'PEACOCK_FINAL_FX_AUDIT_20261102.json')],
  target=god,prior_reward_link=dict(level=12,reward_id=41025,first_item_id=6100205),anchors=anchors,
  protocol=dict(snapshot='0x76c9',consumer='0x2c96980',actor_id='decoded_packet+4 u64',component_type=1,
   source='decoded_packet+0xc',destination='ActorBaseData+0x1414',copy_bytes=0x452d,
   native_count_offset='0x1414',native_rows_offset='0x1418',native_row_stride='0xb1',row_id_offset=0,row_level_offset=4,
   native_refresh='0x2c8c3e0 after copy',success='0x76c6 result0 ->2c96900 ->2c8bbf0',
   extra_3fd_515_fields_required=False,extra_161_Buff_packet_required_for_this_path=False,
   pure_projection_check=dict(count=1,id=13,level=16,native_image_prefix_hex=image[:24].hex())),
  actor_update=dict(function='0x1a16340',specific_span='0x1a18139..1a182d5',
   actor_base='R13=R12-0x20 set at1a16475',owned_source='component1+1414/+1418',
   cadence='actor+3634 accumulates delta;compare float2.0 at582ede0 before rescan',
   resolve_call='0x1a1822f ->2c90680',add='1a18285 ->1a3c150',remove='1a182cb ->1a3c210',
   actor_behavior_map='actor+15e0',runtime_behavior_manager='actor+1470',
   no_UI_preview_model_in_this_branch=True),
  id_domain=dict(value=300067,resource_field='ShenbingLevelPtt+0xf4',
   native_destination='client BuffBehavior resource domain at world+0x398 ->48c54c0',
   native_add='1a3c150 ->19fecf0',native_remove='1a3c210 ->19ff3b0',
   proof_string='Buff: Add buff behavior failed because data not found, player %llu buff behavior %d inst %u',
   not_Skill_SBehavior_world1a0=True,not_proved_actual_BuffID_for161=True,
   behavior300067_case_or_event_contents='UNRECOVERED in this bounded static audit;not classified as a combat/stat Buff'),
  native_enable_conditions=[
   'ActorBaseData owned God row is present,positive level and passes original resource Fx-level lookup/compare.',
   '2c90680 resolves nonzero row+F4 BuffBehavior ID and current level is not below its original resource-defined threshold.',
   'Find first CommonReward nonempty first item among original God levels1..16;God13 gives level12 reward41025/item6100205.',
   'That reward item template occurs in the actor equipment-template vector gathered by2574ae0;local actor also merges component10 indices16..25.',
   'Actor runtime behavior manager+1470 exists and original BuffBehavior resource/case lookup succeeds.'],
  durable_ownership=dict(source='persisted God13 owned level>=16;rebuild normal C9 on login',
   no_new_schema_flag_or_packet_field=True,no_extra_FxItem_or_Buff_grant=True,
   caveat='Level ownership grants eligibility,not an unconditional glow. Original equipment/resource/case conditions still control actor behavior.'),
  recommended_adapter='Allow only exact original row1316 effect tuple;retain progress as ownership,normal C9 actor projection plus original C6 success. Do not invent161 BuffID or Bag1088013 grant;leave original native wear/remove behavior in control.',
  limits=['One retained direct caller was found;unseen indirect callers are not excluded.',
   'C9 data and tick path prove native actor behavior eligibility/reconstruction,not a new authoritative combat stat effect.',
   'No live visual acceptance and no300067 resource-case capture was performed.'])
 (HERE/'peacock_actor_behavior_audit_20261102.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 return d

if __name__=='__main__':
 d=build();print(json.dumps(dict(behavior=300067,domain='client_BuffBehavior_world398',scope='actor',snapshot='76c9',requires_equipped_reward=6100205,anchors=len(d['anchors']))))
