"""只读核对 type16 技能账本、独立 type425 投影与领奖幂等边界。"""
from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


class Type16LedgerScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / 'static/achievements/catalog.json').read_text(encoding='utf-8'))

    def test_type16_condition391_is_only_linked_to_achievement729(self):
        rows = [(int(rid), row) for rid, row in self.catalog['requirements'].items()
                if row['eAchvReqType'] == 16]
        self.assertEqual([rid for rid, _ in rows], [391])
        links = [(aid, slot) for aid, row in self.catalog['definitions'].items()
                 for slot in range(1, 17) if row.get(f'dwAchvReqId{slot}') == 391]
        self.assertEqual(links, [('729', 1)])

    def test_learning_book_ledger_is_not_a_per_skill_career_ledger(self):
        progress = source('achievement_progress.py')
        state = source('skill_book_state.py')
        books = source('native_skill_books.py')
        self.assertNotIn('kind == 16:', progress)
        self.assertIn("set(original)!={'career','unlocks','receipt'}", state)
        self.assertIn("pair=[1200000,row['pairs'][career]]", books)
        self.assertIn("proposed.skill_books=dict(progress,career=career,unlocks=pair,receipt=dict(token=", books)

    def test_book_commit_and_replay_are_atomic_for_the_current_receipt(self):
        books = source('native_skill_books.py')
        commit = books.index('_commit_learning(store,before,proposed)')
        publish = books.index("self.emit('skill_book_learned'")
        self.assertLess(commit, publish)
        self.assertIn("if 'receipt'in progress and progress['receipt']['token']==token:", books)
        self.assertIn(r"token=hashlib.sha256(self.nonce.encode()+b'\0'+bytes(inner)).hexdigest()", books)

    def test_type425_uses_a_separate_literal_book_ledger(self):
        progress = source('achievement_progress.py')
        self.assertIn('if kind == 425:', progress)
        self.assertIn('from literal_skill_books import unlocked', progress)
        self.assertIn('return int(param in self._learned)', progress)

    def test_generic_completion_and_level_claim_have_persisted_duplicate_guards(self):
        handler = source('native_achievements.py')
        self.assertIn('pending = set(ids) - conditions.completed.keys()', handler)
        self.assertIn('if rank > max(1, claimed):', handler)
        self.assertIn("ensure(draft)['claimed_levels'][str(line)] = rank", handler)
        self.assertIn('store._commit(draft)', handler)


if __name__ == '__main__':
    unittest.main()
