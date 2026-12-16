"""享榻在请求、轮询、主动清理和断线挂点撤销全部公共注册。"""
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.learning import test_fashion_couch_public_visibility as visibility
import fashion_couch as couch
from native_buff_protocol import build_buff_remove
from npc_protocol import build_npc_leave


class CouchRetirementTests(unittest.TestCase):
    def setUp(self):
        self.fixture = visibility.CouchPublicVisibilityTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def couch_show(self):
        f = self.fixture
        a, b, _, _, bed, group, _ = f.couch_connections()
        f.pump(b)
        _, pending, _, _ = f.sit(a, bed)
        f.pump(a, pending)
        f.pump(b)
        f.now += 10
        f.sample(a)
        f.sample(b, x=10010)
        f.pump(a)
        f.pump(b)
        self.assertEqual(a.c.handle_request(0x172, f.request_action(a, couch.DANCE, flow=3)), [])
        f.answer_height(a, a.c.fashion_summons.pending['ticket'])
        f.pump(a)
        f.pump(b)
        actors, _ = group['couch']['show']
        registry, lease = f.registry, a.c.team.lease
        self.assertIs(registry.couch_views.groups[bed][1], group)
        self.assertIn(bed, registry.couch_views.placements)
        self.assertIn(bed, registry.couch_views.actions)
        for actor in actors:
            binding = registry.couch_dancers.groups[actor]
            self.assertIs(binding[0], lease)
            self.assertIs(binding[1]['dancer']['parent'], group)
        cleanup = {build_npc_leave(actor) for actor in (bed, *actors)}
        cleanup.update(group['birth_removals'])
        cleanup.add(build_buff_remove(actors[1], couch.DANCER_BUFF, 1))
        cleanup.update(build_buff_remove(entry.actor, buff, serial)
                       for entry, buff, serial in group['owned_buffs']
                       if entry.state['buffs'][str(entry.actor)].get(str(buff), {}).get('serial') == serial)
        return a, group, cleanup

    def assert_retracted(self, a, group):
        registry, lease = self.fixture.registry, a.c.team.lease
        bed, = group['actors']
        self.assertNotIn(bed, registry.couch_views.groups)
        self.assertNotIn(bed, registry.couch_views.placements)
        self.assertNotIn(bed, registry.couch_views.actions)
        for delivery in (registry.couch_views, registry.couch_dancers):
            self.assertFalse(any(owner is lease for owner, _, _ in delivery.groups.values()))
            self.assertNotIn(lease.token, delivery.views)

    def changed_scope(self, a, group):
        manager = a.c.fashion_summons
        self.assertEqual(manager._scope(), group['scope'])
        # 直接改变真实scope，避免transfer_scene提前clear而绕过待验证分支。
        a.c.npcs.scene += ':couch-retirement'
        self.assertNotEqual(manager._scope(), group['scope'])
        self.assertIs(manager.groups[couch.ROOT], group)
        return manager

    def test_request_scope_change_retracts_bed_and_show_without_old_cleanup(self):
        a, group, cleanup = self.couch_show()
        manager = self.changed_scope(a, group)
        request = self.fixture.request_action(a, couch.STAND, flow=4)
        replies = manager.handle(0x172, request)
        self.assertTrue(replies, '旧卧榻撤销后当前场景的下榻请求应被正常拒绝')
        self.assertNotIn(couch.ROOT, manager.groups)
        self.assertNotIn('show', group['couch'])
        self.assert_retracted(a, group)
        self.assertTrue(cleanup.isdisjoint(bytes(packet) for packet in replies))
        delivered = self.fixture.pump(a, replies)
        self.assertTrue(cleanup.isdisjoint(delivered), '旧场本人的撤姿态、出生清理和离场不能送入新场')

    def test_poll_scope_change_retracts_bed_and_show_without_old_cleanup(self):
        a, group, cleanup = self.couch_show()
        manager = self.changed_scope(a, group)
        replies = manager.poll()
        self.assertNotIn(couch.ROOT, manager.groups)
        self.assertNotIn('show', group['couch'])
        self.assert_retracted(a, group)
        self.assertTrue(cleanup.isdisjoint(bytes(packet) for packet in replies))
        delivered = self.fixture.pump(a, replies)
        self.assertTrue(cleanup.isdisjoint(delivered), '旧场本人的撤姿态、出生清理和离场不能送入新场')

    def test_clear_retracts_all_owned_couch_public_records(self):
        a, group, cleanup = self.couch_show()
        replies = a.c.fashion_summons.clear()
        self.assertNotIn(couch.ROOT, a.c.fashion_summons.groups)
        self.assertNotIn('show', group['couch'])
        self.assert_retracted(a, group)
        self.assertTrue(cleanup.issubset(bytes(packet) for packet in replies))
        self.assertTrue(cleanup.isdisjoint(a.c.fashion_summons.clear()))

    def test_unregister_retracts_all_owned_couch_public_records(self):
        a, group, _ = self.couch_show()
        registry, lease = self.fixture.registry, a.c.team.lease
        registry.unregister(lease)
        self.assert_retracted(a, group)
        self.assertNotIn(lease.token, registry.peers)
        self.assertNotIn(lease.actor, registry.actors)


if __name__ == '__main__':
    unittest.main()
