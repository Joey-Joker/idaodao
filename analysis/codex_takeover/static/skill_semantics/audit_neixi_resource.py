"""Original saved Neixi->roll Mana->MatchRes->DA3 proof. No live use."""
from pathlib import Path
import contextlib,hashlib,io,json,struct
from static.skill_semantics.audit_native_animation_identity import saved

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
GUARDS={
 'Mana_interner_literal':(0x5CA8CC,'488d15d987ef04'),
 'Mana_interner_global':(0x5CA8D8,'48890551c22c06'),
 'MatchRes_Mana_atom':(0x1B1F147,'483b05e279d704'),
 'MatchRes_Mana_current_max':(0x1B1F150,'8bb1280100008bb92c010000'),
 'Power1_registry_index':(0x1D05FA4,'c7456701000000'),
 'Power1_registry_vtable':(0x1D05FB7,'488d05ea547e03'),
 'Power1_vtable_callback':(0x54EB4B8,struct.pack('<Q',0x1D81560).hex()),
 'Power1_callback':(0x1D81560,'418b01418b0885c0780e35b6f59ca589822c010000ff420881f1b6f59ca5898a28010000ff4208c3'),
}


def audit():
 for n,(va,h)in GUARDS.items():
  if saved.rd(va,len(bytes.fromhex(h))).hex()!=h:raise ValueError('Original Neixi guard '+n)
 if saved.rd(0x54C30AC,5)!=b'Mana\0':raise ValueError('Exact original Mana literal')
 sources=('static/learning/common_conditions.json','static/combat/wudu_chuanfeng_audit_20261102.json',
  'static/skill_semantics/career_contract_inventory.json')
 blobs={p:(CORE/p).read_bytes()for p in sources}
 common=json.loads(blobs[sources[0]]);rows={r['id']:r for r in common['rows']}
 chuan=json.loads(blobs[sources[1]])
 if '不会消耗内息'not in chuan['passive']['originalTooltipStrings']['tipsFunction']:
  raise ValueError('Original Chuanfeng Neixi wording changed')
 costs={}
 for sid in(1107002,1107005):
  row=rows[sid];frames=row['functions']['CostExtraFunc']['frames']
  ops=[(o['operation_name'],[a['value']for a in o['arguments']])for f in frames for o in f['operations']]
  if ('cost',['EventSource','Add','Mana','70'])not in ops:raise ValueError('Exact original roll Mana70')
  blocks=[f for f in frames if any(o['operation_name']=='cost'for o in f['operations'])]
  if not all(any(c['operation_name']=='IsHaveBuff'and[a['value']for a in c['arguments']][2]=='171084'for c in f['conditions'])for f in blocks):
   raise ValueError('Original Chuanfeng cost exemption connection')
  costs[str(sid)]=dict(raw_sha256=row['raw_sha256'],frames=frames,
   needs=row['functions']['NeedsCostExtraFunc']['frames'])
 return dict(schema='original-Neixi-Mana-power1-resource-proof-v1',read_only=True,client_started=False,
  native_writer_added=False,original_saved_text_sha256=hashlib.sha256(saved.DUMP).hexdigest(),
  mapping=dict(tooltip='Original17130801/171084 says no Neixi cost for next roll',
   actual_roll='Original1107002/1107005 cost Mana70 blocked by original171084/90003 exemption conditions;ResetPowerRestore Mana4000ms in battle/1000ms outside',
   Mana_atom='5CA8CC text54C30AC→6896B30',
   MatchRes='1B1F147 exact Mana atom;1B1F150/156 native cache128/12C',
   original_wire='1D05FA4 index1→VT54EB4A8 callback1D81560 writes same128/12C;XOR A59CF5B6',
   power_index=1,not_dingli_power3=True),
  amounts=dict(taibai=dict(root=16111001,current_description_amount=240),gaibang=dict(root=13106001,current_description_amount=120)),
  original_gain_callbacks='Both roots absent full325 entry callback capture. Absence of captured functions is not originalnull. Positive restore magnitude follows current exact description,not a claimed recovered servergain callback.',
  original_cost_rate_boundary='Mana70 cost and4000/1000ms ResetPowerRestore only describe captured roll. Do not impose these costs/delays on the two instant restore skills or change natural recovery cadence.',
  risky_labels='GM power1 label not used as proof;root.AddNeixi/RemoveNeixi belong to a UI marker/icon dispatcher and are not treated as a resource write interface.',
  sources={p:hashlib.sha256(b).hexdigest()for p,b in blobs.items()},roll_material=costs,
  guards={n:dict(va=hex(v),bytes=b)for n,(v,b)in GUARDS.items()})


if __name__=='__main__':
 p=audit();(HERE/'neixi_resource_evidence.json').write_text(json.dumps(p,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 out=io.StringIO()
 with contextlib.redirect_stdout(out):
  for va,n in((0x5CA8C0,0x24),(0x1B1F147,0x1A),(0x1D05FA4,0x21),(0x1D81560,0x28)):saved.dis(va,n)
 (HERE/'neixi_resource_native.txt').write_text(out.getvalue(),encoding='utf8')
 print(json.dumps(dict(guards=len(GUARDS),power=1,native_calls=False)))
