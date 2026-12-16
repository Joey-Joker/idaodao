"""Actual shield + chained rebirth quotes share one temporary-store commit."""
from pathlib import Path
import copy,sys,tempfile,unittest
from dataclasses import dataclass
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_combat_effect_pipeline import quote,validate,committed
from native_wudu_bianfu import BianfuShield,ENTRY
from native_purchase_store import PurchaseStore

ACTOR=0x1000000001234
SCOPE=(ACTOR,10940,'scene',1)

@dataclass(frozen=True)
class RebirthPlan:
    version:int
    before:tuple
    changes:tuple
    damage_remaining:int
    feedback_damage:int
    packets:tuple=()
    def power_changes(self):return dict(self.changes)

class Rebirth:
    def __init__(self):self.version=0
    def quote_damage(self,scope,event,damage,powers,*,expected_hp=None):
        self_snapshot=tuple(sorted(powers.items()))
        lethal=damage>=powers[0][0]
        return RebirthPlan(self.version,self_snapshot,((0,(25,powers[0][1])),)if lethal else (),0 if lethal else damage,damage)
    def validate(self,plan,powers):
        if plan.version!=self.version or plan.before!=tuple(sorted(powers.items())):raise ValueError('Rebirth CAS')
    def commit(self,plan,powers):self.validate(plan,powers);self.version+=1

def shield(powers):
    controller=BianfuShield(ACTOR,clock=lambda:100.)
    plan=controller.quote_open(SCOPE,1,dict(id=5,skills=[ENTRY]),powers)
    controller.commit(plan,powers)
    return controller

class IncomingPipelineTests(unittest.TestCase):
    def test_shield_precedes_hp_and_commits_once(self):
        powers={0:(80,100),1:(100,100),9:(100,100)};c=shield(powers);before=c.state
        p=quote(SCOPE,'npc:1',90,powers,[c])
        self.assertEqual(c.state,before);self.assertEqual(p.hp_after,(60,100))
        self.assertEqual(p.feedback_damage,20);self.assertEqual(p.power_changes(),{0:(60,100),9:(0,100)})
        validate(p,SCOPE,powers);committed(p)
        self.assertEqual(powers[0],(80,100));self.assertFalse(c.can_cancel(SCOPE))
        with self.assertRaises(ValueError):validate(p,SCOPE,powers)
    def test_rebirth_retains_each_stage_old_snapshot(self):
        powers={0:(20,100),1:(100,100),9:(10,100)};c=shield(powers);rebirth=Rebirth()
        p=quote(SCOPE,'npc:2',60,powers,[c,rebirth])
        self.assertEqual(p.hp_after,(25,100));self.assertFalse(p.killed)
        self.assertEqual(p.feedback_damage,53)
        self.assertIn((9,10,100),p.stages[0].before)
        self.assertIn((9,0,100),p.stages[1].before)
        validate(p,SCOPE,powers);committed(p)
        self.assertEqual(rebirth.version,1)
    def test_real_qls_controller_after_real_shield_and_restart(self):
        from native_shenbing_advanced_qls import QlsController,PROPOSED_LOCAL_POLICY
        from shenbing_state import default_progress
        progress=default_progress();progress['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);progress['qls_enabled']=1
        powers={0:(20,100),1:(100,100),9:(10,100)};c=shield(powers)
        rebirth=QlsController(ACTOR,lambda:progress,policy=PROPOSED_LOCAL_POLICY,clock=lambda:100.)
        p=quote(SCOPE,'npc:real-qls',60,powers,[c,rebirth])
        self.assertEqual(p.hp_after,(25,100));self.assertFalse(p.killed);self.assertEqual(p.feedback_damage,53)
        validate(p,SCOPE,powers);committed(p)
        saved=rebirth.dump_runtime();self.assertEqual(saved['ready_at'],400.)
        fresh=QlsController(ACTOR,lambda:progress,policy=PROPOSED_LOCAL_POLICY,runtime=saved,clock=lambda:104.)
        hit=quote(SCOPE,'npc:after-relog',60,{0:(20,100),1:(100,100)},[fresh])
        self.assertTrue(hit.killed) # invulnerability expired; 300s revival ICD persisted
    def test_failed_real_store_write_advances_neither_shield_nor_rebirth(self):
        powers={0:(20,100),1:(100,100),9:(10,100)};c=shield(powers);rebirth=Rebirth()
        with tempfile.TemporaryDirectory()as temp:
            store=PurchaseStore(Path(temp)/'role.mall.json',ACTOR,{},initial_powers={i:powers[i]for i in(0,1)},initial_wallets=dict(points=0,bound_points=0,score=0))
            store._commit(store.state);original=store.path.read_bytes();old=c.state
            p=quote(SCOPE,'npc:3',60,powers,[c,rebirth]);proposed=copy.deepcopy(store.state)
            proposed.powers[0]=p.hp_after;validate(p,SCOPE,powers)
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
                with self.assertRaises(OSError):store._commit(proposed)
            self.assertEqual(store.path.read_bytes(),original);self.assertEqual(c.state,old);self.assertEqual(rebirth.version,0)
            store._commit(proposed);committed(p)
            self.assertEqual(store.state.powers[0],(25,100));self.assertEqual(rebirth.version,1)
    def test_foreign_scope_stale_pool_and_already_dead_reject_before_commit(self):
        powers={0:(80,100),9:(100,100)};c=shield(powers);p=quote(SCOPE,'npc:4',90,powers,[c])
        with self.assertRaises(ValueError):validate(p,(ACTOR,10940,'other',1),powers)
        with self.assertRaises(ValueError):validate(p,SCOPE,{**powers,9:(99,100)})
        with self.assertRaises(ValueError):quote(SCOPE,'dead',1,{**powers,0:(0,100)},[c])
    def test_no_controllers_preserves_original_lethal_damage(self):
        p=quote(SCOPE,'npc:5',100,{0:(80,100)},[])
        self.assertEqual(p.hp_after,(0,100));self.assertTrue(p.killed)
        self.assertEqual(p.feedback_damage,100)

class DungeonIncomingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics import test_career_incoming_runtime as fixture
        fixture.IncomingRuntimeTests.setUpClass()
    def case(self):
        from static.skill_semantics import test_career_incoming_runtime as fixture
        from native_wudu_bianfu import WUQU
        h=fixture.IncomingRuntimeTests();self.addCleanup(h.doCleanups);c=h.case(5,enabled=False,groups=(WUQU,))
        c.rt=c.r;c.terrain=c.f.terrain;c.mall=c.f.mall;c.skill=c.skills
        c.profile['fight'][0]=100;c.profile['powers'][0]=100;c.skills.update_profile(c.profile)
        proposed=copy.deepcopy(c.store.state);proposed.powers[0]=(100,100);c.rt._commit(proposed)
        c.effect.powers[9]=(1000,1000)
        c.route(ENTRY,701);self.assertTrue(c.skill.entry_skills.last_result['accepted'])
        sh=c.skill.entry_skills.bianfu_controller;c.clock.advance(1)
        c.rt.boss['skill_ready']={};c.rt.boss['skill_index']=0;c.rt.boss['next_attack']=0
        return c,sh
    def incoming(self,c,*args,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        plan=quote_npc_attack(*args,**kwargs)
        plan.update(damage=c.store.state.powers[0][0],incoming_damage=10000,new_hp=(0,100),killed=True)
        return plan
    def test_real_runtime_does_not_cap_ten_thousand_damage_to_one_hundred_before_shield(self):
        c,sh=self.case()
        with patch('native_dungeon_runtime.quote_npc_attack',side_effect=lambda *a,**kw:self.incoming(c,*a,**kw))as npc:
            packets=c.rt._attack(c.terrain.point)
        self.assertTrue(npc.call_args.kwargs['incoming'])
        self.assertEqual(c.store.state.powers[0],(0,100));self.assertEqual(c.effect.powers[9],(0,1000))
        self.assertFalse(sh.can_cancel((c.mall.actor,10940,c.c.npcs.scene,c.rt.context['id'])))
        self.assertTrue(packets)
    def test_runtime_store_failure_keeps_live_shield_and_resource_pool(self):
        c,sh=self.case();before=sh.state;raw=c.store.path.read_bytes()
        with patch('native_dungeon_runtime.quote_npc_attack',side_effect=lambda *a,**kw:self.incoming(c,*a,**kw)):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
                with self.assertRaises(OSError):c.rt._attack(c.terrain.point)
        self.assertEqual(c.store.path.read_bytes(),raw);self.assertEqual(sh.state,before)
        self.assertEqual(c.store.state.powers[0],(100,100));self.assertEqual(c.effect.powers[9],(1000,1000))

if __name__=='__main__':unittest.main()
