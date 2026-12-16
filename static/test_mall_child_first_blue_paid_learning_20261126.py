"""1083201真实购买后立即学习；只使用系统临时角色。"""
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
PRIOR = ROOT / 'static/mall/child_skill_books_replay_followup_20261126.json'
PRIOR_REPORT = json.loads(PRIOR.read_bytes())
WATCHED = list(PRIOR_REPORT['runtime']['source_hashes_before']) + [
    Path(__file__).relative_to(ROOT).as_posix(),
    PRIOR.relative_to(ROOT).as_posix(),
    'static/mall/child_skill_books_learning_recheck_20261126_career.json',
    'static/mall/blue_child_books_purchase_20261126_final_source082c.json',
]


def identities():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in WATCHED}


BEFORE_IMPORTS = identities()

import child_adoption
import child_care
import child_protocol
import native_purchase_store as saves
from native_items import build_result
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static.companions.test_child_protocol import decode, OUTPUT
from static.test_mall_sister_face_reset_pending_20261126 import temp_write_guard, WRITES

EVIDENCE = {}


def loaded_sources():
    paths = {Path(module.__file__).resolve() for module in list(sys.modules.values())
             if getattr(module, '__file__', None)
             and Path(module.__file__).suffix == '.py'
             and Path(module.__file__).resolve().is_relative_to(ROOT)}
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


class FirstBluePaidLearningTests(unittest.TestCase):
    def test_1083201_purchase_immediate_learning_exact_replays_and_cold_relogin(self):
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
        self.assertFalse(any(item.template_id == 1083201 for item in proposed.items))
        proposed.children['children'].append(child_adoption.new_child(
            dict(name='首本验证', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020060, now=int(store.wall_clock()), career=5))
        child_care.settle(proposed.children, int(store.wall_clock()))
        proposed.wallets['qingmei_tokens'] = 1000
        store._commit(proposed)
        mall._restore()
        initial_primary = session.profile['primary'][:5]
        initial_wallets = deepcopy(store.state.wallets)

        def freeze(current):
            current_mall = current.active[2]
            return (deepcopy(current_mall.store.state), current_mall.store.path.read_bytes(),
                    deepcopy(current_mall.items.bag.items), deepcopy(current.profile))

        opened = session.handle_request(0x37de, roles.partner_request(
            0x37de, actor, struct.pack('>BQI', 1, 0, 6001)))
        ack, = [p for p in opened if roles.op(p) == 0x37dd and p[12] == 1]
        self.assertEqual(int.from_bytes(ack[25:29], 'big', signed=True), 0)
        purchase_raw = roles.partner_request(
            0x37de, actor, struct.pack('>BQIiI', 2, 0, 6001, 8598, 1))
        paid = session.handle_request(0x37de, purchase_raw)
        ack, = [p for p in paid if roles.op(p) == 0x37dd and p[12] == 2]
        self.assertEqual(int.from_bytes(ack[-4:], 'big', signed=True), 0)
        self.assertEqual(store.state.wallets, dict(initial_wallets, qingmei_tokens=0))
        book, = [item for item in store.state.items if item.template_id == 1083201]
        self.assertEqual((book.count, book.flags & 1), (1, 1))
        purchase_token = 'market:' + session.market.nonce + ':' + hashlib.sha256(purchase_raw).hexdigest()
        line, = store._receipt_lines(store.state.receipts[purchase_token])
        self.assertEqual((line['product_id'], line['template_id'], line['quantity'],
                          line['currency'], line['unit_price'], line['purchase_limit']),
                         ('market.shelf.8598', 1083201, 1, 'qingmei_tokens', 1000, 1))
        EVIDENCE['purchase'] = dict(item=1083201, shop=6001, shelf=8598, result=0,
            source_guid=book.guid, position=book.position, count=1, binding=book.flags & 1,
            currency='qingmei_tokens', balance_before=1000, balance_after=0,
            receipt_token=purchase_token, receipt_line=line, request_hex=purchase_raw.hex(),
            request_sha256=hashlib.sha256(purchase_raw).hexdigest())

        callback = 701
        use_raw = roles.partner_request(0x3e80, actor,
            struct.pack('>BBHBIHHHi', 3, 2, book.position, 0, 0, 1, 0, 0, callback))
        before_wallets = deepcopy(store.state.wallets)
        packets = session.handle_request(0x3e80, use_raw)
        ack, = [p for p in packets if roles.op(p) == 0x3e81]
        self.assertEqual(ack, build_result(3, 0, 1083201, callback))
        self.assertFalse(any(item.template_id == 1083201 for item in store.state.items))
        self.assertEqual(store.state.children['skills']['entries'], [[20101, 0, 0]])
        self.assertEqual(store.state.children['skills']['collect_value'], 10)
        self.assertEqual(store.state.achievements['counters']['2711'], 1)
        self.assertEqual(store.state.wallets, before_wallets)
        self.assertEqual(session.profile['primary'][:5], [value + 1 for value in initial_primary])
        decoded = []
        for mid, value in ((child_protocol.SKILL_LEARN_SYNC, 20101),
                           (child_protocol.SKILL_COLLECTION_SYNC, 10)):
            packet, = [p for p in packets if roles.op(p) == mid]
            cpu, error, length = decode(mid, packet[12:])
            self.assertEqual((error, length, cpu.read(OUTPUT, 4)), (0, 4, value))
            decoded.append(dict(opcode=hex(mid), error=error, value=value))
        use_token = session.gifts._request_token(use_raw)
        self.assertIn(use_token, store.state.receipts)
        EVIDENCE['learning'] = dict(item=1083201, skill=20101, result=0,
            next_routed_request_after_paid_purchase=True, source_guid=book.guid,
            count_before=1, count_after=0, collection=10, achievement_2711=1,
            wallets_unchanged=True, primary_delta=[1] * 5, decoded_syncs=decoded,
            receipt_token=use_token, request_hex=use_raw.hex(),
            request_sha256=hashlib.sha256(use_raw).hexdigest())

        before = freeze(session)
        with patch('child_skill_books.learn', side_effect=AssertionError('replay must not learn again')):
            replayed = session.handle_request(0x3e80, use_raw)
        ack, = [p for p in replayed if roles.op(p) == 0x3e81]
        self.assertEqual(ack, build_result(3, 0, 1083201, callback))
        self.assertEqual(freeze(session), before)
        full, = [p for p in replayed if roles.op(p) == child_protocol.FULL_SYNC]
        self.assertEqual(full, child_protocol.build_full(store.state.children))
        self.assertFalse(any(roles.op(p) in (child_protocol.SKILL_LEARN_SYNC,
                                           child_protocol.SKILL_COLLECTION_SYNC) for p in replayed))
        EVIDENCE['learning_exact_replay'] = dict(result=0, same_raw_request=True,
            same_session_nonce=True, learn_not_called=True, current_full_sync=True,
            state_disk_bag_profile_unchanged=True,
            disk_sha256=hashlib.sha256(before[1]).hexdigest())

        with patch.object(store, 'purchase_cart', side_effect=AssertionError('replay must not purchase again')):
            replayed_purchase = session.handle_request(0x37de, purchase_raw)
        ack, = [p for p in replayed_purchase if roles.op(p) == 0x37dd and p[12] == 2]
        self.assertEqual(int.from_bytes(ack[-4:], 'big', signed=True), 0)
        self.assertEqual(freeze(session), before)
        EVIDENCE['purchase_exact_replay_after_learning'] = dict(result=0,
            same_raw_request=True, purchase_not_called=True, consumed_book_not_recreated=True,
            state_disk_bag_profile_unchanged=True)

        persisted = deepcopy(store.state)
        primary = session.profile['primary'][:5]
        session.close()
        cold = fixture.fresh()
        self.addCleanup(cold.close)
        fixture.login(cold)
        fixture.select(cold, role)
        restored = cold.active[2].store
        self.assertNotEqual(cold.session_nonce, session.session_nonce)
        for field in ('children', 'items', 'wallets', 'achievements', 'receipts'):
            self.assertEqual(getattr(restored.state, field), getattr(persisted, field))
        self.assertEqual(cold.profile['primary'][:5], primary)
        limit, = [row for row in cold.market.limit_rows() if row['shelf_id'] == 8598]
        self.assertEqual((limit['bought'], limit['refresh']), (1, 0))
        packet, = cold.handle_request(child_protocol.FULL_REQ,
            roles.partner_request(child_protocol.FULL_REQ, actor, b'\0'))
        cpu, error, length = decode(child_protocol.FULL_SYNC, packet[12:])
        self.assertEqual((error, length), (0, len(packet) - 12))
        self.assertEqual((cpu.read(OUTPUT + 0x547d, 4), cpu.read(OUTPUT + 0x5481, 4),
                          cpu.read(OUTPUT + 0x5485, 4)), (10, 1, 20101))
        EVIDENCE['cold_relogin'] = dict(actual_fresh_login_select=True, new_session_nonce=True,
            children_items_wallets_achievements_receipts_equal=True, primary_equal=True,
            purchase_limit_bought=1, purchase_limit_refresh=0, decoded_collection=10,
            decoded_skill_count=1, decoded_skill_ids=[20101], original_decoder_error=error,
            cross_session_nonce_exact_replay_tested=False)


def main():
    sys.addaudithook(temp_write_guard)
    loaded_before = loaded_sources()
    began, started = datetime.now().astimezone().isoformat(), time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FirstBluePaidLearningTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after, loaded_after = identities(), loaded_sources()
    loaded_drifts = {name: dict(before=value, after=loaded_after.get(name))
                     for name, value in loaded_before.items() if loaded_after.get(name) != value}
    stable = BEFORE_IMPORTS == after and not loaded_drifts
    report = dict(schema='child-first-blue-paid-learning-runtime-20261126-v1',
        started_at=began, finished_at=datetime.now().astimezone().isoformat(),
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3),
        source_hashes_before=BEFORE_IMPORTS, source_hashes_after=after, sources_stable=stable,
        loaded_source_hashes_before_test=loaded_before, loaded_source_hashes_after_test=loaded_after,
        loaded_source_drifts=loaded_drifts,
        newly_loaded_sources={name: value for name, value in loaded_after.items() if name not in loaded_before},
        source_capture_note='列出的既有输入在业务模块导入前及测试后哈希；已加载本地Python源在测试前后哈希。新增延迟加载源仅记录加载后身份，不冒称加载前已锁定。',
        failures=[dict(test=str(t), traceback=trace) for t, trace in result.failures],
        errors=[dict(test=str(t), traceback=trace) for t, trace in result.errors],
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE,
        production_changed=False, formal_role_read=False, formal_role_write=False,
        fixture='既有临时160级角色；new_child/settle创建合法师妹；仅起始1000青梅资金为fixture，书与技能均经真实路由生成。',
        prior_regressions_rerun=False, manually_modified_inventory_or_skills=False,
        boundaries='原同会话nonce覆盖购买与学习各一次精确重放；新nonce冷重登只核持久化与原FULL解码。容量两项不执行。')
    target = Path(tempfile.mkdtemp(prefix='child_first_blue_paid_learning_')) / 'runtime.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() and stable else 1


if __name__ == '__main__':
    raise SystemExit(main())
