"""经脉旧档在真实存档边界的只读迁移、持久化和失败回滚。"""
from copy import deepcopy
import errno
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cultivation_state
import native_inventory_store
from jingmai_catalog import node_tables, quote
from jingmai_gems import catalog as gem_catalog, thresholds
from native_purchase_store import PurchaseStore, VERSION


ACTOR = 73
ROLE = dict(career=5, level=150)


class JingmaiLegacyStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        topology = node_tables()[1]
        resources = gem_catalog()
        cls.legacy = dict(page=0, pages=['经脉一', '经脉二'], gems=[])
        cls.selections = [[], []]
        for bag_position, (slot_type, ability, page) in enumerate((
            ('AcupointTopology_Gem_ATK', 0, 0),
            ('AcupointTopology_Gem_DEF', 1, 0),
            ('AcupointTopology_Gem_PRIME', 2, 1),
        )):
            channel, position = min(
                key for key, row in topology.items()
                if row['m_eTopologyType'] == 'AcupointTopology_Gem'
                and row['m_eTopologyGemType'] == slot_type
            )
            group, level = next(
                key for key, row in sorted(resources.items())
                if key[1] == 1 and key[0] < 2**16
                and int(row['m_nAbilityType']) == ability
                and int(row['m_nBackItemId']) > 0
            )
            attachments = [[0, 0] for _ in range(10)]
            attachments[page] = [channel, position]
            cls.legacy['gems'].append(dict(
                position=bag_position, group=group, level=level,
                exp=thresholds(group)[level], trade_forbid=0, attachments=attachments,
            ))
            cls.selections[page].append(dict(channel=channel, position=position, group=group))
        for selected in cls.selections:
            selected.sort(key=lambda row: (row['channel'], row['position']))

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        seed = self._load()
        draft = deepcopy(seed.state)
        draft.cultivation['jingmai'] = deepcopy(self.legacy)
        # 直接写入隔离夹具，保留缺少 selections 的旧档，不消耗提交次数。
        self.legacy_bytes = seed._serialize(draft)
        self.path.write_bytes(self.legacy_bytes)
        self.legacy_digest = sha256(self.legacy_bytes).hexdigest()
        self.legacy_mtime = self.path.stat().st_mtime_ns
        self.expected = deepcopy(draft.cultivation)
        self.expected['jingmai']['selections'] = deepcopy(self.selections)
        self.assertNotIn('selections', json.loads(self.legacy_bytes)['cultivation']['jingmai'])

    def _load(self):
        return PurchaseStore(
            self.path, ACTOR, {}, wall_clock=lambda: 100000, mono_clock=lambda: 1000,
        )

    def _page_switch(self, store):
        draft = deepcopy(store.state)
        draft.cultivation['jingmai'] = quote(
            ROLE, draft.cultivation['jingmai'],
            dict(action='page_switch', type=0, page=1), 100000,
        )['progress']
        return draft

    def _assert_legacy_disk(self):
        self.assertEqual(self.path.read_bytes(), self.legacy_bytes)
        self.assertEqual(self.path.stat().st_mtime_ns, self.legacy_mtime)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_cold_load_rebuilds_selections_without_writing_disk(self):
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷加载不得写盘')) as writer, patch(
                       'native_inventory_store.os.replace',
                       side_effect=AssertionError('冷加载不得替换文件')) as replace:
            store = self._load()

        writer.assert_not_called()
        replace.assert_not_called()
        self.assertEqual(store.state.cultivation, self.expected)
        self.assertEqual(store.persisted_sha256, self.legacy_digest)
        self._assert_legacy_disk()

    def test_one_successful_commit_persists_migration_and_page_switch(self):
        store = self._load()
        draft = self._page_switch(store)
        with patch('native_inventory_store.os.replace',
                   wraps=native_inventory_store.os.replace) as replace:
            store._commit(draft)

        replace.assert_called_once()
        self.assertEqual(Path(replace.call_args.args[1]), self.path)
        self.assertIs(store.state, draft)
        saved = self.path.read_bytes()
        persisted = json.loads(saved)['cultivation']
        expected = deepcopy(self.expected)
        expected['jingmai']['page'] = 1
        self.assertEqual(persisted, expected)
        self.assertEqual(store.state.cultivation, expected)
        self.assertEqual(store.persisted_sha256, sha256(saved).hexdigest())
        self.assertNotEqual(saved, self.legacy_bytes)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('重新加载不得写盘')) as writer:
            reloaded = self._load()
        writer.assert_not_called()
        self.assertEqual(reloaded.state.cultivation, expected)
        self.assertEqual(reloaded.persisted_sha256, store.persisted_sha256)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_one_failed_replace_preserves_disk_memory_and_digest(self):
        store = self._load()
        original = store.state
        before = deepcopy(original)
        draft = self._page_switch(store)
        achievements = deepcopy(draft.achievements)
        with patch('native_inventory_store.os.replace',
                   side_effect=OSError(errno.EIO, '经脉旧档 replace 失败')) as replace:
            with self.assertRaisesRegex(OSError, '经脉旧档 replace 失败'):
                store._commit(draft)

        replace.assert_called_once()
        self.assertIs(store.state, original)
        self.assertEqual(store.state, before)
        self.assertEqual(store.state.cultivation, self.expected)
        self.assertEqual(store.persisted_sha256, self.legacy_digest)
        self.assertEqual(draft.achievements, achievements)
        self._assert_legacy_disk()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('失败后的冷加载不得写盘')) as writer:
            reloaded = self._load()
        writer.assert_not_called()
        self.assertEqual(reloaded.state.cultivation, self.expected)
        self.assertEqual(reloaded.persisted_sha256, self.legacy_digest)
        self._assert_legacy_disk()

    def test_repeated_migration_and_cold_load_are_idempotent(self):
        progress = json.loads(self.legacy_bytes)['cultivation']
        before = deepcopy(progress)
        migrated = cultivation_state.migrate_progress(progress, VERSION)
        repeated = cultivation_state.migrate_progress(deepcopy(migrated), VERSION)

        self.assertEqual(progress, before)
        self.assertEqual(migrated, self.expected)
        self.assertEqual(repeated, self.expected)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('重复冷加载不得写盘')) as writer:
            first = self._load()
            second = self._load()
        writer.assert_not_called()
        self.assertEqual(first.state.cultivation, self.expected)
        self.assertEqual(second.state.cultivation, first.state.cultivation)
        self.assertEqual(second.persisted_sha256, self.legacy_digest)
        self._assert_legacy_disk()


if __name__ == '__main__':
    unittest.main()
