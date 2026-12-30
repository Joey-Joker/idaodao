"""1801033 原奖残页进入原生师妹心法修炼；仅使用临时角色档。"""
from copy import deepcopy
from datetime import datetime
from functools import partial
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

import child_adoption
import child_care
import child_protocol as protocol
import child_skill_progression as progression
from gift_catalog import load_catalog
from native_children import NativeChildren
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as wire

READY = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase38_READY_20261129.json'
REPORT = ROOT / 'static/mall/phase38_child_pages_consumers_20261129.json'
LOG = REPORT.with_suffix('.log')
SOURCE = 1801033
CASES = ((0, 1084401, 40101), (1, 1084402, 40201))
EVIDENCE = dict(opens=[], upgrades=[], rejections=[], replays=[], cold_loads=[])
WRITES = set()


def skill_request(skill, tick, attempts=1):
    body = struct.pack('>2i', skill, attempts)
    return struct.pack('>IIIIQI', 28 + len(body), protocol.SKILL_UPGRADE_REQ,
                       0, tick, wire.ACTOR, protocol.SKILL_UPGRADE_REQ) + body


class Phase38ChildPagesConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not READY.is_file() or not json.loads(READY.read_bytes())['ready']:
            raise RuntimeError('Phase38 尚未 READY，不执行依赖新注册的业务测试')
        cls.catalog = MallCatalog()
        cls.rule = load_catalog()['items'][str(SOURCE)]
        if cls.rule['mode'] != 'native_cached_random':
            raise AssertionError('1801033 必须使用实际生产注册的 cached consumer')
        cls.ranks, _ = progression.rules()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='phase38_child_pages_')
        self.addCleanup(temporary.cleanup)
        self.temp_root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog = self.catalog
        self.case.gifts = dict(items={str(SOURCE): deepcopy(self.rule)}, unsupported={})
        self.role = dict(wire.ROLE, level=160)
        self.enterContext(patch('native_mall.PurchaseStore',
            partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def children(self, mall):
        return NativeChildren(mall, self.role,
            lambda event, **fields: self.case.events.append((event, fields)))

    def prepare(self, label, skill, boxes):
        self.case.root = self.temp_root / label
        self.case.root.mkdir()
        mall = self.case.attach([NormalItem(SOURCE, 5, boxes, 7, flags=1)])
        proposed = deepcopy(mall.store.state)
        proposed.children['children'].append(child_adoption.new_child(
            dict(name='残页师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020038, now=int(mall.store.wall_clock()), career=5))
        child_care.settle(proposed.children, int(mall.store.wall_clock()))
        # 已学会首阶及初始资金是临时前置；所有残页均从实际源盒开出。
        proposed.children['skills'].update(entries=[[skill, 0, 0]], collect_value=39)
        proposed.wallets.update(silver=3_000_000, bound_silver=42000)
        mall.store._commit(proposed)
        mall._restore()
        return mall, self.case.handler_for(mall, self.role), self.children(mall)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256,
                deepcopy(mall.items.bag.effect_handler.ready_at))

    def open_page(self, mall, gifts, branch, page, tick):
        source, = [item for item in mall.store.state.items if item.template_id == SOURCE]
        raw = wire.request(tick=tick, slot=source.position, batch=1)
        before = deepcopy(mall.store.state)
        gifts.randbelow = Mock(return_value=branch)
        packets = gifts.handle_request(0x3e80, raw)
        ack, = [packet for packet in packets if wire.op(packet) == 0x3e81]
        self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
        gifts.randbelow.assert_called_once_with(2)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == SOURCE),
                         source.count - 1)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == page),
                         sum(i.count for i in before.items if i.template_id == page) + 1)
        self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == page))
        for field in ('wallets', 'children', 'achievements'):
            self.assertEqual(getattr(mall.store.state, field), getattr(before, field))
        EVIDENCE['opens'].append(dict(source=SOURCE, branch=branch, reward=page,
            reward_count=1, bound=True, request_sha256=hashlib.sha256(raw).hexdigest()))
        return raw

    def ack(self, packets, status=0):
        packet, = [p for p in packets if wire.op(p) == protocol.SKILL_UPGRADE_RSP]
        result, count = struct.unpack_from('>2i', packet, 12)
        outcomes = list(struct.iter_unpack('>5i', packet[20:]))
        self.assertEqual((result, count), (status, len(outcomes)))
        return outcomes

    def train(self, mall, children, raw, skill, page, roll, expected):
        before = deepcopy(mall.store.state)
        with patch('native_children.randbelow', return_value=roll) as draw, \
                patch('child_skill_progression.upgrade', wraps=progression.upgrade) as consumer, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assertEqual(self.ack(children.handle_request(protocol.SKILL_UPGRADE_REQ, raw)),
                             [expected])
            draw.assert_called_once_with(10000)
            consumer.assert_called_once()
            commit.assert_called_once()
        first = self.ranks[skill]
        self.assertEqual((first[2], first[3], first[4]), (6, 600000, [[page, 1]]))
        expected_wallets = dict(before.wallets, silver=before.wallets['silver'] - 600000)
        self.assertEqual(mall.store.state.wallets, expected_wallets)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == page),
                         sum(i.count for i in before.items if i.template_id == page) - 1)
        self.assertEqual(mall.store.state.children['skills']['entries'],
                         [[expected[3], expected[4], 0]])
        self.assertEqual(mall.store.state.children['skills']['collect_value'],
                         before.children['skills']['collect_value'] + (1 if expected[3] != skill else 0))
        token = 'child.skill.' + hashlib.sha256(raw).hexdigest()
        self.assertEqual(set(mall.store.state.receipts) - set(before.receipts), {token})
        line, = mall.store.state.receipts[token]['lines']
        self.assertEqual((line['template_id'], line['pack_count'], line['currency'],
                          line['unit_price'], line['quantity']), (page, 1, 'silver', 600000, 1))
        for field in ('gift_pity', 'ready_at', 'cultivation', 'cultivation_history'):
            self.assertEqual(getattr(mall.store.state, field), getattr(before, field))
        self.assertEqual(mall.items.bag.items, {(i.container, i.position): i for i in mall.store.state.items})
        EVIDENCE['upgrades'].append(dict(page=page, original_skill=skill,
            consumed_pages=1, consumed_silver=600000, outcome=expected, token=token))

    def reject(self, mall, children, raw, reason, *, rolls=()):
        before = self.snapshot(mall)
        with patch('native_children.randbelow', side_effect=rolls) as draw:
            self.assertEqual(self.ack(children.handle_request(protocol.SKILL_UPGRADE_REQ, raw), -120008), [])
            self.assertEqual(draw.call_args_list, [call(10000) for _ in rolls])
        self.assertEqual(self.case.events[-1][0], 'child_skill_progress_rejected')
        self.assertEqual(self.case.events[-1][1]['reason'], reason)
        self.assertEqual(self.snapshot(mall), before)
        EVIDENCE['rejections'].append(dict(reason=reason, status=-120008,
            unchanged_state_bag_file_digest_and_cooldown=True, discarded_rolls=list(rolls)))

    def replay(self, mall, children, gifts, opened, trained, stage):
        before = self.snapshot(mall)
        with patch('native_children.randbelow', side_effect=AssertionError('心法重放不能重抽')), \
                patch('child_skill_progression.upgrade', side_effect=AssertionError('心法重放不能再消费')), \
                patch.object(mall.store, '_commit', side_effect=AssertionError('重放不能再次保存')):
            gifts.randbelow = Mock(side_effect=AssertionError('开盒重放不能重新发页'))
            for raw in opened:
                ack, = [p for p in gifts.handle_request(0x3e80, raw) if wire.op(p) == 0x3e81]
                self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
            for raw in trained:
                self.assertEqual(self.ack(children.handle_request(protocol.SKILL_UPGRADE_REQ, raw)), [])
        self.assertEqual(self.snapshot(mall), before)
        EVIDENCE['replays'].append(dict(stage=stage, open_requests=len(opened),
            upgrade_requests=len(trained), unchanged_state_bag_file_digest_and_cooldown=True))

    def cold_replay(self, mall, opened, trained):
        before = self.snapshot(mall)
        expected = deepcopy(mall.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷读档不能写回')):
            loaded = self.case.attach()
        self.assertIsNot(loaded.store, mall.store)
        self.assertEqual(loaded.store.state, expected)
        self.assertEqual(loaded.store.path.read_bytes(), before[2])
        self.assertEqual(loaded.store.persisted_sha256, before[3])
        self.replay(loaded, self.children(loaded), self.case.handler_for(loaded, self.role),
                    opened, trained, 'cold_store_same_request_identity')
        EVIDENCE['cold_loads'].append(dict(full_state_equal=True,
            save_bytes_equal=True, fresh_purchase_store=True, login_session_tested=False))

    def test_both_original_pages_train_exact_costs_skill_cold_save_and_hot_cold_replay(self):
        for branch, page, skill in CASES:
            with self.subTest(page=page):
                mall, gifts, children = self.prepare(f'train-{page}', skill, 2)
                opened = [self.open_page(mall, gifts, branch, page, tick) for tick in (10, 11)]
                first, second = skill_request(skill, 20), skill_request(skill, 21)
                self.train(mall, children, first, skill, page, 5000, (0, skill, 2, skill, 2))
                self.train(mall, children, second, skill, page, 9000, (0, skill, 4, skill + 1, 0))
                self.assertEqual(mall.store.state.items, [])
                self.assertEqual(mall.store.state.wallets['silver'], 1800000)
                self.replay(mall, children, gifts, opened, (first, second), 'hot_after_rank_changed')
                self.cold_replay(mall, opened, (first, second))

    def test_consumed_page_silver_and_original_breakthrough_gate_reject_without_mutation(self):
        for branch, page, skill in CASES:
            with self.subTest(page=page):
                mall, gifts, children = self.prepare(f'guards-{page}', skill, 5)
                self.open_page(mall, gifts, branch, page, 10)
                self.train(mall, children, skill_request(skill, 20), skill, page,
                           5000, (0, skill, 2, skill, 2))
                self.reject(mall, children, skill_request(skill, 21), '升级师妹心法所需材料不足')
                for tick in range(30, 34):
                    self.open_page(mall, gifts, branch, page, tick)
                proposed = deepcopy(mall.store.state)
                proposed.wallets['silver'] = 599999
                mall.store._commit(proposed)
                mall._restore()
                self.reject(mall, children, skill_request(skill, 40), '升级师妹心法所需碎银不足')
                proposed = deepcopy(mall.store.state)
                proposed.wallets['silver'] = 3000000
                gate = skill + 4
                self.assertEqual(self.ranks[gate][3:6], [800000, [[page, 4]], [[1083004, 1]]])
                # 仅设置合法突破边界，不声称从首阶逐级修炼至第五阶。
                proposed.children['skills']['entries'] = [[gate, 0, 0]]
                proposed.children['skills']['collect_value'] = sum(self.ranks[s][6] for s in range(skill, gate + 1))
                mall.store._commit(proposed)
                mall._restore()
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == page), 4)
                self.reject(mall, children, skill_request(gate, 41), '请先突破当前师妹心法等级')

    def test_native_save_failure_discards_rank_collection_and_receipt_then_same_packet_retries(self):
        for branch, page, skill in CASES:
            with self.subTest(page=page):
                mall, gifts, children = self.prepare(f'rollback-{page}', skill, 2)
                opened = [self.open_page(mall, gifts, branch, page, tick) for tick in (10, 11)]
                first, retry = skill_request(skill, 20), skill_request(skill, 21)
                self.train(mall, children, first, skill, page, 5000, (0, skill, 2, skill, 2))
                with patch('native_purchase_store._replace_purchase_bytes',
                           side_effect=OSError('phase38 child page disk full')) as failed_save:
                    self.reject(mall, children, retry, 'phase38 child page disk full', rolls=(9000,))
                    failed_save.assert_called_once()
                self.train(mall, children, retry, skill, page, 0, (0, skill, 1, skill, 3))
                self.assertEqual(mall.store.state.items, [])
                self.assertEqual(mall.store.state.children['skills']['collect_value'], 39)
                self.replay(mall, children, gifts, opened, (first, retry), 'hot_after_failed_rank_proposal')
                self.cold_replay(mall, opened, (first, retry))


def main():
    temp_root = Path(tempfile.gettempdir()).resolve()

    def write_guard(event, args):
        paths = ()
        if event == 'open':
            path, mode, flags = args
            if isinstance(mode, str) and any(c in mode for c in 'wax+') or flags & (
                    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                paths = (path,)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            paths = args[:1]
        elif event in ('os.rename', 'os.replace'):
            paths = args[:2]
        for path in paths:
            if isinstance(path, (str, bytes, os.PathLike)):
                resolved = Path(os.fsdecode(path)).resolve()
                if resolved not in (REPORT, LOG) and not resolved.is_relative_to(temp_root):
                    raise PermissionError('Phase38 仅可写分配报告与系统临时目录：' + str(resolved))
                WRITES.add(str(resolved))

    sys.addaudithook(write_guard)
    paths = ['native_children.py', 'child_skill_progression.py', 'child_protocol.py',
             'native_purchase_store.py', 'gift_cached_random_rules.py', 'gift_catalog.py',
             'career_session.py', 'static/companions/child_skill_progression_original_20261119.json',
             'static/gifts/item_gift_rows.json', 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json',
             'static/test_child_skill_progression.py', 'static/test_native_gifts.py',
             'static/test_phase37_bianshi_growth.py', 'static/test_phase38_child_pages_consumers.py']
    before = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    started, began = time.monotonic(), datetime.now().astimezone().isoformat()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase38ChildPagesConsumerTests)
    method_ids = [test.id() for test in suite]
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    after = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    report = dict(schema='phase38-child-pages-consumers-v1', started_at=began,
        finished_at=datetime.now().astimezone().isoformat(),
        command='E:/Python315/python.exe -B -X utf8 static/test_phase38_child_pages_consumers.py',
        working_directory=str(ROOT), ready_path=str(READY),
        ready_sha256=hashlib.sha256(READY.read_bytes()).hexdigest(),
        tests_run=result.testsRun, distinct_methods=len(set(method_ids)), method_ids=method_ids,
        success=result.wasSuccessful() and before == after,
        elapsed_seconds=round(time.monotonic() - started, 3),
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        write_guard_enforced=True, write_destinations=sorted(WRITES | {str(REPORT), str(LOG)}),
        evidence=EVIDENCE, remaining_issues=[],
        scope='原已拥有1801033临时夹具；首阶已学会、师妹及资金为前置。真实开盒、原生修炼、冷PurchaseStore及同请求身份重放；未模拟商城/活动来源或冷登录session。')
    LOG.write_text(output.getvalue(), encoding='utf-8')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(output.getvalue(), end='')
    print(json.dumps(dict(report=str(REPORT), tests_run=result.testsRun, success=report['success'],
                          sources_stable=before == after, elapsed_seconds=report['elapsed_seconds']), ensure_ascii=False))
    return 0 if report['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
