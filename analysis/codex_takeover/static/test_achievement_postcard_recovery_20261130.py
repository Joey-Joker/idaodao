"""明信片旧档的冷载恢复、成就条件和收集奖励回归。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import initial as initial_achievements
from child_adventures import collect_cards
from native_child_catalog import index, rows
from native_purchase_store import PurchaseError, PurchaseStore


ACTOR = 0x10000034FA080
ROLE = dict(career=5, level=150)
CARD_ID = 103101
SOURCES = [[1, 1795838400], [2, 1795838401]]


class PostcardRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement-postcard-coldload-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name).resolve() / 'role.json'
        self.fixture = PurchaseStore(self.path, ACTOR, {})
        self.requirement = catalog()['requirements']['2655']

    def cold_load(self, entries, *, counter=None):
        draft = deepcopy(self.fixture.state)
        draft.children['cards']['entries'] = deepcopy(entries)
        draft.achievements = initial_achievements()
        if counter is not None:
            draft.achievements['counters']['2655'] = counter
        self.path.write_bytes(self.fixture._serialize(draft))
        loaded = PurchaseStore(self.path, ACTOR, {})
        self.assertIsNot(loaded.state, self.fixture.state)
        self.assertEqual(loaded.state.children['cards']['entries'], entries)
        return loaded

    def test_persisted_postcard_with_multiple_sources_restores_one_after_cold_load(self):
        loaded = self.cold_load([dict(id=CARD_ID, sources=SOURCES)])

        self.assertNotIn('2655', loaded.state.achievements['counters'])
        self.assertEqual(Conditions(loaded.state, ROLE).value(self.requirement), 1)

    def test_cold_load_preserves_counter_above_recovered_card_count(self):
        loaded = self.cold_load([dict(id=CARD_ID, sources=SOURCES)], counter=7)

        self.assertEqual(Conditions(loaded.state, ROLE).value(self.requirement), 7)
        self.assertEqual(loaded.state.achievements['counters']['2655'], 7)

    def test_condition_projection_does_not_change_state_or_save(self):
        loaded = self.cold_load([dict(id=CARD_ID, sources=SOURCES)])
        state_before = deepcopy(loaded.state)
        save_before = self.path.read_bytes()

        for _ in range(2):
            self.assertEqual(Conditions(loaded.state, ROLE).value(self.requirement), 1)

        self.assertEqual(loaded.state, state_before)
        self.assertEqual(self.path.read_bytes(), save_before)

    def test_collection_reward_counts_unique_postcards_and_preserves_sources(self):
        stage = min(rows('postcard_collections'), key=lambda row: int(row['m_iCardCount']))
        count = int(stage['m_iCardCount'])
        postcards = index('postcards')
        historical_id = 2**31 - 1
        self.assertNotIn(historical_id, postcards)
        entries = [dict(id=card_id, sources=[]) for card_id in list(postcards)[:count - 1]]
        entries[0]['sources'] = deepcopy(SOURCES)
        entries.append(dict(id=entries[0]['id'], sources=[]))

        with self.subTest('duplicate rows below threshold'):
            loaded = self.cold_load(entries)
            draft = deepcopy(loaded.state)
            with patch('child_adventures.deliver') as deliver:
                with self.assertRaisesRegex(PurchaseError, '明信片收集奖励'):
                    collect_cards(loaded, draft, count)
                deliver.assert_not_called()
            self.assertEqual(draft, loaded.state)

        entries.append(dict(id=historical_id, sources=[]))
        loaded = self.cold_load(entries)
        draft = deepcopy(loaded.state)
        with patch('child_adventures.deliver') as deliver:
            collect_cards(loaded, draft, count)
            deliver.assert_called_once_with(loaded, draft, int(stage['m_iRewardId']))
        loaded._commit(draft)
        reopened = PurchaseStore(self.path, ACTOR, {})
        self.assertEqual(reopened.state.children['cards'], dict(entries=entries, collect_value=count))

    def test_cold_load_validates_postcard_id_and_shape(self):
        doc = json.loads(self.fixture._serialize(self.fixture.state))
        cases = (
            (dict(id=0, sources=[]), 'invalid child card id'),
            (dict(id=-1, sources=[]), 'invalid child card id'),
            (dict(id=CARD_ID), 'invalid child state structure: child card'),
        )
        for entry, error in cases:
            with self.subTest(entry=entry):
                doc['children']['cards']['entries'] = [entry]
                self.path.write_text(json.dumps(doc), encoding='utf-8')
                with self.assertRaisesRegex(PurchaseError, error):
                    PurchaseStore(self.path, ACTOR, {})


if __name__ == '__main__':
    unittest.main()
