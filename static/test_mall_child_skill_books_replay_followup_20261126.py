"""其余八本技能书：真实购买后学习及同会话精确回执重放。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import child_adoption
import child_care
import child_protocol
import native_purchase_store as saves
from native_items import build_result
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static.companions.test_child_protocol import decode, OUTPUT
from static.test_mall_child_skill_books_learning_20261126 import BOOKS, input_hashes
from static.test_mall_sister_face_reset_pending_20261126 import temp_write_guard, WRITES

BLUE = (1083202, 1083203, 1083204, 1083205)
PURPLE = (1083301, 1083302, 1083304, 1083305)
EVIDENCE = dict(purchases=[], learns=[], replays=[], cold_relogin=[])


def identities():
    result = input_hashes()
    paths = ['child_skill_progression.py', 'native_market.py', 'market_protocol.py',
             'npc_protocol.py', 'native_mall_catalog.py', 'native_gameplay.py',
             'native_role_store.py', 'native_child_catalog.py', 'career_profiles.py',
             'static/mall/catalog.json', 'static/mall/item_catalog.json',
             'static/market/market_catalog.json',
             'static/mall/16079b4879dd456ebe217b76df95fbab_qingmei_market_item_policies.json',
             'static/test_mall_child_skill_books_replay_followup_20261126.py',
             'static/mall/test_blue_child_books_purchase_20261126.py',
             'static/companions/child_combined_book_original_20261123.json',
             'static/companions/child_combined_skills_original_20261123.json',
             'static/companions/child_golden_exchange_original_20261119.json',
             'player_speed_candidate.dat', 'skills_candidate.187.bin',
             'skills_bar_candidate.343.bin',
             'static/feature_resources/runtime_20261029_103807/skills.json']
    paths += [p.relative_to(ROOT).as_posix()
              for p in sorted((ROOT / 'static/companions').glob('Child*_0_rows.json'))]
    result.update({name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths})
    return result


class RemainingChildBookReplayTests(unittest.TestCase):
    def test_eight_purchased_books_immediate_learning_exact_replays_and_cold_state(self):
        fixture = roles.CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        self.addCleanup(fixture.session.close)
        role = dict(fixture.session.roles.roles[0], career=5, level=160)
        save_roles(fixture.root / 'offline_roles.json', [role])
        session = fixture.fresh()
        self.addCleanup(session.close)
        fixture.login(session)
        fixture.select(session, role)
        mall, actor = session.active[2], role['actor_id']
        store = mall.store
        self.assertTrue(store.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        proposed = deepcopy(store.state)
        self.assertEqual(proposed.children['skills']['entries'], [])
        self.assertFalse(proposed.children['children'])
        proposed.children['children'].append(child_adoption.new_child(
            dict(name='重放师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020059, now=int(store.wall_clock()), career=5))
        child_care.settle(proposed.children, int(store.wall_clock()))
        proposed.wallets['qingmei_tokens'] = 4000
        store._commit(proposed)
        mall._restore()
        baseline_primary = session.profile['primary'][:5]
        requests, expected_entries, collection = [], [], 0

        def freeze(current):
            current_mall = current.active[2]
            return (deepcopy(current_mall.store.state), current_mall.store.path.read_bytes(),
                    deepcopy(current_mall.items.bag.items), deepcopy(current.profile))

        def use(tid, callback, batch=1):
            item, = [item for item in store.state.items if item.template_id == tid]
            body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, batch, 0, 0, callback)
            return roles.partner_request(0x3e80, actor, body)

        def success(packets, tid, callback):
            ack, = [p for p in packets if roles.op(p) == 0x3e81]
            self.assertEqual(ack, build_result(3, 0, tid, callback))

        def replay(tid, raw, callback, stage):
            before = freeze(session)
            with patch('child_skill_books.learn', side_effect=AssertionError('replay must not learn again')):
                packets = session.handle_request(0x3e80, raw)
            success(packets, tid, callback)
            self.assertEqual(freeze(session), before)
            full, = [p for p in packets if roles.op(p) == child_protocol.FULL_SYNC]
            self.assertEqual(full, child_protocol.build_full(store.state.children))
            self.assertFalse(any(roles.op(p) in (child_protocol.SKILL_LEARN_SYNC,
                                               child_protocol.SKILL_COLLECTION_SYNC) for p in packets))
            EVIDENCE['replays'].append(dict(item=tid, stage=stage, result=0,
                request_sha256=hashlib.sha256(raw).hexdigest(),
                receipt_token=session.gifts._request_token(raw),
                state_disk_bag_profile_unchanged=True, learn_not_called=True,
                current_full_skill_sync=True, disk_sha256=hashlib.sha256(before[1]).hexdigest()))

        def learn(tid, callback, acquisition):
            nonlocal collection
            book, = [item for item in store.state.items if item.template_id == tid]
            self.assertEqual((book.count, book.flags & 1), (1, 1))
            raw = use(tid, callback)
            before_wallets = deepcopy(store.state.wallets)
            packets = session.handle_request(0x3e80, raw)
            success(packets, tid, callback)
            original = BOOKS[str(tid)]
            expected_entries.append([original['skill_id'], 0, 0])
            collection += original['collection']
            self.assertEqual(store.state.children['skills']['entries'], expected_entries)
            self.assertEqual(store.state.children['skills']['collect_value'], collection)
            self.assertEqual(store.state.wallets, before_wallets)
            self.assertFalse(any(item.template_id == tid for item in store.state.items))
            self.assertEqual(session.profile['primary'][:5],
                             [value + collection // 10 for value in baseline_primary])
            for mid, expected in ((child_protocol.SKILL_LEARN_SYNC, original['skill_id']),
                                  (child_protocol.SKILL_COLLECTION_SYNC, collection)):
                packet, = [p for p in packets if roles.op(p) == mid]
                cpu, error, length = decode(mid, packet[12:])
                self.assertEqual((error, length, cpu.read(OUTPUT, 4)), (0, 4, expected))
            token = session.gifts._request_token(raw)
            self.assertIn(token, store.state.receipts)
            EVIDENCE['learns'].append(dict(item=tid, skill=original['skill_id'], result=0,
                acquisition=acquisition, source_guid=book.guid, source_count_before=1,
                source_count_after=0, binding=book.flags & 1, collection=collection,
                receipt_token=token, request_hex=raw.hex(),
                request_sha256=hashlib.sha256(raw).hexdigest()))
            requests.append((tid, raw, callback))
            replay(tid, raw, callback, 'immediately_after_success')

        opened = session.handle_request(0x37de, roles.partner_request(
            0x37de, actor, struct.pack('>BQI', 1, 0, 6001)))
        self.assertTrue(any(roles.op(p) == 0x37dd and p[12] == 1
                            and int.from_bytes(p[25:29], 'big', signed=True) == 0 for p in opened))
        for callback, tid in enumerate(BLUE, 610):
            with self.subTest(item=tid):
                shelf = 8598 + tid - 1083201
                before = store.state.wallets['qingmei_tokens']
                body = struct.pack('>BQIiI', 2, 0, 6001, shelf, 1)
                raw = roles.partner_request(0x37de, actor, body)
                paid = session.handle_request(0x37de, raw)
                ack, = [p for p in paid if roles.op(p) == 0x37dd and p[12] == 2]
                self.assertEqual(int.from_bytes(ack[-4:], 'big', signed=True), 0)
                self.assertEqual(store.state.wallets['qingmei_tokens'], before - 1000)
                EVIDENCE['purchases'].append(dict(item=tid, shop=6001, shelf=shelf,
                    quantity=1, currency='qingmei_tokens', paid=1000, result=0))
                learn(tid, callback, '6001_paid_purchase_then_immediate_learning')

        cart = struct.pack('>BiiiiB', 0, 1, 8828, 4, 1400, 1) + bytes(5) + struct.pack('>ii', -1, 0)
        before = store.state.wallets['bound_points']
        paid = session.handle_request(0x3a6b, roles.partner_request(0x3a6b, actor, cart))
        ack, = [p for p in paid if roles.op(p) == 0x3a6c]
        self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
        self.assertEqual(store.state.wallets['bound_points'], before - 1400)
        EVIDENCE['purchases'].append(dict(product=8828, item=2220447, quantity=4,
            currency='bound_points', paid=1400, result=0))
        rolls = iter((58, 68, 78, 88))
        with patch.object(session.gifts, 'randbelow', side_effect=lambda total: next(rolls)) as draw:
            success(session.handle_request(0x3e80, use(2220447, 620, 4)), 2220447, 620)
            self.assertEqual(draw.call_count, 4)
        self.assertEqual(store.state.wallets['qingmei_tokens'], 240)
        for callback, tid in enumerate(PURPLE, 621):
            with self.subTest(item=tid):
                learn(tid, callback, '8828_paid_gift_then_fixed_legal_draw_then_learning')
        for tid, raw, callback in requests:
            with self.subTest(stage='after_all_eight_learned', item=tid):
                replay(tid, raw, callback, 'after_all_eight_learned')
        self.assertEqual(collection, 116)
        self.assertEqual(store.state.achievements['counters']['2711'], 4)
        self.assertEqual(store.state.achievements['counters']['2712'], 4)
        self.assertEqual(len(requests), 8)
        persisted = deepcopy(store.state)
        primary = session.profile['primary'][:5]
        session.close()
        cold = fixture.fresh()
        self.addCleanup(cold.close)
        fixture.login(cold)
        fixture.select(cold, role)
        restored = cold.active[2].store
        for field in ('children', 'items', 'wallets', 'achievements', 'receipts'):
            self.assertEqual(getattr(restored.state, field), getattr(persisted, field))
        self.assertNotEqual(cold.session_nonce, session.session_nonce)
        self.assertEqual(cold.profile['primary'][:5], primary)
        packet, = cold.handle_request(child_protocol.FULL_REQ,
            roles.partner_request(child_protocol.FULL_REQ, actor, b'\0'))
        cpu, error, length = decode(child_protocol.FULL_SYNC, packet[12:])
        self.assertEqual((error, length), (0, len(packet) - 12))
        self.assertEqual(cpu.read(OUTPUT + 0x547d, 4), 116)
        self.assertEqual(cpu.read(OUTPUT + 0x5481, 4), 8)
        self.assertEqual([cpu.read(OUTPUT + 0x5485 + 9 * i, 4) for i in range(8)],
                         [row[0] for row in expected_entries])
        EVIDENCE['cold_relogin'].append(dict(items=list(BLUE + PURPLE), collection=116,
            decoded_skill_ids=[row[0] for row in expected_entries],
            children_items_wallets_achievements_receipts_equal=True, primary_equal=True,
            actual_fresh_login_select=True, new_session_nonce=True,
            cross_session_exact_replay_tested=False))


def main():
    sys.addaudithook(temp_write_guard)
    before, started = identities(), time.monotonic()
    began = datetime.now().astimezone().isoformat()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RemainingChildBookReplayTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = identities()
    report = dict(schema='child-skill-books-replay-followup-runtime-20261126-v1',
        started_at=began, finished_at=datetime.now().astimezone().isoformat(),
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3),
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        failures=[dict(test=str(t), traceback=trace) for t, trace in result.failures],
        errors=[dict(test=str(t), traceback=trace) for t, trace in result.errors],
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE,
        fixture='临时160级角色；new_child与settle创建合法师妹；仅起始青梅资金为fixture；技能和书库存均经真实consumer生成。',
        boundaries='精确回执重放覆盖原同会话nonce；冷重登核对持久化与原FULL解码，不冒称跨nonce请求重放。')
    target = Path(tempfile.mkdtemp(prefix='child_skill_book_replay_followup_')) / 'runtime.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() and before == after else 1


if __name__ == '__main__':
    raise SystemExit(main())
