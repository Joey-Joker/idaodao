"""5453对白保存恢复：真实方法切片与小文件，不创建完整Store/Session。"""
import ast
import copy
import hashlib
import json
from math import hypot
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
OUT = ROOT/'tmp/story_tangmen_5453_swordforge_retry_20261126'
CHECKPOINTS = (0,1,2,18,49,51)
OBSERVATIONS = []
# (原时长, (cue, 原NPC实例槽；0表示全局事件))；只列非终局对白。
SCHEDULES = {
    0:((4.8,((9869,0),(65,0))),(5,((1843,0),)),(5,((1844,0),)),(4,((75,10004),)),
       (4,((1849,0),(79,0))),(5,((84,10004),)),(8,((89,0),)),(6,((95,10004),)),
       (5,((100,0),)),(3,((105,10004),)),(5,((110,10005),)),(5,((124,0),)),
       (4,((129,10005),(9895,10005))),(4,((138,0),)),(4,((143,10005),)),
       (3,((1860,0),(8195,10005))),(.5,((1863,0),))),
    1:((5,((3130,10005),(32,0))),),
    2:((2,((2266,0),)),(5,((3355,10039),)),(8,((2294,0),(2298,0),(3154,10008))),
       (7,((7306,0),(2316,0))),(6,((2320,0),(9733,10008)))),
    18:((6,((9743,10039),)),(4,((9747,10038),))),
    49:((1.8,((9854,0),)),(2,((9810,0),(9813,10039))),(4,((9819,10036),)),
        (2,((9821,0),(9826,10036))),(5.6,((9832,10039),)),(5.6,((9837,10036),)),
        (2,((3285,10039),)),(1.4,((8122,10038),(8126,0))),(6,((3291,10036),)),
        (5,((3297,0),)),(4.5,((3303,10036),)),(.5,((3313,0),))),
    51:((1.8,((3051,0),)),),
}


class SwordForgeSliceStore(SliceStore):
    pass


class Tangmen5453SwordForgeRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get('STORY_5453_SOURCE',str(OUT/'candidate/story_sword_forge.py')))
        cls.legacy = ModuleType('native_inventory_store')
        vars(cls.legacy).update(os=os,time=time)
        inventory = OUT/'support/native_inventory_store.py'
        tree = ast.parse(inventory.read_bytes())
        cls.legacy.ATOMIC_REPLACE_BACKOFF = ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id == 'ATOMIC_REPLACE_BACKOFF' for t in n.targets)))
        source_nodes(inventory,('SaveError','no_duplicate_keys','_sharing_violation','atomic_replace'),vars(cls.legacy))
        cls.purchase = ModuleType('native_purchase_store')
        ns = vars(cls.purchase)
        ns.update(copy=copy,hashlib=hashlib,Path=Path,tempfile=tempfile,os=os,legacy=cls.legacy,
            MAX_BYTES=2*1024*1024,purchase_save_guard=threading.RLock(),_recover_family_save=Mock(return_value=None))
        path = OUT/'support/native_purchase_store.py'
        tree = source_nodes(path,('PurchaseError','_read_purchase_bytes','_save_digest','_replace_purchase_bytes'),ns)
        store = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name == 'PurchaseStore')
        method = next(n for n in store.body if isinstance(n,ast.FunctionDef) and n.name == '_commit')
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(path),'exec'),ns)
        SwordForgeSliceStore._commit = ns['_commit']
        cls.duel = ModuleType('achievement_duel_store')
        vars(cls.duel).update(json=json,re=re,os=os)
        path = OUT/'support/achievement_duel_store.py'
        for n in ast.parse(path.read_bytes()).body:
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('OUTBOX_FILE','MAX_PENDING') for t in n.targets):
                exec(compile(ast.Module(body=[n],type_ignores=[]),str(path),'exec'),vars(cls.duel))
        source_nodes(path,('_save_name','_decode_outbox','prepare'),vars(cls.duel))
        cls.duel.begin = cls.duel.finish = Mock(side_effect=AssertionError('无切磋事务'))
        places = ast.parse((OUT/'support/story_places.py').read_bytes())
        call = next(n.value for n in places.body if isinstance(n,ast.Assign) and any(
            isinstance(t,ast.Name) and t.id == 'SWORD_FORGE' for t in n.targets))
        args = [ast.literal_eval(a) for a in call.args]
        assert args == [5453,503306,14006,10010,14006,80090,54]
        cls.spec = SimpleNamespace(quest=args[0],event=args[2],done=args[6])
        cls.ns = dict(copy=copy,hypot=hypot,build_generic_event=build_generic_event,build_system_chat=build_system_chat,
            ScenePath=Mock(side_effect=AssertionError('不执行移动')),SWORD_FORGE=cls.spec)
        source_nodes(OUT/'support/story_dialogue.py',('SceneDialogue',),cls.ns)
        source_nodes(OUT/'support/story_hangzhou.py',('HangzhouEncounter',),cls.ns)
        source_nodes(cls.source,('SwordForge',),cls.ns)
        cls.stage = json.loads((OUT/'support/story_hangzhou.json').read_text('utf8'))['5453']

    def setUp(self):
        achievements = ModuleType('achievement_events')
        achievements.record_changes = Mock()
        achievements.record_player_duel_result = Mock(side_effect=AssertionError('无切磋结果'))
        patcher = patch.dict(sys.modules,dict(achievement_events=achievements,achievement_duel_store=self.duel,
            native_purchase_store=self.purchase,native_inventory_store=self.legacy))
        patcher.start()
        self.addCleanup(patcher.stop)

    def event(self, step):
        self.assertIn(step,CHECKPOINTS)
        (OUT/'light_runs').mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix=f'dialogue-{step}-',dir=OUT/'light_runs')
        self.addCleanup(temporary.cleanup)
        store = SwordForgeSliceStore()
        store.path = Path(temporary.name)/'controller-fixture.json'
        store.actor,store.social_revision,store._noop_commit_eligible = 42,0,False
        store._duel_recovery_enabled,store.wall_clock = True,lambda:1000
        store.state = SimpleNamespace(story_opening=dict(quest=5453,bits=step,route=4,receipt=[]),
            travel=dict(pending=None,instance=dict(phase='active')),powers=[[1]],_social_revision=0,
            children=dict(skills=dict(request_ids=[])),achievements={},items=[],wallets={},actor_experience={})
        raw = store._serialize(store.state)
        self.purchase._replace_purchase_bytes(store.path,raw)
        store.persisted_sha256 = hashlib.sha256(raw).hexdigest()
        world = SimpleNamespace(points={str(r['instance_id']):dict(actor=r['instance_id']+10000,
            **r['position'],layer=r['layer']) for r in self.stage['scene_npcs']['npcs']},
            visible={r['instance_id']+10000 for r in self.stage['scene_npcs']['npcs']},
            talking=20005 if step == 1 else None,interaction_point=Mock(return_value=True))
        clock = SimpleNamespace(now=100.)
        xy = (314146,178579) if step == 0 else (307027,173035)
        sample = ((*xy,1000,0),(*xy,500,0))
        instances = SimpleNamespace(_leave=Mock(side_effect=AssertionError('不执行离场/完成')))
        dungeon = SimpleNamespace(store=store,clock=lambda:clock.now,instance=17,
            _sample=Mock(return_value=sample),c=SimpleNamespace(npcs=world,instances=instances))
        event = self.ns['SwordForge'].__new__(self.ns['SwordForge'])
        self.ns['SceneDialogue'].__init__(event,dungeon,self.spec)
        # 合法提示已显示边界；专门的门槛测试另从shown=None覆盖一次提示。
        event.stage,event.shown,event.last_panel = self.stage,step,None
        event.walk = SimpleNamespace(poll=Mock(side_effect=AssertionError('不执行燕南飞移动')))
        combat = Mock(side_effect=AssertionError('不执行战斗'))
        return event,clock,combat

    def expected(self, event, step):
        return [event.cue(cue,event.d.c.npcs.points[str(slot)]['actor'] if slot else 0)
            for _,group in SCHEDULES[step] for cue,slot in group]

    def drain(self, event, clock, combat):
        packets = event.poll(combat)
        self.assertTrue(event.next_line)
        while event.lines:
            clock.now = event.next_line
            packets += event.poll(combat)
        clock.now = event.next_line
        return packets

    def test_real_atomic_failure_then_same_instance_retry_does_not_replay(self):
        for step in CHECKPOINTS:
            with self.subTest(step=step):
                event,clock,combat = self.event(step)
                self.assertEqual(self.drain(event,clock,combat),self.expected(event,step))
                store = event.d.store
                live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
                cache = (event.next_line,copy.deepcopy(event.lines),event.shown)
                proposals = []

                def fail(source,target):
                    self.assertEqual(Path(target),store.path)
                    proposed = json.loads(Path(source).read_bytes())
                    self.assertEqual(proposed['story_opening']['bits'],step+1)
                    self.assertEqual(proposed['travel']['instance']['phase'],'active')
                    self.assertEqual(event.step,step)
                    self.assertEqual(store.path.read_bytes(),raw)
                    proposals.append(step+1)
                    raise OSError(f'5453-{step}-replace-failed')

                with patch.object(os,'fsync',wraps=os.fsync) as sync:
                    with patch.object(self.legacy,'atomic_replace',side_effect=fail) as write:
                        with self.assertRaisesRegex(OSError,f'5453-{step}-replace-failed'):
                            event.poll(combat)
                sync.assert_called_once()
                write.assert_called_once()
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertEqual(store.path.read_bytes(),raw)
                self.assertEqual(store.persisted_sha256,hashlib.sha256(raw).hexdigest())
                self.assertEqual(list(store.path.parent.glob('*.tmp')),[])
                retained = (event.next_line,copy.deepcopy(event.lines),event.shown)
                with patch.object(self.legacy,'atomic_replace',wraps=self.legacy.atomic_replace) as retry_write:
                    retry = event.poll(combat)
                persisted = json.loads(store.path.read_bytes())
                observation = dict(before_step=step,proposals=proposals,cache_before=cache,cache_after_failure=retained,
                    after_retry_step=event.step,persisted_bits=persisted['story_opening']['bits'],
                    retry_cues=[struct.unpack_from('>iii',p,12)[2] for p in retry],retry_disk_replacements=retry_write.call_count,
                    failure_kept_live_and_disk=True,fsync_then_injected_failure=True,temporary_cleaned=True)
                OBSERVATIONS.append(observation)
                self.assertEqual(retained,cache,observation)
                self.assertEqual(retry,[],observation)
                self.assertEqual((event.step,persisted['story_opening']['bits']),(step+1,step+1))
                retry_write.assert_called_once()
                self.assertEqual(event.next_line,0)
                self.assertIsNone(event.d.c.npcs.talking)
                expected = copy.deepcopy(vars(before))
                expected['story_opening']['bits'] = step+1
                self.assertEqual(persisted,expected)
                self.assertLess(event.step,event.spec.done)
                combat.assert_not_called()
                event.walk.poll.assert_not_called()
                event.d.c.instances._leave.assert_not_called()

    def test_original_packets_speakers_and_deadlines_unchanged(self):
        for step in CHECKPOINTS:
            with self.subTest(step=step):
                event,clock,combat = self.event(step)
                raw,packets = event.d.store.path.read_bytes(),[]
                for duration,_ in SCHEDULES[step]:
                    now = clock.now
                    packets += event.poll(combat)
                    self.assertAlmostEqual(event.next_line,now+duration)
                    clock.now = event.next_line-.001
                    self.assertEqual(event.poll(combat),[])
                    self.assertEqual(event.step,step)
                    self.assertEqual(event.d.store.path.read_bytes(),raw)
                    clock.now = event.next_line
                self.assertEqual(event.poll(combat),[])
                self.assertEqual(packets,self.expected(event,step))
                self.assertEqual(event.step,step+1)
                combat.assert_not_called()

    def test_pending_area_layer_speaker_and_interaction_gates(self):
        for step in (0,1,2,51):
            with self.subTest(step=step):
                event,_,combat = self.event(step)
                event.shown = None
                raw = event.d.store.path.read_bytes()
                event.d.store.state.travel['pending'] = {'fixture':True}
                self.assertEqual(event.poll(combat),[])
                event.d.store.state.travel['pending'] = None
                self.assertEqual(event.poll(combat),[build_system_chat('【淬剑之殇】'+event.hints[step],server_time=1000)])
                self.assertEqual(event.poll(combat),[self.expected(event,step)[0]] if step == 51 else
                    self.expected(event,step)[:2] if step in (0,1) else self.expected(event,step)[:1])
                self.assertEqual(event.d.store.path.read_bytes(),raw)
                combat.assert_not_called()
        for step in (0,2,51):
            event,_,combat = self.event(step)
            good = event.d._sample.return_value
            for wrong in (None,((0,0,1000,0),(0,0,500,0)),((*good[0][:3],1),(*good[1][:3],1))):
                event.d._sample.return_value = wrong
                self.assertEqual(event.poll(combat),[])
                self.assertEqual(event.next_line,0)
            event.d._sample.return_value = good
            slot = {0:'10004',2:'10039',51:'10037'}[step]
            actor = event.d.c.npcs.points[slot]['actor']
            event.d.c.npcs.visible.remove(actor)
            self.assertEqual(event.poll(combat),[])
            self.assertEqual(event.next_line,0)
        event,_,combat = self.event(1)
        event.d.c.npcs.interaction_point.return_value = False
        self.assertEqual(event.poll(combat),[])
        self.assertEqual(event.next_line,0)

    def test_unique_local_hunk_preserves_all_other_bytes(self):
        recipe = json.loads((OUT/'exact_patch.json').read_text('utf8'))
        baseline,candidate = [(OUT/v/'story_sword_forge.py').read_bytes() for v in ('baseline','candidate')]
        old,new = recipe['old'].encode(),recipe['new'].encode()
        self.assertEqual(baseline.count(old),1)
        self.assertEqual(candidate,baseline.replace(old,new,1))
        start = recipe['offset']
        self.assertEqual((baseline[:start],baseline[start+len(old):]),(candidate[:start],candidate[start+len(new):]))
        self.assertEqual(len(baseline),len(candidate))
        self.assertNotIn(b'\r',baseline+candidate)
        self.assertEqual(hashlib.sha256(candidate).hexdigest(),recipe['candidate_sha256'])


if __name__ == '__main__':
    unittest.main()
