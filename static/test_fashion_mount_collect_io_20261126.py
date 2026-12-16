"""称号组最后一匹坐骑：完整会话的收藏保存IO边界。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
INPUTS = (
    'native_fashion.py', 'wardrobe_title.py', 'fashion_protocol.py',
    'native_purchase_store.py', 'native_inventory_store.py', 'native_mall.py',
    'native_gifts.py', 'career_session.py', 'native_local_server.py',
    'static/test_mall_wardrobe_achievements.py',
    'static/test_career_session_integration.py',
    'static/mall/fashion_resources/fashion_catalog.json',
    'static/mall/zhufeng_title_source_20261118.json',
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


BEFORE = hashes()
TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if ((isinstance(mode, str) and any(c in mode for c in 'wax+'))
                or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for path in paths:
        if (isinstance(path, (str, bytes, os.PathLike))
                and not Path(os.fsdecode(path)).resolve().is_relative_to(TEMP_ROOT)):
            raise PermissionError('坐骑收藏测试禁止写系统临时目录外：' + str(path))


sys.addaudithook(temp_writes_only)

import native_inventory_store
from native_purchase_store import PurchaseError
import test_mall_wardrobe_achievements as fixture
import wardrobe_title as titles
from fashion_protocol import build_collect_result
from role_fashion_projection import project_role_fashion


class FashionMountCollectIOTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.WardrobeAchievementTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.session, self.store = self.case.session, self.case.store
        self.fashion, self.mall = self.session.fashion, self.session.active[2]
        self.assertTrue(self.store.path.resolve().is_relative_to(TEMP_ROOT))
        state = deepcopy(self.store.state)
        state.wallets.update(points=60000, bound_points=15000)
        self.store._commit(state)
        self.mall._restore()
        paid = fixture.checkout([(11480, 4, 51200, 0), (11481, 1, 12800, 1)],
                                tick=95, actor=self.case.actor)
        self.assertEqual(fixture.result(self.session.handle_request(0x3a6b, paid), 0x3a6c), 0)
        self.now = self.store.mono_clock()
        self.enterContext(patch.object(self.store, 'mono_clock', lambda: self.now))
        self.enterContext(patch.object(self.session.gifts, 'clock', lambda: self.now))
        self.enterContext(patch.object(self.session.gifts, 'randbelow', return_value=0))
        for template in range(4017499, 4017504):
            self.now += 1
            self.case.use(2491564)
            if template != 4017503:
                packets = self.case.collect(template)
                self.assertEqual(fixture.result(packets, 0x48b), 0)
                self.assertNotIn(titles.ACQUIRED, map(fixture.op, packets))
        self.assertEqual(self.store.state.fashion_owned, dict.fromkeys(range(6416, 6420), 0))
        self.assertFalse(titles.owns_title(self.store.state.fashion_owned))
        self.material = next(i for i in self.store.state.items if i.template_id == 4017503)
        self.case.flow += 1
        self.raw = fixture.request(self.case.actor, 0x48a, self.case.flow,
            struct.pack('>BBHi', 1, 2, self.material.position, 19027))
        self.key = hashlib.sha256(self.raw).hexdigest()

    def send(self):
        return self.session.handle_request(0x48a, self.raw)

    def test_last_group_mount_write_failure_retry_and_title_granted_once(self):
        store, fashion = self.store, self.fashion
        before, saved = deepcopy(store.state), store.path.read_bytes()
        bag = dict(self.mall.items.bag.items)
        profile, equipment = deepcopy(self.session.profile), deepcopy(self.mall.items.equipment)
        completed = dict(fashion.completed)
        title_owned, title_selected = titles.owned(before), titles.selected(before)
        title_packets = titles.initial(before)
        appearance = project_role_fashion(before)
        writer = native_inventory_store.atomic_replace
        failed_targets = []

        def guarded(source, target):
            target_path = Path(target).resolve()
            self.assertTrue(target_path.is_relative_to(TEMP_ROOT), str(target_path))
            if target_path == store.path.resolve() and not failed_targets:
                failed_targets.append(str(target_path))
                raise OSError('last title-group mount isolated save failure')
            return writer(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=guarded):
            failure_packets = self.send()
        self.assertEqual(len(failed_targets), 1)
        self.assertEqual(failure_packets, [build_collect_result(0, 19027, error=-120008)])
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(self.mall.items.bag.items, bag)
        self.assertEqual(self.mall.items.equipment, equipment)
        self.assertEqual(self.session.profile, profile)
        self.assertEqual(fashion.completed, completed)
        self.assertNotIn(self.key, fashion.completed)
        self.assertEqual(titles.owned(store.state), title_owned)
        self.assertEqual(titles.selected(store.state), title_selected)
        self.assertEqual(titles.initial(store.state), title_packets)
        self.assertEqual(project_role_fashion(store.state), appearance)

        retry = self.send()
        self.assertIn(build_collect_result(6420, 19027), retry)
        self.assertEqual([p for p in retry if fixture.op(p) == titles.ACQUIRED], [titles.acquired()])
        self.assertEqual(store.state.fashion_owned, dict.fromkeys(titles.MOUNTS, 0))
        self.assertTrue(titles.owns_title(store.state.fashion_owned))
        self.assertIn(titles.TITLE, titles.owned(store.state))
        self.assertFalse(any(i.guid == self.material.guid for i in store.state.items))
        self.assertEqual(store.state.receipts, before.receipts)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.fashion_sets, before.fashion_sets)
        self.assertEqual(store.state.fashion_active, before.fashion_active)
        after_retry, after_saved = deepcopy(store.state), store.path.read_bytes()
        replay = self.send()
        self.assertIn(build_collect_result(6420, 19027), replay)
        self.assertNotIn(titles.ACQUIRED, map(fixture.op, replay))
        self.assertIn(titles.INITIAL, map(fixture.op, replay))
        self.assertEqual(store.state, after_retry)
        self.assertEqual(store.path.read_bytes(), after_saved)
        self.assertEqual(fashion.completed[self.key], (6420, 4017503))
        after = hashes()
        print('EVIDENCE_JSON=' + json.dumps({
            'status': 'mount_branch_native_failure_ack_repaired',
            'entry': 'complete CareerSession.Coordinator.handle_request',
            'store_class': type(store).__name__, 'owner_class': type(self.session).__name__,
            'purchase_store_path': str(store.path), 'temporary_root': str(self.case.fixture.root),
            'all_runtime_writes_temp_only': True, 'guarded_atomic_replace_parameter': 'target',
            'fault_count': len(failed_targets), 'fault_targets': failed_targets,
            'source_template': 4017503, 'fashion_id': 6420, 'title': titles.TITLE,
            'source_guid': self.material.guid, 'callback': 19027, 'request_hex': self.raw.hex(),
            'failure_packet_hex': [p.hex() for p in failure_packets],
            'failure_preserved': ['entire Store state', 'raw save', 'live bag', 'equipment',
                'profile', 'completed history', 'owned titles and selection', 'title packets', 'appearance'],
            'receipts_before_after': [len(before.receipts), len(store.state.receipts)],
            'owned_before': before.fashion_owned, 'owned_after_retry': store.state.fashion_owned,
            'retry_title_acquired_count': 1, 'replay_title_acquired_count': 0,
            'retry_consumed_once_replay_no_save_or_state_change': True,
            'sha256_before': BEFORE, 'sha256_after': after,
            'source_hashes_unchanged': BEFORE == after,
        }, ensure_ascii=False, sort_keys=True), flush=True)

    def test_original_purchase_error_guard_rejects_without_commit(self):
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        completed = dict(self.fashion.completed)
        with patch.object(self.store, 'assert_current_save', side_effect=PurchaseError('mount original save guard')):
            with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
                self.assertEqual(self.send(), [build_collect_result(0, 19027, error=-120008)])
                commit.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.fashion.completed, completed)
        self.assertNotIn(titles.TITLE, titles.owned(self.store.state))

    def test_success_and_replay_title_encoder_errors_are_exposed(self):
        with patch('native_fashion.build_collect_result', side_effect=OSError('mount committed collect encoder')):
            with self.assertRaisesRegex(OSError, '^mount committed collect encoder$'):
                self.send()
        self.assertTrue(titles.owns_title(self.store.state.fashion_owned))
        self.assertFalse(any(i.guid == self.material.guid for i in self.store.state.items))
        self.assertIn(self.key, self.fashion.completed)
        state, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch.object(self.fashion, 'initial_titles', side_effect=OSError('mount replay title encoder')):
            with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
                with self.assertRaisesRegex(OSError, '^mount replay title encoder$'):
                    self.send()
                commit.assert_not_called()
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_non_io_and_post_commit_stage_errors_are_exposed(self):
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        completed = dict(self.fashion.completed)
        with patch.object(self.store, '_commit', side_effect=ValueError('mount internal invariant')):
            with self.assertRaisesRegex(ValueError, '^mount internal invariant$'):
                self.send()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.fashion.completed, completed)

        def install():
            raise OSError('mount committed stage installation')
        with patch.object(self.fashion, 'prepare_effects', return_value=SimpleNamespace(install=install)):
            with self.assertRaisesRegex(OSError, '^mount committed stage installation$'):
                self.send()
        self.assertTrue(titles.owns_title(self.store.state.fashion_owned))
        self.assertFalse(any(i.guid == self.material.guid for i in self.store.state.items))
        self.assertNotIn(self.key, self.fashion.completed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
