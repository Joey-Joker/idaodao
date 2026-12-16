"""归玄实际命中在气血下限与霸体状态下的聚拢边界。"""
import copy
from dataclasses import replace
import unittest
from unittest.mock import patch

from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics import test_zhenwu_guixuan_gather as gather_tests
from native_knack_effects import expand_groups
import native_career_target_motion_bridge as bridge


class GuixuanContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gather_tests.GuixuanGatherTests.setUpClass()
        cls.profiles=gather_tests.GuixuanGatherTests.profiles

    def first_wave(self, *, floor=False, armor=None, evade=False):
        profile=copy.deepcopy(self.profiles[0])
        profile['_description_semantics_enabled']=True
        profile['_knack_deco_groups']=[18112200]
        profile['deco_ids']=expand_groups([18112200])
        profile['fight'][37]=0 if evade else 100000
        f=fixture.RouteCase(profile)
        self.addCleanup(f.close)
        r=f.r;e=f.skills.entry_skills
        if floor:r.boss['row']=dict(r.boss['row'],hp_floor=r.boss['hp'][0])
        if armor:r.boss[armor]=True
        if evade:
            original=r._npc
            def evading(*args,**kwargs):
                npc=original(*args,**kwargs)
                return replace(npc,stats=replace(npc.stats,evasion_rate=1000))
            self.enterContext(patch.object(r,'_npc',side_effect=evading))
            r.rng.seed(0)
        audit.prepare_zhenwu(f,18112101)
        audit.route(f,18112101,2861)
        for _ in range(100):
            raw=f.skills.poll_replies()
            if any((e.authorize(packet)or{}).get('skill')==18112201
                   and(e.authorize(packet)or{}).get('kind')=='default' for packet in raw):
                return f,r,e,raw
            r.accepted(raw);f.clock.advance(.05)
        self.fail('未收到归玄首段原伤害请求')

    def test_landed_hit_at_hp_floor_still_gathers_once_after_store(self):
        f,r,e,raw=self.first_wave(floor=True)
        hp=r.boss['hp'];disk=r.store.path.read_bytes();position=r.boss['physical']
        self.assertEqual(r.accepted(raw),[], '真实命中应先等待聚拢地形')
        self.assertEqual((r.boss['hp'],r.store.path.read_bytes(),r.boss['physical']),(hp,disk,position))
        pending,=[row['pending'] for row in getattr(e,bridge.ATTR)[id(r)].rows.values()]
        gather_tests.GuixuanGatherTests.answer(self,r,pending)
        self.assertEqual(e.poll(),raw)
        self.assertTrue(r.accepted(raw))
        self.assertEqual(r.boss['hp'],hp)
        motions=[v for k,v in f.events if k=='career_target_motion_committed']
        self.assertEqual(len(motions),1)
        self.assertFalse(motions[0]['cancelled'])
        committed=copy.deepcopy((r.store.state,r.boss,e.state))
        r.accepted(raw)
        self.assertEqual((r.store.state,r.boss,e.state),committed)
        self.assertEqual(len([1 for k,v in f.events if k=='career_target_motion_committed']),1)

    def test_live_superarmor_alias_blocks_gather_but_retains_hit_reward(self):
        f,r,e,raw=self.first_wave(armor='superarmor')
        f.effect.powers[9]=(0,100)
        hp=r.boss['hp'][0]
        position=r.boss['physical'];queries=len(r.terrain.calls)
        packets=r.accepted(raw)
        self.assertTrue(packets, '霸体目标应直接结算命中，不等待受控位移')
        self.assertLess(r.boss['hp'][0],hp)
        self.assertEqual(f.effect.powers[9],(10,100))
        owners=getattr(e,bridge.ATTR,{})
        self.assertFalse(owners and owners[id(r)].rows)
        self.assertEqual(len(r.terrain.calls),queries)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==7 for p in packets))
        self.assertEqual(r.boss['physical'],position)
        self.assertFalse(owners[id(r)].service.active)
        skipped,=[v['skipped'] for k,v in f.events if k=='career_target_motion_committed']
        self.assertEqual(skipped,[dict(actor=r.boss['actor'],reason='explicit_existing_NPC_control_immunity')])

    def test_hp_floor_store_failure_preserves_ground_and_retries_once(self):
        f,r,e,raw=self.first_wave(floor=True)
        self.assertEqual(r.accepted(raw),[])
        pending,=[row['pending'] for row in getattr(e,bridge.ATTR)[id(r)].rows.values()]
        gather_tests.GuixuanGatherTests.answer(self,r,pending)
        self.assertEqual(e.poll(),raw)
        before=copy.deepcopy((r.boss,e.state,r.store.state,r.rng.getstate()))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('聚拢同次保存失败')):
            self.assertEqual(r.accepted(raw),[])
        self.assertEqual((r.boss,e.state,r.store.state,r.rng.getstate()),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
        self.assertFalse(any(k=='career_target_motion_committed' for k,v in f.events))
        f.clock.advance(.31)
        retry=f.skills.poll_replies();self.assertEqual(retry,raw)
        self.assertTrue(r.accepted(retry))
        self.assertEqual(r.boss['hp'],before[0]['hp'])
        self.assertEqual(len([1 for k,v in f.events if k=='career_target_motion_committed']),1)
        committed=copy.deepcopy((r.boss,e.state,r.store.state))
        r.accepted(raw)
        self.assertEqual((r.boss,e.state,r.store.state),committed)

    def test_real_miss_at_hp_floor_does_not_gather(self):
        from native_career_phase_bridge import quote_player
        f,r,e,raw=self.first_wave(floor=True,evade=True)
        hp=r.boss['hp'];position=r.boss['physical'];quoted=[]
        def observe(*args,**kwargs):
            result=quote_player(*args,**kwargs);quoted.append(result)
            return result
        with patch('native_career_phase_bridge.quote_player',side_effect=observe):
            r.accepted(raw)
        self.assertTrue(quoted)
        self.assertTrue(all(not hit['hit'] for quote in quoted for hit in quote['hits']))
        self.assertEqual((r.boss['hp'],r.boss['physical']),(hp,position))
        for owner in getattr(e,bridge.ATTR,{}).values():
            self.assertFalse(owner.rows)
            self.assertFalse(owner.service.active)
        self.assertFalse(getattr(e,'_guixuan_actual_gather_caps',{}))
        self.assertFalse(any(k=='career_target_motion_committed' for k,v in f.events))


class TargetArmorInstallTests(unittest.TestCase):
    def test_superarmor_added_by_same_store_prevents_motion_install(self):
        from static.skill_semantics.test_career_target_motion import TargetMotionTests
        TargetMotionTests.setUpClass()
        helper=TargetMotionTests();helper.profiles=TargetMotionTests.profiles
        self.addCleanup(helper.doCleanups)
        f,owner,entry,service,proposal=helper.ready(draft_hp=80)
        service.validate_store_draft(proposal,proposal.after_store_state)
        owner.store._commit(proposal.after_store_state)
        owner.boss['hp']=proposal.paths[0].expected_hp
        owner.boss['superarmor']=True
        position=owner.boss['physical']
        result=service.install_after_store(proposal,committed_store=owner.store.state)
        self.assertFalse(result['cancelled'])
        self.assertEqual(result['packets'],())
        self.assertEqual(result['applied'],[])
        self.assertEqual(result['skipped'],[dict(actor=owner.boss['actor'],reason='latest_explicit_immunity')])
        self.assertFalse(service.active)
        self.assertEqual((owner.boss['hp'][0],owner.boss['physical']),(80,position))


if __name__=='__main__':
    unittest.main(verbosity=2)
