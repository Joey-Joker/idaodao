"""显式合成进度和签名Snapshot的纯合同；无Coordinator、socket或Store。"""
from dataclasses import replace
from types import SimpleNamespace as NS
import copy,threading,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_dungeon_damage import Combatant,player_from_profile
from native_career_damage_modifiers import bind,critical_chance
import fashion_youyu_effects as snapshots
from . import native_player_combat_drinking as drinking

ACTOR=(1<<48)+801;TARGET=(1<<48)+802


class DrinkingProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile=load_profiles(130)[0]
        cls.profile['_description_semantics_enabled']=True
        cls.base_caster=player_from_profile(cls.profile,ACTOR,position=(0,0,100,0))

    def setUp(self):
        self.now=100.;self.progress=dict(rows={},qls_enabled=0,last_toggle=0)
        self.caster=copy.deepcopy(self.base_caster)
        self.target=Combatant(TARGET,'player',20000,100000,30,30,130,(100,0,100,0))
        self.scope=(ACTOR,1,'a'*32,0)
        self.facts=dict(root=drinking.ROOT,phase=drinking.ROOT,ordinal=1,last_phase=True,
            scope=self.scope,flow=10,generation=2,target=TARGET,
            daosheng_shenbing_progress=copy.deepcopy(self.progress))
        self.service=NS(registry=NS(lock=threading.RLock(),clock=lambda:self.now))
        self.lease=NS(actor=TARGET,token='receiver',owner_thread=threading.get_ident())
        self.snapshot=self.make_snapshot()

    def make_snapshot(self,buffs=None):
        state={'buffs':{str(TARGET):copy.deepcopy(buffs or{})}}
        context=dict(scope=(TARGET,1,'b'*32,0),position=self.target.position,wire_position=self.target.position,
            powers={0:(self.target.hp,self.target.max_hp),3:(30,30)})
        profile={'level':130}
        snapshot=snapshots.Snapshot(snapshots._SEAL,self.service,self.lease,45,3,0,5,
            profile,snapshots._profile_hash(profile),(),context['scope'],copy.deepcopy(state),state,
            context,('receiver-view',),self.now,'')
        snapshot=replace(snapshot,signature=snapshots._snapshot_hash(snapshot))
        self.service._view=lambda lease:NS(key=lambda value:snapshot.view_key,physical=self.target.position,
            position=self.target.position,buffs=snapshots._view_buffs(snapshot.state,TARGET))
        return snapshot

    def prepare(self,**changes):
        values=dict(source_profile=self.profile,source_facts=self.facts,request_digest=drinking._sha(self.facts),
            target_snapshot=self.snapshot,career_modifiers=None,now=self.now,policy=drinking.POLICY)
        values.update(changes)
        return drinking.prepare(self.progress,self.caster,self.target,**values)

    def validate(self,p,**changes):
        values=dict(source_profile=self.profile,source_facts=self.facts,request_digest=drinking._sha(self.facts),
            target_snapshot=self.snapshot,now=self.now)
        values.update(changes)
        return drinking.validate(p,**values)

    def test_actual_god11_bands_use_original_conditions_once(self):
        for level,threshold,ordinal in((0,20000,1),(27,20000,1),(28,24000,2),(31,24000,2),(32,30000,3)):
            self.progress=dict(rows={11:dict(level=level,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)
            self.facts[drinking.PROGRESS]=copy.deepcopy(self.progress)
            for hp in(19999,20000,20001,24000,24001,30000,30001):
                with self.subTest(level=level,hp=hp):
                    self.target=replace(self.target,hp=hp);self.snapshot=self.make_snapshot()
                    p=self.prepare();qualified=hp<=threshold
                    self.assertIs(p.qualified,qualified)
                    self.assertEqual([f['ordinal']for f in p.gate['selected_frames']['PreCastFunc']],
                        [ordinal]if qualified else[])
                    self.assertEqual(p.gate['logic_operations'],[])
                    self.assertIs(p.gate['original_server_arithmetic_recovered'],False)
                    self.assertTrue(self.validate(p))

    def test_only_three_raw_coefficients_double_and_all_career_terms_survive(self):
        values=dict(damage_multiplier=1.3,crit_add=.07,damage_flat_add=321,dingli_multiplier=1.4,
            hit_add=.2,internal_attack_add=123,external_attack_multiplier=1.1)
        mods=bind(values,actor=ACTOR,target=TARGET,root=drinking.ROOT,skill=drinking.ROOT,
            scope=self.scope,flow=10,generation=2,phase='default:1')
        before=copy.deepcopy((self.progress,self.facts,self.caster,self.snapshot.state))
        p=self.prepare(career_modifiers=mods)
        original=self.caster.skill_catalog['nodes'][str(drinking.ROOT)]['fields']
        projected=p.caster.skill_catalog['nodes'][str(drinking.ROOT)]['fields']
        for name,value in original.items():
            self.assertEqual(projected[name],value*(2 if name in drinking.FIELDS else 1))
        normalized=copy.deepcopy(p.caster.skill_catalog)
        normalized['nodes'][str(drinking.ROOT)]['fields']=copy.deepcopy(original)
        self.assertEqual(normalized,self.caster.skill_catalog)
        self.assertEqual(p.caster.stats,self.caster.stats)
        self.assertEqual(p.caster.learned_skills,self.caster.learned_skills)
        self.assertEqual(p.caster.adapter_notes,self.caster.adapter_notes)
        self.assertEqual(p.career,replace(mods,force_crit=True,unblockable=True))
        self.assertEqual(critical_chance(0.,p.career),1.)
        self.assertEqual(p.career.raw_add,321.)
        self.assertEqual((self.progress,self.facts,self.caster,self.snapshot.state),before)

    def test_unqualified_keeps_original_catalog_stats_and_modifiers(self):
        self.target=replace(self.target,hp=20001);self.snapshot=self.make_snapshot()
        p=self.prepare();self.assertFalse(p.qualified);self.assertIs(p.caster,self.caster);self.assertIsNone(p.career)
        mods=bind(dict(damage_multiplier=1.2,force_crit=True),actor=ACTOR,target=TARGET,
            root=drinking.ROOT,skill=drinking.ROOT,scope=self.scope,flow=10,generation=2,phase='default:1')
        p=self.prepare(career_modifiers=mods);self.assertIs(p.career,mods)

    def test_only_actual_receiver_live_captured_group151110_excludes(self):
        modes=(('captured',888,151110,101.,True,False),('id_only',151110,1,101.,True,True),
            ('expired',888,151110,100.,True,True),('uncaptured',888,151110,101.,False,True))
        for name,bid,group,until,captured,qualified in modes:
            with self.subTest(name=name):
                buff=dict(id=bid,group=group,until=until,source=TARGET,serial=1,definition_captured=captured)
                self.snapshot=self.make_snapshot({str(bid):buff})
                p=self.prepare();self.assertIs(p.qualified,qualified)
                self.assertEqual(p.gate['expected_target_buff_groups'],[group]if until>self.now and captured else[])
        self.snapshot=self.make_snapshot()
        self.snapshot.state['buffs'][str(ACTOR)]={'888':dict(id=888,group=151110,until=101.,source=TARGET,serial=1,definition_captured=True)}
        self.snapshot=replace(self.snapshot,signature=snapshots._snapshot_hash(self.snapshot))
        self.assertTrue(self.prepare().qualified)

    def test_progress_required_valid_and_equal_to_paid_source(self):
        arguments=dict(source_profile=self.profile,source_facts=self.facts,request_digest=drinking._sha(self.facts),
            target_snapshot=self.snapshot,career_modifiers=None,now=self.now,policy=drinking.POLICY)
        with self.assertRaises(TypeError):drinking.prepare(caster=self.caster,target=self.target,**arguments)
        for value in(None,{},dict(rows={11:dict(level='28',zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)):
            with self.subTest(value=value):
                facts=dict(self.facts,daosheng_shenbing_progress=value)
                with self.assertRaises(ValueError):
                    drinking.prepare(value,self.caster,self.target,**dict(arguments,source_facts=facts,request_digest=drinking._sha(facts)))
        with self.assertRaisesRegex(ValueError,'摘要'):
            self.prepare(source_facts=dict(self.facts,daosheng_shenbing_progress=dict(rows={},qls_enabled=1,last_toggle=0)))

    def test_snapshot_hp_identity_tamper_new_snapshot_and_expired_group_require_requote(self):
        p=self.prepare()
        self.snapshot.context['powers'][0]=(20001,100000)
        with self.assertRaisesRegex(ValueError,'snapshot'):self.validate(p)
        self.snapshot=self.make_snapshot()
        self.target=replace(self.target,hp=20001);self.snapshot=self.make_snapshot()
        with self.assertRaisesRegex(ValueError,'快照'):self.validate(p)
        self.assertFalse(self.prepare().qualified)
        self.target=replace(self.target,hp=20000)
        buff=dict(id=888,group=151110,until=100.5,source=TARGET,serial=1,definition_captured=True)
        self.snapshot=self.make_snapshot({'888':buff});p=self.prepare();self.assertFalse(p.qualified)
        self.now=100.5
        with self.assertRaisesRegex(ValueError,'Buff'):self.validate(p)
        self.assertTrue(self.prepare().qualified)

    def test_unhandled_operation_even_in_unselected_frame_and_callback_reject(self):
        original=drinking.resources()
        for mode in('unknown_operation','different_literal','new_callback'):
            with self.subTest(mode=mode):
                changed=copy.deepcopy(original);callbacks=changed['drinking_native']['definitions'][str(drinking.ROOT)]['functions']
                if mode=='unknown_operation':callbacks['PreCastFunc'][2]['operations'].append(dict(function='DoDamage',arguments=[]))
                elif mode=='different_literal':callbacks['PreCastFunc'][2]['operations'][1]['arguments'][2]='2'
                else:callbacks['LogicFunc']=[]
                with patch.object(drinking,'resources',return_value=changed),self.assertRaisesRegex(ValueError,'schema'):
                    self.prepare()

    def test_unhandled_selected_gate_result_rejects(self):
        gate=copy.deepcopy(self.prepare().gate)
        for mode in('logic','unknown','two_frames'):
            with self.subTest(mode=mode):
                changed=copy.deepcopy(gate)
                if mode=='logic':changed['logic_operations']=[dict(function='DoDamage',arguments=[])]
                elif mode=='unknown':changed['precast_operations'].append(dict(function='Unknown',arguments=[]))
                else:changed['selected_frames']['PreCastFunc']*=2
                with patch.object(drinking,'original_drinking_quote',return_value=changed),self.assertRaisesRegex(ValueError,'schema'):
                    self.prepare()

    def test_foreign_or_already_projected_node_and_phase_modifier_reject(self):
        p=self.prepare()
        with self.assertRaisesRegex(ValueError,'原技能系数'):
            drinking.prepare(self.progress,p.caster,self.target,source_profile=self.profile,source_facts=self.facts,
                request_digest=drinking._sha(self.facts),target_snapshot=self.snapshot,career_modifiers=None,now=self.now,policy=drinking.POLICY)
        mods=bind({},actor=ACTOR,target=TARGET,root=drinking.ROOT,skill=drinking.ROOT,
            scope=self.scope,flow=10,generation=2,phase='default:2')
        with self.assertRaisesRegex(ValueError,'token'):self.prepare(career_modifiers=mods)
        self.caster.skill_catalog['nodes'][str(drinking.ROOT)]['selection']['distanceMax']+=1
        with self.assertRaisesRegex(ValueError,'原技能系数'):self.prepare()

    def test_projection_signature_covers_catalog_gate_modifier_progress_and_request(self):
        for mode in('catalog','gate','modifier','progress','request'):
            with self.subTest(mode=mode):
                p=self.prepare()
                if mode=='catalog':p.caster.skill_catalog['nodes'][str(drinking.ROOT)]['fields']['m_fLifeDamageFactor']+=1
                elif mode=='gate':p.gate['precast_operations'].clear()
                elif mode=='modifier':p=replace(p,career=replace(p.career,unblockable=False))
                if mode=='progress':
                    facts=copy.deepcopy(self.facts);facts[drinking.PROGRESS]['qls_enabled']=1
                    with self.assertRaisesRegex(ValueError,'Request'):self.validate(p,source_facts=facts)
                elif mode=='request':
                    with self.assertRaisesRegex(ValueError,'Request'):self.validate(p,request_digest='b'*64)
                else:
                    with self.assertRaisesRegex(ValueError,'封印'):self.validate(p)

    def test_bound_digest_requires_exact_pair_and_current_receiver_snapshot(self):
        p=self.prepare();digest=drinking._sha(self.facts)
        arguments=dict(source_profile=self.profile,source_digest=digest,request_digest=digest,
            target_snapshot=self.snapshot,now=self.now)
        self.assertTrue(drinking.validate_bound(p,**arguments))
        for field in('source_digest','request_digest'):
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'Request'):
                drinking.validate_bound(p,**dict(arguments,**{field:'b'*64}))
        self.target=replace(self.target,hp=20001);self.snapshot=self.make_snapshot()
        with self.assertRaisesRegex(ValueError,'快照'):
            drinking.validate_bound(p,**dict(arguments,target_snapshot=self.snapshot))

    def test_prepare_rejects_unbound_facts_digest_and_bound_tampered_projection(self):
        with self.assertRaisesRegex(ValueError,'摘要'):self.prepare(request_digest='a'*64)
        p=self.prepare();p.gate['precast_operations'].clear()
        with self.assertRaisesRegex(ValueError,'封印'):
            drinking.validate_bound(p,source_profile=self.profile,source_digest=drinking._sha(self.facts),
                request_digest=drinking._sha(self.facts),target_snapshot=self.snapshot,now=self.now)


if __name__=='__main__':unittest.main()
