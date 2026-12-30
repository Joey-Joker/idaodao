"""真人签名快照、防护前置判定及跨owner动作边界。"""
from pathlib import Path
from dataclasses import replace
import copy,pickle,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/learning')]
import test_fashion_youyu_effects as youyu_fixture
import native_player_combat_incoming as incoming
from native_wudu_bianfu import BianfuShield,ShieldState,SHIELD,WUQU


class PlayerIncomingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):youyu_fixture.YouyuEffectsTests.setUpClass()

    def setUp(self):
        self.f=youyu_fixture.YouyuEffectsTests('test_original_first_pair_preserves_foreign_sources_and_each_owners_serials')
        self.f.setUp();self.addCleanup(self.f.doCleanups)

    def snapshot(self,career=0,*,statuses=None,skills=(),groups=(),shield=False):
        f=self.f;owner=f.a
        def install():
            e=owner.e;e.profile['id']=career;e.profile['skills']=list(skills)
            e.profile['_knack_deco_groups']=list(groups)
            state=e.fresh_state(owner.current.scope)
            state.setdefault('career_semantics',{})[str(career)]=dict(statuses=copy.deepcopy(statuses or{}),once=[],counters={})
            if shield:
                state.setdefault('buffs',{}).setdefault(str(owner.actor),{})[str(SHIELD)]=dict(
                    id=SHIELD,source=owner.actor,serial=123,until=f.now+15)
            e.state=state;e.scope=owner.current.scope
        owner.call(install);f.publish(owner)
        return f.capture(owner)

    def preflight(self,snapshot,**values):
        return incoming.preflight_snapshot(snapshot,self.f.now,dict(incoming.ATTACK_FACTS,**values))

    def quote(self,snapshot,damage):
        return dict(caster=self.f.b.actor,target=snapshot.lease.actor,skill_id=incoming.ROOT,
            incoming_complete=True,incoming_quote_mode=True,incoming_damage=damage,
            expected_hp=snapshot.context['powers'][0],hits=[dict(hit=True,blocked=False,incoming_damage=damage)])

    def test_forged_snapshot_rejected_before_empty_state_looks_safe(self):
        snapshot=self.snapshot()
        profile=pickle.dumps(dict(snapshot.profile,id=7),protocol=5)
        with self.assertRaisesRegex(ValueError,'Sealed Youyu'):
            self.preflight(replace(snapshot,_profile_bytes=profile))
        with self.assertRaisesRegex(ValueError,'签名Snapshot'):self.preflight(object())

    def test_expired_view_rejected(self):
        snapshot=self.snapshot();self.f.now+=2
        with self.assertRaisesRegex(ValueError,'过期|snapshot retired'):self.preflight(snapshot)

    def test_active_cross_owner_counters_rejected_but_expired_are_not(self):
        for career,tag in((0,'shangshan_guard'),(3,'drinking_parry'),(8,'parry'),(13,'guard'),(7,'sushou_counter')):
            with self.subTest(career=career):
                result=self.preflight(self.snapshot(career,statuses={tag:dict(until=103)}))
                self.assertFalse(result['ready']);self.assertTrue(result['blocked'])
                result=self.preflight(self.snapshot(career,statuses={tag:dict(until=100)}))
                self.assertTrue(result['ready'])

    def test_pure_self_guard_and_wuhen_are_not_blanket_rejected(self):
        for career,tag in((1,'wuhen'),(9,'huajian'),(10,'guard'),(11,'guard'),(12,'guard'),(0,'daosheng_pojun_block')):
            with self.subTest(career=career):
                self.assertTrue(self.preflight(self.snapshot(career,statuses={tag:dict(until=103)}))['ready'])

    def test_baohun_requires_live_damage_window_and_no_evade(self):
        state={'baohun_armed':dict(until=105,incoming_until=101)}
        self.assertTrue(self.preflight(self.snapshot(5,statuses=state))['blocked'])
        state['baohun_immunity']=dict(until=101)
        self.assertTrue(self.preflight(self.snapshot(5,statuses=state))['ready'])
        state={'baohun_armed':dict(until=105,incoming_until=100)}
        self.assertTrue(self.preflight(self.snapshot(5,statuses=state))['ready'])

    def test_baoyu_wuqu_admits_original_quote(self):
        state={'baoyu':dict(until=105,mode='owner',transferred=False)}
        self.assertTrue(self.preflight(self.snapshot(4,statuses=state))['ready'])
        self.assertTrue(self.preflight(self.snapshot(4,statuses=state,groups=(14201421,)))['ready'])
        state['baoyu']['transferred']=True
        self.assertTrue(self.preflight(self.snapshot(4,statuses=state,groups=(14201421,)))['ready'])

    def test_tianxiang_threshold_requires_complete_quote_then_allows_receiver(self):
        from native_tianxiang_mechanics import PASSIVE
        snapshot=self.snapshot(7,skills=(PASSIVE,))
        pending=self.preflight(snapshot)
        self.assertNotIn('_decoded_profile',vars(snapshot))
        self.assertFalse(pending['blocked']);self.assertTrue(pending['required_quotes']);self.assertFalse(pending['ready'])
        hp,mx=snapshot.context['powers'][0]
        self.assertTrue(self.preflight(snapshot,incoming_quote=self.quote(snapshot,0))['ready'])
        self.assertTrue(self.preflight(snapshot,incoming_quote=self.quote(snapshot,hp))['ready'])
        protected=self.snapshot(7,skills=(PASSIVE,),statuses={'passive_lock':dict(until=110)})
        self.assertTrue(self.preflight(protected)['ready'])
        protected=self.snapshot(7,skills=(PASSIVE,),statuses={'windwall':dict(until=110)})
        self.assertTrue(self.preflight(protected)['ready'])

    def test_threshold_rejects_foreign_or_truncated_quote(self):
        from native_tianxiang_mechanics import PASSIVE
        snapshot=self.snapshot(7,skills=(PASSIVE,));quote=self.quote(snapshot,20)
        quote['target']=self.f.b.actor
        with self.assertRaisesRegex(ValueError,'完整未截断'):self.preflight(snapshot,incoming_quote=quote)
        quote=self.quote(snapshot,20);quote['incoming_damage']=21
        with self.assertRaisesRegex(ValueError,'总伤害'):self.preflight(snapshot,incoming_quote=quote)

    def test_wuqu_shield_uses_original_quote_and_only_break_counter_is_blocked(self):
        inactive=self.snapshot(5,groups=(WUQU,))
        self.assertTrue(self.preflight(inactive)['ready'])
        self.assertNotIn('_decoded_profile',vars(inactive))
        snapshot=self.snapshot(5,groups=(WUQU,),shield=True)
        self.assertTrue(self.preflight(snapshot)['required_quotes'])
        shield=BianfuShield(snapshot.lease.actor,clock=lambda:self.f.now)
        shield.state=ShieldState(scope=tuple(snapshot.context['scope']),instance=123,until=115,variant=WUQU)
        powers=dict(snapshot.context['powers']);powers[9]=(100,100)
        small=shield.quote_damage(shield.state.scope,'small',10,powers,expected_hp=powers[0])
        self.assertTrue(self.preflight(snapshot,bianfu_transition=small)['ready'])
        broken=shield.quote_damage(shield.state.scope,'big',71,powers,expected_hp=powers[0])
        self.assertTrue(self.preflight(snapshot,bianfu_transition=broken)['blocked'])
        self.assertEqual(shield.state.instance,123)
        self.assertTrue(self.preflight(self.snapshot(5,shield=True))['ready'])

    def test_cross_owner_actions_and_source_hp_cannot_be_silently_deferred(self):
        for action in(dict(kind='counter_attack',target=2),dict(kind='control',target=2),
                      dict(kind='heal_target',target=2),dict(kind='owned_reflected_damage',target=2),
                      dict(kind='unknown_effect',target=1),dict(kind='control_area')):
            with self.subTest(action=action),self.assertRaises(incoming.Unsupported):
                incoming.check_actions([action],actor=1,source_actor=2)
        with self.assertRaisesRegex(incoming.Unsupported,'source_hp_change'):
            incoming.check_actions([],actor=2,source_actor=2,before_powers={0:(90,100)},after_powers={0:(100,100)})
        self.assertTrue(incoming.check_actions([dict(kind='prevent_damage',target=1),
            dict(kind='counter_skill_request',cause_skill=16102001,attacker=2,no_extra_damage_guessed=True)],actor=1,source_actor=2))

    def test_player_facts_keep_real_rid_lifetime_all_pools_and_facing(self):
        snapshot=self.snapshot();ctx=self.f.context(self.f.b)
        ctx['original_native_facing_radians']=0.;before=copy.deepcopy(snapshot.context)
        result=incoming.augment_player_facts(snapshot,ctx,incoming.ATTACK_FACTS)
        self.assertEqual(result['attacker'],self.f.a.actor)
        self.assertEqual(result['attacker_generation'],snapshot.entry_id)
        self.assertEqual(result['target_powers'],snapshot.context['powers'])
        self.assertEqual((result['attacker_is_player'],result['target_is_player'],result['player_target_count']),(True,True,1))
        self.assertFalse(result['target_is_boss']);self.assertTrue(result['attack_is_ranged'])
        self.assertIsInstance(result['incoming_front'],bool)
        result['target_powers'][0]=(0,1)
        self.assertEqual(snapshot.context,before)
        ctx['position']=(*ctx['position'][:3],ctx['position'][3]+1)
        with self.assertRaisesRegex(ValueError,'物理层'):incoming.augment_player_facts(snapshot,ctx,incoming.ATTACK_FACTS)


if __name__=='__main__':unittest.main()
