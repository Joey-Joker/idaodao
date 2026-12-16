"""移花正式创角前缀与明确标记的原奖励重建检查点。

短测：python -B -m unittest -v static.test_story_yihua_fresh_chain
长链：python -B -m static.test_story_yihua_fresh_chain --replay
续跑：python -B -m static.test_story_yihua_fresh_chain --replay --resume
九华续跑：python -B -m static.test_story_yihua_fresh_chain --replay --resume --continue-jiuhua
本门旧续跑：加--checkpoint指定只读既有目录及--continue-school，止于玉山首战正常输入。
玉山检查点：YihuaYushanCheckpointTests从重建35016/1清波、授招并接续采玉。
五音检查点：从已验35073/0重建，完成五音输入、对白与父35018交付到35074。
兰摧玉折检查点：从已验35074/0重建，正式交谈并交付父35019到35076。
镜花水月检查点：从已验35076/0重建，以正式技能输入完成18357及父35020。
横霞检查点：从已验35021/0重建，完成18358安魂曲、点灯与交付到35079。
落子检查点：从已验35079/0重建，完成交谈、三次原10秒落子及父35022交付。
琨玉与离门检查点：从已验35083/0重建，自然清敌，连续完成梦境并交接杭州5414。
完整fresh验收到10200原成功证据边界，拒将阶段重建检查点拼接为fresh到5414。
隔离Store和阶段副本仅存在于TemporaryDirectory，退出后清理；旧检查点只读。
10200成功证据缺口仍由父级处理，此处不会把最终击杀等同于原事件成功。
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from native_basic_attacks import ROOTS
from native_purchase_store import PurchaseStore
from skill_protocol import decode_learn_all
from static import test_story_opening as opening
from static import test_story_school_yihua as yihua
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain
import story_opening as story

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / 'tmp/story_yihua_fresh_chain_continuous'
STARTER = (6901001, 6902001, 6904001, 6905001, 6908001)
HANDOFF_SKILLS = (1101700, 20009001, 1103200, 2101001)


class YihuaFreshHandoffTests(unittest.TestCase):
    def setUp(self):
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.addCleanup(lambda: self.flow.session.close())
        self.assertEqual(self.flow.start(9), 10001)

    def reconnect(self):
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        packets.extend(flow.send(0xd47, struct.pack('>III', 10001, 0, 0)))
        return packets

    def assert_handoff(self, packets=None):
        flow = self.flow
        self.assertIn(flow.fixture.root.resolve(), flow.store.path.resolve().parents)
        self.assertEqual(flow.session.active[0].skillbar.root.resolve(), flow.fixture.root.resolve())
        self.assertEqual(tuple(i.template_id for i in flow.store.state.equipped), STARTER)
        self.assertEqual([i.position for i in flow.store.state.equipped], [0, 1, 4, 6, 8])
        self.assertEqual(len({i.guid for i in flow.store.state.equipped}), 5)
        skills = flow.session.active[0]
        learned = decode_learn_all(skills.learn_packet)[1]
        for sid in (*HANDOFF_SKILLS, ROOTS[9]):
            group = next(r['group_at8'] for r in skills.resources['rows'] if r['id'] == sid)
            self.assertIn(sid, flow.session.profile['skills'])
            self.assertIn(group, skills.groups)
            self.assertIn(sid, skills.spells)
            self.assertEqual([(e.skill_id, e.group_id, e.level) for e in learned if e.skill_id == sid],
                             [(sid, group, 1)])
        if packets is not None:
            self.assertIn(skills.learn_packet, packets)

    def test_five_original_starter_items_and_prelearned_reward_skills_reselect_once(self):
        self.assert_handoff()
        before = copy.deepcopy(self.flow.store.state)
        self.assertEqual(self.flow.role['level'], 1)
        self.assertEqual(before.story_opening['quest'], 31)
        self.assertFalse(before.story_opening['bits'])
        self.assertFalse(story.reward_tokens(before.story_opening))
        self.assert_handoff(self.reconnect())
        self.assertEqual(self.flow.store.state, before)

    def test_normal_first_reward_write_failure_reload_retry_and_duplicate(self):
        flow = self.flow
        for stage, targets in ((31, ((0, 927),)), (32, ((1, 136), (2, 143)))):
            flow.submit(stage, -1)
            for index, slot in targets:
                flow.talk(stage, index, slot)
            flow.submit(stage)
        self.assertEqual(flow.store.state.story_opening['quest'], 1)
        before = copy.deepcopy(flow.store.state)
        original = flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('移花新角色隔离写入失败')) as failed:
            flow.submit(1, -1)
        failed.assert_called_once()
        self.assertEqual(failed.call_args.args[0], flow.store.path)
        self.assertEqual(flow.store.state, before)
        self.assertEqual(flow.store.path.read_bytes(), original)
        self.reconnect()
        self.assertEqual(flow.store.state, before)
        flow.submit(1)
        done = copy.deepcopy(flow.store.state)
        self.assertEqual(done.story_opening['quest'], 2)
        self.assertEqual(done.wallets['bound_silver'] - before.wallets['bound_silver'], 20)
        self.assertEqual(done.actor_experience, dict(level=1, current=15, extra=0, extra_ratio=0))
        self.assertEqual(sum(i.template_id == 6006001 for i in done.items), 1)
        flow.submit(1, -1)
        self.assertEqual(flow.store.state, done)
        self.assertEqual(PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state, done)
        self.assert_handoff(self.reconnect())
        self.assertEqual(flow.store.state, done)
        flow.submit(1, -1)
        self.assertEqual(flow.store.state, done)

    def test_replay_checkpoint_keeps_metadata_in_memory_and_cleans_temporary_store(self):
        replay = ContinuousYihuaReplay()
        replay.flow = self.flow
        replay.clock = Clock()
        replay.serial = 1000
        replay.audit = dict(kills=[], deaths=[], casts=0)
        original = (CHECKPOINT / 'checkpoint.json').read_bytes()
        with TemporaryDirectory(prefix='story_yihua_checkpoint_') as temporary:
            replay.checkpoint_root = Path(temporary)
            replay.checkpoint('temporary_store_only')
            saved = replay.saved_checkpoint
            self.assertFalse((replay.checkpoint_root / 'checkpoint.json').exists())
            copied = replay.checkpoint_root / 'store' / self.flow.store.path.name
            self.assertEqual(copied.read_bytes(), self.flow.store.path.read_bytes())
            cold = PurchaseStore(copied, self.flow.store.actor, self.flow.store.policies)
            self.assertEqual(cold.state, self.flow.store.state)
            for name, digest in saved['store_sha256'].items():
                self.assertEqual(hashlib.sha256((replay.checkpoint_root / 'store' / name).read_bytes()).hexdigest(), digest)
            replay.audit['casts'] += 1
            self.assertEqual(saved['audit']['casts'], 0)
        self.assertFalse(Path(temporary).exists())
        self.assertEqual((CHECKPOINT / 'checkpoint.json').read_bytes(), original)


class YushanCommitRecoveryTests(unittest.TestCase):
    def test_finished_dialogues_retry_atomic_save_without_replaying_or_losing_lesson(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from story_dialogue import SceneDialogue
        from story_places import SCHOOL_SCENES
        from story_yushan import DONE, LESSON, SCENES, YushanStory

        spec = SCHOOL_SCENES[13555]
        for step, cues in SCENES.items():
            with self.subTest(step=step), TemporaryDirectory(prefix='yushan_save_') as temporary:
                store = PurchaseStore(Path(temporary) / 'store.json', (1 << 48) + 1001, {})
                state = copy.deepcopy(store.state)
                state.powers[4] = (0, 1000)
                path = story.story_path(spec.quest)
                state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in story.PAID])
                origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13555)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=13555,
                    origin=origin, location=location, created=1000, phase='active', session='yushan-save-test',
                    hp={}, dead=[], casts=[])
                store._commit(state)
                clock = SimpleNamespace(now=10)
                points = {str(slot): dict(actor=1000 + slot) for _, _, slot in cues if slot}
                world = SimpleNamespace(talking=1002, points=points,
                    visible={p['actor'] for p in points.values()})
                skills = SimpleNamespace(entry_skills=SimpleNamespace(pending=None), learn_packet=b'learn')
                dungeon = SimpleNamespace(store=store, clock=lambda: clock.now,
                    c=SimpleNamespace(npcs=world, active=[skills]), dungeon_units={},
                    mall=SimpleNamespace(actor=store.actor), effect=SimpleNamespace(powers=copy.deepcopy(state.powers)),
                    _commit=store._commit)
                event = YushanStory.__new__(YushanStory)
                SceneDialogue.__init__(event, dungeon, spec)
                event.wave_ready = None
                event.sync_panel = Mock(return_value=[])
                combat = Mock(return_value=[])
                delivered = event.poll(combat)
                while event.lines:
                    clock.now = event.next_line
                    delivered.extend(event.poll(combat))
                self.assertEqual(delivered, [event.cue(cue, points[str(slot)]['actor'] if slot else 0)
                                            for _, cue, slot in cues])
                deadline = clock.now = event.next_line
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('yushan save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'yushan save failed'):
                            event.poll(combat)
                    write.assert_called_once()
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(world.talking, 1002)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                retried = event.poll(combat)
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(world.talking)
                self.assertFalse(set(delivered) & set(retried))
                self.assertEqual(skills.learn_packet in retried, step == LESSON)
                cold = PurchaseStore(store.path, store.actor, store.policies).state
                self.assertEqual(cold, store.state)
                self.assertEqual(cold.wallets, before.wallets)
                self.assertEqual(cold.story_opening['receipt'], before.story_opening['receipt'])
                self.assertEqual(cold.travel['instance']['phase'], 'complete' if step + 1 == DONE else 'active')
                if step == LESSON:
                    self.assertEqual(cold.powers[4], (500, 1000))
                    self.assertEqual(dungeon.effect.powers[4], cold.powers[4])


class YihuaMusicCommitRecoveryTests(unittest.TestCase):
    def test_fifth_plate_retries_failed_atomic_save_without_consuming_note(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from story_places import SCHOOL_SCENES
        from story_yihua import MUSIC_FEEDBACK, MUSIC_PLATES, MUSIC_WINDOW, YihuaMusicTrial

        with TemporaryDirectory(prefix='yihua_music_save_') as temporary:
            store = PurchaseStore(Path(temporary) / 'store.json', (1 << 48) + 1001, {})
            state = copy.deepcopy(store.state)
            spec = SCHOOL_SCENES[13556]
            path = story.story_path(spec.quest)
            state.story_opening = dict(quest=spec.quest, since=1000, bits=0, receipt=[
                f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in story.PAID])
            origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
            location = dict(origin, map_id=13556)
            state.travel['location'] = location
            state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=13556,
                origin=origin, location=location, created=1000, phase='active', session='music-save-test',
                hp={}, dead=[], casts=[])
            store._commit(state)
            clock = Clock()
            world = SimpleNamespace(talking=1002, points={'2': dict(actor=1002)})
            dungeon = SimpleNamespace(store=store, clock=clock, c=SimpleNamespace(npcs=world))
            event = YihuaMusicTrial(dungeon, spec)
            event.phase, event.attempt = 'playing', 1
            event.ends_at = clock() + MUSIC_WINDOW
            event._sync_panel = Mock(return_value=[])
            for note, plate in enumerate(MUSIC_PLATES):
                world._refresh_native_position = lambda p=plate: dict(
                    position=(p['x'], p['y'], 8900, 0), physical_position=(p['x'], p['y'], 17800))
                if note < 4:
                    self.assertEqual(event.poll(), [event.cue(MUSIC_FEEDBACK[note])])
                    self.assertEqual(event.note, note + 1)
                    continue
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('music fifth note save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'music fifth note save failed'):
                            event.poll()
                    write.assert_called_once()
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual((event.note, event.last_plate, event.phase), (4, 3, 'playing'))
                    self.assertEqual(event.attempt, 1)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                self.assertEqual(event.poll(), [event.cue(MUSIC_FEEDBACK[note])])
            self.assertEqual((event.step, event.note, event.last_plate, event.phase), (1, 5, 4, 'ending'))
            event._sync_panel.assert_called_once_with(step=1)
            cold = PurchaseStore(store.path, store.actor, store.policies).state
            self.assertEqual(cold, store.state)
            self.assertEqual(cold.wallets, before.wallets)
            self.assertEqual(cold.actor_experience, before.actor_experience)
            self.assertEqual(cold.story_opening['receipt'], before.story_opening['receipt'])
            self.assertEqual(cold.travel['instance']['phase'], 'active')


class JinghuaCommitRecoveryTests(unittest.TestCase):
    def test_finished_dialogues_retry_atomic_save_without_replaying(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from story_collection import CollectingDialogue
        from story_jinghua import DIALOGUES, DONE, JinghuaStory
        from story_places import SCHOOL_SCENES

        spec = SCHOOL_SCENES[13557]
        for step, cues in DIALOGUES.items():
            with self.subTest(step=step), TemporaryDirectory(prefix='jinghua_save_') as temporary:
                store = PurchaseStore(Path(temporary) / 'store.json', (1 << 48) + 1001, {})
                state = copy.deepcopy(store.state)
                path = story.story_path(spec.quest)
                state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in story.PAID])
                origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13557)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=13557,
                    origin=origin, location=location, created=1000, phase='active', session='jinghua-save-test',
                    hp={}, dead=[], casts=[])
                store._commit(state)
                clock = SimpleNamespace(now=10.)
                points = {str(slot): dict(actor=1000 + slot) for _, _, slot in cues if slot}
                world = SimpleNamespace(talking=1008, points=points,
                    visible={point['actor'] for point in points.values()})
                dungeon = SimpleNamespace(store=store, clock=lambda: clock.now, dungeon_units={},
                    c=SimpleNamespace(npcs=world), mall=SimpleNamespace(actor=store.actor))
                event = JinghuaStory.__new__(JinghuaStory)
                CollectingDialogue.__init__(event, dungeon, spec)
                event.current_wave = None
                event.sync_panel = Mock(return_value=[])
                combat = Mock(return_value=[])
                delivered = event.dialogue([(seconds, [event.cue(cue, points[str(slot)]['actor'] if slot else 0)])
                                            for seconds, cue, slot in cues])
                while event.lines:
                    clock.now = event.next_line
                    delivered.extend(event.poll(combat))
                self.assertEqual(delivered, [event.cue(cue, points[str(slot)]['actor'] if slot else 0)
                                            for _, cue, slot in cues])
                deadline = clock.now = event.next_line
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('jinghua save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'jinghua save failed'):
                            event.poll(combat)
                    write.assert_called_once()
                    self.assertEqual(event.next_line, deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(world.talking, 1008)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                retried = event.poll(combat)
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(world.talking)
                self.assertFalse(set(delivered) & set(retried))
                self.assertEqual(store.state.powers, before.powers)
                self.assertEqual(store.state.wallets, before.wallets)
                self.assertEqual(store.state.story_opening['receipt'], before.story_opening['receipt'])
                self.assertEqual(store.state.travel['instance']['phase'], 'complete' if step + 1 == DONE else 'active')
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)


class HengxiaCommitRecoveryTests(unittest.TestCase):
    def test_song_and_farewell_retry_atomic_save_without_replaying(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from story_collection import CollectingDialogue
        from story_hengxia import HengxiaFarewell
        from story_places import SCHOOL_SCENES

        spec = SCHOOL_SCENES[13558]
        for step, duration, cues in ((0, 12, (651431, 651538, 649396, 649242, 651454, 649407, 649336, 651534, 649464)),
                                     (2, 25.302, (649471, 649434, 649439, 649443, 649446, 651424, 649457))):
            with self.subTest(step=step), TemporaryDirectory(prefix='hengxia_save_') as temporary:
                store = PurchaseStore(Path(temporary) / 'store.json', (1 << 48) + 1001, {})
                state = copy.deepcopy(store.state)
                path = story.story_path(spec.quest)
                state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in story.PAID])
                origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13558)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=13558,
                    origin=origin, location=location, created=1000, phase='active', session='hengxia-save-test',
                    hp={}, dead=[], casts=[])
                store._commit(state)
                clock = SimpleNamespace(now=10.)
                world = SimpleNamespace(talking=1011, points={'11': dict(actor=1011)}, visible={1011})
                physical = (160169, 340463, 10068, 0)
                dungeon = SimpleNamespace(store=store, clock=lambda: clock.now,
                    _sample=Mock(return_value=(physical, (160169, 340463, 5034, 0))),
                    c=SimpleNamespace(npcs=world), mall=SimpleNamespace(actor=store.actor))
                event = HengxiaFarewell.__new__(HengxiaFarewell)
                CollectingDialogue.__init__(event, dungeon, spec)
                event._sync_panel = Mock(return_value=[])
                delivered = event.poll()
                while event.lines:
                    clock.now = event.next_line
                    delivered.extend(event.poll())
                self.assertEqual(delivered, [event.cue(cue, 1011) for cue in cues])
                deadline = clock.now = event.next_line
                self.assertAlmostEqual(deadline - 10, duration)
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('hengxia save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'hengxia save failed'):
                            event.poll()
                    write.assert_called_once()
                    self.assertEqual(event.next_line, deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(world.talking, 1011)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                retried = event.poll()
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(world.talking)
                self.assertFalse(set(delivered) & set(retried))
                self.assertEqual(store.state.powers, before.powers)
                self.assertEqual(store.state.wallets, before.wallets)
                self.assertEqual(store.state.story_opening['receipt'], before.story_opening['receipt'])
                self.assertEqual(store.state.travel['instance']['phase'], 'complete' if step == 2 else 'active')
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)


class KunyuCommitRecoveryTests(unittest.TestCase):
    def test_original_dialogues_retry_failed_save_without_replaying(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from story_dialogue import SceneDialogue
        from story_kunyu import CHALLENGE, DONE, PURSUIT, RESCUE, KunyuPursuit
        from story_places import SCHOOL_SCENES

        spec = SCHOOL_SCENES[13559]
        for step, gender in ((0, 0), (PURSUIT, 0), (CHALLENGE, 0), (RESCUE, 0), (RESCUE, 1), (RESCUE, 2)):
            with self.subTest(step=step, gender=gender), TemporaryDirectory(prefix='kunyu_save_') as temporary:
                store = PurchaseStore(Path(temporary) / 'store.json', (1 << 48) + 1001, {})
                state = copy.deepcopy(store.state)
                path = story.story_path(spec.quest)
                state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in story.PAID])
                origin = dict(map_id=10031, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13559)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=13559,
                    origin=origin, location=location, created=1000, phase='active', session='kunyu-save-test',
                    hp={}, dead=[], casts=[])
                store._commit(state)
                clock = SimpleNamespace(now=10.)
                points = {str(slot): dict(actor=1000 + slot) for slot in (5, 6, 7, 8, 9, 11)}
                world = SimpleNamespace(talking=1005, points=points,
                    visible={point['actor'] for point in points.values()})
                xy = (126379, 221223) if step == RESCUE else (128131, 222065)
                dungeon = SimpleNamespace(store=store, clock=lambda: clock.now, dungeon_units={},
                    _sample=lambda: ((*xy, 10189, 0), None),
                    c=SimpleNamespace(npcs=world, profile={'_role_gender': gender}),
                    mall=SimpleNamespace(actor=store.actor))
                event = KunyuPursuit.__new__(KunyuPursuit)
                SceneDialogue.__init__(event, dungeon, spec)
                event.sync_panel = Mock(return_value=[])
                event.tracks_for = Mock(return_value=([], True))
                combat = Mock(return_value=[])
                delivered = event.poll(combat)
                self.assertTrue(event.next_line)
                while event.lines:
                    clock.now = event.next_line
                    delivered.extend(event.poll(combat))
                deadline = clock.now = event.next_line
                before, saved = copy.deepcopy(store.state), store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('kunyu save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'kunyu save failed'):
                            event.poll(combat)
                    write.assert_called_once()
                    self.assertEqual(event.next_line, deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(world.talking, 1005)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                retried = event.poll(combat)
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(world.talking)
                self.assertFalse(set(delivered) & set(retried))
                self.assertEqual(store.state.powers, before.powers)
                self.assertEqual(store.state.wallets, before.wallets)
                self.assertEqual(store.state.story_opening['receipt'], before.story_opening['receipt'])
                self.assertEqual(store.state.travel['instance']['phase'], 'complete' if step + 1 == DONE else 'active')
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)


class ContinuousYihuaReplay(unittest.TestCase):
    defeat = yihua.YihuaFreshChainTests.defeat
    position = yihua.YihuaReconnectTests.position
    see = yihua.YihuaReconnectTests.see
    meet = yihua.YihuaReconnectTests.meet
    talk = yihua.YihuaReconnectTests.talk
    enter = yihua.YihuaReconnectTests.enter
    finish_dialogue = yihua.YihuaReconnectTests.finish_dialogue

    def setUp(self):
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.addCleanup(lambda: self.flow.session.close())
        shutil.copyfile(ROOT / 'offline_world_mob_rules.json',
                        self.flow.fixture.root / 'offline_world_mob_rules.json')
        self.flow.use_expanded_dungeon_rules()
        self.clock = Clock()
        self.clock.now = time.monotonic()
        self.terrain = Terrain()
        self.checkpoint_root = Path(self.enterContext(TemporaryDirectory(prefix='story_yihua_')))
        self.skill = ROOTS[9]
        self.serial = 1000
        self.audit = dict(committed=[], kills=[], deaths=[], casts=0, skill_root=self.skill,
                          original_event_success_verified=False, full_fresh_school_chain_verified=False,
                          progress_level_equipment_hp_or_kill_injection=False)
        self.audit['source_sha256'] = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ('story_opening.py', 'story_yihua.py', 'story_dungeon.py', 'native_dungeon_units.py',
                         'static/story_school_openings.json', 'static/story_quest_rewards.json',
                         'static/careers/equipment_profiles.json', 'static/test_story_yihua_fresh_chain.py')}

    def start(self, resume, source=CHECKPOINT):
        flow = self.flow
        if resume:
            saved = json.loads((source / 'checkpoint.json').read_text('utf8'))
            for name, digest in saved['store_sha256'].items():
                original = source / 'store' / name
                self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), digest)
            flow.session.close()
            shutil.copytree(source / 'store', flow.fixture.root, dirs_exist_ok=True)
            flow.session = flow.fixture.fresh()
            flow.fixture.login(flow.session)
            flow.role = next(r for r in flow.session.roles.roles if r['actor_id'] == saved['actor'])
            flow.fixture.select(flow.session, flow.role)
            flow.store = flow.session.active[2].store
            mid = flow.session.travel.location['map_id']
            flow.send(0xd47, struct.pack('>III', mid, 0, 0))
            self.audit = saved['audit']
            self.serial = saved['serial']
            self.clock.now = max(self.clock.now, saved['clock'])
            self.assertEqual(flow.store.state.story_opening, self.audit['observed']['story'])
            self.assertEqual(flow.store.state.actor_experience, self.audit['observed']['experience'])
            self.audit.setdefault('before_cold_resume', self.audit['observed'])
            self.audit.setdefault('cold_resumes', []).append(dict(
                map=mid, quest=flow.store.state.story_opening['quest'],
                retained_kills=len(self.audit['kills']),
                replay_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
        else:
            self.assertEqual(flow.start(9), 10001)
            self.assertEqual(tuple(i.template_id for i in flow.store.state.equipped), STARTER)
            self.audit['initial'] = self.snapshot()
        self.assertIn(flow.fixture.root.resolve(), flow.store.path.resolve().parents)
        self.d = flow.session.dungeon
        self.d.clock = self.clock
        self.d.rng.seed(0)
        skills = flow.session.active[0]
        self.enterContext(patch.object(skills, 'clock', self.clock))
        self.enterContext(patch.object(skills.entry_skills, 'clock', self.clock))
        self.assertIn(self.skill, flow.session.profile['skills'])
        self.enterContext(patch.object(flow.session.fashion_summons, 'clock', lambda: skills.entry_skills.clock()))

    def snapshot(self):
        flow = self.flow
        state = flow.store.state
        context = state.travel['instance']
        return dict(actor=flow.role['actor_id'], level=flow.session.role['level'],
                    story=copy.deepcopy(state.story_opening), experience=copy.deepcopy(state.actor_experience),
                    powers=copy.deepcopy(state.powers), wallets=copy.deepcopy(state.wallets),
                    equipped=[i.template_id for i in state.equipped], map=flow.session.npcs.map_id,
                    instance=copy.deepcopy(context))

    def bind_scene(self):
        self.world = self.flow.session.npcs
        self.world.terrain = self.d.terrain = self.terrain
        mobs = self.flow.session.world_mobs
        if mobs is not None:
            mobs.terrain = self.terrain
            mobs.clock = self.clock
            mobs.rng.seed(0)

    def load(self, mid):
        packets = self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.bind_scene()
        return packets

    def commit_stage(self, stage):
        self.flow.submit(stage)
        self.audit['committed'].append(stage)
        self.checkpoint('offline_normal_submission')

    def battle(self):
        for index, row in enumerate(self.d.rows):
            if index < len(self.d.context['dead']):
                continue
            point = row['position']
            self.position(point['x'] - 40, point['y'], 1000, point['layer'])
            self.clock.now += 4
            self.d.poll_replies()
            if self.d.pending_height:
                self.terrain.complete()
                self.d.poll_replies()
            self.assertEqual(self.d.index, index)
            self.assertIsNotNone(self.d.boss)
            self.defeat(self.d.boss)
            self.assertEqual(len(self.d.context['dead']), index + 1)
            self.audit['kills'].append(dict(map=self.d.context['map_id'], index=index, template=row['template_id']))
            print(json.dumps(dict(map=self.d.context['map_id'], defeated=index + 1,
                                  total=len(self.d.rows), hp=self.flow.store.state.powers[0]),
                             ensure_ascii=False), flush=True)
            if index % 6 == 0 or index == len(self.d.rows) - 1:
                self.checkpoint('offline_actual_kills_saved')

    def defeat_public(self, key):
        from static.world_mobs.test_world_mob_runtime import request

        flow = self.flow
        mobs = flow.session.world_mobs
        entry = mobs.entries[key]
        actor = entry['actor']
        self.assertIn(actor, mobs.visible)
        skills = flow.session.active[0]
        for _ in range(128):
            self.serial += 1
            self.audit['casts'] += 1
            flow.session.handle_request(0x172, request(self.skill, self.serial, actor, actor=flow.role['actor_id']))
            for _ in range(14):
                self.clock.now += .1
                flow.session.accepted_combat(skills.poll_replies())
                mobs.poll_replies()
                self.assertGreater(flow.store.state.powers[0][0], 0, '公开地图自然死亡现场保留')
                if not entry['alive']:
                    self.audit['kills'].append(dict(map=mobs.map_id, point=key,
                        template=mobs.points[key]['template_id'], generation=entry['generation']))
                    return
        self.fail(f'公开目标{key}未击败：{skills.entry_skills.last_result}')

    def run_jiuhua(self):
        flow = self.flow
        self.bind_scene()
        self.audit.pop('stopped_before', None)
        self.audit['continuation_scope'] = '现有离线生产行为；不代表原10200成功图验收'
        self.audit['world_mob_rules_sha256'] = hashlib.sha256(
            (flow.fixture.root / 'offline_world_mob_rules.json').read_bytes()).hexdigest()
        if flow.store.state.story_opening['quest'] == 35001:
            self.assertEqual(self.world.map_id, 10031)
            self.checkpoint('offline_yihua_school_entry_reached')
            return
        if flow.store.state.story_opening['quest'] == 2:
            self.commit_stage(2)
        if flow.store.state.story_opening['quest'] == 3:
            self.talk(3, 0, 146)
            self.commit_stage(3)
        if flow.store.state.story_opening['quest'] == 4:
            if self.world.map_id == 10001:
                self.position(270300, 329300, 100)
                self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
                self.load(10041)
            self.assertEqual(self.world.map_id, 10041)
            if flow.store.state.story_opening['bits'] == 0:
                self.meet(238, 100)
                self.d.poll_replies()
                self.assertEqual(flow.store.state.story_opening['bits'], 1)
            if flow.store.state.story_opening['bits'] == 1:
                self.battle()
                self.assertEqual(flow.store.state.story_opening['bits'], 2)
            if flow.store.state.story_opening['bits'] == 2:
                self.meet(237, 100)
                self.d.poll_replies()
                self.assertEqual(flow.store.state.story_opening['bits'], 3)
            if flow.store.state.story_opening['bits'] == 3:
                self.position(289904, 311970, 10802)
                self.d.poll_replies()
                self.assertEqual(flow.store.state.story_opening['bits'], 4)
            self.assertIn(0x3fd, map(op, self.d.poll_replies()))
            self.load(10001)
            self.commit_stage(4)
        if flow.store.state.story_opening['quest'] == 17:
            self.position(287904, 309970, 100)
            flow.session.calendar.force_quick.story.poll()
            self.commit_stage(17)
        if flow.store.state.story_opening['quest'] == 18:
            self.talk(18, 1, 133)
            self.commit_stage(18)
        if flow.store.state.story_opening['quest'] == 19:
            self.position(294541, 308985, 1000)
            mobs = flow.session.world_mobs
            self.assertIsNotNone(mobs, '正式世界怪配置未启用')
            for _ in range(10):
                groups = story.active_story_groups(flow.store.state.story_opening, 10001)
                if not groups:
                    break
                mobs.poll_replies()
                if mobs.pending:
                    self.terrain.complete()
                    mobs.poll_replies()
                self.audit['task19_runtime'] = dict(active=mobs.active(), map=mobs.map_id,
                    groups={key: dict(mobs.entries[key]) for key in ('100363', '100364') if key in mobs.entries})
                self.defeat_public(str(min(groups)))
                self.checkpoint('offline_task19_actual_kill')
                self.clock.now += 5
            self.assertEqual(flow.store.state.story_opening['bits'], 26)
            self.commit_stage(19)
        if flow.store.state.story_opening['quest'] == 20:
            self.talk(20, 4, 134)
            self.commit_stage(20)
        if flow.store.state.story_opening['quest'] == 6:
            self.commit_stage(6)
        if flow.store.state.story_opening['quest'] == 7:
            if self.world.map_id == 10001:
                self.position(303400, 298700, 100)
                self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
                self.load(10043)
            if flow.store.state.story_opening['bits'] == 0:
                self.position(304144, 298754, 100)
                self.d.poll_replies()
                self.assertEqual(flow.store.state.story_opening['bits'], 1)
            if flow.store.state.story_opening['bits'] == 1:
                self.battle()
                self.assertEqual(flow.store.state.story_opening['bits'], 2)
            self.d.poll_replies()
            self.assertIsNotNone(self.d.return_at)
            self.clock.now = max(self.clock.now, self.d.return_at)
            self.assertIn(0x3fd, map(op, self.d.poll_replies()))
            self.load(10001)
            self.commit_stage(7)
        if flow.store.state.story_opening['quest'] == 21:
            self.position(303768, 292887, 100)
            flow.session.calendar.force_quick.story.poll()
            self.commit_stage(21)
        if flow.store.state.story_opening['quest'] == 22:
            self.talk(22, 0, 212)
            self.commit_stage(22)
        if flow.store.state.story_opening['quest'] == 8:
            self.commit_stage(8)
        if flow.store.state.story_opening['quest'] == 9:
            if self.world.map_id == 10001:
                self.position(295200, 275700, 100)
                self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
                self.load(10044)
            if flow.store.state.story_opening['bits'] == 0:
                self.battle()
                self.assertEqual(flow.store.state.story_opening['bits'], 1)
            self.position(292320, 266786, 100)
            self.d.poll_replies()
            self.assertEqual(flow.store.state.story_opening['bits'], 2)
            self.assertIn(0x3fd, map(op, flow.send(0x4e2f, struct.pack('>i', 0))))
            self.load(10001)
            self.commit_stage(9)
        if flow.store.state.story_opening['quest'] == 10:
            if self.world.map_id == 10001:
                self.meet(137, 100)
                self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
                self.load(10045)
            if flow.store.state.story_opening['bits'] == 0:
                self.meet(211, 100)
                self.d.poll_replies()
                self.assertEqual(flow.store.state.story_opening['bits'], 1)
            self.d.poll_replies()
            self.assertIsNotNone(self.d.return_at)
            self.clock.now = max(self.clock.now, self.d.return_at)
            self.assertIn(0x3fd, map(op, self.d.poll_replies()))
            self.load(10001)
            self.commit_stage(10)
        self.assertEqual(flow.store.state.story_opening['quest'], 25)
        if self.world.map_id == 10001:
            self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
            self.load(10031)
        self.talk(25, 0, 211)
        self.commit_stage(25)
        self.assertEqual(flow.store.state.story_opening['quest'], 35001)
        self.checkpoint('offline_yihua_school_entry_reached')

    def run_school(self):
        import entity_protocol as wire
        from identity_fishing_waters import catalog
        from static.world_mobs.test_world_mob_runtime import request
        from static.test_story_school_taibai_zhenwu import SchoolTerrain
        from story_yushan import VANGUARD

        flow = self.flow
        self.terrain = SchoolTerrain()
        self.bind_scene()
        self.assertEqual(flow.store.state.story_opening['quest'], 35001)
        self.talk(35001, 0, 12)
        self.commit_stage(35001)
        self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
        self.load(10031)
        for stage, index, slot in ((35051, 0, 13), (35052, 1, 14), (35053, 2, 15)):
            self.talk(stage, index, slot)
            self.commit_stage(stage)
        self.commit_stage(35002)
        event = self.enter(13550)
        self.see(2, 22169)
        self.position(*event.route[0])
        self.d.poll_replies()
        self.clock.now = event.next_line
        for _ in range(16):
            self.d.poll_replies()
            if event.walk.arrived:
                break
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived)
        self.position(*event.route[-1])
        self.finish_dialogue(event, 649176)
        for step in (1, 2):
            self.assertEqual(event.step, step)
            self.d.poll_replies()
            self.position(*event.objects[step].position)
            flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, event.entity.actor, flow.role['actor_id']))
            self.clock.now += 3.01
            self.d.poll_replies()
        for _ in range(16):
            self.d.poll_replies()
            if event.walk.arrived:
                break
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived)
        self.meet(2, 22169)
        self.finish_dialogue(event, 649104)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35003)
        self.talk(35004, 0, 21)
        self.commit_stage(35004)
        with patch.object(flow, 'meet', side_effect=lambda slot, functions=(): self.meet(slot, 100, functions)):
            flow.play_yihua_painting_and_visitors()
        self.audit['committed'].extend((35005, 35056, 35057, 35058, 35055, 35006))
        self.clock.now = max(self.clock.now, self.d.clock.now)
        self.d.clock = self.clock
        self.bind_scene()
        self.checkpoint('offline_yihua_painting_and_visitors_completed')
        event = self.enter(13552)
        self.see(2, 31240)
        self.finish_dialogue(event, 649257)
        self.see(3, 31258)
        self.finish_dialogue(event, 649423)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35059)
        actor = self.meet(210, 100, (1012002500,))
        flow.send(0x151a, struct.pack('>QiI', actor, 1012002503, 0))
        self.commit_stage(35060)
        self.commit_stage(35007)
        for stage, slot in ((35008, 30), (35009, 25)):
            self.talk(stage, 0, slot)
            self.commit_stage(stage)
        area, = catalog().regions(10031, 80020)
        self.position(area['x'], area['y'], area['z'])
        self.serial += 1
        flow.session.handle_request(0x172, request(2104001, self.serial, 0, actor=flow.role['actor_id']))
        self.assertTrue(flow.session.active[0].entry_skills.last_result['accepted'])
        flow.session.calendar.force_quick.story.poll()
        self.clock.now += 5.01
        flow.session.calendar.force_quick.story.poll()
        self.commit_stage(35010)
        self.talk(35011, 0, 68)
        self.commit_stage(35011)
        event = self.enter(13553)
        self.see(2, 100)
        self.meet(3, 100)
        self.finish_dialogue(event, 649548)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35061)
        quick = flow.session.calendar.force_quick
        target = story.SCHOOL_TARGETS[35062][0]
        _, x, y, z = target['points'][0]
        self.position(x, y, z)
        with patch.object(quick, 'clock', self.clock):
            quick.story.poll()
            gathering = quick.story.gathering
            for index in (0, 0, 0, 1, 1, 1):
                obj = next(obj for obj in gathering.points.values()
                           if gathering.objectives[obj.actor] == index
                           and str(obj.instance) not in flow.store.state.story_opening.get('picked', {}))
                self.position(obj.x, obj.y, obj.z, obj.layer)
                quick.story.poll()
                flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, flow.role['actor_id']))
                self.clock.now += 1.01
                quick.story.poll()
        self.commit_stage(35062)
        self.talk(35063, 3, 34)
        self.commit_stage(35063)
        self.commit_stage(35012)
        event = self.enter(13554)
        self.see(2, 100)
        self.see(3, 100)
        self.finish_dialogue(event, (649889, 649892, 649895)[flow.session.profile['_role_gender']])
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35013)
        for stage, slot in ((35064, 542), (35098, 544), (35099, 545)):
            actor = self.see(slot, 100)
            pill, = (i for i in flow.store.state.items if i.template_id == 10120002)
            flow.send(0x3e80, struct.pack('>BBHBQHHHi', 3, 2, pill.position, 1, actor, 1, 0, 0, 712))
            self.commit_stage(stage)
        for stage in (35065, 35014, 35066, 35067, 35015):
            for target in story.SCHOOL_TARGETS[stage]:
                self.talk(stage, target['index'], target['instance'])
            self.commit_stage(stage)
        self.assertEqual(flow.store.state.story_opening['quest'], 35016)
        event = self.enter(13555)
        self.position(146200, 246000, 10900)
        self.world.poll_replies()
        self.terrain.complete()
        self.world.poll_replies()
        self.assertIn(self.world.points['27']['actor'], self.world.visible)
        for _ in range(32):
            self.d.poll_replies()
            if event.step != 0:
                break
            self.clock.now = max(self.clock.now + .1, event.next_line)
        self.assertEqual(event.step, VANGUARD)
        self.d.poll_replies()
        self.terrain.complete()
        self.d.poll_replies()
        self.assertEqual(event.wave_ready, VANGUARD)
        self.assertEqual(len(self.d.dungeon_units), 15)
        self.assertTrue(all(n['hp'][0] > 0 for n in self.d.dungeon_units.values()))
        node = min(self.d.dungeon_units.values(), key=lambda n: n['row']['boss_id'])
        x, y, z, layer = node['physical']
        self.position(x - 40, y, z, layer)
        initial_hp = node['hp'][0]
        self.serial += 1
        self.audit['casts'] += 1
        skills = flow.session.active[0]
        flow.session.handle_request(0x172, request(self.skill, self.serial, node['actor'], actor=flow.role['actor_id']))
        result = copy.deepcopy(skills.entry_skills.last_result)
        self.assertTrue(result['accepted'], result)
        for _ in range(14):
            self.clock.now += .1
            self.d.accepted(skills.poll_replies())
            self.d.poll_replies()
            if flow.store.state.powers[0][0] <= 0:
                self.audit['deaths'].append(dict(map=13555, step=event.step, enemy_hp=node['hp'][0]))
                break
        flow.submit(35016, -1)
        saved = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(saved, flow.store.state)
        self.audit['first_school_battle'] = dict(quest=35016, step=event.step,
            targets=len(self.d.dungeon_units), level=flow.session.role['level'],
            hp=flow.store.state.powers[0], actor=flow.role['actor_id'],
            target=node['row']['template_id'], target_hp_before=initial_hp, target_hp_after=node['hp'][0],
            input_result=result)
        self.checkpoint('offline_yihua_first_school_battle_reached')
        print(json.dumps(self.audit['first_school_battle'], ensure_ascii=False), flush=True)

    def checkpoint(self, status):
        root = self.checkpoint_root
        shutil.copytree(self.flow.fixture.root, root / 'store', dirs_exist_ok=True)
        self.audit['observed'] = self.snapshot()
        hashes = {p.relative_to(root / 'store').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (root / 'store').rglob('*') if p.is_file()}
        self.saved_checkpoint = dict(status=status, actor=self.flow.role['actor_id'], clock=self.clock.now,
                     serial=self.serial, audit=copy.deepcopy(self.audit), store_sha256=hashes,
                     private_resume_contract='正常冷重登返回母图；不注入旧私有位面。已提交任务保留，中途未完成战斗不保证续敌序。',
                     resume='E:/Python315/python.exe -B -m static.test_story_yihua_fresh_chain --replay --resume')
        print(json.dumps(dict(status=status, quest=self.flow.store.state.story_opening['quest'],
                              kills=len(self.audit['kills']), casts=self.audit['casts'],
                              deaths=len(self.audit['deaths'])), ensure_ascii=False), flush=True)

    def test_fresh_character_continuous_to10200_evidence_boundary(self):
        from collections import Counter
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import target
        from static.test_story_school_taibai_zhenwu import SchoolTerrain

        archive = ROOT / 'tmp/story_yihua_after_task7_20261128/r_c54575c9/cp'
        archive_hashes = json.loads((archive / 'checkpoint.json').read_text('utf8'))['store_sha256']
        for name, digest in archive_hashes.items():
            self.assertEqual(hashlib.sha256((archive / 'store' / name).read_bytes()).hexdigest(), digest)
        self.start(False)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        initial = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        self.assertEqual((initial.story_opening['quest'], initial.story_opening['bits']), (31, 0))
        self.assertFalse(initial.story_opening['receipt'])
        self.assertFalse(initial.gm_history)
        requests, killed = [], []
        original_request = session.handle_request
        self.audit['inputs'] = {}
        self.terrain = SchoolTerrain()
        self.bind_scene()
        began = time.perf_counter()

        def request(mid, body):
            packets = original_request(mid, body)
            if mid == 0x172:
                spell, _, serial = struct.unpack_from('>IIH', body, 28)
                result = session.active[0].entry_skills.last_result
                requests.append(dict(spell=spell, serial=serial, accepted=result['accepted'],
                                     reason=result.get('reason')))
            return packets

        def observe_kills():
            recorded = {row['slot'] for row in self.audit['kills']}
            for row in self.d.rows:
                slot = row['boss_id']
                dead_actor = actor_id(self.d.instance, slot)
                if dead_actor in self.d.context['dead'] and slot not in recorded:
                    self.assertEqual(self.d.context['hp'][str(dead_actor)][0], 0)
                    self.audit['kills'].append(dict(slot=slot, template=row['template_id']))
                    killed.append(row['template_id'])
            print(json.dumps(dict(fresh=True, map=10042, defeated=len(killed), total=39,
                inputs=len(requests), deaths=len(self.audit['deaths']), hp=store.state.powers[0],
                elapsed=round(time.perf_counter() - began, 3)), ensure_ascii=False), flush=True)

        with patch.object(session, 'handle_request', side_effect=request):
            for stage, targets in ((31, ((0, 927),)), (32, ((1, 136), (2, 143))), (1, ())):
                for index, slot in targets:
                    self.talk(stage, index, slot)
                flow.submit(stage)
                self.audit['committed'].append(stage)
            prefix = copy.deepcopy(store.state)
            flow.submit(1, -1)
            flow.submit(2, -1)
            guide = self.meet(117, 100)
            self.assertIn(0x3fd, map(op, flow.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
            self.load(10042)
            self.assertEqual(self.d.context['plane_id'], 10101)
            self.assertEqual(tuple(len(group) for group in self.d.jiuhua_wave.groups), (24, 1, 12, 1, 1))
            for group in self.d.jiuhua_wave.groups:
                point = group[0]['position']
                self.position(point['x'] - 40, point['y'], 1000, point['layer'])
                for _ in range(6):
                    self.d.poll_replies()
                    self.terrain.complete()
                    self.d.poll_replies()
                    if target(self.d, actor_id(self.d.instance, group[0]['boss_id'])) is not None:
                        break
                    self.clock.now += 3.01
                live = {row['boss_id'] for row in group}
                self.assertEqual({node['row']['boss_id'] for node in self.d.dungeon_units.values()}, live)
                for row in group:
                    enemy = actor_id(self.d.instance, row['boss_id'])
                    for _ in range(160):
                        if enemy in self.d.context['dead']:
                            break
                        node = target(self.d, enemy)
                        self.assertIsNotNone(node, row)
                        self.terrain.complete()
                        self.clock.now += 1.5
                        YihuaYushanCheckpointTests.cast_at(self, self.skill, node)
                    self.assertIn(enemy, self.d.context['dead'], (row, self.audit))
                    observe_kills()
                    self.assertEqual(store.state.story_opening['bits'], int(len(killed) == 39))
            self.assertEqual(store.state.wallets, prefix.wallets)
            self.assertEqual(store.state.actor_experience, prefix.actor_experience)
            self.assertEqual(store.state.items, prefix.items)
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        self.assertEqual(self.audit['committed'], [31, 32, 1])
        self.assertEqual(Counter(killed), {20101001: 8, 20101002: 14, 20101003: 14, 20101005: 2, 20101012: 1})
        self.assertEqual(len(self.d.context['dead']), 39)
        self.assertEqual(len(requests), self.audit['casts'])
        self.assertEqual({row['spell'] for row in requests}, {self.skill})
        self.assertTrue(any(row['accepted'] for row in requests))
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (2, 1))
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(session.npcs.map_id, 10042)
        self.assertFalse(self.audit['original_event_success_verified'])
        self.assertFalse(self.audit['full_fresh_school_chain_verified'])
        self.assertEqual(store.state.equipped, initial.equipped)
        self.assertEqual(store.state.wallets['bound_silver'], initial.wallets['bound_silver'] + story.REWARDS[1]['silver'])
        self.assertEqual(store.state.actor_experience, dict(level=1, current=15, extra=0, extra_ratio=0))
        self.assertEqual(sum(item.template_id == 6006001 for item in store.state.items), 1)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), 1)
        self.assertEqual(set(session.profile['skills']), learned)
        boundary = copy.deepcopy(store.state)
        for stage in (31, 32, 1, 25, 35001, 5414):
            flow.submit(stage, -1)
            self.assertEqual(store.state, boundary)
        boundary.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, boundary)
        observed = dict(map=10042, quest=2, bits=1, phase=self.d.context['phase'],
                        defeated=len(self.d.context['dead']), return_at=self.d.return_at,
                        original_success_verified=False, returned_or_submitted_quest2=False)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.d = flow.session.dungeon
        self.d.clock = self.clock
        self.load(10042)
        cold = flow.store.state
        self.assertEqual(flow.session.role['actor_id'], actor)
        self.assertEqual(flow.session.travel.location['map_id'], 10042)
        expected_cold = copy.deepcopy(boundary)
        expected_cold.travel['instance']['session'] = flow.session.session_nonce
        self.assertEqual(cold, expected_cold)
        self.assertEqual(len(cold.travel['instance']['dead']), 39)
        self.assertIsNone(cold.travel['pending'])
        self.assertEqual(cold.story_opening, boundary.story_opening)
        self.assertEqual(cold.powers, boundary.powers)
        self.assertEqual(cold.wallets, boundary.wallets)
        self.assertEqual(cold.actor_experience, boundary.actor_experience)
        self.assertEqual(cold.items, boundary.items)
        self.assertEqual(cold.equipped, boundary.equipped)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        retained = copy.deepcopy(cold)
        for stage in (1, 25, 35001, 5414):
            flow.submit(stage, -1)
            self.assertEqual(flow.store.state, retained)
        self.assertEqual(PurchaseStore(flow.store.path, actor, flow.store.policies).state, retained)
        for name, digest in archive_hashes.items():
            self.assertEqual(hashlib.sha256((archive / 'store' / name).read_bytes()).hexdigest(), digest)
        roots = (flow.fixture.root, self.checkpoint_root)
        print(json.dumps(dict(fresh=True, actor=actor, uninterrupted_store=True, observed=observed,
            cold_map=10042, quest=2, bits=1, committed=self.audit['committed'], kills=len(killed),
            inputs=len(requests), accepted=sum(row['accepted'] for row in requests),
            rejections=dict(Counter(str(row['reason']) for row in requests if not row['accepted'])),
            deaths=self.audit['deaths'], experience=cold.actor_experience, hp=cold.powers[0], mp=cold.powers[1],
            silver=cold.wallets['bound_silver'], archive_hashes=len(archive_hashes),
            cold_store=True, cold_session=True, full_fresh_to5414=False), ensure_ascii=False), flush=True)
        self.doCleanups()
        for root in roots:
            self.assertFalse(root.exists())
        print('fresh temporary stores cleaned', flush=True)

    def run_chain(self):
        flow = self.flow
        for stage, targets in ((31, ((0, 927),)), (32, ((1, 136), (2, 143))), (1, ())):
            if flow.store.state.story_opening['quest'] != stage:
                continue
            for index, slot in targets:
                flow.talk(stage, index, slot)
            flow.submit(stage)
            self.audit['committed'].append(stage)
            self.checkpoint('normal_submission')
        if flow.store.state.story_opening['quest'] != 2:
            self.run_jiuhua()
            return
        if not flow.store.state.story_opening['bits']:
            guide = flow.meet(117)
            entered = flow.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
            self.assertIn(0x3fd, map(op, entered))
            flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
            self.d.terrain = flow.session.npcs.terrain = self.terrain
            for index, row in enumerate(self.d.rows):
                p = row['position']
                self.terrain.pos = p['x'] - 40, p['y'], 1000, p['layer']
                self.clock.now += 4
                self.d.poll_replies()
                if self.d.pending_height:
                    self.terrain.complete()
                    self.d.poll_replies()
                self.assertEqual(self.d.index, index)
                node = self.d.boss
                self.assertIsNotNone(node)
                self.defeat(node)
                self.assertEqual(len(self.d.context['dead']), index + 1)
                self.audit['kills'].append(dict(index=index, template=row['template_id']))
                if index in (0, 12, 25, 38):
                    self.checkpoint('actual_kills_saved')
            self.assertEqual(flow.store.state.story_opening['bits'], 1)
        if flow.session.npcs.map_id == 10042:
            self.d.poll_replies()
            self.assertIsNotNone(self.d.return_at)
            self.clock.now = max(self.clock.now, self.d.return_at)
            self.assertIn(0x3fd, map(op, self.d.poll_replies()))
            self.load(10001)
        self.run_jiuhua()


class YihuaYushanCheckpointTests(ContinuousYihuaReplay):
    """旧25归档同角色加已验原奖励重建；不是fresh或原Store快照。"""

    def prepare_checkpoint(self, stage=35016, bits=1, scene=13555):
        import actor_experience_state
        from actor_experience_rewards import commit_reward
        from native_purchase_store import Offer
        from static.test_story_school_taibai_zhenwu import SchoolTerrain
        from story_skill_rewards import grant

        source = ROOT / 'tmp/story_yihua_after_task7_20261128/r_c54575c9/cp'
        self.start(True, source)
        self.source = source
        self.source_hashes = json.loads((source / 'checkpoint.json').read_text('utf8'))['store_sha256']
        self.audit = dict(committed=[], kills=[], deaths=[], casts=0, inputs={}, reconstructed=True)
        flow = self.flow
        self.assertEqual(flow.store.state.actor_experience, dict(level=1, current=828, extra=0, extra_ratio=0))
        state = copy.deepcopy(flow.store.state)
        path = story.story_path(stage)
        prior = path[path.index(25):path.index(stage)]
        state.story_opening.update(quest=stage, bits=bits, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in story.PAID])
        for qid in prior:
            if qid not in story.REWARDS:
                continue
            reward = story.REWARDS[qid]
            level = state.actor_experience['level']
            grant(state, qid, 9, level)
            state.wallets['bound_silver'] += reward['silver']
            for good in reward['goods']:
                if good['career'] not in (None, 9) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                flow.store._offer(offer)
                flow.store._deliver(state, offer, 1)
            actor_experience_state.credit(state, dict(flow.session.role, level=level), reward['experience'])
        # 35064/35098/35099各正常使用一颗原任务药；检查点不补回已消耗物品。
        flow.store._consume_exchange_items(state, 10120002, 3)
        commit_reward(flow.session.active[2], flow.session.role, state, 'story',
                      state.story_opening['receipt'][-1], flow.session.experience)
        self.d = flow.session.dungeon
        self.d.clock = self.clock
        self.d.rng.seed(0)
        skills = flow.session.active[0]
        self.enterContext(patch.object(skills, 'clock', self.clock))
        self.enterContext(patch.object(skills.entry_skills, 'clock', self.clock))
        self.enterContext(patch.object(flow.session.fashion_summons, 'clock', self.clock))
        self.terrain = SchoolTerrain()
        self.bind_scene()
        self.assertEqual(tuple(i.template_id for i in flow.store.state.equipped), STARTER)
        self.assertEqual((flow.session.role['level'], flow.store.state.powers[0]), (2, (84, 479)))
        school = story.SCHOOLS[9]
        flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10031)
        self.assertEqual((flow.store.state.story_opening['quest'], flow.store.state.story_opening['bits']),
                          (stage, bits))
        self.serial = 23000
        print(json.dumps(dict(checkpoint='reconstructed', actor=flow.role['actor_id'],
            quest=stage, bits=bits, level=flow.session.role['level'], experience=flow.store.state.actor_experience,
            hp=flow.store.state.powers[0], silver=flow.store.state.wallets['bound_silver']), ensure_ascii=False), flush=True)
        if scene is not None:
            return self.enter(scene)

    def cast_at(self, spell, node):
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request
        from story_yushan import XP

        skills = self.flow.session.active[0]
        physical, _ = position(node, self.clock())
        self.position(round(physical[0]) - 35, round(physical[1]), round(physical[2]), physical[3])
        self.serial += 1
        self.audit['casts'] += 1
        self.audit['inputs'][spell] = self.audit['inputs'].get(spell, 0) + 1
        self.flow.session.handle_request(0x172, request(spell, self.serial,
            0 if spell == XP else node['actor'], actor=self.flow.role['actor_id']))
        self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
        for _ in range(100):
            self.clock.now += .1
            self.d.accepted(skills.poll_replies())
            self.d.poll_replies()
            if self.flow.store.state.powers[0][0] <= 0:
                dead = list(self.d.context['dead'])
                progress = copy.deepcopy(self.flow.store.state.story_opening)
                self.audit['deaths'].append(dict(step=progress['bits'], target=node['row']['boss_id'], hp=node['hp'][0]))
                self.clock.now = self.d.dead_at
                self.assertIn(0x53d, map(op, self.d.poll_replies()))
                self.assertEqual(self.d.context['dead'], dead)
                self.assertEqual(self.flow.store.state.story_opening, progress)
                return
            if not skills.entry_skills.pending:
                return
        self.fail(f'原技能段未结束：{spell}')

    def clear_wave(self, event, count, spell=20007001):
        wave = event.wave_at(event.step)
        self.d.poll_replies()
        self.terrain.complete()
        self.d.poll_replies()
        self.assertEqual(event.wave_ready, wave)
        nodes = list(self.d.dungeon_units.values())
        self.assertEqual(len(nodes), count)
        for node in nodes:
            for _ in range(160):
                if not node['hp'][0]:
                    break
                self.clock.now += 25
                self.d.poll_replies()
                self.cast_at(spell, node)
            self.assertEqual(node['hp'][0], 0, (wave, node['row'], self.flow.fixture.events[-5:]))
            self.audit['kills'].append(dict(wave=wave, slot=node['row']['boss_id'], template=node['row']['template_id']))
        expected = wave + (1 << count) - 1
        self.assertEqual(event.step, expected)
        cold = PurchaseStore(self.flow.store.path, self.flow.store.actor, self.flow.store.policies).state
        self.assertEqual(cold, self.flow.store.state)
        print(json.dumps(dict(wave=wave, bits=event.step, kills=len(self.audit['kills']),
            casts=self.audit['casts'], deaths=len(self.audit['deaths'])), ensure_ascii=False), flush=True)

    def listen_yushan(self, event, step):
        from story_yushan import SCENES

        for _, _, slot in SCENES[step]:
            if slot:
                self.see(slot, 10900)
        packets = []
        for _ in range(64):
            packets.extend(self.d.poll_replies())
            if event.step != step:
                self.assertEqual(event.step, step + 1)
                return packets
            self.clock.now = max(self.clock.now + .1, event.next_line)
        self.fail(f'玉山对白未结束：{step}')

    def test_reconstructed35016_clears_yushan_and_jade_to35073(self):
        import entity_protocol as wire
        import quest_protocol as q
        from story_yushan import (AID, AQI, CHASE, CONFRONTATION, DEPTHS, DONE, ENDING,
            ESCAPE, FLAG_BEARERS, LESSON, PATH, PIRATES, THANKS, VANGUARD, XP)

        event = self.prepare_checkpoint()
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        flow.submit(35016, -1)
        self.assertEqual(event.step, VANGUARD)
        self.clear_wave(event, 15)
        self.assertEqual(event.step, PATH)
        self.position(136698, 244140, 10893, 1)
        self.d.poll_replies()
        self.assertEqual(event.step, PATH)
        self.position(136698, 244140, 10893)
        self.d.poll_replies()
        self.assertEqual(event.step, AID)
        self.listen_yushan(event, AID)
        self.assertEqual(event.step, FLAG_BEARERS)
        self.clear_wave(event, 10)
        self.assertEqual(event.step, THANKS)
        self.listen_yushan(event, THANKS)
        self.assertEqual(event.step, DEPTHS)
        self.position(133414, 243244, 10900)
        self.d.poll_replies()
        self.assertEqual(event.step, CONFRONTATION)
        self.listen_yushan(event, CONFRONTATION)
        self.assertEqual(event.step, AQI)
        self.clear_wave(event, 1)
        self.assertEqual(event.step, ESCAPE)
        self.listen_yushan(event, ESCAPE)
        self.assertEqual(event.step, CHASE)
        self.position(134471, 253254, 10900)
        self.d.poll_replies()
        self.clock.now = event.chase_started + event.tracks.times['27'][-1] + .01
        self.d.poll_replies()
        self.assertEqual(event.step, LESSON)
        self.assertIn(flow.session.active[0].learn_packet, self.listen_yushan(event, LESSON))
        self.assertEqual(event.step, PIRATES)
        self.clear_wave(event, 11, XP)
        self.assertEqual(event.step, ENDING)
        self.listen_yushan(event, ENDING)
        self.assertEqual(event.step, DONE)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        silver = store.state.wallets['bound_silver']

        def commit(stage):
            previous = store.state.wallets['bound_silver']
            tokens = len(story.reward_tokens(store.state.story_opening))
            flow.submit(stage)
            self.audit['committed'].append(stage)
            reward = story.REWARDS.get(stage, {})
            self.assertEqual(store.state.wallets['bound_silver'], previous + reward.get('silver', 0))
            self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + int(stage in story.PAID))
            flow.submit(stage, -1)

        commit(35016)
        quick = session.calendar.force_quick
        with patch.object(quick, 'clock', self.clock):
            def collect(slot, x, y, z):
                self.position(x, y, z)
                quick.story.poll()
                obj = next(obj for obj in quick.story.gathering.points.values() if obj.instance == slot)
                self.assertIn(wire.build_collect_phase(900202, actor, obj.actor, 2, 1000),
                    flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, actor)))
                self.clock.now += 1.1
                self.assertIn(wire.build_activate_notify(obj.actor, actor, 0), quick.story.poll())

            collect(40023, 132626, 253351, 10891)
            commit(35068)
            self.talk(35069, 1, 39)
            commit(35069)
            collect(40024, 130175, 240443, 10985)
            collect(40025, 132136, 240637, 10961)
            collect(40026, 133804, 242699, 11005)
            commit(35070)
            self.talk(35071, 3, 39)
            commit(35071)
            commit(35017)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 155)
            self.talk(35072, 0, 40)
            commit(35072)
            self.clock.now += 10
            self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
            commit(35090)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35073, 0))
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        self.assertEqual(flow.role['actor_id'], actor)
        self.assertEqual(len(self.audit['kills']), 37)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
        flow.session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state, store.state)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        print(json.dumps(dict(checkpoint='reconstructed', quest=35073, bits=0, kills=37,
            casts=self.audit['casts'], deaths=len(self.audit['deaths']), inputs=self.audit['inputs'],
            committed=self.audit['committed'], experience=store.state.actor_experience,
            hp=store.state.powers[0]), ensure_ascii=False), flush=True)

    def test_reconstructed35073_completes_music_parent35018_to35074(self):
        import actor_experience_state
        from story_yihua import MUSIC_FEEDBACK, MUSIC_PLATES, MUSIC_WINDOW

        event = self.prepare_checkpoint(35073, 0, 13556)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        self.assertEqual(store.state.actor_experience, dict(level=2, current=988, extra=0, extra_ratio=0))
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        flow.submit(35073, -1)
        flow.submit(35018, -1)
        self.see(2, 17800)
        started = self.clock()
        packets = []
        for _ in range(64):
            packets.extend(self.d.poll_replies())
            if event.phase == 'playing':
                break
            self.clock.now = max(self.clock.now + .01, event.next_line)
        self.assertEqual((event.phase, event.attempt, event.note), ('playing', 1, 0))
        self.assertAlmostEqual(event.ends_at - self.clock(), MUSIC_WINDOW)
        self.assertGreaterEqual(self.clock() - started, 54.984)
        for cue in (651896, 651974, 651907, 651910, 651913, 651916):
            self.assertIn(event.cue(cue), packets)
        plate = MUSIC_PLATES[0]
        self.position(plate['x'], plate['y'], 17800, 1)
        self.d.poll_replies()
        self.assertEqual((event.note, event.step), (0, 0))
        for note, plate in enumerate(MUSIC_PLATES):
            self.clock.now += .1
            self.position(plate['x'], plate['y'], 17800)
            self.assertIn(event.cue(MUSIC_FEEDBACK[note]), self.d.poll_replies())
            self.assertEqual(event.note, note + 1)
            self.assertEqual(event.step, int(note == 4))
            if note < 4:
                self.d.poll_replies()
                self.assertEqual(event.note, note + 1)
        self.assertLess(self.clock(), event.ends_at)
        self.assertEqual((event.phase, event.attempt), ('ending', 1))
        self.assertEqual(store.state.travel['instance']['phase'], 'active')
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
        self.see(2, 17800)
        self.see(8, 17800)
        ending_started = self.clock()
        ending = self.finish_dialogue(event, 651424)
        self.assertNotIn(event.cue(651907), ending)
        self.assertGreaterEqual(self.clock() - ending_started, 32.444)
        self.assertEqual((event.step, store.state.travel['instance']['phase']), (2, 'complete'))
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.assertIsNone(store.state.travel['instance'])
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        flow.submit(35073)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35018, 0))
        flow.submit(35073, -1)
        expected = copy.deepcopy(store.state)
        reward = story.REWARDS[35018]
        actor_experience_state.credit(expected, session.role, reward['experience'])
        tokens = len(story.reward_tokens(store.state.story_opening))
        flow.submit(35018)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35074, 0))
        self.assertEqual(store.state.wallets['bound_silver'], before.wallets['bound_silver'] + reward['silver'])
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + 1)
        self.assertEqual(sum(i.template_id == 6901003 for i in store.state.items),
                         sum(i.template_id == 6901003 for i in before.items) + 1)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertTrue(learned <= set(session.profile['skills']))
        delivered = copy.deepcopy(store.state)
        flow.submit(35018, -1)
        self.assertEqual(store.state, delivered)
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        self.assertEqual(flow.role['actor_id'], actor)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.travel.location['map_id'], 10031)
        self.assertTrue(learned <= set(flow.session.profile['skills']))
        self.assertEqual(flow.session.role['level'], delivered.actor_experience['level'])
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        print(json.dumps(dict(checkpoint='reconstructed', actor=actor, quest=35074, bits=0,
            committed=[35073, 35018], kills=0, casts=0, music_notes=event.note, attempts=event.attempt,
            experience=delivered.actor_experience, hp=delivered.powers[0],
            silver=delivered.wallets['bound_silver'], reward_equipment=6901003), ensure_ascii=False), flush=True)

    def test_reconstructed35074_completes_parent35019_to35076(self):
        import actor_experience_state
        import quest_protocol as q

        self.prepare_checkpoint(35074, 0, None)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = list(session.profile['skills'])
        self.assertEqual(before.actor_experience, dict(level=2, current=1063, extra=0, extra_ratio=0))
        self.assertEqual(before.wallets['bound_silver'], 1001800)
        self.assertIsNone(before.travel['instance'])
        self.assertIn(2101001, learned)
        self.assertNotIn('35019', before.story_opening['skill_grants'])
        self.assertEqual(story.SCHOOLS[9]['stages']['35019']['children'], [35074, 35075])
        for stage, index, slot, following in ((35074, 0, 42, 35075), (35075, 1, 43, 35019)):
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (stage, 0))
            pending = copy.deepcopy(store.state)
            flow.submit(stage, -1)
            flow.submit(35019, -1)
            self.assertEqual(store.state, pending)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(stage, index, slot)))
            self.assertEqual(store.state.story_opening['bits'], 1)
            talked = copy.deepcopy(store.state)
            self.talk(stage, index, slot)
            self.assertEqual(store.state, talked)
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, talked)
            flow.submit(stage)
            self.audit['committed'].append(stage)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            submitted = copy.deepcopy(store.state)
            flow.submit(stage, -1)
            self.assertEqual(store.state, submitted)
            self.assertEqual(store.state.wallets, before.wallets)
            self.assertEqual(store.state.actor_experience, before.actor_experience)
            self.assertEqual(store.state.items, before.items)
        reward = story.REWARDS[35019]
        self.assertEqual(reward, dict(silver=40, experience=75, exp_max_level=30, goods=[
            dict(career=None, kind='skill', id=2101001, count=0, bound=True),
            dict(career=None, kind='equip', id=6009023, count=1, bound=True)]))
        expected = copy.deepcopy(store.state)
        actor_experience_state.credit(expected, session.role, reward['experience'])
        tokens = len(story.reward_tokens(store.state.story_opening))
        flow.submit(35019)
        self.audit['committed'].append(35019)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35076, 0))
        wallets = dict(before.wallets, bound_silver=before.wallets['bound_silver'] + reward['silver'])
        self.assertEqual(store.state.wallets, wallets)
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(store.state.actor_experience['current'], 1138)
        self.assertEqual(store.state.powers, before.powers)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertEqual(sum(i.template_id == 6009023 for i in store.state.items),
                         sum(i.template_id == 6009023 for i in before.items) + 1)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + 1)
        self.assertEqual(store.state.story_opening['skill_grants']['35019'],
                         dict(career=9, level=2, skills=[2101001]))
        self.assertEqual(set(session.profile['skills']), set(learned))
        self.assertEqual(session.profile['skills'].count(2101001), 1)
        delivered = copy.deepcopy(store.state)
        for stage in (35074, 35075, 35019, 35076):
            flow.submit(stage, -1)
            self.assertEqual(store.state, delivered)
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        self.assertEqual(flow.role['actor_id'], actor)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.load(10031)
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.travel.location['map_id'], 10031)
        self.assertEqual(flow.session.role['level'], 2)
        self.assertEqual(set(flow.session.profile['skills']), set(learned))
        learned_wire = decode_learn_all(flow.session.active[0].learn_packet)[1]
        self.assertEqual(sum(entry.skill_id == 2101001 for entry in learned_wire), 1)
        flow.submit(35019, -1)
        flow.submit(35076, -1)
        self.assertEqual(flow.store.state, delivered)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((self.audit['casts'], self.audit['kills'], self.audit['deaths']), (0, [], []))
        print(json.dumps(dict(checkpoint='reconstructed', actor=actor, quest=35076, bits=0,
            committed=self.audit['committed'], kills=0, casts=0, deaths=0, inputs=self.audit['inputs'],
            experience=delivered.actor_experience, hp=delivered.powers[0],
            silver=delivered.wallets['bound_silver'], reward_equipment=6009023, reward_skill=2101001,
            archive_hashes=len(self.source_hashes), cold_store=True, cold_session=True), ensure_ascii=False), flush=True)

    def test_reconstructed35076_clears_jinghua_parent35020_to35021(self):
        import actor_experience_state
        import entity_protocol as wire
        import quest_protocol as q
        from npc_protocol import build_npc_function_response
        from story_jinghua import (AFTERMATH, AMBUSH, BOTTLE, BOTTLE_LINE, CALM, CASUAL, CLIFF,
            DIALOGUES, DONE, EMPTY, FIRST, FIRST_FIGHT, FLIGHT, LANDING, LETTER, NERVOUS,
            NERVOUS_FIGHT, PAVILION, PLAYFUL, QUESTIONS, REVEAL, SERIOUS, SERIOUS_FIGHT)

        event = self.prepare_checkpoint(35076, 0, 13557)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        self.assertEqual(event.spec.event, 18357)
        self.assertEqual(store.state.actor_experience, dict(level=2, current=1138, extra=0, extra_ratio=0))
        self.assertEqual(store.state.wallets['bound_silver'], 1001840)
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        received, started, enemies = [], {}, []
        original_poll = self.d.poll_replies
        original_dialogue = event.dialogue

        def poll():
            packets = original_poll()
            received.extend(packets)
            return packets

        def dialogue(lines):
            started[event.step] = self.clock()
            return original_dialogue(lines)

        self.enterContext(patch.object(self.d, 'poll_replies', side_effect=poll))
        self.enterContext(patch.object(event, 'dialogue', side_effect=dialogue))

        def position(x, y, z, layer=0):
            self.position(x, y, z, layer)
            for key, point in self.world._nearby():
                self.world.heights[key] = round(z / 2)
                self.world.height_details[key] = dict(wire_z=round(z / 2), physical_z=z, z_factor=2)
            self.world.poll_replies()

        def listen(step):
            self.assertIn(event.step, (step, step + 1))
            for _ in range(64):
                if event.step != step:
                    break
                position(*self.terrain.pos)
                self.d.poll_replies()
                if event.step == step:
                    self.clock.now = max(self.clock.now + .01, event.next_line)
            self.assertEqual(event.step, step + 1)
            self.assertGreaterEqual(self.clock() - started[step] + .000001,
                                    sum(seconds for seconds, _, _ in DIALOGUES[step]))
            for _, cue, slot in DIALOGUES[step]:
                self.assertIn(event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0), received)

        def ask(step, z):
            self.assertEqual(event.step, step)
            slot, root, leaf, _ = QUESTIONS[step]
            point = self.world.points[str(slot)]
            position(point['x'], point['y'], z)
            npc = self.meet(slot, z, [root])
            body = struct.pack('>QiI', npc, leaf, 0)
            self.assertIn(build_npc_function_response(npc, leaf, error=-1), flow.send(0x151a, body))
            self.d.poll_replies()
            self.clock.now = max(self.clock.now + .01, event.walk_started + event.walk.times['8'][-1] + .01)
            self.d.poll_replies()
            position(point['x'], point['y'], z)
            self.meet(slot, z, [root])
            self.assertIn(build_npc_function_response(npc, leaf, error=0), flow.send(0x151a, body))
            self.assertIn(build_npc_function_response(npc, leaf, error=-1), flow.send(0x151a, body))

        def clear(slots):
            self.d.poll_replies()
            self.terrain.complete()
            self.d.poll_replies()
            nodes = list(self.d.dungeon_units.values())
            self.assertEqual({node['row']['boss_id'] for node in nodes}, set(slots))
            for node in nodes:
                enemies.append(dict(slot=node['row']['boss_id'], template=node['row']['template_id'],
                                    hp_max=node['hp'][1]))
                for _ in range(160):
                    if not node['hp'][0]:
                        break
                    self.clock.now += 25
                    self.d.poll_replies()
                    self.cast_at(20007001, node)
                self.assertEqual(node['hp'][0], 0, (node['row'], self.audit))
                self.audit['kills'].append(dict(slot=node['row']['boss_id'], template=node['row']['template_id']))
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
            print(json.dumps(dict(checkpoint='reconstructed', phase=event.step,
                kills=len(self.audit['kills']), casts=self.audit['casts'], deaths=len(self.audit['deaths']),
                hp=store.state.powers[0]), ensure_ascii=False), flush=True)

        flow.submit(35076, -1)
        flow.submit(35020, -1)
        position(158496, 218908, 17366)
        listen(0)
        ask(FIRST, 17374)
        self.assertEqual(event.step, FIRST_FIGHT)
        clear((5,))
        self.assertEqual(event.step, BOTTLE)
        position(162304, 220269, 17341)
        self.d.poll_replies()
        self.assertIn(event.cue(651872), received)
        entity = event.entity
        raw = struct.pack('>iQQ', 1, entity.actor, actor)
        position(162505, 220269, 17341)
        self.assertIn(wire.build_activate_notify(entity.actor, actor, -1), flow.send(wire.ACTIVATE_REQ, raw))
        position(162304, 220269, 17341)
        self.assertIn(wire.build_collect_phase(900202, actor, entity.actor, 2, 1000),
                      flow.send(wire.ACTIVATE_REQ, raw))
        self.clock.now = event.finish_at - .01
        self.d.poll_replies()
        self.assertEqual(event.step, BOTTLE)
        self.clock.now += .02
        self.assertIn(wire.build_activate_notify(entity.actor, actor, 0), self.d.poll_replies())
        listen(BOTTLE_LINE)
        ask(CASUAL, 17317)
        ask(PLAYFUL, 17356)
        ask(SERIOUS, 17892)
        self.assertEqual(event.step, SERIOUS_FIGHT)
        clear((3,))
        listen(EMPTY)
        ask(NERVOUS, 18247)
        self.assertEqual(event.step, NERVOUS_FIGHT)
        clear((6,))
        listen(LETTER)
        ask(CALM, 19065)
        self.assertEqual(event.step, CLIFF)
        position(*LANDING)
        self.d.poll_replies()
        self.assertEqual(event.step, CLIFF)
        position(179633, 217583, 19228, 1)
        self.d.poll_replies()
        self.assertEqual(event.step, CLIFF)
        position(179633, 217583, 19228)
        self.d.poll_replies()
        self.assertEqual(event.step, FLIGHT)
        self.assertNotIn(0x14, map(op, self.d.poll_replies()))
        self.terrain.complete()
        path = next(packet for packet in self.d.poll_replies() if op(packet) == 0x14)
        self.assertEqual(struct.unpack_from('>ii', path, 35), LANDING[:2])
        self.assertNotIn(0x14, map(op, self.d.poll_replies()))
        position(LANDING[0], LANDING[1], LANDING[2] + 201)
        self.d.poll_replies()
        self.assertEqual(event.step, FLIGHT)
        position(*LANDING)
        self.d.poll_replies()
        self.assertEqual(event.step, PAVILION)
        position(197588, 213286, 24162)
        self.clock.now = max(self.clock.now + .01, event.walk_started + event.walk.times['8'][-1] + .01)
        self.d.poll_replies()
        self.assertEqual(event.step, REVEAL)
        self.d.poll_replies()
        self.clock.now = max(self.clock.now + .01, event.walk_started +
                             max(times[-1] for times in event.walk.times.values()) + .01)
        listen(REVEAL)
        self.assertEqual(event.step, AMBUSH)
        clear(range(11, 21))
        self.assertIn(event.step, (AFTERMATH, DONE))
        position(197588, 213286, 24162)
        listen(AFTERMATH)
        self.assertEqual(event.step, DONE)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(len(self.audit['kills']), 13)
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        self.assertEqual(store.state.items, before.items)
        flow.submit(35076, -1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        flow.submit(35076, -1)
        self.load(10031)
        self.assertIsNone(store.state.travel['instance'])
        flow.submit(35076)
        self.audit['committed'].append(35076)
        for stage, index, slot in ((35077, 1, 46), (35078, 2, 44)):
            flow.submit(stage, -1)
            flow.submit(35020, -1)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(stage, index, slot)))
            flow.submit(stage)
            self.audit['committed'].append(stage)
            flow.submit(stage, -1)
        self.assertEqual(story.REWARDS[35020], dict(silver=60, experience=100, exp_max_level=30, goods=[]))
        expected = copy.deepcopy(store.state)
        actor_experience_state.credit(expected, session.role, 100)
        tokens = len(story.reward_tokens(store.state.story_opening))
        powers = copy.deepcopy(store.state.powers)
        flow.submit(35020)
        self.audit['committed'].append(35020)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35021, 0))
        self.assertEqual(store.state.wallets, dict(before.wallets, bound_silver=1001900))
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(store.state.actor_experience['current'], 1238)
        self.assertEqual(store.state.powers, powers)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertEqual(store.state.items, before.items)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + 1)
        self.assertEqual(set(session.profile['skills']), learned)
        delivered = copy.deepcopy(store.state)
        for stage in (35076, 35077, 35078, 35020, 35021):
            flow.submit(stage, -1)
            self.assertEqual(store.state, delivered)
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.travel.location['map_id'], 10031)
        self.assertEqual(flow.session.role['level'], 2)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        print(json.dumps(dict(checkpoint='reconstructed', actor=actor, quest=35021, bits=0,
            committed=self.audit['committed'], kills=len(self.audit['kills']), casts=self.audit['casts'],
            deaths=len(self.audit['deaths']), inputs=self.audit['inputs'], enemies=enemies,
            experience=delivered.actor_experience, hp=delivered.powers[0], mp=delivered.powers[1],
            silver=delivered.wallets['bound_silver'], archive_hashes=len(self.source_hashes),
            cold_store=True, cold_session=True), ensure_ascii=False), flush=True)

    def test_reconstructed35021_completes_hengxia_farewell_to35079(self):
        import actor_experience_state
        import entity_protocol as wire
        import quest_protocol as q
        from npc_protocol import build_npc_function_response

        self.prepare_checkpoint(35021, 0, None)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        self.assertEqual(before.actor_experience, dict(level=2, current=1238, extra=0, extra_ratio=0))
        self.assertEqual(before.wallets['bound_silver'], 1001900)
        self.assertEqual(before.powers[0], (84, 479))
        self.assertEqual(before.powers[1], (520, 520))
        quick = session.calendar.force_quick
        flow.submit(35021, -1)
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        target = store.state.travel['pending']['target']
        self.assertEqual((target['map_id'], target['x'], target['y']), (10031, 156294, 332199))
        self.load(10031)
        npc = self.world.points['531']['actor']
        choice = struct.pack('>QiI', npc, 1012011301, 0)
        self.assertIn(build_npc_function_response(npc, 1012011301, error=-1), flow.send(0x151a, choice))

        def enter(step):
            npc = self.meet(531, 10801, [1012011300])
            packets = flow.send(0x151a, struct.pack('>QiI', npc, 1012011301, 0))
            self.assertIn(build_npc_function_response(npc, 1012011301, error=0), packets)
            target = store.state.travel['pending']['target']
            self.assertEqual((target['map_id'], target['x'], target['y']), (13558, 156294, 332199))
            packets = self.load(13558)
            event = self.d.school_event
            self.assertEqual((event.spec.event, event.step), (18358, step))
            self.assertEqual((event.boat.template, event.boat.instance), (10120018, 40003))
            self.assertIn(wire.build_enter(event.boat), packets)
            return event

        event = enter(0)
        speaker = self.see(11, 10068)
        self.position(160169, 340463, 10068, 1)
        self.d.poll_replies()
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.position(160169, 340463, 10269)
        self.d.poll_replies()
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.position(160169, 340463, 10068)
        for cue in (651431, 651454, 649407):
            self.assertIn(event.cue(cue, speaker), self.d.poll_replies())
        self.position(159368, 340463, 10068)
        self.clock.now += 13
        self.assertIn(event.cue(649464), self.d.poll_replies())
        self.assertEqual((event.step, event.next_line, event.lines), (0, 0, []))
        self.position(160169, 340463, 10068)
        song_started = self.clock()
        for cue in (651431, 651454, 649407):
            self.assertIn(event.cue(cue, speaker), self.d.poll_replies())
        self.clock.now = song_started + 11.99
        self.d.poll_replies()
        self.assertEqual(event.step, 0)
        self.clock.now = song_started + 12.01
        self.assertIn(event.cue(649464, speaker), self.d.poll_replies())
        self.d.poll_replies()
        self.assertEqual(event.step, 1)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, store.state)
        self.assertIn(0x3fd, map(op, flow.send(0x4e2f, struct.pack('>i', 0))))
        self.load(10031)
        event = enter(1)
        self.position(160079, 339723, 9980)
        self.d.poll_replies()
        lamp = event.entity
        self.assertEqual((lamp.template, lamp.instance), (10120009, 40002))
        activate = struct.pack('>iQQ', 1, lamp.actor, actor)
        self.position(160280, 339723, 9980)
        self.assertIn(wire.build_activate_notify(lamp.actor, actor, -1), flow.send(wire.ACTIVATE_REQ, activate))
        self.position(160079, 339723, 9980)
        self.assertIn(wire.build_collect_phase(900201, actor, lamp.actor, 2, 3000),
                      flow.send(wire.ACTIVATE_REQ, activate))
        self.clock.now = event.finish_at - .01
        self.assertNotIn(wire.build_activate_notify(lamp.actor, actor, 0), self.d.poll_replies())
        self.assertEqual(event.step, 1)
        self.clock.now += .02
        self.assertIn(wire.build_activate_notify(lamp.actor, actor, 0), self.d.poll_replies())
        self.assertEqual(event.step, 2)
        flow.submit(35021, -1)
        speaker = self.see(11, 10068)
        farewell_started = self.clock()
        for cue in (649471, 649439, 649443, 649446, 651424):
            self.clock.now = max(self.clock.now, event.next_line)
            self.assertIn(event.cue(cue, speaker), self.d.poll_replies())
        self.clock.now = event.next_line - .01
        self.d.poll_replies()
        self.assertEqual(event.step, 2)
        self.clock.now += .02
        self.assertIn(event.cue(649457, speaker), self.d.poll_replies())
        self.d.poll_replies()
        self.assertEqual(event.step, 3)
        self.assertGreaterEqual(self.clock() - farewell_started + .000001, 25.302)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        self.assertEqual(store.state.powers, before.powers)
        flow.submit(35021, -1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.assertIsNone(store.state.travel['instance'])
        reward = story.REWARDS[35021]
        self.assertEqual(reward, dict(silver=30, experience=75, exp_max_level=30, goods=[]))
        expected = copy.deepcopy(store.state)
        actor_experience_state.credit(expected, session.role, reward['experience'])
        tokens = len(story.reward_tokens(store.state.story_opening))
        self.assertIn(q.build_result(q.ACCEPT_RSP, 35079, 0), flow.submit(35021))
        self.audit['committed'].append(35021)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35079, 0))
        self.assertEqual(store.state.wallets, dict(before.wallets, bound_silver=1001930))
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(store.state.actor_experience['current'], 1313)
        self.assertEqual(store.state.powers, before.powers)
        self.assertEqual(store.state.items, before.items)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertEqual(set(session.profile['skills']), learned)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + 1)
        delivered = copy.deepcopy(store.state)
        for stage in (35021, 35079):
            flow.submit(stage, -1)
            self.assertEqual(store.state, delivered)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        self.assertIs(flow.session, session)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.load(10031)
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.travel.location['map_id'], 10031)
        self.assertEqual(flow.session.role['level'], 2)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        flow.submit(35021, -1)
        flow.submit(35079, -1)
        self.assertEqual(flow.store.state, delivered)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((self.audit['casts'], self.audit['kills'], self.audit['deaths']), (0, [], []))
        print(json.dumps(dict(checkpoint='reconstructed', actor=actor, quest=35079, bits=0,
            committed=self.audit['committed'], casts=0, kills=0, deaths=0, inputs=self.audit['inputs'],
            song_seconds=12, lamp_ms=3000, farewell_seconds=25.302,
            experience=delivered.actor_experience, hp=delivered.powers[0], mp=delivered.powers[1],
            silver=delivered.wallets['bound_silver'], archive_hashes=len(self.source_hashes),
            cold_store=True, cold_session=True), ensure_ascii=False), flush=True)

    def test_reconstructed35079_completes_chess_parent35022_to35083(self):
        import actor_experience_state
        import entity_protocol as wire
        import quest_protocol as q
        from math import ceil

        self.prepare_checkpoint(35079, 0, None)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        self.assertEqual(before.actor_experience, dict(level=2, current=1313, extra=0, extra_ratio=0))
        self.assertEqual(before.wallets['bound_silver'], 1001930)
        self.assertEqual(before.powers[0], (84, 479))
        self.assertEqual(before.powers[1], (520, 520))
        self.assertIsNone(before.travel['instance'])
        self.assertEqual(story.SCHOOLS[9]['stages']['35022']['children'], [35079, 35080, 35081, 35082])
        quick = session.calendar.force_quick
        gathering_clock = Clock()
        gathering_clock.now = quick.clock()
        self.enterContext(patch.object(quick, 'clock', gathering_clock))
        flow.submit(35079, -1)
        flow.submit(35022, -1)
        npc = self.meet(73, 12815)
        talk = struct.pack('>IQi', 35079, npc, 0)
        self.assertIn(q.EVENT_NOTIFY, map(op, flow.send(q.NPC_TALK_REQ, talk)))
        self.assertEqual(store.state.story_opening['bits'], 1)
        talked = copy.deepcopy(store.state)
        flow.send(q.NPC_TALK_REQ, talk)
        self.assertEqual(store.state, talked)
        flow.submit(35079)
        self.audit['committed'].append(35079)
        collections = []
        for stage, slot, template, x, y, z, following in (
                (35080, 40027, 10120010, 152571, 343626, 12822, 35081),
                (35081, 40028, 10120011, 152564, 343633, 12833, 35082),
                (35082, 40029, 10120012, 152577, 343632, 12815, 35022)):
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (stage, 0))
            flow.submit(stage, -1)
            flow.submit(35022, -1)
            self.position(x, y, z)
            quick.story.poll()
            gathering = quick.story.gathering
            self.assertEqual((gathering.quest, gathering.skill, gathering.duration_ms, gathering.refresh_seconds),
                             (stage, 900201, 10000, 500))
            piece, = gathering.points.values()
            self.assertEqual((piece.template, piece.instance, piece.x, piece.y, piece.z),
                             (template, slot, x, y, z))
            activate = struct.pack('>iQQ', 1, piece.actor, actor)
            for px, layer in ((x, 1), (x + 201, 0)):
                self.position(px, y, z, layer)
                quick.story.poll()
                self.assertIn(wire.build_activate_notify(piece.actor, actor, -1),
                              flow.send(wire.ACTIVATE_REQ, activate))
                self.assertIsNone(gathering.collecting)
                self.assertEqual(store.state.story_opening['bits'], 0)
            self.position(x, y, z)
            quick.story.poll()
            self.assertIn(wire.build_collect_phase(900201, actor, piece.actor, 2, 10000),
                          flow.send(wire.ACTIVATE_REQ, activate))
            collecting = gathering.collecting
            flow.send(wire.ACTIVATE_REQ, activate)
            self.assertEqual(gathering.collecting, collecting)
            gathering_clock.now = collecting[1] - .01
            self.assertNotIn(wire.build_activate_notify(piece.actor, actor, 0), quick.story.poll())
            self.assertEqual(store.state.story_opening['bits'], 0)
            gathering_clock.now += .02
            self.assertIn(wire.build_activate_notify(piece.actor, actor, 0), quick.story.poll())
            self.assertEqual(store.state.story_opening['bits'], 1)
            self.assertEqual(store.state.story_opening['picked'][str(slot)],
                             ceil((gathering_clock() + 500) * 1000))
            completed = copy.deepcopy(store.state)
            self.assertIn(wire.build_activate_notify(piece.actor, actor, -1),
                          flow.send(wire.ACTIVATE_REQ, activate))
            self.assertEqual(store.state, completed)
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, completed)
            flow.submit(stage)
            self.audit['committed'].append(stage)
            collections.append(dict(quest=stage, instance=slot, duration_ms=gathering.duration_ms))
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (following, 0))
            submitted = copy.deepcopy(store.state)
            flow.submit(stage, -1)
            self.assertEqual(store.state, submitted)
            self.assertEqual(store.state.wallets, before.wallets)
            self.assertEqual(store.state.actor_experience, before.actor_experience)
            self.assertEqual(store.state.powers, before.powers)
            self.assertEqual(store.state.items, before.items)
        reward = story.REWARDS[35022]
        self.assertEqual(reward, dict(silver=40, experience=60, exp_max_level=30, goods=[]))
        expected = copy.deepcopy(store.state)
        actor_experience_state.credit(expected, session.role, reward['experience'])
        tokens = len(story.reward_tokens(store.state.story_opening))
        flow.submit(35022)
        self.audit['committed'].append(35022)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35083, 0))
        self.assertEqual(store.state.wallets, dict(before.wallets, bound_silver=1001970))
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(store.state.actor_experience['current'], 1373)
        self.assertEqual(store.state.powers, before.powers)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertEqual(store.state.items, before.items)
        self.assertEqual(set(session.profile['skills']), learned)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + 1)
        delivered = copy.deepcopy(store.state)
        for stage in (35079, 35080, 35081, 35082, 35022, 35083):
            flow.submit(stage, -1)
            self.assertEqual(store.state, delivered)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.load(10031)
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.travel.location['map_id'], 10031)
        self.assertEqual(flow.session.role['level'], 2)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        for stage in (35022, 35083):
            flow.submit(stage, -1)
            self.assertEqual(flow.store.state, delivered)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((self.audit['casts'], self.audit['kills'], self.audit['deaths']), (0, [], []))
        print(json.dumps(dict(checkpoint='reconstructed', actor=actor, quest=35083, bits=0,
            committed=self.audit['committed'], casts=0, kills=0, deaths=0, inputs=self.audit['inputs'],
            collections=collections, experience=delivered.actor_experience,
            hp=delivered.powers[0], mp=delivered.powers[1], silver=delivered.wallets['bound_silver'],
            archive_hashes=len(self.source_hashes), cold_store=True, cold_session=True), ensure_ascii=False), flush=True)

    def test_reconstructed35083_clears_kunyu_and_hands_off_to5414(self):
        import actor_experience_state
        import quest_protocol as q
        from npc_protocol import build_npc_function_response
        from story_kunyu import CHALLENGE, DONE, DUEL, FOES, PURSUIT, RESCUE

        self.prepare_checkpoint(35083, 0, None)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        self.assertEqual(before.actor_experience, dict(level=2, current=1373, extra=0, extra_ratio=0))
        self.assertEqual((before.wallets['bound_silver'], before.powers[0], before.powers[1]),
                         (1001970, (84, 479), (520, 520)))
        quick = session.calendar.force_quick
        wait_clock = Clock()
        wait_clock.now = quick.clock()
        self.enterContext(patch.object(quick, 'clock', wait_clock))

        def commit(stage):
            flow.submit(stage)
            self.audit['committed'].append(stage)

        def talk(stage, index, slot, z):
            flow.submit(stage, -1)
            npc = self.meet(slot, z)
            self.assertIn(q.EVENT_NOTIFY, map(op, flow.send(q.NPC_TALK_REQ,
                struct.pack('>IQi', stage, npc, index))))
            commit(stage)

        def ground(x, y, z, layer=0):
            self.position(x, y, z, layer)
            for key, _ in self.world._nearby():
                self.world.heights[key] = round(z / 2)
                self.world.height_details[key] = dict(wire_z=round(z / 2), physical_z=z, z_factor=2)
            self.world.poll_replies()

        def tick():
            ground(*self.terrain.pos)
            return self.d.poll_replies()

        talk(35083, 0, 48, 10788)
        talk(35084, 1, 47, 10081)
        commit(35023)
        self.assertEqual(sum(i.template_id == 6015023 for i in store.state.items), 1)
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        self.load(10031)
        self.position(137450, 227886, 11305, 1)
        self.assertFalse(quick.story.poll())
        event = self.enter(13559)
        self.assertEqual(event.spec.event, 18359)
        started, received, enemies = {}, [], []
        original_dialogue = event.dialogue

        def dialogue(lines):
            started[event.step] = (self.clock(), sum(seconds for seconds, _ in lines))
            return original_dialogue(lines)

        self.enterContext(patch.object(event, 'dialogue', side_effect=dialogue))

        def listen(step, cue, slot=0):
            for _ in range(128):
                received.extend(tick())
                if event.step != step:
                    break
                self.clock.now = max(self.clock.now + 3, event.next_line)
            self.assertEqual(event.step, step + 1)
            self.assertIn(event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0), received)
            began, duration = started[step]
            self.assertGreaterEqual(self.clock() - began + .000001, duration)

        def clear(slots):
            tick()
            self.terrain.complete()
            tick()
            initial = {node['row']['boss_id']: node for node in self.d.dungeon_units.values()}
            self.assertEqual(set(initial), set(slots))
            for slot in slots:
                original = initial[slot]
                enemies.append(dict(slot=slot, template=original['row']['template_id'], hp_max=original['hp'][1]))
                for _ in range(160):
                    current = next((node for node in self.d.dungeon_units.values()
                                    if node['row']['boss_id'] == slot), original)
                    if current['hp'][0] <= 0:
                        break
                    self.clock.now += 25
                    tick()
                    self.cast_at(20007001, current)
                self.assertEqual(current['hp'][0], 0, (slot, self.audit))
                self.audit['kills'].append(dict(slot=slot, template=original['row']['template_id']))
            saved = copy.deepcopy(store.state)
            saved.items.sort(key=lambda item: item.position)
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, saved)
            print(json.dumps(dict(checkpoint='reconstructed', event=18359, bits=event.step,
                kills=len(self.audit['kills']), inputs=self.audit['inputs'], deaths=self.audit['deaths'],
                hp=store.state.powers[0]), ensure_ascii=False), flush=True)

        ground(137451, 227886, 11305)
        flow.submit(35024, -1)
        listen(0, 649651)
        clear(FOES)
        self.assertEqual(event.step, PURSUIT)
        ground(128131, 222065, 10431, 1)
        tick()
        self.clock.now += 60
        tick()
        self.assertEqual(event.step, PURSUIT)
        ground(128131, 222065, 10431)
        listen(PURSUIT, 650606)
        listen(CHALLENGE, 649869, 6)
        self.assertEqual(event.step, DUEL)
        clear((6,))
        self.assertEqual(enemies[-1], dict(slot=6, template=10120064, hp_max=350))
        self.assertEqual(event.step, RESCUE)
        ground(128131, 222065, 10431)
        tick()
        self.assertFalse(event.next_line)
        ground(126379, 221223, 10189)
        listen(RESCUE, 651332, 7)
        self.assertEqual(event.step, DONE)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertIn(0x3fd, map(op, tick()))
        flow.submit(35024, -1)
        self.load(10031)
        commit(35024)
        flow.submit(35085, -1)
        wait_clock.now = store.state.story_opening['since'] + 2.99
        self.assertNotIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        flow.submit(35085, -1)
        wait_clock.now += .02
        self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        commit(35085)
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        self.load(10031)
        talk(35086, 0, 50, 12004)
        talk(35091, 1, 29, 11886)
        commit(35025)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35026, 0))
        kunyu_powers = copy.deepcopy(store.state.powers)
        self.assertEqual(len(self.audit['kills']), 16)

        def use(npc, function, destination):
            packets = flow.send(0x151a, struct.pack('>QiI', npc, function, 0))
            self.assertIn(build_npc_function_response(npc, function, error=0), packets)
            self.assertIn(0x3fd, map(op, packets))
            target = store.state.travel['pending']['target']
            self.assertEqual((target['map_id'], target['x'], target['y']), destination)
            return packets

        flow.submit(35026, -1)
        npc = self.meet(50, 12004, [1012003800, 1012003801])
        use(npc, 1012003800, (13560, 99619, 297598))
        packets = self.load(13560)
        dream = self.d.school_event
        gender = session.profile['_role_gender']
        self.assertIn(dream.cue((466721, 466724, 466727)[gender]), packets)
        movie_at = dream.next_line
        self.clock.now = movie_at - .01
        self.assertFalse(self.d.poll_replies())
        self.clock.now = movie_at
        self.assertIn(dream.cue((466708, 466712, 466716)[gender]), self.d.poll_replies())
        self.assertAlmostEqual(dream.next_line - movie_at, 149)
        self.clock.now = dream.next_line - .01
        self.assertFalse(self.d.poll_replies())
        flow.submit(35026, -1)
        self.clock.now += .02
        self.assertIn(dream.cue(466636), self.d.poll_replies())
        self.clock.now = dream.next_line - .01
        self.assertFalse(self.d.poll_replies())
        self.clock.now += .02
        self.assertFalse(self.d.poll_replies())
        self.assertEqual(dream.step, 1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        flow.submit(35026, -1)
        self.load(10031)
        commit(35026)
        talk(35027, 0, 28, 38105)
        guide = self.meet(532, 32687, [1012012800])
        use(guide, 1012012800, (10031, 267666, 126746))
        self.load(10031)
        talk(35087, 0, 51, 10189)
        talk(35088, 1, 53, 10194)
        learned_packets = flow.submit(35028)
        self.assertIn(session.active[0].learn_packet, learned_packets)
        self.audit['committed'].append(35028)
        self.assertEqual(sum(i.template_id == 1000572 for i in store.state.items),
                         sum(i.template_id == 1000572 for i in before.items) + 1)
        learned.add(2110001)
        flow.submit(35029, -1)
        wind = self.meet(534, 10194, [1012000100])
        use(wind, 1012000101, (10010, 125917, 93269))
        self.load(10010)
        self.position(137680, 85739, 10082, 1)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        flow.submit(35029, -1)
        self.position(137680, 85739, 10082)
        self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        commit(35029)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (5414, 0))
        self.assertEqual(session.travel.location['map_id'], 10010)
        self.assertEqual(store.state.powers, kunyu_powers)
        expected = copy.deepcopy(before)
        for stage in (35023, 35024, 35025, 35026, 35027, 35028, 35029):
            reward = story.REWARDS[stage]
            expected.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(expected, dict(session.role, level=expected.actor_experience['level']),
                                          reward['experience'])
        self.assertEqual(store.state.wallets, expected.wallets)
        self.assertEqual(store.state.actor_experience, expected.actor_experience)
        self.assertEqual(store.state.actor_experience['current'], 1828)
        self.assertEqual(store.state.equipped, before.equipped)
        self.assertEqual(store.state.powers[1], before.powers[1])
        self.assertEqual(set(session.profile['skills']), learned)
        self.assertEqual(len(story.reward_tokens(store.state.story_opening)),
                         len(story.reward_tokens(before.story_opening)) + 7)
        delivered = copy.deepcopy(store.state)
        for stage in (*self.audit['committed'], 5414):
            flow.submit(stage, -1)
            self.assertEqual(store.state, delivered)
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.load(10010)
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(flow.session.role['level'], 2)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        self.assertEqual(flow.session.travel.location['map_id'], 10010)
        flow.submit(5414, -1)
        self.assertEqual(flow.store.state, delivered)
        for name, digest in self.source_hashes.items():
            self.assertEqual(hashlib.sha256((self.source / 'store' / name).read_bytes()).hexdigest(), digest)
        print(json.dumps(dict(checkpoint='reconstructed', quest=5414, bits=0, map=10010, event=18359,
            committed=self.audit['committed'], inputs=self.audit['inputs'], kills=len(self.audit['kills']),
            deaths=self.audit['deaths'], enemies=enemies, dialogues=started, experience=delivered.actor_experience,
            hp=delivered.powers[0], mp=delivered.powers[1], silver=delivered.wallets['bound_silver'],
            archive_hashes=len(self.source_hashes), cold_store=True, cold_session=True), ensure_ascii=False), flush=True)


class BenmaZheguSaveRecoveryTests(unittest.TestCase):
    def scene(self, cls, spec, bits, map_id, *, gender=0):
        from math import radians
        from static.test_story_branch_boundaries import LateMainlinePersistenceTests

        stage = story.SHARED_STAGES[str(spec.quest)]
        slots = [str(row['instance_id']) for row in stage['scene_npcs']['npcs']]

        def construct(dungeon, scene):
            dungeon.scene = f'benma-zhegu-save-{scene.quest}'
            dungeon.c.role = dict(career=1, level=2, model=bytes((0, 0, 0, gender)).hex())
            world = dungeon.c.npcs
            for row in stage['scene_npcs']['npcs']:
                slot = str(row['instance_id'])
                point = world.points[slot]
                point.update(copy.deepcopy(row), x=row['position']['x'], y=row['position']['y'],
                             heading=radians(row['direction']))
                world.heights[slot] = round(row['position']['z'] / 2)
                world.height_details[slot].update(physical_z=row['position']['z'],
                                                 wire_z=world.heights[slot])
            area = stage['briefing'] if map_id == 120008 else stage['areas']['300096']
            position = tuple(area[key] for key in ('x', 'y', 'z', 'layer'))
            dungeon._sample = lambda: (position, (*position[:2], round(position[2] / 2), position[3]))
            return cls(dungeon, scene)

        event, store, clock, world = LateMainlinePersistenceTests.scene(
            self, construct, spec, bits, map_id, slots=slots)
        state = copy.deepcopy(store.state)
        state.wallets['bound_silver'] = 1002340
        state.actor_experience = dict(level=2, current=1828, extra=0, extra_ratio=0)
        state.powers = {0: (84, 479), 1: (520, 520)}
        store._commit(state)
        return event, store, clock, world

    def finish_dialogue(self, event, store, clock, poll):
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            delivered = poll()
            self.assertGreater(event.next_line, 0)
            while event.lines:
                clock.now = event.next_line
                delivered.extend(poll())
            deadline = event.next_line
            clock.now = deadline - .000001
            poll()
            self.assertEqual(event.next_line, deadline)
            commit.assert_not_called()
        clock.now = deadline + .001
        return delivered

    def retry_finished(self, event, store, clock, world, poll, timers, cues):
        import native_purchase_store

        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        runtime = tuple(getattr(event, name) for name in timers)
        talking, now = world.talking, clock.now
        self.assertFalse(event.lines)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            for attempt in range(2):
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('benma-zhegu save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'benma-zhegu save failed'):
                        poll()
                write.assert_called_once()
                self.assertEqual(commit.call_count, attempt + 1)
                self.assertEqual(clock.now, now)
                self.assertEqual(tuple(getattr(event, name) for name in timers), runtime)
                self.assertFalse(event.lines)
                self.assertEqual(world.talking, talking)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
            with patch('native_purchase_store.legacy.atomic_replace',
                       wraps=native_purchase_store.legacy.atomic_replace) as write:
                retried = poll()
            write.assert_called_once()
            self.assertEqual(commit.call_count, 3)
        expected = copy.deepcopy(before)
        expected.story_opening['bits'] += 1
        if expected.story_opening['bits'] == event.spec.done:
            expected.travel['instance']['phase'] = 'complete'
        self.assertEqual(clock.now, now)
        self.assertEqual(store.state, expected)
        self.assertNotEqual(store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
        self.assertEqual(event.next_line, 0)
        self.assertFalse(event.lines)
        self.assertIsNone(world.talking)
        self.assertTrue(set(cues).isdisjoint(retried))
        for name, value in zip(timers, runtime):
            if name != 'next_line':
                self.assertEqual(getattr(event, name), value)

    def test_benma_three_gender_briefings_retry_atomic_save(self):
        from story_places import YANYUN_BENMA
        from story_yanyun_benma import BRIEFING, YanyunBenma

        for gender, (line, duration) in enumerate(((37485, 5), (37487, 4), (37537, 4))):
            with self.subTest(gender=gender):
                event, store, clock, world = self.scene(YanyunBenma, YANYUN_BENMA, BRIEFING,
                                                       120008, gender=gender)
                sample = event.d._sample()
                position = sample[0]
                event.d._sample = lambda: None
                self.assertNotIn(event.cue(12869), event.poll())
                self.assertEqual(event.next_line, 0)
                event.d._sample = lambda: ((*position[:3], position[3] + 1), sample[1])
                event.poll()
                self.assertEqual(event.next_line, 0)
                event.d._sample = lambda: ((position[0] + 100000, position[1] + 100000,
                                           *position[2:]), sample[1])
                event.poll()
                self.assertEqual(event.next_line, 0)
                event.d._sample = lambda: sample
                began = clock.now
                delivered = self.finish_dialogue(event, store, clock, event.poll)
                self.assertAlmostEqual(event.next_line - began, 1.5 + 6 + duration + 4)
                cues = [event.cue(code) for code in (12869, 37490, line, 13193)]
                for cue in cues:
                    self.assertEqual(delivered.count(cue), 1)
                self.retry_finished(event, store, clock, world, event.poll,
                                    ('next_line', 'finish_at'), cues)

    def test_benma_found_departure_retry_atomic_save(self):
        from story_places import YANYUN_BENMA
        from story_yanyun_benma import FOUND, YanyunBenma

        event, store, clock, world = self.scene(YanyunBenma, YANYUN_BENMA, FOUND, 120008)
        self.assertEqual(len(event.chests), 3)
        self.assertEqual(len(event.patrols), 14)
        self.assertIsNone(event.finish_at)
        began = clock.now
        delivered = self.finish_dialogue(event, store, clock, event.poll)
        self.assertAlmostEqual(event.next_line - began, 4)
        cues = [event.cue(code) for code in (13012, 13074, 37480)]
        for cue in cues:
            self.assertEqual(delivered.count(cue), 1)
        self.retry_finished(event, store, clock, world, event.poll,
                            ('next_line', 'finish_at'), cues)

    def test_benma_nonfinal_discovery_clears_timer_without_advancing(self):
        from story_places import YANYUN_BENMA
        from story_yanyun_benma import SEARCH, YanyunBenma

        for mask, previous, line in ((1, 0, 37529), (3, 1, 37530)):
            with self.subTest(mask=mask):
                event, store, clock, world = self.scene(YanyunBenma, YANYUN_BENMA,
                                                       SEARCH + mask, 120008)
                before, saved = copy.deepcopy(store.state), store.path.read_bytes()
                talking = world.talking
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    delivered = event.collection_finished(SEARCH + previous)
                    self.assertIn(event.cue(line), delivered)
                    deadline = event.next_line
                    self.assertAlmostEqual(deadline - clock.now, 3)
                    clock.now = deadline - .000001
                    event.poll()
                    self.assertEqual(event.next_line, deadline)
                    clock.now = deadline + .001
                    self.assertNotIn(event.cue(line), event.poll())
                    self.assertEqual(event.next_line, 0)
                    self.assertFalse(event.lines)
                    self.assertNotIn(event.cue(line), event.poll())
                    commit.assert_not_called()
                self.assertEqual(world.talking, talking)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)

    def test_zhegu_listen_retries_atomic_save_after_original_route_and_dialogue(self):
        from story_places import ZHEGU_RIDGE
        from story_zhegu_ridge import DIALOGUE, LISTEN, ZheguRidge

        event, store, clock, world = self.scene(ZheguRidge, ZHEGU_RIDGE, LISTEN, 10112)
        poll = lambda: event.poll(lambda: [])
        actor = world.points['498']['actor']
        world.visible.remove(actor)
        poll()
        self.assertIsNone(event.walk_started)
        world.visible.add(actor)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            delivered = poll()
            began = event.walk_started
            self.assertEqual(began, clock.now)
            route_end = began + event.walk.times['498'][-1]
            reached_while_talking = False
            while event.lines:
                deadline = event.next_line
                if clock.now < route_end < deadline:
                    clock.now = route_end + .000001
                    poll()
                    self.assertTrue(event.lines or event.next_line > clock.now)
                    commit.assert_not_called()
                    reached_while_talking = True
                clock.now = deadline
                delivered.extend(poll())
            self.assertTrue(reached_while_talking)
            self.assertAlmostEqual(event.next_line - began, sum(delay for delay, _, _ in DIALOGUE))
            self.assertGreater(event.next_line, route_end)
            deadline = event.next_line
            clock.now = deadline - .000001
            poll()
            self.assertEqual(event.next_line, deadline)
            commit.assert_not_called()
        route = event.walk.routes['498'][-1]
        self.assertEqual((world.points['498']['x'], world.points['498']['y'],
                          world.height_details['498']['physical_z']), tuple(route[:3]))
        clock.now = deadline + .001
        cues = [event.cue(code, world.points[str(slot)]['actor'] if slot else 0)
                for _, code, slot in DIALOGUE]
        for cue in cues:
            self.assertEqual(delivered.count(cue), 1)
        self.retry_finished(event, store, clock, world, poll,
                            ('next_line', 'walk_started'), cues)

    def test_zhegu_departure_retry_atomic_save(self):
        from story_places import ZHEGU_RIDGE
        from story_zhegu_ridge import DEPART, ZheguRidge

        event, store, clock, world = self.scene(ZheguRidge, ZHEGU_RIDGE, DEPART, 10112)
        poll = lambda: event.poll(lambda: [])
        began = clock.now
        delivered = self.finish_dialogue(event, store, clock, poll)
        self.assertAlmostEqual(event.next_line - began, 3)
        cue = event.cue(271)
        self.assertEqual(delivered.count(cue), 1)
        self.retry_finished(event, store, clock, world, poll, ('next_line', 'walk_started'), (cue,))



class YihuaOfflineReconstructedFreshTests(unittest.TestCase):
    """同一新角色连续实走既有离线实现；不证明10200原服务端成功图恢复。"""

    start = ContinuousYihuaReplay.start
    snapshot = ContinuousYihuaReplay.snapshot
    position = ContinuousYihuaReplay.position
    meet = ContinuousYihuaReplay.meet
    talk = ContinuousYihuaReplay.talk
    enter = ContinuousYihuaReplay.enter
    finish_dialogue = ContinuousYihuaReplay.finish_dialogue
    run_jiuhua = ContinuousYihuaReplay.run_jiuhua
    cast_at = YihuaYushanCheckpointTests.cast_at
    listen_yushan = YihuaYushanCheckpointTests.listen_yushan

    def setUp(self):
        ContinuousYihuaReplay.setUp(self)
        self.clock.now = float(int(time.time()))
        self.audit['inputs'] = {}
        self.completed = []
        self.public_targets, self.public_deaths = {}, set()
        self.public_counts = {20101023: 0, 20101024: 0}
        self.began = time.perf_counter()

    def bind_scene(self):
        ContinuousYihuaReplay.bind_scene(self)
        session = self.flow.session
        session.calendar.force_quick.clock = self.clock
        session.active[0].clock = session.active[0].entry_skills.clock = self.clock
        session.fashion_summons.clock = self.clock

    def load(self, mid):
        packets = self.flow.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.bind_scene()
        return packets

    def see(self, slot, z):
        point = self.world.points[str(slot)]
        z = point['position'].get('z', z)
        height = self.world.height_details.get(str(slot))
        if height:
            z = height['physical_z']
        return yihua.YihuaReconnectTests.see(self, slot, z)

    def ground(self, x, y, z, layer=0):
        self.position(x, y, z, layer)
        for key, point in self.world._nearby():
            height = point['position'].get('z', z)
            self.world.heights[key] = round(height / 2)
            self.world.height_details[key] = dict(wire_z=round(height / 2), physical_z=height, z_factor=2)
        self.world.poll_replies()

    def checkpoint(self, status):
        state = self.flow.store.state
        self.assertIs(self.flow.store, self.initial_store)
        self.assertIs(self.flow.session, self.initial_session)
        print(json.dumps(dict(source_kind='fresh_local_offline_reconstruction', status=status,
            quest=state.story_opening['quest'], bits=state.story_opening['bits'], map=self.world.map_id,
            kills=len(self.audit['kills']), inputs=self.audit['casts'], deaths=len(self.audit['deaths']),
            hp=state.powers[0], elapsed=round(time.perf_counter() - self.began, 3)),
            ensure_ascii=False), flush=True)

    def commit_stage(self, stage):
        self.flow.submit(stage)
        self.checkpoint('normal_submission')

    def clear_nodes(self, slots, spell=20007001):
        from native_dungeon_units import target

        self.d.poll_replies()
        self.terrain.complete()
        self.d.poll_replies()
        initial = {node['row']['boss_id']: node for node in self.d.dungeon_units.values()}
        self.assertEqual(set(initial), set(slots))
        for slot in slots:
            actor = initial[slot]['actor']
            for _ in range(200):
                if actor in self.d.context['dead']:
                    break
                self.clock.now += 25
                self.d.poll_replies()
                self.terrain.complete()
                node = target(self.d, actor)
                self.assertIsNotNone(node, (self.world.map_id, slot))
                self.cast_at(spell, node)
            self.assertIn(actor, self.d.context['dead'], (slot, self.audit))
            self.audit['kills'].append(dict(map=self.world.map_id, slot=slot,
                template=initial[slot]['row']['template_id']))
        self.checkpoint('natural_school_wave_complete')

    def clear_wave(self, event, count, spell=20007001):
        start = event.wave_at(event.step)
        self.d.poll_replies()
        self.terrain.complete()
        self.d.poll_replies()
        self.assertEqual(event.wave_ready, start)
        slots = [node['row']['boss_id'] for node in self.d.dungeon_units.values()]
        self.assertEqual(len(slots), count)
        self.clear_nodes(slots, spell)
        self.assertEqual(event.step, start + (1 << count) - 1)

    def battle(self):
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import target

        for group in self.d.jiuhua_wave.groups:
            point = group[0]['position']
            self.position(point['x'] - 40, point['y'], 1000, point['layer'])
            for _ in range(8):
                self.d.poll_replies()
                self.terrain.complete()
                self.d.poll_replies()
                if target(self.d, actor_id(self.d.instance, group[0]['boss_id'])) is not None:
                    break
                self.clock.now += 3.01
            for row in group:
                actor = actor_id(self.d.instance, row['boss_id'])
                for _ in range(200):
                    if actor in self.d.context['dead']:
                        break
                    node = target(self.d, actor)
                    self.assertIsNotNone(node, row)
                    self.terrain.complete()
                    self.clock.now += 1.5
                    self.cast_at(self.skill, node)
                self.assertIn(actor, self.d.context['dead'], (row, self.audit))
                self.audit['kills'].append(dict(map=self.world.map_id, slot=row['boss_id'],
                    template=row['template_id']))
            self.checkpoint('natural_jiuhua_wave_complete')

    def defeat_public(self, key):
        from static.world_mobs.test_world_mob_runtime import request

        flow = self.flow
        mobs, skills = flow.session.world_mobs, flow.session.active[0]
        template = story.STORY_MOBS[10001][int(key)][0]
        needed = {20101023: 2, 20101024: 8}

        def observe():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] in needed:
                    token = f"{mobs.scene}:{actor}:{mob['generation']}"
                    self.public_targets[token] = dict(map=mobs.map_id, point=mob['point_id'],
                        template=mob['template_id'], generation=mob['generation'], actor=actor)
            for token in set(mobs.state['deaths']) - self.public_deaths:
                row = self.public_targets[token]
                self.public_deaths.add(token)
                self.public_counts[row['template']] += 1
                self.audit['kills'].append(row)
            self.assertEqual(flow.store.state.story_opening['bits'],
                min(2, self.public_counts[20101023]) * 9 + min(8, self.public_counts[20101024]))

        mobs.poll_replies()
        self.terrain.complete()
        mobs.poll_replies()
        observe()
        candidates = [mob for actor, mob in mobs.state['mobs'].items()
                      if actor in mobs.visible and mob['alive'] and mob['template_id'] == template]
        self.assertTrue(candidates, (template, self.public_counts))
        selected = min(candidates, key=lambda mob: int(mob['point_id']))
        actor, generation = selected['actor'], selected['generation']
        token = f"{mobs.scene}:{actor}:{generation}"
        x, y, z, layer = selected['physical_position']
        self.position(x - 40, y, z, layer)
        mobs.poll_replies()
        observe()
        for _ in range(200):
            if token in self.public_deaths or self.public_counts[template] >= needed[template]:
                flow.session.world_experience.settle()
                return
            self.assertIn(actor, mobs.visible)
            self.assertTrue(mobs.state['mobs'][actor]['alive'])
            self.clock.now += 1.5
            self.serial += 1
            self.audit['casts'] += 1
            self.audit['inputs'][self.skill] = self.audit['inputs'].get(self.skill, 0) + 1
            flow.session.handle_request(0x172, request(self.skill, self.serial, actor,
                                                     actor=flow.role['actor_id']))
            self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
            observe()
            for _ in range(100):
                self.clock.now += .1
                flow.session.accepted_combat(skills.poll_replies())
                observe()
                mobs.poll_replies()
                observe()
                self.assertGreater(flow.store.state.powers[0][0], 0)
                if not skills.entry_skills.pending:
                    break
        self.fail(f'公开目标未自然击败：{selected}')

    def complete_music_and_reports(self):
        from story_yihua import MUSIC_FEEDBACK, MUSIC_PLATES

        event = self.enter(13556)
        self.see(2, 17800)
        for _ in range(64):
            self.d.poll_replies()
            if event.phase == 'playing':
                break
            self.clock.now = max(self.clock.now + .01, event.next_line)
        self.assertEqual((event.phase, event.attempt, event.note), ('playing', 1, 0))
        for note, plate in enumerate(MUSIC_PLATES):
            self.clock.now += .1
            self.position(plate['x'], plate['y'], 17800)
            self.assertIn(event.cue(MUSIC_FEEDBACK[note]), self.d.poll_replies())
        self.assertLess(self.clock(), event.ends_at)
        self.assertEqual((event.phase, event.note), ('ending', 5))
        self.see(2, 17800)
        self.see(8, 17800)
        self.finish_dialogue(event, 651424)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.flow.submit(35073)
        self.flow.submit(35018)
        for stage, index, slot in ((35074, 0, 42), (35075, 1, 43)):
            self.talk(stage, index, slot)
            self.flow.submit(stage)
        self.flow.submit(35019)
        self.checkpoint('music_and_parent35019_complete')

    def complete_hengxia(self):
        import entity_protocol as wire

        flow = self.flow
        self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
        self.load(10031)
        npc = self.meet(531, 10801, [1012011300])
        self.assertIn(0x3fd, map(op, flow.send(0x151a, struct.pack('>QiI', npc, 1012011301, 0))))
        self.load(13558)
        event = self.d.school_event
        self.see(11, 10068)
        self.position(160169, 340463, 10068)
        for _ in range(32):
            self.d.poll_replies()
            if event.step == 1:
                break
            self.clock.now = max(self.clock.now, event.next_line)
        self.assertEqual(event.step, 1)
        self.position(160079, 339723, 9980)
        self.d.poll_replies()
        lamp = event.entity
        self.assertIn(wire.build_collect_phase(900201, flow.role['actor_id'], lamp.actor, 2, 3000),
            flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, lamp.actor, flow.role['actor_id'])))
        self.clock.now = event.finish_at
        self.d.poll_replies()
        self.assertEqual(event.step, 2)
        speaker = self.see(11, 10068)
        began = self.clock()
        for cue in (649471, 649439, 649443, 649446, 651424, 649457):
            self.clock.now = max(self.clock.now, event.next_line)
            self.assertIn(event.cue(cue, speaker), self.d.poll_replies())
        self.d.poll_replies()
        self.assertEqual(event.step, 3)
        self.assertGreaterEqual(self.clock() - began + .000001, 25.302)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        flow.submit(35021)
        self.checkpoint('hengxia_parent35021_complete')

    def complete_chess(self):
        import entity_protocol as wire

        flow = self.flow
        quick = flow.session.calendar.force_quick
        self.talk(35079, 0, 73)
        flow.submit(35079)
        for stage, x, y, z in ((35080, 152571, 343626, 12822),
                                (35081, 152564, 343633, 12833),
                                (35082, 152577, 343632, 12815)):
            self.position(x, y, z)
            quick.story.poll()
            piece, = quick.story.gathering.points.values()
            self.assertEqual(quick.story.gathering.duration_ms, 10000)
            self.assertIn(wire.build_collect_phase(900201, flow.role['actor_id'], piece.actor, 2, 10000),
                flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, piece.actor, flow.role['actor_id'])))
            self.clock.now = quick.story.gathering.collecting[1]
            quick.story.poll()
            flow.submit(stage)
        flow.submit(35022)
        self.checkpoint('chess_parent35022_complete')

    def reach_yushan(self):
        import entity_protocol as wire
        from identity_fishing_waters import catalog
        from static.world_mobs.test_world_mob_runtime import request
        from static.test_story_school_taibai_zhenwu import SchoolTerrain
        from story_yushan import VANGUARD

        flow = self.flow
        self.bind_scene()
        self.assertEqual(flow.store.state.story_opening['quest'], 35001)
        self.talk(35001, 0, 12)
        self.commit_stage(35001)
        self.assertIn(0x3fd, map(op, flow.session.calendar.force_quick.story.poll()))
        self.load(10031)
        for stage, index, slot in ((35051, 0, 13), (35052, 1, 14), (35053, 2, 15)):
            self.talk(stage, index, slot)
            self.commit_stage(stage)
        self.commit_stage(35002)
        event = self.enter(13550)
        self.see(2, 22169)
        self.position(*event.route[0])
        self.d.poll_replies()
        self.clock.now = event.next_line
        for _ in range(16):
            self.d.poll_replies()
            if event.walk.arrived:
                break
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived)
        self.position(*event.route[-1])
        self.finish_dialogue(event, 649176)
        for step in (1, 2):
            self.assertEqual(event.step, step)
            self.d.poll_replies()
            self.position(*event.objects[step].position)
            flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, event.entity.actor, flow.role['actor_id']))
            self.clock.now += 3.01
            self.d.poll_replies()
        for _ in range(16):
            self.d.poll_replies()
            if event.walk.arrived:
                break
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertTrue(event.walk.arrived)
        self.meet(2, 22169)
        self.finish_dialogue(event, 649104)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35003)
        self.talk(35004, 0, 21)
        self.commit_stage(35004)
        with patch.object(flow, 'meet', side_effect=lambda slot, functions=(): self.meet(slot, 100, functions)):
            flow.play_yihua_painting_and_visitors()
        self.audit['committed'].extend((35005, 35056, 35057, 35058, 35055, 35006))
        self.clock.now = max(self.clock.now, self.d.clock.now)
        self.d.clock = self.clock
        self.bind_scene()
        self.checkpoint('offline_yihua_painting_and_visitors_completed')
        event = self.enter(13552)
        self.see(2, 31240)
        self.finish_dialogue(event, 649257)
        self.see(3, 31258)
        self.finish_dialogue(event, 649423)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35059)
        actor = self.meet(210, 100, (1012002500,))
        flow.send(0x151a, struct.pack('>QiI', actor, 1012002503, 0))
        self.commit_stage(35060)
        self.commit_stage(35007)
        for stage, slot in ((35008, 30), (35009, 25)):
            self.talk(stage, 0, slot)
            self.commit_stage(stage)
        area, = catalog().regions(10031, 80020)
        self.position(area['x'], area['y'], area['z'])
        self.serial += 1
        flow.session.handle_request(0x172, request(2104001, self.serial, 0, actor=flow.role['actor_id']))
        self.assertTrue(flow.session.active[0].entry_skills.last_result['accepted'])
        flow.session.calendar.force_quick.story.poll()
        self.clock.now += 5.01
        flow.session.calendar.force_quick.story.poll()
        self.commit_stage(35010)
        self.talk(35011, 0, 68)
        self.commit_stage(35011)
        event = self.enter(13553)
        self.see(2, 100)
        self.meet(3, 100)
        self.finish_dialogue(event, 649548)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35061)
        quick = flow.session.calendar.force_quick
        target = story.SCHOOL_TARGETS[35062][0]
        _, x, y, z = target['points'][0]
        self.position(x, y, z)
        with patch.object(quick, 'clock', self.clock):
            quick.story.poll()
            gathering = quick.story.gathering
            for index in (0, 0, 0, 1, 1, 1):
                obj = next(obj for obj in gathering.points.values()
                           if gathering.objectives[obj.actor] == index
                           and str(obj.instance) not in flow.store.state.story_opening.get('picked', {}))
                self.position(obj.x, obj.y, obj.z, obj.layer)
                quick.story.poll()
                flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, flow.role['actor_id']))
                self.clock.now += 1.01
                quick.story.poll()
        self.commit_stage(35062)
        self.talk(35063, 3, 34)
        self.commit_stage(35063)
        self.commit_stage(35012)
        event = self.enter(13554)
        self.see(2, 100)
        self.see(3, 100)
        self.finish_dialogue(event, (649889, 649892, 649895)[flow.session.profile['_role_gender']])
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        self.commit_stage(35013)
        for stage, slot in ((35064, 542), (35098, 544), (35099, 545)):
            actor = self.see(slot, 100)
            pill, = (i for i in flow.store.state.items if i.template_id == 10120002)
            flow.send(0x3e80, struct.pack('>BBHBQHHHi', 3, 2, pill.position, 1, actor, 1, 0, 0, 712))
            self.commit_stage(stage)
        for stage in (35065, 35014, 35066, 35067, 35015):
            for target in story.SCHOOL_TARGETS[stage]:
                self.talk(stage, target['index'], target['instance'])
            self.commit_stage(stage)
        self.assertEqual(flow.store.state.story_opening['quest'], 35016)
        event = self.enter(13555)
        self.position(146200, 246000, 10900)
        self.world.poll_replies()
        self.terrain.complete()
        self.world.poll_replies()
        self.assertIn(self.world.points['27']['actor'], self.world.visible)
        for _ in range(32):
            self.d.poll_replies()
            if event.step != 0:
                break
            self.clock.now = max(self.clock.now + .1, event.next_line)
        self.assertEqual(event.step, VANGUARD)
        self.d.poll_replies()
        self.terrain.complete()
        self.d.poll_replies()
        self.assertEqual(event.wave_ready, VANGUARD)
        self.assertEqual(len(self.d.dungeon_units), 15)
        self.assertTrue(all(n['hp'][0] > 0 for n in self.d.dungeon_units.values()))

    def complete_yushan_and_jade(self):
        import entity_protocol as wire
        import quest_protocol as q
        from story_yushan import (AID, AQI, CHASE, CONFRONTATION, DEPTHS, DONE, ENDING,
            ESCAPE, FLAG_BEARERS, LESSON, PATH, PIRATES, THANKS, VANGUARD, XP)

        event = self.d.school_event
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        flow.submit(35016, -1)
        self.assertEqual(event.step, VANGUARD)
        self.clear_wave(event, 15)
        self.assertEqual(event.step, PATH)
        self.position(136698, 244140, 10893, 1)
        self.d.poll_replies()
        self.assertEqual(event.step, PATH)
        self.position(136698, 244140, 10893)
        self.d.poll_replies()
        self.assertEqual(event.step, AID)
        self.listen_yushan(event, AID)
        self.assertEqual(event.step, FLAG_BEARERS)
        self.clear_wave(event, 10)
        self.assertEqual(event.step, THANKS)
        self.listen_yushan(event, THANKS)
        self.assertEqual(event.step, DEPTHS)
        self.position(133414, 243244, 10900)
        self.d.poll_replies()
        self.assertEqual(event.step, CONFRONTATION)
        self.listen_yushan(event, CONFRONTATION)
        self.assertEqual(event.step, AQI)
        self.clear_wave(event, 1)
        self.assertEqual(event.step, ESCAPE)
        self.listen_yushan(event, ESCAPE)
        self.assertEqual(event.step, CHASE)
        self.position(134471, 253254, 10900)
        self.d.poll_replies()
        self.clock.now = event.chase_started + event.tracks.times['27'][-1] + .01
        self.d.poll_replies()
        self.assertEqual(event.step, LESSON)
        self.assertIn(flow.session.active[0].learn_packet, self.listen_yushan(event, LESSON))
        self.assertEqual(event.step, PIRATES)
        self.clear_wave(event, 11, XP)
        self.assertEqual(event.step, ENDING)
        self.listen_yushan(event, ENDING)
        self.assertEqual(event.step, DONE)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        self.load(10031)
        silver = store.state.wallets['bound_silver']

        def commit(stage):
            previous = store.state.wallets['bound_silver']
            tokens = len(story.reward_tokens(store.state.story_opening))
            flow.submit(stage)
            self.audit['committed'].append(stage)
            reward = story.REWARDS.get(stage, {})
            self.assertEqual(store.state.wallets['bound_silver'], previous + reward.get('silver', 0))
            self.assertEqual(len(story.reward_tokens(store.state.story_opening)), tokens + int(stage in story.PAID))
            flow.submit(stage, -1)

        commit(35016)
        quick = session.calendar.force_quick
        with patch.object(quick, 'clock', self.clock):
            def collect(slot, x, y, z):
                self.position(x, y, z)
                quick.story.poll()
                obj = next(obj for obj in quick.story.gathering.points.values() if obj.instance == slot)
                self.assertIn(wire.build_collect_phase(900202, actor, obj.actor, 2, 1000),
                    flow.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, actor)))
                self.clock.now += 1.1
                self.assertIn(wire.build_activate_notify(obj.actor, actor, 0), quick.story.poll())

            collect(40023, 132626, 253351, 10891)
            commit(35068)
            self.talk(35069, 1, 39)
            commit(35069)
            collect(40024, 130175, 240443, 10985)
            collect(40025, 132136, 240637, 10961)
            collect(40026, 133804, 242699, 11005)
            commit(35070)
            self.talk(35071, 3, 39)
            commit(35071)
            commit(35017)
            self.assertEqual(store.state.wallets['bound_silver'], silver + 155)
            self.talk(35072, 0, 40)
            commit(35072)
            self.clock.now += 10
            self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
            commit(35090)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35073, 0))

    def complete_jinghua(self):
        import actor_experience_state
        import entity_protocol as wire
        import quest_protocol as q
        from npc_protocol import build_npc_function_response
        from story_jinghua import (AFTERMATH, AMBUSH, BOTTLE, BOTTLE_LINE, CALM, CASUAL, CLIFF,
            DIALOGUES, DONE, EMPTY, FIRST, FIRST_FIGHT, FLIGHT, LANDING, LETTER, NERVOUS,
            NERVOUS_FIGHT, PAVILION, PLAYFUL, QUESTIONS, REVEAL, SERIOUS, SERIOUS_FIGHT)

        event = self.enter(13557)
        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        received, started, enemies = [], {}, []
        original_poll = self.d.poll_replies
        original_dialogue = event.dialogue

        def poll():
            packets = original_poll()
            received.extend(packets)
            return packets

        def dialogue(lines):
            started[event.step] = self.clock()
            return original_dialogue(lines)

        self.enterContext(patch.object(self.d, 'poll_replies', side_effect=poll))
        self.enterContext(patch.object(event, 'dialogue', side_effect=dialogue))

        position = self.ground

        def listen(step):
            self.assertIn(event.step, (step, step + 1))
            for _ in range(64):
                if event.step != step:
                    break
                position(*self.terrain.pos)
                self.d.poll_replies()
                if event.step == step:
                    self.clock.now = max(self.clock.now + .01, event.next_line)
            self.assertEqual(event.step, step + 1)
            self.assertGreaterEqual(self.clock() - started[step] + .000001,
                                    sum(seconds for seconds, _, _ in DIALOGUES[step]))
            for _, cue, slot in DIALOGUES[step]:
                self.assertIn(event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0), received)

        def ask(step, z):
            self.assertEqual(event.step, step)
            slot, root, leaf, _ = QUESTIONS[step]
            point = self.world.points[str(slot)]
            position(point['x'], point['y'], z)
            npc = self.meet(slot, z, [root])
            body = struct.pack('>QiI', npc, leaf, 0)
            self.assertIn(build_npc_function_response(npc, leaf, error=-1), flow.send(0x151a, body))
            self.d.poll_replies()
            self.clock.now = max(self.clock.now + .01, event.walk_started + event.walk.times['8'][-1] + .01)
            self.d.poll_replies()
            position(point['x'], point['y'], z)
            self.meet(slot, z, [root])
            self.assertIn(build_npc_function_response(npc, leaf, error=0), flow.send(0x151a, body))
            self.assertIn(build_npc_function_response(npc, leaf, error=-1), flow.send(0x151a, body))

        def clear(slots):
            self.clear_nodes(slots)

        flow.submit(35076, -1)
        flow.submit(35020, -1)
        position(158496, 218908, 17366)
        listen(0)
        ask(FIRST, 17374)
        self.assertEqual(event.step, FIRST_FIGHT)
        clear((5,))
        self.assertEqual(event.step, BOTTLE)
        position(162304, 220269, 17341)
        self.d.poll_replies()
        self.assertIn(event.cue(651872), received)
        entity = event.entity
        raw = struct.pack('>iQQ', 1, entity.actor, actor)
        position(162505, 220269, 17341)
        self.assertIn(wire.build_activate_notify(entity.actor, actor, -1), flow.send(wire.ACTIVATE_REQ, raw))
        position(162304, 220269, 17341)
        self.assertIn(wire.build_collect_phase(900202, actor, entity.actor, 2, 1000),
                      flow.send(wire.ACTIVATE_REQ, raw))
        self.clock.now = event.finish_at - .01
        self.d.poll_replies()
        self.assertEqual(event.step, BOTTLE)
        self.clock.now += .02
        self.assertIn(wire.build_activate_notify(entity.actor, actor, 0), self.d.poll_replies())
        listen(BOTTLE_LINE)
        ask(CASUAL, 17317)
        ask(PLAYFUL, 17356)
        ask(SERIOUS, 17892)
        self.assertEqual(event.step, SERIOUS_FIGHT)
        clear((3,))
        listen(EMPTY)
        ask(NERVOUS, 18247)
        self.assertEqual(event.step, NERVOUS_FIGHT)
        clear((6,))
        listen(LETTER)
        ask(CALM, 19065)
        self.assertEqual(event.step, CLIFF)
        position(*LANDING)
        self.d.poll_replies()
        self.assertEqual(event.step, CLIFF)
        position(179633, 217583, 19228, 1)
        self.d.poll_replies()
        self.assertEqual(event.step, CLIFF)
        position(179633, 217583, 19228)
        self.d.poll_replies()
        self.assertEqual(event.step, FLIGHT)
        self.assertNotIn(0x14, map(op, self.d.poll_replies()))
        self.terrain.complete()
        path = next(packet for packet in self.d.poll_replies() if op(packet) == 0x14)
        self.assertEqual(struct.unpack_from('>ii', path, 35), LANDING[:2])
        self.assertNotIn(0x14, map(op, self.d.poll_replies()))
        position(LANDING[0], LANDING[1], LANDING[2] + 201)
        self.d.poll_replies()
        self.assertEqual(event.step, FLIGHT)
        position(*LANDING)
        self.d.poll_replies()
        self.assertEqual(event.step, PAVILION)
        position(197588, 213286, 24162)
        self.clock.now = max(self.clock.now + .01, event.walk_started + event.walk.times['8'][-1] + .01)
        self.d.poll_replies()
        self.assertEqual(event.step, REVEAL)
        self.d.poll_replies()
        self.clock.now = max(self.clock.now + .01, event.walk_started +
                             max(times[-1] for times in event.walk.times.values()) + .01)
        listen(REVEAL)
        self.assertEqual(event.step, AMBUSH)
        clear(range(11, 21))
        self.assertIn(event.step, (AFTERMATH, DONE))
        position(197588, 213286, 24162)
        listen(AFTERMATH)
        self.assertEqual(event.step, DONE)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(store.state.wallets, before.wallets)
        self.assertEqual(store.state.actor_experience, before.actor_experience)
        self.assertEqual(store.state.items, before.items)
        flow.submit(35076, -1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        flow.submit(35076, -1)
        self.load(10031)
        self.assertIsNone(store.state.travel['instance'])
        flow.submit(35076)
        self.audit['committed'].append(35076)
        for stage, index, slot in ((35077, 1, 46), (35078, 2, 44)):
            flow.submit(stage, -1)
            flow.submit(35020, -1)
            self.assertIn(q.EVENT_NOTIFY, map(op, self.talk(stage, index, slot)))
            flow.submit(stage)
            self.audit['committed'].append(stage)
            flow.submit(stage, -1)
        self.assertEqual(story.REWARDS[35020], dict(silver=60, experience=100, exp_max_level=30, goods=[]))
        expected = copy.deepcopy(store.state)
        actor_experience_state.credit(expected, session.role, 100)
        tokens = len(story.reward_tokens(store.state.story_opening))
        powers = copy.deepcopy(store.state.powers)
        flow.submit(35020)
        self.audit['committed'].append(35020)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35021, 0))

    def complete_departure(self):
        import actor_experience_state
        import quest_protocol as q
        from npc_protocol import build_npc_function_response
        from story_kunyu import CHALLENGE, DONE, DUEL, FOES, PURSUIT, RESCUE

        flow = self.flow
        session, store, actor = flow.session, flow.store, flow.role['actor_id']
        before = copy.deepcopy(store.state)
        learned = set(session.profile['skills'])
        quick = session.calendar.force_quick
        wait_clock = self.clock
        def commit(stage):
            flow.submit(stage)
            self.audit['committed'].append(stage)

        def talk(stage, index, slot, z):
            flow.submit(stage, -1)
            npc = self.meet(slot, z)
            self.assertIn(q.EVENT_NOTIFY, map(op, flow.send(q.NPC_TALK_REQ,
                struct.pack('>IQi', stage, npc, index))))
            commit(stage)

        ground = self.ground

        def tick():
            ground(*self.terrain.pos)
            return self.d.poll_replies()

        talk(35083, 0, 48, 10788)
        talk(35084, 1, 47, 10081)
        commit(35023)
        self.assertEqual(sum(i.template_id == 6015023 for i in store.state.items), 1)
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        self.load(10031)
        self.position(137450, 227886, 11305, 1)
        self.assertFalse(quick.story.poll())
        event = self.enter(13559)
        self.assertEqual(event.spec.event, 18359)
        started, received, enemies = {}, [], []
        original_dialogue = event.dialogue

        def dialogue(lines):
            started[event.step] = (self.clock(), sum(seconds for seconds, _ in lines))
            return original_dialogue(lines)

        self.enterContext(patch.object(event, 'dialogue', side_effect=dialogue))

        def listen(step, cue, slot=0):
            for _ in range(128):
                received.extend(tick())
                if event.step != step:
                    break
                self.clock.now = max(self.clock.now + 3, event.next_line)
            self.assertEqual(event.step, step + 1)
            self.assertIn(event.cue(cue, self.world.points[str(slot)]['actor'] if slot else 0), received)
            began, duration = started[step]
            self.assertGreaterEqual(self.clock() - began + .000001, duration)

        def clear(slots):
            tick()
            self.terrain.complete()
            tick()
            enemies.extend(dict(slot=node['row']['boss_id'], template=node['row']['template_id'],
                hp_max=node['hp'][1]) for node in self.d.dungeon_units.values())
            self.clear_nodes(slots)

        ground(137451, 227886, 11305)
        flow.submit(35024, -1)
        listen(0, 649651)
        clear(FOES)
        self.assertEqual(event.step, PURSUIT)
        ground(128131, 222065, 10431, 1)
        tick()
        self.clock.now += 60
        tick()
        self.assertEqual(event.step, PURSUIT)
        ground(128131, 222065, 10431)
        listen(PURSUIT, 650606)
        listen(CHALLENGE, 649869, 6)
        self.assertEqual(event.step, DUEL)
        clear((6,))
        self.assertEqual(enemies[-1], dict(slot=6, template=10120064, hp_max=350))
        self.assertEqual(event.step, RESCUE)
        ground(128131, 222065, 10431)
        tick()
        self.assertFalse(event.next_line)
        ground(126379, 221223, 10189)
        listen(RESCUE, 651332, 7)
        self.assertEqual(event.step, DONE)
        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertIn(0x3fd, map(op, tick()))
        flow.submit(35024, -1)
        self.load(10031)
        commit(35024)
        flow.submit(35085, -1)
        wait_clock.now = max(wait_clock.now, store.state.story_opening['since'] + 2.99)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        flow.submit(35085, -1)
        wait_clock.now += .02
        self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        commit(35085)
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        self.load(10031)
        talk(35086, 0, 50, 12004)
        talk(35091, 1, 29, 11886)
        commit(35025)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (35026, 0))
        kunyu_powers = copy.deepcopy(store.state.powers)

        def use(npc, function, destination):
            packets = flow.send(0x151a, struct.pack('>QiI', npc, function, 0))
            self.assertIn(build_npc_function_response(npc, function, error=0), packets)
            self.assertIn(0x3fd, map(op, packets))
            target = store.state.travel['pending']['target']
            self.assertEqual((target['map_id'], target['x'], target['y']), destination)
            return packets

        flow.submit(35026, -1)
        npc = self.meet(50, 12004, [1012003800, 1012003801])
        use(npc, 1012003800, (13560, 99619, 297598))
        packets = self.load(13560)
        dream = self.d.school_event
        gender = session.profile['_role_gender']
        self.assertIn(dream.cue((466721, 466724, 466727)[gender]), packets)
        movie_at = dream.next_line
        self.clock.now = movie_at - .01
        self.assertFalse(self.d.poll_replies())
        self.clock.now = movie_at
        self.assertIn(dream.cue((466708, 466712, 466716)[gender]), self.d.poll_replies())
        self.assertAlmostEqual(dream.next_line - movie_at, 149)
        self.clock.now = dream.next_line - .01
        self.assertFalse(self.d.poll_replies())
        flow.submit(35026, -1)
        self.clock.now += .02
        self.assertIn(dream.cue(466636), self.d.poll_replies())
        self.clock.now = dream.next_line - .01
        self.assertFalse(self.d.poll_replies())
        self.clock.now += .02
        self.assertFalse(self.d.poll_replies())
        self.assertEqual(dream.step, 1)
        self.assertIn(0x3fd, map(op, self.d.poll_replies()))
        flow.submit(35026, -1)
        self.load(10031)
        commit(35026)
        talk(35027, 0, 28, 38105)
        guide = self.meet(532, 32687, [1012012800])
        use(guide, 1012012800, (10031, 267666, 126746))
        self.load(10031)
        talk(35087, 0, 51, 10189)
        talk(35088, 1, 53, 10194)
        learned_packets = flow.submit(35028)
        self.assertIn(session.active[0].learn_packet, learned_packets)
        self.audit['committed'].append(35028)
        self.assertEqual(sum(i.template_id == 1000572 for i in store.state.items),
                         sum(i.template_id == 1000572 for i in before.items) + 1)
        learned.add(2110001)
        flow.submit(35029, -1)
        wind = self.meet(534, 10194, [1012000100])
        use(wind, 1012000101, (10010, 125917, 93269))
        self.load(10010)
        self.position(137680, 85739, 10082, 1)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        flow.submit(35029, -1)
        self.position(137680, 85739, 10082)
        self.assertIn(q.EVENT_NOTIFY, map(op, quick.story.poll()))
        commit(35029)

    def test_fresh_character_local_offline_reconstruction_continuous_to_public5414(self):
        from collections import Counter
        import actor_experience_state
        from native_items import NormalItem
        from static.test_story_school_taibai_zhenwu import SchoolTerrain
        from intro_protocol import build_generic_event

        baseline = {row['actor_id'] for row in self.flow.session.roles.roles}
        original_create = self.flow.fixture.create

        def create(career):
            original_create(career)
            created = [row for row in self.flow.session.roles.roles if row['actor_id'] not in baseline]
            self.assertEqual(len(created), 1)
            return created[0]

        with patch.object(self.flow.fixture, 'create', side_effect=create):
            self.start(False)
        flow = self.flow
        self.initial_session, self.initial_store = session, store = flow.session, flow.store
        actor = flow.role['actor_id']
        self.assertNotIn(actor, baseline)
        self.assertEqual({row['actor_id'] for row in session.roles.roles}, baseline | {actor})
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (31, 0))
        initial = copy.deepcopy(store.state)
        self.assertFalse(initial.story_opening['receipt'])
        self.assertFalse(initial.gm_history)
        self.terrain = SchoolTerrain()
        self.bind_scene()
        submit = flow.submit
        requests = []
        handle_request = session.handle_request

        def request(mid, body):
            packets = handle_request(mid, body)
            if mid == 0x172:
                result = session.active[0].entry_skills.last_result
                requests.append(dict(spell=struct.unpack_from('>I', body, 28)[0],
                                     accepted=result['accepted'], reason=result.get('reason')))
            return packets

        def inventory(state):
            return Counter((item.template_id, item.flags) for item in state.items
                           for _ in range(item.count if isinstance(item, NormalItem) else 1))

        def verified_submit(stage, expected=0):
            before = copy.deepcopy(store.state)
            role = copy.deepcopy(session.role)
            packets = submit(stage, expected)
            self.assertIs(flow.store, store)
            self.assertIs(flow.session, session)
            if expected:
                self.assertEqual(store.state, before)
                return packets
            self.completed.append(stage)
            reward = story.REWARDS.get(stage)
            if reward:
                expected_state = copy.deepcopy(before)
                expected_state.wallets['bound_silver'] += reward['silver']
                actor_experience_state.credit(expected_state, role, reward['experience'])
                self.assertEqual(store.state.wallets, expected_state.wallets)
                self.assertEqual(store.state.actor_experience, expected_state.actor_experience)
                goods = inventory(before)
                for good in reward['goods']:
                    if good['career'] in (None, 9) and good['kind'] != 'skill':
                        goods[(good['id'], int(good['bound']))] += good['count']
                self.assertEqual(inventory(store.state), goods)
                self.assertEqual(len(story.reward_tokens(store.state.story_opening)),
                                 len(story.reward_tokens(before.story_opening)) + int(stage in story.PAID))
            self.assertEqual(store.state.equipped, initial.equipped)
            delivered = copy.deepcopy(store.state)
            submit(stage, -1)
            self.assertEqual(store.state, delivered)
            delivered.items.sort(key=lambda item: item.position)
            self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
            return packets

        with patch.object(flow, 'submit', side_effect=verified_submit), \
                patch.object(session, 'handle_request', side_effect=request):
            for stage, targets in ((31, ((0, 927),)), (32, ((1, 136), (2, 143))), (1, ())):
                for index, slot in targets:
                    self.talk(stage, index, slot)
                flow.submit(stage)
            guide = self.meet(117, 100)
            self.assertIn(0x3fd, map(op, flow.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
            self.load(10042)
            original_poll = self.d.poll_replies
            returns = []

            def poll():
                packets = original_poll()
                if build_generic_event(0, 10200, 187101) in packets:
                    returns.append((self.clock(), self.d.return_at))
                return packets

            with patch.object(self.d, 'poll_replies', side_effect=poll):
                self.battle()
            self.assertEqual(len(returns), 1)
            self.assertEqual(returns[0][1] - returns[0][0], 6)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (2, 1))
            self.assertEqual(len(self.d.context['dead']), 39)
            self.d.poll_replies()
            deadline = self.d.return_at
            self.assertIsNotNone(deadline)
            self.assertIsNone(store.state.travel['pending'])
            self.clock.now = deadline - .001
            self.assertNotIn(0x3fd, map(op, self.d.poll_replies()))
            self.clock.now = deadline
            self.assertIn(0x3fd, map(op, self.d.poll_replies()))
            self.assertEqual(deadline - self.d.return_at, 0)
            self.load(10001)
            self.run_jiuhua()
            with patch('static.world_mobs.test_world_mob_runtime.Clock', return_value=self.clock), \
                    patch('static.world_mobs.test_world_mob_runtime.Terrain', return_value=self.terrain), \
                    patch.object(flow, 'talk', side_effect=self.talk):
                self.reach_yushan()
            self.complete_yushan_and_jade()
            self.complete_music_and_reports()
            self.complete_jinghua()
            self.complete_hengxia()
            self.complete_chess()
            self.complete_departure()
            path = story.SCHOOL_PATHS[9]
            self.assertEqual(self.completed, list(path[:path.index(5414)]))
            self.assertEqual((session.npcs.map_id, store.state.story_opening['quest'],
                              store.state.story_opening['bits']), (10010, 5414, 0))
            self.assertIs(flow.store, store)
            self.assertIs(flow.session, session)
            self.assertEqual({row['actor_id'] for row in session.roles.roles}, baseline | {actor})
            delivered = copy.deepcopy(store.state)
            for stage in (*self.completed, 5414):
                flow.submit(stage, -1)
                self.assertEqual(store.state, delivered)
        learned = set(session.profile['skills'])
        wire_skills = decode_learn_all(session.active[0].learn_packet)[1]
        attributes = copy.deepcopy((session.profile['primary'], session.profile['fight']))
        delivered.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state, delivered)
        session.close()
        flow.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.d = flow.session.dungeon
        self.d.clock = self.clock
        self.load(10010)
        self.assertEqual(flow.store.state, delivered)
        self.assertEqual(set(flow.session.profile['skills']), learned)
        self.assertEqual(decode_learn_all(flow.session.active[0].learn_packet)[1], wire_skills)
        self.assertEqual((flow.session.profile['primary'], flow.session.profile['fight']), attributes)
        self.assertEqual(flow.session.role['actor_id'], actor)
        self.assertEqual({row['actor_id'] for row in flow.session.roles.roles}, baseline | {actor})
        self.assertEqual(flow.session.travel.location['map_id'], 10010)
        self.assertFalse(self.audit['original_event_success_verified'])
        print(json.dumps(dict(source_kind='fresh_local_offline_reconstruction', fresh=True,
            actor=actor, created_roles=1, uninterrupted_store_to5414=True, state_reconstructions=0,
            map=10010, quest=5414, bits=0, committed=self.completed, kills=len(self.audit['kills']),
            inputs=len(requests), inputs_by_spell=dict(Counter(row['spell'] for row in requests)),
            accepted=sum(row['accepted'] for row in requests),
            rejections=dict(Counter(str(row['reason']) for row in requests if not row['accepted'])),
            deaths=self.audit['deaths'], experience=delivered.actor_experience, hp=delivered.powers[0],
            mp=delivered.powers[1], silver=delivered.wallets['bound_silver'],
            cold_store=True, cold_session=True, skills=sorted(learned),
            bag_items=len(delivered.items), reward_count=len(story.reward_tokens(delivered.story_opening)),
            original10200_success_graph_verified=False,
            strict_original_evidence_boundary=[2, 1], elapsed=round(time.perf_counter() - self.began, 3)),
            ensure_ascii=False), flush=True)
        roots = (flow.fixture.root, self.checkpoint_root)
        self.doCleanups()
        for root in roots:
            self.assertFalse(root.exists())



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--checkpoint', type=Path, default=CHECKPOINT, help='只读既有检查点目录')
    parser.add_argument('--continue-jiuhua', action='store_true')
    parser.add_argument('--continue-school', action='store_true')
    args, rest = parser.parse_known_args()
    if not args.replay:
        unittest.main(argv=[__file__, *rest])
        return
    replay = ContinuousYihuaReplay()
    replay.setUp()
    try:
        replay.start(args.resume, args.checkpoint)
        try:
            if args.continue_school:
                replay.run_jiuhua()
                replay.run_school()
            elif args.continue_jiuhua:
                replay.run_jiuhua()
            else:
                replay.run_chain()
        except Exception as error:
            replay.audit['failure'] = dict(error=f'{type(error).__name__}: {error}',
                scene_ready=replay.flow.session.scene_ready,
                pending=copy.deepcopy(replay.flow.store.state.travel['pending']),
                dungeon_index=replay.d.index, dungeon_boss=copy.deepcopy(replay.d.boss),
                talking=replay.flow.session.npcs.talking)
            replay.checkpoint('failed_at_actual_stage')
            raise
    finally:
        replay.doCleanups()


if __name__ == '__main__':
    main()
