"""秦川等级、解封桥段加入奖励后的旧档回执兼容。"""
import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest

from native_purchase_store import PurchaseError, PurchaseStore
from story_opening import PAID, SCHOOL_PATHS, restore_saved_story, validate


GATES = {18399, 18355}
CAREERS = (0, 1, 2, 3, 4, 5, 7, 8, 9, 13)


def progress(qid=18029, career=4, *, legacy=False):
    path = SCHOOL_PATHS[career]
    paid = set(path[:path.index(qid)]) & PAID
    if legacy:
        paid -= GATES
    return dict(quest=qid, route=career, bits=0, since=100,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in sorted(paid)])


class CouncilLegacyValidationTests(unittest.TestCase):
    def test_new_receipts_keep_both_gate_rewards_and_do_not_migrate(self):
        self.assertTrue(GATES <= PAID)
        for career in CAREERS:
            with self.subTest(career=career):
                row = progress(career=career)
                validate(row)
                self.assertIs(restore_saved_story(row), row)
                self.assertNotIn('council_legacy', row)
                self.assertTrue({f"{'a'*32}.{stage:064x}" for stage in GATES} <= set(row['receipt']))

    def test_old_receipts_migrate_without_mutating_input_or_fabricating_tokens(self):
        for career in CAREERS:
            with self.subTest(career=career):
                row = progress(career=career, legacy=True)
                before = copy.deepcopy(row)
                with self.assertRaisesRegex(ValueError, '回执不符'):
                    validate(row)
                migrated = restore_saved_story(row)
                self.assertEqual(row, before)
                self.assertEqual(migrated, dict(before, council_legacy=True))
                self.assertEqual(len(progress(career=career)['receipt']) - len(migrated['receipt']), 2)
                validate(migrated)
                self.assertIs(restore_saved_story(migrated), migrated)

    def test_before_or_between_gates_cannot_claim_legacy_status(self):
        for qid in (18028, 18399, 18355):
            with self.subTest(quest=qid):
                row = progress(qid)
                validate(row)
                self.assertNotIn('council_legacy', restore_saved_story(row))
                with self.assertRaisesRegex(ValueError, '议事前置'):
                    validate(dict(row, council_legacy=True))
                missing = copy.deepcopy(row)
                del missing['receipt'][-2:]
                self.assertNotIn('council_legacy', restore_saved_story(missing))
                with self.assertRaisesRegex(ValueError, '回执不符'):
                    validate(restore_saved_story(missing))

    def test_invalid_marker_and_receipt_counts_still_raise(self):
        for value in (False, 0, 1, None, 'true', [], {}):
            with self.subTest(marker=value):
                with self.assertRaisesRegex(ValueError, '旧版交付记录无效'):
                    validate(dict(progress(legacy=True), council_legacy=value))
        for delta in (1, 3):
            with self.subTest(missing=delta):
                row = progress()
                del row['receipt'][-delta:]
                self.assertNotIn('council_legacy', restore_saved_story(row))
                with self.assertRaisesRegex(ValueError, '回执不符'):
                    validate(restore_saved_story(row))
        with self.assertRaisesRegex(ValueError, '回执不符'):
            validate(dict(progress(), council_legacy=True))

    def test_malformed_or_duplicate_legacy_receipts_still_raise(self):
        for damaged in ('malformed', 'duplicate', 'integer', 'not_list'):
            with self.subTest(damaged=damaged):
                row = progress(legacy=True)
                if damaged == 'malformed':
                    row['receipt'][0] = 'invalid-receipt'
                elif damaged == 'duplicate':
                    row['receipt'][0] = row['receipt'][1]
                elif damaged == 'integer':
                    row['receipt'][0] = 123
                else:
                    row['receipt'] = {'bad': 'receipt'}
                with self.assertRaisesRegex(ValueError, '回执'):
                    validate(restore_saved_story(row))


class CouncilLegacyStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'purchase.json'
        self.actor = 0x10000034fa031
        self.store = self.reopen()
        self.store._commit(self.store.state)

    def reopen(self):
        return PurchaseStore(self.path, self.actor, {}, initial_wallets=dict(bound_silver=4321, xiuwei=765),
                             wall_clock=lambda: 1000., mono_clock=lambda: 100.)

    def write_story(self, row):
        document = json.loads(self.path.read_text('utf8'))
        document['story_opening'] = row
        self.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')

    def test_loading_old_save_is_read_only_and_persists_marker_on_next_commit(self):
        row = progress(legacy=True)
        self.write_story(row)
        original = self.path.read_bytes()
        loaded = self.reopen()
        self.assertEqual(loaded.state.story_opening, dict(row, council_legacy=True))
        self.assertEqual(loaded.state.wallets, self.store.state.wallets)
        self.assertEqual(self.path.read_bytes(), original)
        again = self.reopen()
        self.assertEqual(again.state.story_opening, loaded.state.story_opening)
        self.assertEqual(self.path.read_bytes(), original)
        loaded._commit(copy.deepcopy(loaded.state))
        persisted = json.loads(self.path.read_text('utf8'))['story_opening']
        self.assertEqual(persisted, dict(row, council_legacy=True))
        self.assertEqual(self.reopen().state.story_opening, persisted)

    def test_loading_new_save_preserves_full_receipts_without_marker(self):
        row = progress()
        self.write_story(row)
        original = self.path.read_bytes()
        loaded = self.reopen()
        self.assertEqual(loaded.state.story_opening, row)
        self.assertEqual(loaded.state.wallets, self.store.state.wallets)
        self.assertEqual(self.path.read_bytes(), original)

    def test_loading_corrupt_save_does_not_hide_errors_or_rewrite_file(self):
        malformed = progress(legacy=True)
        malformed['receipt'][0] = 'invalid-receipt'
        duplicate = progress(legacy=True)
        duplicate['receipt'][0] = duplicate['receipt'][1]
        wrong_count = progress(legacy=True)
        wrong_count['receipt'].pop()
        no_predecessor = dict(progress(18399), council_legacy=True)
        for damaged in (malformed, duplicate, wrong_count, no_predecessor):
            with self.subTest(damaged=damaged['quest'], receipt=damaged['receipt'][0]):
                self.write_story(damaged)
                original = self.path.read_bytes()
                with self.assertRaisesRegex(PurchaseError, '回执|议事前置'):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), original)


class CouncilLegacySessionTests(unittest.TestCase):
    def test_relogin_and_real_commit_keep_legacy_marker_without_gate_rewards(self):
        import quest_protocol as quest
        from static.test_career_session_integration import op
        from static.test_story_opening import OpeningTests
        from story_opening import REWARDS, SCHOOL_TARGETS

        play = OpeningTests()
        play.setUp()
        self.addCleanup(play.doCleanups)
        _, _, terrain, _ = play.late_story_fixture(18029, 4, 5047)
        play.late_story_load(10009)
        path = play.store.path
        document = json.loads(path.read_text('utf8'))
        current = document['story_opening']
        old_tokens = [token for token in current['receipt']
                      if int(token.split('.')[1], 16) not in GATES]
        self.assertEqual(len(current['receipt']) - len(old_tokens), 2)
        current['receipt'] = old_tokens
        before = copy.deepcopy(play.store.state)
        path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf8')

        def relogin():
            play.session = play.fixture.session = play.fixture.fresh()
            play.fixture.login(play.session)
            play.fixture.select(play.session, play.role)
            play.store = play.session.active[2].store
            play.session.npcs.terrain = play.session.dungeon.terrain = terrain
            play.late_story_load(play.session.travel.location['map_id'])

        relogin()
        self.assertIs(play.store.state.story_opening['council_legacy'], True)
        self.assertEqual(play.store.state.story_opening['receipt'], old_tokens)
        self.assertEqual(play.store.state.wallets, before.wallets)
        target, = SCHOOL_TARGETS[18029]
        terrain.pos = target['x'], target['y'], target['z'], target['layer']
        play.late_story_poll(play.session.npcs, play.session.dungeon)
        speaker = play.session.npcs.points[str(target['instance'])]['actor']
        self.assertIn(0xce5, map(op, play.send(0xcdc, struct.pack('>Q', speaker))))
        packets = play.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 18029, speaker, target['index']))
        self.assertIn(quest.EVENT_NOTIFY, map(op, packets))
        play.submit(18029)
        row = play.store.state.story_opening
        self.assertEqual(row['quest'], 2002)
        self.assertIs(row['council_legacy'], True)
        self.assertEqual(row['receipt'][:-1], old_tokens)
        self.assertEqual(len(row['receipt']), len(old_tokens) + 1)
        self.assertEqual(play.store.state.wallets['bound_silver'],
                         before.wallets['bound_silver'] + REWARDS[18029]['silver'])
        self.assertEqual(play.store.state.wallets['xiuwei'],
                         before.wallets.get('xiuwei', 0) + REWARDS[18029]['xiuwei'])
        saved = copy.deepcopy(row)
        wallets = copy.deepcopy(play.store.state.wallets)
        relogin()
        self.assertEqual(play.store.state.story_opening, saved)
        self.assertEqual(play.store.state.wallets, wallets)
        validate(play.store.state.story_opening)


if __name__ == '__main__':
    unittest.main()
