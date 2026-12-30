"""接续主控retry2实际通过的27002边界：只交27001/27005/27010三个原父任务。

同一真新角色/Store/冷Session；新增段只有原NPC交谈，无战斗或状态种入。
重型组合回放仅由父级顺序执行；模块导入与发现不加载Session。
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import tempfile
import time
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_tangmen_fresh_first_three_parents_v2_20261126'
FROZEN_V2 = 'static/test_story_tangmen_fresh_after_water_chain_20261126.py'
FROZEN_V2_SHA256 = '8cdb798d86630686af2973bb9cc958897ba423ff4db9352aa50b89f050812eee'
UPSTREAM = 'tmp/story_tangmen_fresh_after_water_parent_retry2_20261126/test_parent.py'
UPSTREAM_SHA256 = '32c104983b533a02fd3bc14115b7bf33f22e8d214d473fd9b3b17af86b5e0379'
UPSTREAM_RECIPE = 'tmp/story_tangmen_fresh_after_water_parent_retry2_20261126/parent_fixture_recipe.json'
UPSTREAM_RECIPE_SHA256 = 'ae8b6d91b189f3bd2a6bac348a40759d31cf78baf33e5d5756c7709ff70874a5'
UPSTREAM_AUDIT = 'static/story_tangmen_fresh_after_water_parent_20261126_audit.json'
UPSTREAM_AUDIT_SHA256 = '19a44549db849d2a99614b122bbe9559ceac05cd6095becda38a8e317d590dee'
UPSTREAM_METHOD = 'test_same_created_tangmen_quest17_through_branch14_stops_at_first_parent'
PARENTS = (27001, 27005, 27010)
STEPS = (27002, 27001, 27006, 27007, 27005, 27010)
TALKS = ((27002, 0, 1, 10116001, 125140, 109159),
         (27006, 0, 16, 10116022, 115436, 109712),
         (27007, 1, 2, 10116003, 113139, 114676),
         (27010, 0, 3, 10116004, 113988, 115213))
SOURCE_FILES = (
    'static/test_story_tangmen_fresh_first_three_parents_v2_20261126.py', UPSTREAM, FROZEN_V2,
    UPSTREAM_RECIPE, UPSTREAM_AUDIT,
    'tmp/story_tangmen_fresh_after_water_parent_review_20261126/parent_fixture_recipe.json',
    'actor_experience_state.py', 'actor_experience_rewards.py', 'native_items.py',
    'gm_online_level.py', 'static/attr_level_rows.json',
    'static/careers/career_skill_profiles.json',
    'tmp/story_tangmen_fresh_after_water_chain_20261126/candidate_v2/static/test_story_tangmen_fresh_after_water_chain_20261126.py',
    'tmp/story_tangmen_fresh_after_water_chain_20261126/exact_recipe_v2.json',
    'static/test_story_tangmen_fresh_water_chain_20261126.py',
    'tmp/story_tangmen_fresh_water_parent_review_20261126/test_parent.py',
    'static/test_story_opening.py', 'static/test_story_school_tangmen_shenwei.py',
    'static/test_career_session_integration.py', 'static/world_mobs/test_world_mob_runtime.py',
    'career_session.py', 'story_opening.py', 'native_world_npcs.py', 'native_world_mob_runtime.py',
    'native_purchase_store.py', 'quest_protocol.py',
    'static/story_school_openings.json', 'static/story_quest_rewards.json',
)


class TangmenFreshFirstThreeParentsTests(unittest.TestCase):
    def archive_run(self, play, run, audit):
        if play.fixture.root.exists():
            shutil.copytree(play.fixture.root, run / 'store')
        if audit['phase'] != 'upstream_v2_prefix':
            audit.update(last_story=copy.deepcopy(play.store.state.story_opening),
                         last_travel=copy.deepcopy(play.store.state.travel),
                         last_wallets=copy.deepcopy(play.store.state.wallets),
                         last_experience=copy.deepcopy(play.store.state.actor_experience),
                         last_powers=copy.deepcopy(play.store.state.powers),
                         last_level=play.session.role['level'])
        audit['fixture_events_tail'] = repr(play.fixture.events[-12:])
        audit['end_source_sha256'] = {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}
        audit['source_changed_during_run'] = {
            name: sha for name, sha in audit['end_source_sha256'].items()
            if sha != audit['start_source_sha256'][name]}
        (run / 'run.json').write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')

    def test_same_created_tangmen_first_three_parents_stops_at_27016(self):
        self.assertEqual(hashlib.sha256((ROOT / FROZEN_V2).read_bytes()).hexdigest(), FROZEN_V2_SHA256)
        self.assertEqual(hashlib.sha256((ROOT / UPSTREAM).read_bytes()).hexdigest(), UPSTREAM_SHA256,
                         '父级前缀copy变化，须先审阅新配方；不静默替换前缀')
        self.assertEqual(hashlib.sha256((ROOT / UPSTREAM_RECIPE).read_bytes()).hexdigest(), UPSTREAM_RECIPE_SHA256)
        self.assertEqual(hashlib.sha256((ROOT / UPSTREAM_AUDIT).read_bytes()).hexdigest(), UPSTREAM_AUDIT_SHA256)
        upstream_recipe = json.loads((ROOT / UPSTREAM_RECIPE).read_text('utf8'))
        upstream_evidence = json.loads((ROOT / UPSTREAM_AUDIT).read_text('utf8'))
        self.assertEqual(upstream_recipe['output_sha256'], UPSTREAM_SHA256)
        self.assertEqual(upstream_evidence['source_sha256'][UPSTREAM], UPSTREAM_SHA256)
        self.assertEqual(upstream_evidence['status'], 'production_finite_fresh_segment_verified')
        self.assertTrue(upstream_evidence['reward_once_duplicate_submit_and_cold_session_verified'])
        self.assertEqual(upstream_evidence['next_quest'], 27002)
        self.assertEqual(hashlib.sha256(Path(upstream_evidence['run']).read_bytes()).hexdigest(),
                         upstream_evidence['run_sha256'])
        self.assertEqual(json.loads(Path(upstream_evidence['run']).read_text('utf8'))['status'], 'passed')
        spec = importlib.util.spec_from_file_location('tangmen_passed_retry2_prefix_20261126', ROOT / UPSTREAM)
        upstream = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(upstream)
        import actor_experience_state
        from native_items import EquipmentItem
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        import quest_protocol as quest
        from static import test_story_opening as support
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain
        from story_opening import JIUHUA, SCHOOL_PATHS, reward_tokens, rows

        WORK.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix='replay_', dir=WORK))
        audit = dict(status='incomplete', career=4, phase='upstream_v2_prefix',
                     expected_start=27002, original_parents=list(PARENTS), completed_steps=[],
                     talks=[], rewards=[], added_enemy_count=0, added_casts=0,
                     upstream_v2_verified_before_this_delivery=True,
                     upstream_passed_evidence=dict(path=UPSTREAM_AUDIT, sha256=UPSTREAM_AUDIT_SHA256,
                         run=upstream_evidence['run'], run_sha256=upstream_evidence['run_sha256']),
                     historical_prefix_native_revives=upstream_evidence['native_revives'],
                     counter_boundary=upstream_evidence['counter_boundary'],
                     full_fresh_chain_verified=False, original_server_success_verified=False,
                     start_source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                          for name in SOURCE_FILES})
        print(f'[tangmen-first-three] evidence={run}', flush=True)
        captured = []
        opening_factory = support.OpeningTests

        class CapturedOpening(opening_factory):
            # 保留原helper的类描述符，父级copy才能在fresh前配置合法公共怪物规则。
            def __init__(self):
                super().__init__()
                captured.append(self)

        upstream_case = upstream.TangmenFreshAfterWaterChainTests(methodName=UPSTREAM_METHOD)
        original_archive = upstream_case.archive_continuation

        def archive_upstream(play, prefix_run, prefix_audit):
            prefix_audit['combined_replay_note'] = (
                '此retry2组合调用的延迟归档保存后续三父任务后的Store；'
                '准确27002边界保存在外层prefix_27002_store。')
            prefix_audit['combined_boundary_store'] = str(run / 'prefix_27002_store')
            original_archive(play, prefix_run, prefix_audit)

        # 把前缀的原cleanup注册到本用例，资源一直保留到新增段与归档结束。
        with patch.object(upstream, 'WORK', WORK / 'upstream_v2_replays'), \
                patch.object(upstream_case, 'addCleanup', self.addCleanup), \
                patch.object(upstream_case, 'archive_continuation', archive_upstream), \
                patch.object(support, 'OpeningTests', CapturedOpening):
            try:
                upstream_case.test_same_created_tangmen_quest17_through_branch14_stops_at_first_parent()
            finally:
                if captured:
                    self.addCleanup(self.archive_run, captured[0], run, audit)
        self.assertEqual(len(captured), 1)
        play, = captured
        session, store = play.session, play.store
        actor, store_path = play.role['actor_id'], store.path
        self.assertTrue(store_path.is_relative_to(play.fixture.root))
        self.assertEqual((session.role['actor_id'], session.role['career']), (actor, 4))
        from native_world_mob_runtime import POLICY, enabled as world_mobs_enabled
        self.assertTrue(world_mobs_enabled(play.fixture.root))
        self.assertEqual(json.loads((play.fixture.root / 'offline_world_mob_rules.json').read_text('utf8')),
                         dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto'))
        self.assertIsNotNone(session.world_mobs, '公共怪物由合法规则在正常fresh时创建，不手工构建runtime')
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (27002, 0))
        self.assertTrue(session.scene_ready)
        self.assertEqual(session.travel.location['map_id'], 10005)
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        held, completed = rows(store.state.story_opening, session.role['level'], 100)
        self.assertEqual({row.quest_id for row in held}, {27001, 27002})
        self.assertEqual(completed, {*JIUHUA, 14})
        start = SCHOOL_PATHS[4].index(27002)
        self.assertEqual(SCHOOL_PATHS[4][start:start + 7], (*STEPS, 27016))
        audit.update(phase='quest27002', actor=actor, isolated_store=str(store_path),
                     upstream_v2_passed_in_this_combined_run=True, prefix_cold_session_reused=True,
                     world_mob_rules=json.loads((play.fixture.root / 'offline_world_mob_rules.json').read_text('utf8')))
        shutil.copytree(play.fixture.root, run / 'prefix_27002_store')
        self.assertEqual(store.state.actor_experience, upstream_evidence['final_experience'])
        self.assertEqual(session.role['level'], store.state.actor_experience['level'])
        self.assertFalse(session.experience.pending)
        self.assertEqual(store.state.world_experience['pending'], [])
        initial = copy.deepcopy(store.state)
        initial_tokens = reward_tokens(initial.story_opening)
        rewards = json.loads((ROOT / 'static/story_quest_rewards.json').read_text('utf8'))
        terrain, clock = Terrain(), Clock()
        clock.now = max(time.monotonic(), session.npcs.clock())
        answered = set()

        def bind_client_inputs(current):
            self.enterContext(patch.object(current.npcs, 'terrain', terrain))
            self.enterContext(patch.object(current.npcs, 'clock', clock))
            self.enterContext(patch.object(current.travel, 'clock', clock))

        def complete_terrain():
            for key, scene, points in terrain.calls:
                if key not in answered:
                    terrain.results[key] = dict(scene=scene, points=[
                        dict(**point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for point in points])
                    answered.add(key)

        def reject(qid):
            saved = store.path.read_bytes()
            play.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved, qid)

        def talk(qid, index, slot, template, x, y):
            audit['phase'] = f'quest{qid}_meet{slot}'
            world = session.npcs
            point = world.points[str(slot)]
            self.assertEqual((point['template_id'], point['x'], point['y'], point['layer']),
                             (template, x, y, 0))
            terrain.pos = x, y, 1000, point['layer']
            clock.now = max(clock.now + 1, world.retry_at)
            for _ in range(6):
                clock.now = max(clock.now, world.retry_at)
                world.poll_replies()
                complete_terrain()
                if point['actor'] in world.visible:
                    break
            self.assertIn(point['actor'], world.visible, (qid, slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], npc_type=1),
                          play.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertEqual(world.talking, point['actor'])
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (qid, 0))
            saved = store.path.read_bytes()
            for invalid_qid, invalid_index in ((qid, 1 - index), (27016, 0)):
                packets = play.send(quest.NPC_TALK_REQ,
                                    struct.pack('>IQi', invalid_qid, point['actor'], invalid_index))
                self.assertNotIn(quest.EVENT_NOTIFY, map(op, packets))
                self.assertIn(quest.SNAPSHOT, map(op, packets))
                self.assertEqual(store.path.read_bytes(), saved, (invalid_qid, invalid_index))
            audit['phase'] = f'quest{qid}_talk{slot}'
            before = copy.deepcopy(store.state)
            raw = struct.pack('>IQi', qid, point['actor'], index)
            packets = play.send(quest.NPC_TALK_REQ, raw)
            self.assertIn(quest.EVENT_NOTIFY, map(op, packets))
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (qid, 1))
            for field in ('wallets', 'actor_experience', 'items', 'equipped'):
                self.assertEqual(getattr(store.state, field), getattr(before, field), (qid, field))
            self.assertEqual(reward_tokens(store.state.story_opening), reward_tokens(before.story_opening))
            saved = store.path.read_bytes()
            packets = play.send(quest.NPC_TALK_REQ, raw)
            self.assertNotIn(quest.EVENT_NOTIFY, map(op, packets))
            self.assertIn(quest.SNAPSHOT, map(op, packets))
            self.assertEqual(store.path.read_bytes(), saved, qid)
            audit['talks'].append(dict(quest=qid, index=index, slot=slot, template=template,
                                      actor=point['actor'], x=x, y=y, layer=point['layer']))

        def commit(qid, following):
            audit['phase'] = f'quest{qid}_commit'
            self.assertIs(play.session, session)
            self.assertIs(play.store, store)
            self.assertEqual((session.role['actor_id'], store.path), (actor, store_path))
            self.assertEqual(store.state.story_opening['quest'], qid)
            before = copy.deepcopy(store.state)
            tokens = reward_tokens(before.story_opening)
            level = session.role['level']
            if qid in PARENTS:
                reward = rewards[str(qid)]
                credit = reward['experience'] if not reward['exp_max_level'] or level <= reward['exp_max_level'] else 0
                expected = copy.deepcopy(before)
                actor_experience_state.credit(expected, dict(session.role), credit)
            play.submit(qid)
            audit['last_submit_observed_story'] = copy.deepcopy(store.state.story_opening)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (following, 0))
            if qid in PARENTS:
                self.assertEqual(store.state.wallets['bound_silver'], before.wallets['bound_silver'] + reward['silver'])
                self.assertEqual(store.state.actor_experience, expected.actor_experience)
                self.assertEqual(session.role['level'], expected.actor_experience['level'])
                self.assertFalse(session.experience.pending)
                self.assertEqual(reward_tokens(store.state.story_opening)[:-1], tokens)
                self.assertEqual(len(reward_tokens(store.state.story_opening)), len(tokens) + 1)
                for good in reward['goods']:
                    self.assertIn(good['career'], (None, 4))
                    self.assertIn(good['kind'], ('item', 'equip'))
                    old = sum((1 if isinstance(item, EquipmentItem) else item.count) for item in before.items
                              if item.template_id == good['id'] and item.flags == int(good['bound']))
                    new = sum((1 if isinstance(item, EquipmentItem) else item.count) for item in store.state.items
                              if item.template_id == good['id'] and item.flags == int(good['bound']))
                    self.assertEqual(new, old + good['count'], (qid, good))
                audit['rewards'].append(dict(quest=qid, silver=reward['silver'], experience=credit,
                                            level_at_commit=level, experience_cap=reward['exp_max_level'],
                                            experience_before=before.actor_experience,
                                            experience_after=copy.deepcopy(store.state.actor_experience)))
            else:
                self.assertNotIn(str(qid), rewards)
                for field in ('wallets', 'actor_experience', 'items', 'equipped'):
                    self.assertEqual(getattr(store.state, field), getattr(before, field), (qid, field))
                self.assertEqual(reward_tokens(store.state.story_opening), tokens)
            audit['completed_steps'].append(qid)
            audit['phase'] = f'quest{following}'
            reject(qid)
            self.assertEqual(session.travel.location['map_id'], 10005)
            self.assertIsNone(store.state.travel['instance'])
            self.assertIsNone(store.state.travel['pending'])
            print(f'[tangmen-first-three] committed={qid} next={following}', flush=True)

        bind_client_inputs(session)
        for qid in (*STEPS, 27015, 27016):
            reject(qid)
        talk(*TALKS[0])
        reject(27001)
        commit(27002, 27001)
        commit(27001, 27006)
        reject(27007)
        reject(27005)
        talk(*TALKS[1])
        reject(27007)
        reject(27005)
        commit(27006, 27007)
        reject(27007)
        reject(27005)
        talk(*TALKS[2])
        reject(27005)
        commit(27007, 27005)
        commit(27005, 27010)
        reject(27010)
        talk(*TALKS[3])
        commit(27010, 27016)
        self.assertEqual(audit['completed_steps'], list(STEPS))
        self.assertEqual([entry['quest'] for entry in audit['rewards']], list(PARENTS))
        self.assertEqual(store.state.wallets['bound_silver'], initial.wallets['bound_silver'] + 65)
        self.assertEqual(sum(entry['experience'] for entry in audit['rewards']), 105)
        expected_total = copy.deepcopy(initial)
        actor_experience_state.credit(expected_total,
            dict(session.role, level=initial.actor_experience['level']),
            sum(entry['experience'] for entry in audit['rewards']))
        self.assertEqual(store.state.actor_experience, expected_total.actor_experience)
        self.assertEqual(session.role['level'], expected_total.actor_experience['level'])
        self.assertEqual(len(reward_tokens(store.state.story_opening)), len(initial_tokens) + 3)
        self.assertEqual(reward_tokens(store.state.story_opening)[:len(initial_tokens)], initial_tokens)
        held, completed = rows(store.state.story_opening, session.role['level'], 100)
        self.assertEqual({row.quest_id for row in held}, {27015, 27016})
        self.assertEqual(completed, {*JIUHUA, 14, *STEPS})
        self.assertTrue(all(not any(row.counters) for row in held))
        for qid in (*STEPS, 27015, 27016):
            reject(qid)
        before = copy.deepcopy(store.state)
        self.assertEqual(PurchaseStore(store_path, actor, store.policies).state, before)
        self.assertFalse(session.experience.pending)
        self.assertEqual(store.state.world_experience['pending'], [])
        audit['phase'] = 'cold_session_recheck'
        session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        self.assertIsNot(play.session, session)
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        session, store = play.session, play.store
        self.assertTrue(world_mobs_enabled(play.fixture.root))
        self.assertIsNotNone(session.world_mobs)
        bind_client_inputs(session)
        self.assertIn(quest.SNAPSHOT, map(op, play.send(0xd47, struct.pack('>III', 10005, 0, 0))))
        self.assertEqual((session.role['actor_id'], session.role['career'], store.path), (actor, 4, store_path))
        self.assertEqual(session.travel.location['map_id'], 10005)
        self.assertEqual(session.role['level'], before.actor_experience['level'])
        self.assertTrue(session.scene_ready)
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        self.assertFalse(session.experience.pending)
        self.assertEqual(store.state.world_experience['pending'], [])
        for field in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(store.state, field), getattr(before, field), field)
        for qid in (*STEPS, 27015, 27016):
            reject(qid)
        held, completed = rows(store.state.story_opening, session.role['level'], 100)
        self.assertEqual({row.quest_id for row in held}, {27015, 27016})
        self.assertEqual(completed, {*JIUHUA, 14, *STEPS})
        self.assertEqual(PurchaseStore(store_path, actor, store.policies).state, store.state)
        self.assertEqual({name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in SOURCE_FILES}, audit['start_source_sha256'])
        audit.update(status='passed', phase='stopped_at_27016', next_quest=27016,
                     next_parent=27015, next_parent_completed=False, original_parent_count=3,
                     cold_session_verified=True, final_experience=copy.deepcopy(store.state.actor_experience),
                     actual_added_silver=store.state.wallets['bound_silver'] - initial.wallets['bound_silver'])
        print(f'[tangmen-first-three] passed evidence={run}', flush=True)


if __name__ == '__main__':
    unittest.main()
