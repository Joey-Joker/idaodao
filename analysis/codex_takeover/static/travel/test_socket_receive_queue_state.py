import unittest
from socket_receive_state import SocketStateError
from socket_receive_queue_state import read_socket_queue_state, PATCH_GUARDS, MAX_READS
from test_socket_receive_state import Memory


class QueueMemory(Memory):
    def __init__(self):
        super().__init__()
        self.zero(self.net, 0x400)
        for va, code in PATCH_GUARDS.items():
            for index, value in enumerate(bytes.fromhex(code)):
                self.data[self.at(va) + index] = value
        for si, s in enumerate(self.sockets):
            for qi, offset in enumerate((0x10, 0x18, 0x20, 0x28)):
                p = 0x60000000 + si * 0x10000 + qi * 0x100
                self.put(s + offset, '<Q', p)
                self.zero(p, 56)

    def zero(self, p, count):
        for i in range(count):
            self.data.setdefault(p + i, 0)

    def driver(self, *, pending=0, head=0, map_size=2):
        s, d, r = self.sockets[0], 0x61000000, 0x62000000
        self.zero(d, 0x80)
        self.put(s + 0x38, '<Q', d)
        self.put(d, '<Q', self.at(0x5828080))
        self.put(d + 0x40, '<Q', self.at(0x5828100))
        self.put(d + 0x48, '<Q', r)
        self.put(d + 0x58, '<QQQQ', 0x63000000, map_size, head, pending)
        self.put(r, '<i', 55)
        self.put(r + 0x200004, '<Ii', 0, -1)
        self.zero(r + 0x200020, 0x28)
        return d, r

    def worker(self):
        t = 0x64000000
        self.zero(t, 0x28)
        self.put(self.sockets[0] + 0x48, '<Q', t)
        self.put(t + 8, '<i', 1)
        self.put(t + 0x10, '<Q', 101)
        self.put(t + 0x18, '<I', 555)
        self.put(t + 0x20, '<Q', self.sockets[0])
        return t

    def run(self, **kwargs):
        return read_socket_queue_state(self.rd, self.base, **kwargs)


class TestQueueState(unittest.TestCase):
    def test_empty_counts_and_no_process_dependencies(self):
        m = QueueMemory()
        r = m.run()
        self.assertEqual(r['main']['queues']['0x10']['count'], 0)
        self.assertFalse(r['second']['driver']['present'])
        self.assertLess(len(m.calls), MAX_READS)
        self.assertLessEqual(max(n for _, n in m.calls), 32)

    def test_patch_and_socket_guard_fail(self):
        m = QueueMemory()
        m.data[m.at(0x38E7CFA)] = 0
        with self.assertRaisesRegex(SocketStateError, 'repair guard'):
            m.run()
        m = QueueMemory()
        m.put(m.sockets[1] + 8, '<Q', 0)
        with self.assertRaisesRegex(SocketStateError, 'vtable mismatch'):
            m.run()

    def test_queue_headers_only_bounded8(self):
        m = QueueMemory()
        q = 0x60000000
        begin = 0x65000000
        m.put(q, '<QQQ', begin, begin + 9 * 32, begin + 9 * 32)
        for i in range(9):
            entry, packet = begin + 32 * i, 0x66000000 + 0x100 * i
            m.put(entry + 4, '<i', 2335)
            m.put(entry + 8, '<Q', packet)
            m.put(packet, '>II', 2335, 0x3FD)
        r = m.run()['main']['queues']['0x10']
        self.assertEqual(r['count'], 9)
        self.assertEqual(len(r['entries']), 8)
        self.assertEqual(r['entries'][0]['opcode'], '0x3fd')
        self.assertNotIn((begin + 8 * 32 + 4, 4), m.calls)
        self.assertNotIn((0x66000000, 2335), m.calls)

    def test_invalid_queue_range_not_walked(self):
        m = QueueMemory()
        m.put(0x60000000, '<QQQ', 0x65000000, 0x64000000, 0x66000000)
        r = m.run()['main']['queues']['0x10']
        self.assertFalse(r['complete'])
        self.assertIn('queue range', r['error'])

    def test_raw_partial_and_callback_chain_identity(self):
        m = QueueMemory()
        d, raw = m.driver()
        m.put(raw + 0x200004, '<Ii', 2012, 2339)
        m.put(raw + 0x200030, '<QQQ', 0x67000000, 0x67000008, 0x67000008)
        m.put(0x67000000, '<Q', d + 0x40)
        r = m.run(expected_raw=raw)['main']['driver']
        self.assertTrue(r['raw']['partial_range_valid'])
        self.assertEqual(r['raw']['accumulated_frame_bytes'], 2012)
        self.assertTrue(r['raw']['callback_vector']['contains_driver'])
        self.assertEqual(r['raw']['socket_fd'], 55)

    def test_constructor_marker_mismatch_does_not_follow_raw(self):
        m = QueueMemory()
        d, raw = m.driver()
        r = m.run(expected_raw=raw + 0x100)['main']['driver']
        self.assertFalse(r['complete'])
        self.assertIn('marker mismatch', r['error'])
        self.assertNotIn((raw + 0x200004, 4), m.calls)

    def test_driver_deque_head_wrap(self):
        m = QueueMemory()
        d, raw = m.driver(pending=1, head=3, map_size=2)
        m.put(0x63000008, '<Q', 0x68000000)
        m.put(0x68000008, '<i', 52)
        m.put(0x68000010, '<Q', 0x69000000)
        m.put(0x69000000, '>II', 52, 0x1343)
        r = m.run()['main']['driver']
        self.assertEqual(r['entries'][0]['opcode'], '0x1343')
        self.assertEqual(r['deque_pending'], 1)

    def test_worker_owner_and_tick_flags(self):
        m = QueueMemory()
        t = m.worker()
        m.put(m.net + 0x330, '<f', 127.5)
        m.put(m.sockets[0] + 0x90, '<B', 1)
        r = m.run()
        self.assertEqual(r['net_tick_elapsed'], 127.5)
        self.assertEqual(r['main']['skip_pump_flag'], 1)
        self.assertEqual(r['main']['worker']['running_state'], 1)
        m.put(t + 0x20, '<Q', m.sockets[1])
        self.assertIn('owner mismatch', m.run()['main']['worker']['error'])


if __name__ == '__main__':
    unittest.main()
