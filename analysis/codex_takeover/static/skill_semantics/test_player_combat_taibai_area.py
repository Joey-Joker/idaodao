"""Rain's original inputs and player hit groups with real connection owners."""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_control import superarmor
from native_player_combat_skills import TAIBAI_YULUO as ROOT, TAIBAI_YULUO_LEAVES as LEAVES
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_heguang_driver as heguang_driver
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class RainFixture(unittest.TestCase):
    def setUp(self):
        self.x = x = session.PlayerCombatSessionTests()
        x.setUp(careers=(1, 0))
        self.addCleanup(x.doCleanups)
        select_knack(x, *self.knack)

        def prepare():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            packets = x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers[9] = (0, 5)
            return packets

        for packet in x.a.call(prepare):
            x.a.send(packet)
        self.health = heguang_driver.HeguangDriverTests().set_target_health
        self.health(x.b)
        x.flush(2)

    def jobs(self, flow):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'taibai-yuluo:{flow}:')]

    def cast(self, flow, target=0):
        a = self.x.a
        raw = request(ROOT, flow, target, actor=a.e.actor, direction=0.)
        a.dispatch(raw)
        result = a.call(lambda: a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, ROOT, flow), result)
        return raw

    def active_armor(self):
        a = self.x.a
        return a.call(lambda: superarmor(a.e, a.e.state, a.e.scope, a.e.clock()))

    def public(self, *, extra_exclusions=False):
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = guixuan.GuixuanPublicWarTests.member(self, x.b.e.actor+1, x.b, guilds[1], 160)
        extra = (rival,)
        if extra_exclusions:
            outside = guixuan.GuixuanPublicWarTests.member(self, x.b.e.actor+2, x.b, guilds[1], 150)
            ally = guixuan.GuixuanPublicWarTests.member(self, x.b.e.actor+3, x.a, guilds[0], 120)
            outside.x = x.a.x-501
            outside.call(outside.sample)
            extra += (outside, ally)
        for owner in extra:
            self.health(owner)
        x.flush(4, extra=extra)
        return extra

class TaibaiRainTests(RainFixture):
    knack = (36304, 16113300)

    def test_duel_first_and_second_use_original_leaves_and_fixed_second_bonus(self):
        x = self.x
        x.duel()
        self.cast(1301, x.b.e.actor)
        x.advance(.9)
        x.flush(4)
        self.assertFalse(self.active_armor())
        self.cast(1302, x.b.e.actor)
        x.advance(.9)
        x.flush(4)
        for flow, leaf, factor in zip((1301, 1302), LEAVES, (1., 1.5)):
            job, = self.jobs(flow)
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            self.assertEqual(job.ack.value['plan']['skill_id'], leaf)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], factor)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_public_first_requires_two_committed_hits_and_expires_without_replay(self):
        x = self.x
        rival, outside, ally = extra = self.public(extra_exclusions=True)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, *extra)}
        raw = self.cast(1303)
        x.advance(.8, extra=extra)
        x.flush(8, extra=extra)
        jobs = self.jobs(1303)
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, rival.e.actor})
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))
        self.assertTrue(self.active_armor())
        for owner in (x.b, rival):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor][0])
        for owner in (outside, ally):
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
        after = tuple(owner.state()['hp'] for owner in (x.b, *extra))
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(tuple(owner.state()['hp'] for owner in (x.b, *extra)), after)
        x.advance(1.99, extra=extra)
        self.assertTrue(self.active_armor())
        x.advance(.02, extra=extra)
        self.assertFalse(self.active_armor())

    def test_failed_second_recipient_write_does_not_grant_armor_until_retry(self):
        x = self.x
        rival, = extra = self.public()
        self.cast(1304)
        with patch.object(rival.store, '_commit', side_effect=OSError('rain recipient write')):
            x.flush(8, extra=extra)
            self.assertTrue(any(event == 'player_combat_store_retry' and data['error'] == 'rain recipient write'
                                for event, data in rival.events))
            self.assertFalse(self.active_armor())
            first, pending = self.jobs(1304)
            self.assertTrue(first.target_committed)
            self.assertFalse(pending.target_committed)
        first_hp = x.b.state()['hp']
        x.advance(.26, extra=extra)
        x.flush(6, extra=extra)
        self.assertTrue(pending.target_committed)
        self.assertTrue(self.active_armor())
        self.assertEqual(x.b.state()['hp'], first_hp)

    def test_public_pojun_both_stages_use_original_offset_and_additive_reach(self):
        x = self.x
        rival, = extra = self.public()
        for flow, leaf, reach in zip((1311, 1312), LEAVES, (900, 1000)):
            with self.subTest(leaf=leaf):
                x.b.x = x.a.x + reach
                rival.x = x.a.x + reach + 1
                x.flush(4, extra=extra)
                before = x.b.state()['hp'][0], rival.state()['hp']
                self.cast(flow)
                x.advance(.9, extra=extra)
                x.flush(10, extra=extra)
                job, = [job for job in self.jobs(flow) if job.target_committed]
                self.assertEqual(job.request.target.actor, x.b.e.actor)
                self.assertTrue(job.ack.accepted and job.ack.value['hit'])
                plan = job.ack.value['plan']
                self.assertEqual(plan['skill_id'], leaf)
                self.assertGreater(plan['damage'], 0)
                self.assertEqual(x.b.state()['hp'][0], before[0] - plan['damage'])
                self.assertEqual(rival.state()['hp'], before[1])

    def test_public_second_uses_only_confirmed_player_hits_for_165_percent(self):
        x = self.x
        rival, = extra = self.public()
        self.cast(1305)
        x.advance(.8, extra=extra)
        x.flush(8, extra=extra)
        x.advance(.9, extra=extra)
        x.flush(2, extra=extra)
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, rival)}
        self.cast(1306)
        x.advance(.9, extra=extra)
        x.flush(10, extra=extra)
        jobs = self.jobs(1306)
        contacts = [job for job in jobs if job.request.key.endswith(':contact')]
        applies = [job for job in jobs if not job.request.key.endswith(':contact')]
        self.assertEqual({job.request.target.actor for job in contacts}, {x.b.e.actor, rival.e.actor}, x.a.events[-20:])
        self.assertTrue(all(job.contact_verified and job.ack.accepted and job.ack.value['hit'] for job in contacts),
                        [(job.request.key, job.status, job.error, job.ack) for job in contacts])
        self.assertEqual({job.request.target.actor for job in applies}, {x.b.e.actor, rival.e.actor}, x.a.events[-20:])
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit'] for job in applies),
                        [(job.request.key, job.status, job.error, job.ack) for job in applies])
        owners = {owner.e.actor: owner for owner in (x.b, rival)}
        for job in applies:
            self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'], 1.65)
            owner = owners[job.request.target.actor]
            plan = job.ack.value['plan']
            self.assertGreater(plan['damage'], 0)
            self.assertEqual(owner.state()['hp'], plan['new_hp'])
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor] - plan['damage'])

    def test_public_second_apply_store_failure_retries_only_uncommitted_target(self):
        x = self.x
        rival, = extra = self.public()
        self.cast(1305)
        x.advance(.8, extra=extra)
        x.flush(8, extra=extra)
        x.advance(.9, extra=extra)
        x.flush(2, extra=extra)
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, rival)}
        saved = rival.state()['file']
        self.cast(1306)
        with patch.object(rival.store, '_commit', side_effect=OSError('rain second-stage recipient write')):
            x.advance(.9, extra=extra)
            x.flush(10, extra=extra)
            self.assertTrue(any(event == 'player_combat_store_retry' and data['error'] == 'rain second-stage recipient write'
                                for event, data in rival.events))
            applies = [job for job in self.jobs(1306) if not job.request.key.endswith(':contact')]
            first, pending = applies
            self.assertEqual(first.request.target.actor, x.b.e.actor)
            self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
            self.assertFalse(pending.target_committed)
            self.assertEqual(pending.request.target.actor, rival.e.actor)
            self.assertLess(x.b.state()['hp'][0], before[x.b.e.actor])
            self.assertEqual(rival.state()['hp'][0], before[rival.e.actor])
            self.assertEqual(rival.state()['file'], saved)
            self.assertAlmostEqual(first.ack.value['source_modifiers']['damage_factor'], 1.65)

        committed_first_hp = x.b.state()['hp'][0]
        x.advance(.26, extra=extra)
        x.flush(4, extra=extra)
        applies = [job for job in self.jobs(1306) if not job.request.key.endswith(':contact')]
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit'] for job in applies))
        self.assertLess(rival.state()['hp'][0], before[rival.e.actor])
        self.assertEqual(x.b.state()['hp'][0], committed_first_hp)
        self.assertAlmostEqual(pending.ack.value['source_modifiers']['damage_factor'], 1.65)


class TaibaiRainWuquTests(RainFixture):
    knack = (36302, 16113100)

    def second_hit(self, *, monsters=False, two_players=False):
        x = self.x
        if two_players:
            extra = self.public()
        else:
            x.duel()
            extra = ()
        mob_ids = ()
        if monsters:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            area = WujiAreaTests()
            area.x = x
            mob_ids = tuple(area.spawn(((x.a.x+250, 3000), (x.a.x+275, 3000)), hp=50000).values())
        self.cast(1411, x.b.e.actor)
        x.advance(.7, extra=extra)
        x.flush(6, extra=extra)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        mob_before = x.a.state()['mobs']['mobs']
        if two_players:
            with patch.object(extra[0].store, '_commit', side_effect=OSError('雨落二式受方暂缓')):
                raw = self.cast(1412)
                x.advance(.9, extra=extra)
                x.flush(9, extra=extra)
                self.assertEqual(x.a.state()['powers'][9], (1, 5))
                self.assertEqual([j.request.target.actor for j in self.jobs(1412) if j.target_committed],
                                 [x.b.e.actor])
        else:
            raw = self.cast(1412, x.b.e.actor)
        x.advance(.9, extra=extra)
        x.flush(10, extra=extra)
        hits = [j for j in self.jobs(1412) if j.target_committed and j.ack.value['hit']]
        self.assertCountEqual([j.request.target.actor for j in hits], [p.e.actor for p in (x.b, *extra)])
        expected = 1 if two_players else 2
        self.assertEqual(x.a.state()['powers'][9], (expected, 5))
        count = len(hits) + len(mob_ids)
        for job in hits:
            facts = job.request.payload['source']['facts']
            self.assertEqual(facts['target_count'], count)
            self.assertEqual(facts['target_player_count'], len(hits))
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.5 if count == 1 else 1)
        mobs = x.a.state()['mobs']['mobs']
        for actor in mob_ids:
            self.assertLess(mobs[actor]['hp'][0], mob_before[actor]['hp'][0])
        x.a.dispatch(raw)
        x.flush(4, extra=extra)
        self.assertEqual(x.a.state()['powers'][9], (expected, 5))
        self.assertFalse(self.active_armor())

    def test_duel_single_player_second_hit_grants_one_sword(self):
        self.second_hit()

    def test_wuqu_slow_payment_still_releases_second_after_original_gcd(self):
        from skill_support import build_cast_failure

        x = self.x
        x.duel()
        original = x.a.store._commit

        def refresh(owner):
            owner.sample()
            self.assertTrue(owner.c.fashion_youyu.publish_current())

        def slow_save(draft):
            if save.call_count == 1:
                x.now += 2.45
                x.b.call(lambda: refresh(x.b))
                refresh(x.a)
            return original(draft)

        with patch.object(x.a.store, '_commit', side_effect=slow_save) as save:
            self.cast(1421, x.b.e.actor)
        self.assertEqual(save.call_count, 2)
        phase = x.a.call(lambda: x.a.c.player_combat.zhenwu_area.batch.selection.phase)
        self.assertEqual((phase['root'], phase['flow'], phase['skill']), (ROOT, 1421, LEAVES[0]))
        cd = x.a.state()['cooldowns'][ROOT]
        x.advance(.59)
        x.flush(6)
        first, = self.jobs(1421)
        self.assertTrue(first.target_committed and first.ack.value['hit'])
        self.assertEqual(first.ack.value['plan']['skill_id'], LEAVES[0])
        early = request(ROOT, 1422, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        self.assertIn(build_cast_failure(ROOT, 1422), x.a.dispatch(early))
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        x.advance(.02)
        raw = self.cast(1423, x.b.e.actor)
        x.advance(.9)
        x.flush(10)
        second, = [job for job in self.jobs(1423) if job.target_committed]
        self.assertTrue(second.ack.accepted and second.ack.value['hit'])
        self.assertEqual(second.ack.value['plan']['skill_id'], LEAVES[1])
        self.assertEqual(second.ack.value['source_modifiers']['damage_factor'], 1.5)
        self.assertEqual(x.a.state()['powers'][9], (2, 5))
        self.assertEqual(x.a.state()['cooldowns'][ROOT], cd)
        hp = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.a.state()['powers'][9]), (hp, (2, 5)))

    def test_one_player_and_two_npcs_second_hit_grants_one_sword(self):
        self.second_hit(monsters=True)

    def test_two_players_second_hit_waits_for_store_retry_and_grants_no_sword(self):
        self.second_hit(two_players=True)

    def test_expired_second_recipient_leaves_one_player_for_sword(self):
        x = self.x
        rival, = extra = self.public()
        self.cast(1411)
        x.advance(.7, extra=extra)
        x.flush(6, extra=extra)
        rival_hp = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('雨落二式受方写入失败')):
            raw = self.cast(1412)
            x.advance(.9, extra=extra)
            x.flush(9, extra=extra)
            pending, = [job for job in self.jobs(1412) if job.request.target.actor == rival.e.actor
                        and not job.request.key.endswith(':contact')]
            self.assertFalse(pending.target_committed)
            self.assertEqual(x.a.state()['powers'][9], (1, 5))
            x.advance(pending.request.deadline - x.now + .01, extra=extra)
            x.flush(10, extra=extra)
        hits = [job for job in self.jobs(1412) if job.target_committed and job.ack.value['hit']]
        self.assertEqual([job.request.target.actor for job in hits], [x.b.e.actor])
        self.assertEqual(rival.state()['hp'], rival_hp)
        self.assertEqual(x.a.state()['powers'][9], (2, 5))
        hp = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4, extra=extra)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.a.state()['powers'][9], (2, 5))


if __name__ == '__main__':
    unittest.main()
