"""经脉补偿及经纬导入专项；所有事务仅写独立临时目录。"""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import family_drunk_mail_protocol as mail
import jingwei_items
import meridian_item_compensation as compensation
import native_inventory_store
import native_jingwei
from native_cultivation import Cultivation
from native_family_drunk_mail import FamilyDrunkMail
from native_item_effects import ItemEffects
from native_items import Inventory, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static.ling_jingwei.build_item_rules import audit

ACTOR = 281475032260659
NOW = 1795564800
OBSERVATIONS = {}


class MeridianFiveAgentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='meridian_five_agents_20261125_')
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'temporary_role.json'
        self.events = []
        self.role = dict(actor_id=ACTOR, name='经脉专项临时角色', career=5, level=160)
        self.attach()

    def attach(self):
        effect = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, save_path=self.path,
            bag=Inventory([], (), effect), equipment=(),
            transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'meridian-isolated', self.emit, catalog=self.catalog,
                         wallets=dict(points=1000000, bound_points=1000000, score=0, bound_silver=0))
        self.store = self.mall.store
        self.store.wall_clock = lambda: NOW
        self.engine = Cultivation(self.mall, self.role, 'meridian-isolated', self.emit,
                                  adapters={'jingwei': native_jingwei})
        coordinator = SimpleNamespace(social=SimpleNamespace(gift_inbox=lambda now: []))
        self.mailbox = FamilyDrunkMail(coordinator, self.mall, self.role, self.emit)

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def seed(self, *rows, progress=None):
        draft = deepcopy(self.store.state)
        for tid, count, flags in rows:
            self.store._deliver(draft, Offer(f'meridian.fixture.{tid}', tid, 1, 'points', 0, flags), count)
        if progress is not None:
            draft.cultivation['jingwei'] = deepcopy(progress)
        self.store._commit(draft)
        self.mall._restore()

    def packet(self, mid, body, owner=ACTOR):
        return struct.pack('>IIQQI', 28 + len(body), mid, 1, owner, mid) + body

    def use(self, item, count, callback):
        body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, count, 0, 0, callback)
        return self.packet(0x3e80, body)

    def use_error(self, raw):
        packets = self.engine.handle_item_use(raw)
        result = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        return struct.unpack_from('>i', result, 13)[0], packets

    def mail_send(self, mid, row=None, mode=None, owner=ACTOR):
        body = bytes(20) if row is None else struct.pack('>iQQ', 0, 0, row['id'])
        if mode is not None:
            body += struct.pack('>i', mode)
        return self.mailbox.handle_request(mid, self.packet(mid, body, owner))

    def disk_failure(self, source, target):
        if Path(target) == self.store.path:
            raise OSError('meridian fixture: interrupted atomic replacement')
        return self.atomic_replace(source, target)

    def assert_unchanged(self, state, saved):
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def assert_reload_matches(self, state):
        expected = deepcopy(state)
        expected.items.sort(key=lambda item: item.position)
        self.attach()
        self.assertEqual(self.store.state, expected)

    def test_all_420_original_item_rules_and_capacity_rejection_are_pure(self):
        rows = json.loads((ROOT / 'static/ling_jingwei/item_rows.json').read_text(encoding='utf-8'))
        rules = jingwei_items.item_rules()
        self.assertEqual(len(rows), 420)
        self.assertEqual(len(rules), len(rows))
        quotes = 0
        for row in rows:
            tid = row['id']
            rule = rules[str(tid)]
            self.assertEqual(audit(row), rule)
            for flags in (0, 1):
                item = NormalItem(tid, 100, rule['max_batch'], 0, flags=flags)
                role = dict(self.role, level=max(130, rule['min_level']), inventory=[asdict(item)])
                progress = {}
                plan = jingwei_items.quote_import_item(role, progress, tid, item.count, flags, guid=100)
                self.assertEqual(plan['progress']['bag'], {str(rule['piece_id']): item.count})
                self.assertEqual(plan['consumes'], [dict(guid=100, count=item.count)])
                self.assertEqual(plan['materials'], [])
                self.assertEqual(progress, {})
                self.assertEqual(role['inventory'], [asdict(item)])
                quotes += 1
        role = dict(self.role, inventory=[asdict(NormalItem(45002801, 100, 2, 0, flags=1))])
        for progress, count, flags, guid in (({'bag': {'2801': 65535}}, 1, 1, 100),
                ({}, 3, 1, 100), ({}, 1, 0, 100), ({}, 1, 1, 101),
                ({}, 0, 1, 100), ({}, True, 1, 100), ({}, 10000, 1, 100)):
            old_role, old_progress = deepcopy(role), deepcopy(progress)
            with self.assertRaises(ValueError):
                jingwei_items.quote_import_item(role, progress, 45002801, count, flags, guid=guid)
            self.assertEqual((role, progress), (old_role, old_progress))
        OBSERVATIONS['original_rules'] = dict(items=420, bound_and_unbound_quotes=quotes, rejected_cases=7)

    def test_jingwei_exact_guid_batch_disk_rollback_replay_and_reload(self):
        self.seed((45002801, 5, 1), (45002801, 4, 0))
        clicked = next(i for i in self.store.state.items if i.flags == 1)
        other = next(i for i in self.store.state.items if i.flags == 0)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertLess(self.use_error(self.use(clicked, 6, 10))[0], 0)
        self.assert_unchanged(before, saved)
        raw = self.use(clicked, 3, 11)
        self.atomic_replace = native_inventory_store.atomic_replace
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=self.disk_failure):
            self.assertLess(self.use_error(raw)[0], 0)
        self.assert_unchanged(before, saved)
        self.assertEqual(self.use_error(raw)[0], 0)
        self.assertEqual(self.store.state.cultivation['jingwei']['bag'], {'2801': 3})
        self.assertEqual(next(i for i in self.store.state.items if i.guid == clicked.guid).count, 2)
        self.assertEqual(next(i for i in self.store.state.items if i.guid == other.guid), other)
        self.assertEqual(self.store.state.wallets, before.wallets)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.use_error(raw)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        committed = deepcopy(self.store.state)
        self.assert_reload_matches(committed)
        self.assertEqual(self.use_error(raw)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        OBSERVATIONS['jingwei_transaction'] = dict(piece_id=2801, imported=3, clicked_remaining=2,
            other_remaining=4, disk_failure_rolled_back=True, replay_after_reload_no_debit=True)

    def test_next_jingwei_quantity_boundary_preserves_source_on_failure(self):
        self.seed((45002801, 2, 1), progress={'bag': {'2801': 65534}})
        clicked = self.store.state.items[0]
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertLess(self.use_error(self.use(clicked, 2, 20))[0], 0)
        self.assert_unchanged(before, saved)
        self.assertEqual(self.use_error(self.use(clicked, 1, 21))[0], 0)
        self.assertEqual(self.store.state.cultivation['jingwei']['bag'], {'2801': 65535})
        remaining = next(i for i in self.store.state.items if i.guid == clicked.guid)
        self.assertEqual(remaining.count, 1)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertLess(self.use_error(self.use(remaining, 1, 22))[0], 0)
        self.assert_unchanged(before, saved)
        self.assert_reload_matches(before)
        OBSERVATIONS['next_quantity_boundary'] = dict(before=65534, batch_two_rejected=True,
            single_reaches=65535, full_rejected_without_consumption=True, reload_matches=True)

    def test_compensation_rewards_match_original_rows_and_mail_survives_reload(self):
        evidence = json.loads((ROOT / 'static/mall/retired_item_compensation_verified_20261120.json').read_text(encoding='utf-8'))
        for name in ('item_source', 'reward_source', 'reward_plain'):
            source = evidence[name]
            self.assertEqual(sha256((ROOT / source['path']).read_bytes()).hexdigest(), source['sha256'])
        for row in evidence['rules']:
            rule = compensation.RULES[row['id']]
            reward = row['reward']
            self.assertEqual(rule.mail_template, row['item']['retirement']['iDelRewardMailID'])
            if rule.reward_item:
                self.assertEqual((reward['m_nItemIdArray'], reward['m_nItemNumArray'], reward['m_nItemBindArray']),
                                 ([rule.reward_item], [rule.rate], [1]))
            else:
                self.assertEqual((reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray']), ([1], [rule.rate]))
        self.seed(*[(tid, 3, 1) for tid in compensation.RULES], (1083911, 1, 0))
        before = deepcopy(self.store.state)
        packets = self.mail_send(mail.LIST_REQ)
        self.assertIn(mail.LIST_RSP, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertFalse(self.store.state.items)
        rows = list(compensation.incoming(self.store.state.meridian_compensation_mail, ACTOR))
        self.assertEqual(len(rows), 6)
        initial_ids = [r['id'] for r in rows]
        for row in rows:
            self.assertIn(mail.READ_RSP, [int.from_bytes(p[4:8], 'big') for p in self.mail_send(mail.READ_REQ, row)])
            mode = mail.CLAIM_ITEMS if row['attachments'] else mail.CLAIM_MONEY
            self.assertIn(mail.claim_result(row['id']), self.mail_send(mail.CLAIM_REQ, row, mode))
        self.assertEqual(self.store.state.wallets['bound_silver'], 118000)
        self.assertEqual({i.template_id: (i.count, i.flags) for i in self.store.state.items},
                         {1083004: (3, 1), 18020005: (3, 1)})
        committed = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        self.assert_reload_matches(committed)
        reloaded = list(compensation.incoming(self.store.state.meridian_compensation_mail, ACTOR))
        self.assertEqual([r['id'] for r in reloaded], initial_ids)
        for row in reloaded:
            mode = mail.CLAIM_ITEMS if row['attachments'] else mail.CLAIM_MONEY
            self.assertEqual(self.mail_send(mail.CLAIM_REQ, row, mode), [mail.claim_result(row['id'])])
        self.assert_unchanged(committed, saved)
        OBSERVATIONS['compensation_rewards'] = dict(materials=6, bound_silver=118000,
            bound_scrolls=3, bound_xiuwei_pills=3, stable_ids=True, repeated_claim_no_reward=True, reload_matches=True)

    def test_compensation_recovery_and_claim_failure_are_atomic(self):
        self.seed((1083911, 2, 1), (1083921, 3, 1))
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.atomic_replace = native_inventory_store.atomic_replace
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=self.disk_failure):
            self.assertIn(mail.mail_list([], error=-1), self.mail_send(mail.LIST_REQ))
        self.assert_unchanged(before, saved)
        self.mail_send(mail.LIST_REQ)
        rows = list(compensation.incoming(self.store.state.meridian_compensation_mail, ACTOR))
        money_row = next(r for r in rows if not r['attachments'])
        item_row = next(r for r in rows if r['attachments'])
        draft = deepcopy(self.store.state)
        draft.wallets['bound_silver'] = compensation.MAX_BOUND_SILVER - 19999
        self.store._commit(draft)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertIn(mail.claim_result(money_row['id'], -1), self.mail_send(mail.CLAIM_REQ, money_row, mail.CLAIM_MONEY))
        self.assertEqual(self.mail_send(mail.CLAIM_REQ, money_row, mail.CLAIM_MONEY, owner=ACTOR + 1), [])
        self.assert_unchanged(before, saved)
        draft = deepcopy(self.store.state)
        draft.wallets['bound_silver'] = compensation.MAX_BOUND_SILVER - 20000
        self.store._commit(draft)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=self.disk_failure):
            self.assertIn(mail.claim_result(money_row['id'], -1), self.mail_send(mail.CLAIM_REQ, money_row, mail.CLAIM_MONEY))
        self.assert_unchanged(before, saved)
        self.assertIn(mail.claim_result(money_row['id']), self.mail_send(mail.CLAIM_REQ, money_row, mail.CLAIM_MONEY))
        self.assertEqual(self.store.state.wallets['bound_silver'], compensation.MAX_BOUND_SILVER)
        draft = deepcopy(self.store.state)
        for position in range(draft.bag_slots):
            draft.items.append(NormalItem(1002385, draft.next_guid, 1, position, flags=1))
            draft.next_guid += 1
        self.store._commit(draft)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertIn(mail.claim_result(item_row['id'], -1), self.mail_send(mail.CLAIM_REQ, item_row, mail.CLAIM_ITEMS))
        self.assert_unchanged(before, saved)
        draft = deepcopy(self.store.state)
        draft.items.pop()
        self.store._commit(draft)
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=self.disk_failure):
            self.assertIn(mail.claim_result(item_row['id'], -1), self.mail_send(mail.CLAIM_REQ, item_row, mail.CLAIM_ITEMS))
        self.assert_unchanged(before, saved)
        self.assert_reload_matches(before)
        self.assertIn(mail.claim_result(item_row['id']), self.mail_send(mail.CLAIM_REQ, item_row, mail.CLAIM_ITEMS))
        self.assertEqual([(i.count, i.flags) for i in self.store.state.items if i.template_id == 1083004], [(3, 1)])
        OBSERVATIONS['compensation_failures'] = dict(recovery_disk_rollback=True, money_disk_rollback=True,
            item_disk_rollback=True, full_bag_keeps_mail=True, cap_overflow_keeps_mail=True,
            exact_cap_succeeds=True, foreign_actor_rejected=True, reload_retry_succeeds=True)

    def test_next_compensation_batch_split_preserves_every_reward(self):
        self.seed((1083921, 10000, 1), (450041001, 50001, 0), (1002385, 2, 1))
        self.mail_send(mail.LIST_REQ)
        records = self.store.state.meridian_compensation_mail
        self.assertEqual([(r['item'], r['count']) for r in records],
                         [(1083921, 9999), (1083921, 1), (450041001, 50000), (450041001, 1)])
        compensation.validate(records)
        self.assertEqual([(i.template_id, i.count) for i in self.store.state.items], [(1002385, 2)])
        rows = list(compensation.incoming(records, ACTOR))
        self.assertEqual(len({r['id'] for r in rows}), 4)
        before = deepcopy(self.store.state)
        self.assert_reload_matches(before)
        for row in rows:
            self.assertIn(mail.claim_result(row['id']), self.mail_send(mail.CLAIM_REQ, row, mail.CLAIM_ITEMS))
        counts = {tid: sum(i.count for i in self.store.state.items if i.template_id == tid)
                  for tid in (1083004, 18020005, 1002385)}
        self.assertEqual(counts, {1083004: 10000, 18020005: 50001, 1002385: 2})
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        self.mail_send(mail.LIST_REQ)
        self.assert_unchanged(before, saved)
        self.assert_reload_matches(before)
        OBSERVATIONS['next_compensation_batch'] = dict(source_counts=[10000, 50001],
            mail_counts=[9999, 1, 50000, 1], delivered=counts, unique_ids=True, reload_matches=True)


if __name__ == '__main__':
    write_report = '--report' in sys.argv
    if write_report:
        sys.argv.remove('--report')
    started = time.monotonic()
    program = unittest.main(exit=False)
    result = program.result
    if write_report:
        source_paths = ('meridian_item_compensation.py', 'jingwei_items.py', 'native_cultivation.py',
                        'native_family_drunk_mail.py', 'static/ling_jingwei/item_use_rules.json',
                        'static/ling_jingwei/item_rows.json', 'static/mall/test_meridian_five_agents_20261125.py')
        report = dict(schema='mall-meridian-five-agents-20261125-v1', specialty='meridian',
            production_modules_edited=[], changed_files=['static/mall/test_meridian_five_agents_20261125.py',
                'static/mall/meridian_five_agents_20261125.json'],
            shared_game_restarted=False, formal_role_files_written=False,
            isolation='TemporaryDirectory; real Mall, PurchaseStore, Cultivation, FamilyDrunkMail; empty external gift inbox',
            subagent_status='No subagent spawning tool is exposed in this task; no extra chats were created.',
            result=dict(success=result.wasSuccessful(), tests_run=result.testsRun,
                failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
                errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
                elapsed_seconds=round(time.monotonic() - started, 3)),
            observations=OBSERVATIONS,
            production_defects_reproduced=[],
            source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in source_paths},
            verification_command="& 'E:\\Python315\\python.exe' -B static/mall/test_meridian_five_agents_20261125.py --report -v",
            initial_baseline=dict(tests_run=7, passed=5, errors=2,
                command="& 'E:\\Python315\\python.exe' -B -m unittest static.ling_jingwei.test_jingwei_items static.test_career_session_integration.CareerSessionTests.test_mall_jingwei_batch_import_through_role_coordinator static.mall.test_activity_ticket_recycling.ActivityTicketRecyclingTests.test_six_retired_materials_pay_original_compensation_once_via_system_mail -v",
                passed_end_to_end='CareerSessionTests.test_mall_jingwei_batch_import_through_role_coordinator',
                errors_detail=[dict(test='test_current_420_original_item_rules_and_clicked_card',
                    cause='ModuleNotFoundError: build_item_rules when loaded as unittest module'),
                    dict(test='test_six_retired_materials_pay_original_compensation_once_via_system_mail',
                    cause='Fixture changes only version=205 on current save; newer fields cause Invalid purchase schema fields')]),
            integration_advice=[
                dict(file='static/ling_jingwei/test_jingwei_items.py', line=40,
                    advice='Use from static.ling_jingwei.build_item_rules import audit for module-based unittest execution.'),
                dict(file='static/mall/test_activity_ticket_recycling.py', line=178,
                    advice='For current compensation verification keep current schema version. Test v205 migration separately with actual v205 field whitelist, not version-only downgrade.')],
            next_scope_checks=dict(jingwei_quantity_cap='Executed: 65534 + 2 rejects; +1 reaches 65535; next +1 rejects without debit.',
                compensation_mail_split='Executed: 10000 scroll-source and 50001 pill-source split into 9999/1 and 50000/1; rewards and reload match.'))
        report_path = ROOT / 'static/mall/meridian_five_agents_20261125.json'
        with report_path.open('x', encoding='utf-8') as output:
            json.dump(report, output, ensure_ascii=False, indent=2)
            output.write('\n')
        print(report_path)
    raise SystemExit(0 if result.wasSuccessful() else 1)
