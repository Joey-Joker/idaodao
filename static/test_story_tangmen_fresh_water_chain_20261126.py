"""唐门真实创角→竹林39敌→水榭26敌→交4到17的有限连续回放。

重型用例仅由父级顺序运行；本模块导入不加载生产Session。
输入仅为原协议请求、客户端位置/地形和虚拟时钟。
"""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_tangmen_fresh_water_chain_20261126'
SOURCE_FILES = (
    'static/test_story_tangmen_fresh_water_chain_20261126.py',
    'static/test_story_school_tangmen_shenwei.py', 'static/test_story_opening.py',
    'static/test_career_session_integration.py',
    'static/world_mobs/test_world_mob_runtime.py',
    'career_session.py', 'story_opening.py', 'story_dungeon.py', 'story_places.py',
    'native_dungeon_units.py', 'native_dungeon_runtime.py',
    'native_world_npcs.py', 'native_basic_attacks.py',
    'static/story_quest_rewards.json', 'static/jiuhua_story_npcs.json',
)


class TangmenFreshWaterChainTests(unittest.TestCase):
    def archive_run(self, play, run, audit):
        # 在原play的cleanup前保存真实临时档；每轮使用新目录，不覆盖冻结交付。
        if play.fixture.root.exists():
            shutil.copytree(play.fixture.root, run / 'store')
        audit['end_source_sha256'] = {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in SOURCE_FILES}
        audit['source_changed_during_run'] = {
            name: digest for name, digest in audit['end_source_sha256'].items()
            if digest != audit['start_source_sha256'][name]}
        (run / 'run.json').write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    def test_created_tangmen_bamboo_then_water_pavilion_and_cold_reward_once(self):
        from intro_protocol import build_generic_event
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from native_dungeon_units import position
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        import quest_protocol as quest
        from static import test_story_opening as support
        from static.test_career_session_integration import op
        from static.test_story_school_tangmen_shenwei import SchoolFreshChainTests
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import reward_tokens, rows

        WORK.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix='replay_', dir=WORK))
        audit = dict(status='incomplete', career=4, completed_segment=[], kills=[],
                     casts=0, player_deaths=0, revives=0,
                     original_server_event_success_verified=False,
                     full_fresh_school_chain_verified=False,
                     start_source_sha256={name: hashlib.sha256(
                         (ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES})
        print(f'[tangmen-fresh-water] evidence={run}', flush=True)
        captured = []
        opening_factory = support.OpeningTests

        def capture_opening():
            play = opening_factory()
            captured.append(play)
            return play

        try:
            with patch.object(support, 'OpeningTests', capture_opening):
                SchoolFreshChainTests.play_fresh_chain(self, 4)
        finally:
            if captured:
                self.addCleanup(self.archive_run, captured[0], run, audit)

        self.assertEqual(len(captured), 1)
        play, = captured
        session, store, actor = play.session, play.store, play.role['actor_id']
        world, dungeon = session.npcs, session.dungeon
        terrain, clock = dungeon.terrain, dungeon.clock
        self.assertIs(world.terrain, terrain)
        self.assertIs(world.clock, clock)
        self.assertTrue(store.path.is_relative_to(play.fixture.root))
        self.assertEqual((session.role['career'], session.role['actor_id']), (4, actor))
        self.assertEqual((store.state.story_opening['quest'],
                          store.state.story_opening['bits']), (3, 0))
        self.assertIsNone(store.state.travel['instance'])
        self.assertEqual(session.travel.location['map_id'], 10001)
        audit.update(actor=actor, isolated_store=str(store.path),
                     completed_segment=[31, 32, 1, 2], bamboo_enemy_count=39)

        def meet(slot):
            point = world.points[str(slot)]
            terrain.pos = point['x'], point['y'], 1000, point['layer']
            clock.now = max(clock.now, world.retry_at)
            world.poll_replies()
            if world.pending:
                terrain.complete()
                world.poll_replies()
            self.assertIn(point['actor'], world.visible,
                          (slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], npc_type=1),
                          play.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        def duplicate(qid):
            before = store.path.read_bytes()
            play.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), before)

        duplicate(3)
        duplicate(4)
        self.assertEqual(world.points['146']['template_id'], 10101027)
        npc = meet(146)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 3, npc, 0))))
        silver = store.state.wallets['bound_silver']
        experience = store.state.actor_experience['current']
        play.submit(3)
        self.assertEqual(store.state.story_opening['quest'], 4)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 65)
        self.assertEqual(store.state.actor_experience['current'], experience + 50)
        weapon, = [item for item in store.state.items if item.template_id == 6401002]
        self.assertEqual(weapon.flags, 1)
        audit['completed_segment'].append(3)
        duplicate(3)
        duplicate(4)

        terrain.pos = 270300, 329300, 1000, 0
        self.assertIn(0x3fd, map(op, session.calendar.force_quick.story.poll()))
        self.assertEqual(store.state.travel['instance']['map_id'], 10041)
        load_water = struct.pack('>III', 10041, 0, 0)
        intro = build_generic_event(0, 10210, 547534)
        self.assertIn(intro, play.send(0xd47, load_water))
        self.assertIs(play.session, session)
        self.assertIs(play.store, store)
        self.assertIs(session.dungeon, dungeon)
        self.assertEqual((dungeon.context['map_id'], dungeon.context['plane_id']),
                         (10041, 10100))
        expected_templates = ([20101006] * 10 + [20101007] * 8 + [20101022]
                              + [20101004] * 6 + [20101016])
        self.assertEqual([row['template_id'] for row in dungeon.rows], expected_templates)
        self.assertEqual(dungeon.context['dead'], [])
        self.assertEqual(store.state.story_opening['bits'], 0)
        terrain.pos = 287904, 309970, 10802, 0
        clock.now += 120
        dungeon.poll_replies()
        self.assertIsNone(dungeon.boss)
        self.assertEqual(store.state.story_opening['bits'], 0)
        self.assertIsNone(store.state.travel['pending'])
        meet(237)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        self.assertEqual(world.points['238']['template_id'], 10101031)
        meet(238)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        duplicate(4)
        before_combat = copy.deepcopy(store.state.story_opening)
        clock.now += 120
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening, before_combat)
        self.assertEqual(dungeon.context['phase'], 'active')

        skills = session.active[0]
        basic = (ROOTS | DIRECT_ONLY)[4]
        killed = []
        self.enterContext(patch.object(skills, 'clock', clock))
        self.enterContext(patch.object(skills.entry_skills, 'clock', clock))
        for index, row in enumerate(dungeon.rows):
            point = row['position']
            terrain.pos = point['x'] - 40, point['y'], 1000, point['layer']
            clock.now += 4
            dungeon.poll_replies()
            if dungeon.pending_height:
                terrain.complete()
                dungeon.poll_replies()
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, play.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['row']['boss_id'], row['boss_id'])
            self.assertEqual(boss['hp'], (row['max_hp'], row['max_hp']))
            for hit in range(150):
                physical, _ = position(boss, clock())
                terrain.pos = (round(physical[0]) - 40, round(physical[1]),
                               round(physical[2]), physical[3])
                session.handle_request(0x172, request(
                    basic, 10000 + index * 150 + hit, boss['actor'], actor=actor))
                audit['casts'] += 1
                for _ in range(14):
                    clock.now += .1
                    physical, _ = position(boss, clock())
                    terrain.pos = (round(physical[0]) - 40, round(physical[1]),
                                   round(physical[2]), physical[3])
                    prior_hp = store.state.powers[0][0]
                    packets = session.poll_replies()
                    if prior_hp > 0 and store.state.powers[0][0] == 0:
                        audit['player_deaths'] += 1
                        self.assertIsNotNone(dungeon.dead_at)
                        self.assertEqual(dungeon.context['dead'], killed)
                        self.assertEqual(store.state.story_opening['bits'], 1)
                    if 0x53d in map(op, packets):
                        audit['revives'] += 1
                        self.assertEqual(prior_hp, 0)
                        self.assertEqual(store.state.powers[0][0], store.state.powers[0][1])
                        self.assertEqual(dungeon.index, index)
                        self.assertEqual(dungeon.context['dead'], killed)
                        self.assertEqual(store.state.story_opening['bits'], 1)
                        self.assertIsNot(dungeon.boss, boss)
                        self.assertEqual(dungeon.boss['actor'], boss['actor'])
                        self.assertEqual(dungeon.boss['hp'], (row['max_hp'], row['max_hp']))
                        boss = dungeon.boss
                if boss['hp'][0] == 0:
                    break
            self.assertEqual(boss['hp'][0], 0,
                             (index, basic, skills.entry_skills.last_result,
                              play.fixture.events[-5:]))
            killed.append(boss['actor'])
            self.assertEqual(dungeon.context['dead'], killed)
            self.assertEqual(dungeon.context['hp'][str(boss['actor'])][0], 0)
            self.assertEqual(store.state.story_opening['bits'], 2 if index == 25 else 1)
            self.assertEqual(dungeon.context['phase'], 'complete' if index == 25 else 'active')
            audit['kills'].append(dict(index=index, actor=boss['actor'],
                                       template=row['template_id'], casts=hit + 1))
            if index in (0, 9, 18, 25):
                print(f'[tangmen-fresh-water] defeated={index + 1}/26 '
                      f'casts={audit["casts"]} revives={audit["revives"]}', flush=True)

        duplicate(4)
        terrain.pos = 287904, 309970, 10802, 0
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(world.points['237']['template_id'], 10101018)
        meet(237)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        duplicate(4)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0),
                            (287949, 318528, 0)):
            terrain.pos = x, y, 10802, layer
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 3)
            self.assertIsNone(store.state.travel['pending'])
        terrain.pos = 289904, 311970, 10802, 0
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        pending = copy.deepcopy(store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(pending['previous_instance']['phase'], 'complete')
        self.assertEqual(pending['previous_instance']['dead'], killed)
        play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIs(play.session, session)
        self.assertEqual(session.role['actor_id'], actor)
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.state.travel['history'][pending['token']], 'complete')
        self.assertEqual(session.travel.location['map_id'], 10001)
        play.submit(4)
        self.assertEqual(store.state.story_opening['quest'], 17)
        self.assertEqual(store.state.wallets['bound_silver'], silver + 65 + 90)
        self.assertEqual(store.state.actor_experience['current'], experience + 50 + 70)
        armor, = [item for item in store.state.items if item.template_id == 6005001]
        medicine, = [item for item in store.state.items if item.template_id == 2002013]
        self.assertEqual(armor.flags, 1)
        self.assertEqual((medicine.count, medicine.flags), (5, 1))
        audit['completed_segment'].append(4)
        duplicate(3)
        duplicate(4)
        before = copy.deepcopy(store.state)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
        tokens = reward_tokens(before.story_opening)
        _, completed = rows(before.story_opening, session.role['level'], 100)
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertNotIn(17, completed)

        session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        self.assertIsNot(play.session, session)
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        cold = play.store
        self.assertEqual(cold.path, store.path)
        self.assertEqual(play.session.role['actor_id'], actor)
        for field in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(cold.state, field), getattr(before, field), field)
        self.assertEqual(reward_tokens(cold.state.story_opening), tokens)
        _, completed = rows(cold.state.story_opening, play.session.role['level'], 100)
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertNotIn(17, completed)
        for qid in (3, 4):
            saved = cold.path.read_bytes()
            play.submit(qid, -1)
            self.assertEqual(cold.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(cold.path, cold.actor, cold.policies).state, cold.state)
        audit.update(status='passed', next_quest=17, cold_session_verified=True,
                     water_enemy_count=len(killed), final_level=play.session.role['level'],
                     story=copy.deepcopy(cold.state.story_opening),
                     experience=copy.deepcopy(cold.state.actor_experience),
                     silver=cold.state.wallets['bound_silver'])
        print(json.dumps(audit, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    unittest.main()
