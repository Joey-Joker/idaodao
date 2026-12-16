import pathlib,sys,json,hashlib,capstone
from capstone.x86 import *
p=pathlib.Path(sys.argv[1]); dest=p/'static/yulingong/ui_evidence'
data=(p/'tmp/ylg_runtime_image.bin').read_bytes()
assert len(data)==143314944 and hashlib.sha256(data).hexdigest()=='f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64); md.detail=True
def text(i):
 s=f'{i.address:#010x} {i.bytes.hex():24s} {i.mnemonic} {i.op_str}'
 for o in i.operands:
  if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP:
   t=i.address+i.size+o.mem.disp; s+=' ; file_target='+hex(t)
   raw=data[t:t+128].split(b'\0')[0]
   if i.mnemonic=='lea' and raw and all(32<=b<127 for b in raw):s+=' '+repr(raw.decode())
 return s
summary={'source':'tmp/ylg_runtime_image.bin','profile':'mixed-diagnostic-image','sha256':hashlib.sha256(data).hexdigest(),'coordinates':'physical file offsets; no global VA mapping assertion','functions':[]}
decoded={}
for name,a,b in [('base',0x2de3510,0x2de488b),('table',0x496f420,0x49701d6),('request',0x2de1f90,0x2de2a01)]:
 ins=list(md.disasm(data[a:b],a)); decoded[name]=ins
 assert ins and ins[-1].address+ins[-1].size==b and sum(x.size for x in ins)==b-a
 boundaries={i.address for i in ins}; jumps=[]
 for i in ins:
  if i.group(capstone.CS_GRP_JUMP) and i.operands[0].type==X86_OP_IMM:
   t=i.operands[0].imm; assert t in boundaries,(name,hex(i.address),hex(t)); jumps.append({'site':hex(i.address),'target':hex(t)})
 assert data[a-1]==0xcc and data[b]==0xcc
 out=dest/f'forge_native_{name}_disassembly_20261126.txt'
 out.write_text('\n'.join(map(text,ins))+'\n',encoding='utf8')
 summary['functions'].append({'name':name,'start':hex(a),'end_exclusive':hex(b),'bytes':b-a,'instructions':len(ins),'direct_jumps':len(jumps),'invalid_branch_targets':0,'ret_sites':[hex(i.address) for i in ins if i.mnemonic=='ret'],'range_sha256':hashlib.sha256(data[a:b]).hexdigest(),'jump_boundaries':jumps,'disassembly':out.name})
fields=[]; ins=decoded['table']
for k,i in enumerate(ins):
 if i.mnemonic!='lea' or len(i.operands)!=2 or i.operands[0].type!=X86_OP_REG or i.operands[0].reg!=X86_REG_RDX:continue
 o=i.operands[1]
 if o.type!=X86_OP_MEM or o.mem.base!=X86_REG_RIP:continue
 t=i.address+i.size+o.mem.disp; raw=data[t:t+80].split(b'\0')[0]
 if not raw.startswith((b'iForge',b'iNeedScore',b'iUnlock')):continue
 prev=ins[max(0,k-14):k]
 offset=next((x.operands[1].imm for x in reversed(prev) if x.mnemonic=='add' and len(x.operands)==2 and x.operands[0].type==X86_OP_REG and x.operands[0].reg==X86_REG_RCX and x.operands[1].type==X86_OP_IMM),0)
 fields.append({'field':raw.decode(),'offset':hex(offset),'name_site':hex(i.address),'name_target':hex(t)})
assert len(fields)==15 and [int(x['offset'],16) for x in fields]==list(range(0,0x3c,4)),fields
summary['table_fields']=fields
summary['bridge_anchors']=[]
wanted={'GetZhanPaiSmeltBaseData','GetZhanPaiSmeltOriginData','OnSmeltReq','SmelterLevel','SmelterProgress','SmelterProgressMax','ItemCost'}
for name in ['base','request']:
 for i in decoded[name]:
  if i.mnemonic!='lea':continue
  for o in i.operands:
   if o.type!=X86_OP_MEM or o.mem.base!=X86_REG_RIP:continue
   t=i.address+i.size+o.mem.disp;raw=data[t:t+100].split(b'\0')[0]
   if raw.decode('ascii',errors='replace') in wanted:summary['bridge_anchors'].append({'name':raw.decode(),'site':hex(i.address),'target':hex(t),'bytes':i.bytes.hex()})
assert wanted=={q['name'] for q in summary['bridge_anchors']}
assert data[0x51fc7d8:0x51fc7d8+9]==b'ItemCost\0'
assert data[0x5103830:0x5103830+len(b'm_pYulingongForgeTable\0')]==b'm_pYulingongForgeTable\0'
summary['named_inputs']={'cache_level_load':'0x2de3a23: manager+0x1910','cache_score_load':'0x2de3a23/0x2de3a2a: manager+0x1914 through xmm0 to rbp+0x24','current_row_comparison':'0x2de3b2b: row.iForgeLevel==cached_level','next_row_comparison':'0x2de3bc9: row.iForgeLevel==cached_level+1','item_cost_output':'0x2de3d75/0x2de3d79/0x2de3d93','table_member_descriptor':'0x18d73b3: m_pYulingongForgeTable at +0x1d28'}
summary['table_binding_window']={'start':'0x18d7372','end_exclusive':'0x18d73fe','complete_function':False,'note':'Only bounded member descriptor window; not used to claim giant initializer function boundary.'}
binding=list(md.disasm(data[0x18d7372:0x18d73fe],0x18d7372))
(dest/'forge_native_table_binding_20261126.txt').write_text('\n'.join(map(text,binding))+'\n',encoding='utf8')
crosswalk=json.loads((dest/'forge_native_field_crosswalk_20261126.json').read_text(encoding='utf8'))
runtime_bytes=(p/'static/yulingong/runtime.json').read_bytes()
levels=json.loads(runtime_bytes)['forge_levels']
assert sorted(map(int,levels))==list(range(1,7))
native_read_sites=[(0x2de3b35,0x2de3b7f),(0x2de3b43,0x2de3b8d),(0x2de3b52,0x2de3b9c),(0x2de3b61,0x2de3bab),(0x2de3b70,0x2de3bba)]
offset_field={int(f['offset'],16):f['field'] for f in fields}
base_ins={i.address:i for i in decoded['base']}
for entry,(id_site,cost_site) in zip(crosswalk['crosswalk'],native_read_sites):
 id_read=base_ins[id_site];cost_read=base_ins[cost_site]
 assert id_read.mnemonic==cost_read.mnemonic=='mov'
 assert id_read.operands[1].type==cost_read.operands[1].type==X86_OP_MEM
 id_offset=id_read.operands[1].mem.disp;cost_offset=cost_read.operands[1].mem.disp
 assert offset_field[id_offset]==entry['itemIdField'] and offset_field[cost_offset]==entry['itemCostField']
for sample in crosswalk['samples']:
 l=sample['level'];row=levels[str(l)]
 assert int(row['iForgeLevel'])==l
 assert [int(row[e['itemIdField']]) for e in crosswalk['crosswalk']]==sample['ItemID']
 assert [int(row[e['itemCostField']]) for e in crosswalk['crosswalk']]==sample['ItemCost']
 assert sample['nextProgressMax']==(levels[str(l+1)]['iNeedScoreToUpGrade'] if l<6 else '0')
summary['field_crosswalk_verification']={'levels':6,'material_entries':30,'native_id_cost_read_pairs':5,'failures':0,'runtime_sha256':hashlib.sha256(runtime_bytes).hexdigest(),'scope':'field and display mapping; no promotion or deduction policy asserted'}
(dest/'forge_native_verification_20261126.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps({**summary,'functions':[{k:v for k,v in q.items() if k!='jump_boundaries'} for q in summary['functions']]},ensure_ascii=False,indent=2))
