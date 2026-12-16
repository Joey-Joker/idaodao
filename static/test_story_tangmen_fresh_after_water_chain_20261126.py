"""接续冻结水榭用例的同一新唐门：17→6/7/8/9/10/14→待办27002。

只完成6个原父任务（含其原子桥段），不提交第7个父任务27001。
重型回放由父级顺序执行；导入/发现不加载Session。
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
WORK = ROOT / 'tmp/story_tangmen_fresh_after_water_chain_20261126'
PARENTS = (6, 7, 8, 9, 10, 14)
STEPS = (17, 18, 19, 20, 6, 7, 21, 22, 8, 9, 10, 14)
PREFIX_SHA256 = 'f4790789565cad4b8f56ec5e394becd13829d7c978da98ae5e43c4ffa861372b'
PARENT_PREFIX = 'tmp/story_tangmen_fresh_water_parent_review_20261126/test_parent.py'
PARENT_PREFIX_SHA256 = '0b1ced192cfa880a16b034693669d2b6c119adb43986a8a898b5c2d50cba56ec'
SOURCE_FILES = (
    'static/test_story_tangmen_fresh_after_water_chain_20261126.py',
    'static/test_story_tangmen_fresh_water_chain_20261126.py',
    'static/test_story_school_tangmen_shenwei.py', 'static/test_story_opening.py',
    'static/test_career_session_integration.py',
    'static/world_mobs/test_world_mob_runtime.py',
    'career_session.py', 'story_opening.py', 'story_dungeon.py', 'story_places.py',
    'native_dungeon_runtime.py', 'native_dungeon_units.py',
    'native_world_mob_runtime.py', 'native_world_npcs.py', 'native_instances.py', 'native_travel.py',
    'native_basic_attacks.py', 'static/story_school_openings.json',
    'static/story_quest_rewards.json', 'static/jiuhua_story_npcs.json',
    PARENT_PREFIX,
)


class TangmenFreshAfterWaterChainTests(unittest.TestCase):
    def archive_run(self, play, run, audit):
        # 未绑定方法共用此宿主；按前缀自己的来源集合归档，保留其cleanup契约。
        audit['combined_replay_note'] = '本次组合调用的延迟归档保存接续后的实际Store；水榭17检查点另存在外层prefix_quest17_store。'
        if play.fixture.root.exists():
            shutil.copytree(play.fixture.root, run / 'store')
        audit['end_source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                      for name in audit['start_source_sha256']}
        audit['source_changed_during_run'] = {name: digest
            for name, digest in audit['end_source_sha256'].items()
            if digest != audit['start_source_sha256'][name]}
        (run / 'run.json').write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    def archive_continuation(self, play, run, audit):
        if play.fixture.root.exists():
            shutil.copytree(play.fixture.root, run / 'store')
        if audit['phase'] != 'frozen_fresh_water_prefix':
            audit.update(last_story=copy.deepcopy(play.store.state.story_opening),
                         last_travel=copy.deepcopy(play.store.state.travel),
                         last_level=play.session.role['level'],
                         last_powers=copy.deepcopy(play.store.state.powers))
        audit.update(fixture_events_tail=repr(play.fixture.events[-12:]),
                     end_source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                        for name in SOURCE_FILES})
        audit['source_changed_during_run'] = {
            name: digest for name, digest in audit['end_source_sha256'].items()
            if digest != audit['start_source_sha256'][name]}
        (run / 'run.json').write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    def test_same_created_tangmen_quest17_through_branch14_stops_at_first_parent(self):
        self.assertEqual(hashlib.sha256((ROOT / PARENT_PREFIX).read_bytes()).hexdigest(),
                         PARENT_PREFIX_SHA256, '父级前缀副本变化须重核配方；不能静默替换')
        spec = importlib.util.spec_from_file_location('tangmen_parent_water_prefix_20261126', ROOT / PARENT_PREFIX)
        prefix = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prefix)
        method = prefix.TangmenFreshWaterChainTests.test_created_tangmen_bamboo_then_water_pavilion_and_cold_reward_once
        # 只改变新运行的归档目录；父级副本/冻结产物及游戏输入不变。
        with patch.object(prefix, 'WORK', WORK / 'prefix_replays'):
            self.run_with_prefix(method)

    def run_with_prefix(self, prefix_method):
        # 父级可传入其已核准的独占前缀副本方法；不改冻结前缀，不patch它的meet。
        from intro_protocol import build_generic_event
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from native_dungeon_units import position
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        import quest_protocol as quest
        from static import test_story_opening as support
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain, request
        from story_opening import JIUHUA, SCHOOL_PATHS, STORY_MOBS, reward_tokens, rows

        self.assertEqual(hashlib.sha256((ROOT / SOURCE_FILES[1]).read_bytes()).hexdigest(),
                         PREFIX_SHA256, '冻结水榭前缀有变化，须父级核对后重新准备候选')
        WORK.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix='replay_', dir=WORK))
        audit = dict(status='incomplete', career=4, phase='frozen_fresh_water_prefix',
                     original_parents=list(PARENTS), completed_steps=[], rewards=[],
                     dungeon_kills=[], public_deaths=[], casts=0, deaths=0, revives=0,
                     original_server_event_success_verified=False,
                     full_fresh_school_chain_verified=False,
                     start_source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                          for name in SOURCE_FILES})
        prefix_file = Path(prefix_method.__code__.co_filename).resolve()
        audit['prefix_callable'] = dict(module=prefix_method.__module__,
            method=prefix_method.__qualname__, path=str(prefix_file),
            sha256=hashlib.sha256(prefix_file.read_bytes()).hexdigest())
        print(f'[tangmen-after-water] evidence={run}', flush=True)
        captured = []
        opening_factory = support.OpeningTests

        def capture_opening():
            play = opening_factory()
            captured.append(play)
            return play

        try:
            with patch.object(support, 'OpeningTests', capture_opening):
                prefix_method(self)
        finally:
            if captured:
                self.addCleanup(self.archive_continuation, captured[0], run, audit)
        self.assertEqual(len(captured), 1)
        play, = captured
        session, store = play.session, play.store
        actor, store_path = play.role['actor_id'], store.path
        self.assertTrue(store_path.is_relative_to(play.fixture.root))
        self.assertEqual((session.role['actor_id'], session.role['career']), (actor, 4))
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (17, 0))
        self.assertEqual(session.travel.location['map_id'], 10001)
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(SCHOOL_PATHS[4][:len(JIUHUA) + 3], (*JIUHUA, 14, 27002, 27001))
        audit.update(phase='quest17', actor=actor, isolated_store=str(store_path),
                     prefix_cold_session_reused=True)
        shutil.copytree(play.fixture.root, run / 'prefix_quest17_store')
        rewards = json.loads((ROOT / 'static/story_quest_rewards.json').read_text('utf8'))
        terrain, clock = Terrain(), Clock()
        clock.now = time.monotonic()
        answered = set()
        flow = 20000
        basic = (ROOTS | DIRECT_ONLY)[4]

        def bind_client_inputs(current):
            for owner in (current.npcs, current.dungeon, current.world_mobs):
                self.enterContext(patch.object(owner, 'terrain', terrain))
            for owner in (current.npcs, current.dungeon, current.world_mobs, current.travel,
                          current.active[0], current.active[0].entry_skills):
                self.enterContext(patch.object(owner, 'clock', clock))

        def complete_terrain():
            for key, scene, points in terrain.calls:
                if key not in answered:
                    terrain.results[key] = dict(scene=scene, points=[
                        dict(**p, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for p in points])
                    answered.add(key)

        def sample(x, y, z=1000, layer=0):
            terrain.pos = x, y, z, layer

        def meet(slot, template):
            world = session.npcs
            point = world.points[str(slot)]
            self.assertEqual(point['template_id'], template)
            sample(point['x'], point['y'], layer=point['layer'])
            clock.now = max(clock.now + 1, world.retry_at)
            for _ in range(6):
                clock.now = max(clock.now, world.retry_at)
                world.poll_replies()
                complete_terrain()
                if point['actor'] in world.visible:
                    break
            self.assertIn(point['actor'], world.visible, (slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], npc_type=1),
                          play.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertEqual(world.talking, point['actor'])
            return point['actor']

        def reject(qid):
            saved = store.path.read_bytes()
            play.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved, qid)

        def commit(qid, following):
            self.assertEqual(store.state.story_opening['quest'], qid)
            before = copy.deepcopy(store.state)
            tokens = reward_tokens(before.story_opening)
            level = session.role['level']
            play.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            if str(qid) in rewards:
                reward = rewards[str(qid)]
                credit = reward['experience'] if not reward['exp_max_level'] or level <= reward['exp_max_level'] else 0
                self.assertEqual(store.state.wallets['bound_silver'],
                                 before.wallets['bound_silver'] + reward['silver'])
                self.assertEqual(store.state.actor_experience['current'],
                                 before.actor_experience['current'] + credit)
                self.assertEqual(len(reward_tokens(store.state.story_opening)), len(tokens) + 1)
                self.assertEqual(reward_tokens(store.state.story_opening)[:-1], tokens)
                for good in reward['goods']:
                    if good['career'] not in (None, 4):
                        continue
                    if good['kind'] == 'skill':
                        self.assertTrue(good['id'] in session.profile['skills'] or
                                        good['id'] in session.active[0].groups)
                    else:
                        prior = sum(item.count for item in before.items
                                    if item.template_id == good['id'] and item.flags == int(good['bound']))
                        after = sum(item.count for item in store.state.items
                                    if item.template_id == good['id'] and item.flags == int(good['bound']))
                        self.assertEqual(after, prior + good['count'], (qid, good))
                audit['rewards'].append(dict(quest=qid, silver=reward['silver'],
                                              experience=credit, level_at_commit=level,
                                              experience_cap=reward['exp_max_level']))
            else:
                for field in ('wallets', 'actor_experience', 'items', 'equipped'):
                    self.assertEqual(getattr(store.state, field), getattr(before, field), (qid, field))
                self.assertEqual(reward_tokens(store.state.story_opening), tokens)
            audit['completed_steps'].append(qid)
            audit['phase'] = f'quest{following}'
            reject(qid)
            self.assertIs(play.session, session)
            self.assertIs(play.store, store)
            self.assertEqual(session.role['actor_id'], actor)
            self.assertEqual(store.path, store_path)
            print(f'[tangmen-after-water] committed={qid} next={following} '
                  f'level={session.role["level"]} casts={audit["casts"]}', flush=True)

        def load(mid):
            packets = play.send(0xd47, struct.pack('>III', mid, 0, 0))
            self.assertEqual(session.npcs.map_id, mid)
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.travel.location['map_id'], mid)
            return packets

        def fight(count, prior, finished):
            nonlocal flow
            dungeon = session.dungeon
            self.assertEqual(len(dungeon.rows), count)
            self.assertEqual(dungeon.context['dead'], [])
            killed = []
            for index, row in enumerate(dungeon.rows):
                clock.now += 4
                point = row['position']
                sample(point['x'] - 40, point['y'], layer=point['layer'])
                for _ in range(3):
                    dungeon.poll_replies()
                    complete_terrain()
                self.assertEqual(dungeon.index, index)
                boss = dungeon.boss
                self.assertIsNotNone(boss, (index, dungeon.pending_height, play.fixture.events[-8:]))
                self.assertEqual(boss['row']['boss_id'], row['boss_id'])
                self.assertEqual(boss['hp'][1], row['max_hp'])
                self.assertGreater(boss['hp'][0], 0)
                for hit in range(360):
                    physical, _ = position(boss, clock())
                    sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    flow += 1
                    self.assertLess(flow, 65536)
                    session.handle_request(0x172, request(basic, flow, boss['actor'], actor=actor))
                    audit['casts'] += 1
                    for _ in range(14):
                        clock.now += .1
                        physical, _ = position(boss, clock())
                        sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                        old_hp = store.state.powers[0][0]
                        packets = session.poll_replies()
                        complete_terrain()
                        if old_hp > 0 and store.state.powers[0][0] == 0:
                            audit['deaths'] += 1
                            self.assertIsNotNone(dungeon.dead_at)
                        if 0x53d in map(op, packets):
                            audit['revives'] += 1
                            self.assertEqual(old_hp, 0)
                            self.assertEqual(dungeon.context['dead'], killed)
                            self.assertEqual(dungeon.index, index)
                            self.assertIsNot(dungeon.boss, boss)
                            self.assertEqual(dungeon.boss['actor'], boss['actor'])
                            self.assertEqual(dungeon.boss['hp'], (row['max_hp'], row['max_hp']))
                            boss = dungeon.boss
                    if boss['actor'] in dungeon.context['dead']:
                        break
                self.assertEqual(boss['hp'][0], 0, (index, session.active[0].entry_skills.last_result))
                killed.append(boss['actor'])
                self.assertEqual(dungeon.context['dead'], killed)
                self.assertEqual(dungeon.context['hp'][str(boss['actor'])][0], 0)
                self.assertEqual(store.state.story_opening['bits'], finished if index == count - 1 else prior)
                audit['dungeon_kills'].append(dict(map=dungeon.context['map_id'], index=index,
                    actor=boss['actor'], template=row['template_id'], casts=hit + 1))
            self.assertEqual(dungeon.context['phase'], 'complete')

        def return_public(mid, count):
            dungeon = session.dungeon
            if mid == 10044:
                packets = play.send(0x4e2f, struct.pack('>i', 0))
            else:
                dungeon.poll_replies()
                self.assertIsNotNone(dungeon.return_at)
                clock.now = max(clock.now, dungeon.return_at)
                packets = dungeon.poll_replies()
            self.assertIn(0x3fd, map(op, packets))
            pending = copy.deepcopy(store.state.travel['pending'])
            self.assertEqual(pending['scope'], 'instance_exit')
            self.assertEqual(pending['target']['map_id'], 10001)
            # 10045只有对白，无敌人击败事务；原离场保留active，目标完成由bits=1约束。
            self.assertEqual(pending['previous_instance']['phase'], 'active' if mid == 10045 else 'complete')
            self.assertEqual(len(pending['previous_instance']['dead']), count)
            load(10001)
            self.assertIsNone(store.state.travel['instance'])
            self.assertIsNone(store.state.travel['pending'])
            self.assertEqual(store.state.travel['history'][pending['token']], 'complete')

        bind_client_inputs(session)
        story = session.calendar.force_quick.story
        reject(17)
        reject(27001)
        for x, y, layer in ((291800, 307900, 0), (288704, 309469, 1)):
            sample(x, y, layer=layer)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(288704, 309469)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(17, 18)
        reject(18)
        npc = meet(133, 10101022)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 18, npc, 1))))
        commit(18, 19)
        reject(19)
        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        deaths, counts = {}, {'100363': 0, '100364': 0}

        def record_deaths():
            for target, mob in mobs.state['mobs'].items():
                key = mob['point_id']
                if key not in counts or mob['alive']:
                    continue
                token = f'{mobs.scene}:{target}:{mob["generation"]}'
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                self.assertEqual(mob['template_id'], STORY_MOBS[10001][int(key)][0])
                self.assertEqual(store.state.world_experience['seen'][key], mob['generation'])
                deaths[token] = dict(point=key, actor=target, generation=mob['generation'])
                counts[key] += 1
                audit['public_deaths'].append(dict(token=token, **deaths[token]))
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, counts['100363']) * 9 + min(8, counts['100364']))

        for key, required in (('100363', 2), ('100364', 8)):
            template, x, y = STORY_MOBS[10001][int(key)]
            for _ in range(required):
                if counts[key] >= required:
                    break
                reject(19)
                clock.now += 4
                sample(x - 40, y)
                mobs.poll_replies()
                complete_terrain()
                entry = mobs.entries[key]
                if entry['respawn_at'] is not None:
                    clock.now = max(clock.now, entry['respawn_at'])
                for _ in range(3):
                    clock.now = max(clock.now, mobs.retry_at)
                    mobs.poll_replies()
                    complete_terrain()
                target = mobs.entries[key]['actor']
                generation = mobs.entries[key]['generation']
                self.assertIn(target, mobs.visible)
                mob = mobs.state['mobs'][target]
                self.assertEqual((mob['template_id'], mob['alive']), (template, True))
                self.assertGreater(mob['hp'][0], 0)
                token = f'{mobs.scene}:{target}:{generation}'
                for _ in range(120):
                    sample(x - 40, y)
                    flow += 1
                    self.assertLess(flow, 65536)
                    session.handle_request(0x172, request(basic, flow, target, actor=actor))
                    audit['casts'] += 1
                    record_deaths()
                    for _ in range(14):
                        clock.now += .1
                        sample(x - 40, y)
                        mobs.accepted(session.active[0].poll_replies())
                        record_deaths()
                        mobs.poll_replies()
                        complete_terrain()
                        record_deaths()
                    if token in deaths:
                        break
                self.assertIn(token, deaths, (key, counts, session.active[0].entry_skills.last_result))
                saved = copy.deepcopy(store.state.story_opening)
                mobs.accepted([])
                mobs.poll_replies()
                self.assertEqual(store.state.story_opening, saved)
                session.world_experience.settle()
        self.assertEqual(counts, {'100363': 2, '100364': 8})
        self.assertEqual((len(deaths), store.state.story_opening['bits']), (10, 26))
        self.assertFalse(session.world_experience.pending)
        commit(19, 20)
        reject(20)
        npc = meet(134, 10101023)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 20, npc, 4))))
        commit(20, 6)
        commit(6, 7)
        reject(7)
        sample(303400, 298700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 10201, 81726), load(10043))
        self.assertEqual(session.dungeon.context['plane_id'], 10102)
        for x, y, layer in ((303788, 298754, 1), (304147, 298754, 0)):
            sample(x, y, layer=layer)
            session.dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303788, 298754)
        self.assertIn(build_generic_event(0, 10201, 72978), session.dungeon.poll_replies())
        reject(7)
        fight(9, 1, 2)
        return_public(10043, 9)
        commit(7, 21)
        reject(21)
        sample(303768, 292887, layer=1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303768, 292887)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(21, 22)
        reject(22)
        npc = meet(212, 10101028)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 22, npc, 0))))
        commit(22, 8)
        commit(8, 9)
        reject(9)
        sample(295200, 275700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 26003, 256363), load(10044))
        self.assertEqual(session.dungeon.context['plane_id'], 10103)
        fight(37, 0, 1)
        reject(9)
        for x, y, layer in ((292000, 264500, 0), (292121, 266786, 1), (292321, 266786, 0)):
            sample(x, y, layer=layer)
            session.dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 1)
        sample(292121, 266786)
        self.assertIn(build_generic_event(0, 26003, 465908), session.dungeon.poll_replies())
        self.assertEqual(store.state.story_opening['bits'], 2)
        return_public(10044, 37)
        commit(9, 10)
        reject(10)
        meet(137, 10101015)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 26004, 2032), load(10045))
        self.assertEqual((session.dungeon.context['plane_id'], session.dungeon.rows), (10104, []))
        session.dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(10)
        meet(211, 10101041)
        self.assertIn(build_generic_event(0, 26004, 33002), session.dungeon.poll_replies())
        self.assertEqual(store.state.story_opening['bits'], 1)
        return_public(10045, 0)
        commit(10, 14)
        reject(14)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(store.state.travel['pending']['target']['map_id'], 10005)
        load(10005)
        self.assertIsNone(store.state.travel['pending'])
        npc = meet(1, 10116001)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 14, npc, 0))))
        commit(14, 27002)
        self.assertEqual(audit['completed_steps'], list(STEPS))
        self.assertEqual([row['quest'] for row in audit['rewards']], list(PARENTS))
        self.assertEqual(sum(row['silver'] for row in audit['rewards']), 780)
        reject(27001)
        reject(27002)
        held, completed = rows(store.state.story_opening, session.role['level'], 100)
        self.assertEqual({row.quest_id for row in held}, {27001, 27002})
        self.assertEqual(completed, {*JIUHUA, 14})
        before = copy.deepcopy(store.state)
        tokens = reward_tokens(before.story_opening)
        self.assertEqual(PurchaseStore(store_path, actor, store.policies).state, before)
        audit['phase'] = 'cold_session_recheck'
        session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        self.assertIsNot(play.session, session)
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        session, store = play.session, play.store
        bind_client_inputs(session)
        load(10005)
        self.assertEqual((session.role['actor_id'], session.role['career']), (actor, 4))
        self.assertEqual(store.path, store_path)
        for field in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(store.state, field), getattr(before, field), field)
        self.assertEqual(reward_tokens(store.state.story_opening), tokens)
        for qid in (*STEPS, 27001, 27002):
            reject(qid)
        held, completed = rows(store.state.story_opening, session.role['level'], 100)
        self.assertEqual({row.quest_id for row in held}, {27001, 27002})
        self.assertEqual(completed, {*JIUHUA, 14})
        self.assertEqual(PurchaseStore(store_path, actor, store.policies).state, store.state)
        self.assertEqual({name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in SOURCE_FILES}, audit['start_source_sha256'])
        audit.update(status='passed', phase='stopped_at_first_tangmen_parent', next_quest=27002,
                     first_parent=27001, first_parent_completed=False,
                     original_parent_count=6, cold_session_verified=True,
                     public_enemy_count=len(deaths), added_dungeon_enemy_count=46)
        print(f'[tangmen-after-water] passed evidence={run}', flush=True)


if __name__ == '__main__':
    unittest.main()
