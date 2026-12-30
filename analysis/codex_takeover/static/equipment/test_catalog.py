"""Offline original-slot and eligibility checks, with no inventory writes."""
from pathlib import Path
import copy,hashlib,json,struct,sys,tempfile,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parents[1]))
from native_equipment_catalog import EquipmentCatalog,EquipmentError
from native_items import EquipmentItem

class EquipmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.c=EquipmentCatalog()

    def test_complete_snapshot_and_row_integrity(self):
        c=self.c;self.assertEqual(c.table['ordinary_rows'],9421)
        self.assertEqual(c.table['total_rows'],18585)
        self.assertEqual(hashlib.sha256(Path(c.source).read_bytes()).hexdigest(),c.source_sha256)
        for key,r in c._items.items():
            raw=bytes.fromhex(r['raw_hex'])
            self.assertEqual(len(raw),0x6e8)
            self.assertEqual(struct.unpack_from('<I',raw)[0],int(key))
            self.assertEqual(hashlib.sha256(raw).hexdigest(),r['raw_sha256'])
            self.assertTrue(all(0<=s<16 for s in c.positions(int(key))))
            kind=struct.unpack_from('<I',raw,0x548)[0]
            self.assertEqual(r['equip_type'],kind)
            expected=[1] if r['positions'][0] in (13,14) else {0:[1,8],1:[1],2:[8]}[kind]
            self.assertEqual(c.allowed_containers(int(key)),expected)

    def test_exact_current_five_templates_accept_correct_domains_at130(self):
        expected={6003084:(3,31,1,1),6005040:(6,30,2,8),6006040:(5,30,2,8),6004040:(4,30,2,8),6008102:(8,65,1,1)}
        for tid,(slot,minimum,kind,container) in expected.items():
            row=self.c.row(tid);self.assertEqual(row['allowed_slots'],[slot]);self.assertEqual(row['level_min'],minimum)
            self.assertEqual(row['binding'],2)
            self.assertEqual(row['equip_type'],kind)
            self.assertEqual(self.c.allowed_containers(tid),[container])
            for career in range(14):
                for sex in (1,2,3):self.c.require_eligible(tid,slot,level=130,career=career,sex=sex,container=container)
            self.c.require_eligible(tid,slot,level=130,career=5)
            with self.assertRaisesRegex(EquipmentError,'PVE/PVP'):
                self.c.require_eligible(tid,slot,level=130,career=5,container=8 if container==1 else 1)
            with self.assertRaises(EquipmentError) as e:self.c.require_eligible(tid,slot,level=minimum-1,career=5)
            self.assertEqual(e.exception.code,-117013)
            with self.assertRaises(EquipmentError) as e:self.c.require_eligible(tid,(slot+1)%16,level=130,career=5)
            self.assertEqual(e.exception.code,-117010)

    def test_untyped_domain_preserves_explicit_request(self):
        # Original NONE branch leaves caller-selected1/8 unchanged.
        row=next(r for r in self.c._items.values() if r['equip_type']==0
                 and r['positions'][0] not in (13,14) and not r['expire_type']
                 and not r['condition_types'] and not r['preprocess_type'])
        career=next((v for v in row['martial_art_demand'] if v>=0),5)
        for container in (1,8):
            self.c.require_eligible(row['id'],row['allowed_slots'][0],level=255,career=career,sex=row['sex_demand'][0],container=container)
        self.assertEqual(self.c.allowed_containers(row['id']),[1,8])
        for container in (0,2,7,52,True,'8'):
            with self.assertRaises(EquipmentError):
                self.c.require_eligible(row['id'],row['allowed_slots'][0],level=255,career=career,sex=row['sex_demand'][0],container=container)

    def test_shared_first_position_has_original_container_override(self):
        shared=[r for r in self.c._items.values() if r['positions'][0] in (13,14)]
        self.assertEqual(len(shared),18)
        for row in shared:
            self.assertEqual(row['equip_type'],2)
            self.assertEqual(self.c.allowed_containers(row['id']),[1])
            with self.assertRaisesRegex(EquipmentError,'PVE/PVP'):
                self.c.require_eligible(row['id'],row['allowed_slots'][0],level=130,career=5,container=8)

    def test_catalog_rejects_raw_domain_tampering(self):
        for field,value in [('equip_type',2),('allowed_containers',[8])]:
            row=self.c.row(6003084);row[field]=value
            doc=dict(schema='original-equipment-resources',version=1,source='fixture',source_sha256='fixture',table={},items={'6003084':row})
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'catalog.json';p.write_text(json.dumps(doc),encoding='utf-8')
                with self.assertRaises(EquipmentError):EquipmentCatalog(p)

    def test_original_starter_career_bindings_crosschecked(self):
        profiles=json.loads((HERE.parent/'careers/equipment_profiles.json').read_text(encoding='utf-8'))['profiles']
        for career,profile in profiles.items():
            for item in profile['equipment']:
                if not item['template_id']:continue
                row=self.c.row(item['template_id'])
                self.assertEqual(row['martial_art_demand'],[int(career)])
                self.c.require_eligible(item['template_id'],item['position'],level=130,career=int(career),sex=next(iter(row['sex_demand'])))
                with self.assertRaises(EquipmentError) as e:self.c.require_eligible(item['template_id'],item['position'],level=130,career=(int(career)+1)%14,sex=next(iter(row['sex_demand'])))
                self.assertEqual(e.exception.code,-117014)

    def test_every_explicit_paired_slot_remains_available(self):
        paired=0
        for tid,r in self.c._items.items():
            if len(r['allowed_slots'])<2:continue
            paired+=1
            careers=set(range(14))
            for k in ('martial_art_demand','equip_careers'):
                if r[k] and -1 not in r[k]:careers&=set(r[k])
            for s in r['allowed_slots']:
                self.c.require_eligible(int(tid),s,level=255,career=min(careers),sex=r['sex_demand'][0])
        self.assertEqual(paired,237)
        self.assertEqual(self.c.positions(6001119),[10,11])

    def test_sex_enum_is_explicit_not_actor_model_gender(self):
        row=next(r for r in self.c._items.values() if r['sex_demand']==[1] and not r['expire_type'])
        tid=row['id'];careers=set(range(14))
        for field in ('martial_art_demand','equip_careers'):
            if row[field] and -1 not in row[field]:careers&=set(row[field])
        career=min(careers)
        slot=self.c.positions(tid)[0]
        self.c.require_eligible(tid,slot,level=255,career=career,sex=1)
        for sex in (None,2,3,0,True):
            with self.assertRaises(EquipmentError):self.c.require_eligible(tid,slot,level=255,career=career,sex=sex)

    def test_bind_on_use_preserves_other_flags(self):
        use=next(r['id'] for r in self.c._items.values() if r['binding']==1)
        none=next(r['id'] for r in self.c._items.values() if r['binding']==0)
        for flags in (0,1,2,6,128,255):
            self.assertEqual(self.c.flags_after_equip(use,flags),flags|1)
            self.assertEqual(self.c.flags_after_equip(none,flags),flags)
        self.assertEqual(self.c.flags_after_equip(6003084,1),1)

    def test_unrecovered_script_or_time_requirements_not_bypassed(self):
        base=self.c.row(6003084)
        for field,value in [('use_condition','UnrecoveredCondition()'),('condition_types',[9]),('preprocess_type',1),('extra_effect_type',1),('expire_type',3),('expire_type2',3),('count_limit_id',7)]:
            row=copy.deepcopy(base);row[field]=value
            doc=dict(schema='original-equipment-resources',version=1,source='fixture',source_sha256='fixture',table={},items={'6003084':row})
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'catalog.json';p.write_text(json.dumps(doc),encoding='utf-8')
                with self.assertRaises(EquipmentError):EquipmentCatalog(p).require_eligible(6003084,3,level=130,career=5)

    def test_explicit_name_query_does_not_invent_duplicate_ban(self):
        equipped=[EquipmentItem(6001119,1,10,1000,container=1),EquipmentItem(6001119,2,11,1000,container=52)]
        self.assertEqual(self.c.name_conflicts(6001119,equipped),[dict(position=10,template_id=6001119,name=self.c.row(6001119)['name'])])
        self.assertEqual(self.c.name_conflicts(6001119,equipped,exclude_position=10),[])
        self.c.require_eligible(6001119,11,level=130,career=5)

    def test_invalid_inputs_and_defensive_copies(self):
        for tid in (True,0,-1,2**32,'6003084'):
            with self.assertRaises(EquipmentError):self.c.row(tid)
        with self.assertRaises(EquipmentError):self.c.row(999999999)
        for overrides in [dict(slot=16),dict(slot=True),dict(level=0),dict(level=256),dict(level=True),dict(career=14),dict(career=True)]:
            args=dict(slot=3,level=130,career=5);args.update(overrides)
            with self.assertRaises(EquipmentError):self.c.require_eligible(6003084,**args)
        r=self.c.row(6003084);r['allowed_slots'].clear();r['raw_hex']=''
        self.assertEqual(self.c.positions(6003084),[3])
        self.assertEqual(len(self.c.row(6003084)['raw_hex']),0x6e8*2)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EquipmentTests))
    (HERE/'catalog_validation.json').write_text(json.dumps(dict(tests=result.testsRun,success=result.wasSuccessful(),failures=len(result.failures),errors=len(result.errors),rows=9421,paired_slot_templates=237,starter_careers=14),indent=2),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
