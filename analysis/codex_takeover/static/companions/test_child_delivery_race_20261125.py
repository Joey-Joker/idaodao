import copy
import struct
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import child_protocol
import fashion_child_companion as child
import test_child_delivery as delivery
from test_offline_companion_progression import request, result


class PausedChildSocket:
    def __init__(self, connection):
        self.connection = connection
        self.pause = False
        self.started = Event()
        self.resume = Event()
        self.failure = None

    def sendall(self, data):
        if self.pause:
            self.started.set()
            if not self.resume.wait(10):
                raise TimeoutError('child socket write was not released')
        if self.failure is not None:
            raise self.failure
        self.connection.sendall(data)


class ChildDeliveryRaceTests(unittest.TestCase):
    def prepare(self, kind):
        fixture = delivery.ChildDeliveryTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        paused = PausedChildSocket(fixture.connection)
        fixture.c.connection = paused
        spawn, link = fixture.queue()
        if kind in ('link', 'move'):
            fixture.flush([spawn])
        if kind == 'move':
            fixture.flush([link])
            fixture.now += .5
            fixture.sample['position'] = (1800, 1000, 100, 0)
            packet, = fixture.d.poll()
        else:
            packet = spawn if kind == 'spawn' else link
        paused.pause = True
        return fixture, paused, packet, link

    def test_withdrawal_during_write_retires_actual_delivery(self):
        for kind in ('spawn', 'link', 'move'):
            for reselect in (False, True):
                with self.subTest(kind=kind, reselect=reselect):
                    fixture, paused, packet, link = self.prepare(kind)
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        sending = executor.submit(fixture.send, packet)
                        try:
                            self.assertTrue(paused.started.wait(5))
                            raw = request(child_protocol.PRACTICE_REQ, struct.pack('>i', 0), 200)
                            self.assertEqual(result(fixture.service.handle_request(
                                child_protocol.PRACTICE_REQ, raw), child_protocol.PRACTICE_RSP), 0)
                            fixture.d.poll()
                            if reselect:
                                raw = request(child_protocol.PRACTICE_REQ, struct.pack('>i', 1), 201)
                                self.assertEqual(result(fixture.service.handle_request(
                                    child_protocol.PRACTICE_REQ, raw), child_protocol.PRACTICE_RSP), 0)
                        finally:
                            paused.resume.set()
                        sending.result(timeout=5)
                    self.assertEqual(fixture.receive(), packet)
                    self.assertIsNone(fixture.m.child_companion)
                    self.assertIsNone(fixture.d.target)
                    expected = ['leave'] if kind == 'spawn' else ['leave', 'unlink']
                    self.assertEqual([p.kind for p in fixture.d.poll()], expected)
                    paused.pause = False
                    fixture.flush(fixture.d.poll())
                    self.assertEqual(fixture.d.poll(), [])
                    self.assertIsNone(fixture.d.sent)
                    self.assertIsNone(fixture.d.registered)
                    self.assertIsNone(fixture.m.child_companion)
                    fixture.send(link)
                    fixture.silence()

    def test_appearance_change_during_write_keeps_replacement(self):
        for kind in ('spawn', 'link', 'move'):
            with self.subTest(kind=kind):
                fixture, paused, packet, _ = self.prepare(kind)
                with ThreadPoolExecutor(max_workers=1) as executor:
                    sending = executor.submit(fixture.send, packet)
                    try:
                        self.assertTrue(paused.started.wait(5))
                        draft = copy.deepcopy(fixture.store.state)
                        draft.children['children'][0]['name'] = '新名字'
                        fixture.store._commit(draft)
                        fixture.d.poll()
                        replacement = fixture.d.target
                    finally:
                        paused.resume.set()
                    sending.result(timeout=5)
                self.assertEqual(fixture.receive(), packet)
                self.assertIs(fixture.d.target, replacement)
                self.assertIsNone(fixture.m.child_companion)
                self.assertEqual([p.kind for p in fixture.d.poll()], ['leave', 'spawn', 'link'])
                paused.pause = False
                fixture.flush(fixture.d.poll()[:1])
                fixture.flush(fixture.d.poll())
                self.assertEqual(fixture.m.child_companion.npc.name, '新名字')

    def test_rebinding_during_write_preserves_new_delivery(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                fixture, paused, packet, _ = self.prepare('spawn')
                if fail:
                    paused.failure = OSError('old connection closed')
                with ThreadPoolExecutor(max_workers=1) as executor:
                    sending = executor.submit(fixture.send, packet)
                    try:
                        self.assertTrue(paused.started.wait(5))
                        new_connection, new_receiver = fixture.sockets()
                        fixture.c.connection = new_connection
                        replacement = fixture.queue()
                    finally:
                        paused.resume.set()
                    if fail:
                        with self.assertRaises(OSError):
                            sending.result(timeout=5)
                    else:
                        sending.result(timeout=5)
                        self.assertEqual(fixture.receive(), packet)
                self.assertEqual(len(fixture.d.pending), len(replacement))
                for actual, expected in zip(fixture.d.pending, replacement):
                    self.assertIs(actual, expected)
                self.assertIs(fixture.d.binding[0], new_connection)
                self.assertIsNone(fixture.m.child_companion)
                fixture.receiver = new_receiver
                fixture.flush(replacement)
                self.assertIs(fixture.m.child_companion, replacement[-1].companion)
