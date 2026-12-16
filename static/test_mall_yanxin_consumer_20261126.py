"""衍心卷原规则、实际终端和失败原子性；仅系统临时角色。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import native_xinfa
import xinfa_catalog as catalog
from native_purchase_store import Offer
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static.mall.emulate_empty_actor import CPU, OUTPUT

SCROLLS = (151102, 151202)
FRAGMENTS = (151103, 151203)
NOTICE = '衍心规则尚待核实，本次未消耗卷轴。'
REPORT = ROOT / 'static/mall/yanxin_consumer_20261126.json'
BACKUP = ROOT / 'backups/mall_six_agents_20261125/yanxin_consumer_20261126/manifest.json'
OBSERVATIONS = {}


def request(mid, actor, body, sequence):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


def stock(session, template):
    return sum(item.count for item in session.active[2].store.state.items if item.template_id == template)


class YanxinConsumerTests(unittest.TestCase):
    def enter(self, items=(), level=150):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=level)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        proposed = deepcopy(store.state)
        # Fixture delivery establishes test stock, not an enabled acquisition.
        for template, count in items:
            store._deliver(proposed, Offer('fixture.yanxin', template, count, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        self.assertTrue(store.path.is_relative_to(case.root))
        return case, session

    def cold(self, case):
        session = case.fresh()
        case.login(session)
        role, = session.roles.roles
        case.select(session, role)
        return session

    def unchanged(self, case, session, packet, *, no_commit=False):
        store = session.active[2].store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        role_path = case.root / 'offline_roles.json'
        role_saved = role_path.read_bytes()
        role = deepcopy(session.role)
        bag = dict(session.active[2].items.bag.items)
        if no_commit:
            with patch.object(store, '_commit', side_effect=AssertionError('Unexpected pending commit')):
                replies = session.handle_request(int.from_bytes(packet[4:8], 'big'), packet)
        else:
            replies = session.handle_request(int.from_bytes(packet[4:8], 'big'), packet)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(role_path.read_bytes(), role_saved)
        self.assertEqual(session.role, role)
        self.assertEqual(session.active[2].items.bag.items, bag)
        for reply in replies:
            self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        return replies

    def combine_reply(self, replies, template, count, error=0):
        reply, = [p for p in replies if roles.op(p) == 0x457f]
        self.assertEqual(struct.unpack_from('>iii', reply, 12), (error, template, count))
        self.assertEqual(CPU(reply[12:]).run(0x38ff400), (0, 12))

    def test_original_rules_and_pending_do_not_establish_original_odds(self):
        pending = json.loads((ROOT / 'static/mall/current_item_use_pending_store245_house_blueprint_checkout_20261121.json').read_bytes())
        records = [row for row in pending['items'] if row['id'] in SCROLLS]
        self.assertEqual({row['id'] for row in records}, set(SCROLLS))
        self.assertTrue(all(row['status'] == 'yanxin_scroll_consumer_pending' for row in records))
        xml = (ROOT / 'static/xinfa/Data.Table.Acupoint.XinFa2HuajuanTable_1033864416.xml').read_text(encoding='utf-8-sig')
        source_rows = []
        for template, fragment in zip(SCROLLS, FRAGMENTS):
            row, = [r for r in catalog.rows('XinFa2HuajuanTable') if catalog.integer(r, 'm_nHuajuanItemID') == template]
            line, = [line for line in xml.splitlines() if f'm_nHuajuanItemID="{template}"' in line]
            original = dict(re.findall(r'([A-Za-z0-9_]+)="([^"]*)"', line))
            for key in ('m_nHuajuanItemID', 'm_nHuajuanCostNum', 'm_nFragmentItemID',
                        'm_nFragmentExchangeNum', 'm_nShopItemID', 'm_nHuajuanType'):
                self.assertEqual(row[key], original[key])
            self.assertEqual((catalog.integer(row, 'm_nFragmentItemID'), catalog.integer(row, 'm_nFragmentExchangeNum')), (fragment, 100))
            self.assertEqual(catalog.integer(row, 'm_nHuajuanCostNum'), 1)
            source_rows.append(row)
        self.assertFalse(any(catalog.integer(row, 'm_nItemID') in SCROLLS for row in catalog.rows('XinFaExchangeTable')))
        candidates = {}
        for table, field, groups in (('XinFa2ChengwuEfficiencyTable', 'm_nChengwuQualityGroup', (3502, 3602)),
                                     ('XinFa2NingxinAttrPoolTable', 'm_nNingxinQualityGroup', (3302, 3402))):
            selected = [r for r in catalog.rows(table) if catalog.integer(r, field) in groups]
            self.assertTrue(selected)
            fields = sorted({key for row in selected for key in row})
            self.assertFalse(any(word in key.lower() for key in fields for word in ('weight', 'probability', 'chance')))
            candidates[table] = dict(rows=len(selected), fields=fields)
        draft = (ROOT / 'xinfa_tengxin.py').read_text(encoding='utf-8-sig')
        self.assertIn('offline-xinfa-tengxin-uniform-original-candidates-v1', draft)
        self.assertNotIn('xinfa_tengxin import quote', (ROOT / 'native_xinfa.py').read_text(encoding='utf-8-sig'))
        OBSERVATIONS['original_rules'] = dict(pending_records=records, scroll_rows=source_rows,
            candidate_table_scope=candidates, potential_exchange_rows_for_scrolls=0,
            local_uniform_planner_is_not_production=True, original_odds_recovered=False,
            milestone_rows=catalog.rows('XinFa2MilestoneTable'))

    def test_production_combine_same_session_replay_and_cold_inventory(self):
        case, session = self.enter(((151103, 205), (151203, 105)))
        store = session.active[2].store
        original_wallets = deepcopy(store.state.wallets)
        original_progress = deepcopy(store.state.cultivation)
        observed = []
        for index, (template, fragment, count) in enumerate(((151102, 151103, 2), (151202, 151203, 1))):
            packet = request(0x457e, session.role['actor_id'], struct.pack('>ii', template, count), 800 + index)
            cpu = CPU(packet[28:])
            self.assertEqual(cpu.run(0x38f3320), (0, 8))
            self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT + 4, 4)), (template, count))
            self.combine_reply(session.handle_request(0x457e, packet), template, count)
            self.assertEqual((stock(session, fragment), stock(session, template)), (5, count))
            self.combine_reply(self.unchanged(case, session, packet, no_commit=True), template, count)
            self.assertTrue(all(item.flags == 1 for item in store.state.items if item.template_id == template))
            observed.append(dict(scroll=template, fragment=fragment, spent=100 * count, result_count=count, remainder=5,
                                 result_bound=True, exact_same_session_retry_no_duplicate=True))
        self.assertEqual(store.state.wallets, original_wallets)
        self.assertEqual(store.state.cultivation, original_progress)
        session = self.cold(case)
        self.assertEqual([stock(session, tid) for tid in (*SCROLLS, *FRAGMENTS)], [2, 1, 5, 5])
        OBSERVATIONS['combine'] = dict(cases=observed, cold_inventory_preserved=True,
            native_request_decoder='0x38F3320', native_response_decoder='0x38FF400',
            retry_scope='Successful exact retries verified within one session; cold reload verifies saved inventory.')

    def test_combine_failures_preserve_materials_and_failed_write_can_retry(self):
        case, session = self.enter(((151103, 100), (151203, 100)))
        actor = session.role['actor_id']
        invalid = ((151102, 0), (151202, -1), (151102, 2), (151202, 2), (151103, 1), (151202, 65536))
        for sequence, (template, count) in enumerate(invalid, 820):
            packet = request(0x457e, actor, struct.pack('>ii', template, count), sequence)
            self.combine_reply(self.unchanged(case, session, packet), template, 0, -120008)
        for index, template in enumerate(SCROLLS):
            packet = request(0x457e, actor, struct.pack('>ii', template, 1), 840 + index)
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated yanxin write failure')) as write:
                self.combine_reply(self.unchanged(case, session, packet), template, 0, -120008)
            write.assert_called_once()
            self.combine_reply(session.handle_request(0x457e, packet), template, 1)
            self.combine_reply(self.unchanged(case, session, packet, no_commit=True), template, 1)
        OBSERVATIONS['combine_failure_atomicity'] = dict(invalid_cases=len(invalid), failed_writes=2,
            state_bag_wallet_history_and_files_preserved=True, same_packet_retry_after_failed_write_succeeds=True)

    def test_production_tengxin_guard_preserves_scrolls_after_cold_relogin(self):
        case, session = self.enter(((151102, 2), (151202, 2)))
        packets = [request(0x456c, session.role['actor_id'], struct.pack('>Hii', 0, template, 1), 860 + index)
                   for index, template in enumerate(SCROLLS)]
        for cold in (False, True):
            if cold:
                session = self.cold(case)
            for template, packet in zip(SCROLLS, packets):
                for _ in range(2):
                    replies = self.unchanged(case, session, packet, no_commit=True)
                    self.assertEqual([roles.op(p) for p in replies], [0x1343, 0x456d])
                    self.assertIn(NOTICE.encode('utf-8'), replies[0])
                    self.assertEqual(struct.unpack_from('>iHi', replies[1], 12), (-120008, 0, 0))
                    self.assertEqual(struct.unpack_from('>i', replies[1], len(replies[1]) - 4)[0], template)
                    self.assertEqual(CPU(replies[1][12:]).run(0x3985f80), (0, len(replies[1]) - 12))
        for template in SCROLLS:
            command = dict(mid=0x456c, position=0, item_id=template, count=1)
            plan = native_xinfa.quote(dict(level=150, quest_states={'61951': 4}), {}, command, 0)
            self.assertEqual(plan['progress'], {})
            self.assertNotIn('materials', plan)
        OBSERVATIONS['production_tengxin'] = dict(entry='CareerSession -> Cultivation -> native_xinfa.quote',
            request='0x456C', response='0x456D', result=-120008, notice=NOTICE, calls=8,
            original_packets_reused_after_cold_login=True, no_commit_attempt=True,
            physical_scrolls_wallets_progress_history_bag_and_role_files_unchanged=True,
            pure_quote_with_original_level_and_quest_also_pending=True,
            native_response_decoder='0x3985F80', produced_new_hearts=0)

    def test_original_shop_source_does_not_enable_a_runtime_scroll_exchange(self):
        source = json.loads((ROOT / 'static/mall/yanxin_scroll_shop_original_20261120.json').read_bytes())
        self.assertEqual(source['shop'], 4439)
        self.assertEqual(len(source['source_shelves']), 9)
        by_id = {row['dwID']: row for row in source['source_shelves']}
        self.assertEqual((by_id[42801]['dwItemID'], by_id[42800]['dwItemID']), FRAGMENTS)
        self.assertFalse(any(row['dwItemID'] in SCROLLS for row in source['source_shelves']))
        case, session = self.enter(((151102, 1), (151202, 1)))
        market = session.market
        self.assertNotIn('4439', market.catalog['shops'])
        self.assertFalse(market.allowed_shop(4439))
        self.assertEqual(market.stocks(4439), [])
        outputs = [key for key, row in market.catalog['shelves'].items() if row['item_id'] in SCROLLS]
        inputs = [key for key, row in market.catalog['shelves'].items()
                  if any(any(tid in cost['cost_param2'] for tid in SCROLLS) for cost in row['costs'])]
        self.assertEqual((outputs, inputs), ([], []))
        actor = session.role['actor_id']
        opened = request(0x37de, actor, struct.pack('>BQI', 1, 0, 4439), 880)
        reply, = self.unchanged(case, session, opened, no_commit=True)
        self.assertEqual(roles.op(reply), 0x37dd)
        self.assertEqual(struct.unpack_from('>i', reply, 25)[0], -1)
        for sequence, shelf in enumerate((42801, 42800), 881):
            packet = request(0x37de, actor, struct.pack('>BQIiI', 2, 0, 4439, shelf, 1), sequence)
            replies = self.unchanged(case, session, packet, no_commit=True)
            reply, = [p for p in replies if roles.op(p) == 0x37dd and p[12] == 2]
            self.assertLess(struct.unpack_from('>i', reply, len(reply) - 4)[0], 0)
        OBSERVATIONS['shop'] = dict(shop=4439, original_shelf_count=9, runtime_present=False,
            huajuan_shop_item_ids=[42801, 42800], huajuan_shop_items_are_fragments=list(FRAGMENTS),
            original_shop_is_acquisition_not_scroll_consumption=True,
            runtime_scroll_output_shelves=outputs, runtime_scroll_material_shelves=inputs,
            production_open_error=-1, rejected_purchase_attempts=2, all_state_and_files_unchanged=True)

    def test_held_parent_gifts_deliver_real_scrolls(self):
        case, session = self.enter(((2491892, 1), (2491891, 1)))
        now = [100.]
        session.gifts.clock = lambda: now[0]
        # Fixed ticket exercises an established pool branch; it infers no odds.
        session.gifts.randbelow = lambda stop: 0
        for sequence, template in enumerate((2491892, 2491891), 900):
            item = next(i for i in session.active[2].store.state.items if i.template_id == template)
            packet = gifts.request(sequence, item.position, session.role['actor_id'])
            self.assertEqual(gifts.error(session.handle_request(0x3e80, packet)), 0)
            now[0] += 1
        self.assertEqual([stock(session, tid) for tid in SCROLLS], [1, 1])
        self.assertTrue(all(item.flags == 1 for item in session.active[2].store.state.items if item.template_id in SCROLLS))
        session = self.cold(case)
        self.assertEqual([stock(session, tid) for tid in SCROLLS], [1, 1])
        OBSERVATIONS['held_gifts'] = dict(gifts=[2491892, 2491891], scrolls=list(SCROLLS), counts=[1, 1],
            bound=True, cold_inventory_preserved=True, purchase_enabled=False,
            fixture_note='Parent gifts injected only into temporary save; production gift opening unchanged.')

    def test_completed_original_hearts_still_reach_pending_guard(self):
        from jingmai_catalog import node_tables
        from xinfa_nodes import full_current_topology, selected_topology, topology
        from xinfa_tengxin import check_gates

        case, session = self.enter(((151102, 1), (151202, 1)))
        store = session.active[2].store
        proposed = deepcopy(store.state)
        old_bag = {}
        cases = []
        for position, (template, heart) in enumerate(zip(SCROLLS, (501, 516))):
            maximum = max(catalog.integer(row, 'm_nCycle') for row in catalog.rows('XinFaTuPoTable')
                          if catalog.integer(row, 'm_nID') == heart)
            row = dict(id=heart, cycle=maximum, level=0, exp=0)
            channel = selected_topology(row)
            row['node_levels'] = {f'{channel}:{node}': max(level for group, level in node_tables()[0]
                if group == catalog.integer(place, 'm_nAcupointGroup'))
                for (tid, node), place in topology().items() if tid == channel}
            self.assertTrue(full_current_topology(row))
            definition, = [entry for entry in catalog.rows('XinFa2UpgradeTable')
                           if catalog.integer(entry, 'm_nXinfaID') == heart]
            scroll, = [entry for entry in catalog.rows('XinFa2HuajuanTable')
                       if catalog.integer(entry, 'm_nHuajuanItemID') == template]
            self.assertEqual(definition['m_nAllowedHuajuanType'], scroll['m_nHuajuanType'])
            old_bag[str(position)] = row
            cases.append(dict(scroll=template, source_heart=heart, position=position,
                              max_cycle=maximum, topology=channel, full_nodes=len(row['node_levels'])))
        proposed.cultivation['xinfa']['bag'] = old_bag
        store._commit(proposed)
        session.active[2]._restore()
        # Quest completion is supplied only to the pure-role contract, not saved
        # or invented as a completed production quest for this temporary actor.
        supplied_role = dict(session.role, quest_states={'61951': 4})
        self.assertEqual(check_gates(supplied_role), dict(min_level=150, quest_id=61951, quest_finished_state=4))
        for row in cases:
            command = dict(mid=0x456c, position=row['position'], item_id=row['scroll'], count=1)
            plan = native_xinfa.quote(supplied_role, proposed.cultivation['xinfa'], command, 0)
            self.assertEqual(plan['progress'], proposed.cultivation['xinfa'])
            self.assertNotIn('materials', plan)
        session = self.cold(case)
        self.assertEqual(session.active[2].store.state.cultivation['xinfa']['bag'], old_bag)
        for row in cases:
            packet = request(0x456c, session.role['actor_id'],
                             struct.pack('>Hii', row['position'], row['scroll'], 1), 920 + row['position'])
            replies = self.unchanged(case, session, packet, no_commit=True)
            self.assertEqual([roles.op(p) for p in replies], [0x1343, 0x456d])
            self.assertEqual(struct.unpack_from('>iHi', replies[1], 12), (-120008, row['position'], 0))
            self.assertIn(NOTICE.encode('utf-8'), replies[0])
        OBSERVATIONS['completed_source_hearts'] = dict(cases=cases,
            real_persisted_max_cycle_full_topology_sources=True, cold_loaded_sources_match=True,
            original_scroll_type_matches=True, pure_role_level_and_quest_gate_satisfied=True,
            production_quest_completion_fabricated=False, pure_and_runtime_quote_both_pending=True,
            no_commit_attempt=True, source_hearts_scrolls_and_files_unchanged=True)

    def test_potential_exchange_cannot_consume_scrolls_for_a_real_learned_heart(self):
        case, session = self.enter(((151102, 1), (151202, 1)))
        store = session.active[2].store
        proposed = deepcopy(store.state)
        proposed.cultivation['xinfa']['bag'] = {'0': dict(id=501, cycle=0, level=0, exp=0)}
        store._commit(proposed)
        session.active[2]._restore()
        calls = 0
        for cold in (False, True):
            if cold:
                session = self.cold(case)
            for sequence, template in enumerate(SCROLLS, 930):
                item = next(row for row in session.active[2].store.state.items if row.template_id == template)
                body = (struct.pack('>Hi', 0, template) + struct.pack('>iHi', 1, 1, item.position)
                        + struct.pack('>iii', 0, 0, 0))
                packet = request(0x459f, session.role['actor_id'], body, sequence)
                for _ in range(2):
                    replies = self.unchanged(case, session, packet, no_commit=True)
                    reply, = replies
                    self.assertEqual(roles.op(reply), 0x45a0)
                    self.assertEqual(struct.unpack_from('>iHi', reply, 12), (-120008, 0, 0))
                    calls += 1
        rejected = [entry[1]['error'] for entry in case.events if entry[0] == ('cultivation_rejected',)
                    and entry[1].get('mid') == 0x459f]
        self.assertEqual(rejected, ['该物品不能为此心法兑换潜修值'] * calls)
        OBSERVATIONS['potential_exchange_boundary'] = dict(request='0x459F', response='0x45A0',
            learned_heart=501, templates=list(SCROLLS), calls=calls, result=-120008,
            exact_replay_before_and_after_cold_login=True, no_commit_attempt=True,
            exact_rejection='该物品不能为此心法兑换潜修值', materials_hearts_wallets_and_files_unchanged=True)


if __name__ == '__main__':
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(YanxinConsumerTests))
    if '--write-evidence' in sys.argv:
        data = json.loads(REPORT.read_bytes())
        before = json.loads(BACKUP.read_bytes())['readonly_sources']
        after = [dict(path=row['path'], sha256=hashlib.sha256((ROOT / row['path']).read_bytes()).hexdigest()) for row in before]
        data['verification'] = dict(tested_at=datetime.now().astimezone().isoformat(), tests_run=result.testsRun,
            failures=len(result.failures), errors=len(result.errors), passed=result.wasSuccessful(),
            seconds=round(time.perf_counter() - started, 3),
            command='E:/Python315/python.exe -B static/test_mall_yanxin_consumer_20261126.py --write-evidence',
            test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), observations=OBSERVATIONS,
            production_consumer_methods_replaced=False, live_saves_used=False, shared_service_restarted=False)
        data['source_snapshots'] = after
        data['source_drift'] = [dict(path=old['path'], before=old['sha256'], after=new['sha256'],
            edited_by_this_task=False) for old, new in zip(before, after) if old['sha256'] != new['sha256']]
        data['verification']['test_errors'] = [dict(test=test.id(), traceback=trace) for test, trace in [*result.failures, *result.errors]]
        REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
