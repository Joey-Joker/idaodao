"""5427单一对白提交顺序缺陷；原方法切片，不创建Session或执行战斗。"""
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
from static.test_story_tangmen_5428_resume_20261126 import SliceStore, source_nodes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_5427_siege_retry_20261126'
OBSERVATIONS = []


class SiegeSliceStore(SliceStore):
    pass


class Tangmen5427SiegeRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get('STORY_5427_SOURCE',str(OUT/'candidate/story_hangzhou.py')))
        cls.legacy = SimpleNamespace(os=os,time=time)
        inventory = OUT/'support/native_inventory_store.py'
        inventory_tree = ast.parse(inventory.read_bytes())
        backoff = next(node.value for node in inventory_tree.body if isinstance(node,ast.Assign)
            and any(isinstance(target,ast.Name) and target.id=='ATOMIC_REPLACE_BACKOFF'
                    for target in node.targets))
        cls.legacy.ATOMIC_REPLACE_BACKOFF = ast.literal_eval(backoff)
        source_nodes(inventory,('_sharing_violation','atomic_replace'),vars(cls.legacy))
        namespace = dict(copy=copy,hashlib=hashlib,Path=Path,tempfile=tempfile,os=os,
            legacy=cls.legacy,MAX_BYTES=2*1024*1024,purchase_save_guard=threading.RLock(),
            _recover_family_save=lambda root:None)
        store_path = OUT/'support/native_purchase_store.py'
        tree = source_nodes(store_path,('PurchaseError','_read_purchase_bytes','_save_digest',
            '_replace_purchase_bytes'),namespace)
        store_class = next(node for node in tree.body if isinstance(node,ast.ClassDef)
                           and node.name=='PurchaseStore')
        method = next(node for node in store_class.body if isinstance(node,ast.FunctionDef)
                      and node.name=='_commit')
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(store_path),'exec'),namespace)
        SiegeSliceStore._commit = namespace['_commit']
        cls.store_namespace = namespace
        places = ast.parse((OUT/'support/story_places.py').read_bytes())
        call = next(node.value for node in places.body if isinstance(node,ast.Assign)
            and any(isinstance(target,ast.Name) and target.id=='FENGHUANG_SIEGE'
                    for target in node.targets))
        args = [ast.literal_eval(arg) for arg in call.args]
        assert args == [5427,503305,14002,10010,14004,0,44]
        cls.spec = SimpleNamespace(quest=args[0],event=args[2],done=args[6])
        cls.namespace = dict(copy=copy,build_generic_event=build_generic_event,FENGHUANG_SIEGE=cls.spec)
        source_nodes(OUT/'support/story_dialogue.py',('SceneDialogue',),cls.namespace)
        source_nodes(cls.source,('HangzhouEncounter','FenghuangSiege'),cls.namespace)
        cls.stage = json.loads((OUT/'support/story_hangzhou.json').read_text('utf8'))['5427']

    def setUp(self):
        achievements = ModuleType('achievement_events')
        achievements.record_changes = Mock()
        patcher = patch.dict(sys.modules,{'achievement_events':achievements})
        patcher.start()
        self.addCleanup(patcher.stop)

    def event(self,step):
        (OUT/'light_runs').mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix=f'dialogue-{step}-',dir=OUT/'light_runs')
        self.addCleanup(directory.cleanup)
        store = SiegeSliceStore()
        store.path = Path(directory.name)/'controller-fixture.json'
        self.assertTrue(store.path.is_relative_to(OUT/'light_runs'))
        store.state = SimpleNamespace(story_opening=dict(quest=5427,bits=step,route=4,receipt=[]),
            travel=dict(pending=None,instance=dict(phase='active')),powers=[[1]],
            _social_revision=0,children=dict(skills=dict(request_ids=[])),achievements={},
            items=[],wallets={},actor_experience={})
        store.social_revision = 0
        store._noop_commit_eligible = False
        raw = store._serialize(store.state)
        self.store_namespace['_replace_purchase_bytes'](store.path,raw)
        store.persisted_sha256 = hashlib.sha256(raw).hexdigest()
        clock = SimpleNamespace(now=100.)
        area = self.stage['areas']['300074' if step==40 else '300075']
        world = SimpleNamespace(position=(*area[:2],0,area[2]),talking=19802,
            points={str(slot):dict(actor=slot+10000) for slot in (9802,9995,9818)},
            visible={19802,19995,19818})
        world._refresh_native_position = lambda:dict(physical_position=world.position[:3])
        instances = SimpleNamespace(_leave=Mock(side_effect=AssertionError('本单元不执行离场/成功响应')))
        dungeon = SimpleNamespace(store=store,clock=lambda:clock.now,instance=17,
            c=SimpleNamespace(npcs=world,instances=instances))
        event = self.namespace['FenghuangSiege'].__new__(self.namespace['FenghuangSiege'])
        self.namespace['SceneDialogue'].__init__(event,dungeon,self.spec)
        event.stage = self.stage
        event.last_panel = event.shown = None
        combat = Mock(side_effect=AssertionError('本单元不执行战斗'))
        return event,clock,combat

    def expected_packets(self,event,step):
        packets = [event.cue(42616 if step==40 else 42617)] if step in (40,43) else []
        for _,cue,slot in event.speeches[step]:
            actor = event.d.c.npcs.points[str(slot)]['actor'] if slot else 0
            packets.append(event.cue(cue,actor))
        return packets

    def drain(self,event,clock,combat):
        packets = event.poll(combat)
        self.assertTrue(event.next_line)
        while event.lines:
            clock.now = event.next_line
            packets += event.poll(combat)
        clock.now = event.next_line
        return packets

    def test_atomic_failure_retains_cache_and_same_instance_retry_commits_once(self):
        for step in (0,5,16,25,40,42,43):
            with self.subTest(step=step):
                event,clock,combat = self.event(step)
                self.assertEqual(self.drain(event,clock,combat),self.expected_packets(event,step))
                store = event.d.store
                live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
                deadline,panel = event.next_line,event.last_panel
                proposals = []

                def fail_replace(source,target):
                    self.assertEqual(target,store.path)
                    self.assertTrue(source.is_file())
                    proposal = json.loads(source.read_bytes())
                    self.assertEqual(proposal['story_opening']['bits'],step+1)
                    self.assertEqual(event.step,step)
                    self.assertEqual(store.path.read_bytes(),raw)
                    proposals.append(dict(step=proposal['story_opening']['bits'],
                        phase=proposal['travel']['instance']['phase']))
                    raise OSError(f'5427-{step}-replace-failed')

                with patch.object(self.legacy,'atomic_replace',side_effect=fail_replace) as write:
                    with self.assertRaisesRegex(OSError,f'5427-{step}-replace-failed'):
                        event.poll(combat)
                write.assert_called_once()
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw)
                self.assertEqual(list(store.path.parent.glob('*.tmp')),[])
                self.assertEqual(event.d.c.npcs.talking,19802)
                cache = dict(deadline=event.next_line,panel=event.last_panel)
                retry = event.poll(combat)
                persisted = json.loads(store.path.read_bytes())
                observation = dict(before_step=step,proposals=proposals,deadline_before=deadline,
                    panel_before=panel,cache_after_failure=cache,after_retry_step=event.step,
                    persisted_after_retry_step=persisted['story_opening']['bits'],
                    persisted_phase=persisted['travel']['instance']['phase'],
                    retry_cues=[struct.unpack_from('>iii',packet,12)[2] for packet in retry],
                    failure_kept_live_and_disk=True,flushed_temporary_removed=True,
                    boundary='原poll/play_due/advance/_commit/原子写方法；小序列化/空成就/空家族事务夹具；无Session、战斗、原服成功回调')
                OBSERVATIONS.append(observation)
                self.assertEqual(cache,dict(deadline=deadline,panel=panel),observation)
                self.assertEqual(retry,[],observation)
                self.assertEqual(event.step,step+1,observation)
                self.assertEqual(persisted['story_opening']['bits'],step+1)
                self.assertEqual(event.last_panel,event.speeches[step][-1][1])
                self.assertEqual(event.next_line,0)
                expected_phase = 'complete' if step==43 else 'active'
                self.assertEqual(persisted['travel']['instance']['phase'],expected_phase)
                for name in ('items','wallets','actor_experience'):
                    self.assertEqual(getattr(store.state,name),getattr(before,name))
                self.assertEqual(store.state.story_opening['receipt'],[])
                self.assertIsNone(event.d.c.npcs.talking)
                event.d.c.instances._leave.assert_not_called()
                combat.assert_not_called()

    def test_original_packets_actor_slots_and_each_deadline(self):
        for step in (0,5,16,25,40,42,43):
            with self.subTest(step=step):
                event,clock,combat = self.event(step)
                raw = event.d.store.path.read_bytes()
                packets = event.poll(combat)
                while True:
                    deadline = event.next_line
                    if deadline>clock.now:
                        clock.now = deadline-.001
                        self.assertEqual(event.poll(combat),[])
                        self.assertEqual(event.step,step)
                        self.assertEqual(event.d.store.path.read_bytes(),raw)
                    clock.now = deadline
                    if not event.lines:
                        break
                    packets += event.poll(combat)
                self.assertEqual(event.poll(combat),[])
                self.assertEqual(event.step,step+1)
                self.assertEqual(packets,self.expected_packets(event,step))
                event.d.c.instances._leave.assert_not_called()
                combat.assert_not_called()

    def test_area_and_visibility_gates_remain_before_dialogue(self):
        for step,slot,hint in ((40,'300074',42616),(43,'300075',42617)):
            with self.subTest(step=step):
                event,_,combat = self.event(step)
                world = event.d.c.npcs
                x,y,layer,radius = event.stage['areas'][slot]
                raw = event.d.store.path.read_bytes()
                packets = []
                for position in ((x+radius+1,y,0,layer),(x,y,0,layer+1)):
                    world.position = position
                    packets += event.poll(combat)
                    self.assertEqual((event.step,event.next_line,event.lines),(step,0,[]))
                    self.assertEqual(event.d.store.path.read_bytes(),raw)
                self.assertEqual(packets,[event.cue(hint)])
                world.position = (x,y,0,layer)
                if step==43:
                    world.visible.remove(world.points['9818']['actor'])
                    self.assertEqual(event.poll(combat),[])
                    self.assertEqual((event.step,event.next_line,event.lines),(step,0,[]))
                    world.visible.add(world.points['9818']['actor'])
                self.assertEqual(event.poll(combat),[event.cue(event.speeches[step][0][1])])
                self.assertEqual(event.step,step)
                combat.assert_not_called()

    def test_exact_patch_preserves_5428_and_commutes_with_queued_recipe(self):
        recipe = json.loads((OUT/'exact_patch.json').read_text('utf8'))
        baseline = (OUT/'baseline/story_hangzhou.py').read_bytes()
        candidate = (OUT/'candidate/story_hangzhou.py').read_bytes()
        old,new = recipe['old'].encode(),recipe['new'].encode()
        self.assertEqual(baseline.count(old),1)
        self.assertEqual(candidate,baseline.replace(old,new,1))
        start,end = recipe['controller_range']
        self.assertEqual(candidate[:start],baseline[:start])
        self.assertEqual(candidate[end:],baseline[end:])
        queued = json.loads((ROOT/recipe['queued_5428_recipe']).read_text('utf8'))
        a,b = queued['old'].encode(),queued['new'].encode()
        combined = candidate.replace(a,b,1)
        self.assertEqual(combined,baseline.replace(a,b,1).replace(old,new,1))
        self.assertEqual(hashlib.sha256(combined).hexdigest(),recipe['combined_5428_5427_sha256'])
        self.assertNotIn(b'\n',candidate.replace(b'\r\n',b''))


if __name__ == '__main__':
    unittest.main()
