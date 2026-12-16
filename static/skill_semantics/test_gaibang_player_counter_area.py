"""普通醉饮格反的联赛敌我授权与各连接多人控制。"""
import copy
import math
import random
import struct
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request as skill_request
from native_role_store import save_roles

ROOT = 13110001


class GaibangPlayerAreaTests(unittest.TestCase):
    groups=()
    flush = session.PlayerCombatSessionTests.flush
    advance = session.PlayerCombatSessionTests.advance
    cast = session.PlayerCombatSessionTests.cast
    create_league_guild = session.PlayerCombatSessionTests.create_league_guild

    def setUp(self, career=3):
        session.PlayerCombatSessionTests.setUp(self, careers=(0, career))
        import family_league as league
        third, week, wall, _, guild, _ = session.PlayerCombatSessionTests.prepare_league(
            self, third_is_opponent=True)
        self.ally = third
        roles = [dict(self.a.role, actor_id=self.b.role['actor_id'] + i + 2,
                      name='醉饮范围' + str(i)) for i in range(4)]
        save_roles(self.f.root / 'offline_roles.json', [self.a.role, self.b.role, third.role, *roles])
        self.extra = tuple(session.ConnectionOwner(self, role, 10200 + i * 100, wall_clock=lambda: wall[0])
                           for i, role in enumerate(roles))
        for owner in self.extra:
            self.addCleanup(owner.close)
        self.c, self.d, self.far, self.behind = self.extra
        self.extra = (*self.extra, third)
        self.owners = (self.a, self.b, *self.extra)
        self.enemies = (self.a, self.c, self.d)

        reserves = self.extra[:-1]
        for owner in reserves:
            owner.call(lambda owner=owner: setattr(owner.store, 'wall_clock', lambda: week - 8 * league.DAY))
            owner.call(lambda owner=owner: owner.c.social.join_alliance(owner.e.actor, 5))
            owner.call(lambda owner=owner: owner.c.social.join_family(owner.e.actor, guild, ''))
        applicant_ids = [owner.e.actor for owner in reserves]
        def approve():
            self.a.store.wall_clock = lambda: week - 8 * league.DAY
            self.a.c.social.join_list(self.a.e.actor, applicant_ids=applicant_ids,
                                     agree=True, request_key='c' * 64)
            self.a.store.wall_clock = lambda: wall[0]
        self.a.call(approve)
        for owner in reserves:
            owner.call(owner.c.social.receive_reviews)
            owner.call(lambda owner=owner: setattr(owner.store, 'wall_clock', lambda: wall[0]))
            self.assertTrue(any(packet[4:8] == struct.pack('>I', 0x3fd)
                                for packet in owner.request(league.ENTER_REQ, b'\0')), owner.events[-8:])
            owner.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
            owner.call(owner.sample)

        wall[0] = week + league.FIRST_START
        self.flush(3, extra=self.extra)
        origin = self.b.x
        for index, owner in enumerate(self.enemies):
            owner.x, owner.y = origin + (100, 300, 500)[index], self.b.y
        self.ally.x, self.ally.y = origin + 200, self.b.y
        self.far.x, self.far.y = origin + 501, self.b.y
        self.behind.x, self.behind.y = origin - 100, self.b.y
        for owner in self.owners:
            owner.call(owner.sample)
        def select_pojun():
            from native_career_enhancements import enhance_profile
            from native_knack_effects import expand_groups
            profile = copy.deepcopy(self.b.c.profile)
            profile['_knack_deco_groups'] = list(self.groups)
            profile['deco_ids'] = sorted(set(profile['deco_ids']) | set(expand_groups(list(self.groups))))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile = enhance_profile(profile)
            self.b.c.profile = profile
            self.b.c.active[0].update_profile(profile)
        self.b.call(select_pojun)
        self.flush(3, extra=self.extra)

    def drink(self):
        self.b.dispatch(skill_request(ROOT, 9241, 0, actor=self.b.role['actor_id'], direction=0.))
        self.flush(2, extra=self.extra)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']), self.b.events[-12:])
        self.assertTrue(self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9241)]['charged']))
        self.assertIn('drinking_parry', self.b.state()['entry']['career_semantics']['3']['statuses'])

    def test_three_actual_enemy_controls_retry_store_and_ignore_replay(self):
        self.drink()
        before = {owner: owner.state() for owner in self.owners}
        cooldown = self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT])
        import native_player_combat_gaibang_counter as counter
        original_control = counter._control
        original_register = counter.register
        pending = [True]
        retried = []
        registered = []
        def capture_register(player, relation, reaction):
            original_register(player, relation, reaction)
            registered.append(next(iter(player.manager.relations.gaibang_counters.values())))
        def retry_control(player, pulse):
            if player.entry.actor == self.c.role['actor_id'] and pending[0]:
                retried.append(player.entry.actor)
                return None
            return original_control(player, pulse)
        with patch.object(counter, 'register', side_effect=capture_register), \
             patch.object(counter, '_control', side_effect=retry_control):
            raw, _ = self.cast(9242)
            self.a.pump()
            with patch.object(self.b.store, '_commit',
                              side_effect=OSError('Gaibang league original receiver Store failure')):
                self.b.pump()
            failed = self.b.state()
            self.assertEqual(failed['file'], before[self.b]['file'])
            self.assertEqual(failed['entry'], before[self.b]['entry'])
            self.assertEqual(failed['powers'], before[self.b]['powers'])
            self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cooldown)
            self.assertFalse(registered)
            self.assertFalse(self.service.relations.gaibang_counters)
            self.advance(.26, extra=self.extra)
            self.flush(3, extra=self.extra)
            self.assertTrue(self.a.call(lambda: self.a.e.last_result.get('accepted')),
                            self.a.events[-12:])
            self.assertTrue(registered, self.a.events[-12:])
            self.assertEqual({contact[0].actor for contact in registered[0].contacts.values()},
                             {owner.role['actor_id'] for owner in self.enemies})
            pulse, = self.service.relations.gaibang_counters.values()
            self.assertNotIn(self.c.role['actor_id'], pulse.results)
            self.assertEqual({actor for actor, applied in pulse.results.items() if applied},
                             {self.a.role['actor_id'], self.d.role['actor_id']})
            self.assertEqual(pulse.credited, 2)
            self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cooldown - 11)
            self.assertNotIn('sprint', self.b.state()['entry']['career_semantics']['3']['statuses'])
            pending[0] = False
            self.flush(3, extra=self.extra)
        self.assertTrue(retried)
        self.assertEqual(len(registered), 1)
        self.assertFalse(self.service.relations.gaibang_counters)
        for owner in self.enemies:
            self.assertEqual(owner.state()['entry']['status']['player_control_layers']['knockup']['source'], ROOT)
        for owner in (self.ally, self.far, self.behind):
            self.assertNotIn('knockup', owner.state()['entry'].get('status', {}).get('player_control_layers', {}))
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cooldown - 14)
        self.assertNotIn('sprint', self.b.state()['entry']['career_semantics']['3']['statuses'])
        lease = [row for row in self.b.state()['entry']['status']['career_effect_leases'].values()
                 if row.get('source') == ROOT and row.get('modifiers', {}).get('speed_multiplier') == 2]
        self.assertEqual(len(lease), 0)
        for owner in self.owners:
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])
        controls = {owner: copy.deepcopy(owner.state()['entry']['status']['player_control_layers']['knockup'])
                    for owner in self.enemies}
        self.a.dispatch(raw)
        self.flush(3, extra=self.extra)
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cooldown - 14)
        self.assertNotIn('sprint', self.b.state()['entry']['career_semantics']['3']['statuses'])
        for owner, control in controls.items():
            self.assertEqual(owner.state()['entry']['status']['player_control_layers']['knockup'], control)


class GaibangPlayerMissTests(unittest.TestCase):
    flush = session.PlayerCombatSessionTests.flush
    advance = session.PlayerCombatSessionTests.advance
    duel = session.PlayerCombatSessionTests.duel
    cast = session.PlayerCombatSessionTests.cast

    def setUp(self):
        session.PlayerCombatSessionTests.setUp(self, role_level=73, target_role_level=130, careers=(0, 3))
        self.duel()

    def test_original_hit_roll_miss_keeps_paid_drinking_guard_and_no_counter_credit(self):
        self.b.dispatch(skill_request(ROOT, 9251, 0, actor=self.b.role['actor_id'], direction=math.pi))
        self.flush(2)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']), self.b.events[-12:])
        self.assertTrue(self.b.call(lambda: self.b.c.world_mobs.casts[(ROOT, 9251)]['charged']))
        before = self.b.state()
        guard = before['entry']['career_semantics']['3']['statuses']['drinking_parry']
        seed = next(seed for seed in range(1000) if random.Random(seed).random() > .99)
        self.a.call(lambda: self.a.c.world_mobs.rng.seed(seed))
        raw, _ = self.cast(9252)
        self.flush(5)
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']), self.a.events[-12:])
        job, = (job for job in self.service.transfers.jobs.values()
                if job.request.payload['source']['facts']['flow'] == 9252)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertFalse(job.ack.value['hit'])
        hit, = job.ack.value['plan']['hits']
        self.assertFalse(hit['hit'])
        self.assertGreater(hit['rolls'][0], hit['hit_chance'])
        after = self.b.state()
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][3], before['powers'][3])
        self.assertEqual(after['cooldowns'][ROOT], before['cooldowns'][ROOT])
        self.assertEqual(after['entry']['career_semantics']['3']['statuses']['drinking_parry'], guard)
        self.assertNotIn('knockup', self.a.state()['entry'].get('status', {}).get('player_control_layers', {}))
        self.assertFalse(self.service.relations.gaibang_counters)
        self.a.dispatch(raw)
        self.flush(3)
        self.assertEqual(self.b.state()['entry']['career_semantics']['3']['statuses']['drinking_parry'], guard)
        self.assertEqual(self.b.state()['cooldowns'][ROOT], before['cooldowns'][ROOT])


if __name__ == '__main__':
    unittest.main()
