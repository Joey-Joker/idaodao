"""纯重新报价契约：目标可更新，施法者资源、身份和命中收益保持原签发。

当前仅普通和光18108001：原经脉18108100/18108200/18108300没有PreCast
回调；Entry属性投影、镇派与大悲不读被攻击目标HP/DP/位置。大悲会读取
源时间/位置/field，故保持已签发caster；目标Combatant及before_damage重算。
这里使用独立封印副本检查纯边界，真实ACK/Store由双Coordinator集成测试覆盖。
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,pickle,sys,unittest

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import fashion_youyu_effects as snapshots
import native_player_combat_phase as phase
from static.skill_semantics import test_player_combat_phase as source_tests


class PlayerRequoteContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_tests.PlayerSourceTests.setUpClass()
        cls.original=source_tests.PlayerSourceTests.original

    setUp=source_tests.PlayerSourceTests.setUp
    source=source_tests.PlayerSourceTests.source
    plan=source_tests.PlayerSourceTests.plan
    status=source_tests.PlayerSourceTests.status

    def target_snapshot(self,*,position=(350,0,100,0),powers=None):
        context=dict(scope=(source_tests.TARGET,1,'target-own-public-scene',0),position=position,
            wire_position=(350,0,1,0),powers={0:(100,500),3:(0,30)}if powers is None else powers,
            native_status={'steady_out':True})
        state={'status':{'target_guard':True},'buffs':{}}
        profile=self.e.profile
        lease=NS(actor=source_tests.TARGET,token='pure-target-snapshot',owner_thread=2)
        value=snapshots.Snapshot(snapshots._SEAL,object(),lease,777,8,9,10,pickle.dumps(profile,protocol=5),
            snapshots._profile_hash(profile),(),context['scope'],copy.deepcopy(state),state,
            context,('pure-target-view',),self.now,'')
        return replace(value,signature=snapshots._snapshot_hash(value))

    def current_plan(self,*,hit=True):
        plan=self.plan(hit=hit,damage=0)
        plan.update(expected_hp=(100,500),expected_dingli=(0,30),new_hp=(100,500),new_dingli=(0,30))
        return plan

    def test_rebase_reads_only_sealed_copy_and_preserves_every_source_fact(self):
        source=self.source();snapshot=self.target_snapshot()
        before=copy.deepcopy((source.facts,snapshot.context,snapshot.state,self.e.state,self.effect.powers))
        with patch.object(snapshots,'_check',side_effect=AssertionError('纯重新报价不得查询实时view')):
            facts=phase.rebase_target(source.facts,snapshot)
            modifiers=phase.quote_source(self.e.profile,source.before_state,facts)
        self.assertEqual(before,(source.facts,snapshot.context,snapshot.state,self.e.state,self.effect.powers))
        self.assertEqual(facts['target_powers'],{0:(100,500),3:(0,30)})
        self.assertEqual(facts['target_hp_before'],(100,500));self.assertTrue(facts['target_broken'])
        self.assertEqual(facts['target_state'],snapshot.state)
        self.assertEqual(facts['target_generation'],777);self.assertEqual(facts['distance'],350)
        self.assertEqual({k:v for k,v in facts.items()if k not in phase._TARGET_FACTS},
                         {k:v for k,v in source.facts.items()if k not in phase._TARGET_FACTS})
        self.assertEqual(modifiers,source.career_modifiers)
        facts['target_state']['status']['target_guard']=False
        self.assertTrue(snapshot.state['status']['target_guard'])

    def test_current_hp_dp_settle_with_real_hit_and_no_resource_or_rng_write(self):
        source=self.source();facts=phase.rebase_target(source.facts,self.target_snapshot())
        before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state))
        with self.assertRaisesRegex(ValueError,'结果'):
            phase.finish_source(source,self.current_plan())
        result=phase.finish_source(source,self.current_plan(),target_facts=facts)
        self.assertEqual(result.changes,{3:(25,110),9:(30,100)})
        self.assertEqual(result.facts,facts);self.assertTrue(phase.validate_result(result))
        self.assertEqual(before,(self.e.state,self.effect.powers,self.o.store.state))
        miss=phase.finish_source(source,self.current_plan(hit=False),target_facts=facts)
        self.assertEqual(miss.changes,{})

    def test_requote_and_settlement_recompute_on_original_source_snapshot(self):
        import native_zhenwu_mechanics as mechanics
        self.status('reversed_injury',amount=123)
        source=self.source();facts=phase.rebase_target(source.facts,self.target_snapshot())
        actual=mechanics.evaluate;seen=[]
        def observe(event,profile,state,context):
            seen.append((event,copy.deepcopy(context)))
            return actual(event,profile,state,context)
        with patch.object(mechanics,'evaluate',side_effect=observe):
            modifiers=phase.quote_source(self.e.profile,source.before_state,facts)
            result=phase.finish_source(source,self.current_plan(),target_facts=facts)
        self.assertEqual(modifiers.internal_attack_add,123)
        self.assertEqual([event for event,_ in seen],['before_damage','before_damage','hit'])
        for _,context in seen:
            self.assertEqual(context['target_powers'],{0:(100,500),3:(0,30)})
            self.assertEqual(context['target_position'],(350,0,100,0))
            self.assertEqual(context['powers'],source.before_powers)
            self.assertEqual(context['now'],source.facts['now'])
        self.assertTrue(phase.validate_result(result))

    def test_source_identity_resources_clock_and_extra_fields_cannot_be_replaced(self):
        source=self.source();facts=phase.rebase_target(source.facts,self.target_snapshot())
        changes={'powers':{0:(1,1)},'position':(1,0,100,0),'now':101.,'root':18102001,
            'phase':18102001,'flow':11,'generation':2,'ordinal':2,'event_id':'another-event',
            'scope':(source_tests.ACTOR,2,'test',0),'target':source_tests.TARGET+1,
            'damage_source_actor':source_tests.TARGET,'target_is_player':False,
            'already_applied_features':['shouzhong.injury_active']}
        for key,value in changes.items():
            with self.subTest(key=key):
                altered=dict(copy.deepcopy(facts),**{key:value})
                with self.assertRaisesRegex(ValueError,'源方资源'):
                    phase.finish_source(source,self.current_plan(),target_facts=altered)

    def test_wrong_snapshot_signature_actor_scene_or_layer_is_rejected(self):
        source=self.source();snapshot=self.target_snapshot()
        altered=copy.deepcopy(snapshot.context);altered['powers'][0]=(99,500)
        with self.assertRaisesRegex(ValueError,'封印'):
            phase.rebase_target(source.facts,replace(snapshot,context=altered))
        for key,value in(('scope',(source_tests.TARGET,2,'test',0)),('position',(350,0,100,1))):
            with self.subTest(key=key):
                context=copy.deepcopy(snapshot.context);context[key]=value
                changed=replace(snapshot,context=context,signature='')
                changed=replace(changed,signature=snapshots._snapshot_hash(changed))
                with self.assertRaisesRegex(ValueError,'场景或物理层'):
                    phase.rebase_target(source.facts,changed)
        facts=dict(source.facts,target=source_tests.TARGET+1)
        with self.assertRaisesRegex(ValueError,'目标身份'):
            phase.rebase_target(facts,snapshot)

    def test_ack_target_facts_still_require_original_range_layer_and_scope(self):
        source=self.source();facts=phase.rebase_target(source.facts,self.target_snapshot())
        for key,value in(('target_position',(2001,0,100,0)),('target_position',(350,0,100,1)),
            ('target_scope',(source_tests.TARGET,2,'test',0)),('distance',349),('target_distance',349)):
            with self.subTest(key=key):
                changed=dict(copy.deepcopy(facts),**{key:value})
                with self.assertRaisesRegex(ValueError,'原范围|地图或实例|距离'):
                    phase.finish_source(source,self.current_plan(),target_facts=changed)

    def test_result_signs_current_target_facts_and_owns_its_copy(self):
        source=self.source();facts=phase.rebase_target(source.facts,self.target_snapshot())
        result=phase.finish_source(source,self.current_plan(),target_facts=facts)
        facts['target_powers'][0]=(99,500)
        self.assertEqual(result.facts['target_powers'][0],(100,500))
        self.assertTrue(phase.validate_result(result))
        result.facts['target_state']['status']['target_guard']=False
        with self.assertRaisesRegex(ValueError,'签名'):
            phase.validate_result(result)


if __name__=='__main__':unittest.main()
