"""Original61..95 treasure NPCs through real temporary paid/spawn/combat path."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity_treasure as f
from identity_treasure_catalog import catalog
from identity_treasure_npcs import definition
from native_purchase_store import PurchaseStore
from skill_protocol import build_cast_visual_probe
class LowerTreasureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f.ModernTreasureTests.setUpClass();cls.policies=f.ModernTreasureTests.policies;cls.profile=f.ModernTreasureTests.profile
    setUp=f.ModernTreasureTests.setUp;set_draws=f.ModernTreasureTests.set_draws
    complete=f.ModernTreasureTests.complete;count=f.ModernTreasureTests.count
    def test_ten_actual_lower_branches_charge_spawn_exact_fixed_hp_and_reload(self):
        for level in(61,71,81,86,91):
            for ordinal in(0,1):
                with self.subTest(level=level,ordinal=ordinal):
                    self.setUp();self.c.role['level']=level
                    branches=catalog().branches(catalog().reward(10001,level,1));npcs=[b for b in branches if b['type']=='TREASURE_REWARD_TYPE_NPC'and b['weight']][:2]
                    chosen=npcs[ordinal];offset=sum(b['weight']for b in branches[:branches.index(chosen)])
                    self.set_draws(offset,0);raw=f.request();self.rt.handle_request(0x4807,raw);out=self.complete()
                    self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in out));self.assertEqual(len(self.rt.combat.visible),1)
                    target=next(iter(self.rt.combat.visible));mob=self.rt.combat.state['mobs'][target];d=definition(chosen['id'],level)
                    self.assertEqual(mob['template_id'],chosen['id']);self.assertEqual(tuple(mob['hp']),(d['hp'],)*2);self.assertEqual(d['composition_policy'],None)
                    self.assertEqual(self.count(2100123),29);self.assertEqual(self.store.state.identity['vitality']['current'],63700)
                    self.assertEqual(PurchaseStore(self.path,f.ACTOR,self.policies,wall_clock=self.clock).state,self.store.state)
                    saved=self.path.read_bytes();self.rt.handle_request(0x4807,raw);self.assertEqual(saved,self.path.read_bytes())
    def test_lowest_branch_real_death_does_not_replace_original_npc_with_items(self):
        self.c.role['level']=61;self.set_draws(50_000_000,0);raw=f.request();self.rt.handle_request(0x4807,raw);self.complete()
        self.assertEqual(next(iter(self.rt.combat.state['mobs'].values()))['template_id'],30103104)
        for i in(2,3,7,8):self.c.profile['fight'][i]=10_000_000
        self.c.profile['fight'][37]=1_000_000;target=next(iter(self.rt.combat.visible));cast=f.cast(17121901,770,target)
        self.assertIsNone(self.rt.preflight(0x172,cast));self.rt.accepted([build_cast_visual_probe(17121901,f.ACTOR,770,routine=0x101)])
        self.assertFalse(self.rt.combat.state['mobs'][target]['alive']);self.rt.poll_replies();self.assertFalse(self.rt.state['active'])
        self.assertEqual(self.count(2100123),29);self.assertFalse(any(self.count(t)for t in(530023,530013,530003)))
if __name__=='__main__':unittest.main()
