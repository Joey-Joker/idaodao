"""5443单一对白缓存提交顺序；原方法切片，无Session或战斗。"""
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

from intro_protocol import build_generic_event
from native_system_chat import build_system_chat
from static.test_story_tangmen_5428_resume_20261126 import SliceStore, source_nodes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_5443_panlong_retry_20261126'
CHECKPOINTS = (0, 23, 26, 46, 72, 79)
OBSERVATIONS = []


class PanlongSliceStore(SliceStore):
    pass


class Tangmen5443PanlongRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get('STORY_5443_SOURCE', str(OUT/'candidate/story_panlong.py')))
        cls.legacy = ModuleType('native_inventory_store')
        vars(cls.legacy).update(os=os, time=time)
        inventory = OUT/'support/native_inventory_store.py'
        tree = ast.parse(inventory.read_bytes())
        cls.legacy.ATOMIC_REPLACE_BACKOFF = ast.literal_eval(next(node.value for node in tree.body
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ATOMIC_REPLACE_BACKOFF' for t in node.targets)))
        source_nodes(inventory, ('SaveError', 'no_duplicate_keys', '_sharing_violation', 'atomic_replace'), vars(cls.legacy))
        cls.purchase = ModuleType('native_purchase_store')
        ns = vars(cls.purchase)
        ns.update(copy=copy, hashlib=hashlib, Path=Path, tempfile=tempfile, os=os,
            legacy=cls.legacy, MAX_BYTES=2*1024*1024, purchase_save_guard=threading.RLock(),
            _recover_family_save=Mock(return_value=None))
        path = OUT/'support/native_purchase_store.py'
        tree = source_nodes(path, ('PurchaseError', '_read_purchase_bytes', '_save_digest', '_replace_purchase_bytes'), ns)
        store = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'PurchaseStore')
        commit = next(node for node in store.body if isinstance(node, ast.FunctionDef) and node.name == '_commit')
        exec(compile(ast.Module(body=[commit], type_ignores=[]), str(path), 'exec'), ns)
        PanlongSliceStore._commit = ns['_commit']
        cls.duel = ModuleType('achievement_duel_store')
        vars(cls.duel).update(json=json, re=re)
        path = OUT/'support/achievement_duel_store.py'
        for node in ast.parse(path.read_bytes()).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ('OUTBOX_FILE', 'MAX_PENDING') for t in node.targets):
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), vars(cls.duel))
        source_nodes(path, ('_save_name', '_decode_outbox', 'prepare'), vars(cls.duel))
        cls.duel.begin = cls.duel.finish = Mock(side_effect=AssertionError('本单元没有切磋事务'))
        places = ast.parse((OUT/'support/story_places.py').read_bytes())
        call = next(n.value for n in places.body if isinstance(n, ast.Assign) and
            any(isinstance(t, ast.Name) and t.id == 'PANLONG_TOWN' for t in n.targets))
        args = [ast.literal_eval(arg) for arg in call.args]
        assert args == [5443, 503302, 14003, 10010, 14001, 80064, 82]
        cls.spec = SimpleNamespace(quest=args[0], event=args[2], done=args[6])
        cls.ns = dict(copy=copy, build_generic_event=build_generic_event, build_system_chat=build_system_chat,
            ScenePath=Mock(side_effect=AssertionError('本单元不执行移动')), PANLONG_TOWN=cls.spec)
        source_nodes(OUT/'support/story_dialogue.py', ('SceneDialogue',), cls.ns)
        source_nodes(OUT/'support/story_hangzhou.py', ('HangzhouEncounter',), cls.ns)
        source_nodes(cls.source, ('PanlongTown',), cls.ns)
        cls.stage = json.loads((OUT/'support/story_hangzhou.json').read_text('utf8'))['5443']

    def setUp(self):
        achievements = ModuleType('achievement_events')
        achievements.record_changes = Mock()
        achievements.record_player_duel_result = Mock(side_effect=AssertionError('无切磋结果'))
        patcher = patch.dict(sys.modules, dict(achievement_events=achievements,
            achievement_duel_store=self.duel, native_purchase_store=self.purchase, native_inventory_store=self.legacy))
        patcher.start()
        self.addCleanup(patcher.stop)

    def event(self, step):
        self.assertIn(step, CHECKPOINTS)
        (OUT/'light_runs').mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix=f'dialogue-{step}-', dir=OUT/'light_runs')
        self.addCleanup(temporary.cleanup)
        store = PanlongSliceStore()
        store.path = Path(temporary.name)/'controller-fixture.json'
        store.actor, store.social_revision, store._noop_commit_eligible = 42, 0, False
        store.wall_clock = lambda:1000
        store._duel_recovery_enabled = True
        store.state = SimpleNamespace(story_opening=dict(quest=5443, bits=step, route=4, receipt=[]),
            travel=dict(pending=None, instance=dict(phase='active')), powers=[[1]],
            _social_revision=0, children=dict(skills=dict(request_ids=[])), achievements={},
            items=[], wallets={}, actor_experience={})
        raw = store._serialize(store.state)
        self.purchase._replace_purchase_bytes(store.path, raw)
        store.persisted_sha256 = hashlib.sha256(raw).hexdigest()
        world = SimpleNamespace(points={str(row['instance_id']):dict(actor=row['instance_id']+10000,
            **row['position'], layer=row['layer']) for row in self.stage['scene_npcs']['npcs']},
            visible={row['instance_id']+10000 for row in self.stage['scene_npcs']['npcs']},
            talking=19986 if step == 46 else 19985 if step == 79 else None,
            interaction_point=Mock(return_value=True))
        clock = SimpleNamespace(now=100.)
        instances = SimpleNamespace(_leave=Mock(side_effect=AssertionError('不执行成功/离场')))
        dungeon = SimpleNamespace(store=store, clock=lambda:clock.now, instance=17,
            c=SimpleNamespace(npcs=world, instances=instances))
        event = self.ns['PanlongTown'].__new__(self.ns['PanlongTown'])
        self.ns['SceneDialogue'].__init__(event, dungeon, self.spec)
        event.stage, event.last_panel, event.shown, event.movement = self.stage, None, None, None
        combat = Mock(side_effect=AssertionError('本单元不执行战斗'))
        return event, clock, combat

    def expected(self, event, step):
        return [event.cue(cue, event.d.c.npcs.points[event.speakers[cue]]['actor'] if cue in event.speakers else 0)
            for _, cue in event.speeches[step]]

    def drain(self, event, clock, combat):
        packets = event.poll(combat)
        self.assertTrue(event.next_line)
        while event.lines:
            clock.now = event.next_line
            packets += event.poll(combat)
        clock.now = event.next_line
        return packets

    def test_atomic_failure_retains_cache_and_same_instance_retry_never_replays(self):
        for step in CHECKPOINTS:
            with self.subTest(step=step):
                event, clock, combat = self.event(step)
                self.assertEqual(self.drain(event, clock, combat), self.expected(event, step))
                store = event.d.store
                live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                cache = (event.next_line, event.last_panel)
                proposals = []

                def fail(source, target):
                    self.assertEqual(target, store.path)
                    proposed = json.loads(source.read_bytes())
                    self.assertEqual(proposed['story_opening']['bits'], step+1)
                    self.assertEqual(proposed['travel']['instance']['phase'], 'active')
                    self.assertEqual(event.step, step)
                    self.assertEqual(store.path.read_bytes(), raw)
                    proposals.append(step+1)
                    raise OSError(f'5443-{step}-replace-failed')

                with patch.object(os, 'fsync', wraps=os.fsync) as sync:
                    with patch.object(self.legacy, 'atomic_replace', side_effect=fail) as write:
                        with self.assertRaisesRegex(OSError, f'5443-{step}-replace-failed'):
                            event.poll(combat)
                sync.assert_called_once()
                write.assert_called_once()
                self.assertIs(store.state, live)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), raw)
                self.assertEqual(store.persisted_sha256, hashlib.sha256(raw).hexdigest())
                self.assertEqual(list(store.path.parent.glob('*.tmp')), [])
                retained = (event.next_line, event.last_panel)
                with patch.object(self.legacy, 'atomic_replace', wraps=self.legacy.atomic_replace) as retry_write:
                    retry = event.poll(combat)
                persisted = json.loads(store.path.read_bytes())
                observation = dict(before_step=step, proposals=proposals, cache_before=cache,
                    cache_after_failure=retained, after_retry_step=event.step,
                    persisted_bits=persisted['story_opening']['bits'],
                    retry_cues=[struct.unpack_from('>iii', packet, 12)[2] for packet in retry],
                    retry_disk_replacements=retry_write.call_count, failure_kept_live_and_disk=True,
                    fsync_then_injected_failure=True, temporary_cleaned=True)
                OBSERVATIONS.append(observation)
                self.assertEqual(retained, cache, observation)
                self.assertEqual(retry, [], observation)
                self.assertEqual((event.step, persisted['story_opening']['bits']), (step+1, step+1))
                retry_write.assert_called_once()
                self.assertEqual(event.next_line, 0)
                self.assertEqual(event.last_panel, {0:18941,23:19661,26:19671,46:19840,72:19976}.get(step))
                self.assertIsNone(event.d.c.npcs.talking)
                expected = copy.deepcopy(vars(before))
                expected['story_opening']['bits'] = step+1
                self.assertEqual(persisted, expected)
                self.assertLess(event.step, event.spec.done)
                combat.assert_not_called()
                event.d.c.instances._leave.assert_not_called()

    def test_existing_packets_speakers_and_each_deadline(self):
        for step in CHECKPOINTS:
            with self.subTest(step=step):
                event, clock, combat = self.event(step)
                raw, packets = event.d.store.path.read_bytes(), []
                for duration, _ in event.speeches[step]:
                    now = clock.now
                    packets += event.poll(combat)
                    self.assertEqual(event.next_line, now+duration)
                    if duration:
                        clock.now = event.next_line-.001
                        self.assertEqual(event.poll(combat), [])
                    self.assertEqual(event.step, step)
                    self.assertEqual(event.d.store.path.read_bytes(), raw)
                    clock.now = event.next_line
                self.assertEqual(event.poll(combat), [])
                self.assertEqual(packets, self.expected(event, step))
                self.assertEqual(event.step, step+1)
                combat.assert_not_called()

    def test_pending_and_interaction_gates_keep_dialogue_unstarted(self):
        for step in (46, 79):
            with self.subTest(step=step):
                event, _, combat = self.event(step)
                world = event.d.c.npcs
                raw = event.d.store.path.read_bytes()
                event.d.store.state.travel['pending'] = {'fixture':True}
                self.assertEqual(event.poll(combat), [])
                event.d.store.state.travel['pending'] = None
                world.interaction_point.return_value = False
                event.poll(combat)
                self.assertEqual((event.step, event.next_line, event.lines), (step, 0, []))
                self.assertEqual(event.d.store.path.read_bytes(), raw)
                world.interaction_point.return_value = True
                self.assertEqual(event.poll(combat), [self.expected(event, step)[0]])
                combat.assert_not_called()

    def test_unique_hunk_preserves_all_other_bytes(self):
        recipe = json.loads((OUT/'exact_patch.json').read_text('utf8'))
        baseline = (OUT/'baseline/story_panlong.py').read_bytes()
        candidate = (OUT/'candidate/story_panlong.py').read_bytes()
        self.assertEqual(baseline.count(recipe['old'].encode()), 1)
        self.assertEqual(candidate, baseline.replace(recipe['old'].encode(), recipe['new'].encode(), 1))
        start = recipe['offset']
        stop = start+len(recipe['old'].encode())
        self.assertEqual((baseline[:start], baseline[stop:]), (candidate[:start], candidate[stop:]))
        self.assertEqual(len(baseline), len(candidate))
        self.assertEqual(hashlib.sha256(candidate).hexdigest(), recipe['candidate_sha256'])


if __name__ == '__main__':
    unittest.main()
