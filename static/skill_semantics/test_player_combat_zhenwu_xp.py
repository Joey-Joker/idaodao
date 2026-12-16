"""天地不仁的真实切磋、杀意和各段原范围。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request

ROOT = 18117001
PHASES = (18117301, 18117401, 18117501, 18117601, 18117701, 18117801)


class ZhenwuXpPlayerTests(unittest.TestCase):
    def setUp(self):
        self.prepare()
        self.x.duel()

    def prepare(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        x = self.x
        def ready():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            packets = x.a.c.sync_shenbing_profile(profile)
            state = copy.deepcopy(x.a.store.state)
            state.powers[4] = (1000, 1000)
            x.a.store._commit(state)
            x.a.effect.powers[4] = state.powers[4]
            return packets
        for packet in x.a.call(ready):
            x.a.send(packet)
        x.flush(2)

    def cast(self, target=0, *, extra=()):
        x = self.x
        raw = request(ROOT, 1295, target, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result.get('accepted')), x.a.events[-12:])
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        x.advance(7, extra=extra)
        x.flush(3, extra=extra)
        return raw, [job for job in x.service.transfers.jobs.values() if
                     job.request.payload['source']['facts']['root'] == ROOT]

    def test_aimed_duel_six_real_damage_stores_and_one_wrath_fee(self):
        x = self.x
        hp = x.b.state()['hp'][0]
        raw, jobs = self.cast(x.b.e.actor)
        self.assertEqual(len(jobs), 6, x.a.events[-15:])
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs),
                        [job.ack for job in jobs])
        plans = [job.ack.value['plan'] for job in jobs]
        self.assertEqual(tuple(plan['skill_id'] for plan in plans), PHASES)
        self.assertTrue(all(plan['damage'] > 0 for plan in plans))
        self.assertEqual(hp - x.b.state()['hp'][0], sum(plan['damage'] for plan in plans))
        saved = x.a.state()['powers'][4], x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush()
        self.assertEqual((x.a.state()['powers'][4], x.b.state()['hp']), saved)
        self.assertEqual(len(x.service.transfers.jobs), 6)

    def test_unselected_duel_peer_at_601_only_takes_the_two_wider_stages(self):
        x = self.x
        x.b.x = 10601
        x.advance(.1)
        _, jobs = self.cast()
        self.assertEqual(tuple(job.ack.value['plan']['skill_id'] for job in jobs if job.ack.accepted), PHASES[-2:])

    def test_one_cast_hits_the_registered_npc_and_unselected_duel_peer(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        _, jobs = self.cast(actor)
        local = [data['resolved'] for name, data in x.a.events if
                 name == 'world_mob_hit' and data['actor'] == actor and data['resolved'] in PHASES]
        self.assertEqual(tuple(local), PHASES)
        self.assertEqual(tuple(job.ack.value['plan']['skill_id'] for job in jobs if job.ack.accepted), PHASES)

    def test_xiaoye_hits_each_in_range_enemy_and_scores_only_committed_damage(self):
        from actor_activity_state import DAY
        import family_xiaoye as xiaoye
        from native_dungeon_packets import _cast_layout
        from native_role_store import save_roles
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests

        x = self.x
        roles = [dict(x.b.role, actor_id=x.b.role['actor_id'] + i, name=name)
                 for i, name in enumerate(('天地敌方远处', '天地本方同盟'), 1)]
        save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, *roles])
        extra = tuple(fixture.ConnectionOwner(x, role, 10200 + i * 100) for i, role in enumerate(roles))
        for owner in extra:
            self.addCleanup(owner.close)
        distant, ally = extra
        for owner in (x.b, *extra):
            HeguangDriverTests.set_target_health(self, owner)
        week, wall = fixture.prepare_xiaoye(x, ((x.a, 5, 0), (x.b, 6, 0), (distant, 6, 1), (ally, 5, 1)))
        for owner, offset in ((x.a, 0), (x.b, 100), (distant, 601), (ally, 150)):
            fixture.load_xiaoye(x, owner, week, offset)
        wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        x.flush(3, extra=extra)

        invalid = request(ROOT, 1295, ally.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(invalid)
        self.assertEqual(x.a.state()['powers'][4], (1000, 1000))
        self.assertTrue(any(event == 'player_combat_preflight_rejected' and '敌对盟会' in data['reason']
                            for event, data in x.a.events))

        fail = []
        commit = distant.store._commit

        def fail_one_hit(draft):
            if not fail and draft.powers[0][0] < distant.store.state.powers[0][0]:
                fail.append(distant.store.state.powers[0][0])
                raise OSError('枭野范围受方写盘失败')
            commit(draft)

        with patch.object(distant.store, '_commit', side_effect=fail_one_hit):
            raw, jobs = self.cast(x.b.e.actor, extra=extra)
        self.assertEqual(fail, [800000])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertEqual({j.request.target.actor for j in jobs}, {x.b.e.actor, distant.e.actor})
        for owner, expected in ((x.b, PHASES), (distant, PHASES[-2:]), (ally, ())):
            plans = [j.ack.value['plan'] for j in jobs if j.request.target.actor == owner.e.actor]
            self.assertEqual(tuple(plan['skill_id'] for plan in plans), expected)
            self.assertEqual(800000 - owner.state()['hp'][0], sum(plan['damage'] for plan in plans))
        total = sum(j.ack.value['plan']['damage'] for j in jobs)
        self.assertGreater(total, 0)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), total)
        hits_per_packet = []
        for packet in x.sent[x.a.e.actor]:
            if (int.from_bytes(packet[4:8], 'big') == 0x15f
                    and int.from_bytes(packet[12:16], 'big') in PHASES
                    and int.from_bytes(packet[16:24], 'big') == x.a.e.actor):
                count = _cast_layout(packet)[-1].count(37)
                if count:
                    hits_per_packet.append(count)
        self.assertEqual(hits_per_packet, [1, 1, 1, 1, 2, 2])
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.assertEqual(len(x.service.transfers.jobs), len(jobs))

    def test_league_multistage_damage_uses_original_ranges_and_actual_score(self):
        import family_league as league
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests

        x = self.x
        distant, week, wall, instance, _, _ = x.prepare_league(third_is_opponent=True)
        distant.x = x.a.x + 601
        wall[0] = week + league.FIRST_START
        x.advance(.05, extra=(distant,))
        targets = x.b, distant
        for owner in targets:
            HeguangDriverTests.set_target_health(self, owner)
        x.flush(3, extra=(distant,))
        before = {owner.e.actor: owner.state()['hp'][0] for owner in targets}
        raw, jobs = self.cast(x.b.e.actor, extra=(distant,))
        self.assertEqual(len(jobs), 8)
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit'] for job in jobs))
        for owner, expected in zip(targets, (PHASES, PHASES[-2:]), strict=True):
            plans = [job.ack.value['plan'] for job in jobs if job.request.target.actor == owner.e.actor]
            self.assertEqual(tuple(plan['skill_id'] for plan in plans), expected)
            damage = sum(plan['damage'] for plan in plans)
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor] - damage)
            ledger = owner.call(lambda: owner.store.state.social['league_hits'][str(instance)]['sources'])
            self.assertEqual(ledger[f'{x.a.e.actor:016x}'], [damage, 0])
        x.a.dispatch(raw)
        x.flush(3, extra=(distant,))
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.assertEqual(len(x.service.transfers.jobs), len(jobs))

    def test_xiaoye_lethal_phase_scores_remaining_hp_and_excludes_defeated_target(self):
        x = self.x
        fixture.start_xiaoye(x)

        def lower_health():
            proposed = copy.deepcopy(x.b.store.state)
            proposed.powers[0] = (1, proposed.powers[0][1])
            x.b.store._commit(proposed)
            x.b.c.active[2]._restore()
            x.b.c.fashion_youyu.publish_current()

        x.b.call(lower_health)
        _, jobs = self.cast()
        self.assertEqual(len(jobs), 1)
        plan = jobs[0].ack.value['plan']
        self.assertEqual((plan['skill_id'], plan['damage'], plan['killed']), (PHASES[0], 1, True))
        self.assertEqual(x.b.state()['hp'][0], 0)
        self.assertGreater(x.b.call(lambda: x.b.store.state.social['xiaoye_revive_at']), 0)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), 1)

class ZhenwuXpPublicWarTests(unittest.TestCase):
    cast = ZhenwuXpPlayerTests.cast

    def test_public_war_tiandiburen_uses_each_wave_range_and_charges_once(self):
        ZhenwuXpPlayerTests.prepare(self)
        x = self.x
        x.declare_public_war()
        x.b.x = x.a.x + 601
        x.advance(.1)
        before = x.b.state()['hp'][0]
        raw, jobs = self.cast()
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))
        self.assertEqual(tuple(job.ack.value['plan']['skill_id'] for job in jobs), PHASES[-2:])
        self.assertEqual(before - x.b.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in jobs))
        after = (x.b.state()['hp'], x.a.state()['powers'][4])
        x.a.dispatch(raw)
        x.flush()
        self.assertEqual((x.b.state()['hp'], x.a.state()['powers'][4]), after)
        self.assertEqual(len(x.service.transfers.jobs), 2)
