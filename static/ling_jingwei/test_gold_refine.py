import copy,struct,unittest
import gold_refine as g
from gold_refine_codec_draft import cpu_check

def role():
 return dict(level=130,actor_id=123,lingshi_seed=b'server-test-only',inventory=[],equipped=[],
             # Controlled CPU fixture only; production must use original attrs.
             lingshi_power_for_item=lambda tid,e:100+e['refine']+sum(x['refine'] for x in e['entries']))

def equipment(tid,guid,ext):
 return dict(template_id=tid,guid=guid,container=2,position=guid-1,flags=1,lingshi=ext)

class Tests(unittest.TestCase):
 def test_expanded_slots_identify_and_evolve_use_current_ordinary_capacity(self):
  import native_lingshi_gold as native
  r=role();r['bag_slots']=50;r['inventory']=[];p={}
  for guid,pos in enumerate((40,41,48,49),1):
   item=equipment(4020503,guid,g._ext(4020503));item['position']=pos;r['inventory'].append(item)
   request=dict(action='identify',container=2,slot=pos)
   identified=native.quote(r,p,request,0)
   item['lingshi']=identified['equipment_updates'][0]['lingshi'];p=identified['progress']
  body=struct.pack('>6i',1,4,40,41,48,49)
  raw=struct.pack('>IIQQI',28+len(body),0x206e,0,123,0x206e)+body
  request=native.decode_request(raw,123)
  plan=native.quote(r,p,request,1)
  self.assertEqual({v['guid'] for v in plan['equipment_consumes']},{1,2,3,4})
  before=copy.deepcopy(r)
  r['bag_slots']=32
  with self.assertRaises(ValueError):native.quote(r,p,request,2)
  self.assertEqual(r['inventory'],before['inventory'])
  with self.assertRaises(ValueError):native.quote(r,p,dict(action='identify',container=2,slot=49),2)
 def test_original_cpu_codecs(self):self.assertEqual(cpu_check(),4)
 def test_original_evolve_and_identify_wire(self):
  import sys
  from pathlib import Path
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
  from emulate_empty_actor import CPU,OUTPUT
  body=struct.pack('>6i',1,4,0,1,2,3)
  cpu=CPU(body);self.assertEqual(cpu.run(0x3b54280),(0,24))
  self.assertEqual(cpu.read(OUTPUT,4),1);self.assertEqual(cpu.read(OUTPUT+4,4),4)
  self.assertEqual([cpu.read(OUTPUT+8+4*i,4) for i in range(4)],[0,1,2,3])
  raw=struct.pack('>IIQQI',28+len(body),0x206e,0,123,0x206e)+body
  self.assertEqual(g.decode_request(raw,123)['material_slots'],[0,1,2,3])
  packet=g.evolve_response([123],1)
  cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3b54520),(0,20))
  self.assertEqual(cpu.read(OUTPUT+8,8),123)
  body=struct.pack('>iii',0,0,1)
  raw=struct.pack('>IIQQI',40,0x2070,0,123,0x2070)+body
  r=role();r['inventory']=[equipment(4020506,1,g._ext(4020506))]
  plan=g.quote(r,{},g.decode_request(raw,123),0)
  cpu=CPU(plan['response'][12:]);self.assertEqual(cpu.run(0x3b2ee70),(0,16))
  self.assertEqual(cpu.read(OUTPUT+4,4),0)
 def test_full_pure_evolve_identify_preview_save_keep(self):
  r=role();progress={};initial=copy.deepcopy(progress)
  # Four original purple503 templates have fixed four blue entries, so the
  # original iPurpleEntryWeight adjustment is zero; only that branch is open.
  for guid in range(1,5):
   item=equipment(4020503,guid,g._ext(4020503));r['inventory'].append(item)
   plan=g.quote(r,progress,dict(action='identify',guid=guid),0)
   item['lingshi']=plan['equipment_updates'][0]['lingshi'];progress=plan['progress']
  before=copy.deepcopy(r['inventory'])
  evolved=g.quote(r,progress,dict(action='evolve',guids=[1,2,3,4]),1)
  self.assertEqual(r['inventory'],before);self.assertEqual(len(evolved['equipment_consumes']),4)
  self.assertEqual(evolved['costs'],{});self.assertEqual(evolved['materials'],[])
  self.assertEqual(evolved['response_after_grants']['kind'],'lingshi_evolve')
  gold=evolved['grants'][0];self.assertEqual(gold['lingshi']['identified'],0)
  r['inventory']=[equipment(gold['template_id'],1,gold['lingshi'])]
  identified=g.quote(r,evolved['progress'],dict(action='identify',guid=1),2)
  ext=identified['equipment_updates'][0]['lingshi'];self.assertEqual(len(ext['entries']),5)
  self.assertEqual(len({g._entry(e['id'])['iEntryGroupId'] for e in ext['entries']}),5)
  r['inventory'][0]['lingshi']=ext
  preview=g.quote(r,identified['progress'],dict(action='refine_start',guid=1),3)
  self.assertEqual(preview['equipment_updates'],[]);self.assertEqual(r['inventory'][0]['lingshi'],ext)
  self.assertEqual(preview['materials'],[dict(template_id=3333021,count=30)])
  self.assertEqual(preview['progress']['pending_refine']['new']['refine'],20)
  # JSON-safe pending survives load and reconstructs the same preview.
  import json
  saved=json.loads(json.dumps(preview['progress']))
  self.assertEqual(g.pending_notification(r,saved),[preview['response']])
  accepted=g.quote(r,saved,dict(action='refine_confirm',guid=1,use_new=True),4)
  self.assertNotIn('pending_refine',accepted['progress']);self.assertEqual(accepted['materials'],[])
  self.assertEqual(accepted['equipment_updates'][0]['lingshi']['refine'],20)
  self.assertEqual(initial,{})
 def test_preview_reject_discard_and_old_state_cas(self):
  r=role();r['inventory']=[equipment(4020506,1,g._ext(4020506))]
  identified=g.quote(r,{},dict(action='identify',guid=1),0)
  r['inventory'][0]['lingshi']=identified['equipment_updates'][0]['lingshi']
  preview=g.quote(r,identified['progress'],dict(action='refine_start',guid=1),1)
  pending=copy.deepcopy(preview['progress'])
  with self.assertRaises(ValueError):g.quote(r,pending,dict(action='refine_start',guid=1),2)
  self.assertEqual(preview['progress'],pending)
  discarded=g.quote(r,pending,dict(action='refine_confirm',guid=1,use_new=False),2)
  self.assertEqual(discarded['equipment_updates'],[]);self.assertEqual(discarded['costs'],{})
  r['inventory'][0]['lingshi']['refine']=10
  with self.assertRaises(ValueError):g.quote(r,pending,dict(action='refine_confirm',guid=1,use_new=True),2)
  self.assertEqual(preview['progress'],pending)
 def test_unsupported_paid_reidentify_multi_and_purple_adjustment(self):
  r=role();r['inventory']=[equipment(4020506,1,g._ext(4020506))];p={}
  for req in (dict(action='identify',guid=1,selected_entry=1015),dict(action='refine_start',guid=1,multi=True)):
   with self.assertRaises(ValueError):g.quote(r,p,req,0)
   self.assertEqual(p,{})
  plan=g.quote(r,{},dict(action='identify',guid=1),0);r['inventory'][0]['lingshi']=plan['equipment_updates'][0]['lingshi']
  with self.assertRaises(ValueError):g.quote(r,plan['progress'],dict(action='identify',guid=1),1)
 def test_purple_forge_costs_unidentified_not_fake_gold(self):
  plan=g.quote(role(),{},dict(action='forge',forge_id=171,count=2),0)
  self.assertEqual(plan['costs'],{'silver_total':9000000})
  self.assertEqual(plan['materials'],[dict(template_id=3333003,count=6)])
  self.assertEqual(len([x for x in plan['grants'] if 'lingshi' in x]),2)
  self.assertTrue(all(g.enum_quality(g._template(x['template_id'])['eQualityType'])==3 for x in plan['grants'] if 'lingshi' in x))
 def test_every_gold_template_candidate_domain(self):
  rows=[r for r in g.tables()['LingshiTable'] if g.enum_quality(r['eQualityType'])==4]
  self.assertEqual(len(rows),48)
  for template in rows:
   for seed in range(8):
    ext=g._ext(int(template['iItemId']));ext['identified']=1
    ext['entries']=g._draw_entries(template,g.RandomStream(str(seed).encode()),'iIdentifyWeight')
    self.assertEqual(len(ext['entries']),5)
    g.validate_template_item(int(template['iItemId']),ext)

if __name__=='__main__':unittest.main()
