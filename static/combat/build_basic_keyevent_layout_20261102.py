"""Original saved-code/PE proof of exact16B KeyEvent layout; no live APIs."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

GUARDS=((0x4a30072,'41b91000000041b810000000'),(0x4a3013a,'4883c108'),
 (0x4a30188,'41b802000000'),(0x4a301fe,'4883c10a'),(0x4a3024c,'41b801000000'),
 (0x4a30316,'4883c10c'),(0x4a30364,'41b804000000'))

def build():
 for address,raw in GUARDS:
  if n.rd(address,len(raw)//2)!=bytes.fromhex(raw):raise ValueError('Exact original keyevent layout code changed')
 # The original reflection labels bind fields to offsets and their widths;
 # stTickBehavior is this reflection name,KeyEventBehaviorTemplate its table.
 labels={0x4a3009a:'KeyEventBehaviorTemplate',0x4a3015c:'m_nSignature',0x4a30220:'mEnable',0x4a30338:'m_fLeftTime'}
 for address,name in labels.items():
  ins=next(n.MD.disasm(n.rd(address,7),address));op=ins.operands[1]
  if n.string(ins.address+ins.size+op.mem.disp)!=name:raise ValueError('Exact reflected field label mismatch')
 rtti_source=HERE/'gaibang_xp_event_type_evidence.json';evidence=json.loads(rtti_source.read_text(encoding='utf8'));row=next(r for r in evidence['rows']if r['type']==49)
 if row['captured_vtable']!='0x537f840'or row['rtti_name']!='.?AUstKeyEventBehavior@@':raise ValueError('Exact original KeyEvent RTTI binding required')
 if n.rd(0x537f838,8).hex()!=row['vtable_minus8_raw']or n.rd(int(row['col'],16),24).hex()!=row['col_raw']:raise ValueError('Original disk RTTI locator changed')
 if n.rd(int(row['type_descriptor'],16)+16,len(bytes.fromhex(row['name_raw_hex']))).hex()!=row['name_raw_hex']:raise ValueError('Original disk RTTI name changed')
 lines=[]
 for ins in n.MD.disasm(n.rd(0x4a30020,0x3b0),0x4a30020):
  lines.append(f'{ins.address:08x} {ins.bytes.hex()} {ins.mnemonic} {ins.op_str}')
 listing='\n'.join(lines)+'\n';(HERE/'basic_keyevent_layout_20261102.txt').write_text(listing,encoding='utf8')
 d=dict(schema='original-keyevent16-layout-proof-20261102-v1',read_only=True,live_access=False,
  original_exe_sha256=hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),
  reflection_function='0x4a30020',template_name='KeyEventBehaviorTemplate',type=49,vtable='0x537f840',rtti_name=row['rtti_name'],size=16,
  fields={'signature':dict(offset=8,width=2),'enabled':dict(offset=10,width=1),'left_time':dict(offset=12,width=4,type='float32')},duration_field=False,
  guards=[dict(va=hex(p),size=len(raw)//2,expected_hex=raw)for p,raw in GUARDS],
  sources=[dict(path=str(p.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in(rtti_source,CORE/'static/current_listen_static.py')],
  listing_sha256=hashlib.sha256(listing.encode()).hexdigest(),
  boundary='Key event signature/time is not a skill ID,opcode,transition relation,damage coefficient or authoritative server scheduling rule.')
 (HERE/'basic_keyevent_layout_20261102.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 return d

if __name__=='__main__':
 d=build();print(json.dumps(dict(schema=d['schema'],size=d['size'],guards=len(d['guards']))))
