"""真实 Registry 注销出勤窗口：保留回调 ready，异常恢复可见性与原生缺员计时。"""
from concurrent.futures import Future
from pathlib import Path
from threading import Thread
from unittest.mock import patch
import socket
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

import family_manor_raid as raid
from native_purchase_store import purchase_save_guard
from native_raid_team import Registry


class AchievementPresenceDepartureTests(unittest.TestCase):
    def setUp(self):
        self.registry = Registry()
        self.day = 20000 * raid.DAY
        self.site = 15
        self.instance = raid.instance_id(self.day, self.site)
        self.map_id = 10004
        self.actor = (1 << 48) + 700

    def peer(self, *, ready=True, **changes):
        server, client = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        actor = self.actor
        self.actor += 1
        member = dict(actor=actor, name='出勤测试', map_id=self.map_id,
                      instance=self.instance, instance_opened_at=self.day,
                      x=123503, y=101988, hp=48002, max_hp=48002,
                      mp=808, max_mp=808, dingli=7, max_dingli=10,
                      career=5, level=130, gender=0, gongli=36277, zhanli=34292)
        member.update(changes)
        return self.registry.register(actor, 'departure:' + str(actor), server,
                                      member, scene='departure', ready=ready)

    def presence_from_save_thread(self):
        result = Future()

        def read():
            try:
                with purchase_save_guard:
                    sample = (self.registry.scene_actors(self.map_id, self.instance, self.day),
                              self.registry.scene_population(self.map_id, self.instance))
                result.set_result(sample)
            except BaseException as error:
                result.set_exception(error)

        worker = Thread(target=read, daemon=True)
        self.addCleanup(worker.join, 2)
        worker.start()
        return result.result(timeout=2)

    def callback_presence(self, lease, ready):
        self.assertTrue(self.registry.lock._is_owned())
        self.assertFalse(self.registry.presence_lock.locked())
        self.assertIn(lease.token, self.registry.peers)
        self.assertEqual(self.registry.actors[lease.actor], lease.token)
        self.assertIs(self.registry._peer(lease, owner=True).ready, ready)
        return self.presence_from_save_thread()

    def test_depart_callback_excludes_peer_from_both_queries_and_preserves_ready(self):
        staying = self.peer()
        for ready in (True, False):
            with self.subTest(ready=ready):
                leaving = self.peer(ready=ready)
                original = self.registry.interaction_invites.depart
                observed = []

                def depart(*args):
                    observed.append(self.callback_presence(leaving, ready))
                    return original(*args)

                with patch.object(self.registry.interaction_invites, 'depart', side_effect=depart):
                    self.registry.unregister(leaving)
                self.assertEqual(observed, [({staying.actor}, 1)])
                self.assertNotIn(leaving.token, self.registry.peers)
                self.assertNotIn(leaving.actor, self.registry.actors)
                self.assertEqual(self.presence_from_save_thread(), ({staying.actor}, 1))

    def test_callback_exception_restores_registered_peer_and_propagates_same_error(self):
        staying = self.peer()
        for stage in ('interaction_invites', 'tongxin_ceremony'):
            with self.subTest(stage=stage):
                leaving = self.peer()
                peer = self.registry._peer(leaving, owner=True)
                failure = RuntimeError('注销回调失败:' + stage)
                observed = []

                def depart(*args):
                    observed.append(self.callback_presence(leaving, True))
                    raise failure

                with patch.object(getattr(self.registry, stage), 'depart', side_effect=depart):
                    with self.assertRaises(RuntimeError) as raised:
                        self.registry.unregister(leaving)
                self.assertIs(raised.exception, failure)
                self.assertEqual(observed, [({staying.actor}, 1)])
                self.assertIs(self.registry.peers[leaving.token], peer)
                self.assertEqual(self.registry.actors[leaving.actor], leaving.token)
                self.assertTrue(peer.ready)
                self.assertEqual(self.presence_from_save_thread(),
                                 ({staying.actor, leaving.actor}, 2))
                self.registry.unregister(leaving)
                self.assertNotIn(leaving.token, self.registry.peers)
                self.assertEqual(self.presence_from_save_thread(), ({staying.actor}, 1))

    def test_team_leave_already_excludes_departing_peer_without_changing_ready(self):
        leaving = self.peer()
        self.registry.create(leaving)
        original = self.registry._leave
        observed = []

        def leave(*args, **kwargs):
            observed.append(self.callback_presence(leaving, True))
            return original(*args, **kwargs)

        with patch.object(self.registry, '_leave', side_effect=leave):
            self.registry.unregister(leaving)
        self.assertEqual(observed, [(set(), 0)])
        self.assertFalse(self.registry.rooms)
        self.assertEqual(self.presence_from_save_thread(), (set(), 0))

    def test_twenty_socket_native_attendance_does_not_clear_short_since_during_departure(self):
        leases = [self.peer() for _ in range(raid.MIN_SIDE_PLAYERS - 1)]
        leaving = self.peer(ready=False)
        leases.append(leaving)
        self.assertEqual(len(leases), 20)
        match = dict(day=self.day, site=self.site, pair=[1001, 1002])
        progress = {
            lease.actor: dict(family_id=1001, manor_combat={str(self.instance):
                              dict(pair=match['pair'], side=1)})
            for lease in leases
        }
        now = self.day + raid.FIGHT_START + raid.ELITE_SECONDS + 100
        started = now - 60
        actors, population = self.presence_from_save_thread()
        self.assertEqual((len(actors), population), (19, 20))
        self.assertEqual(raid.attendance(match, actors, progress), [19, 0])
        self.assertTrue(raid.observe_attendance(match, raid.attendance(match, actors, progress), started))
        previous = match['short_since'][:]
        self.assertEqual(previous, [started, started])

        member = dict(self.registry._peer(leaving, owner=True).member)
        self.registry.publish(leaving, member, scene='departure', ready=True)
        self.assertEqual(len(self.registry.scene_actors(self.map_id, self.instance, self.day)), 20)
        original = self.registry.interaction_invites.depart
        observed = []

        def depart(*args):
            actors, population = self.callback_presence(leaving, True)
            counts = raid.attendance(match, actors, progress)
            changed = raid.observe_attendance(match, counts, now)
            observed.append((len(actors), population, counts, changed, match['short_since'][:]))
            return original(*args)

        with patch.object(self.registry.interaction_invites, 'depart', side_effect=depart):
            self.registry.unregister(leaving)
        self.assertEqual(observed, [(19, 19, [19, 0], False, previous)])
        actors, population = self.presence_from_save_thread()
        self.assertEqual((len(actors), population), (19, 19))
        self.assertFalse(raid.observe_attendance(match, raid.attendance(match, actors, progress), now + 1))
        self.assertEqual(match['short_since'], previous)
        self.assertIsNone(raid.shortage_result(match, started + raid.SHORTAGE_SECONDS - 1))
        self.assertEqual(raid.shortage_result(match, started + raid.SHORTAGE_SECONDS),
                         (started + raid.SHORTAGE_SECONDS, 2))

    def test_departure_preserves_original_scope_readiness_and_socket_filters(self):
        leaving = self.peer()
        not_ready = self.peer(ready=False)
        other_opening = self.peer(instance_opened_at=self.day + 1)
        self.peer(map_id=self.map_id + 1)
        self.peer(instance=self.instance + 1)
        closed = self.peer()
        self.registry._peer(closed, owner=True).connection.close()
        self.assertEqual(self.presence_from_save_thread(), ({leaving.actor}, 3))
        original = self.registry.interaction_invites.depart
        observed = []

        def depart(*args):
            observed.append(self.callback_presence(leaving, True))
            return original(*args)

        with patch.object(self.registry.interaction_invites, 'depart', side_effect=depart):
            self.registry.unregister(leaving)
        self.assertEqual(observed, [(set(), 2)])
        self.assertEqual(self.presence_from_save_thread(), (set(), 2))
        self.assertFalse(self.registry._peer(not_ready, owner=True).ready)
        self.assertEqual(self.registry.scene_actors(self.map_id, self.instance, self.day + 1),
                         {other_opening.actor})


if __name__ == '__main__':
    unittest.main()
