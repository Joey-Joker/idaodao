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
SESSION = ROOT / 'offline_sessions/ec5eaa4d278e47c6a97fb154fc63db19.server.jsonl'
LIVE_SESSION = ROOT / 'offline_sessions/85263cf137e94ab3af58a699a2e44afd.server.jsonl'
ACTOR = 281475032260660


def _find_frozen_90_save():
    gm_dir = ROOT / 'gm_backups'
    if not gm_dir.is_dir():
        return None
    for path in sorted(gm_dir.glob('281475032260660_cv_*.json'), key=lambda p: p.stat().st_mtime):
        try:
            doc = json.loads(path.read_text(encoding='utf-8'))
            if len(doc.get('cultivation', {}).get('xinfa', {}).get('new_bag', {})) == 90:
                return path
        except Exception:
            continue
    return None


def _sample_book(uid, *, locked=1, cycle=1, activated=0):
    bitmap = [1 if i < activated else 0 for i in range(17)]
    return {
        'id': 2006,
        'source_id': 522,
        'source_position': 0,
        'cw_ids': [0],
        'cw_efficiency': [3],
        'cw_quality_group': 3602,
        'nx_quality_group': 3402,
        'nx_qualities': [4],
        'nx_attrs': [0],
        'nx_candidates': [[3717, 3722, 3713, 3726, 3727]],
        'direct_select': 0,
        'cycle': cycle,
        'bitmap': bitmap,
        'locked': locked,
        'instance_uid': str(uid),
        'local_roll_policy': 'offline-town-tengxin-uniform-original-candidates-v1',
    }


def _inline_progress():
    # Self-contained fixture with 6 books: pos 2 is equipped, pos 1 has 1 activated yanxi node.
    return {
        'page_names': [f'心法{i}' for i in range(1, 11)],
        'bag': {},
        'pages': {},
        'pages_new': {'0': {'0': 2}},
        'tengxin_intro': 1,
        'unlocked_slots': 5,
        'canpian': {},
        'new_bag': {
            '0': _sample_book(100001, locked=1, cycle=1, activated=0),
            '1': _sample_book(100002, locked=1, cycle=1, activated=1),
            '2': _sample_book(100003, locked=1, cycle=1, activated=0),
            '3': _sample_book(100004, locked=0, cycle=1, activated=0),
            '4': _sample_book(100005, locked=0, cycle=1, activated=0),
            '5': _sample_book(100006, locked=0, cycle=1, activated=0),
        },
        'milestones': {},
        'page': 0,
        'slot_growth': [0, 0, 0, 0, 0],
        'slot_fail_counts': [0, 0, 0, 0, 0],
    }


def envelope(mid, body, actor=ACTOR):
    head = bytearray(28)
    struct.pack_into('>I', head, 0, 28 + len(body))
    struct.pack_into('>I', head, 4, mid)
    struct.pack_into('>Q', head, 16, actor)
    struct.pack_into('>I', head, 24, mid)
    return bytes(head) + body


class XinfaLockDecomposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actor = ACTOR
        cls.role = dict(actor_id=cls.actor, level=150)
        cls.progress = _inline_progress()
        cls.adapter = ca.adapters()['xinfa']

    def wire(self, mid, body):
        return self.adapter.decode_request(envelope(mid, body, self.actor), self.actor)

    def test_lock_and_reset_wire_decoders(self):
        self.assertEqual(ld.LOCK_REQ, 0x457c)
        req = self.wire(ld.LOCK_REQ, struct.pack('>iB', 1, 0))
        self.assertEqual(req, dict(mid=0x457c, action='lock', position=1,
                                   lock=0, instance_uid=0))
        with self.assertRaises(ValueError):
            self.wire(ld.LOCK_REQ, struct.pack('>iB', 1, 2))

        # 4-byte and 2-byte reset bodies must decode position as int (not tuple)
        req4 = self.wire(ld.RESET_REQ, struct.pack('>i', 1))
        self.assertEqual(req4['position'], 1)
        self.assertIs(type(req4['position']), int)
        req2 = self.wire(ld.RESET_REQ, struct.pack('>H', 1))
        self.assertEqual(req2['position'], 1)
        self.assertIs(type(req2['position']), int)

    def test_lock_then_relock_is_idempotent(self):
        progress = copy.deepcopy(self.progress)
        for flag in (0, 0, 1, 1, 0):
            req = dict(mid=ld.LOCK_REQ, action='lock', position=1, lock=flag, instance_uid=0)
            plan = self.adapter.quote(self.role, progress, req, 0)
            progress = plan['progress']
            self.assertEqual(progress['new_bag']['1']['locked'], flag)
            self.assertEqual(plan['response'][12 + 8], flag)

    def test_decompose_returns_fragments_and_compacts_equipped_slots(self):
        progress = copy.deepcopy(self.progress)
        uid = int(progress['new_bag']['1']['instance_uid'])
        # Locked books must be unlocked first.
        with self.assertRaises(ValueError):
            self.adapter.quote(self.role, progress, dict(mid=ld.DECOMPOSE_REQ,
                               action='decompose', position=1, instance_uid=uid, lock=0), 0)
        progress = self.adapter.quote(self.role, progress, dict(mid=ld.LOCK_REQ,
                                      action='lock', position=1, lock=0, instance_uid=0), 0)['progress']
        # Stale instance UID is rejected.
        with self.assertRaises(ValueError):
            self.adapter.quote(self.role, progress, dict(mid=ld.DECOMPOSE_REQ,
                               action='decompose', position=1, instance_uid=uid + 1, lock=0), 0)
        # Live 0x456e decompose request: >i count + count * >i new_bag position.
        req = self.wire(ld.DECOMPOSE_REQ, struct.pack('>ii', 1, 1))
        self.assertEqual(req['positions'], [1])
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.DECOMPOSE_RSP)
        self.assertEqual(struct.unpack_from('>ii', plan['response'], 12), (0, 1))
        self.assertEqual(struct.unpack_from('>i', plan['response'], 20)[0], 1)
        self.assertEqual(len(plan['progress']['new_bag']), 5)
        self.assertEqual(sorted(map(int, plan['progress']['new_bag'])), list(range(5)))
        # Book previously equipped at index 2 must shift down to index 1.
        self.assertEqual(plan['progress']['pages_new']['0']['0'], 1)
        self.assertEqual(plan['grants'][0], dict(template_id=151203, count=5, flags=1))
        self.assertEqual(plan['notifications'][0], info(plan['progress']))

    def test_batch_decompose_compacts_bag_indexes(self):
        progress = copy.deepcopy(self.progress)
        req = self.wire(ld.DECOMPOSE_REQ, struct.pack('>iiii', 3, 3, 4, 5))
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.DECOMPOSE_RSP)
        self.assertEqual(struct.unpack_from('>ii', plan['response'], 12), (0, 3))
        self.assertEqual(len(plan['progress']['new_bag']), 3)
        self.assertEqual(sorted(map(int, plan['progress']['new_bag'])), [0, 1, 2])
        self.assertEqual(plan['grants'][0], dict(template_id=151203, count=15, flags=1))
        self.assertEqual(plan['notifications'][0], info(plan['progress']))

    def test_equipped_book_cannot_be_decomposed_or_reset(self):
        progress = copy.deepcopy(self.progress)
        progress['new_bag']['2']['locked'] = 0
        for mid, action in ((ld.DECOMPOSE_REQ, 'decompose'), (ld.RESET_REQ, 'reset')):
            with self.assertRaises(ValueError) as ctx:
                self.adapter.quote(self.role, progress, dict(mid=mid, action=action,
                                   position=2, instance_uid=0, lock=0), 0)
            self.assertIn('EQUIPPED', str(ctx.exception))

    def test_reset_costs_guizhao_and_clears_yanxi(self):
        progress = copy.deepcopy(self.progress)
        uid = int(progress['new_bag']['1']['instance_uid'])
        progress = self.adapter.quote(self.role, progress, dict(mid=ld.LOCK_REQ,
                                      action='lock', position=1, lock=0, instance_uid=0), 0)['progress']
        req = self.wire(ld.RESET_REQ, struct.pack('>iQ', 1, uid))
        plan = self.adapter.quote(self.role, progress, req, 0)
        self.assertEqual(int.from_bytes(plan['response'][4:8], 'big'), ld.RESET_RSP)
        self.assertEqual(plan['materials'], [dict(template_id=150305, count=1)])
        row = plan['progress']['new_bag']['1']
        self.assertEqual(row['cycle'], 1)
        self.assertTrue(not any(row['bitmap']))

        # 4-byte reset request also executes cleanly end-to-end
        req4 = self.wire(ld.RESET_REQ, struct.pack('>i', 1))
        plan4 = self.adapter.quote(self.role, progress, req4, 0)
        self.assertEqual(int.from_bytes(plan4['response'][4:8], 'big'), ld.RESET_RSP)

    def test_failure_responses(self):
        for mid in ld.REQUESTS:
            if mid == ld.LOCK_REQ:
                body = struct.pack('>iB', 1, 0)
            elif mid == ld.DECOMPOSE_REQ:
                body = struct.pack('>ii', 1, 1)
            else:
                body = struct.pack('>iQ', 1, 0)
            req = self.wire(mid, body)
            rsp = self.adapter.failure(req, 'fail')
            self.assertIsInstance(rsp, bytes)
            self.assertEqual(int.from_bytes(rsp[4:8], 'big'), mid + 1)
            self.assertEqual(struct.unpack_from('>i', rsp, 12)[0], -120008)

    def test_replay_optional_local_session_captures(self):
        save_path = _find_frozen_90_save()
        if save_path is None or not SESSION.is_file() or not LIVE_SESSION.is_file():
            self.skipTest('Local captured session fixtures not present in workspace')
        save = json.loads(save_path.read_text(encoding='utf-8'))
        actor = int(save['actor_id'])
        role = dict(actor_id=actor, level=int(save.get('level', 150)))
        progress = copy.deepcopy(save['cultivation']['xinfa'])
        count = 0
        for line in SESSION.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if row.get('kind') != 'request' or row.get('mid') != ld.LOCK_REQ:
                continue
            req = self.adapter.decode_request(bytes.fromhex(row['hex']), actor)
            plan = self.adapter.quote(role, progress, req, 0)
            self.assertEqual(plan['response'][12], 0)
            progress = plan['progress']
            count += 1
        self.assertEqual(count, 32)


if __name__ == '__main__':
    unittest.main()
