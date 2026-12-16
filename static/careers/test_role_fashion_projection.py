"""Offline projection tests; never load/save production role state."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from role_fashion_projection import (project_fashion_set,project_role_fashion,
    role_fashion_equipment,project_role_appearance,FashionProjectionError,CATALOG)
from fashion_protocol import build_set_wire,decode_set_wire
from native_items import EquipmentItem

class FashionProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=json.loads(CATALOG.read_text(encoding='utf-8'))
    def state(self,ids):
        owned={fid:0 for fid in ids if fid and not self.catalog['fashions'][str(fid)]['not_need_collect']}
        return SimpleNamespace(fashion_active=1,fashion_sets={1:build_set_wire(ids,name='测试搭配').hex()},fashion_owned=owned)

    def test_exact_yuan1_outfit_all_eight_positions(self):
        ids=[0]*35
        for slot,fid in {0:1058,1:8051,2:1059,3:1060,6:1061,13:3986,17:2045,34:8399}.items():ids[slot]=fid
        state=self.state(ids);out=project_role_fashion(state,catalog=self.catalog,now=1000)
        self.assertEqual(len(state.fashion_owned),6)
        self.assertEqual(len(out['equipment']),51)
        self.assertEqual(len(out['selected']),8)
        for slot,fid in enumerate(ids):
            expected=self.catalog['fashions'][str(fid)]['item_id'] if fid else 0
            self.assertEqual(out['equipment'][16+slot],expected)
        self.assertEqual(out['equipment'][33],self.catalog['fashions']['2045']['item_id'])
        self.assertEqual(out['equipment'][50],self.catalog['fashions']['8399']['item_id'])
        self.assertEqual(out['equipment'][29],self.catalog['fashions']['3986']['item_id'])
        self.assertEqual(out['fashion_ids'],ids)

    def test_every_catalog_slot_domain_is_item_template(self):
        seen=set();tested=0
        for row in self.catalog['fashions'].values():
            slots=row.get('allowed_set_slots')
            if not slots:continue
            for slot in slots:
                ids=[0]*35;ids[slot]=row['fashion_id']
                out=project_fashion_set(build_set_wire(ids),catalog=self.catalog)
                self.assertEqual(out['equipment'][slot+16],row['item_id'])
                self.assertEqual(sum(bool(i) for i in out['equipment']),1)
                seen.add(slot);tested+=1
        self.assertTrue({0,1,2,3,6,13,17,28,29,30,31,32,34}<=seen)
        self.assertGreater(tested,5000)

    def test_base_equipment_preserved_and_fashion_absolute(self):
        base=list(range(1,52));before=base[:]
        ids=[0]*35;ids[2]=1059
        out=project_fashion_set(build_set_wire(ids),catalog=self.catalog,equipment=base)
        self.assertEqual(base,before)
        self.assertEqual(out['equipment'][:16],base[:16])
        self.assertEqual(out['equipment'][18],self.catalog['fashions']['1059']['item_id'])
        self.assertEqual(out['equipment'][16:18],[0,0])
        self.assertEqual(out['equipment'][33],0)
        self.assertEqual(out['equipment'][50],0)

    def test_active_zero_does_not_choose_or_create_saved_set(self):
        state=self.state([1058]+[0]*34);state.fashion_active=0
        before=copy.deepcopy(state.__dict__)
        self.assertEqual(role_fashion_equipment(state,catalog=self.catalog),[0]*51)
        self.assertEqual(state.__dict__,before)

    def test_metadata_retained_without_interpreting_ids(self):
        ids=[0]*35;ids[0]=1058
        dye=[0]*35;dye[0]=321;tie=[0]*35;tie[0]=654
        wire=build_set_wire(ids,name='衣柜',dye=dye,tie_dye=tie,face_model_slot=7)
        decoded=decode_set_wire(wire);out=project_fashion_set(wire,catalog=self.catalog)
        for key in ('name','face_model_slot','adjustment_count','adjustments'):self.assertEqual(out[key],decoded[key])
        self.assertEqual(out['dye'],dye);self.assertEqual(out['tie_dye'],tie)
        self.assertEqual(out['equipment'][16],self.catalog['fashions']['1058']['item_id'])
        # Valid native18-byte adjustment record retained verbatim.
        adjusted=wire[:-8]+struct.pack('>i',1)+bytes(range(18))+wire[-4:]
        out=project_fashion_set(adjusted,catalog=self.catalog)
        self.assertEqual(out['adjustment_count'],1);self.assertEqual(out['adjustments'],bytes(range(18)))

    def test_unknown_unowned_wrong_slot_refused_and_expired_hidden(self):
        state=self.state([1058]+[0]*34);state.fashion_owned={}
        with self.assertRaises(FashionProjectionError):project_role_fashion(state,catalog=self.catalog,now=1000)
        state.fashion_owned={1058:1000}
        expired=project_role_fashion(state,catalog=self.catalog,now=1000)
        self.assertEqual(expired['selected'],[]);self.assertEqual(expired['equipment'][16],0)
        state.fashion_owned={1058:1001}
        self.assertEqual(len(project_role_fashion(state,catalog=self.catalog,now=1000)['selected']),1)
        ids=[0]*35;ids[0]=1059
        with self.assertRaises(FashionProjectionError):project_fashion_set(build_set_wire(ids),catalog=self.catalog)
        missing=next(i for i in range(1,10000) if str(i) not in self.catalog['fashions'])
        ids[0]=missing
        with self.assertRaises(FashionProjectionError):project_fashion_set(build_set_wire(ids),catalog=self.catalog)
        corrupt=self.state([0]*35);corrupt.fashion_sets={1:build_set_wire(ids).hex()};corrupt.fashion_owned={missing:1}
        with self.assertRaises(FashionProjectionError):project_role_fashion(corrupt,catalog=self.catalog,now=1000)

    def test_bad_state_never_silently_replaces_outfit(self):
        for state in [dict(fashion_active=1,fashion_sets={}),dict(fashion_active=True),dict(fashion_active=31),dict(fashion_active=1,fashion_sets={1:'not-hex'}),dict(fashion_active=1,fashion_sets={1:'00'})]:
            before=copy.deepcopy(state)
            with self.assertRaises(FashionProjectionError):project_role_fashion(state,catalog=self.catalog)
            self.assertEqual(state,before)
        with self.assertRaises(FashionProjectionError):project_fashion_set(b'',catalog=self.catalog)
        with self.assertRaises(FashionProjectionError):project_fashion_set(build_set_wire(),catalog=self.catalog,equipment=[0]*44)
        with self.assertRaises(FashionProjectionError):project_fashion_set(build_set_wire(),catalog=self.catalog,equipment=[False]*51)
        with self.assertRaises(FashionProjectionError):project_role_fashion(dict(fashion_active=0),catalog=self.catalog,now=float('nan'))

    def test_no_state_or_catalog_mutation(self):
        state=self.state([1058]+[0]*34);before=copy.deepcopy(state.__dict__)
        out=project_role_fashion(state,catalog=self.catalog,now=1000)
        out['equipment'][16]=999;out['fashion_ids'].clear()
        self.assertEqual(state.__dict__,before)
        self.assertEqual(role_fashion_equipment(state,catalog=self.catalog,now=1000)[16],self.catalog['fashions']['1058']['item_id'])

    def test_saved_physical_equipment_excludes_lingshi_position_overlap(self):
        state=self.state([1058]+[0]*34)
        state.equipped=[EquipmentItem(11111,1,0,1000,container=1),EquipmentItem(22222,2,1,1000,container=1),EquipmentItem(33333,3,0,1000,container=52)]
        before=copy.deepcopy(state.__dict__)
        out=project_role_appearance(dict(actor_id=123),state,catalog=self.catalog,now=1000)
        self.assertEqual(out['actor_id'],123)
        self.assertEqual(out['equipment'][:3],[11111,22222,0])
        self.assertEqual(out['equipment'][16],self.catalog['fashions']['1058']['item_id'])
        self.assertEqual(state.__dict__,before)
        state.equipped.append(EquipmentItem(44444,4,0,1000,container=1))
        with self.assertRaises(FashionProjectionError):project_role_appearance(dict(actor_id=123),state,catalog=self.catalog)

    def test_missing_save_does_not_create_or_project_empty_wardrobe(self):
        role=dict(actor_id=123)
        self.assertIsNone(project_role_appearance(role,None,catalog=self.catalog))
        self.assertEqual(role,dict(actor_id=123))
        with self.assertRaises(FashionProjectionError):project_role_appearance(dict(actor_id=True),None,catalog=self.catalog)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FashionProjectionTests))
    (HERE/'role_fashion_projection_validation.json').write_text(json.dumps(dict(tests=result.testsRun,success=result.wasSuccessful(),failures=len(result.failures),errors=len(result.errors)),indent=2),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
