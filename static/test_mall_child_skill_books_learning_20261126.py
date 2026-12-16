"""当前9本师妹技能书学习consumer；复用CareerSession，运行写入仅限系统临时目录。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import child_adoption
import child_care
import child_skill_books
from native_purchase_store import Offer
import native_purchase_store as saves
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static.test_mall_sister_face_reset_pending_20261126 import temp_write_guard, WRITES

SOURCE = ROOT / 'static/companions/child_mall_skill_books_original_20261119.json'
BOOKS = json.loads(SOURCE.read_bytes())['books']
EVIDENCE = dict(original_rules=[], learn_calls=[], rejection_cases=[])


def input_hashes():
    paths = ['native_children.py', 'native_gifts.py', 'child_skill_books.py', 'child_protocol.py',
        'native_purchase_store.py', 'native_inventory_store.py', 'native_items.py', 'native_mall.py',
        'career_session.py', 'gift_catalog.py', 'native_growth_profile.py', 'achievement_events.py',
        'child_state.py', 'child_adoption.py', 'child_care.py',
        'static/test_career_session_integration.py', 'static/companions/test_child_protocol.py',
        'static/test_mall_sister_face_reset_pending_20261126.py',
        'static/test_mall_child_skill_books_learning_20261126.py',
        'static/companions/child_mall_skill_books_original_20261119.json',
        'static/companions/child_mall_passive_rank_rows_20261119.json',
        'static/companions/child_skill_progression_original_20261119.json']
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}


class ChildSkillBookLearningTests(unittest.TestCase):
    def test_nine_original_effects_and_all_rank_ids_match_current_rules(self):
        catalog = dict(items={}, unsupported={})
        child_skill_books.apply_gift_rules(catalog)
        ranks = child_skill_books.passive_ranks()
        groups = json.loads(child_skill_books.RANKS.read_bytes())['groups']
        progression = json.loads((ROOT / 'static/companions/child_skill_progression_original_20261119.json').read_bytes())
        progression = {row[0]: row for row in progression['ranks']}
        self.assertEqual(len(BOOKS), 9)
        for key, original in BOOKS.items():
            with self.subTest(item=key):
                item, rule = original['item'], catalog['items'][key]
                first, last = original['skill_id'], original['last_rank_id']
                self.assertEqual(item['other_effect'], f'LearnChildSkill({first})')
                self.assertEqual(rule['mode'], 'native_child_skill_book')
                self.assertEqual((rule['script'], rule['condition']), (item['other_effect'], item['condition']))
                self.assertEqual((rule['child_skill'], rule['child_skill_last_rank'], rule['child_skill_collection']),
                                 (first, last, original['collection']))
                self.assertEqual((item['use_num'], item['batch_max']), (1, 1))
                self.assertEqual(rule['grants'], [])
                self.assertIn('GetActorChildNum()==0', item['condition'])
                self.assertIn(f'CanLearnChildSkill({first})', item['condition'])
                self.assertEqual(len(groups[str(first)]), last - first + 1)
                for skill in range(first, last + 1):
                    self.assertEqual(ranks[skill], (first, groups[str(first)][skill - first]))
                    self.assertEqual(progression[skill][1], first)
                EVIDENCE['original_rules'].append(dict(item=int(key), name=item['name'],
                    effect=item['other_effect'], condition=item['condition'], first_rank=first, last_rank=last,
                    rank_count=last - first + 1, collection=original['collection'],
                    level_one_additional_id=original['level_one_additional_id'],
                    source_row_offset=original['source_row_offset']))

    def test_each_book_rejects_no_child_batch_and_known_first_or_last_rank(self):
        fixture = roles.CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], career=5, level=160)
        save_roles(fixture.root / 'offline_roles.json', [role])
        session = fixture.fresh()
        self.addCleanup(session.close)
        fixture.login(session)
        fixture.select(session, role)
        mall, actor = session.active[2], role['actor_id']
        store = mall.store
        proposed = deepcopy(store.state)
        for key in BOOKS:
            store._deliver(proposed, Offer('fixture.learning.' + key, int(key), 1, 'points', 0, 0), 2)
        store._commit(proposed)
        mall._restore()
        self.assertEqual(store.state.children['children'], [])
        callback = 200

        def reject_all(stage, notice=None, batch=1):
            nonlocal callback
            before = deepcopy(store.state)
            saved = store.path.read_bytes()
            bag = deepcopy(mall.items.bag.items)
            profile = deepcopy(session.profile)
            for key, original in BOOKS.items():
                with self.subTest(stage=stage, item=key):
                    callback += 1
                    item = next(i for i in store.state.items if i.template_id == int(key))
                    body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, batch, 0, 0, callback)
                    packets = session.handle_request(0x3e80, roles.partner_request(0x3e80, actor, body))
                    response, = [p for p in packets if roles.op(p) == 0x3e81]
                    self.assertEqual(struct.unpack_from('>i', response, 13)[0], -120008)
                    self.assertNotIn(0x7b32, [roles.op(p) for p in packets])
                    self.assertNotIn(0x7b46, [roles.op(p) for p in packets])
                    if notice is not None:
                        self.assertTrue(any(notice.encode() in p for p in packets))
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(mall.items.bag.items, bag)
                    self.assertEqual(session.profile, profile)
                    EVIDENCE['rejection_cases'].append(dict(stage=stage, item=int(key), result=-120008,
                        source_count=item.count, disk_sha256=hashlib.sha256(saved).hexdigest(),
                        opcodes=[hex(roles.op(p)) for p in packets]))

        reject_all('no_child', child_skill_books.NEEDS_CHILD)
        proposed = deepcopy(store.state)
        stamp = int(store.wall_clock())
        proposed.children['children'].append(child_adoption.new_child(
            dict(name='学习隔离', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020058, now=stamp, career=5))
        child_care.settle(proposed.children, stamp)
        store._commit(proposed)
        mall._restore()
        reject_all('batch_two', batch=2)
        progression = json.loads((ROOT / 'static/companions/child_skill_progression_original_20261119.json').read_bytes())['ranks']
        for stage, field in (('already_first_rank', 'skill_id'), ('already_last_rank', 'last_rank_id')):
            proposed = deepcopy(store.state)
            learned = {row['skill_id']: row[field] for row in BOOKS.values()}
            proposed.children['skills']['entries'] = [[skill, 0, 0] for skill in learned.values()]
            proposed.children['skills']['collect_value'] = sum(row[6] for row in progression
                if row[1] in learned and row[0] <= learned[row[1]])
            store._commit(proposed)
            mall._restore()
            reject_all(stage, child_skill_books.ALREADY_LEARNED)


def main():
    sys.addaudithook(temp_write_guard)
    before, started = input_hashes(), time.monotonic()
    if '--career-existing' in sys.argv:
        suite = unittest.TestSuite([roles.CareerSessionTests('test_mall_child_skill_books_draw_learning_and_relogin')])
    elif names := [arg for arg in sys.argv[1:] if arg.startswith('test_')]:
        suite = unittest.TestSuite(ChildSkillBookLearningTests(name) for name in names)
    else:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ChildSkillBookLearningTests)
    original_learn = child_skill_books.learn

    def tracked_learn(children, rule):
        event = dict(item=rule['id'], skill=rule['child_skill'], last_rank=rule['child_skill_last_rank'],
            script=rule['script'], before=deepcopy(children['skills']))
        EVIDENCE['learn_calls'].append(event)
        try:
            result = original_learn(children, rule)
        except Exception as error:
            event.update(raised=type(error).__name__, reason=str(error))
            raise
        event.update(after=deepcopy(children['skills']), learn_returned_successfully=True)
        return result

    with patch('child_skill_books.learn', new=tracked_learn):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = input_hashes()
    report = dict(schema='child-skill-books-learning-run-20261126-v1',
        mode='existing_career_session' if '--career-existing' in sys.argv else 'nine_book_rule_and_rejection_supplement',
        selected_tests=[arg for arg in sys.argv[1:] if arg.startswith('test_')],
        store_version=saves.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3), sources_stable=before == after,
        source_hashes_before=before, source_hashes_after=after,
        failures=[dict(test=str(t), traceback=trace) for t, trace in result.failures],
        errors=[dict(test=str(t), traceback=trace) for t, trace in result.errors],
        system_temp_only_enforced=True, write_destinations=sorted(WRITES), evidence=EVIDENCE,
        evidence_note='learn返回事件只是草稿修改；持久化/协议成功由实际CareerSession测试断言，不能将写盘失败前的learn返回计作学习成功。')
    target = Path(tempfile.mkdtemp(prefix='child_skill_books_learning_run_')) / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
