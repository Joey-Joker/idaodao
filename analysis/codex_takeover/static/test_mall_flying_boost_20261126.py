"""一飞冲天原规则与生产失败反馈；完整会话，仅临时角色。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

import native_gifts
from native_mall_catalog import CatalogError, MallCatalog
from native_purchase_store import Offer
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static import test_native_gifts as gift_wire
from static import test_native_mall as mall_wire

ITEM = 9554053
PRODUCT = 1976
NOTICE = '一飞冲天的等级直升及配套奖励规则尚未接通，道具已保留。'
REASON = 'flying_boost_consumer_pending'
REPORT = CORE / 'static/mall/flying_boost_20261126.json'
OBSERVATIONS = {}


class FlyingBoostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.raw = json.loads((CORE / 'static/gifts/item_gift_rows.json').read_bytes())

    def enter(self, level=104):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=level)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        # Explicit test delivery is not an enabled production acquisition source.
        proposed = deepcopy(store.state)
        store._deliver(proposed, Offer('fixture.flying.9554053', ITEM, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        return case, session

    def request(self, session, sequence=610, *, actor=None, batch=1, callback=73):
        source = next(item for item in session.active[2].store.state.items if item.template_id == ITEM)
        raw = gift_wire.request(sequence, source.position,
                                session.role['actor_id'] if actor is None else actor, batch=batch)
        return raw[:-4] + struct.pack('>i', callback)

    def assert_unchanged(self, case, session, request, expected_opcodes=(0x1343, 0x3e81)):
        store = session.active[2].store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        role_path = case.root / 'offline_roles.json'
        role_saved = role_path.read_bytes()
        role = deepcopy(session.role)
        bag = dict(session.active[2].items.bag.items)
        with patch.object(store, '_commit', side_effect=AssertionError('Pending use attempted persistence')) as commit:
            result = session.handle_request(0x3e80, request)
        self.assertEqual([roles.op(packet) for packet in result], list(expected_opcodes))
        for packet in result:
            self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
        if expected_opcodes:
            self.assertIn(NOTICE.encode('utf-8'), result[0])
            self.assertEqual(struct.unpack_from('>BiIi', result[-1], 12),
                             (request[28], -120008, ITEM, struct.unpack('>i', request[-4:])[0]))
        self.assertEqual(store.state, before)
        self.assertEqual(session.active[2].items.bag.items, bag)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(role_path.read_bytes(), role_saved)
        self.assertEqual(session.role, role)
        self.assertEqual(commit.call_count, 0)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == ITEM), 1)
        self.assertTrue(store.path.is_relative_to(case.root))
        return result

    def test_original_row_runtime_snapshot_and_placeholder_contract(self):
        pending = json.loads((CORE / 'static/mall/current_item_use_pending_store245_house_blueprint_checkout_20261121.json').read_bytes())
        row, = [row for row in pending['items'] if row['id'] == ITEM]
        original = self.raw['items'][str(ITEM)]
        self.assertEqual(row['script'], original['other_effect'])
        self.assertEqual(original['other_effect'], 'ExecActorDirectLevelup(1) LuaAddActorExp(1)')
        self.assertEqual((original['min_level'], original['max_level'], original['batch_max'],
                          original['use_num'], original['reward_id'], original['use_rewards']),
                         (1, 104, 1, 1, 0, []))
        self.assertIn('CanExecActorDirectLevelup(1)', original['condition'])
        self.assertIn('LuaCanAddActorXiuwei(1)', original['condition'])
        snapshot = Path(self.raw['source'])
        matches = []
        with snapshot.open(encoding='utf-8-sig') as stream:
            for number, line in enumerate(stream, 1):
                if str(ITEM) not in line:
                    continue
                data = json.loads(line).get('payload', {})
                if isinstance(data, dict):
                    matches.extend((number, candidate) for candidate in data.get('rows', [])
                                   if candidate.get('id') == ITEM)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0][1], original)
        script = (CORE / 'static/companions/common_scripts/Common_164135335.lua').read_text(encoding='utf-8-sig')
        self.assertIn('function ExecActorDirectLevelup(...)\n    return 0\nend', script)
        self.assertIn('function LuaAddActorExp(exp)\nend', script)
        self.assertIn('function LuaCanAddActorXiuwei(xiuwei)\n    return false\nend', script)
        self.assertEqual(script.count('function LuaCanAddActorXiuwei('), 2)
        OBSERVATIONS['original_consumer'] = dict(source=str(snapshot), runtime_snapshot_line=matches[0][0],
            runtime_snapshot_exact_row_matches=True, item=original, direct_levelup_body='return 0',
            add_exp_body='empty', duplicate_xiuwei_predicate_definitions=2,
            last_xiuwei_predicate_body='return false', server_runtime_rule_recovered=False)

    def test_acquisition_sources_and_checkout_batch_rejection_are_atomic(self):
        products = [row for row in self.catalog.products.values()
                    if any(item['template_id'] == ITEM for item in row['items'])]
        self.assertEqual([row['id'] for row in products], [PRODUCT])
        product, = products
        self.assertEqual((product['price'], product['currency_id'], product['bound'],
                          product['off_sell'], product['personal_limit_count']), (9800, 0, 1, 1, 1))
        row = dict(commodity_id=PRODUCT, count=1, price=9800, price_type=0)
        with self.assertRaisesRegex(CatalogError, '^scripted_or_unknown_condition$'):
            self.catalog.quote(row, level=104)
        market = json.loads((CORE / 'static/market/market_catalog.json').read_bytes())
        def exact_references(value):
            if isinstance(value, dict):
                return sum(exact_references(x) for x in value.values())
            if isinstance(value, list):
                return sum(exact_references(x) for x in value)
            return int(type(value) is int and value == ITEM)
        self.assertEqual(exact_references(market), 0)
        fixed_sources = []
        for source in self.raw['items'].values():
            if f'AddGoods({ITEM},' in source['other_effect'].replace(' ', ''):
                fixed_sources.append(source['id'])
        self.assertEqual(fixed_sources, [])
        case, session = self.enter()
        store = session.active[2].store
        saved = store.path.read_bytes()
        before = deepcopy(store.state)
        rows = [[(PRODUCT, 1, 9800, 0)], [(10645, 1, 500, 1), (PRODUCT, 1, 9800, 0)],
                [(PRODUCT, 1, 9800, 0), (10645, 1, 500, 1)]]
        for index, items in enumerate(rows):
            raw = mall_wire.request(items, tick=650 + index, actor=session.role['actor_id'])
            for _ in range(2):
                packets = session.handle_request(0x3a6b, raw)
                result, = [p for p in packets if roles.op(p) == 0x3a6c]
                self.assertEqual(struct.unpack_from('>i', result, 12)[0], -68520)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
        OBSERVATIONS['acquisition'] = dict(mall_products=[product], market_exact_numeric_references=0,
            literal_AddGoods_sources=fixed_sources, scope='Current mall/market catalogs and retained item scripts only.',
            checkout_attempts=6, mixed_orderings=2, error=-68520,
            reason='scripted_or_unknown_condition', all_state_and_save_bytes_unchanged=True)

    def test_production_top_level_returns_pending_feedback_at_all_level_boundaries(self):
        cases = []
        for level in (1, 104, 105):
            case, session = self.enter(level)
            self.assertNotIn(str(ITEM), session.gifts.catalog['items'])
            self.assertNotIn(str(ITEM), session.gifts.catalog['unsupported'])
            self.assertIs(type(session.gifts).handle_request, native_gifts.Gifts.handle_request)
            raw = self.request(session)
            for _ in range(2):
                self.assert_unchanged(case, session, raw)
            rejections = [entry[1] for entry in case.events if entry[0] == ('item_use_rejected',)
                          and entry[1].get('reason') == REASON]
            self.assertEqual(rejections, [dict(actor=session.role['actor_id'], template_id=ITEM, reason=REASON)] * 2)
            cases.append(dict(level=level, attempts=2, response_opcodes=['0x1343', '0x3E81'],
                              result=-120008, callback=73, rejection_events=len(rejections), item_preserved=True,
                              role_and_inventory_files_unchanged=True, receipt_created=False))
        OBSERVATIONS['production_top_level'] = cases

    def test_production_cold_relogin_and_exact_retransmission_do_not_consume(self):
        case, session = self.enter()
        raw = self.request(session)
        source = next(i for i in session.active[2].store.state.items if i.template_id == ITEM)
        replies = []
        for _ in range(2):
            replies.append(self.assert_unchanged(case, session, raw)[-1])
        session = case.fresh()
        case.login(session)
        role, = session.roles.roles
        case.select(session, role)
        loaded = next(i for i in session.active[2].store.state.items if i.template_id == ITEM)
        self.assertEqual(loaded, source)
        for _ in range(2):
            replies.append(self.assert_unchanged(case, session, raw)[-1])
        self.assertEqual(replies, [replies[0]] * 4)
        self.assertEqual(session.role['level'], 104)
        OBSERVATIONS['production_cold_reload'] = dict(original_packet_reused=True, attempts=4,
            same_source_guid_and_flags=True, level=104, save_and_role_bytes_unchanged_per_request=True,
            response_opcodes=['0x1343', '0x3E81'], result=-120008, callback=73,
            result_bytes_equal_before_and_after_reload=True,
            semantic='Pending request re-evaluated; no success receipt exists to replay.')

    def test_production_foreign_owner_is_rejected_without_writes(self):
        case, session = self.enter()
        raw = self.request(session, actor=session.role['actor_id'] + 1)
        self.assert_unchanged(case, session, raw, [])
        self.assertFalse(any(entry[0] == ('item_use_rejected',)
                             and entry[1].get('reason') == REASON for entry in case.events))
        with self.assertRaisesRegex(ValueError, '^foreign gift request owner$'):
            session.gifts.handle_request(0x3e80, raw)
        self.assert_unchanged(case, session, self.request(session, sequence=611))
        OBSERVATIONS['production_foreign_owner'] = dict(top_level_response=[],
            direct_gifts_error='foreign gift request owner', top_level_rejected_before_pending_guard=True,
            subsequent_owner_request_has_feedback=True, source_and_role_preserved=True)


if __name__ == '__main__':
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FlyingBoostTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if '--write-evidence' in sys.argv:
        data = json.loads(REPORT.read_bytes())
        data['verification'] = dict(tested_at=datetime.now().astimezone().isoformat(),
            command='E:/Python315/python.exe -B static/test_mall_flying_boost_20261126.py --write-evidence',
            tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            passed=result.wasSuccessful(), seconds=round(time.perf_counter() - started, 3),
            observations=OBSERVATIONS, test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            live_saves_used=False, shared_service_restarted=False)
        REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
