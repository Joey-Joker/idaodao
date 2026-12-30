"""Bounded original saved-code audit; no live reads,calls,save edits or packets."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

BLOCKS=((0x2fdd5bb,0x162),(0x2fdd71d,0xf3),(0x2fdd8ca,0x26),
        (0x2c8efe0,0x945),(0x2677790,0x14e))
CHECKS=((0x2fdd62a,'8d4301'),(0x2fdd630,'83f810'),(0x2fdd633,'0f8eac000000'),
 (0x2fdd713,'bac7760000'),(0x2fdd7a7,'8bc72503000080'),(0x2fdd7b7,'85c07517'),
 (0x2c8f68f,'4963442478'),(0x2c8f6a0,'488b4a1848034a10483bc8'),
 (0x2c8f889,'496344247c'),(0x2c8f892,'48394278'),(0x26778c3,'413bec'))

def build():
 for address,raw in CHECKS:
  if n.rd(address,len(raw)//2)!=bytes.fromhex(raw):raise ValueError('Exact original audit branch changed '+hex(address))
 catalog=HERE/'catalog.json';cat=json.loads(catalog.read_text(encoding='utf8'))
 rows=cat['tables']['ZhiliaoLevelPttTable'];rows=list(rows.values())if isinstance(rows,dict)else rows
 target=next(r for r in rows if r['m_nZhiliaoLevelId']==130113)
 if target['dwCostItemIdArray']!=[1081301,1082001]or target['m_nCostItemNumArray']!=[14,5400]:raise ValueError('Exact target row required')
 lines=[]
 for address,size in BLOCKS:
  lines.append(f'RANGE {hex(address)} length{hex(size)}')
  for ins in n.MD.disasm(n.rd(address,size),address):
   notes=[]
   for op in ins.operands:
    if op.type==3 and ins.reg_name(op.mem.base)=='rip':
     destination=ins.address+ins.size+op.mem.disp;s=n.string(destination)
     if s:notes.append(hex(destination)+' '+s)
   lines.append(f'{ins.address:08x} {ins.bytes.hex()} {ins.mnemonic} {ins.op_str}'+(' ; '+';'.join(notes)if notes else''))
 listing='\n'.join(lines)+'\n';(HERE/'zhiliao_12_13_native_20261102.txt').write_text(listing,encoding='utf8')
 given_balance=4009337623+989181
 d=dict(schema='offline-zhiliao-12-to13-ui-native-audit-20261102-v1',no_live_operations=True,
  exe_sha256=hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),listing_sha256=hashlib.sha256(listing.encode()).hexdigest(),
  sources=[dict(path=str(p.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in
   (catalog,CORE/'static/current_listen_static.py',HERE/'SHENBING_STATE_GATE_AUDIT.txt',HERE/'read_resources.js')],
  original_target_row=target,parent_supplied_state=dict(actor_level=130,parent_god_level=13,child_levels=[12,12,12],
   bound_silver=4009337623,silver=989181,combined_silver=given_balance,reported_item_total=81597,
   caveat='Parent observations,not new native cache measurements by this audit.'),
  lock_animation_query=dict(action='CheckPlayZhiliaoLockBroken',action_va='0x2fdd71d',
   target='cached_child_level+1',predicate='target>1 && signed_target%4==0 && original_resource_gate',
   examples={str(level):dict(target=level+1,query_can_reach_gate=(level+1)>1 and(level+1)%4==0)for level in(10,11,12,13,14,15,16)},
   target13_result=False,sends_c7=False,
   boundary='A false result means no break-lock animation. It is not a refusal of an ordinary upgrade. Actual AS3 call sequence is not observed here.'),
  actual_sender=dict(action='ZhiliaoLvUp',action_va='0x2fdd5bb',read_child='0x2fdd61d call2c8bb00;cache+8',
   target_increment='0x2fdd62a',above16_only_parent_zhuhun='0x2fdd630/633 skip parent scan when target<=16',
   gate_call='0x2fdd6ee ->2c8efe0(show_notice=1)',success_only_send='0x2fdd713 opcode76c7 ->2fdd8d0 send1d4f150',
   target13_has_special_native_barrier=False,parent_sibling_order_checked=False,cooldown_read_in_this_branch=False),
  money=dict(resource_cost=34000000,required_load='signed int32 resource+0x78 signextended to64 at2c8f68f',
   balance_load_add='u64 money+0x18 plus u64 money+0x10 at2c8f6a0/6a4',
   compare='u64 unsigned jae at2c8f6a8/6ab',parent_given_balance_would_pass=given_balance>=34000000,
   numeric_32bit_overflow_hypothesis_supported=False,money14_cost=target['m_nMoney14Cost']),
  items=dict(helper='0x2677790',call_site='0x2c8f0ef',required_pairs=list(zip(target['dwCostItemIdArray'],target['m_nCostItemNumArray'])),
   slot_ranges=[[0x33,0x33+0x2fc-1],[0x367,0x36e]],
   sum='matching template at item+0x20;virtual+0x60 counts accumulated in int32 EBP',
   compare='0x26778c3 CMP EBP,required;SETGE at26778d0',
   total81597_signed_overflow=False,per_template_and_included_native_slot_counts_unknown=True,
   boundary='All-item total is not proof that each required template count is available in the native checked slot ranges.'),
  other_gates=dict(quests=target['dwQuestIdArray'],events=target['m_nEventIdArray'],achievements=target['dwAchvIdArray'],plots=target['m_nPlotIdArray'],
   empty_prerequisites_pass=True,original_resource_cooldown=target['m_nLevelup_cd'],
   min_actor_level=target['m_nMinActorLevel'],parent_actor_level_would_pass=True,
   note='Selected native sender/gate do not load Zhiliao row+0xc minimum level or+0x10 cooldown. UI layers outside this bounded audit may read them.'),
  ranked_next_checks=[
   'Read original AS3 click continuation after CheckPlayZhiliaoLockBroken returns false at target13;verify it calls ZhiliaoLvUp. This is a boundary-specific hypothesis,not a proven current trace.',
   'If actual ZhiliaoLvUp reaches gate,inspect native per-template counts and native resource/cache values;aggregate server inventory total does not settle this gate.',
   'Resource/table/mainplayer/money/prerequisite managers or network sender null also return silently;not demonstrated in the current session.'],
  limits=['No runtime cause confirmed.','No production patch,save edit,packet send,input or process read.','No invented parent/sibling/chapter prerequisite.'])
 (HERE/'zhiliao_12_13_native_audit_20261102.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 return d

if __name__=='__main__':
 d=build();print(json.dumps(dict(row=d['original_target_row']['m_nZhiliaoLevelId'],combined_silver=d['money']['parent_given_balance_would_pass'],query13=False,native_sender_special13=False)))
