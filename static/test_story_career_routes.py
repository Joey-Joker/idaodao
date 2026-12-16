"""按原职业枚举核对入口、返门交付及公共章节汇合；仅操作临时角色。"""
import copy
import gc
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import quest_protocol as q
import story_opening as main


ROOT = Path(__file__).resolve().parents[1]
CAREERS = {row['enum']: row for row in json.loads(
    (ROOT / 'static/careers/career_skill_profiles.json').read_text('utf8'))['careers']}
SCHOOLS = json.loads((ROOT / 'static/story_school_openings.json').read_text('utf8'))
# 返回任务、首个主任务、首个桥段、门派章末、公共首任务、杭州本门接洽。
# 枚举取自职业原表，任务编号取自已保存的门派及公共任务资源。
ROUTES = {
    'AC_WUDANG': (15, 30601, 31200, 30630, 5414, 5417),
    'AC_HUASHAN': (11, 3601, 3952, 3628, 5414, 5401),
    'AC_BADAO': (12, 1901, 1829, 1929, 5414, 5412),
    'AC_GAIBANG': (13, 28801, 28801, 28830, 5414, 5411),
    'AC_TANGMEN': (14, 27001, 27002, 27160, 5414, 5413),
    'AC_WUDU': (23, 36001, 36001, 36025, 5414, 5419),
    'AC_SHAOLIN': (26, 25070, 25200, 25091, 25093, None),
    'AC_BAIHUA': (16, 32401, 32401, 32425, 5414, 5418),
    'AC_SHENDAO': (24, 39601, 39701, 39627, 5414, 5470),
    'AC_YIHUA': (25, 35001, 35001, 35029, 5414, 5471),
    'AC_CONGLONG': (27, 2601, 26001, 25109, 25093, None),
    'AC_CHANGSHENG': (28, 3420, 17954, 25111, 25093, None),
    'AC_WANXIANG': (29, 3485, 17170, 3486, 5414, 5472),
}


class CareerRouteCatalogTests(unittest.TestCase):
    def test_original_enums_cover_every_career_without_guessing_ids(self):
        self.assertEqual(set(CAREERS), set(ROUTES) | {'AC_XUEYI'})
        self.assertEqual(set(main.SCHOOLS),
                         {CAREERS[enum]['career_id'] for enum in ROUTES})
        for enum, (entry, first, active, last, public, reunion) in ROUTES.items():
            with self.subTest(career=CAREERS[enum]['display_name']):
                career = CAREERS[enum]['career_id']
                school = SCHOOLS[str(career)]
                self.assertEqual((school['quest'], school['first']), (entry, first))
                path = main.story_path(public, career)
                self.assertLess(path.index(entry), path.index(active))
                self.assertLessEqual(path.index(active), path.index(first))
                self.assertEqual(path[path.index(public) - 1], last)
                self.assertEqual(len(path), len(set(path)))
                if reunion:
                    self.assertIn(reunion, path)
                    self.assertEqual(set(path) & {row[5] for row in ROUTES.values() if row[5]},
                                     {reunion})

    def test_public_snapshots_keep_only_the_actual_school_prerequisites(self):
        entries = {route[0] for route in ROUTES.values()}
        for enum, (entry, _, _, _, public, _) in ROUTES.items():
            with self.subTest(career=CAREERS[enum]['display_name']):
                career = CAREERS[enum]['career_id']
                path = main.story_path(public, career)
                progress = dict(quest=public, route=career, since=1760000000, bits=0,
                    receipt=[f"{'a' * 32}.{qid:064x}"
                             for qid in path[:path.index(public)] if qid in main.PAID])
                main.validate(progress)
                accepted, committed = main.rows(progress, 100, 1760000100)
                self.assertEqual({row.quest_id for row in accepted}, {public})
                self.assertEqual(committed & entries, {entry})
                self.assertTrue(set(main.JIUHUA) <= committed)
                other_public = 25093 if public == 5414 else 5414
                with self.assertRaisesRegex(ValueError, '主线缺少对应门派前置'):
                    main.story_path(other_public, career)

    def test_snow_route_and_legacy_shaolin_route_remain_distinct(self):
        snow = CAREERS['AC_XUEYI']['career_id']
        self.assertNotIn(snow, main.SCHOOL_PATHS)
        self.assertEqual(main.story_path(2700), main.story_path(16502))
        self.assertFalse(set(main.story_path(2700)) & set(main.JIUHUA))
        with self.assertRaisesRegex(ValueError, '主线缺少对应门派前置'):
            main.story_path(5414, snow)
        with self.assertRaisesRegex(ValueError, '主线缺少对应门派前置'):
            main.story_path(25093, snow)
        with self.assertRaisesRegex(ValueError, '主线缺少对应门派前置'):
            main.story_path(5414)
        self.assertEqual(main.story_path(25093),
                         main.story_path(25093, CAREERS['AC_CHANGSHENG']['career_id']))


class CareerRouteReplayTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.play = opening.OpeningTests()
        self.play.setUp()
        self.addCleanup(self.release_session)

    def release_session(self):
        self.play.doCleanups()
        del self.play
        # 真实会话有回调环；逐职业回放已复现批量创建后的 MemoryError。
        gc.collect()

    def configure(self, expanded):
        p = self.play
        if expanded:
            p.use_expanded_dungeon_rules()
        else:
            from native_dungeon_runtime import MAPS, POLICY
            rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
            (p.fixture.root / 'offline_dungeon_rules.json').write_text(
                json.dumps(rules), encoding='utf8')
            p.session = p.fixture.session = p.fixture.fresh()
            p.fixture.login(p.session)
        self.assertEqual(p.session.expanded, expanded)

    def checkpoint(self, stage, bits=0):
        p = self.play
        path = main.story_path(stage, p.role['career'])
        state = copy.deepcopy(p.store.state)
        state.story_opening = dict(quest=stage, bits=bits,
            since=int(p.session.calendar.force_quick.clock()),
            receipt=[f"{'a' * 32}.{qid:064x}"
                     for qid in path[:path.index(stage)] if qid in main.PAID])
        p.store._commit(state)

    def load(self, map_id):
        return self.play.send(0xd47, struct.pack('>III', map_id, 0, 0))

    def move(self, transfer):
        from native_travel_catalog import tables, transfer_location
        p = self.play
        target = transfer_location(tables()[1][transfer])
        p.session.travel.story_transfer(transfer, target)
        self.load(target['map_id'])

    def check_route(self, enum, expanded):
        from static.test_career_session_integration import op
        from native_purchase_store import PurchaseStore
        p = self.play
        self.configure(expanded)
        career = CAREERS[enum]['career_id']
        snow = enum == 'AC_XUEYI'
        self.assertEqual(p.start(career), 13950 if snow else 10001)
        progress = p.store.state.story_opening
        self.assertEqual(progress['quest'], 2700 if snow else 31)
        main.validate(progress)
        accepted, committed = main.rows(progress, p.role['level'],
                                        p.session.calendar.force_quick.clock())
        self.assertEqual({row.quest_id for row in accepted}, {2700} if snow else {1, 31})
        self.assertFalse(committed)
        if snow:
            quick = p.session.calendar.force_quick
            with patch.object(quick, 'clock', return_value=progress['since']):
                p.submit(2700, -1)
            with patch.object(quick, 'clock', return_value=progress['since'] + 1):
                p.submit(2700)
            self.assertEqual(p.store.state.story_opening['quest'], 16822)
            p.submit(31, -1)
            return

        entry, first, active, last, public, reunion = ROUTES[enum]
        school = SCHOOLS[str(career)]
        self.checkpoint(10, 1)
        p.submit(10)
        entrance = school['stages'][str(entry)]['children']
        self.assertEqual(p.store.state.story_opening['quest'], entrance[0] if entrance else entry)
        quick = p.session.calendar.force_quick
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        self.assertEqual(p.store.state.travel['pending']['teleport_id'], school['transfer'])
        self.load(school['destination']['map_id'])
        for stage in (*entrance, entry):
            self.assertEqual(p.store.state.story_opening['quest'], stage)
            for target in main.SCHOOL_TARGETS[stage]:
                if target['kind'] == 'QRT_NPC_TALK':
                    p.talk(stage, target['index'], target['instance'])
                else:
                    self.assertEqual(target['kind'], 'QRT_ENTER_AREA')
                    with p.area_sample(target['x'], target['y'], layer=target['layer']):
                        quick.story.poll()
            p.submit(stage)
        self.assertEqual(p.store.state.story_opening['quest'], active)
        held, done = main.rows(p.store.state.story_opening, p.role['level'], quick.clock())
        self.assertIn(first, {row.quest_id for row in held})
        self.assertEqual(done & {route[0] for route in ROUTES.values()}, {entry})
        wrong = next(route[0] for route in ROUTES.values() if route[0] != entry)
        saved = copy.deepcopy(p.store.state)
        p.submit(wrong, -1)
        self.assertEqual(p.store.state, saved)

        self.checkpoint(last)
        if public == 5414:
            if enum == 'AC_GAIBANG':
                p.talk(last, 0, 35)
                p.talk(last, 1, 36)
            if enum == 'AC_WANXIANG':
                p.submit(last)
                self.assertEqual(p.store.state.story_opening['quest'], public)
            self.move(1031)
            if enum != 'AC_WANXIANG':
                with p.area_sample(137680, 85739, 10082):
                    quick.story.poll()
                p.submit(last)
        else:
            if enum == 'AC_SHAOLIN':
                p.talk(last, 0, 118)
                started = p.store.state.story_opening['since']
                with patch.object(quick, 'clock', return_value=started + 15):
                    quick.story.poll()
                    p.talk(last, 2, 118)
            else:
                # 从已完成本章所有子桥段的合法检查点交付父任务。
                self.move(1034)
            p.submit(last)
        progress = copy.deepcopy(p.store.state.story_opening)
        self.assertEqual((progress['quest'], progress['route']), (public, career))
        self.assertEqual(PurchaseStore(p.store.path, p.store.actor, p.store.policies).state.story_opening,
                         progress)
        target, = main.SCHOOL_TARGETS[public]
        p.talk(public, target['index'], target['instance'])
        p.submit(public)
        self.assertEqual(p.store.state.story_opening['quest'], 5415 if reunion else 25094)
        if reunion:
            target, = main.SCHOOL_TARGETS[5415]
            p.talk(5415, target['index'], target['instance'])
            p.submit(5415)
            self.assertEqual(p.store.state.story_opening['quest'], reunion)
            wrong_reunion = next(route[5] for route in ROUTES.values()
                                 if route[5] and route[5] != reunion)
            p.submit(wrong_reunion, -1)
            target, = main.SCHOOL_TARGETS[reunion]
            p.talk(reunion, target['index'], target['instance'])
            p.submit(reunion)
            self.assertEqual(p.store.state.story_opening['quest'], 5661)

    def check_snow_delivery(self, expanded):
        p = self.play
        self.configure(expanded)
        p.start(CAREERS['AC_XUEYI']['career_id'])
        self.checkpoint(16502, 1)
        self.move(1054)
        p.submit(16502)
        self.assertEqual(p.store.state.story_opening['quest'], 2801)
        held, _ = main.rows(p.store.state.story_opening, p.role['level'],
                            p.session.calendar.force_quick.clock())
        self.assertEqual(next(row for row in held if row.quest_id == 2801).counters[:2], (1, 1))
        # 两个原目标均已完成，父任务应可交付；不猜测原表之后的任务。
        p.submit(2801)


def route_test(enum, expanded):
    def replay(self):
        self.check_route(enum, expanded)
    return replay


def snow_delivery_test(expanded):
    def replay(self):
        self.check_snow_delivery(expanded)
    return replay


for _enum in CAREERS:
    for _expanded in (False, True):
        _mode = 'expanded' if _expanded else 'normal'
        setattr(CareerRouteReplayTests, f'test_{_enum.lower()}_{_mode}',
                route_test(_enum, _expanded))
for _expanded in (False, True):
    _mode = 'expanded' if _expanded else 'normal'
    setattr(CareerRouteReplayTests, f'test_xueyi_completed_parent_delivery_{_mode}',
            snow_delivery_test(_expanded))


if __name__ == '__main__':
    unittest.main()
