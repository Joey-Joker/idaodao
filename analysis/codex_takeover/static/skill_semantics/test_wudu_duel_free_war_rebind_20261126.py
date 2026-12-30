"""四条切磋与自由宣战双方真实Owner重绑；由主线程独立串行验证。"""
import copy
import unittest

from static.skill_semantics import test_wudu_player_soul as duel_fixture
from static.skill_semantics import test_wudu_public_war_soul_lifetime_20261125 as war_fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WUDU_KUANGFENG
from native_player_combat_transfer import TransferRejected
from native_player_combat_wudu import MARKS
from native_player_combat_wudu_soul import KEY as SOUL_KEY, READY


class _RebindChecks:
    extra = ()

    def read_mark(self):
        return self.b.call(lambda: copy.deepcopy(
            self.b.e.state['status'][MARKS][str(self.a.e.actor)]))

    def powers(self, owner):
        def read():
            powers = dict(owner.effect.powers)
            powers.update(owner.store.state.powers)
            return powers
        return owner.call(read)

    def at(self, when):
        self.assertGreaterEqual(when, self.x.now)
        self.x.now = when
        for owner in (self.x.a, self.x.b, *self.extra):
            owner.call(owner.sample)
            self.assertTrue(owner.call(owner.c.fashion_youyu.publish_current))

    def poll(self, owner):
        for packet in owner.call(lambda: owner.c.player_combat.poll()):
            owner.send(packet)

    def plant(self, flow):
        pending = self.a.call(lambda: None if self.a.e.pending is None else
                              (self.a.e.pending['plan']['spell'], self.a.e.pending['next_at']))
        if pending is not None and pending[0] == WUDU_KUANGFENG:
            self.at(max(self.x.now, pending[1]) + .001)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        self.a.dispatch(request(WUDU_KUANGFENG, flow, self.b.e.actor,
                                actor=self.a.e.actor, direction=0.))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']), self.a.events[-12:])
        self.x.advance(.8, extra=self.extra)
        self.x.flush(4, extra=self.extra)
        job, = [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:{flow}:')]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertEqual(job.status, 'settled')
        mark = self.read_mark()
        self.assertEqual(job.ack.value['wudu_soul_planted'], mark)
        self.assertEqual(mark['source_binding_token'], job.request.source.token)
        self.assertEqual(mark['target_binding_token'], job.request.target.token)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        return job, mark

    def rebind_player(self, owner):
        paths = self.a.store.path, self.b.store.path
        saved = tuple(path.read_bytes() for path in paths)

        def rebind():
            previous = owner.c.player_combat
            old = previous.tx.binding
            connection = owner.c.connection
            previous.close('wudu_duel_free_war_binding_rebind_test')
            self.assertTrue(previous.closed)
            current = self.x.service.bind_session(owner.c)
            self.assertIsNotNone(current)
            self.assertIsNot(current, previous)
            self.assertIs(current.entry, previous.entry)
            self.assertIs(current.lease, previous.lease)
            self.assertIs(owner.c.connection, connection)
            self.assertFalse(owner.closed)
            binding = current.tx.binding
            self.assertEqual((binding.entry_id, binding.scope, binding.nonce),
                             (old.entry_id, old.scope, old.nonce))
            self.assertNotEqual(binding.token, old.token)
            with self.x.registry.lock:
                self.assertIs(self.x.service.transfers.bindings[binding.lease_token], binding)
                self.x.service.transfers._live(binding)
                with self.assertRaises(TransferRejected):
                    self.x.service.transfers._live(old)
            return old, binding

        old, current = owner.call(rebind)
        self.assertEqual(tuple(path.read_bytes() for path in paths), saved)
        return old, current

    def assert_fresh_lifetime(self, old, job, new, rebound_owner, retired_binding):
        self.assertNotEqual(new['id'], old['id'])
        self.assertIsNone(job.ack.value['wudu_soul_ready'])
        self.assertLess(self.x.now, old['until'])
        self.assertLess(old['until'], new['until'])
        self.assertNotIn(old['id'], self.b.call(lambda: dict(self.b.e.state['status'].get(READY, {}))))
        pending = self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls))
        if rebound_owner is self.a:
            self.assertEqual(set(pending), {new['id']})
        else:
            self.assertEqual(set(pending), {old['id'], new['id']})
            self.assertIs(pending[old['id']].origin.target, retired_binding)
        self.assertEqual(pending[new['id']].mark, new)
        hp, power9 = self.powers(self.b)[0], self.powers(self.a)[9]
        self.at(old['until'])
        self.poll(self.a)
        self.poll(self.b)
        self.poll(self.a)
        self.assertEqual(self.powers(self.b)[0], hp)
        self.assertEqual(self.powers(self.a)[9], power9)
        self.assertEqual(self.read_mark(), new)
        self.assertEqual(self.a.call(lambda: set(self.a.c.player_combat.wudu_souls)), {new['id']})
        self.assertNotIn(old['id'], self.b.call(lambda: dict(self.b.e.state['status'].get(READY, {}))))
        self.assertFalse([job for job in self.x.service.transfers.jobs.values()
                          if job.request.key.startswith(SOUL_KEY)])
        self.assertAlmostEqual(self.projected_factor(), 1.05)


class WuduDuelBindingRebindTests(_RebindChecks, unittest.TestCase):
    setUp = duel_fixture.WuduPlayerSoulTests.setUp
    projected_factor = duel_fixture.WuduPlayerSoulTests.projected_factor

    def check_duel_rebind(self, owner, flow):
        planted, old = self.plant(flow)
        duel = old['duel']
        self.assertIsNotNone(duel)
        self.assertIsNone(old['battlefield'])
        counterpart = self.b if owner is self.a else self.a
        unchanged = counterpart.call(lambda: counterpart.c.player_combat.tx.binding)
        retired, current = self.rebind_player(owner)
        self.assertIs(retired, planted.request.source if owner is self.a else planted.request.target)
        self.assertIs(counterpart.call(lambda: counterpart.c.player_combat.tx.binding), unchanged)
        self.assertNotIn(duel, self.x.service.relations.duels)
        for player in (self.a, self.b):
            self.assertNotIn(player.c.player_combat.lease.token, self.x.service.relations.members)
        self.assertEqual(self.read_mark(), old)
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.x.duel()
        rematch = self.a.call(lambda: self.x.service.relations.members[self.a.c.player_combat.lease.token])
        self.assertNotEqual(rematch, duel)
        self.assertEqual(self.b.call(lambda: self.x.service.relations.members[self.b.c.player_combat.lease.token]), rematch)
        current_duel = self.x.service.relations.duels[rematch]
        self.assertTrue(current_duel.accepted)
        self.assertEqual(current_duel.started, {planted.request.source.lease_token, planted.request.target.lease_token})
        self.assertLess(self.x.now, old['until'])
        self.assertAlmostEqual(self.projected_factor(), 1.)
        power9 = self.powers(self.a)[9]
        fresh, new = self.plant(flow + 1)
        self.assertEqual(self.powers(self.a)[9], power9)
        self.assertEqual(new['duel'], rematch)
        self.assertIsNone(new['battlefield'])
        self.assertIs(fresh.request.source if owner is self.a else fresh.request.target, current)
        self.assert_fresh_lifetime(old, fresh, new, owner, retired)

    def test_duel_source_same_entry_rebind_drops_old_bonus_and_replants_without_old_pending(self):
        self.check_duel_rebind(self.a, 8471)

    def test_duel_target_same_entry_rebind_drops_old_bonus_and_expiry_cannot_cross_binding(self):
        self.check_duel_rebind(self.b, 8473)


class WuduFreeWarBindingRebindTests(_RebindChecks, unittest.TestCase):
    join_source_family = war_fixture.WuduPublicWarSoulLifetimeTests.join_source_family
    current_source_sides = war_fixture.WuduPublicWarSoulLifetimeTests.current_source_sides
    projected_factor = war_fixture.WuduPublicWarSoulLifetimeTests.projected_factor

    def setUp(self):
        war_fixture.WuduPublicWarSoulLifetimeTests.setUp(self)
        self.extra = (self.a,)

    def check_free_war_rebind(self, owner, flow):
        old = self.read_mark()
        self.assertEqual(old, self.mark)
        self.assertIsNone(old['duel'])
        sides, wall = self.current_source_sides(), self.wall[0]
        self.assertEqual(sides, self.original_sides)
        counterpart = self.b if owner is self.a else self.a
        unchanged = counterpart.call(lambda: counterpart.c.player_combat.tx.binding)
        retired, current = self.rebind_player(owner)
        self.assertIs(retired, self.source_binding if owner is self.a else self.target_binding)
        self.assertIs(counterpart.call(lambda: counterpart.c.player_combat.tx.binding), unchanged)
        self.assertEqual(self.current_source_sides(), sides)
        self.assertEqual(self.wall[0], wall)
        self.assertFalse(self.x.service.relations.duels)
        self.assertEqual(self.read_mark(), old)
        self.assertLess(self.x.now, old['until'])
        self.assertAlmostEqual(self.projected_factor(), 1.)
        power9 = self.powers(self.a)[9]
        fresh, new = self.plant(flow)
        self.assertEqual(self.powers(self.a)[9], power9)
        self.assertIsNone(new['duel'])
        self.assertEqual(new['battlefield'], old['battlefield'])
        self.assertIs(fresh.request.source if owner is self.a else fresh.request.target, current)
        self.assert_fresh_lifetime(old, fresh, new, owner, retired)
        self.assertEqual(self.current_source_sides(), sides)
        self.assertEqual(self.wall[0], wall)
        self.assertFalse(self.x.service.relations.duels)

    def test_free_war_source_same_entry_rebind_drops_old_bonus_and_replants_without_old_pending(self):
        self.check_free_war_rebind(self.a, 25511)

    def test_free_war_target_same_entry_rebind_drops_old_bonus_and_expiry_cannot_cross_binding(self):
        self.check_free_war_rebind(self.b, 25512)


if __name__ == '__main__':
    unittest.main()
