"""43436保存失败恢复：原方法切片与独占小存档；不创建Store/Session。"""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from static.test_story_tangmen_5428_resume_20261126 import SliceStore, source_nodes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_43436_meridian_retry_20261126'
OBSERVATIONS = []


class MeridianSliceStore(SliceStore):
    pass


class Tangmen43436MeridianRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get('STORY_43436_SOURCE', str(OUT/'candidate/story_meridians.py')))
        cls.legacy = ModuleType('native_inventory_store')
        cls.legacy.os, cls.legacy.time = os, time
        inventory = OUT/'support/native_inventory_store.py'
        inventory_tree = ast.parse(inventory.read_bytes())
        backoff = next(node.value for node in inventory_tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == 'ATOMIC_REPLACE_BACKOFF'
                    for target in node.targets))
        cls.legacy.ATOMIC_REPLACE_BACKOFF = ast.literal_eval(backoff)
        source_nodes(inventory, ('SaveError', 'no_duplicate_keys', '_sharing_violation', 'atomic_replace'), vars(cls.legacy))
        cls.store_module = ModuleType('native_purchase_store')
        namespace = vars(cls.store_module)
        namespace.update(copy=copy, hashlib=hashlib, Path=Path, tempfile=tempfile, os=os,
            threading=threading, legacy=cls.legacy, MAX_BYTES=2*1024*1024,
            purchase_save_guard=threading.RLock(), _transaction_locks={},
            _transaction_locks_guard=threading.Lock(), _recover_family_save=Mock(return_value=None))
        store_path = OUT/'support/native_purchase_store.py'
        tree = source_nodes(store_path, ('PurchaseError', 'transaction_lock', '_read_purchase_bytes',
            '_save_digest', '_replace_purchase_bytes', 'read_purchase_save'), namespace)
        store_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'PurchaseStore')
        for name in ('_commit', 'assert_current_save'):
            method = next(node for node in store_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
            exec(compile(ast.Module(body=[method], type_ignores=[]), str(store_path), 'exec'), namespace)
            setattr(MeridianSliceStore, name, namespace[name])
        cls.duel = ModuleType('achievement_duel_store')
        vars(cls.duel).update(json=json, re=re)
        duel_path = OUT/'support/achievement_duel_store.py'
        duel_tree = ast.parse(duel_path.read_bytes())
        for node in duel_tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
                    target.id in ('OUTBOX_FILE', 'MAX_PENDING') for target in node.targets):
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(duel_path), 'exec'), vars(cls.duel))
        source_nodes(duel_path, ('_save_name', '_decode_outbox', 'prepare'), vars(cls.duel))
        cls.duel.begin = Mock(side_effect=AssertionError('本单元没有切磋待领取事务'))
        cls.duel.finish = Mock(side_effect=AssertionError('本单元没有切磋待领取事务'))
        wire = dict(struct=struct)
        source_nodes(OUT/'support/skill_protocol.py', ('_u', 'response'), wire)
        source_nodes(OUT/'support/intro_protocol.py', ('_int', 'build_generic_event'), wire)
        cls.achievement_wire = ModuleType('achievement_protocol')
        vars(cls.achievement_wire).update(struct=struct, response=wire['response'], MAX_REFRESH=200)
        source_nodes(OUT/'support/achievement_protocol.py', ('build_requirement_refresh',), vars(cls.achievement_wire))
        cls.jingmai_wire = dict(struct=struct, response=wire['response'])
        source_nodes(OUT/'support/jingmai_protocol.py',
            ('uint', 'name_bytes', 'gem_bytes', 'build_info', 'build_level_condition_refresh'), cls.jingmai_wire)
        cls.catalog = ModuleType('jingmai_catalog')
        vars(cls.catalog).update(copy=copy, build_info=cls.jingmai_wire['build_info'],
            build_level_condition_refresh=cls.jingmai_wire['build_level_condition_refresh'])
        source_nodes(OUT/'support/jingmai_catalog.py', ('initial',), vars(cls.catalog))
        places = ast.parse((OUT/'support/story_places.py').read_bytes())
        call = next(node.value for node in places.body if isinstance(node, ast.Assign) and
            any(isinstance(target, ast.Name) and target.id == 'MERIDIAN_GUIDE' for target in node.targets))
        args = [ast.literal_eval(arg) for arg in call.args]
        assert args == [43436, 503361, 20023, 10010, 20023, 80750, 5]
        cls.spec = SimpleNamespace(quest=args[0], event=args[2], done=args[6])
        cls.namespace = dict(copy=copy, build_generic_event=wire['build_generic_event'],
            transaction_lock=namespace['transaction_lock'], MERIDIAN_GUIDE=cls.spec)
        source_nodes(OUT/'support/story_dialogue.py', ('SceneDialogue', 'ScenePath'), cls.namespace)
        source_nodes(cls.source, ('MeridianGuide',), cls.namespace)
        cls.opening = ModuleType('story_opening')
        cls.opening.HANGZHOU = json.loads((OUT/'support/story_hangzhou.json').read_text('utf8'))

    def setUp(self):
        self.achievements = ModuleType('achievement_events')
        self.achievements.record_changes = Mock()
        self.achievements.record_player_duel_result = Mock(side_effect=AssertionError('本单元没有切磋结果'))
        patcher = patch.dict(sys.modules, dict(achievement_events=self.achievements,
            achievement_duel_store=self.duel, native_purchase_store=self.store_module,
            native_inventory_store=self.legacy, story_opening=self.opening,
            jingmai_catalog=self.catalog, achievement_protocol=self.achievement_wire))
        patcher.start()
        self.addCleanup(patcher.stop)

    def event(self, step, existing_node=False):
        (OUT/'light_runs').mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix=f'dialogue-{step}-', dir=OUT/'light_runs')
        self.addCleanup(directory.cleanup)
        store = MeridianSliceStore()
        store.path = Path(directory.name)/'controller-fixture.json'
        self.assertTrue(store.path.is_relative_to(OUT/'light_runs'))
        nodes = [dict(channel=1, position=0, level=1)] if existing_node else []
        store.state = SimpleNamespace(story_opening=dict(quest=43436, bits=step, route=4, receipt=[]),
            travel=dict(pending=None, instance=dict(phase='active')), powers=[[1]],
            cultivation=dict(jingmai=dict(nodes=nodes, pages=['经脉一'], unlocked_locks=[])),
            _social_revision=0, children=dict(skills=dict(request_ids=[])), achievements={},
            items=[], wallets={}, actor_experience={})
        store.actor, store.social_revision, store._noop_commit_eligible = 42, 0, False
        raw = store._serialize(store.state)
        self.store_module._replace_purchase_bytes(store.path, raw)
        store.persisted_sha256 = hashlib.sha256(raw).hexdigest()
        clock = SimpleNamespace(now=100.)
        stage = self.opening.HANGZHOU['43436']
        actor = 20499
        world = SimpleNamespace(points={'10499':dict(actor=actor, **stage['scene_npcs']['npcs'][0]['position'], layer=0)},
            visible={actor}, talking=actor, interaction_point=Mock(return_value=True))
        instances = SimpleNamespace(_leave=Mock(side_effect=AssertionError('本单元不执行离场或成功回调')))
        dungeon = SimpleNamespace(store=store, clock=lambda:clock.now, instance=17,
            mall=SimpleNamespace(actor=42), c=SimpleNamespace(npcs=world, instances=instances))
        event = self.namespace['MeridianGuide'](dungeon)
        event.path.poll = Mock(side_effect=AssertionError('本单元不执行移动或Session'))
        return event, clock

    def schedule(self, event, step):
        actor = event.d.c.npcs.points['10499']['actor']
        if step == 0:
            return [(2, [event.cue(653107), event.cue(279)]), (2, [event.cue(172)])]
        return [(10, [event.cue(489, actor)]), (9, [event.cue(188, actor)]),
            (4, [event.cue(561), event.cue(558, actor)]), (5, [event.cue(566)])]

    def drain(self, event, clock):
        packets = event.poll()
        self.assertTrue(event.next_line)
        while event.lines:
            clock.now = event.next_line
            packets += event.poll()
        clock.now = event.next_line
        return packets

    def test_atomic_failure_keeps_cache_and_retry_does_not_replay_or_duplicate_node(self):
        for step, existing in ((0, False), (2, False), (2, True)):
            with self.subTest(step=step, existing_node=existing):
                event, clock = self.event(step, existing)
                expected_cues = [packet for _, packets in self.schedule(event, step) for packet in packets]
                self.assertEqual(self.drain(event, clock), expected_cues)
                store = event.d.store
                live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                deadline = event.next_line
                proposals = []

                def fail_replace(source, target):
                    self.assertEqual(target, store.path)
                    proposal = json.loads(source.read_bytes())
                    self.assertEqual(proposal['story_opening']['bits'], step+1)
                    nodes = proposal['cultivation']['jingmai']['nodes']
                    self.assertEqual(nodes, [dict(channel=1, position=0, level=1)] if step == 2 else [])
                    self.assertEqual(event.step, step)
                    self.assertEqual(store.path.read_bytes(), raw)
                    proposals.append(dict(bits=step+1, nodes=nodes))
                    raise OSError(f'43436-{step}-replace-failed')

                with patch.object(os, 'fsync', wraps=os.fsync) as sync:
                    with patch.object(self.legacy, 'atomic_replace', side_effect=fail_replace) as write:
                        with self.assertRaisesRegex(OSError, f'43436-{step}-replace-failed'):
                            event.poll()
                write.assert_called_once()
                sync.assert_called_once()
                self.assertIs(store.state, live)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), raw)
                self.assertEqual(store.persisted_sha256, hashlib.sha256(raw).hexdigest())
                self.assertEqual(list(store.path.parent.glob('*.tmp')), [])
                self.assertEqual(event.d.c.npcs.talking, 20499)
                self.assertEqual(event.lines, [])
                cache = event.next_line
                with patch.object(self.legacy, 'atomic_replace', wraps=self.legacy.atomic_replace) as retried:
                    retry = event.poll()
                persisted = json.loads(store.path.read_bytes())
                mids = [struct.unpack_from('>I', packet, 4)[0] for packet in retry]
                observation = dict(before_step=step, existing_node=existing, proposals=proposals,
                    deadline_before=deadline, deadline_after_failure=cache,
                    retry_cues=[struct.unpack_from('>iii', packet, 12)[2]
                        for packet, mid in zip(retry, mids) if mid == 0x138d],
                    retry_mids=mids, retry_disk_replacements=retried.call_count,
                    after_retry_step=event.step, persisted_after_retry_step=persisted['story_opening']['bits'],
                    nodes_before=before.cultivation['jingmai']['nodes'],
                    nodes_after_retry=persisted['cultivation']['jingmai']['nodes'],
                    failure_kept_live_and_disk=True, fsync_then_failure=True, temporary_cleaned=True,
                    boundary='原控制器/调度/_commit/校验/原子写方法切片；小序列化、空成就/家族/切磋夹具，无Store/Session实例')
                OBSERVATIONS.append(observation)
                self.assertEqual(cache, deadline, observation)
                self.assertEqual(observation['retry_cues'], [], observation)
                self.assertEqual(event.step, step+1, observation)
                self.assertEqual(persisted['story_opening']['bits'], step+1)
                retried.assert_called_once()
                self.assertEqual(mids, [0x4589, 0x1d79] if step == 2 else [])
                self.assertEqual(event.next_line, 0)
                self.assertIsNone(event.d.c.npcs.talking)
                self.assertEqual(persisted['cultivation']['jingmai']['nodes'],
                    [dict(channel=1, position=0, level=1)] if step == 2 else [])
                expected = copy.deepcopy(vars(before))
                expected['story_opening']['bits'] = step+1
                if step == 2:
                    expected['cultivation']['jingmai']['nodes'] = [dict(channel=1, position=0, level=1)]
                self.assertEqual(persisted, expected)
                self.assertEqual(store.state.story_opening['receipt'], [])
                self.assertEqual(store.state.travel['instance']['phase'], 'active')
                event.path.poll.assert_not_called()
                event.d.c.instances._leave.assert_not_called()
                self.achievements.record_player_duel_result.assert_not_called()
                self.duel.begin.assert_not_called()
                self.duel.finish.assert_not_called()

    def test_existing_dialogue_packets_deadlines_and_atomic_node_result(self):
        for step in (0, 2):
            with self.subTest(step=step):
                event, clock = self.event(step)
                raw = event.d.store.path.read_bytes()
                for index, (duration, expected_packets) in enumerate(self.schedule(event, step)):
                    now = clock.now
                    self.assertEqual(event.poll(), expected_packets)
                    self.assertEqual(event.next_line, now+duration)
                    clock.now = event.next_line-.001
                    self.assertEqual(event.poll(), [])
                    self.assertEqual(event.step, step)
                    self.assertEqual(event.d.store.path.read_bytes(), raw)
                    clock.now = event.next_line
                packets = event.poll()
                expected = self.catalog.initial(42, event.d.store.state.cultivation['jingmai']) if step == 2 else []
                self.assertEqual(packets, expected)
                self.assertEqual(event.step, step+1)
                self.assertEqual(event.next_line, 0)
                event.path.poll.assert_not_called()
                event.d.c.instances._leave.assert_not_called()

    def test_pending_visibility_talking_and_interaction_gates_remain(self):
        for step in (0, 2):
            with self.subTest(step=step):
                event, _ = self.event(step)
                world = event.d.c.npcs
                raw = event.d.store.path.read_bytes()
                event.d.store.state.travel['pending'] = {'fixture':True}
                self.assertEqual(event.poll(), [])
                event.d.store.state.travel['pending'] = None
                if step == 0:
                    world.visible.clear()
                    self.assertEqual(event.poll(), [])
                    world.visible.add(20499)
                else:
                    world.talking = None
                    self.assertEqual(event.poll(), [])
                    world.talking = 20499
                    world.interaction_point.return_value = False
                    self.assertEqual(event.poll(), [])
                    world.interaction_point.return_value = True
                self.assertEqual((event.step, event.next_line, event.lines), (step, 0, []))
                self.assertEqual(event.d.store.path.read_bytes(), raw)
                self.assertEqual(event.poll(), self.schedule(event, step)[0][1])
                event.path.poll.assert_not_called()
                event.d.c.instances._leave.assert_not_called()

    def test_exact_lf_patch_changes_only_dialogue_cache_order(self):
        recipe = json.loads((OUT/'exact_patch.json').read_text('utf8'))
        baseline = (OUT/'baseline/story_meridians.py').read_bytes()
        candidate = (OUT/'candidate/story_meridians.py').read_bytes()
        old, new = recipe['old'].encode(), recipe['new'].encode()
        self.assertEqual(baseline.count(old), 1)
        self.assertEqual(candidate, baseline.replace(old, new, 1))
        self.assertEqual(hashlib.sha256(baseline).hexdigest(), recipe['baseline_sha256'])
        self.assertEqual(hashlib.sha256(candidate).hexdigest(), recipe['candidate_sha256'])
        a, b = recipe['baseline_controller_range']
        c, d = recipe['candidate_controller_range']
        self.assertEqual((candidate[:c], candidate[d:]), (baseline[:a], baseline[b:]))
        self.assertNotIn(b'\r', candidate)
        for data in (baseline, candidate):
            tree = ast.parse(data)
            cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'MeridianGuide')
            poll = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'poll')
            text = b''.join(data.splitlines(True)[poll.lineno-1:poll.end_lineno])
            tail = text[:text.index(b'        if self.next_line:')]
            if data == baseline:
                unchanged_prefix = tail
            else:
                self.assertEqual(tail, unchanged_prefix)


if __name__ == '__main__':
    unittest.main()
