"""移花专属开场的真实会话重建回归；只使用临时角色存储。"""
import copy
import json
import struct
import unittest

import entity_protocol as wire
import quest_protocol as q
from identity_fishing_waters import catalog
from native_dungeon_runtime import MAPS, POLICY
from npc_protocol import build_npc_talk_response
from static import test_story_opening as opening
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain
from story_opening import PAID, REWARDS, SCHOOLS, story_path
from story_places import SCHOOL_SCENES
from story_yihua import MUSIC_PLATES


class YihuaReconnectTests(unittest.TestCase):
    expanded = False

    def setUp(self):
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        if self.expanded:
            self.flow.use_expanded_dungeon_rules()
        else:
            (self.flow.fixture.root / 'offline_dungeon_rules.json').write_text(
                json.dumps(dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))),
                encoding='utf8')
        self.flow.start(9)
        self.assertEqual(self.flow.session.expanded, self.expanded)
        self.clock = Clock()
        self.terrain = Terrain()
        self.bind_scene()

    def bind_scene(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.d.clock = self.clock
        self.world.terrain = self.terrain
        self.d.terrain = self.terrain

    def load(self, mid):
        packets = self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.bind_scene()
        return packets

    def seed(self, stage):
        state = copy.deepcopy(self.flow.store.state)
        path = story_path(stage)
        state.story_opening.update(quest=stage, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in PAID])
        self.flow.store._commit(state)
        school = SCHOOLS[9]
        self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10031)

    def reconnect(self):
        progress = copy.deepcopy(self.flow.store.state.story_opening)
        self.flow.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.fixture.select(self.flow.session, self.flow.role)
        self.flow.store = self.flow.session.active[2].store
        self.assertEqual(self.flow.session.expanded, self.expanded)
        self.bind_scene()
        self.assertEqual(self.flow.session.travel.location['map_id'], 10031)
        self.load(10031)
        self.assertEqual(self.flow.store.state.story_opening, progress)
        self.assertIsNone(self.flow.store.state.travel['instance'])

    def position(self, x, y, z, layer=0):
        self.terrain.pos = x, y, z, layer
        self.world._refresh_native_position()

    def see(self, slot, z):
        point = self.world.points[str(slot)]
        self.position(point['x'], point['y'], z, point['layer'])
        self.world.visible.add(point['actor'])
        self.world.heights[str(slot)] = round(z / 2)
        self.world.height_details[str(slot)] = dict(
            wire_z=round(z / 2), physical_z=z, z_factor=2)
        return point['actor']

    def meet(self, slot, z, functions=()):
        actor = self.see(slot, z)
        packets = self.flow.send(0xcdc, struct.pack('>Q', actor))
        self.assertIn(build_npc_talk_response(actor, functions, npc_type=1), packets)
        return actor

    def talk(self, stage, index, slot):
        actor = self.meet(slot, 100)
        return self.flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', stage, actor, index))

    def enter(self, mid):
        spec = SCHOOL_SCENES[mid]
        story = self.flow.session.calendar.force_quick.story
        if spec.area:
            self.position(0, 0, 0)
            story.poll()
            gate, = catalog().regions(10031, spec.area)
            self.position(gate['x'], gate['y'], gate['z'])
            packets = story.poll()
        else:
            slot, root, fn = {13556: (40, 1012004100, 1012004101),
                              13560: (50, 1012003800, 1012003800)}[mid]
            functions = [root] if mid == 13556 else [root, 1012003801]
            actor = self.meet(slot, 100, functions)
            packets = self.flow.send(0x151a, struct.pack('>QiI', actor, fn, 0))
        self.assertIn(0x3fd, map(op, packets))
        self.load(mid)
        return self.d.school_event

    def finish_dialogue(self, event, last):
        step = event.step
        packets = []
        for _ in range(128):
            packets.extend(self.d.poll_replies())
            if event.step != step:
                self.assertIn(event.cue(last), packets)
                return packets
            self.clock.now = max(self.clock.now + .01, event.next_line)
            if event.spec.quest in (35003, 35059) and event.walk is not None:
                self.clock.now = max(self.clock.now, event.walk.arrival)
        self.fail(f'移花对白未结束：{event.spec.quest} / {step}')

    def test_voyage_children_keep_order_across_disconnect(self):
        self.seed(25)
        self.talk(25, 0, 211)
        self.flow.submit(25)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35001)
        self.talk(35001, 0, 12)
        self.flow.submit(35001)
        self.flow.submit(35052, -1)
        self.talk(35051, 0, 13)
        self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
        story = self.flow.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        pending = copy.deepcopy(self.flow.store.state.travel['pending'])
        self.reconnect()
        self.assertEqual(self.flow.store.state.travel['history'][pending['token']], 'refunded')
        story = self.flow.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(self.flow.store.state.travel['pending']['token'], pending['token'])
        self.load(10031)
        self.talk(35051, 0, 13)
        self.reconnect()
        self.flow.submit(35051)
        self.flow.submit(35053, -1)
        for stage, index, slot in ((35052, 1, 14), (35053, 2, 15)):
            self.assertEqual(self.flow.store.state.story_opening['quest'], stage)
            self.talk(stage, index, slot)
            self.flow.submit(stage)
        self.flow.submit(35002)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35003)

    def test_rites_collection_and_gift_resume_from_committed_step(self):
        self.seed(35003)
        event = self.enter(13550)
        self.see(2, 22169)
        self.position(*event.route[0])
        self.assertIn(event.cue(649143), self.d.poll_replies())
        self.clock.now = event.next_line
        for _ in range(8):
            if event.walk.arrived:
                break
            self.d.poll_replies()
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived, (event.step, event.walk.waypoint, event.walk.arrival, self.clock.now))
        self.position(*event.route[-1])
        self.finish_dialogue(event, 649176)
        self.assertEqual(event.step, 1)
        self.reconnect()
        event = self.enter(13550)
        self.assertEqual(event.step, 1)
        self.d.poll_replies()
        obj = event.objects[1]
        self.position(*obj.position)
        request = struct.pack('>iQQ', 1, event.entity.actor, self.flow.role['actor_id'])
        self.flow.send(wire.ACTIVATE_REQ, request)
        self.clock.now += 1.5
        self.d.poll_replies()
        self.reconnect()
        event = self.enter(13550)
        self.assertIsNone(event.finish_at)
        for step in (1, 2):
            self.assertEqual(event.step, step)
            self.d.poll_replies()
            obj = event.objects[step]
            self.position(*obj.position)
            self.clock.now += 10
            self.assertFalse(self.d.poll_replies())
            self.assertEqual(event.step, step)
            rid = event.entity.actor
            request = struct.pack('>iQQ', 1, rid, self.flow.role['actor_id'])
            self.flow.send(wire.ACTIVATE_REQ, request)
            self.clock.now += 3.01
            self.assertIn(wire.build_leave(rid), self.d.poll_replies())
            self.reconnect()
            event = self.enter(13550)
        self.assertEqual(event.step, 3)
        self.see(2, 22169)
        for _ in range(8):
            if event.walk.arrived:
                break
            self.d.poll_replies()
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived, (event.step, event.walk.waypoint, event.walk.arrival, self.clock.now))
        self.meet(2, 22169)
        self.finish_dialogue(event, 649104)
        self.assertEqual(event.step, 4)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.reconnect()
        before = copy.deepcopy(self.flow.store.state)
        self.flow.submit(35003)
        completed = copy.deepcopy(self.flow.store.state)
        reward = REWARDS[35003]
        self.assertEqual(completed.wallets.get('bound_silver', 0) - before.wallets.get('bound_silver', 0),
                         reward['silver'])
        self.assertEqual(completed.actor_experience.get('current', 0) - before.actor_experience.get('current', 0),
                         reward['experience'])
        for good in reward['goods']:
            self.assertEqual(
                sum(1 for item in completed.items
                    if item.template_id == good['id'] and bool(item.flags & 1) == good['bound'])
                - sum(1 for item in before.items
                      if item.template_id == good['id'] and bool(item.flags & 1) == good['bound']),
                good['count'])
        self.flow.submit(35003, -1)
        self.assertEqual(self.flow.store.state, completed)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35004)

    def test_poem_resumes_with_second_actor_and_layer(self):
        self.seed(35059)
        event = self.enter(13552)
        self.see(2, 31240)
        self.finish_dialogue(event, 649257)
        self.assertEqual(event.step, 1)
        self.reconnect()
        event = self.enter(13552)
        self.assertEqual(self.world.points['2']['layer'], 1)
        self.assertEqual(self.world.points['3']['layer'], 0)
        speaker = self.see(3, 31258)
        packets = self.finish_dialogue(event, 649423)
        self.assertIn(event.cue(649414, speaker), packets)
        self.assertNotIn(event.cue(649234), packets)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.reconnect()
        self.flow.submit(35059)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35060)

    def test_music_success_resumes_at_ending_without_replaying_trial(self):
        self.seed(35073)
        event = self.enter(13556)
        self.see(2, 17800)
        for _ in range(64):
            self.d.poll_replies()
            if event.phase == 'playing':
                break
            self.clock.now = max(self.clock.now + .01, event.next_line)
        self.assertEqual(event.phase, 'playing')
        for note, plate in enumerate(MUSIC_PLATES):
            self.position(plate['x'], plate['y'], 17800)
            self.d.poll_replies()
            self.assertEqual(event.note, note + 1)
        self.assertEqual(event.step, 1)
        self.reconnect()
        event = self.enter(13556)
        self.assertEqual((event.step, event.phase, event.attempt), (1, 'ending', 0))
        self.see(2, 17800)
        self.see(8, 17800)
        packets = self.finish_dialogue(event, 651424)
        self.assertNotIn(event.cue(651907), packets)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.reconnect()
        self.flow.submit(35073)
        self.flow.submit(35018)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35074)

    def test_dream_restarts_unfinished_movie_and_keeps_completed_exit(self):
        self.seed(35026)
        event = self.enter(13560)
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.clock.now += 70
        self.assertFalse(self.d.poll_replies())
        self.assertEqual(event.step, 0)
        self.reconnect()
        event = self.enter(13560)
        gender = self.flow.session.profile['_role_gender']
        movie = (466708, 466712, 466716)[gender]
        self.clock.now = event.next_line
        self.assertIn(event.cue(movie), self.d.poll_replies())
        self.clock.now += 148.99
        self.assertFalse(self.d.poll_replies())
        self.flow.submit(35026, -1)
        self.clock.now += .02
        self.assertIn(event.cue(466636), self.d.poll_replies())
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.assertEqual(event.step, 1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.reconnect()
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.flow.submit(35026)
        self.assertEqual(self.flow.store.state.story_opening['quest'], 35027)


class YihuaExpandedReconnectTests(YihuaReconnectTests):
    expanded = True


class YihuaFreshChainTests(unittest.TestCase):
    def setUp(self):
        import time
        from native_basic_attacks import ROOTS
        from unittest.mock import patch

        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.flow.use_expanded_dungeon_rules()
        self.addCleanup(self.flow.session.close)
        self.assertEqual(self.flow.start(9), 10001)
        self.clock = Clock()
        self.clock.now = time.monotonic()
        self.terrain = Terrain()
        self.d = self.flow.session.dungeon
        self.d.clock = self.clock
        self.d.rng.seed(0)
        skills = self.flow.session.active[0]
        self.enterContext(patch.object(skills, 'clock', self.clock))
        self.enterContext(patch.object(skills.entry_skills, 'clock', self.clock))
        self.skill = ROOTS[9]
        self.assertIn(self.skill, self.flow.session.profile['skills'])
        self.serial = 1000
        self.audit = dict(committed=[], kills=[], deaths=[], casts=0,
                          original_event_success_verified=False,
                          full_fresh_school_chain_verified=False, skill_root=self.skill)

    def defeat(self, node):
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request

        actor = node['actor']
        skills = self.flow.session.active[0]
        for _ in range(128):
            node = self.d.boss
            self.assertEqual(node['actor'], actor)
            if node['hp'][0] == 0:
                return
            physical, _ = position(node, self.clock())
            self.terrain.pos = round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3]
            self.serial += 1
            self.audit['casts'] += 1
            self.flow.session.handle_request(0x172, request(
                self.skill, self.serial, actor, actor=self.flow.role['actor_id']))
            for _ in range(14):
                self.clock.now += .1
                self.d.accepted(skills.poll_replies())
                self.d.poll_replies()
                if self.flow.store.state.powers[0][0] <= 0:
                    dead = list(self.d.context['dead'])
                    progress = copy.deepcopy(self.flow.store.state.story_opening)
                    self.audit['deaths'].append(dict(map=self.d.context['map_id'], index=self.d.index,
                        template=node['row']['template_id'], enemy_hp=node['hp'][0]))
                    if sum(row.get('map', 10042) == self.d.context['map_id'] and row['index'] == self.d.index
                           for row in self.audit['deaths']) == 2:
                        self.fail(f'原等级与装备在第{self.d.index + 1}敌连续两次自然死亡；不补属性继续')
                    self.clock.now = self.d.dead_at
                    revived = self.d.poll_replies()
                    self.assertIn(0x53d, map(op, revived))
                    self.assertEqual(self.d.context['dead'], dead)
                    self.assertEqual(self.flow.store.state.story_opening, progress)
                    self.assertEqual(self.d.boss['hp'], (node['hp'][1], node['hp'][1]))
                    break
            if node['hp'][0] == 0:
                return
        self.fail(f'原目标{actor}未击败：{skills.entry_skills.last_result}')

    def test_fresh_character_continuous_prerequisites(self):
        from collections import Counter
        from native_purchase_store import PurchaseStore

        flow = self.flow
        self.assertEqual(flow.session.role['level'], 1)
        self.assertEqual(flow.store.state.story_opening['quest'], 31)
        self.assertEqual(flow.store.state.story_opening['bits'], 0)
        self.assertFalse(flow.store.state.story_opening['receipt'])
        equipment = copy.deepcopy(flow.store.state.equipped)
        self.assertEqual([item.template_id for item in equipment],
                         [6901001, 6902001, 6904001, 6905001, 6908001])
        self.audit['initial'] = dict(level=flow.session.role['level'],
            map=flow.session.npcs.map_id, story=copy.deepcopy(flow.store.state.story_opening),
            equipped=[item.template_id for item in equipment],
            items=[item.template_id for item in flow.store.state.items],
            powers=copy.deepcopy(flow.store.state.powers))
        flow.submit(31, -1)
        flow.talk(31, 0, 927)
        flow.submit(31)
        self.audit['committed'].append(31)
        self.assertEqual(flow.store.state.story_opening['quest'], 32)
        flow.talk(32, 1, 136)
        flow.submit(32, -1)
        flow.talk(32, 2, 143)
        flow.submit(32)
        self.audit['committed'].append(32)
        self.assertEqual(flow.store.state.story_opening['quest'], 1)
        flow.submit(1)
        self.audit['committed'].append(1)
        self.assertEqual(flow.store.state.story_opening['quest'], 2)
        self.assertEqual(flow.store.state.actor_experience,
                         dict(level=1, current=15, extra=0, extra_ratio=0))
        saved = copy.deepcopy(flow.store.state)
        flow.submit(1, -1)
        flow.submit(2, -1)
        self.assertEqual(flow.store.state, saved)
        loaded = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(loaded, saved)
        guide = flow.meet(117)
        entered = flow.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
        self.assertIn(0x3fd, map(op, entered))
        flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.d.terrain = flow.session.npcs.terrain = self.terrain
        self.assertEqual(flow.store.state.travel['instance']['plane_id'], 10101)
        self.assertEqual(Counter(row['template_id'] for row in self.d.rows),
                         {20101001: 8, 20101002: 14, 20101003: 14, 20101005: 2, 20101012: 1})
        self.clock.now += 120
        self.d.poll_replies()
        self.assertEqual(flow.store.state.story_opening, saved.story_opening)
        flow.submit(2, -1)
        for index, row in enumerate(self.d.rows):
            point = row['position']
            self.terrain.pos = point['x'] - 40, point['y'], 1000, point['layer']
            self.clock.now += 4
            self.d.poll_replies()
            if self.d.pending_height:
                self.terrain.complete()
                self.d.poll_replies()
            self.assertEqual(self.d.index, index)
            node = self.d.boss
            self.assertIsNotNone(node, (index, self.d.pending_height))
            self.assertEqual(node['row']['boss_id'], row['boss_id'])
            self.defeat(node)
            self.assertEqual(len(self.d.context['dead']), index + 1)
            self.assertEqual(self.d.context['hp'][str(node['actor'])][0], 0)
            self.audit['kills'].append(dict(index=index, template=row['template_id']))
            if index < 38:
                self.assertEqual(flow.store.state.story_opening['bits'], 0)
            if index in (0, 12, 25, 38):
                print(json.dumps(dict(defeated=index + 1, casts=self.audit['casts'],
                    level=flow.session.role['level'], hp=flow.store.state.powers[0][0],
                    deaths=len(self.audit['deaths']))), flush=True)
        self.assertEqual(flow.store.state.story_opening['quest'], 2)
        self.assertEqual(flow.store.state.wallets, saved.wallets)
        self.assertEqual(flow.store.state.actor_experience, saved.actor_experience)
        self.assertEqual(flow.store.state.equipped, equipment)
        self.audit['observed'] = dict(level=flow.session.role['level'],
            story=copy.deepcopy(flow.store.state.story_opening),
            experience=copy.deepcopy(flow.store.state.actor_experience),
            wallets=copy.deepcopy(flow.store.state.wallets),
            powers=copy.deepcopy(flow.store.state.powers),
            instance_phase=self.d.context['phase'], map=flow.session.npcs.map_id,
            defeated=len(self.d.context['dead']), return_at=self.d.return_at)
        # 原脚本还有“初浴血衣/静观其变”。当前最终击败写位不证明事件10200成功；
        # 在此保留任务2，不执行六秒返程或交付，也不继续移花任务25。
        self.audit['stopped_before'] = '10200 original success transition / quest 2 submission'


class YihuaCommitRecoveryTests(unittest.TestCase):
    def test_finished_dialogue_retries_failed_save_without_replaying(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from native_purchase_store import PurchaseStore
        from story_dialogue import SceneDialogue
        from story_yihua import YihuaMusicTrial, YihuaPainting, YihuaRites

        for event_type, map_id, step in ((YihuaRites, 13550, 0),
                                         (YihuaRites, 13550, 3),
                                         (YihuaPainting, 13551, 0),
                                         (YihuaMusicTrial, 13556, 1)):
            with self.subTest(event=event_type.__name__, step=step), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'yihua.json', 1001, {})
                spec = SCHOOL_SCENES[map_id]
                state = copy.deepcopy(store.state)
                path = story_path(spec.quest)
                state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in PAID])
                origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=map_id)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=map_id,
                    origin=origin, location=location, created=1000, phase='active', session='yihua-test',
                    hp={}, dead=[], casts=[])
                store._commit(state)
                clock = SimpleNamespace(now=10)
                world = SimpleNamespace(talking=1002, points={'2': {'actor': 1002}})
                dungeon = SimpleNamespace(store=store, clock=lambda: clock.now, c=SimpleNamespace(npcs=world))
                event = event_type.__new__(event_type)
                SceneDialogue.__init__(event, dungeon, spec)
                event.speaking = True
                event.phase = 'ending'
                event._sync_panel = Mock(return_value=[])
                event.hint = Mock(return_value=b'hint')
                self.assertEqual(event.dialogue([(5, [b'last-cue'])]), [b'last-cue'])
                deadline = clock.now = event.next_line
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('yihua save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'yihua save failed'):
                        event.poll()
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(event.next_line, deadline)
                self.assertTrue(event.speaking)
                self.assertFalse(event.lines)
                event._sync_panel.assert_not_called()
                event.poll()
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(world.talking)
                cold = PurchaseStore(store.path, store.actor, store.policies).state
                self.assertEqual(cold, store.state)
                self.assertEqual(cold.wallets, before.wallets)
                self.assertEqual(cold.story_opening['receipt'], before.story_opening['receipt'])


if __name__ == '__main__':
    unittest.main()
