"""50001待核日志与真实日历提交/升级恢复链；全部写入仅限系统临时目录。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_local_server import LocalServer
from static import test_mall_calendar_followup_20261125 as calendar_fixture
from static.calendar import test_experience_rewards as experience_fixture

DAILY = 9554047


class TempLog:
    # 调用真实生产emit，不启动监听器或共享服务。
    emit = LocalServer.emit

    def __init__(self, path):
        self.log_path = Path(path)
        assert self.log_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        self.lock = RLock()
        self._log_stream = None
        self._log_closed = False

    def rows(self):
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text(encoding='utf8').splitlines()]

    def close(self):
        if self._log_stream is not None:
            self._log_stream.close()
        self._log_closed = True


def temp_replace_guard():
    writer = os.replace
    temporary_root = Path(tempfile.gettempdir()).resolve()

    def guarded(source, target):
        assert Path(target).resolve().is_relative_to(temporary_root), target
        return writer(source, target)

    return patch('os.replace', side_effect=guarded)


def cold_replay(data):
    with temp_replace_guard():
        case = calendar_fixture.MallCalendarFollowupTests()
        case.catalog = calendar_fixture.MallCatalog()
        case.path, case.now = Path(data['path']), data['now']
        assert case.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        case.tmp = SimpleNamespace(name=str(case.path.parent))
        case.role, case.events = data['role'], []
        log = TempLog(data['log'])
        try:
            case.open(data['nonce'])
            assert case.mall.store.path.resolve() == Path(data['store_path']).resolve()
            case.daily.emit = log.emit
            before = case.mall.store.path.read_bytes()
            packets = case.use(bytes.fromhex(data['request']))
            case.success(packets, DAILY)
            result = dict(pid=os.getpid(), count=case.count(DAILY),
                          current=case.mall.store.state.actor_experience['current'],
                          history=len(case.mall.store.state.daily_calendar['history']),
                          saved_unchanged=case.mall.store.path.read_bytes() == before,
                          committed_log_rows=len([r for r in log.rows() if r['kind'] == 'daily_calendar_committed']),
                          packet_opcodes=[calendar_fixture.opcode(p) for p in packets])
            print(json.dumps(result))
        finally:
            log.close()


class PendingEventChainTests(unittest.TestCase):
    def setUp(self):
        guard = temp_replace_guard()
        guard.start()
        self.addCleanup(guard.stop)

    def calendar_case(self):
        calendar_fixture.MallCalendarFollowupTests.setUpClass()
        case = calendar_fixture.MallCalendarFollowupTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        log = TempLog(Path(case.tmp.name) / 'pending.server.jsonl')
        self.addCleanup(log.close)
        case.daily.emit = log.emit
        case.buy(daily=2)
        return case, log

    def experience_case(self):
        case = experience_fixture.ExperienceTransactions()
        self.addCleanup(case.doCleanups)
        case.setUp()
        log = TempLog(case.base.root / 'pending.server.jsonl')
        self.addCleanup(log.close)
        case.c.calendar.daily.emit = case.c.experience.emit = log.emit
        return case, log

    def note(self, **fields):
        print(json.dumps(dict(test=self._testMethodName, **fields), ensure_ascii=False), flush=True)

    def test_real_emit_persists_diagnostic_and_separate_process_replay_does_not_dispatch(self):
        case, log = self.calendar_case()
        request = case.packet(DAILY, 50101)
        case.success(case.use(request), DAILY)
        raw = case.mall.store.path.read_bytes()
        self.assertNotIn(b'pending_side_event', raw)
        receipt, = case.mall.store.state.daily_calendar['history'].values()
        self.assertEqual(set(receipt), {'template_id', 'bound', 'result_hex'})
        rows = [r for r in log.rows() if r['kind'] == 'daily_calendar_committed']
        self.assertEqual([r['pending_side_event'] for r in rows], [[50001, 100]])
        log.close()
        log_before = log.log_path.read_bytes()
        data = dict(path=str(case.path), store_path=str(case.mall.store.path), now=case.now, role=case.role,
                    nonce='a' * 32, request=request.hex(), log=str(log.log_path))
        child = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
                                '--cold-replay', json.dumps(data)],
                               cwd=ROOT, capture_output=True, text=True, encoding='utf8',
                               timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        result = json.loads(child.stdout.strip().splitlines()[-1])
        self.assertNotEqual(result['pid'], os.getpid())
        self.assertEqual((result['count'], result['current'], result['history']), (1, 400000, 1))
        self.assertTrue(result['saved_unchanged'])
        self.assertEqual(result['committed_log_rows'], 1)
        self.assertEqual(case.mall.store.path.read_bytes(), raw)
        self.assertEqual(log.log_path.read_bytes(), log_before)
        self.assertNotIn(0x1D6C, result['packet_opcodes'])
        self.note(cold_process=result, save_sha256=hashlib.sha256(raw).hexdigest(),
                  receipt_fields=sorted(receipt), log_pending_is_diagnostic=True)

    def test_precommit_write_failure_has_no_receipt_or_success_diagnostic_then_retry_once(self):
        case, log = self.calendar_case()
        request = case.packet(DAILY, 50102)
        state, raw = deepcopy(case.mall.store.state), case.mall.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('pending-chain first commit failure')):
            packets = case.use(request)
        case.no_success(packets)
        self.assertEqual(case.mall.store.state, state)
        self.assertEqual(case.mall.store.path.read_bytes(), raw)
        self.assertFalse(any(r['kind'] == 'daily_calendar_committed' for r in log.rows()))
        case.success(case.use(request), DAILY)
        self.assertEqual(case.count(DAILY), 1)
        self.assertEqual(len(case.mall.store.state.daily_calendar['history']), 1)
        self.assertEqual(len([r for r in log.rows() if r['kind'] == 'daily_calendar_committed']), 1)
        self.note(failed_commit_saved_unchanged=True, retry_count=case.count(DAILY))

    def test_full_owner_blocks_pending_retry_then_recovers_saved_award_without_pending_log(self):
        case, log = self.experience_case()
        role_path = case.base.root / 'offline_roles.json'
        role_before = role_path.read_bytes()
        with patch('actor_experience_rewards.save_roles', side_effect=OSError('pending-chain role write failure')):
            first = case.use()
            saved = case.mall.store.path.read_bytes()
            second = case.use()
        self.assertTrue(case.c.experience.pending)
        for packets in (first, second):
            self.assertFalse(any(calendar_fixture.opcode(p) in (0x3E81, 0x3E84) for p in packets))
            self.assertTrue(any('奖励已保存'.encode() in p for p in packets))
        self.assertEqual(role_path.read_bytes(), role_before)
        self.assertEqual(case.mall.store.path.read_bytes(), saved)
        self.assertEqual(len(case.mall.store.state.daily_calendar['history']), 1)
        self.assertTrue(any(r['result'].get('_pending_role_write') for r in case.mall.store.state.gm_history.values()))
        packets = case.c.experience.recover()
        self.assertTrue(any(calendar_fixture.opcode(p) == 0x3E81 for p in packets))
        case.assert_upgraded()
        after = case.mall.store.path.read_bytes()
        case.use()
        self.assertEqual(case.mall.store.path.read_bytes(), after)
        self.assertFalse(any(r['kind'] == 'daily_calendar_committed' for r in log.rows()))
        self.assertTrue(any(r['kind'] == 'experience_level_synced' for r in log.rows()))
        self.note(owner_pending_retry='chat_only', recovered_level=case.c.role['level'],
                  count=next(i.count for i in case.mall.store.state.items if i.template_id == DAILY),
                  receipt_count=len(case.mall.store.state.daily_calendar['history']),
                  pending_diagnostic_emitted=False, main_reward_recovered=True)

    def test_new_full_owner_cold_login_recovers_pending_award_without_regrant_or_pending_log(self):
        case, log = self.experience_case()
        with patch('actor_experience_rewards.save_roles', side_effect=OSError('pending-chain cold recovery')):
            case.use()
        snapshot = deepcopy(case.mall.store.state)
        fresh = case.base.fresh()
        roles = case.base.login(fresh)['roles']
        self.assertEqual(roles[0]['level'], 111)
        case.base.select(fresh, fresh.roles.roles[0])
        store = fresh.active[2].store
        self.assertEqual(store.state.actor_experience, snapshot.actor_experience)
        self.assertEqual(store.state.wallets, snapshot.wallets)
        self.assertEqual(store.state.daily_calendar['history'], snapshot.daily_calendar['history'])
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == DAILY), 2)
        self.assertFalse(fresh.experience.pending)
        self.assertFalse(any(r['kind'] == 'daily_calendar_committed' for r in log.rows()))
        self.assertFalse(any('pending_side_event' in fields for _, fields in case.base.events))
        self.note(new_owner_level=fresh.role['level'], pending_role_write=False, count=2,
                  main_reward_recovered=True, pending_diagnostic_regenerated=False)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--cold-replay':
        cold_replay(json.loads(sys.argv[2]))
    else:
        unittest.main(verbosity=2)
