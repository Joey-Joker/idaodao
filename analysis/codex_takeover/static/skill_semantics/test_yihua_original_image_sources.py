"""Immutable original source checks;does not instantiate an image or client."""
from pathlib import Path
import hashlib,json,re,sys,unittest,xml.etree.ElementTree as ET
CORE=Path(__file__).resolve().parents[2];GAME=CORE.parents[1];sys.path.insert(0,str(CORE))
from native_knack_semantics import Reader,_semantic
class ImageSourceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.doc=json.loads((CORE/'static/skill_semantics/yihua_original_image_constructor_audit.json').read_text(encoding='utf8'))
 def test_all_twelve_quotes_match_original_stream_byte_for_byte(self):
  rows=self.doc['immutable_quotes'];self.assertEqual(len(rows),12)
  with(GAME/self.doc['stream']['path']).open('rb')as stream:
   for row in rows:
    raw=(CORE/row['path']).read_bytes();self.assertEqual(len(raw),row['length']);self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256']);stream.seek(row['offset']);self.assertEqual(stream.read(row['length']),raw)
 def test_seven_real_npc_templates_have_no_borrowed_model(self):
  rows=self.doc['npc_rows'];self.assertEqual(set(rows),set(map(str,(2280,2281,2282,2290,2291,2292,2293))))
  for sid,aid in((2280,30009999),(2281,30000561),(2282,30000562),(2290,30009999),(2291,30009999),(2292,30009999),(2293,30009999)):
   a=rows[str(sid)]['attributes'];self.assertEqual(int(a['iAvatarID']),aid);self.assertEqual(a['nMAX_HP'],'1000');self.assertEqual(a['dwTag4Name'],'CTGN_4_PlayerLike')
  self.assertIn('PVE',rows['2291']['attributes']['dwNpcIDName']);self.assertIn('SKILLL_YH_RH2_Ultra_AOE',rows['2293']['attributes']['BornEvent'])
 def test_original_avatar_skeleton_network_and_compose_are_retained(self):
  rows=self.doc['avatar_rows'];expected={30009999:((chr(92)*2)+'YH'+(chr(92)*2)+'YH_Skel','YH'),30000561:('SWF/SWF_Skel','YHF'),30000562:('SWF/SWZ_Skel','YHF')}
  for aid,(skel,network)in expected.items():
   row=rows[str(aid)];self.assertEqual(row['attributes']['SkelNifFile'],skel);self.assertEqual(row['attributes']['mNetworkName'],network);self.assertEqual(len(row['compose']),4);self.assertTrue(all('_YH_'in x['mAvatarIdName']for x in row['compose']))
 def test_config_id_is_not_npc_id_or_proved_root_purpose(self):
  rows=self.doc['puppet_configs'];self.assertEqual(len(rows),12);self.assertEqual({int(r['mID'])for r in rows},set(range(49,61)))
  self.assertEqual({int(r['m_nNpcID'])for r in rows},{2280,2281,2282,2290,2292});self.assertNotIn(2291,{int(r['m_nNpcID'])for r in rows});self.assertNotIn(2293,{int(r['m_nNpcID'])for r in rows})
  for gender in('E_GENDER_MALE','E_GENDER_FMALE','E_GENDER_LOLI'):
   self.assertEqual({int(r['m_nConfigIdx'])for r in rows if r['m_eMasterSex']==gender},{0,1,2,3})
  self.assertTrue(self.doc['unresolved']);self.assertTrue(self.doc['no_live'])
 def test_both_exact_expressions_are_retreat_not_creation(self):
  decoded=[]
  for row in self.doc['immutable_quotes']:
   if not row['path'].endswith('.bin'):continue
   raw=(CORE/row['path']).read_bytes();r=Reader(raw);v=r.expression();self.assertEqual(r.offset,len(raw));decoded.append(_semantic(v))
  self.assertEqual(len(decoded),2);self.assertEqual(decoded[0],decoded[1]);ops=[x for f in decoded[0]['frames']for x in f['operations']];self.assertEqual([x['operation_name']for x in ops],['PuppetRetreat','ChangeSkillBehavior']);self.assertEqual(ops[0]['arguments'],[dict(flag=0,value='0')])
 def test_static_code_spans_are_exact_saved_original_code(self):
  data=self.doc['original_code'];mapping=json.loads((GAME/data['mapping']).read_text(encoding='utf8'))
  with(GAME/data['path']).open('rb')as stream:
   for row in data['spans']:
    reg=next(r for r in mapping['regions']if r['va']<=row['va']and row['va']+row['length']<=r['va']+r['size']);stream.seek(reg['off']+row['va']-reg['va']);raw=stream.read(row['length']);self.assertEqual(raw.hex(),row['hex']);self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
  self.assertEqual(len(self.doc['skill_logical_object_boundaries']),114);self.assertEqual(sum(r['xml']for r in self.doc['skill_logical_object_boundaries']),1)
if __name__=='__main__':unittest.main()
