"""原变体物品脚本领养、完整档保护；附属被动技能不在本测试验收范围。"""
from pathlib import Path
from unittest.mock import patch
import copy,sys,tempfile,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.identity import test_native_identity_pets as fixtures
from static.identity.test_native_identity_contracts import ACTOR
from identity_pet_cage_catalog import catalog,cage,for_pet,_entry
from identity_hunting_pet_catalog import row
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from native_identity_pets import NativePets
import native_inventory_store as store_io

class VariantAdoption(unittest.TestCase):
    def setUp(self):
        writer=store_io.atomic_replace
        def guarded(path,data):
            self.assertTrue(Path(path).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            return writer(path,data)
        guard=patch.object(store_io,'atomic_replace',side_effect=guarded);guard.start();self.addCleanup(guard.stop)
        self.f=fixtures.Pets();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.base=copy.deepcopy(self.f.f.store.state);self.sources={tid:e for tid,e in catalog()['cages'].items()if e.get('join')=='explicit_variant_script'}
    def seed(self,tid,bound=1):
        state=copy.deepcopy(self.base);state.items=[NormalItem(tid,5333333,2,0,flags=bound),NormalItem(2002018,5333334,9,1,flags=1)]
        self.f.f.store._commit(state);return state
    def test_all14_exact_variant_items_both_bindings_owned_reload_replay_full_state(self):
        self.assertEqual(len(self.sources),14)
        for tid,entry in self.sources.items():
            for bound in(0,1):
                with self.subTest(item=tid,bound=bound):
                    before=self.seed(tid,bound);rt=NativePets(self.f.f.host)
                    self.assertIn('5333333',rt.capability()['cage_guids'])
                    out=rt.handle_request(0x3e80,self.f.open)
                    self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x48dd for p in out))
                    owned=rt.state['owned'];self.assertEqual(len(owned),1);pet=next(iter(owned.values()))
                    self.assertEqual(pet['type_id'],entry['pet_id'])
                    if entry['gender_rule']!=3:self.assertEqual(pet['gender'],entry['gender_rule']-1)
                    original=row(pet['type_id']);expected=int(original['original']['iAssignCommSkillNum'])
                    self.assertEqual(len(pet['common_skills']),expected)
                    pool=original['arrays'];positive={sid for sid,weight in zip(pool['mCommSkillArray'],pool['mCommSkillWeightArray'])if weight>0}
                    selected={s['skill_id']for s in pet['common_skills']}
                    self.assertTrue(selected<=positive)
                    if len(positive)==expected:self.assertEqual(selected,positive)
                    self.assertEqual((pet['birth_time'],pet['frozen_time']),(int(self.f.f.clock()),int(self.f.f.clock())))
                    self.assertEqual(rt.state['origins'][str(pet['rid'])]['cage_id'],tid)
                    after=copy.deepcopy(self.f.f.store.state)
                    self.assertEqual([(i.template_id,i.count,i.flags)for i in sorted(after.items,key=lambda i:i.position)],[(tid,1,bound),(2002018,9,1)])
                    after.items=before.items;after.identity['history']=before.identity['history']
                    self.assertEqual(after.achievements['counters']['782'],max(before.achievements.get('counters',{}).get('782',0),1))
                    after.achievements=before.achievements
                    after.identity['activities'].pop('pets');self.assertEqual(after,before)
                    loaded=PurchaseStore(self.f.f.path,ACTOR,self.f.f.policies,wall_clock=self.f.f.clock)
                    expected_state=copy.deepcopy(self.f.f.store.state);expected_state.items.sort(key=lambda i:(i.container,i.position))
                    self.assertEqual(loaded.state,expected_state);self.f.f.store.state=loaded.state
                    saved=self.f.f.path.read_bytes();rt=NativePets(self.f.f.host);rt.handle_request(0x3e80,self.f.open)
                    self.assertEqual(self.f.f.path.read_bytes(),saved);self.assertEqual(len(rt.state['owned']),1)
    def test_all14_disk_failures_never_consume_or_add_pet_then_retry(self):
        for tid in self.sources:
            with self.subTest(item=tid):
                before=self.seed(tid);saved=self.f.f.path.read_bytes();rt=NativePets(self.f.f.host)
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    with self.assertRaises(OSError):rt.handle_request(0x3e80,self.f.open)
                self.assertEqual(self.f.f.store.state,before);self.assertEqual(self.f.f.path.read_bytes(),saved)
                rt.handle_request(0x3e80,self.f.open);self.assertEqual(next(iter(rt.state['owned'].values()))['type_id'],tid)
    def test_canonical_capture_and_propagation_associations_are_preserved(self):
        for tid,entry in self.sources.items():
            with self.subTest(item=tid):
                self.assertNotEqual(entry['canonical_associated_template'],tid)
                self.assertEqual(cage(tid)['pet_id'],tid)
                with self.assertRaises(ValueError):for_pet(tid)
    def test_variant_join_still_rejects_different_target_extra_effect_and_batch(self):
        for tid,entry in self.sources.items():
            for field,value in(('other_effect','ActorAddPet(30101001, 3)'),('condition','return true'),('skill',1),('other_batch_effect','AddGoods(1,1)'),('use_num',-1),('batch_max',2)):
                with self.subTest(item=tid,field=field):
                    raw=copy.deepcopy(entry['raw']);raw[field]=value
                    with self.assertRaises(ValueError):_entry(tid,tid,{str(tid):raw},{str(tid):entry['normal']})

if __name__=='__main__':unittest.main()
