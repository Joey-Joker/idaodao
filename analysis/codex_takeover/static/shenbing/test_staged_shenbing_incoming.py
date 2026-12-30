"""已发布的真实DungeonRuntime/Store桥；保留历史文件名，使用当前生产源码。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

class StagedIncomingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.test_combat_incoming_pipeline import DungeonIncomingIntegrationTests
        DungeonIncomingIntegrationTests.setUpClass()
    def case(self):
        from static.test_combat_incoming_pipeline import DungeonIncomingIntegrationTests
        from native_shenbing_combat import ShenbingCombat
        h=DungeonIncomingIntegrationTests();self.addCleanup(h.doCleanups);c,shield=h.case()
        proposed=copy.deepcopy(c.store.state)
        proposed.shenbing['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);proposed.shenbing['qls_enabled']=1
        c.rt._commit(proposed)
        scope=(c.mall.actor,c.rt.context['map_id'],c.c.npcs.scene,c.rt.context['id'])
        self.now=100.
        god=ShenbingCombat(c.mall.actor,c.store,scope_provider=lambda:scope,clock=lambda:self.now)
        c.c.shenbing_combat=god
        c.rt.boss['skill_ready']={};c.rt.boss['skill_index']=0;c.rt.boss['next_attack']=0
        return c,shield,god,scope
    def attack(self,c):
        from static.test_combat_incoming_pipeline import DungeonIncomingIntegrationTests
        h=DungeonIncomingIntegrationTests()
        with patch('native_dungeon_runtime.quote_npc_attack',side_effect=lambda *a,**kw:h.incoming(c,*a,**kw))as quote:
            result=c.rt._attack(c.terrain.point)
        return result,quote.call_args
    def test_actual_runtime_shield_then_rebirth_one_store_and_no_defeat(self):
        from native_shenbing_combat_runtime import runtime_part
        from native_purchase_store import PurchaseStore
        from native_shenbing_combat import ShenbingCombat
        c,shield,god,scope=self.case()
        with patch.object(c.store,'_commit',wraps=c.store._commit)as commits:
            packets,args=self.attack(c)
        self.assertEqual(commits.call_count,1);self.assertTrue(args.kwargs['incoming'])
        self.assertEqual(c.store.state.powers[0],(25,100));self.assertEqual(c.effect.powers[9],(0,1000))
        self.assertEqual(runtime_part(c.store.state.shenbing_runtime,'qls',actor=c.mall.actor)['ready_at'],400.)
        self.assertIsNone(c.rt.dead_at);self.assertFalse(shield.can_cancel(scope));self.assertTrue(packets)
        reopened=PurchaseStore(c.store.path,c.mall.actor,c.store.policies,initial_powers={0:(100,100),1:(100,100)},
            initial_wallets=dict(points=0,bound_points=0,score=0))
        self.now=104.;fresh=ShenbingCombat(c.mall.actor,reopened,clock=lambda:self.now)
        self.assertEqual(fresh.qls.runtime.ready_at,400.);self.assertFalse(fresh.can_defend(scope))
    def test_failed_runtime_write_changes_neither_shield_nor_revival_cd(self):
        c,shield,god,scope=self.case();raw=c.store.path.read_bytes();old=copy.deepcopy(shield.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.attack(c)
        self.assertEqual(c.store.path.read_bytes(),raw);self.assertEqual(shield.state,old)
        self.assertEqual(god.qls.runtime.ready_at,0);self.assertEqual(c.store.state.powers[0],(100,100))
    def test_new_scene_reusing_instance_npc_and_wire_flow_is_a_distinct_hit(self):
        c,shield,god,scope=self.case();self.attack(c)
        c.skill.entry_skills.reset()
        c.c.npcs.scene=c.rt.scene='fedcba9876543210fedcba9876543210'
        new_scope=(scope[0],scope[1],c.c.npcs.scene,scope[3]);god.scope_provider=lambda:new_scope
        c.rt.flow=0
        c.rt.boss['skill_ready']={};c.rt.boss['skill_index']=0;c.rt.boss['next_attack']=0
        self.now=104.;self.attack(c)
        self.assertEqual(c.store.state.powers[0],(0,100));self.assertEqual(god.qls.runtime.ready_at,400.)

if __name__=='__main__':unittest.main()
