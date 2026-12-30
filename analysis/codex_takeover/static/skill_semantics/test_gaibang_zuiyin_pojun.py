"""当前醉饮破军的实际选区、玩家回执和人数奖励。"""
import copy
import random
import struct
import unittest
from unittest.mock import patch

from static.skill_semantics import test_gaibang_description_contract as npc
from static.skill_semantics import test_gaibang_player_counter_area as players
from static.skill_semantics import audit_description_forms as audit
from static.world_mobs.test_world_mob_runtime import request as skill_request
from native_gaibang_zuiyin import ROOT, GROUP


def area_request(actor, flow, x, y, layer=0):
    return skill_request(ROOT, flow, 0, actor=actor, direction=0., target_type=2,
                         target_raw=struct.pack('>4i',layer,round(x),round(y),0))


class ZuiyinNpcTests(unittest.TestCase):
    setUpClass = classmethod(npc.GaibangDescriptionTests.setUpClass.__func__)
    ready = npc.GaibangDescriptionTests.ready

    def test_selected_npc_active_damage_without_drinking_and_90_second_cooldown(self):
        f, r, e = self.ready(GROUP)
        before = dict(f.effect.powers)
        hp = r.boss['hp'][0]
        at = f.clock()
        audit.route(f, ROOT, 5721)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        audit.pump(f, 1)
        self.assertLess(r.boss['hp'][0], hp)
        self.assertEqual(r.cooldowns[ROOT], at + 90)
        self.assertEqual({k: f.effect.powers[k] for k in (9, 10)}, {k: before[k] for k in (9, 10)})
        statuses = e.state['career_semantics']['3']['statuses']
        self.assertFalse(set(statuses) & {'zuiyi', 'drunken_free', 'drinking_parry', 'drunken_second', 'sprint', 'zongjiu'})
        raw=audit.request(ROOT,5722,r.boss['actor'],actor=e.actor,direction=0.)
        self.assertIsNotNone(r.preflight(0x172,raw))
        self.assertFalse([event for event in f.events if event[0] == 'career_description_phase_exception'])


class ZuiyinPlayerTests(unittest.TestCase):
    groups=(GROUP,)
    setUp = players.GaibangPlayerAreaTests.setUp
    flush = players.GaibangPlayerAreaTests.flush
    advance = players.GaibangPlayerAreaTests.advance
    cast = players.GaibangPlayerAreaTests.cast
    create_league_guild = players.GaibangPlayerAreaTests.create_league_guild

    def active_area(self, players=3):
        for index, owner in enumerate(self.enemies):
            owner.x, owner.y = self.b.x + (200 + 100 * index if index<players else 1400), self.b.y
        self.far.x = self.b.x + 1200
        self.behind.x = self.b.x - 1200
        for owner in self.owners:
            owner.call(owner.sample)
        self.flush(3, extra=self.extra)
        before = {owner: owner.state() for owner in self.owners}
        raw = area_request(self.b.e.actor,5731,self.b.x+200,self.b.y)
        return before,raw

    def assert_result(self,before,players):
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-20:])
        for owner in self.enemies[:players]:
            self.assertLess(owner.state()['hp'][0], before[owner]['hp'][0], self.b.events[-20:])
            control=owner.state()['entry']['status']['player_control_layers']['knockup']
            self.assertEqual(control['source'],ROOT)
        for owner in (self.ally,self.far,self.behind,*self.enemies[players:]):
            self.assertEqual(owner.state()['hp'],before[owner]['hp'])
        state=self.b.state()['entry'];statuses=state['career_semantics']['3']['statuses']
        self.assertFalse(set(statuses) & {'zuiyi','drunken_free','drinking_parry','drunken_second'})
        self.assertEqual(self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT])-self.now,67 if players>=2 else 90)
        if players:
            seconds=15 if players>=3 else 5
            self.assertEqual(statuses['zongjiu']['until'] - self.now,seconds)
            self.assertEqual(statuses['sprint']['until'] - self.now,seconds)
            armor=[v for v in state['status']['career_effect_leases'].values() if v['source']==ROOT and v['kind']=='superarmor']
            self.assertEqual(len(armor),int(players>=2))
            if armor:self.assertEqual(armor[0]['until']-self.now,seconds)
        else:self.assertFalse(set(statuses) & {'zongjiu','sprint'})
        hits=[j for j in self.service.transfers.jobs.values() if j.request.payload.get('pojun_apply') and j.target_committed]
        self.assertEqual(len(hits),players)
        self.assertEqual({j.request.payload['source']['career']['damage_factor'] for j in hits},
                         {1+.1*(players-1)} if players else set())

    def test_three_players_receive_one_active_area_and_fifteen_second_rewards(self):
        before,raw=self.active_area()
        self.b.dispatch(raw)
        self.flush(30, extra=self.extra)
        self.assert_result(before,3)
        after={owner:owner.state() for owner in self.owners}
        self.b.dispatch(raw);self.flush(4,extra=self.extra)
        for owner in self.owners:
            self.assertEqual(owner.state()['hp'],after[owner]['hp'])
        self.assertEqual(self.b.state()['entry']['career_semantics'],after[self.b]['entry']['career_semantics'])
        from native_player_combat_control import superarmor
        armor=self.b.call(lambda:superarmor(self.b.e,self.b.e.state,self.b.e.scope,self.now+14.999))
        expired=self.b.call(lambda:superarmor(self.b.e,self.b.e.state,self.b.e.scope,self.now+15))
        self.assertTrue(armor);self.assertFalse(expired)

    def test_single_player_selected_target_grants_five_seconds_without_cooldown_reduction(self):
        before,_=self.active_area(1)
        raw=skill_request(ROOT,5731,self.a.e.actor,actor=self.b.e.actor,direction=0.)
        self.b.dispatch(raw);self.flush(20,extra=self.extra)
        self.assert_result(before,1)

    def test_two_player_receiver_store_retry_and_source_store_retry_credit_once(self):
        before,raw=self.active_area(2)
        self.b.dispatch(raw)
        with patch.object(self.c.store,'_commit',side_effect=OSError('醉饮破军第二受方写盘失败')):
            self.flush(25,extra=self.extra)
        self.assertEqual(self.c.state()['file'],before[self.c]['file'])
        self.assertNotIn('zongjiu',self.b.state()['entry']['career_semantics']['3']['statuses'])
        self.now+=.26
        for owner in self.owners:owner.call(owner.sample)
        with patch.object(self.b.store,'_commit',side_effect=OSError('醉饮破军源方奖励写盘失败')):
            self.flush(25,extra=self.extra)
        self.assertLess(self.c.state()['hp'][0],before[self.c]['hp'][0])
        self.assertNotIn('zongjiu',self.b.state()['entry']['career_semantics']['3']['statuses'])
        self.now+=.26
        for owner in self.owners:owner.call(owner.sample)
        self.flush(25,extra=self.extra)
        # 冷却基于初次付款时间，增益基于最终源方提交时间。
        cooldown=self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT])
        self.assertAlmostEqual(cooldown-self.now,67-.52)
        statuses=self.b.state()['entry']['career_semantics']['3']['statuses']
        self.assertEqual(statuses['zongjiu']['until']-self.now,5)
        self.assertEqual(len([j for j in self.service.transfers.jobs.values() if j.target_committed and j.request.payload.get('pojun_apply')]),2)


class ZuiyinPlayerMissTests(unittest.TestCase):
    flush=players.session.PlayerCombatSessionTests.flush
    duel=players.session.PlayerCombatSessionTests.duel
    advance=players.session.PlayerCombatSessionTests.advance

    def setUp(self):
        players.session.PlayerCombatSessionTests.setUp(self,careers=(0,3),target_role_level=73)
        self.duel()
        def select():
            from native_career_enhancements import enhance_profile
            from native_knack_effects import expand_groups
            profile=copy.deepcopy(self.b.c.profile)
            profile['_knack_deco_groups']=[GROUP]
            profile['deco_ids']=sorted(set(profile['deco_ids'])|set(expand_groups([GROUP])))
            if '_shenbing_entry' in profile:profile['_shenbing_entry']['union']=list(profile['deco_ids'])
            profile=enhance_profile(profile);self.b.c.profile=profile;self.b.c.active[0].update_profile(profile)
        self.b.call(select)
        self.flush(3)

    def test_player_miss_keeps_ninety_seconds_and_grants_no_rewards(self):
        before=self.a.state()
        seed=next(seed for seed in range(1000) if random.Random(seed).random()>.99)
        self.b.call(lambda:self.b.c.world_mobs.rng.seed(seed))
        raw=area_request(self.b.e.actor,5739,self.a.x,self.a.y)
        self.b.dispatch(raw);self.flush(20)
        jobs=[j for j in self.service.transfers.jobs.values() if j.request.key.startswith('gaibang-zuiyin:')]
        self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0].ack.accepted)
        self.assertFalse(jobs[0].ack.value['hit'])
        self.assertEqual(self.a.state()['hp'],before['hp'])
        self.assertEqual(self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT])-self.now,90)
        statuses=self.b.state()['entry']['career_semantics']['3']['statuses']
        self.assertFalse(set(statuses)&{'sprint','zongjiu','drinking_parry'})


class ZuiyinAreaTests(unittest.TestCase):
    setUpClass=classmethod(npc.GaibangAreaDescriptionTests.setUpClass.__func__)
    ready=npc.GaibangAreaDescriptionTests.ready

    def test_type2_area_radius_layer_height_and_empty_cast(self):
        for outside in ('radius','layer','height','empty'):
            with self.subTest(outside=outside):
                h,f,w,e,a,b=self.ready(GROUP)
                origin=f.f.terrain.pos
                h.place(w,a,origin,700,0)
                h.place(w,b,origin,701 if outside=='radius' else 700,0,
                        z=301 if outside=='height' else 0,layer=1 if outside=='layer' else 0)
                x=origin[0]+(1000 if outside=='empty' else 200)
                if outside=='empty':
                    h.place(w,a,origin,-100,0);h.place(w,b,origin,-200,0)
                before={actor:w.state['mobs'][actor]['hp'][0] for actor in (a,b)}
                raw=area_request(e.actor,5741,x,origin[1])
                self.assertIsNone(w.preflight(0x172,raw))
                w.accepted(f.skills.handle_request(0x172,raw) or []);f.drain(1)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                if outside=='empty':self.assertEqual(w.state['mobs'][a]['hp'][0],before[a])
                else:self.assertLess(w.state['mobs'][a]['hp'][0],before[a])
                self.assertEqual(w.state['mobs'][b]['hp'][0],before[b])
                self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
                self.doCleanups()

    def test_invalid_area_rejected_before_resource_or_cooldown_commit(self):
        for x,layer in ((1001,0),(200,1)):
            with self.subTest(x=x,layer=layer):
                h,f,w,e,a,b=self.ready(GROUP);origin=f.f.terrain.pos
                before=copy.deepcopy((w.store.state.powers,w.cooldowns,e.state))
                raw=area_request(e.actor,5742,origin[0]+x,origin[1],layer)
                pre=w.preflight(0x172,raw)
                if pre is None:w.accepted(f.skills.handle_request(0x172,raw) or [])
                self.assertFalse(e.last_result.get('accepted'),e.last_result)
                self.assertEqual((w.store.state.powers,w.cooldowns,e.state),before)
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
