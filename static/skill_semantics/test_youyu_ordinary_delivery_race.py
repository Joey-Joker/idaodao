"""真实双 socket 验证普通执行期间旧有鱼动作的延期与提交反馈保留。"""
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import test_fashion_youyu_delivery as fixture
from static.skill_semantics.test_youyu_ordinary_execution_gate import cleanup_fixture, held_gameplay


class YouyuOrdinaryDeliveryRaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.YouyuDeliveryTests.setUpClass()

    def setUp(self):
        self.case = fixture.YouyuDeliveryTests()
        self.addCleanup(cleanup_fixture, self.case)
        self.case.setUp()
        self.f = self.case.f
        self.a, self.b = self.f.a, self.f.b
        self.manager = self.f.casts.transactions

    def hold_source(self, *, cancel):
        def run(callback):
            def work():
                if cancel:
                    self.a.e.cancel('other_accepted_cast')
                return callback()
            return self.a.tx.run_gameplay(work)

        return held_gameplay(self.a, run, self.manager)

    def attempt_without_packet(self, packet):
        self.assertTrue(self.b.call(lambda: self.b.tx.send_owned_response(self.b.server, packet)))
        self.case.no_packet(self.b)

    def queued_default(self):
        source, target = self.case.committed()
        self.case.send(self.a, source.packets)
        self.case.send(self.b, target.packets)
        default = self.case.default()
        packets = self.b.call(self.b.tx.delivery_replies)
        self.assertEqual([bytes(packet) for packet in packets], [default])
        self.assertEqual(packets[0].ticket.kind, 'default')
        return packets[0]

    def queued_start_and_committed_feedback(self):
        source, target = self.case.committed()
        self.case.send(self.a, source.packets)
        start = target.packets[-1]
        self.assertEqual(start.ticket.kind, 'root')
        self.assertEqual(bytes(start), start.ticket.publication.ack)
        self.assertEqual(start.ticket.index, len(target.packets) - 1)
        feedback = target.packets[:-1]
        self.assertTrue({0x161, 0xda3} <= {int.from_bytes(packet[4:8], 'big') for packet in feedback})
        return start, feedback

    def assert_default_retained(self, packet):
        publication = packet.ticket.publication
        with self.manager.registry.lock:
            self.assertTrue(publication.active)
            self.assertIs(publication.phase[self.b.lease.token], packet)
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [packet])

    def assert_start_retained(self, packet):
        publication = packet.ticket.publication
        with self.manager.registry.lock:
            self.assertTrue(publication.active)
            self.assertEqual(publication.sent[self.b.lease.token], packet.ticket.index)
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [packet])

    def test_cancelled_default_cannot_escape_while_source_callback_is_running(self):
        packet = self.queued_default()
        with self.hold_source(cancel=True):
            self.attempt_without_packet(packet)
            self.assert_default_retained(packet)
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertFalse(packet.ticket.publication.active)
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [])
        self.attempt_without_packet(packet)

    def test_cancelled_start_waits_while_committed_buff_and_speed_feedback_reach_socket(self):
        packet, feedback = self.queued_start_and_committed_feedback()
        with self.hold_source(cancel=True):
            self.case.send(self.b, feedback)
            self.attempt_without_packet(packet)
            self.assert_start_retained(packet)
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertFalse(packet.ticket.publication.active)
        self.attempt_without_packet(packet)
        self.assertEqual(packet.ticket.publication.sent[self.b.lease.token], packet.ticket.index + 1)
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [])
        self.attempt_without_packet(packet)

    def test_unchanged_default_is_delivered_once_after_source_callback_finishes(self):
        packet = self.queued_default()
        with self.hold_source(cancel=False):
            self.attempt_without_packet(packet)
            self.assert_default_retained(packet)
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assert_default_retained(packet)
        self.case.send(self.b, [packet])
        self.assertFalse(packet.ticket.publication.phase[self.b.lease.token])
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [])
        self.attempt_without_packet(packet)

    def test_unchanged_start_is_delivered_once_after_source_callback_finishes(self):
        packet, feedback = self.queued_start_and_committed_feedback()
        with self.hold_source(cancel=False):
            self.case.send(self.b, feedback)
            self.attempt_without_packet(packet)
            self.assert_start_retained(packet)
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assert_start_retained(packet)
        self.case.send(self.b, [packet])
        self.assertEqual(packet.ticket.publication.sent[self.b.lease.token], packet.ticket.index + 1)
        self.assertEqual(self.b.call(self.b.tx.delivery_replies), [])
        self.attempt_without_packet(packet)


if __name__ == '__main__':
    unittest.main()
