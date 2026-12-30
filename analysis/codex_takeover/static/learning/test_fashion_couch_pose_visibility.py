"""享榻原自身姿态的发表、接收校验及下榻剩余时长。"""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import fashion_couch as couch
from fashion_self_pose_visibility import visible_pose
from fashion_youyu_effects import _view_buffs
from fashion_youyu_peers import _visible_add
from native_buff_protocol import build_buff_add, buff_add_with_remaining_lifetime
from test_fashion_youyu_peers import A, B, view


class CouchPoseVisibilityTests(unittest.TestCase):
    def row(self, buff, producer, *, lifetime=0, serial=37):
        statuses = ((54, 1),) if buff == 400263 else ((12, 1), (54, 1))
        packet = build_buff_add(A, buff, A, serial, lifetime, statuses=statuses,
                                run_forever=lifetime == 0)
        return dict(id=buff, source=A, serial=serial, until=100. + lifetime / 1000 if lifetime else float('inf'),
                    native=True, literal_book_anchor=couch.ROOT, literal_book_source=producer,
                    original_lifetime_literal=lifetime, literal_native_add=packet.hex())

    def project(self, *rows):
        return _view_buffs({'buffs': {str(A): {str(row['id']): row for row in rows}}}, A)

    def test_three_sit_producers_preserve_both_permanent_packets_and_owned_serials(self):
        for producer in couch.SIT:
            with self.subTest(producer=producer):
                rows = [self.row(400263, producer), self.row(400264, producer, serial=38)]
                projected = self.project(*rows)
                self.assertEqual([(p.id, p.source, p.serial, p.anchor, p.until) for p in projected],
                                 [(r['id'], A, r['serial'], couch.ROOT, float('inf')) for r in rows])
                self.assertEqual([p.packet for p in projected],
                                 [bytes.fromhex(r['literal_native_add']) for r in rows])
                self.assertEqual(view(A, buffs=projected).buffs, projected)
                self.assertEqual([_visible_add(p, 900.) for p in projected],
                                 [p.packet for p in projected])

    def test_only_authored_self_sources_and_producers_are_projected(self):
        for buff, producer in ((400263, couch.SIT[0]), (400264, couch.SIT[1]),
                               (400266, couch.STAND)):
            original = self.row(buff, producer, lifetime=13500 if buff == 400266 else 0)
            variants = [dict(source=B), dict(literal_book_anchor=couch.ROOT + 1),
                        dict(literal_book_source=couch.ROOT), dict(literal_book_source=couch.DANCE),
                        dict(literal_book_source=couch.STAND if buff != 400266 else couch.SIT[0]),
                        dict(native=False)]
            for change in variants:
                with self.subTest(buff=buff, change=change):
                    self.assertIsNone(self.project(dict(original, **change))[0].packet)
        for buff in (400260, 400261, couch.READY, couch.DANCER_BUFF):
            self.assertIsNone(visible_pose(buff, couch.ROOT))

    def test_projection_rejects_wrong_original_lifetime_status_or_serial_wire(self):
        for buff, producer, lifetime in ((400263, couch.SIT[0], 1),
                                         (400264, couch.SIT[2], 13300),
                                         (400266, couch.STAND, 0),
                                         (400266, couch.STAND, 5000)):
            with self.subTest(buff=buff, lifetime=lifetime):
                with self.assertRaisesRegex(ValueError, 'pose lifetime'):
                    self.project(self.row(buff, producer, lifetime=lifetime))
        for change in (dict(serial=38),
                       dict(literal_native_add=build_buff_add(A, 400264, A, 37, 0,
                                                             statuses=((54, 1),), run_forever=True).hex())):
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, 'native Buff wire'):
                    self.project(dict(self.row(400264, couch.SIT[0]), **change))

    def test_stand_keeps_each_original_body_lifetime_and_late_remaining_time(self):
        for lifetime in (13500, 13300, 10130):
            with self.subTest(lifetime=lifetime):
                row = self.row(400266, couch.STAND, lifetime=lifetime)
                pose, = self.project(row)
                self.assertEqual(pose.until, 100. + lifetime / 1000)
                self.assertEqual(pose.packet, bytes.fromhex(row['literal_native_add']))
                self.assertEqual(view(A, buffs=(pose,)).buffs, (pose,))
                self.assertEqual(_visible_add(pose, 102.),
                                 buff_add_with_remaining_lifetime(pose.packet, lifetime - 2000))
                self.assertEqual(_visible_add(pose, 99.), pose.packet)

    def test_receiver_rejects_forged_finite_or_permanent_pose_duration(self):
        seat, = self.project(self.row(400264, couch.SIT[0]))
        stand, = self.project(self.row(400266, couch.STAND, lifetime=10130))
        for pose in (replace(seat, until=110.), replace(stand, until=float('inf')),
                     replace(stand, packet=build_buff_add(A, 400266, A, stand.serial, 5000,
                                                          statuses=((12, 1), (54, 1))))):
            with self.subTest(buff=pose.id, until=pose.until):
                with self.assertRaisesRegex(ValueError, '姿态时长'):
                    view(A, buffs=(pose,))


if __name__ == '__main__':
    unittest.main()
