"""公孙嬉戏原观察者codec与真实socket队列；仅写系统临时角色档。"""
import copy
from pathlib import Path
import socket
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static import test_mall_pet_passive_followup_20261125 as fixture
from static.dungeons.test_raid_team import member
from static.identity.test_native_identity_contracts import ACTOR
from native_raid_team import Registry, RaidTeam, MAX_OUTBOX


def notices(packets):
    return [p for p in packets if p[4:8] == bytes.fromhex('000048dd') and p[12] == 6]


class PetShowObservers(unittest.TestCase):
    def setUp(self):
        self.f = fixture.PetPassiveFollowup(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.registry = Registry()
        c = self.f.f.c
        c.role['actor_id'] = ACTOR
        c.connection = self.connection()
        self.owner_member = member(ACTOR, map_id=10011, x=0, y=0, layer=0)
        c.team_member = lambda: copy.deepcopy(self.owner_member)
        c.team = RaidTeam(self.registry, c, lambda *a, **k: None)
        self.owner = c.team.lease
        self.rid, _ = self.f.adopt(30101331)
        self.assertEqual(self.f.error(self.f.send(0x48db, self.f.status(self.rid, 2, True))), 0)

    def connection(self):
        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        return left

    def observer(self, number=1, *, scene=None, ready=True, **changes):
        row = copy.deepcopy(self.owner_member)
        row.update(actor=ACTOR+number, name='观察者'+str(number), x=100)
        row.update(changes)
        return self.registry.register(row['actor'], str(number), self.connection(), row,
                                      scene=scene or self.f.f.c.npcs.scene, ready=ready)

    def raw(self):
        return self.f.packet(0x48db, struct.pack('>BiQiii4i', 4, 1, self.rid, 0, 90002, 1, 100, 0, 7, 0))

    def test_nearby_unteamed_observer_receives_original_notice_once(self):
        peer = self.observer()
        others = [self.observer(2, map_id=10012), self.observer(3, instance=9),
                  self.observer(4, layer=1), self.observer(5, scene='other-scene'),
                  self.observer(6, x=5001), self.observer(7, ready=False),
                  self.observer(8, instance_opened_at=1000)]
        raw = self.raw()
        self.assertEqual(self.f.error(self.f.send(0x48db, raw)), 0)
        packets = notices(self.registry.poll(peer))
        self.assertEqual(len(packets), 1)
        body = packets[0][13:]
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x39a1290), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT, 8), ACTOR)
        self.assertEqual(cpu.read(OUTPUT+8, 4), 1)
        self.assertEqual(cpu.read(OUTPUT+12, 4), 30101331)
        name = self.f.row(self.rid)['name'].encode()+b'\0'
        self.assertEqual(cpu.bytes(OUTPUT+0x32c, len(name)), name)
        self.assertEqual(cpu.read(OUTPUT+0x1c2c, 4), 90002)
        self.assertEqual(cpu.read(OUTPUT+0x1c30, 4), 1)
        self.assertEqual(tuple(cpu.read(OUTPUT+0x1c34+i*4, 4) for i in range(4)), (100, 0, 7, 0))
        self.assertFalse(notices(self.registry.poll(self.owner)))
        for other in others:
            self.assertFalse(notices(self.registry.poll(other)))
        self.assertFalse(notices(self.registry.poll(peer)))
        disk = self.f.f.path.read_bytes()
        self.f.send(0x48db, raw)
        self.assertEqual(self.f.f.path.read_bytes(), disk)
        self.assertFalse(notices(self.registry.poll(peer)))
        self.f.reload()
        self.f.send(0x48db, raw)
        self.assertFalse(notices(self.registry.poll(peer)))

    def test_save_failure_does_not_broadcast_and_retry_delivers_once(self):
        peer = self.observer()
        raw = self.raw()
        self.f.unchanged_on_disk_failure(0x48db, raw)
        self.assertFalse(notices(self.registry.poll(peer)))
        self.assertEqual(self.f.error(self.f.send(0x48db, raw)), 0)
        self.assertEqual(len(notices(self.registry.poll(peer))), 1)

    def test_full_observer_queue_rejects_before_pet_cost_or_cooldown(self):
        peer = self.observer()
        queued = self.registry.peers[peer.token].outbox
        queued.extend([b'occupied'] * MAX_OUTBOX)
        before = copy.deepcopy(self.f.f.store.state)
        disk = self.f.f.path.read_bytes()
        raw = self.raw()
        self.assertNotEqual(self.f.error(self.f.send(0x48db, raw)), 0)
        self.assertEqual(self.f.f.store.state, before)
        self.assertEqual(self.f.f.path.read_bytes(), disk)
        self.assertEqual(len(queued), MAX_OUTBOX)
        self.registry.poll(peer)
        self.assertEqual(self.f.error(self.f.send(0x48db, raw)), 0)
        self.assertEqual(len(notices(self.registry.poll(peer))), 1)

    def test_queued_notice_is_discarded_after_scope_or_visibility_changes(self):
        peer = self.observer()
        source = self.registry.peers[self.owner.token]
        target = self.registry.peers[peer.token]
        for kind in ('receiver_map', 'receiver_instance', 'receiver_layer', 'receiver_scene',
                     'receiver_unready', 'receiver_far', 'source_map', 'source_unready', 'source_disconnect'):
            with self.subTest(kind=kind):
                source.member = copy.deepcopy(self.owner_member)
                source.scene = self.f.f.c.npcs.scene
                source.ready = True
                target.member = dict(copy.deepcopy(self.owner_member), actor=peer.actor, x=100)
                target.scene = source.scene
                target.ready = True
                self.f.f.clock.now += 20
                self.assertEqual(self.f.error(self.f.send(0x48db, self.raw())), 0)
                self.assertEqual(len(target.outbox), 1)
                if kind == 'receiver_map': target.member['map_id'] += 1
                elif kind == 'receiver_instance': target.member['instance'] = 1
                elif kind == 'receiver_layer': target.member['layer'] = 1
                elif kind == 'receiver_scene': target.scene = 'new-scene'
                elif kind == 'receiver_unready': target.ready = False
                elif kind == 'receiver_far': target.member['x'] = 5001
                elif kind == 'source_map': source.member['map_id'] += 1
                elif kind == 'source_unready': source.ready = False
                elif kind == 'source_disconnect': source.connection.close()
                self.assertFalse(notices(self.registry.poll(peer)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
