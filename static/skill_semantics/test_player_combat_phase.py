"""纯源方提案边界：隔离owner账本，尚未接入真人关系或网络事务。"""
from pathlib import Path
from types import SimpleNamespace as NS
from dataclasses import replace
import copy,json,sys,unittest
from unittest.mock import patch
ROOT_DIR=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT_DIR))
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_entry_skills import EntrySkills
from native_career_mechanic_state import NAMESPACE
from native_knack_effects import expand_groups
import native_player_combat_phase as phase

ACTOR=(1<<48)+123
TARGET=(1<<48)+456


class PlayerSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.original=load_profiles(130)[0]

    def setUp(self):
        self.now=100.
        profile=enhance_profile(dict(copy.deepcopy(self.original),_description_semantics_enabled=True))
        e=EntrySkills(ACTOR,profile,lambda:self.now)
        powers={i:(v,v)for i,v in enumerate(profile['powers'])if v>0 or i in(0,1,3,4,9,10)}
        powers[3]=(20,powers[3][1]);powers[9]=(20,powers[9][1]);self.effect=NS(powers=powers)
        o=NS(map_id=1,scene='test',mall=NS(actor=ACTOR),
            store=NS(state=NS(powers={i:powers[i]for i in(0,1,4)})))
        self.position=(0,0,100,0);o.active=lambda:True
        o._sample=lambda:dict(physical_position=self.position[:3],position=(*self.position[:2],1,self.position[3]))
        o.c=NS(active=[NS(entry_skills=e),NS(bag=NS(effect_handler=self.effect))],profile=profile)
        e._career_cast_owner=o;e.scope=(ACTOR,1,'test',0);e.state=e.fresh_state(e.scope);e.generation=1
        self.context=dict(scope=e.scope,powers=copy.deepcopy(powers),position=self.position,target=TARGET,
            target_position=(100,0,100,0),target_powers={0:(500,500),3:(30,30)},flow=10)
        self.issued=dict(kind='default',root=phase.ROOT,skill=phase.ROOT,flow=10,generation=1,
            ordinal=1,last=True,valid=True,expires=105)
        e.issued={b'isolated-issued-record':self.issued}
        o.casts={(phase.ROOT,10):dict(serial=1,charged=True,entry_controller=id(e),entry_generation=1,
            entry_scope=dict(actor=ACTOR,map_id=1,scene='test',instance=0,boss=TARGET,generation=1),
            request=dict(selected_target_id=TARGET))}
        self.e=e;self.o=o

    def source(self):return phase.prepare_source(self.o,self.e,self.issued,self.context)

    def plan(self,*,hit=True,damage=0):
        return dict(caster=ACTOR,target=TARGET,skill_id=phase.ROOT,
            hits=[dict(skill_id=phase.ROOT,hit=hit,critical=False,blocked=False)],
            expected_hp=(500,500),expected_dingli=(30,30),new_hp=(500-damage,500),new_dingli=(30,30),
            damage=damage,dingli_damage=0,killed=False)

    def status(self,key,**values):
        own=self.e.state.setdefault(NAMESPACE,{}).setdefault('0',dict(statuses={},once=[],counters={}))
        own['statuses'][key]=dict(until=self.now+20,source=phase.ROOT,**values)

    def test_original_single_leaf_current_dingli_and_range_are_retained(self):
        self.assertEqual(phase.preflight_source(self.o,self.e,self.context)['maximum_range'],2000)
        s=self.source();self.assertEqual((s.caster.actor_id,s.caster.kind,s.caster.dingli),(ACTOR,'player',20))
        node=s.caster.skill_catalog['nodes'][str(phase.ROOT)]
        self.assertEqual(node['fields']['m_nLifeDamageValue'],14)
        self.assertAlmostEqual(node['fields']['m_fLifeDamageFactor'],.43875)
        self.assertEqual(s.row['selection']['distanceMax'],2000)
        self.assertTrue(phase.validate_source(s))

    def test_zero_hp_damage_real_hit_still_quotes_yin_and_dingli_without_mutation(self):
        before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state))
        s=self.source();result=phase.finish_source(s,self.plan())
        self.assertTrue(result.hit);self.assertEqual(result.changes,{3:(25,110),9:(30,100)})
        self.assertTrue(phase.validate_result(result))
        self.assertEqual((self.e.state,self.effect.powers,self.o.store.state),before)
        self.assertFalse(self.issued.get('done',False))
        self.assertEqual(result.state['status']['career_public_combat'],
                         self.e.state['status']['career_public_combat'])

    def test_positive_hit_quotes_existing_combat_lease_without_installing_before_ack(self):
        from native_career_public_combat import SECONDS, POLICY
        source=self.source();before=copy.deepcopy(self.e.state)
        facts=dict(source.facts,target_generation=5678)
        plan=dict(self.plan(damage=5),quoted_at=101.)
        result=phase.finish_source(source,plan,target_facts=facts)
        lease=result.state['status']['career_public_combat']
        self.assertEqual(lease['until'],101.+SECONDS)
        self.assertEqual((lease['target'],lease['target_generation']),(TARGET,5678))
        self.assertEqual((lease['source_root'],lease['flow'],lease['ordinal'],lease['policy']),
                         (phase.ROOT,10,1,POLICY))
        self.assertEqual(self.e.state,before)
        self.assertTrue(phase.validate_result(result))

    def test_real_miss_quotes_no_resource_reward(self):
        result=phase.finish_source(self.source(),self.plan(hit=False))
        self.assertFalse(result.hit);self.assertEqual(result.changes,{})
        self.assertEqual(result.state['status']['career_public_combat'],
                         self.e.state['status']['career_public_combat'])
        with self.assertRaisesRegex(ValueError,'未命中'):
            phase.finish_source(self.source(),self.plan(hit=False,damage=3))

    def test_pool_maximum_clamp_and_existing_hit_receipt_do_not_duplicate(self):
        self.effect.powers[3]=(109,110);self.effect.powers[9]=(99,100)
        self.context['powers']=copy.deepcopy(self.effect.powers)
        s=self.source();a=phase.finish_source(s,self.plan())
        self.assertEqual(a.changes,{3:(110,110),9:(100,100)})
        b=phase.finish_source(s,self.plan());self.assertEqual(a.changes,b.changes)
        self.e.state=a.state;self.effect.powers.update(a.changes)
        with self.assertRaises(ValueError):phase.validate_source(s)

    def test_source_passives_and_live_stat_leases_survive_projection(self):
        self.e.profile['_knack_deco_groups']=[18102100,18102200]
        self.e.profile['deco_ids']=expand_groups(self.e.profile['_knack_deco_groups'])
        self.effect.powers[10]=(1,3)
        self.context['powers'][10]=(1,3)
        self.status('reversed_injury',amount=123)
        self.status('cannot_block:'+str(TARGET))
        self.e.state['status']['offense_until']=self.now+3
        base=sum(self.e.profile['fight'][i]for i in(7,8))
        s=self.source()
        self.assertAlmostEqual(sum(s.caster.stats.external_attack),base*1.2)
        self.assertAlmostEqual(s.career_modifiers.internal_attack_factor,1.08)
        self.assertAlmostEqual(s.career_modifiers.crit_add,.08)
        self.assertEqual(s.career_modifiers.internal_attack_add,123)
        self.assertFalse(s.career_modifiers.unblockable)

    def test_candidate_context_cannot_suppress_passives_or_rewrite_identity(self):
        self.status('reversed_injury',amount=123)
        self.context.update(already_applied_features=['shouzhong.injury_active'],root=99,phase=99,generation=999)
        s=self.source();self.assertEqual(s.facts['root'],phase.ROOT)
        self.assertEqual(s.facts['generation'],1);self.assertEqual(s.career_modifiers.internal_attack_add,123)

    def test_cloned_phase_unpaid_cast_and_changed_original_selection_reject(self):
        with self.assertRaisesRegex(ValueError,'签发'):
            phase.prepare_source(self.o,self.e,copy.deepcopy(self.issued),self.context)
        cast=self.o.casts[(phase.ROOT,10)];cast['charged']=False
        with self.assertRaisesRegex(ValueError,'付款'):self.source()
        cast['charged']=True;cast['request']['selected_target_id']=TARGET+1
        with self.assertRaisesRegex(ValueError,'选中'):self.source()

    def test_wrong_root_leaf_ordinal_last_or_finished_record_reject(self):
        for name,value in(('root',18102001),('skill',18108101),('ordinal',2),('last',False),('done',True),('kind','root')):
            with self.subTest(name=name):
                before=dict(self.issued);self.issued[name]=value
                expected='和光段号'if name in('ordinal','last')else'DEFAULT'
                with self.assertRaisesRegex(ValueError,expected):self.source()
                self.issued.clear();self.issued.update(before)

    def test_preflight_allows_armed_status_without_mutation_but_rejects_active_driver(self):
        for key in('chongying_armed',f'empowered:{phase.ROOT}:2:10'):
            self.status(key)
            before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state,self.issued))
            self.assertEqual(phase.preflight_source(self.o,self.e,self.context)['maximum_range'],2000)
            self.assertEqual((self.e.state,self.effect.powers,self.o.store.state,self.issued),before)
            self.e.state[NAMESPACE]['0']['statuses'].clear()
        self.status(f'empowered:{phase.ROOT}:1:10')
        source=self.source()
        self.assertIs(source.facts['zhenwu_empowered_heguang'],False)
        self.assertEqual((source.career_modifiers.damage_factor,source.career_modifiers.dingli_factor),(1.,1.))
        self.e.state[NAMESPACE]['0']['statuses'].clear();self.e._career_driver_parent=NS(active={})
        before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state,self.issued))
        with self.assertRaisesRegex(ValueError,'驱影'):phase.preflight_source(self.o,self.e,self.context)
        self.assertEqual((self.e.state,self.effect.powers,self.o.store.state,self.issued),before)

    def test_range_layer_dead_foreign_owner_or_non_player_target_reject(self):
        for key,value in(('target_position',(2001,0,100,0)),('target_position',(10,0,100,1)),
            ('target',(2<<48)+123),('scope',(ACTOR,2,'test',0))):
            with self.subTest(key=key,value=value):
                context=dict(self.context);context[key]=value
                with self.assertRaises(ValueError):phase.preflight_source(self.o,self.e,context)
        self.e._career_cast_owner=object()
        with self.assertRaisesRegex(ValueError,'绑定'):self.source()

    def test_daosheng_preflight_uses_validated_three_yang_cast_without_installing(self):
        import native_zhenwu_mechanics as mechanics
        from shenbing_state import default_progress
        self.o.store.state.shenbing=default_progress()
        self.effect.powers[10]=(3,3);self.context['powers'][10]=(3,3)
        self.context.update(root=phase.DAOSHENG,zhenwu_empowered_daosheng=False,
                            daosheng_sequence_sha256='forged',target_position=(2300,0,100,0))
        self.status('chongying_armed')
        before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state,self.issued))
        evaluate=mechanics.evaluate;seen=[]
        def record(event,profile,state,context):
            proposal=evaluate(event,profile,state,context)
            seen.append((event,copy.deepcopy(context),proposal))
            return proposal
        with patch.object(mechanics,'evaluate',side_effect=record):
            result=phase.preflight_source(self.o,self.e,self.context)
        self.assertEqual(result['maximum_range'],2500)
        cast=next(proposal for event,_,proposal in seen if event=='cast')
        self.assertEqual(cast.power_changes()[10],(0,3))
        hit_context=next(context for event,context,_ in seen if event=='hit')
        self.assertIs(hit_context['zhenwu_empowered_daosheng'],True)
        self.assertNotIn('daosheng_sequence_sha256',hit_context)
        hit=next(proposal for event,_,proposal in seen if event=='hit')
        self.assertTrue(any(a.get('feature')=='chongying.daosheng_suppress' for a in hit.actions))
        self.assertEqual((self.e.state,self.effect.powers,self.o.store.state,self.issued),before)

    def test_daosheng_preflight_candidate_cannot_grant_empowerment_or_extend_expired_arm(self):
        import native_zhenwu_mechanics as mechanics
        from shenbing_state import default_progress
        self.o.store.state.shenbing=default_progress()
        self.context.update(root=phase.DAOSHENG,zhenwu_empowered_daosheng=True,
                            daosheng_sequence_sha256='a'*64)
        evaluate=mechanics.evaluate
        for expired in(False,True):
            with self.subTest(expired=expired):
                if expired:
                    self.status('chongying_armed')
                    self.e.state[NAMESPACE]['0']['statuses']['chongying_armed']['until']=self.now
                before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state,self.issued))
                seen=[]
                def record(event,profile,state,context):
                    proposal=evaluate(event,profile,state,context)
                    seen.append((event,copy.deepcopy(context),proposal))
                    return proposal
                with patch.object(mechanics,'evaluate',side_effect=record):
                    result=phase.preflight_source(self.o,self.e,self.context)
                self.assertEqual(result['maximum_range'],2000)
                self.assertTrue(all(10 not in proposal.power_changes() for _,_,proposal in seen))
                hit_context=next(context for event,context,_ in seen if event=='hit')
                self.assertIs(hit_context['zhenwu_empowered_daosheng'],False)
                self.assertNotIn('daosheng_sequence_sha256',hit_context)
                self.assertFalse(any(a.get('feature')=='chongying.daosheng_suppress'
                                     for _,_,proposal in seen for a in proposal.actions))
                with self.assertRaisesRegex(ValueError,'范围'):
                    phase.preflight_source(self.o,self.e,dict(self.context,target_position=(2001,0,100,0)))
                self.assertEqual((self.e.state,self.effect.powers,self.o.store.state,self.issued),before)

    def test_fresh_pose_resources_ledger_profile_and_expiry_are_rechecked(self):
        for kind in('position','powers','state','profile','expired','row','cast'):
            with self.subTest(kind=kind):
                self.setUp();s=self.source()
                if kind=='position':self.position=(1,0,100,0)
                elif kind=='powers':self.effect.powers[9]=(19,100)
                elif kind=='state':self.e.state['status']['new']=True
                elif kind=='profile':self.e.profile['fight'][7]+=1
                elif kind=='expired':self.now=106
                elif kind=='row':
                    row=copy.deepcopy(self.e.stage_row(phase.ROOT,phase.ROOT))
                    row['selection']['distanceMax']+=1
                    self.e.stage_row=lambda root,skill:row
                else:s.cast['serial']+=1
                with self.assertRaises(ValueError):phase.validate_source(s)

    def test_result_identity_and_payload_changes_reject(self):
        s=self.source()
        for key,value in(('target',TARGET+1),('caster',ACTOR+1),('skill_id',18102001),('expected_hp',(499,500))):
            with self.subTest(key=key):
                plan=self.plan();plan[key]=value
                with self.assertRaisesRegex(ValueError,'结果'):phase.finish_source(s,plan)
        result=phase.finish_source(s,self.plan());result.changes[0]=(1,2)
        with self.assertRaisesRegex(ValueError,'签名'):phase.validate_result(result)
        with self.assertRaisesRegex(ValueError,'签名'):phase.validate_source(replace(s,serial=0))

    def test_ack_settlement_retains_identity_but_uses_committed_pose_and_deadline(self):
        s=self.source();self.position=(100,10,100,0);self.now=106
        with self.assertRaises(ValueError):phase.validate_source(s)
        with patch.object(self.o,'_sample',side_effect=AssertionError('ACK不重新读取位移')):
            self.assertTrue(phase.validate_source(s,stage='settle'))
            result=phase.finish_source(s,self.plan())
            self.assertEqual(result.changes,{3:(25,110),9:(30,100)})
            self.assertTrue(phase.validate_result(result))
        self.effect.powers[9]=(19,100)
        with self.assertRaisesRegex(ValueError,'资源'):phase.validate_result(result)

    def test_ack_settlement_still_rejects_changed_scope_cast_profile_and_state(self):
        for kind in('scope','cast','profile','state','phase'):
            with self.subTest(kind=kind):
                self.setUp();s=self.source();self.now=106
                if kind=='scope':self.o.map_id=2
                elif kind=='cast':s.cast['charged']=False
                elif kind=='profile':self.e.profile['fight'][7]+=1
                elif kind=='state':self.e.state['status']['new']=True
                else:self.issued['done']=True
                with self.assertRaises(ValueError):phase.validate_source(s,stage='settle')

    def test_source_hp_or_additional_action_is_rejected_during_preflight(self):
        import native_zhenwu_mechanics as mechanics
        original=mechanics.evaluate
        for mode in('hp','lifesteal'):
            def changed(event,profile,state,context):
                result=original(event,profile,state,context)
                if event!='hit':return result
                if mode=='hp':return replace(result,changes=(*result.changes,(0,1,context['powers'][0][1])))
                return replace(result,actions_blob=json.dumps([dict(kind='lifesteal',amount=1)]))
            before=copy.deepcopy((self.e.state,self.effect.powers,self.o.store.state))
            with self.subTest(mode=mode),patch.object(mechanics,'evaluate',side_effect=changed):
                with self.assertRaisesRegex(ValueError,'非首片|额外伤害|未接入的资源变化'):
                    phase.preflight_source(self.o,self.e,self.context)
            self.assertEqual((self.e.state,self.effect.powers,self.o.store.state),before)


if __name__=='__main__':unittest.main()
