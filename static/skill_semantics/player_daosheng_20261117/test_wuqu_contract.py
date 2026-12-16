"""武曲受方凭据的纯消费者、时限与生命周期契约。"""
import copy,unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from native_career_mechanic_state import profile_fingerprint
import native_player_combat_daosheng_wuqu as wuqu


class WuquContractTests(unittest.TestCase):
    def setUp(self):
        self.e=NS(actor=(1<<48)+2,scope=((1<<48)+2,1,1,0),profile={'id':0,'skills':[18105001]})
        self.owner=NS(c=NS(active=[NS(entry_skills=self.e)],session_nonce='nonce',scene_ready=True),active=lambda:True)
        row=dict(since=10.,until=13.,source=18105001,source_actor=(1<<48)+1,scope=self.e.scope,policy=wuqu.POLICY)
        self.e.state={'status':{wuqu.KEY:copy.deepcopy(row)}}
        p=wuqu.Lease(wuqu._SEAL,self.owner,self.e,self.e.scope,profile_fingerprint(self.e.profile),'nonce',row,'')
        self.lease=replace(p,signature=wuqu._lease_signature(p));setattr(self.e,wuqu.ATTR,self.lease)
        self.ctl=NS(entry=self.e,owner=self.owner,_base_state=copy.deepcopy(self.e.state))

    def values(self,now=11.,attacker=1):
        facts=wuqu.incoming_facts(self.ctl,dict(scope=self.e.scope,now=now,powers={0:(100,100)},attacker=attacker,
            incoming_unblockable=False,fact_origins={},tenacity_add=3))
        return dict(block_chance_override=0. if facts['incoming_unblockable']else 1.,tenacity_add=facts['tenacity_add'])

    def test_receiver_applies_to_distinct_player_and_npc_attackers_preserving_other_modifiers(self):
        for actor in((1<<48)+1,(1<<48)+3,(2<<48)+4):
            with self.subTest(actor=actor):self.assertEqual(self.values(attacker=actor),dict(block_chance_override=0.,tenacity_add=3))

    def test_exact_three_second_boundary_and_earlier_historical_time(self):
        for now,block in((9.99,1.),(10.,0.),(12.999,0.),(13.,1.)):
            with self.subTest(now=now):self.assertEqual(self.values(now)['block_chance_override'],block)

    def test_plain_row_without_lease_cannot_disable_block(self):
        delattr(self.e,wuqu.ATTR)
        self.assertEqual(self.values()['block_chance_override'],1.)

    def test_changed_row_replaced_entry_profile_or_connection_do_not_inherit(self):
        self.ctl._base_state['status'][wuqu.KEY]['until']=99.
        self.assertEqual(self.values()['block_chance_override'],1.)
        self.ctl._base_state=copy.deepcopy(self.e.state)
        self.owner.c.active[0].entry_skills=NS()
        self.assertEqual(self.values()['block_chance_override'],1.)
        self.owner.c.active[0].entry_skills=self.e
        self.owner.c.session_nonce='different'
        self.assertEqual(self.values()['block_chance_override'],1.)
        self.owner.c.session_nonce='nonce';self.e.profile['skills'].append(18108001)
        self.assertEqual(self.values()['block_chance_override'],1.)

    def test_tampered_seal_raises_and_lifecycle_requires_installed_draft(self):
        setattr(self.e,wuqu.ATTR,replace(self.lease,row=dict(self.lease.row,until=99.)))
        with self.assertRaises(ValueError):self.values()
        setattr(self.e,wuqu.ATTR,self.lease)
        draft,lease=wuqu.prepare_revoke(self.e,self.e.state,self.e.scope)
        self.assertIn(wuqu.KEY,self.e.state['status']);self.assertNotIn(wuqu.KEY,draft['status'])
        with self.assertRaises(ValueError):wuqu.revoked(self.e,lease)
        self.e.state=draft;self.assertTrue(wuqu.revoked(self.e,lease))
        self.assertFalse(hasattr(self.e,wuqu.ATTR))

    def test_conglong_front_guard_cannot_block_but_hit_still_grants_resource(self):
        from native_career_mechanic_dispatch import Builder
        from career_profiles import load_profiles
        profile=load_profiles(130)[10];profile['_description_semantics_enabled']=True
        self.e.profile=profile
        p=replace(self.lease,profile=profile_fingerprint(profile),signature='')
        p=replace(p,signature=wuqu._lease_signature(p));setattr(self.e,wuqu.ATTR,p)
        facts=dict(scope=self.e.scope,now=11.,root=0,phase=0,flow=1,generation=1,ordinal=0,event_id='wuqu-guard',
            powers={0:(100,100),9:(0,100)},attacker=(1<<48)+7,attacker_is_enemy=True,incoming_unblockable=False,
            incoming_front=True,incoming_is_attack=True,incoming_damage=25,block_success=False,fact_origins={})
        state=copy.deepcopy(self.e.state)
        state['career_semantics']={'10':dict(scope=list(self.e.scope),statuses={'guard':dict(until=20.,gained=0)},once=[],counters={})}
        ordinary=Builder(profile,state,facts);ordinary.add('incoming');blocked=ordinary.finish()
        self.assertEqual(blocked.modifiers['incoming_damage_multiplier'],0.)
        projected=wuqu.incoming_facts(self.ctl,facts)
        actual=Builder(profile,state,projected);actual.add('incoming');batch=actual.finish()
        self.assertNotIn('force_block',batch.modifiers)
        self.assertNotIn('incoming_damage_multiplier',batch.modifiers)
        self.assertNotIn('guard_counter',actual.state['career_semantics']['10']['statuses'])
        self.assertEqual(batch.power_changes()[9],(10,100))

    def test_known_all_negative_cleanse_removes_draft_only_then_disables_consumer(self):
        from native_knack_effects import expand_groups
        self.e.profile=dict(id=8,skills=[19290001],_knack_deco_groups=[19112100],deco_ids=expand_groups([19112100]))
        self.e._career_cast_owner=self.owner
        p=replace(self.lease,profile=profile_fingerprint(self.e.profile),signature='')
        p=replace(p,signature=wuqu._lease_signature(p));setattr(self.e,wuqu.ATTR,p)
        action=dict(kind='clear_control',target=self.e.actor,source_root=19290001,
            kinds=['negative_statuses'],all_removable_negative=True)
        draft=copy.deepcopy(self.e.state)
        self.assertTrue(wuqu.clear_action(self.e,action,draft,dict(scope=self.e.scope,now=11.)))
        self.assertIn(wuqu.KEY,self.e.state['status']);self.assertEqual(self.values()['block_chance_override'],0.)
        self.e.state=draft;self.ctl._base_state=copy.deepcopy(draft)
        self.assertEqual(self.values()['block_chance_override'],1.)


if __name__=='__main__':unittest.main()
