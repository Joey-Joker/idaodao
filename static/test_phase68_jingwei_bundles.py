"""四种经纬补给包：真实开盒、指定GUID导入与完整临时角色冷登录。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from jingwei_protocol import data
from native_items import build_used, build_result
from native_mall_catalog import MallCatalog
from static import test_phase66_lianwu_bundles as shared
from static import test_phase67_retired_appraisal_bundles as session_fixture
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase68_jingwei_bundles_baseline_20261201.json'
STAR = 45002801


class JingweiBundleRules(unittest.TestCase):
    connect = shared.LianwuBundleTests.connect
    test_each_failed_open_save_rolls_back_and_retries = shared.LianwuBundleTests.test_both_failed_saves_roll_back_then_retry
    test_original_level_batch_slots_and_exact_cooldowns = shared.LianwuBundleTests.test_original_level_batch_slots_and_exact_cooldowns
    test_eight_source_silver_exact_caps_and_one_over = shared.LianwuBundleTests.test_all_wallet_exact_capacity_and_one_over
    test_strict_scripts_all_five_lifetimes_and_unrelated_guards = shared.LianwuBundleTests.test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards
    test_sixteen_binding_default_single_openings_wire_and_cold = shared.LianwuBundleTests.test_all_16_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase68_jingwei_rules_')
        self.addCleanup(temp.cleanup)
        self.root, self.wall, self.mono, self.events = Path(temp.name), [1796011200.], [100.], []

    def test_four_original_rules_five_rows_and_all_3604_previous_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 5)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
            self.assertNotIn(key, self.rules['unsupported'])
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)


class JingweiBundleSessions(unittest.TestCase):
    packet = session_fixture.RetiredAppraisalSessions.packet
    cold = session_fixture.RetiredAppraisalSessions.cold
    unchanged = session_fixture.RetiredAppraisalSessions.unchanged
    enter = session_fixture.RetiredAppraisalSessions.enter

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, level=160):
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.role['level'] = level
        session, mall = self.enter(fixture)
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=1000000000, bound_silver=0, xiuwei=0)
        mall.store._commit(base)
        mall._restore()
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags=1, batch=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 100 + flags:032x}')
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        fixture.tick += 1
        raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        count = self.baseline['expected_rules'][str(box)]['grants'][0]['count']
        star, = [i for i in mall.store.state.items if i.template_id == STAR]
        self.assertEqual((star.count, star.flags), (count, 1))
        return star

    def use_request(self, fixture, item, count):
        fixture.tick += 1
        return request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=count, indices=(), amounts=())

    def import_star(self, fixture, session, mall, count, *, item=None, raw=None):
        from native_jingwei_catalog import tables
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == STAR)
        raw = raw or self.use_request(fixture, item, count)
        amount = count or 1
        expected = deepcopy(before)
        progress = deepcopy(before.cultivation['jingwei'])
        boards = progress.setdefault('boards', [])
        existing = {b['id'] for b in boards}
        rows = sorted(tables()['ChessBoardCfgTable'], key=lambda r: int(r['iId']))
        for row in rows:
            board = int(row['iId'])
            if board not in existing and not int(row['iLocked']) and int(row['iOpenLv']) <= fixture.role['level']:
                boards.append(dict(id=board, slots=[0] * 25))
        bag = progress.setdefault('bag', {})
        bag['2801'] = bag.get('2801', 0) + amount
        expected.cultivation['jingwei'] = progress
        expected.items = [i for i in before.items if i.guid != item.guid]
        if item.count > amount:
            expected.items.append(replace(item, count=item.count - amount))
        command = dict(action='import_chess', template_id=STAR, guid=item.guid, callback=99)
        if amount > 1:
            command['count'] = amount
        responses = [data(progress), build_used(STAR, amount, int(bool(item.flags & 1))), build_result(3, 0, STAR, 99)]
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + b'jingwei' + bytes([0]) + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='jingwei', command=command, response=[p.hex() for p in responses])
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        for response in responses:
            self.assertIn(response, replies)
        self.assertTrue(all(p == responses[0] for p in replies if int.from_bytes(p[4:8], 'big') == 0x19FC))
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, expected, saved)
        return raw

    def test_sixteen_flows_both_bindings_default_single_partial_then_cold_full_import(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        star = self.open_source(fixture, session, mall, base, box, flags, batch)
                        session, mall = self.cold(fixture, session, mall)
                        self.import_star(fixture, session, mall, 3)
                        remaining = next(i for i in mall.store.state.items if i.template_id == STAR)
                        self.assertEqual((remaining.guid, remaining.count), (star.guid, star.count - 3))
                        session, mall = self.cold(fixture, session, mall)
                        self.import_star(fixture, session, mall, remaining.count)
                        self.assertFalse(any(i.template_id == STAR for i in mall.store.state.items))
                        self.assertEqual(mall.store.state.cultivation['jingwei']['bag']['2801'], star.count)
                        session, mall = self.cold(fixture, session, mall)
                        cases += 1
        self.assertEqual(cases, 16)
        session.close()

    def test_each_source_import_save_failure_same_byte_retry_and_complete_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                item = self.open_source(fixture, session, mall, base, box)
                raw = self.use_request(fixture, item, 3)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase68 isolated import save failure')):
                    self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                self.unchanged(mall, before, saved)
                self.import_star(fixture, session, mall, 3, raw=raw)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_four_real_source_counts_exact_65535_and_one_over_preserve_whole_state(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    item = self.open_source(fixture, session, mall, base, box)
                    draft = deepcopy(mall.store.state)
                    # 明确已有棋子库进度夹具，不作为本次礼包导入量。
                    draft.cultivation['jingwei']['bag'] = {'2801': 65535 - item.count + extra}
                    mall.store._commit(draft)
                    mall._restore()
                    if extra:
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertLess(result(session.handle_request(0x3E80, self.use_request(fixture, item, item.count))), 0)
                        self.unchanged(mall, before, saved)
                    else:
                        self.import_star(fixture, session, mall, item.count)
                        self.assertEqual(mall.store.state.cultivation['jingwei']['bag']['2801'], 65535)
                    session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_real_star_split_selected_guid_default_batch_and_invalid_requests(self):
        fixture, session, mall, base = self.make_fixture()
        item = self.open_source(fixture, session, mall, base, self.baseline['candidate_ids'][0])
        draft = deepcopy(mall.store.state)
        # 只拆分开盒得到的原30颗，不增加数量或改变绑定。
        draft.items = [replace(i, count=5) if i.guid == item.guid else i for i in draft.items]
        position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items})
        selected = replace(item, guid=draft.next_guid, position=position, count=item.count - 5)
        draft.next_guid += 1
        draft.items.append(selected)
        mall.store._commit(draft)
        mall._restore()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        invalid = [request(tick=9000, slot=selected.position, actor=fixture.actor, batch=selected.count + 1, indices=(), amounts=()),
                   request(tick=9001, slot=selected.position, actor=fixture.actor, batch=10000, indices=(), amounts=()),
                   request(tick=9002, slot=selected.position, actor=fixture.actor, batch=1, indices=(0,), amounts=(1,)),
                   request(tick=9003, slot=selected.position, actor=fixture.actor, batch=1, action=7, indices=(), amounts=())]
        for raw in invalid:
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
        self.import_star(fixture, session, mall, 0, item=selected)
        other = next(i for i in mall.store.state.items if i.guid == item.guid)
        self.assertEqual(other, replace(item, count=5))
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_original_130_level_boundary_through_fresh_character_sessions(self):
        for level in (129, 130):
            with self.subTest(level=level):
                fixture, session, mall, base = self.make_fixture(level=level)
                item = self.open_source(fixture, session, mall, base, self.baseline['candidate_ids'][0])
                if level == 129:
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertLess(result(session.handle_request(0x3E80, self.use_request(fixture, item, 1))), 0)
                    self.unchanged(mall, before, saved)
                else:
                    self.import_star(fixture, session, mall, 1)
                session, mall = self.cold(fixture, session, mall)
                session.close()


if __name__ == '__main__':
    unittest.main()
