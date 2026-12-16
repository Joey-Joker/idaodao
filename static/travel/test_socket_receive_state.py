import struct
import unittest
from socket_receive_state import read_socket_state, SocketStateError, MAX_READS


class Memory:
    base = 0x140000000
    net = 0x20000000

    def __init__(self):
        self.data = {}
        self.calls = []
        self.put(self.at(0x67EFA28), '<Q', self.net)
        self.put(self.net, '<QQ', self.at(0x54EC188), self.at(0x54EC1E0))
        for index, s in enumerate(self.sockets):
            self.put(s, '<QQ', self.at(0x57AEE30), self.at(0x57AEE20))
            self.put(s + 0xB8, '<Q', 0)
            self.put(s + 0x100, '<Q', 0)
            table = 0x30000000 + index * 0x10000
            self.put(s + 0x60, '<Q', table)
            self.put(s + 0x68, '<I', 1)
            self.put(table, '<QQ', 0, 0)

    @property
    def sockets(self):
        return [self.net + 0x50, self.net + 0x168]

    def at(self, va):
        return self.base + va - 0x400000

    def put(self, p, fmt, *values):
        for i, b in enumerate(struct.pack(fmt, *values)):
            self.data[p + i] = b

    def code(self, p):
        for i in range(16):
            self.data[p + i] = 0x90

    def rd(self, p, n):
        self.calls.append((p, n))
        return bytes(self.data[p + i] for i in range(n))

    def tree(self, p, key, *, left=0, right=0, parent=0):
        self.put(p, '<QQQ', right, left, parent)
        self.put(p + 0x20, '<i', key)

    def chain(self, p, key, target, next_node=0):
        self.put(p, '<I', key)
        self.put(p + 8, '<QQ', target, next_node)
        self.code(target)

    def run(self):
        return read_socket_state(self.rd, self.base)


class TestSocketState(unittest.TestCase):
    def test_empty_and_aslr(self):
        m = Memory()
        r = m.run()
        self.assertTrue(r['guards'])
        self.assertEqual(r['main']['address'], hex(m.sockets[0]))
        self.assertTrue(r['second']['blocked']['complete'])
        self.assertFalse(r['main']['callbacks']['0x3fd']['found'])
        self.assertEqual(r['read_count'], len(m.calls))
        self.assertLess(len(m.calls), MAX_READS)
        self.assertLessEqual(max(n for _, n in m.calls), 32)

    def test_each_vtable_guard_fails_closed(self):
        for address_index in range(6):
            m = Memory()
            locations = [m.net, m.net + 8, m.sockets[0], m.sockets[0] + 8,
                         m.sockets[1], m.sockets[1] + 8]
            m.put(locations[address_index], '<Q', 0x12345678)
            with self.assertRaisesRegex(SocketStateError, 'vtable mismatch'):
                m.run()

    def test_filter_uses_own_vtable_slot(self):
        m = Memory()
        f, vt, target = 0x40000000, 0x41000000, 0x42000003
        m.put(m.sockets[0] + 0xB8, '<Q', f)
        m.put(f, '<Q', vt)
        m.put(vt + 0x18, '<Q', target)
        m.code(target)
        r = m.run()['main']['filter']
        self.assertEqual(r['callback'], hex(target))
        self.assertEqual(r['code16'], '90' * 16)

    def test_tree_order_is_native_left_plus8_right_plus0(self):
        m = Memory()
        root, left, right = 0x50000000, 0x50000100, 0x50000200
        m.put(m.sockets[0] + 0x100, '<Q', root)
        m.tree(root, 0xD49, left=left, right=right)
        m.tree(left, 0x3FD)
        m.tree(right, 0x1343)
        r = m.run()['main']['blocked']
        self.assertTrue(r['complete'])
        self.assertTrue(r['contains']['0x3fd'])
        self.assertFalse(r['contains']['0x15f'])

    def test_bad_tree_order_is_unknown(self):
        m = Memory()
        m.put(m.sockets[0] + 0x100, '<Q', 0x50000000)
        m.tree(0x50000000, 100, left=0x50000100)
        m.tree(0x50000100, 200)
        r = m.run()['main']['blocked']
        self.assertFalse(r['complete'])
        self.assertIn('ordering', r['error'])
        self.assertIsNone(r['contains']['0x3fd'])

    def test_tree_cycle_is_bounded(self):
        m = Memory()
        m.put(m.sockets[0] + 0x100, '<Q', 0x50000000)
        m.tree(0x50000000, 0x3FD, left=0x50000000)
        r = m.run()['main']['blocked']
        self.assertIn('cycle', r['error'])
        self.assertEqual(len(r['nodes']), 1)

    def test_tree_limit_does_not_read65th_node(self):
        m = Memory()
        m.put(m.sockets[0] + 0x100, '<Q', 0x50000000)
        for i in range(65):
            m.tree(0x50000000 + i * 0x100, i,
                   right=0x50000000 + (i + 1) * 0x100 if i < 64 else 0)
        r = m.run()['main']['blocked']
        self.assertIn('node limit', r['error'])
        self.assertEqual(len(r['nodes']), 64)
        self.assertNotIn((0x50004000, 24), m.calls)

    def test_registered_callback_exact(self):
        m = Memory()
        target = m.at(0x1D0F1B0)
        m.put(0x30000000, '<Q', 0x51000000)
        m.chain(0x51000000, 0x3FD, target)
        r = m.run()['main']['callbacks']
        self.assertEqual(r['0x3fd']['callback'], hex(target))
        self.assertTrue(r['0x3fd']['found'])
        self.assertFalse(r['0x1343']['found'])

    def test_callback_cycle_and_limit(self):
        for long in (False, True):
            m = Memory()
            m.put(0x30000000, '<Q', 0x51000000)
            for i in range(65 if long else 1):
                m.chain(0x51000000 + i * 0x100, 999,
                        0x52000000, 0x51000000 + (i + 1) * 0x100 if long else 0x51000000)
            r = m.run()['main']['callbacks']['0x3fd']
            self.assertFalse(r['complete'])
            self.assertIsNone(r['found'])
            self.assertIn('limit' if long else 'cycle', r['error'])
            self.assertLessEqual(r['visited'], 64)
            self.assertLess(len(m.calls), MAX_READS)

    def test_bad_bucket_count_no_modulo_or_bucket_walk(self):
        m = Memory()
        m.put(m.sockets[0] + 0x68, '<I', 0)
        r = m.run()['main']
        self.assertIn('out of bounds', r['callback_table']['error'])
        self.assertNotIn('callbacks', r)

    def test_short_guard_read_rejected(self):
        with self.assertRaisesRegex(SocketStateError, 'short read'):
            read_socket_state(lambda p, n: b'', Memory.base)


if __name__ == '__main__':
    unittest.main()
