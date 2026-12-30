"""5428控制器轻量测试：执行原方法，使用独占小存档，不创建Session。"""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from intro_protocol import build_generic_event

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_5428_resume_20261126'
OBSERVATIONS = []


def source_nodes(path, names, namespace):
    tree = ast.parse(path.read_bytes(), filename=str(path))
    nodes = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))
             and node.name in names]
    assert {node.name for node in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
    return tree


class SliceStore:
    """小序列化夹具；_commit与原子写入方法从冻结生产源码原样执行。"""
    def _serialize(self, state):
        return (json.dumps(vars(state), ensure_ascii=False, sort_keys=True)+'\n').encode('utf8')


class Tangmen5428ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get('STORY_5428_SOURCE', str(OUT/'candidate/story_hangzhou.py')))
        cls.legacy = SimpleNamespace(os=os, time=time)
        inventory = OUT/'support/native_inventory_store.py'
        inventory_tree = ast.parse(inventory.read_bytes())
        assignment = next(node for node in inventory_tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == 'ATOMIC_REPLACE_BACKOFF'
                    for target in node.targets))
        cls.legacy.ATOMIC_REPLACE_BACKOFF = ast.literal_eval(assignment.value)
        source_nodes(inventory, ('_sharing_violation', 'atomic_replace'), vars(cls.legacy))
        cls.commit_namespace = dict(copy=copy, hashlib=hashlib, Path=Path, tempfile=tempfile,
            os=os, legacy=cls.legacy, MAX_BYTES=2*1024*1024,
            purchase_save_guard=threading.RLock(), _recover_family_save=lambda root: None)
        store_path = OUT/'support/native_purchase_store.py'
        tree = source_nodes(store_path, ('PurchaseError', '_read_purchase_bytes', '_save_digest',
            '_replace_purchase_bytes'), cls.commit_namespace)
        store_class = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                           and node.name == 'PurchaseStore')
        method = next(node for node in store_class.body if isinstance(node, ast.FunctionDef)
                      and node.name == '_commit')
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(store_path), 'exec'),
             cls.commit_namespace)
        SliceStore._commit = cls.commit_namespace['_commit']
        place_tree = ast.parse((OUT/'support/story_places.py').read_bytes())
        spec_call = next(node.value for node in place_tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == 'FENGHE_BRIDGE'
                    for target in node.targets))
        spec_args = [ast.literal_eval(arg) for arg in spec_call.args]
        assert spec_args == [5428, 503303, 14004, 10010, 14002, 80062, 35]
        cls.spec = SimpleNamespace(quest=spec_args[0], event=spec_args[2], done=spec_args[6])
        namespace = dict(copy=copy, build_generic_event=build_generic_event, FENGHE_BRIDGE=cls.spec)
        source_nodes(OUT/'support/story_dialogue.py', ('SceneDialogue', 'SceneWalk', 'ScenePath'), namespace)
        source_nodes(cls.source, ('HangzhouEncounter', 'FengheBridge'), namespace)
        cls.namespace = namespace
        cls.stage = json.loads((OUT/'support/story_hangzhou.json').read_text('utf8'))['5428']

    def setUp(self):
        self.achievement_module = ModuleType('achievement_events')
        self.achievement_module.record_changes = Mock()
        patcher = patch.dict(sys.modules, {'achievement_events': self.achievement_module})
        patcher.start()
        self.addCleanup(patcher.stop)

    def event(self, step):
        (OUT/'light_runs').mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix=f'checkpoint-{step}-', dir=OUT/'light_runs')
        self.addCleanup(temporary.cleanup)
        store = SliceStore()
        store.path = Path(temporary.name)/'controller-fixture.json'
        self.assertTrue(store.path.is_relative_to(OUT/'light_runs'))
        store.state = SimpleNamespace(story_opening=dict(quest=5428, bits=step, route=4, receipt=[]),
            travel=dict(pending=None, instance=dict(phase='active')), powers=[[1]],
            _social_revision=0, children=dict(skills=dict(request_ids=[])), achievements={},
            items=[], wallets={}, actor_experience={})
        store.social_revision = 0
        store._noop_commit_eligible = False
        encoded = store._serialize(store.state)
        self.commit_namespace['_replace_purchase_bytes'](store.path, encoded)
        store.persisted_sha256 = hashlib.sha256(encoded).hexdigest()
        clock = SimpleNamespace(now=100.)
        world = SimpleNamespace(points={'9752':dict(actor=9752),
            '9759':dict(actor=9759, x=200997, y=188875)}, visible={9752, 9759},
            owner=42, talking=9759, position=(200997, 188875, 0, 0))
        world._refresh_native_position = lambda: dict(physical_position=world.position[:3])
        dungeon = SimpleNamespace(store=store, clock=lambda: clock.now, c=SimpleNamespace(npcs=world))
        event = self.namespace['FengheBridge'].__new__(self.namespace['FengheBridge'])
        self.namespace['SceneDialogue'].__init__(event, dungeon, self.spec)
        event.last_panel = event.shown = None
        event.stage = self.stage
        event.path = self.namespace['ScenePath'](event, '9759')
        combat = Mock(side_effect=AssertionError('对白单元边界不应进入战斗'))
        return event, clock, combat

    def finish_lines(self, event, clock, combat):
        packets = event.poll(combat)
        self.assertTrue(event.next_line)
        while event.lines:
            clock.now = max(clock.now, event.next_line)
            packets += event.poll(combat)
        self.assertLess(clock.now, event.next_line) if event.step == 33 else None
        clock.now = max(clock.now, event.next_line)
        return packets

    def expected_packets(self, event, step):
        world = event.d.c.npcs
        packets = []
        for _, cue in event.speeches[step]:
            actor = (world.points['9759']['actor'] if cue in event.li_lines else
                     world.points['9752']['actor'] if cue == 3861 else
                     world.owner if cue == 3727 else 0)
            packets.append(event.cue(cue, actor))
        return packets

    def test_failed_atomic_save_preserves_cache_and_retry_does_not_replay(self):
        for step in (0, 26, 33):
            with self.subTest(step=step):
                event, clock, combat = self.event(step)
                self.assertEqual(self.finish_lines(event, clock, combat), self.expected_packets(event, step))
                store = event.d.store
                live, before = store.state, copy.deepcopy(store.state)
                raw = store.path.read_bytes()
                deadline, panel = event.next_line, event.last_panel
                proposals = []

                def fail_replace(source, target):
                    self.assertEqual(target, store.path)
                    self.assertTrue(source.is_file())
                    proposal = json.loads(source.read_bytes())
                    self.assertEqual(proposal['story_opening']['bits'], step+1)
                    self.assertEqual(event.step, step)
                    proposals.append(proposal['story_opening']['bits'])
                    raise OSError(f'5428-{step}-atomic-replace-failed')

                with patch.object(self.legacy, 'atomic_replace', side_effect=fail_replace) as write:
                    with self.assertRaisesRegex(OSError, f'5428-{step}-atomic-replace-failed'):
                        event.poll(combat)
                write.assert_called_once()
                self.assertIs(store.state, live)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), raw)
                self.assertEqual(list(store.path.parent.glob('*.tmp')), [])
                self.assertEqual(event.d.c.npcs.talking, 9759)
                retained = dict(deadline=event.next_line, panel=event.last_panel)
                retry = event.poll(combat)
                persisted = json.loads(store.path.read_bytes())
                observation = dict(kind='controller_atomic_save_retry', before_step=step,
                    proposals=proposals, deadline_before=deadline, panel_before=panel,
                    cache_after_failure=retained, after_retry_step=event.step,
                    persisted_after_retry_step=persisted['story_opening']['bits'],
                    first_cue_replayed=event.cue(event.speeches[step][0][1]) in retry,
                    retry_cues=[struct.unpack_from('>iii', packet, 12)[2] for packet in retry],
                    state_and_disk_unchanged_on_failure=True, original_writer_cleaned_temp=True,
                    boundary='小序列化/空成就/空家族事务夹具；原poll/play_due/advance/_commit/原子写函数；非Session或原服成功')
                OBSERVATIONS.append(observation)
                self.assertEqual(retained, dict(deadline=deadline, panel=panel), observation)
                self.assertEqual(retry, [], observation)
                self.assertEqual(event.step, step+1, observation)
                self.assertEqual(persisted['story_opening']['bits'], step+1)
                self.assertEqual(event.last_panel, event.speeches[step][-1][1])
                self.assertEqual(event.next_line, 0)
                self.assertEqual(event.d.c.npcs.talking, None)
                self.assertEqual(store.state.travel['instance']['phase'], 'active')
                for name in ('items', 'wallets', 'actor_experience'):
                    self.assertEqual(getattr(store.state, name), getattr(before, name))
                self.assertEqual(store.state.story_opening['receipt'], [])
                combat.assert_not_called()

    def test_original_dialogue_packets_and_deadlines(self):
        for step in (0, 26, 33):
            with self.subTest(step=step):
                event, clock, combat = self.event(step)
                raw = event.d.store.path.read_bytes()
                packets = event.poll(combat)
                deadline = event.next_line
                clock.now = deadline-.001
                self.assertEqual(event.poll(combat), [])
                self.assertEqual(event.next_line, deadline)
                self.assertEqual(event.step, step)
                self.assertEqual(event.d.store.path.read_bytes(), raw)
                while event.lines:
                    clock.now = event.next_line
                    packets += event.poll(combat)
                clock.now = event.next_line
                self.assertEqual(event.poll(combat), [])
                self.assertEqual(packets, self.expected_packets(event, step))
                self.assertEqual(event.step, step+1)
                combat.assert_not_called()

    def test_step33_retains_layer_visibility_and_distance_gates(self):
        event, _, combat = self.event(33)
        world = event.d.c.npcs
        raw = event.d.store.path.read_bytes()
        for position, visible in (((200997,188875,0,1), {9759}),
                                  ((200997,188875,0,0), set()),
                                  ((201648,188875,0,0), {9759})):
            world.position, world.visible = position, visible
            self.assertEqual(event.poll(combat), [])
            self.assertEqual((event.step, event.next_line, event.lines), (33,0,[]))
            self.assertEqual(event.d.store.path.read_bytes(), raw)
        world.position = (201647,188875,0,0)
        self.assertEqual(event.poll(combat), [event.cue(4237)])
        self.assertEqual(event.step, 33)
        combat.assert_not_called()

    def test_exact_candidate_keeps_all_other_bytes_and_5409(self):
        recipe = json.loads((OUT/'exact_patch.json').read_text('utf8'))
        baseline = (OUT/'baseline/story_hangzhou.py').read_bytes()
        candidate = (OUT/'candidate/story_hangzhou.py').read_bytes()
        old, new = recipe['old'].encode(), recipe['new'].encode()
        self.assertEqual(baseline.count(old), 1)
        self.assertEqual(candidate, baseline.replace(old, new, 1))
        a = baseline.index(b'class FengheBridge(')
        b = baseline.index(b'class FenghuangSiege(', a)
        self.assertEqual(candidate[:a], baseline[:a])
        self.assertEqual(candidate[b:], baseline[b:])
        land = baseline[baseline.index(b'class LandTemple('):a]
        self.assertEqual(hashlib.sha256(land).hexdigest(), recipe['land_temple_5409_sha256'])
        self.assertEqual(baseline.count(b'\r\n'), candidate.count(b'\r\n'))
        self.assertNotIn(b'\n', candidate.replace(b'\r\n', b''))


if __name__ == '__main__':
    unittest.main()
