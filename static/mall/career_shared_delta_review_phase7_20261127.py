"""限定审查新增 child poll 与照性调度的交互；不重跑第五阶段联合套件。"""
import ast
from collections import deque
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
from threading import RLock
from time import perf_counter
from types import SimpleNamespace as NS
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import child_combined_combat as combined
from fashion_child_delivery import Delivery, Packet as ChildPacket
from static.mall import test_gender_session_rules_20261127 as rules_fixture

CURRENT = '7e5ef84cb4ddaf9dfccf33c0c183331311570e9e2664e70b1595777bba45828f'
BASELINE = 'backups/official_five_20261126/child_combined/round2/career_session.py'
BASELINE_SHA = '935a4b2e15b49d1308bcddc94c82d2bc3333fe49e9e4618c426d759ac454e6ad'
INPUTS = ('career_session.py', BASELINE, 'gender_session_rules.py',
          'child_combined_combat.py', 'fashion_child_delivery.py',
          'native_fashion_summons.py', 'native_role_face.py',
          'native_children.py', 'native_local_server.py')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def method(tree, name):
    matches = [node for node in ast.walk(tree)
               if isinstance(node, ast.FunctionDef) and node.name == name]
    if len(matches) != 1:
        raise ValueError((name, len(matches)))
    return matches[0]


def scheduler_harness(tree):
    names = ('iter_replies', '_iter_replies', '_resume_gender_requests', 'handle_request')
    cls = ast.ClassDef(name='CurrentScheduler', bases=[], keywords=[],
                       body=[deepcopy(method(tree, name)) for name in names],
                       decorator_list=[])
    namespace = dict(youyu_casts=None, player_combat=None)
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    exec(compile(module, str(ROOT/'career_session.py'), 'exec'), namespace)
    return namespace['CurrentScheduler']


class ChildGenderDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {name:sha(ROOT/name) for name in INPUTS}
        if cls.before['career_session.py'] != CURRENT or cls.before[BASELINE] != BASELINE_SHA:
            raise ValueError('本批审查源身份已变化')
        cls.source = (ROOT/'career_session.py').read_text(encoding='utf-8-sig')
        cls.tree = ast.parse(cls.source)
        baseline = ast.parse((ROOT/BASELINE).read_text(encoding='utf-8-sig'))
        cls.unchanged = {}
        for name in ('iter_replies', '_resume_gender_requests', 'handle_request',
                     'bind_connection', 'send_owned_response', 'close',
                     'gender_change_guard', 'gender_change_issue',
                     'refresh_gender_profile', 'poll_role_face'):
            now = ast.dump(method(cls.tree, name), include_attributes=False)
            old = ast.dump(method(baseline, name), include_attributes=False)
            if now != old:
                raise ValueError('相关既有入口发生额外变更: '+name)
            node = method(cls.tree, name)
            cls.unchanged[name] = dict(line=node.lineno, end_line=node.end_lineno,
                                       ast_sha256=hashlib.sha256(now.encode()).hexdigest())
        cls.scheduler = scheduler_harness(cls.tree)

    def coordinator(self, trace):
        c = self.scheduler()
        c.role = {'actor_id': 1}
        c.roles = NS(face=NS(gender_delivery=None))
        c.children = NS(combined_combat_stage={'explicit_scheduler_fixture': True})
        c.world_mobs = object()
        c.fashion_summons = NS(child_delivery=object())
        c.gender_change_guard = nullcontext
        c.advance_ranking = lambda: trace.append('ranking')
        c.shared_npc = c.player_combat = c.fashion_youyu = None
        c._shared_npc_requests, c._player_requests = deque(), deque()
        c._gender_requests = deque()
        c._next_response = None
        return c

    def test_pending_gender_returns_before_new_child_poll(self):
        trace = []
        c = self.coordinator(trace)
        pending = c.roles.face.gender_delivery = object()
        c.poll_role_face = lambda: []  # 明确夹具：本次真实外层调度中交付尚未恢复。
        with patch.object(combined, 'poll', side_effect=AssertionError('越过照性屏障')) as poll:
            self.assertEqual(list(c.iter_replies()), [])
            poll.assert_not_called()
        self.assertIs(c.roles.face.gender_delivery, pending)
        self.assertEqual(trace, [])

    def test_pending_gender_keeps_new_request_queued(self):
        trace = []
        c = self.coordinator(trace)
        c.roles.face.gender_delivery = object()
        c._handle_gender_ready_request = lambda *args: self.fail('越过请求屏障')
        request = b'explicit purchase dispatch fixture'
        self.assertEqual(c.handle_request(0x3a6b, request), [])
        self.assertEqual(list(c._gender_requests), [(0x3a6b, request)])

    def test_recovery_batch_and_queued_request_precede_new_child_poll(self):
        trace = []
        c = self.coordinator(trace)
        c.roles.face.gender_delivery = object()
        first, profile, queued, child = (b'gender', b'profile', b'queued', b'child')

        def recovered():
            trace.append('gender_publish')
            c.roles.face.gender_delivery = None
            return [first, profile]

        def dispatch(mid, inner):
            trace.append('queued_dispatch')
            return [queued]

        def child_poll(*args):
            trace.append('child_poll')
            return [child]

        c.poll_role_face = recovered
        c._handle_gender_ready_request = dispatch
        c._gender_requests.append((0x3a6b, b'explicit queued request fixture'))
        with patch.object(combined, 'poll', side_effect=child_poll):
            replies = c.iter_replies()
            self.addCleanup(replies.close)
            self.assertEqual(next(replies), first)
            self.assertEqual(trace, ['gender_publish'])
            self.assertEqual(next(replies), profile)
            self.assertEqual(trace, ['gender_publish'])
            self.assertEqual(next(replies), queued)
            self.assertEqual(trace, ['gender_publish', 'ranking', 'queued_dispatch'])
            self.assertEqual(next(replies), child)
            self.assertEqual(trace, ['gender_publish', 'ranking', 'queued_dispatch', 'child_poll'])

    def test_actual_qualification_rejects_child_delivery_owners(self):
        # 仅复用原测试的真实临时 owner/Store/accepted TerrainBridge 夹具，不运行原20项。
        fixture = rules_fixture.GenderSessionRulesTests(methodName='runTest')
        fixture.setUpClass()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.assertIsNone(fixture.check())
        delivery = fixture.c.fashion_summons.child_delivery
        for name in ('target', 'sent', 'registered'):
            with self.subTest(owner=name):
                setattr(delivery, name, object())  # 显式负例，仅测试非空实体资格边界。
                self.assertIn('子女实体', fixture.check())
                setattr(delivery, name, None)
        delivery.pending.append(b'explicit pending child fixture')
        self.assertIn('子女实体', fixture.check())
        delivery.pending.clear()
        fixture.c.fashion_summons.child_companion = object()
        self.assertIn('子女实体', fixture.check())
        fixture.c.fashion_summons.child_companion = None
        self.assertIsNone(fixture.check())

    def test_disconnected_or_rebound_orphan_stage_clears_without_visual(self):
        for connection in (None, object()):
            with self.subTest(disconnected=connection is None):
                state = NS(travel={'instance':0, 'pending':None}, powers=[(1, 1)],
                           children={'practice':1, 'children':[{'index':1, 'rid':2}]})
                store = NS(state=state, assert_current_save=lambda:None)
                service = NS(lock=RLock(), mall=NS(store=store),
                             combined_combat_ready_at=20,
                             combined_combat_stage={'scene':'s', 'map_id':10011},
                             combined_combat_requests={})
                world = NS(active=lambda:True, story_instance=False, clock=lambda:10,
                           scene='s', map_id=10011)
                c = NS(connection=connection, active=[None, None, NS(store=store)],
                       session_nonce='current-connection-fixture')
                manager = NS(c=c, child_companion=object(), _scope=lambda:(1, 10011, 's', 0))
                delivery = Delivery(manager)
                delivery.binding = object()  # 明确的旧绑定夹具，强制走实际 bind/reset。
                delivery.target = delivery.sent = delivery.registered = object()
                delivery.pending.append(b'old child fixture')
                self.assertEqual(combined.poll(service, world, delivery), [])
                self.assertIsNone(service.combined_combat_stage)
                self.assertIsNone(delivery.target)
                self.assertIsNone(delivery.sent)
                self.assertIsNone(delivery.registered)
                self.assertIsNone(manager.child_companion)
                self.assertFalse(delivery.pending)
                self.assertEqual(service.combined_combat_requests, {})

    def test_continuation_is_plain_visual_without_gender_or_store_publish(self):
        active = dict(spell=100, flow=7, stage=1, last_stage=1, target=2)
        role = {'model':'unchanged-explicit-role-fixture'}
        service = NS(actor=1, role=role, combined_combat_stage=active,
                     combined_combat_requests={(100, 7):set()})
        packet = combined._accept_stage(service, 101, 7, 0., 10.)
        self.assertIs(type(packet), bytes)
        self.assertIsNot(type(packet), ChildPacket)
        self.assertEqual(role, {'model':'unchanged-explicit-role-fixture'})
        self.assertIsNone(service.combined_combat_stage)
        self.assertEqual(service.combined_combat_requests, {(100, 7):{(101, 7)}})


def main():
    started = perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ChildGenderDeltaTests)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    after = {name:sha(ROOT/name) for name in INPUTS}
    stable = ChildGenderDeltaTests.before == after
    report = dict(
        schema='career-shared-delta-gender-review-phase7-v1',
        recorded_at=datetime.now().astimezone().isoformat(),
        status='NO_GENDER_REGRESSION_FOUND_IN_SCOPED_DELTA' if result.wasSuccessful() and stable else 'REVIEW_CHECK_FAILED',
        scope='仅新增child poll与照性购买/使用/延迟交付、bind/close/send_owned_response交互；不评价合击整体规则。',
        baseline={'path':BASELINE, 'sha256':BASELINE_SHA},
        current={'path':'career_session.py', 'sha256':CURRENT,
                 'observed_mtime':'2026-11-27 06:56:27'},
        delta_provenance='父侧已定位仅_iter_replies开头4行child poll；本批不重做全文件差异定位。',
        related_unchanged_methods=ChildGenderDeltaTests.unchanged,
        findings=[
            dict(id='pending_before_child', outcome='no_regression_found',
                 evidence=['career_session.py:1927-1935', 'career_session.py:1954-1960', 'career_session.py:2017-2021'],
                 fact='原外层iter_replies先恢复照性交付；仍pending即return。恢复批次逐包yield完成后才恢复延迟请求，之后才进入新child poll。'),
            dict(id='qualification_excludes_valid_stage', outcome='no_regression_found',
                 evidence=['gender_session_rules.py:65-80', 'child_combined_combat.py:149-156', 'career_session.py:370', 'career_session.py:1106-1113'],
                 fact='可输出续段必须有当前registered且target同对象；资格拒绝target/sent/registered/pending/child_companion。购买能力与使用确认仍共用真实资格函数；未新增资格或可购。'),
            dict(id='orphan_stage', outcome='no_regression_found',
                 evidence=['fashion_child_delivery.py:23-39', 'child_combined_combat.py:132-172', 'child_combined_combat.py:190-205'],
                 fact='仅剩旧stage且delivery无实体时不能继续；重绑/断开导致bind/reset清实体，验证失败清stage且poll返回空。故不因孤立stage凭空增加永久购买阻碍。'),
            dict(id='delivery_type_and_close', outcome='no_regression_found',
                 evidence=['career_session.py:173-188', 'career_session.py:2155-2191', 'fashion_child_delivery.py:139-195', 'native_local_server.py:349-357'],
                 fact='续段只返回普通bytes视觉包；ChildPacket分支按精确类型独占其delivery，未改照性提交/刷新。bind清子女交付，close清gender队列/待发布交付及子女交付；新增poll无新线程或回调。'),
        ],
        fixture_boundary='调度探针从当前源AST原样提取4个方法，业务恢复/请求响应以显式标记夹具代入；仅断言调度顺序，不声称真实消费或socket。资格探针复用真实临时Store/owner及TerrainBridge接受样本，非原生实时内存。孤立stage探针用实际poll和Delivery.bind/reset，Store/world为显式纯组件夹具。',
        verification=dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                          skipped=len(result.skipped), duration_seconds=round(elapsed,6),
                          exit_code=0 if result.wasSuccessful() and stable else 1,
                          source_hashes_before=ChildGenderDeltaTests.before, source_hashes_after=after,
                          source_hashes_stable=stable, old_235_rerun=False, full_current_integration_claimed=False),
        production_source_changes=False, old_evidence_overwritten=False,
        temporary_fixture_io='资格夹具在系统临时目录创建并清理角色/库存文件，不读取或写入正式角色档。',
        workspace_write_set=[str(Path(__file__).relative_to(ROOT)),
                          'static/mall/career_shared_delta_review_phase7_20261127.json',
                          'static/mall/career_shared_delta_review_phase7_20261127.log'])
    path=Path(__file__).with_suffix('.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    print('REPORT_SHA256',sha(path))
    return report['verification']['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
