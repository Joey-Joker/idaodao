"""真实Peers/socket验证抱情缺样与排队移动的发送门禁。"""
from dataclasses import replace
from pathlib import Path
import select
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.learning import test_fashion_youyu_peers as peer_fixture
import fashion_carry as carry
from fashion_youyu_peers import Buff, Peers
from native_buff_protocol import build_buff_add
from native_raid_actor_protocol import build_move
from native_raid_team import Registry


class CarryAirSamplingTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.peers = Peers(self.registry)
        self.viewer = peer_fixture.Owner(self.peers, peer_fixture.A)
        self.addCleanup(self.viewer.close)
        self.carrier = peer_fixture.Owner(self.peers, peer_fixture.B)
        self.addCleanup(self.carrier.close)
        self.source = peer_fixture.Owner(self.peers, peer_fixture.B + 1)
        self.addCleanup(self.source.close)
        self.viewer.flush()
        for owner, other, bid in ((self.carrier, self.source, 300014),
                                  (self.source, self.carrier, 300015)):
            row = Buff(bid, other.actor, 9, carry.ROOT, float('inf'),
                       build_buff_add(owner.actor, bid, other.actor, 9, 0,
                                      statuses=carry.STATUSES, run_forever=True),
                       (other.lease.token, other.current.scope))
            owner.publish(replace(owner.current, buffs=(row,), native_air=False))
        self.viewer.flush()
        self.key = self.carrier.current.key(self.carrier.lease)
        shown = self.viewer.call(lambda: self.peers.shown_buffs[self.viewer.lease.token][self.key])
        self.assertEqual(shown[300014], self.carrier.current.buffs[0])

    def publish_move(self, position, *, native_air, motion=None):
        self.carrier.publish(replace(self.carrier.current, position=position, physical=position,
                                     native_air=native_air, on_foot_air_movement=motion))

    def move_frames(self):
        return [frame for frame in self.viewer.frames()
                if frame.kind == 'move' and frame.subject is self.carrier.lease]

    def sent_moves(self):
        return [frame for frame in self.viewer.flush()
                if frame.kind == 'move' and frame.subject is self.carrier.lease]

    def delivered_pose(self):
        return self.viewer.call(lambda: self.peers.shown[self.viewer.lease.token][self.key][1])

    def assert_rejected(self, frame):
        before = self.delivered_pose()
        self.assertFalse(self.viewer.send(frame))
        self.assertEqual(self.delivered_pose(), before)
        self.assertEqual(select.select([self.viewer.client], [], [], 0)[0], [])

    def test_carrier_unknown_air_does_not_send_from_ground_history(self):
        before = self.delivered_pose()
        self.assertEqual(before[3], 0)
        self.publish_move((1050, 2000, 150, 0), native_air=None)
        self.assertEqual(self.sent_moves(), [])
        self.assertEqual(self.delivered_pose(), before)

    def test_carrier_unknown_air_does_not_send_from_air_history(self):
        self.publish_move((1050, 2000, 150, 0), native_air=True,
                          motion=(1, (4, 500, 100, 0, 1000)))
        rising, = self.sent_moves()
        self.assertEqual(rising.move_mode, 4)
        before = self.delivered_pose()
        self.assertEqual(before[3], 4)
        self.publish_move((1100, 2000, 200, 0), native_air=None)
        self.assertEqual(self.sent_moves(), [])
        self.assertEqual(self.delivered_pose(), before)

    def test_queued_ground_frame_is_rejected_when_air_becomes_unknown_at_same_pose(self):
        self.publish_move((1050, 2000, 150, 0), native_air=False)
        delayed, = self.move_frames()
        self.assertEqual(delayed.move_mode, 0)
        self.carrier.publish(replace(self.carrier.current, native_air=None))
        self.assertEqual(self.carrier.current.pose(), delayed.pose)
        self.assert_rejected(delayed)
        self.assertEqual(self.sent_moves(), [])

    def test_queued_air_frame_is_rejected_when_source_is_not_ready(self):
        self.publish_move((1050, 2000, 150, 0), native_air=True,
                          motion=(1, (4, 500, 100, 0, 1000)))
        delayed, = self.move_frames()
        self.assertEqual(delayed.move_mode, 4)
        self.source.publish(self.source.current, ready=False)
        self.assertFalse(self.peers.source_active(self.carrier.current.buffs[0].source_binding))
        self.assert_rejected(delayed)

    def test_queued_air_frame_is_rejected_when_source_dies_before_pose_cleanup(self):
        self.publish_move((1050, 2000, 150, 0), native_air=True,
                          motion=(1, (4, 500, 100, 0, 1000)))
        delayed, = self.move_frames()
        self.assertEqual(delayed.move_mode, 4)
        self.source.publish(replace(self.source.current, powers=((0, (0, 100)), (1, (100, 100)))))
        # 对应真实owner发布死亡标记，保留尚待清理的carrier姿态。
        self.source.call(lambda: self.peers.dead_participants.add(self.source.lease.token))
        self.assertTrue(self.peers.source_active(self.carrier.current.buffs[0].source_binding))
        self.assert_rejected(delayed)

    def test_noncarrier_unknown_air_keeps_ordinary_ground_movement(self):
        self.carrier.publish(replace(self.carrier.current, buffs=(), native_air=None))
        self.viewer.flush()
        previous = self.carrier.current.position
        position = (1050, 2000, 150, 0)
        self.publish_move(position, native_air=None)
        frame, = self.sent_moves()
        self.assertEqual(frame.move_mode, 0)
        self.assertEqual(frame.packet, build_move(self.carrier.actor, (previous, position),
                                                 self.carrier.current.direction,
                                                 speed=self.carrier.current.speed))
        self.assertEqual(self.delivered_pose(), (*self.carrier.current.pose(), 0))


if __name__ == '__main__':
    unittest.main()
