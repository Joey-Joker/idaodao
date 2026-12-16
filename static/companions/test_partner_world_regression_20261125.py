import struct
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import test_partner_delivery as delivery
from test_offline_companion_progression import request, result
import partner_protocol


class PausedSocket:
    def __init__(self, connection):
        self.connection = connection
        self.started = Event()
        self.resume = Event()
        self.pause = True
        self.failure = None

    def sendall(self, data):
        if self.pause:
            self.started.set()
            if not self.resume.wait(10):
                raise TimeoutError('temporary socket write was not released')
        if self.failure is not None:
            raise self.failure
        self.connection.sendall(data)


class PartnerWorldRegressionTests(unittest.TestCase):
    def setUp(self):
        self.f = delivery.PartnerDeliveryTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def send_while_changing_selection(self, change):
        f = self.f
        paused = PausedSocket(f.connection)
        f.c.connection = paused
        spawn, = f.summons.poll()
        with ThreadPoolExecutor(max_workers=2) as executor:
            sending = executor.submit(f.send, spawn)
            try:
                self.assertTrue(paused.started.wait(5))
                changing = executor.submit(change)
                self.assertTrue(changing.result(timeout=5))
            finally:
                paused.resume.set()
            sending.result(timeout=5)
        self.assertEqual(f.receive(), spawn)
        return spawn

    def test_withdrawal_during_spawn_write_does_not_restore_revoked_npc_rid(self):
        f = self.f
        self.send_while_changing_selection(lambda: f.service.set_infight(0))
        self.assertEqual(f.store.state.partners['infight'], 0)
        self.assertEqual(f.service.npc_rids, {})
        self.assertIsNone(f.summons.combat_entity())
        self.assertEqual(f.events, [])
        saved = f.store.path.read_bytes()
        leave, = f.summons.poll()
        self.assertEqual(leave.kind, 'leave')
        f.send(leave)
        self.assertEqual(f.receive(), leave)
        listed, = f.summons.poll()
        f.send(listed)
        self.assertEqual(f.receive(), f.service.initial())
        self.assertEqual(f.summons.poll(), [])
        self.assertEqual(f.store.path.read_bytes(), saved)

    def test_reselection_requests_during_write_retire_the_old_deployment(self):
        f = self.f

        def reselect():
            for sequence, partner_id in ((201, 0), (202, 1)):
                packets = f.service.handle_request(partner_protocol.INFIGHT_REQ,
                    request(partner_protocol.INFIGHT_REQ, struct.pack('>i', partner_id), sequence))
                self.assertEqual(result(packets, partner_protocol.INFIGHT_RSP), 0)
            return True

        old = self.send_while_changing_selection(reselect)
        self.assertEqual(f.store.state.partners['infight'], 1)
        self.assertEqual(f.service.npc_rids, {})
        self.assertIsNone(f.summons.combat_entity())
        self.assertEqual(f.events, [])
        saved = f.store.path.read_bytes()
        leave, spawn = f.summons.poll()
        self.assertIs(leave.entity, old.entity)
        self.assertNotEqual(spawn.entity['actor'], old.entity['actor'])
        f.send(spawn)
        f.silence()
        f.send(leave)
        self.assertEqual(f.receive(), leave)
        f.send(spawn)
        self.assertEqual(f.receive(), spawn)
        listed, = f.summons.poll()
        f.send(listed)
        self.assertEqual(f.receive(), f.service.initial())
        self.assertEqual(f.service.npc_rids, {1: spawn.entity['actor']})
        self.assertEqual(f.store.path.read_bytes(), saved)

    def test_poll_during_spawn_or_move_write_retires_old_entity(self):
        for kind in ('spawn', 'move'):
            for reselect in (False, True):
                with self.subTest(kind=kind, reselect=reselect):
                    f = delivery.PartnerDeliveryTests()
                    self.addCleanup(f.doCleanups)
                    f.setUp()
                    paused = PausedSocket(f.connection)
                    f.c.connection = paused
                    if kind == 'move':
                        paused.pause = False
                        f.spawn()
                        paused.pause = True
                        f.now += 1
                        f.sample['position'] = (1800, 1000, 100, 0)
                    packet, = f.summons.poll()
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        sending = executor.submit(f.send, packet)
                        try:
                            self.assertTrue(paused.started.wait(5))
                            f.service.set_infight(0)
                            f.summons.poll()
                            if reselect:
                                f.service.set_infight(1)
                                f.summons.poll()
                            replacement = f.summons.entity
                        finally:
                            paused.resume.set()
                        sending.result(timeout=5)
                    self.assertEqual(f.receive(), packet)
                    self.assertIs(f.summons.entity, replacement)
                    self.assertEqual(f.service.npc_rids, {})
                    pending = f.summons.poll()
                    self.assertEqual([p.kind for p in pending],
                                     ['leave', 'spawn'] if reselect else ['leave'])
                    self.assertIs(pending[0].entity, packet.entity)
                    paused.pause = False
                    for queued in pending:
                        f.send(queued)
                        self.assertEqual(f.receive(), queued)
                    listed, = f.summons.poll()
                    f.send(listed)
                    self.assertEqual(f.receive(), f.service.initial())
                    self.assertEqual(f.service.npc_rids,
                                     {1: replacement['actor']} if reselect else {})

    def test_rebinding_during_write_preserves_new_entity_and_queue(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                f = delivery.PartnerDeliveryTests()
                self.addCleanup(f.doCleanups)
                f.setUp()
                paused = PausedSocket(f.connection)
                f.c.connection = paused
                packet, = f.summons.poll()
                if fail:
                    paused.failure = OSError('old partner connection closed')
                with ThreadPoolExecutor(max_workers=1) as executor:
                    sending = executor.submit(f.send, packet)
                    try:
                        self.assertTrue(paused.started.wait(5))
                        new_connection, new_receiver = f.sockets()
                        f.c.connection = new_connection
                        replacement, = f.summons.poll()
                    finally:
                        paused.resume.set()
                    if fail:
                        with self.assertRaises(OSError):
                            sending.result(timeout=5)
                    else:
                        sending.result(timeout=5)
                        self.assertEqual(f.receive(), packet)
                self.assertIs(f.summons.entity, replacement.entity)
                self.assertEqual(len(f.summons.pending), 1)
                self.assertIs(f.summons.pending[0], replacement)
                self.assertEqual(f.service.npc_rids, {})
                f.receiver = new_receiver
                f.send(replacement)
                self.assertEqual(f.receive(), replacement)
                self.assertEqual(f.service.npc_rids, {1: replacement.entity['actor']})

    def test_position_resampled_during_spawn_write_follows_actual_delivery(self):
        f = self.f
        paused = PausedSocket(f.connection)
        f.c.connection = paused
        packet, = f.summons.poll()
        with ThreadPoolExecutor(max_workers=1) as executor:
            sending = executor.submit(f.send, packet)
            try:
                self.assertTrue(paused.started.wait(5))
                f.sample['position'] = (2100, 1000, 100, 0)
                replacement, = f.summons.poll()
                self.assertIsNot(replacement, packet)
            finally:
                paused.resume.set()
            sending.result(timeout=5)
        self.assertEqual(f.receive(), packet)
        self.assertEqual(f.summons.entity['position'], packet.position)
        self.assertEqual([p.kind for p in f.summons.pending], ['list'])
        paused.pause = False
        listed, = f.summons.poll()
        f.send(listed)
        self.assertEqual(f.receive(), f.service.initial())
        f.now += .5
        move, = f.summons.poll()
        self.assertEqual(move.kind, 'move')
        f.send(move)
        self.assertEqual(f.receive(), move)
        self.assertEqual(f.summons.entity['position'], f.sample['position'])


if __name__ == '__main__':
    unittest.main()
