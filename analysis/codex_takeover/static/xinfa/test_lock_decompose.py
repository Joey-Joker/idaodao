"""Xinfa2 lock/reset/decompose wire and original-resource rule tests."""
import copy
import json
import struct
import unittest
from pathlib import Path

import cultivation_adapters as ca
import xinfa_lock_decompose as ld
from xinfa_protocol import info

ROOT = Path(__file__).resolve().parents[2]
# Use a frozen 90-book snapshot as fixture: live gameplay can legitimately
# decompose books down to a handful and would otherwise invalidate the tests.
SAVE = next(
    path for path in sorted((ROOT / 'gm_backups').glob('281475032260660_cv_*.json'),
                            key=lambda p: p.stat().st_mtime)
    if len(json.loads(path.read_text(encoding='utf-8')).get('cultivation', {})
           .get('xinfa', {}).get('new_bag', {})) == 90
)
SESSION = ROOT / 'offline_sessions/ec5eaa4d278e47c6a97fb154fc63db19.server.jsonl'
LIVE_SESSION = ROOT / 'offline_sessions/85263cf137e94ab3af58a699a2e44afd.server.jsonl'


def envelope(sample, mid, body):
    head = bytearray(sample[:28])
    struct.pack_into('>I', head, 0, 28 + len(body))
    struct.pack_into('>I', head, 4, mid)
    struct.pack_into('>I', head, 24, mid)
    return bytes(head) + body


class XinfaLockDecomposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = json.loads(SAVE.read_text(encoding='utf-8'))
        cls.actor = int(cls.save['actor_id'])
        cls.role = dict(actor_id=cls.actor, level=int(cls.save.get('level', 150)))
        cls.progress = copy.deepcopy(cls.save['cultivation']['xinfa'])
        cls.sample = next(bytes.fromhex(json.loads(line)['hex'])
                          for line in SESSION.read_text(encoding='utf-8').splitlines()
                          if json.loads(line).get('mid') == ld.LOCK_REQ)
        cls.adapter = ca.adapters()['xinfa']

    def wire(self, mid, body):
        return self.adapter.decode_request(envelope(self.sample, mid, body), self.actor)

    def test_lock_opcode_and_request_shape_from_real_session(self):
        self.assertEqual(ld.LOCK_REQ, 0x457c)
        req = self.wire(ld.LOCK_REQ, struct.pack('>iB', 4, 0))
        self.assertEqual(req, dict(mid=0x457c, action='lock', position=4,
                                   lock=0, instance_uid=0))
        with self.assertRaises(ValueError):
            self.wire(ld.LOCK_REQ, struct.pack('>iB', 4, 2))

    def test_replay_all_client_unlock_requests(self):
        progress = copy.deepcopy(self.progress)
        locked_before = sum(1 for r in progress['new_bag'].values() if r['locked'])
        count = 0
        for line in SESSION.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if row.get('kind') != 'request' or row.get('mid') != ld.LOCK_REQ:
                continue
            packet = bytes.fromhex(row['hex'])
            req = self.adapter.decode_request(packet, self.actor)
            plan = self.adapter.quote(self.role, progress, req, 0)
            self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.LOCK_RSP)
            self.assertEqual(int.from_bytes(plan['response'][8:12], 'big'), ld.LOCK_RSP)
            self.assertEqual(plan['response'][12], 0)
            self.assertEqual([int.from_bytes(p[4:8], 'big') for p in plan['notifications']], [0x45ac])
            progress = plan['progress']
            count += 1
        self.assertEqual(count, 32)
        self.assertLessEqual(sum(1 for r in progress['new_bag'].values() if r['locked']),
                             locked_before)
        for pos in (2, 4, 15, 86, 88):
            self.assertEqual(progress['new_bag'][str(pos)]['locked'], 0)

    def test_lock_then_relock_is_idempotent(self):
        progress = copy.deepcopy(self.progress)
        for flag in (0, 0, 1, 1, 0):
            req = dict(mid=ld.LOCK_REQ, action='lock', position=4, lock=flag, instance_uid=0)
            plan = self.adapter.quote(self.role, progress, req, 0)
            progress = plan['progress']
            self.assertEqual(progress['new_bag']['4']['locked'], flag)
            self.assertEqual(plan['response'][12 + 8], flag)

    def test_decompose_returns_fragments_and_yanxi_materials(self):
        progress = copy.deepcopy(self.progress)
        uid = int(progress['new_bag']['4']['instance_uid'])
        # Locked books must be unlocked first.
        progress['new_bag']['4']['locked'] = 1
        with self.assertRaises(ValueError):
            self.adapter.quote(self.role, progress, dict(mid=ld.DECOMPOSE_REQ,
                               action='decompose', position=4, instance_uid=uid, lock=0), 0)
        progress = self.adapter.quote(self.role, progress, dict(mid=ld.LOCK_REQ,
                                      action='lock', position=4, lock=0, instance_uid=0), 0)['progress']
        # Stale instance UID is rejected.
        with self.assertRaises(ValueError):
            self.adapter.quote(self.role, progress, dict(mid=ld.DECOMPOSE_REQ,
                               action='decompose', position=4, instance_uid=uid + 1, lock=0), 0)
        # Live 0x456e decompose request: >i count + count * >i new_bag position.
        req = self.wire(ld.DECOMPOSE_REQ, struct.pack('>ii', 1, 4))
        self.assertEqual(req['positions'], [4])
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.DECOMPOSE_RSP)
        self.assertEqual(struct.unpack_from('>ii', plan['response'], 12), (0, 1))
        self.assertEqual(struct.unpack_from('>i', plan['response'], 20)[0], 4)
        self.assertEqual(len(plan['progress']['new_bag']), 89)
        self.assertEqual(sorted(map(int, plan['progress']['new_bag'])), list(range(89)))
        self.assertEqual(plan['grants'][0], dict(template_id=151203, count=5, flags=1))
        self.assertEqual(plan['grants'][1], dict(template_id=151301, count=75, flags=1))
        self.assertEqual(len(info(plan['progress'])), len(plan['notifications'][0]))
        self.assertEqual(plan['notifications'][0], info(plan['progress']))

    def test_batch_decompose_replays_live_client_requests(self):
        self.assertEqual(ld.DECOMPOSE_REQ, 0x456e)
        self.assertEqual(ld.DECOMPOSE_RSP, 0x456f)
        progress = copy.deepcopy(self.progress)
        decoded = []
        bodies = []
        for line in LIVE_SESSION.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if row.get('kind') == 'request' and row.get('mid') == ld.DECOMPOSE_REQ:
                packet = bytes.fromhex(row['hex'])
                req = self.adapter.decode_request(packet, self.actor)
                decoded.append(req['positions'])
                bodies.append(len(req['positions']))
        self.assertGreaterEqual(len(decoded), 11)
        self.assertEqual(bodies[:4], [13, 13, 15, 16])
        self.assertTrue(all(1 <= n <= 16 for n in bodies[4:]))
        # Unlock all target positions first, then verify the first real batch
        # (13 books) decomposes cleanly with compacted bag indexes.
        targets = set(decoded[0])
        for pos in sorted(targets):
            progress['new_bag'][str(pos)]['locked'] = 0
        req = dict(mid=ld.DECOMPOSE_REQ, action='decompose', positions=decoded[0],
                   position=decoded[0][0], instance_uid=0, lock=0)
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.DECOMPOSE_RSP)
        self.assertEqual(struct.unpack_from('>ii', plan['response'], 12), (0, len(decoded[0])))
        self.assertEqual(len(plan['progress']['new_bag']), 90 - len(decoded[0]))
        self.assertEqual(sorted(map(int, plan['progress']['new_bag'])),
                         list(range(90 - len(decoded[0]))))
        self.assertTrue(any(g['template_id'] == 151203 for g in plan['grants']))
        self.assertEqual(plan['notifications'][0], info(plan['progress']))

    def test_equipped_book_cannot_be_decomposed_or_reset(self):
        progress = copy.deepcopy(self.progress)
        progress['new_bag']['15']['locked'] = 0
        for mid, action in ((ld.DECOMPOSE_REQ, 'decompose'), (ld.RESET_REQ, 'reset')):
            with self.assertRaises(ValueError) as ctx:
                self.adapter.quote(self.role, progress, dict(mid=mid, action=action,
                                   position=15, instance_uid=0, lock=0), 0)
            self.assertIn('EQUIPPED', str(ctx.exception))

    def test_reset_costs_guizhao_and_clears_yanxi(self):
        progress = copy.deepcopy(self.progress)
        uid = int(progress['new_bag']['4']['instance_uid'])
        progress = self.adapter.quote(self.role, progress, dict(mid=ld.LOCK_REQ,
                                      action='lock', position=4, lock=0, instance_uid=0), 0)['progress']
        req = self.wire(ld.RESET_REQ, struct.pack('>iQ', 4, uid))
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.RESET_RSP)
        self.assertEqual(plan['materials'], [dict(template_id=150305, count=1)])
        self.assertEqual(plan['grants'], [dict(template_id=151301, count=75, flags=1)])
        row = plan['progress']['new_bag']['4']
        self.assertEqual(row['cycle'], 1)
        self.assertTrue(not any(row['bitmap']))

    def test_failure_responses(self):
        for mid in ld.REQUESTS:
            if mid == ld.LOCK_REQ:
                body = struct.pack('>iB', 4, 0)
            elif mid == ld.DECOMPOSE_REQ:
                body = struct.pack('>ii', 1, 4)
            else:
                body = struct.pack('>iQ', 4, 0)
            req = self.wire(mid, body)
            rsp = self.adapter.failure(req, 'fail')
            self.assertIsInstance(rsp, bytes)
            self.assertEqual(int.from_bytes(rsp[4:8], 'big'), mid + 1)
            self.assertEqual(struct.unpack_from('>i', rsp, 12)[0], -120008)


if __name__ == '__main__':
    unittest.main()
