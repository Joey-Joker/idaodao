"""唐门物理长提示：仅自身的非玩家七杀资格；供主线程串行运行。"""
import copy,json,unittest
from pathlib import Path
from types import SimpleNamespace

import native_tangmen_mechanics as tm
import native_tangmen_bind_shared as bind
from native_career_target_registry import Target
from native_knack_effects import expand_groups
from native_player_combat_targets import PlayerTarget
from native_tangmen_followups import damage_values

CORE=Path(__file__).resolve().parents[2]
ACTOR=101;TARGET=202;PUPPET=0x1f000000000065;SCOPE=(ACTOR,10001,'tangmen-longtips',0)
BIND=14112001;SUB=14111001;BAOYU=14103001;XINGYU=14101001


class TangmenDescriptionLongtips20261125Tests(unittest.TestCase):
    def profile(self,*kids):
        groups=[tm.KNACK[k]for k in kids]
        return dict(id=4,skills=[BIND,SUB,BAOYU,XINGYU,14124001,tm.fusion.QISHA],
            _description_semantics_enabled=True,_knack_deco_groups=groups,deco_ids=expand_groups(groups))

    def context(self,root=BIND,**updates):
        puppet=dict(actor=PUPPET,owner=ACTOR,scope=SCOPE,identity_verified=True,pose_fresh=True,
            state_verified=True,revision_kind='state_transition',revision=1,mode='placed',
            position=[200,0,0,0],ground_verified=True,arrived=True,displayed=False)
        facts=dict(root=root,scope=SCOPE,now=10.,flow=1,generation=1,ordinal=1,phase=root,
            event_id='longtips-cast',powers={0:(100,100),1:(100,100),3:(100,100),9:(100,200)},
            target=TARGET,target_generation=11,target_is_player=False,target_position=[200,0,0,0],
            position=[0,0,0,0],puppet=puppet,accepted=True,target_control_immune=False,
            moving=False,controlled=False,jiqiao_restore_owner='existing')
        facts.update(updates);return facts

    def cast(self,profile=None,**facts):
        profile=self.profile(42703)if profile is None else profile
        state=dict(career_semantics={});context=self.context(**facts)
        plan=tm.evaluate('cast',profile,state,context)
        return profile,plan.install(state),plan

    def test_physical_bind_longtip_is_self_only_nonplayer_and_substitute_selects141323(self):
        data=json.loads((CORE/'static/skill_semantics/knack_tail_material.json').read_text(encoding='utf8'))['rows']
        groups=json.loads((CORE/'static/knack/deco_groups.json').read_text(encoding='utf8'))['groups']
        self.assertEqual((tm.KNACK[42703],tm.KNACK[42903]),(14112200,14111200))
        self.assertEqual(groups['14112200'],[14112200]);self.assertEqual(groups['14111200'],[14111200])
        self.assertEqual(data['14112200']['tail']['tips'],
            '七杀：只能对非玩家目标使用，无视目标霸体类状态，不再造成困缚效果，持续期间提高自身对其伤害30%')
        self.assertEqual(data['14111200']['tail']['tips'],'七杀：自替身使用后立刻闪身后撤。')
        frame,=data['14112200']['tail']['functions']['LogicFunc']['frames']
        self.assertEqual([c['operation_name']for c in frame['conditions']],['IsPlayer','Not'])
        frame,=data['14111200']['tail']['functions']['PreCastFunc']['frames']
        operation,=frame['operations']
        self.assertEqual((operation['operation_name'],[a['value']for a in operation['arguments']]),
            ('ChangeSkillBehavior',['141323','ST_DEFAULT']))
        for key in ('14112200','14111200'):
            self.assertTrue(data[key]['sources']);self.assertTrue(all(s['row_sha256']for s in data[key]['sources']))

    def test_qisha_rejects_players_and_unknown_target_kind_before_any_state_commit(self):
        profile=self.profile(42703);state=dict(career_semantics={});before=copy.deepcopy(state)
        for player in (True,None,0):
            with self.subTest(target_is_player=player):
                with self.assertRaisesRegex(ValueError,'verified non-player'):
                    tm.evaluate('cast',profile,state,self.context(target_is_player=player))
                self.assertEqual(state,before)
        facts=self.context();del facts['target_is_player']
        with self.assertRaisesRegex(ValueError,'verified non-player'):tm.evaluate('cast',profile,state,facts)

    def test_qisha_immune_npc_gets_self_bonus_without_bind_or_resisted_control(self):
        profile,state,plan=self.cast(target_control_immune=True,target_super_armor=True)
        binding=state['career_semantics']['4']['statuses']['bind']
        self.assertTrue(binding['qisha']);self.assertEqual(binding['until'],15.)
        self.assertFalse([a for a in plan.actions if a['kind']in('control','control_resisted','clear_owned_control')])
        hit=tm.evaluate('before_damage',profile,state,self.context(XINGYU,now=11,event_id='longtips-hit'))
        self.assertEqual(hit.modifiers['damage_multiplier'],1.3)

    def test_qisha_damage_requires_original_target_generation_nonplayer_and_deadline(self):
        profile,state,_=self.cast()
        cases=[dict(target=TARGET+1),dict(target_generation=12),dict(target_generation=None),
            dict(target_is_player=True),dict(target_is_player=None),dict(target_is_player=0),dict(now=15.)]
        for index,patch in enumerate(cases):
            with self.subTest(patch=patch):
                facts=self.context(XINGYU,now=11,event_id='invalid:'+str(index));facts.update(patch)
                hit=tm.evaluate('before_damage',profile,state,facts)
                self.assertNotIn('bind.qisha_vulnerable',hit.handled)
                self.assertEqual(hit.modifiers.get('damage_multiplier',1),1)

    def test_qisha_expiry_and_puppet_cancel_do_not_clear_or_add_target_control(self):
        profile,state,_=self.cast()
        for event,context in (('tick',self.context(root=None,now=15,event_id='expiry')),
            ('cast',self.context(SUB,now=11,flow=2,event_id='substitute'))):
            with self.subTest(event=event):
                plan=tm.evaluate(event,profile,state,context)
                self.assertNotIn('bind',plan.install(state)['career_semantics']['4']['statuses'])
                self.assertFalse([a for a in plan.actions if a.get('feature','').startswith('bind.')
                    and a['kind']in('control','control_resisted','clear_owned_control','clear_control')])

    def test_qisha_fusion_damage_uses_same_self_target_qualification(self):
        profile=self.profile(42703);profile['_fusion']=dict(target=tm.fusion.QISHA,effective_serial=1)
        state=dict(career_semantics={})
        state=tm.evaluate('cast',profile,state,self.context(tm.fusion.QISHA)).install(state)
        state=tm.evaluate('cast',profile,state,self.context(now=10.1,flow=2,event_id='bind')).install(state)
        plan=tm.evaluate('before_damage',profile,state,self.context(tm.fusion.QISHA,now=11,
            event_id='fusion-hit',target_count=2,linghua_phase=dict(ordinal=1)))
        self.assertEqual(plan.modifiers['damage_multiplier'],1.3)
        other=tm.evaluate('before_damage',profile,state,self.context(tm.fusion.QISHA,now=11,
            event_id='fusion-other',target=TARGET+1,target_count=2,linghua_phase=dict(ordinal=1)))
        self.assertEqual(other.modifiers.get('damage_multiplier',1),1)

    def test_qisha_derived_damage_accepts_only_npc_and_same_caster_scope(self):
        profile,state,_=self.cast()
        entry=SimpleNamespace(profile=profile,state=state,scope=SCOPE,actor=ACTOR,clock=lambda:11.)
        target=Target(None,TARGET,{},11,{},(200,0,0,0),(200,0,0,0));base=dict(damage_multiplier=.2)
        self.assertAlmostEqual(damage_values(entry,target,base)['damage_multiplier'],.2*1.3)
        self.assertEqual(base,dict(damage_multiplier=.2))
        foreign=SimpleNamespace(profile=profile,state=state,scope=(ACTOR+1,*SCOPE[1:]),actor=ACTOR+1,clock=lambda:11.)
        self.assertIs(damage_values(foreign,target,base),base)
        for unknown in (object.__new__(PlayerTarget),SimpleNamespace(actor=TARGET,generation=11)):
            self.assertIs(damage_values(entry,unknown,base),base)
        for generation in (12,None):
            changed=Target(None,TARGET,{},generation,{},(200,0,0,0),(200,0,0,0))
            self.assertIs(damage_values(entry,changed,base),base)
        entry.clock=lambda:15.
        self.assertIs(damage_values(entry,target,base),base)

    def test_stale_shared_vulnerability_never_publishes_or_amplifies_teammates(self):
        old=dict(source_actor=ACTOR,generation=11,until=15.,factor=1.3)
        node={bind.KEY:{str(ACTOR):old}};target=SimpleNamespace(before=node)
        patches=((TARGET,copy.deepcopy(node)),);before=copy.deepcopy(patches)
        self.assertEqual(bind.source_view(None,None,11),{})
        self.assertIs(bind.stage_cast(None,None,{},None,patches),patches)
        for actor in (ACTOR,ACTOR+1):
            self.assertEqual(bind.values(SimpleNamespace(scope=(actor,*SCOPE[1:])),target,11),{})
        self.assertEqual(patches,before)

    def test_substitute_qisha_interrupts_body_baoyu_and_requests_immediate_ground_backstep(self):
        profile,state,_=self.cast(self.profile(42903),root=BAOYU)
        plan=tm.evaluate('cast',profile,state,self.context(SUB,now=11,flow=2,
            event_id='substitute',baoyu_native_channel_active=True,backstep_owner_verified=True,
            backstep_motion_token='preparation-is-not-motion'))
        statuses=plan.install(state)['career_semantics']['4']['statuses']
        self.assertNotIn('baoyu',statuses);self.assertEqual(statuses['self_substitute']['until'],13.)
        self.assertFalse([a for a in plan.actions if a.get('feature')=='substitute.qisha'])
        motion,=[a for a in plan.actions if a.get('feature')=='substitute.qisha_backstep']
        self.assertEqual((motion['kind'],motion['skill'],motion['direction'],motion['centimeters']),
            ('delegate_motion',SUB,'backward',300))
        self.assertIn('LOCAL',motion['policy']);self.assertIn('141323',motion['policy'])
        from native_career_motion_owner import _motion_actions
        selected,extra,deferred=_motion_actions(plan.actions)
        self.assertEqual(selected,motion);self.assertEqual(extra,0);self.assertEqual(deferred,[])

    def test_substitute_qisha_preserves_baoyu_qisha_without_stale_replacement_multiplier(self):
        profile,state,_=self.cast(self.profile(42903,43003),root=BAOYU)
        state['career_semantics']['4']['statuses']['baoyu']['replacement_bonus']=3.
        plan=tm.evaluate('cast',profile,state,self.context(SUB,now=11,flow=2,event_id='substitute'))
        state=plan.install(state);self.assertEqual(state['career_semantics']['4']['statuses']['baoyu']['until'],14.)
        for player,expected in ((False,3.),(True,1.)):
            hit=tm.evaluate('before_damage',profile,state,self.context(BAOYU,now=11.1,event_id='baoyu-hit',
                damage_source='puppet',puppet_attack_proven=True,target_is_player=player))
            self.assertEqual(hit.modifiers.get('damage_multiplier',1),expected)
            self.assertNotIn('substitute.qisha_damage',hit.handled)


class TangmenLongtipsMotionOwner20261125Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_career_tangmen_channels import TangmenChannelTests
        TangmenChannelTests.setUpClass()

    def ground(self):
        from static.skill_semantics.test_career_tangmen_channels import TangmenChannelTests
        harness=TangmenChannelTests();self.addCleanup(harness.doCleanups)
        f,e,*_=harness.ready(group=14111200);f.route(SUB,8427)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        outputs=[]
        for _ in range(80):
            outputs.extend(f.r.accepted(f.skills.poll_replies()))
            bridge=getattr(e,'_career_motion_bridge',None)
            rows=[]if bridge is None else[r for r in bridge.rows.values()if r['pending'].job.authority.root==SUB]
            if rows:return f,e,rows[0]['pending'],outputs
            f.clock.advance(.05)
        self.fail('自替身七杀首个DEFAULT未进入原地面运动Owner: '+repr(f.events[-8:]))

    def test_real_qisha_substitute_uses141323_and_grounded31_once(self):
        import math
        from native_dungeon_packets import _cast_layout
        from static.skill_semantics.test_career_described_motion import DescribedMotionTests
        f,e,p,earlier=self.ground();job=p.job
        self.assertEqual((job.authority.root,job.authority.behavior,job.authority.ordinal),(SUB,141323,1))
        self.assertEqual(job.action['direction'],'backward');self.assertIn('LOCAL',job.action['policy'])
        origin,end=job.points[0],job.points[-1]
        self.assertAlmostEqual(math.hypot(end['x']-origin['x'],end['y']-origin['y']),300,delta=1)
        direction=job.authority.direction
        self.assertLess((end['x']-origin['x'])*math.cos(direction)+(end['y']-origin['y'])*math.sin(direction),0)
        helper=DescribedMotionTests()
        output=DescribedMotionTests.finish(helper,f,e,p)
        self.assertEqual(sum(31 in _cast_layout(v)[3]for v in output if int.from_bytes(v[4:8],'big')==0x15f),1)
        self.assertFalse(any(31 in _cast_layout(v)[3]for v in earlier if int.from_bytes(v[4:8],'big')==0x15f))
        self.assertEqual(f.r.accepted([p.raw]),[])

    def test_real_qisha_substitute_ground_store_failure_keeps_motion_retryable(self):
        from static.skill_semantics.test_career_described_motion import DescribedMotionTests
        f,e,p,_=self.ground();helper=DescribedMotionTests()
        DescribedMotionTests.finish(helper,f,e,p,io=True)
        self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
        self.assertEqual(f.r.accepted([p.raw]),[])


if __name__=='__main__':unittest.main()
