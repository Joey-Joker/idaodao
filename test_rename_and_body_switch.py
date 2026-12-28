"""Regression tests for role rename (real client reload flow) and multi-body-type switch (0x8c29..0x8c2e)."""
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from build_create_role_probe import cs
import native_body_type_switch as body_switch
import native_face_plan
from native_role_face import CHANGE_GENDER_RESULT, RESET as RESET_FACE, RESULT as FACE_RESULT
from native_role_protocol import RENAME_CONFIRM, RENAME_CONFIRM_RESULT, RENAME_PRELOCK, RENAME_PRELOCK_RESULT
from native_role_store import load_roles, save_roles
from static.test_career_session_integration import CareerSessionTests as _CareerSessionHarness, op
from static.test_native_mall import request as mall_order


def _frame(mid, actor, body, tick=1):
    return struct.pack('>IIQQI', 28 + len(body), mid, tick, actor, mid) + body


def _decode_8c2a(packet):
    assert op(packet) == body_switch.SYNC_RSP
    body = packet[12:]
    ret, count = struct.unpack_from('>ii', body, 0)
    assert count == 3
    entries = []
    pos = 8
    for _ in range(count):
        entries.append(struct.unpack_from('>iii', body, pos))
        pos += 12
    ts, num = struct.unpack_from('>qi', body, pos)
    assert pos + 12 == len(body)
    return ret, entries, ts, num


class RenameAndBodySwitchTests(unittest.TestCase):
    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'
        self.case = _CareerSessionHarness()
        self.case.setUp()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        self.case.tearDown()
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def _start_session(self, *, career=1, level=100):
        role = dict(self.case.session.roles.roles[0], career=career, level=level)
        other = dict(role, actor_id=role['actor_id'] + 1, name='备用角色')
        save_roles(self.case.root / 'offline_roles.json', [role, other])
        s = self.case.fresh()
        self.case.login(s)
        self.case.select(s, role)
        return s, role, other

    def test_01_rename_real_client_reload_flow_and_5s_cd(self):
        s, role, other = self._start_session(level=10)
        actor, uid, tail = role['actor_id'], self.case.uid, bytes(8)

        # Buy 2 rename tokens
        pkt = mall_order([(1326, 2, 19600, 0)], tick=10, actor=actor)
        rsp = next(p for p in s.handle_request(0x3a6b, pkt) if op(p) == 0x3a6c)
        self.assertEqual(rsp[12:16], bytes(4))

        # 1. Prelock 0x31c
        body = struct.pack('>IQ', uid, actor) + cs('墨染青衫'.encode('utf-8')) + tail
        r1 = next(p for p in s.handle_request(RENAME_PRELOCK, _frame(RENAME_PRELOCK, actor, body, 11))
                  if op(p) == RENAME_PRELOCK_RESULT)
        self.assertEqual(struct.unpack_from('>i', r1, len(r1) - 12)[0], 0)

        # 2. Client returns to character select (0x2dd reason=2)
        out = s.handle_request(0x2dd, _frame(0x2dd, actor, struct.pack('>II', uid, 2) + tail, 12))
        self.assertTrue(any(op(p) == 0x2ef for p in out))
        self.assertTrue(s.roles.rename.has_reservation(actor))

        # 3. Client re-enters same character (0x320)
        enter = struct.pack('>IQ', uid, actor) + cs(role['name'].encode('utf-8')) + tail
        out_in = s.handle_request(0x320, _frame(0x320, actor, enter, 13))
        self.assertTrue(any(op(p) == 0x32b for p in out_in))
        self.assertTrue(s.roles.rename.has_reservation(actor))

        # 4. Client automatically sends 0x31e confirm on scene load
        conf = struct.pack('>ii', 2490082, 1) + tail
        r_conf = next(p for p in s.handle_request(RENAME_CONFIRM, _frame(RENAME_CONFIRM, actor, conf, 14))
                      if op(p) == RENAME_CONFIRM_RESULT)
        self.assertEqual(struct.unpack_from('>ii', r_conf, 12), (0, 1))
        self.assertEqual(s.role['name'], '墨染青衫')
        self.assertEqual(load_roles(self.case.root / 'offline_roles.json')[0]['name'], '墨染青衫')

        # 5. Live 5s CD check
        store = s.active[2].store
        t0 = int(store.wall_clock())
        store.wall_clock = lambda: t0
        body2 = struct.pack('>IQ', uid, actor) + cs('清风拂月'.encode('utf-8')) + tail
        r_cd = next(p for p in s.handle_request(RENAME_PRELOCK, _frame(RENAME_PRELOCK, actor, body2, 15))
                    if op(p) == RENAME_PRELOCK_RESULT)
        self.assertNotEqual(struct.unpack_from('>i', r_cd, len(r_cd) - 12)[0], 0)

        store.wall_clock = lambda: t0 + 6
        r_ok = next(p for p in s.handle_request(RENAME_PRELOCK, _frame(RENAME_PRELOCK, actor, body2, 16))
                    if op(p) == RENAME_PRELOCK_RESULT)
        self.assertEqual(struct.unpack_from('>i', r_ok, len(r_ok) - 12)[0], 0)
        r_conf2 = next(p for p in s.handle_request(RENAME_CONFIRM, _frame(RENAME_CONFIRM, actor, conf, 17))
                       if op(p) == RENAME_CONFIRM_RESULT)
        self.assertEqual(struct.unpack_from('>ii', r_conf2, 12), (0, 1))
        self.assertEqual(s.role['name'], '清风拂月')

        # 6. Switching to a different actor clears reservation
        s.handle_request(RENAME_PRELOCK, _frame(RENAME_PRELOCK, actor, body, 18))
        s.handle_request(0x2dd, _frame(0x2dd, actor, struct.pack('>II', uid, 2) + tail, 19))
        enter_other = struct.pack('>IQ', uid, other['actor_id']) + cs(other['name'].encode('utf-8')) + tail
        s.handle_request(0x320, _frame(0x320, other['actor_id'], enter_other, 20))
        self.assertFalse(s.roles.rename.has_reservation(actor))

    def test_01b_rename_from_role_select_screen_after_0x2dd(self):
        """Real 12-28 client sends 0x2dd FIRST, then 0x31c + 0x31e while self.role is None."""
        s, role, _ = self._start_session(level=100)
        actor, uid, tail = role['actor_id'], self.case.uid, bytes(8)

        # Buy 1 rename token (SKU 1326 = 9800 points each)
        pkt = mall_order([(1326, 1, 9800, 0)], tick=10, actor=actor)
        rsp = next(p for p in s.handle_request(0x3a6b, pkt) if op(p) == 0x3a6c)
        self.assertEqual(rsp[12:16], bytes(4))

        # 1. Client returns to rename/role-select screen via 0x2dd -> self.role becomes None
        out = s.handle_request(0x2dd, _frame(0x2dd, actor, struct.pack('>II', uid, 2) + tail, 11))
        self.assertTrue(any(op(p) == 0x2ef for p in out))
        self.assertIsNone(s.role)

        # 2. Player types new name "早安" and clicks confirm -> 0x31c prelock succeeds
        body = struct.pack('>IQ', uid, actor) + cs('早安'.encode('utf-8')) + tail
        r1 = next(p for p in s.handle_request(RENAME_PRELOCK, _frame(RENAME_PRELOCK, actor, body, 12))
                  if op(p) == RENAME_PRELOCK_RESULT)
        self.assertEqual(struct.unpack_from('>i', r1, len(r1) - 12)[0], 0)
        self.assertTrue(s.roles.rename.has_reservation(actor))

        # 3. Client confirms rename via 0x31e right on the rename screen (still self.role is None)
        conf = struct.pack('>ii', 2490082, 1) + tail
        r_conf = next(p for p in s.handle_request(RENAME_CONFIRM, _frame(RENAME_CONFIRM, actor, conf, 13))
                      if op(p) == RENAME_CONFIRM_RESULT)
        self.assertEqual(struct.unpack_from('>ii', r_conf, 12), (0, 1))
        self.assertEqual(load_roles(self.case.root / 'offline_roles.json')[0]['name'], '早安')
        self.assertEqual(s.roles.roles[0]['name'], '早安')

        # 4. Re-entering character loads the renamed role with 0 rename tokens left
        enter = struct.pack('>IQ', uid, actor) + cs('早安'.encode('utf-8')) + tail
        out_in = s.handle_request(0x320, _frame(0x320, actor, enter, 14))
        self.assertTrue(any(op(p) == 0x32b for p in out_in))
        self.assertEqual(s.role['name'], '早安')
        self.assertFalse(any(it.template_id == 2490082 for it in s.active[2].store.state.items))

    def test_02_body_type_query_unlock_free_face_switch_and_persist(self):
        s, role, _ = self._start_session(career=1, level=130)
        actor = role['actor_id']
        store = s.active[2].store
        clock_t = [1798500000]
        store.wall_clock = lambda: clock_t[0]

        # Buy 2x 照性丹 (mall SKU 2796 -> 2490231, 22800 points each)
        pkt = mall_order([(2796, 2, 45600, 0)], tick=101, actor=actor)
        rsp = next(p for p in s.handle_request(0x3a6b, pkt) if op(p) == 0x3a6c)
        self.assertEqual(rsp[12:16], bytes(4), 'Mall purchase of 照性丹 failed in live mode')

        # 1. Query 0x8c29 -> returns 0x8c2a + 0x1ce8
        q_pkts = s.handle_request(body_switch.QUERY_REQ, _frame(body_switch.QUERY_REQ, actor, struct.pack('>i', 0), 102))
        sync_pkt = next(p for p in q_pkts if op(p) == body_switch.SYNC_RSP)
        ret, entries, ts, num = _decode_8c2a(sync_pkt)
        self.assertEqual(ret, 0)
        self.assertEqual(entries, [(0, 1, 0), (1, 0, 0), (2, 0, 0)])
        self.assertEqual((ts, num), (0, 0))
        self.assertTrue(any(op(p) == native_face_plan.SYNC for p in q_pkts))

        # 2. Unlock 成女 (1) via 0x8c2b
        u_pkts = s.handle_request(body_switch.UNLOCK_REQ, _frame(body_switch.UNLOCK_REQ, actor, struct.pack('>i', 1), 103))
        u_rsp = next(p for p in u_pkts if op(p) == body_switch.UNLOCK_RSP)
        self.assertEqual(struct.unpack_from('>ii', u_rsp, 12), (0, 1))
        ret, entries, _, _ = _decode_8c2a(next(p for p in u_pkts if op(p) == body_switch.SYNC_RSP))
        self.assertEqual(entries, [(0, 1, 0), (1, 1, 1), (2, 0, 0)])
        # Consumed 1x 2490231 (1 left)
        pills_left = sum(it.count for it in store.state.items if it.template_id == 2490231)
        self.assertEqual(pills_left, 1)

        # Auto-seeded default face plans exist for both gender 0 (slot 1) and gender 1 (slot 2)
        plans = native_face_plan.load(s.roles.face.path, actor)['plans']
        by_gender = {struct.unpack_from('>i', bytes.fromhex(p['model']))[0]: p['slot'] for p in plans}
        self.assertIn(0, by_gender)
        self.assertIn(1, by_gender)
        female_slot = by_gender[1]

        # 3. Free cross-body face sculpt (0x11db with item=0, gender=1, slot=female_slot)
        custom_female = bytearray.fromhex(s.role['model'])
        struct.pack_into('>i', custom_female, 0, 1)
        face_body = bytes(custom_female) + struct.pack('>iii', 0, 0, female_slot) + native_face_plan.name_wire('云裳成女'.encode('utf-8'))
        f_pkts = s.handle_request(RESET_FACE, _frame(RESET_FACE, actor, face_body, 104))
        f_rsp = next(p for p in f_pkts if op(p) == FACE_RESULT)
        self.assertEqual(struct.unpack_from('>i', f_rsp, 12)[0], 0)
        # Role is still gender 0 until explicitly switched, and free_face count dropped to 0
        self.assertEqual(body_switch.role_gender(s.role), 0)
        self.assertEqual(body_switch.free_face_count(s.roles.face.path, s.role, 1), 0)

        # 4. Switch to 成女 via 0x8c2d (iFace_slot_id = female_slot)
        sw_pkts = s.handle_request(body_switch.CHANGE_REQ, _frame(body_switch.CHANGE_REQ, actor, struct.pack('>i', female_slot), 105))
        sw_rsp = next(p for p in sw_pkts if op(p) == body_switch.CHANGE_RSP)
        self.assertEqual(struct.unpack_from('>i', sw_rsp, 12)[0], 0)
        g_rsp = next(p for p in sw_pkts if op(p) == CHANGE_GENDER_RESULT)
        g_actor, g_old, g_ret = struct.unpack_from('>Qii', g_rsp, 12)
        self.assertEqual((g_actor, g_old, g_ret), (actor, 0, 0))
        self.assertEqual(body_switch.role_gender(s.role), 1)
        # Wire timestamp reflects symbolic 5s CD
        _, _, wire_ts, chg_num = _decode_8c2a(next(p for p in sw_pkts if op(p) == body_switch.SYNC_RSP))
        self.assertEqual(chg_num, 1)
        self.assertEqual(body_switch.RAW_COOLDOWN - clock_t[0] + wire_ts, 5)

        # Immediate switch back rejected by 5s CD, then succeeds at +6s
        male_slot = by_gender[0]
        cd_pkts = s.handle_request(body_switch.CHANGE_REQ, _frame(body_switch.CHANGE_REQ, actor, struct.pack('>i', male_slot), 106))
        self.assertNotEqual(struct.unpack_from('>i', next(p for p in cd_pkts if op(p) == body_switch.CHANGE_RSP), 12)[0], 0)

        clock_t[0] += 6
        back_pkts = s.handle_request(body_switch.CHANGE_REQ, _frame(body_switch.CHANGE_REQ, actor, struct.pack('>i', male_slot), 107))
        self.assertEqual(struct.unpack_from('>i', next(p for p in back_pkts if op(p) == body_switch.CHANGE_RSP), 12)[0], 0)
        self.assertEqual(body_switch.role_gender(s.role), 0)

        # 5. Unlock 少女 (2) and switch to 少女 -> verify durable across cold relogin!
        u2 = s.handle_request(body_switch.UNLOCK_REQ, _frame(body_switch.UNLOCK_REQ, actor, struct.pack('>i', 2), 108))
        self.assertEqual(struct.unpack_from('>ii', next(p for p in u2 if op(p) == body_switch.UNLOCK_RSP), 12), (0, 2))
        plans2 = native_face_plan.load(s.roles.face.path, actor)['plans']
        loli_slot = next(p['slot'] for p in plans2 if struct.unpack_from('>i', bytes.fromhex(p['model']))[0] == 2)
        clock_t[0] += 6
        sw2 = s.handle_request(body_switch.CHANGE_REQ, _frame(body_switch.CHANGE_REQ, actor, struct.pack('>i', loli_slot), 109))
        self.assertEqual(struct.unpack_from('>i', next(p for p in sw2 if op(p) == body_switch.CHANGE_RSP), 12)[0], 0)
        self.assertEqual(body_switch.role_gender(s.role), 2)

        saved = load_roles(self.case.root / 'offline_roles.json')[0]
        self.assertEqual(struct.unpack_from('>i', bytes.fromhex(saved['model']))[0], 2)


if __name__ == '__main__':
    unittest.main()
