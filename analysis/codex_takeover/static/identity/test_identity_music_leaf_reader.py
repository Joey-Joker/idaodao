from pathlib import Path
import sys,unittest,struct,hashlib,copy,json
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music_leaf_reader as reader

def argument(value,flag=0):return dict(flag=flag,value=value,raw=struct.pack('<QQ',flag,0x27000000).hex())
def operation(name,value,flag=0):
 args=[argument('EventSource',1),argument('EventSource',1),argument(value,flag),argument('10000'),argument('1')]
 raw=bytearray(40);struct.pack_into('<QQQ',raw,16,0x24000000,0x24000000+16*len(args),0x24000000+16*len(args))
 return dict(operation_name=name,arguments=args,raw=raw.hex())
def skill_row(sid=300002301,group=3000023,ops=(),conditions=()):
 raw=bytearray(0x1a4);struct.pack_into('<I',raw,0,sid);struct.pack_into('<I',raw,8,group);struct.pack_into('<I',raw,0x28,1)
 functions={k:dict(pointer='0x0',frame_count=0,frames=[])for k in('Add','PreCast','Logic')}
 if ops or conditions:
  pointer=0x20000000;struct.pack_into('<Q',raw,0x190,pointer)
  header=bytearray(0x68);struct.pack_into('<Q',header,0,0x556fbf8);struct.pack_into('<QQQ',header,0x50,0x21000000,0x21000030,0x21000030)
  fraw=bytearray(48)
  if conditions:struct.pack_into('<QQQ',fraw,0,0x25000000,0x25000000+40*len(conditions),0x25000000+40*len(conditions))
  if ops:struct.pack_into('<QQQ',fraw,24,0x23000000,0x23000000+40*len(ops),0x23000000+40*len(ops))
  frame=dict(index=0,raw=fraw.hex(),conditions_count=len(conditions),conditions=list(conditions),operations_count=len(ops),operations=list(ops))
  functions['Logic']=dict(pointer=hex(pointer),vtable='0x556fbf8',rtti='.?AVQSCompiledExpression@@',header=header.hex(),frame_count=1,frames=[frame])
 return dict(id=sid,group_at8=group,rank=1,literal_match=sid in reader.LEAF_LITERALS,group_match=group in reader.LEAF_LITERALS,
  raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),functions=functions)

class Memory:
 def __init__(self,bid=91234):
  self.mem={};self.total=0;self.header=0x11000090
  self.put(0x6ee5058,struct.pack('<Q',0x10000000));self.put(0x100002f0,struct.pack('<Q',0x11000000))
  raw=bytearray(24);struct.pack_into('<QI',raw,8,0x12000000,1);self.put(self.header,raw)
  self.put(0x12000000,struct.pack('<Q',0x13000000));self.put(0x13000000,struct.pack('<I4xQQ',bid,0x14000000,0))
  raw=bytearray(192);struct.pack_into('<I',raw,0,bid);struct.pack_into('<ii',raw,0x70,7,1);struct.pack_into('<Q',raw,0x28,0x15000000);self.put(0x14000000,raw)
  header=bytearray(0x68);struct.pack_into('<Q',header,0,0x556fbf8);self.put(0x15000000,header)
  self.put(0x1e000000,bytes(64))
 def put(self,p,b):
  for i,v in enumerate(b):self.mem[p+i]=v
 def read(self,p,n):self.total+=n;return bytes(self.mem[p+i]for i in range(n))
class Tests(unittest.TestCase):
 def test_frozen15_literal_provenance_and_complete4_reuse(self):
  proof=reader.provenance();self.assertEqual(len(reader.LEAF_LITERALS),15)
  self.assertEqual({r['id']for r in proof['reuse_complete_rows']},{2149101,3000001,3000007,3000008})
  self.assertEqual(proof['provenance']['3000023'][0]['kind'],'original_SkillDeco_level_group_literal')
  self.assertEqual(proof['provenance']['3000011'][0]['kind'],'exact_CastSkill_operand')
  self.assertTrue(all(proof['provenance'][str(i)]for i in reader.LEAF_LITERALS))
 def test_group_full_read_is_preserved_no_rank_generation_or_choice(self):
  original={'rows':[skill_row(),skill_row(300002302)]}
  def forbidden(*args):raise AssertionError('no live read in mocked test')
  with patch.object(reader,'read_identity_skills',return_value=original)as supplied:
   result=reader.read_music_leaf_resources(forbidden,0x400000)
  self.assertIs(result['skills'],original)
  self.assertEqual(supplied.call_args.args[2],list(reader.LEAF_LITERALS))
  self.assertEqual(supplied.call_args.kwargs['full_ids'],reader.LEAF_LITERALS)
  self.assertEqual(supplied.call_args.kwargs['row_limit'],512)
  self.assertEqual(len(result['skills']['rows']),2)
  self.assertTrue(result['add_buff_expansion']['skipped']);self.assertEqual(result['bytes_read'],0)
  for invalid in(True,0,64*1024*1024+1):
   with self.assertRaises(ValueError):reader.read_music_leaf_resources(forbidden,0x400000,byte_limit=invalid)
 def test_one_hop_exact_addbuff_only_fullrow_nine_functions_and_raw_origins(self):
  m=Memory();ops=[operation('AddBuff','91234'),operation('CastSkill','99001'),operation('AddBuff','99002',1)]
  row=skill_row(ops=ops,conditions=[operation('IsHaveBuff','99003')]);original={'rows':[row]}
  with patch.object(reader,'read_identity_skills',return_value=original):out=reader.read_music_leaf_resources(m.read,0x400000)
  expansion=out['add_buff_expansion'];self.assertEqual(expansion['requested_buff_ids'],[91234])
  self.assertEqual(expansion['missing'],[]);self.assertTrue(expansion['stable']);self.assertTrue(expansion['owner_checked'])
  found=expansion['rows'][0];self.assertEqual(len(bytes.fromhex(found['raw'])),192)
  self.assertEqual(set(found['functions']),set(reader.BUFF_FUNCTIONS));self.assertEqual(found['functions']['PersistFunc']['rtti'],'.?AVQSCompiledExpression@@')
  origin=expansion['reference_origins'][0]
  self.assertEqual(origin['parent_literals'],[3000023]);self.assertEqual(origin['source_skill_id'],300002301)
  self.assertEqual(origin['frame_raw'],row['functions']['Logic']['frames'][0]['raw'])
  self.assertEqual(origin['operation_raw'],ops[0]['raw']);self.assertEqual(origin['skill_raw_sha256'],row['raw_sha256'])
  self.assertEqual(len(expansion['unsupported_references']),1);self.assertFalse(expansion['recursive'])
  self.assertEqual(out['bytes_read'],m.total)
 def test_decimal_flag_and_positive_int32_only_and_max32_scope(self):
  invalid=[operation('AddBuff',v,f)for v,f in(('0',0),('-1',0),('2147483648',0),('９１２３４',0),('91234.0',0),('91234',1))]
  original={'rows':[skill_row(ops=invalid)]}
  def forbidden(*args):raise AssertionError('invalid literals must not read a Buff table')
  with patch.object(reader,'read_identity_skills',return_value=original):out=reader.read_music_leaf_resources(forbidden,0x400000)
  self.assertEqual(out['add_buff_expansion']['requested_buff_ids'],[])
  self.assertEqual(len(out['add_buff_expansion']['unsupported_references']),6)
  original={'rows':[skill_row(ops=[operation('AddBuff',str(1000+i))for i in range(33)])]}
  with patch.object(reader,'read_identity_skills',return_value=original),self.assertRaisesRegex(ValueError,'exceeds32'):
   reader.read_music_leaf_resources(forbidden,0x400000)
 def test_missing_is_explicit_key_and_owner_header_stability(self):
  original={'rows':[skill_row(ops=[operation('AddBuff','91234'),operation('AddBuff','91235')])]}
  m=Memory()
  with patch.object(reader,'read_identity_skills',return_value=original):out=reader.read_music_leaf_resources(m.read,0x400000)
  self.assertEqual(out['add_buff_expansion']['missing'],[91235])
  m=Memory();m.put(0x14000000,struct.pack('<I',91235))
  with patch.object(reader,'read_identity_skills',return_value=original),self.assertRaisesRegex(ValueError,'key/row mismatch'):
   reader.read_music_leaf_resources(m.read,0x400000)
  m=Memory();count=0
  def changed(p,n):
   nonlocal count
   b=m.read(p,n)
   if p==m.header:
    count+=1
    if count==2:return bytes(24)
   return b
  with patch.object(reader,'read_identity_skills',return_value=original),self.assertRaisesRegex(ValueError,'owner/header changed'):
   reader.read_music_leaf_resources(changed,0x400000)
 def test_one_unified_sub_budget_and_incomplete_parent_cannot_expand(self):
  m=Memory();original={'rows':[skill_row(ops=[operation('AddBuff','91234')])]}
  def consumes(rd,*args,**kwargs):rd(0x1e000000,64);return original
  with patch.object(reader,'read_identity_skills',side_effect=consumes),self.assertRaisesRegex(ValueError,'sub-budget'):
   reader.read_music_leaf_resources(m.read,0x400000,byte_limit=300)
  self.assertLessEqual(m.total,300)
  bad=copy.deepcopy(original);bad['rows'][0]['functions']['Logic']['frame_count']=0
  with patch.object(reader,'read_identity_skills',return_value=bad),self.assertRaisesRegex(ValueError,'frame count'):
   reader.read_music_leaf_resources(m.read,0x400000)
 def test_collector_with_real_complete_original_expression_shape(self):
  # Test the extractor against an existing real parser result without any RPM.
  path=Path(__file__).with_name('activity_resources_20261101_142136.json')
  data=json.loads(path.read_bytes())['snapshot']['life_skill_effects']['skills']
  row=next(r for r in data['rows']if r['id']==2149101)
  with patch.object(reader,'LEAF_LITERALS',(2149101,)):
   wanted,origins,unsupported=reader._add_buff_references({'rows':[row]})
  self.assertEqual(wanted,[340088]);self.assertEqual(unsupported,[])
  self.assertEqual(origins[0]['function'],'PreCast');self.assertEqual(origins[0]['source_skill_id'],2149101)
  self.assertEqual(origins[0]['arguments'][3]['value'],'10000')
  self.assertEqual(origins[0]['skill_raw_sha256'],row['raw_sha256'])
if __name__=='__main__':unittest.main()
