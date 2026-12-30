"""唐门19033零计数起点的实际对白、落盘失败与冷重登；非fresh chain。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import quest_protocol as quest
import story_opening as main
from npc_protocol import build_npc_talk_response
from static.test_career_session_integration import op
from static import test_story_opening as opening_support
from static.world_mobs.test_world_mob_runtime import Clock,Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_27035_recovery_20261126'


class Tangmen27035RecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        self.flow = opening_support.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(4)
        state = copy.deepcopy(self.flow.store.state)
        path = main.story_path(27035)
        # 仅复用既有事件入口夹具；本段完成计数为0，前章奖励未实玩。
        state.story_opening.update(quest=27035,bits=0,receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(27035)] if qid in main.PAID])
        self.flow.store._commit(state)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.clock = Clock()
        self.clock.now = 100.
        self.bind_terrain()
        self.assets = copy.deepcopy(self.flow.store.state)

    def bind_terrain(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.terrain = Terrain()
        self.d.clock = self.world.clock = self.clock
        self.d.terrain = self.world.terrain = self.terrain
        self.flow.session.travel.clock = self.clock

    def visible(self):
        self.clock.now = max(self.clock.now,self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def meet(self,slot,menu=()):
        point = self.world.points[str(slot)]
        self.terrain.pos = point['x'],point['y'],1000,point['layer']
        self.visible()
        self.assertIn(point['actor'],self.world.visible)
        packets = self.flow.send(0xcdc,struct.pack('>Q',point['actor']))
        self.assertIn(build_npc_talk_response(point['actor'],menu,npc_type=1),packets)
        return point['actor']

    def enter(self):
        actor = self.meet(8,(1011600600,))
        packets = self.flow.send(0x151a,struct.pack('>QiI',actor,1011600600,0))
        self.assertIn(0x3fd,map(op,packets))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'],12300)
        packets += self.flow.send(0xd47,struct.pack('>III',12300,0,0))
        self.assertEqual(self.d.school_event.step,self.flow.store.state.story_opening['bits'])
        return self.d.school_event,packets

    def begin(self):
        self.meet(4)
        event = self.d.school_event
        step = event.step
        packets = []
        for _ in range(100):
            self.visible()
            packets += self.d.poll_replies()
            self.assertEqual(event.step,step)
            if event.next_line:
                return packets
            walk = event.walks[step]
            arrival = walk.walk.arrival if walk.walk else 0
            self.clock.now = max(self.clock.now+1,walk.ready_at or 0,walk.jump_at or 0,arrival)
        self.fail(f'原路线未进入对白：step={step}')

    def finish_lines(self):
        event = self.d.school_event
        packets = []
        while event.lines:
            self.clock.now = max(self.clock.now,event.next_line)
            packets += self.d.poll_replies()
        self.clock.now = max(self.clock.now,event.next_line)
        return packets+self.d.poll_replies()

    def assets_unchanged(self):
        for name in ('items','equipped','wallets','actor_experience','powers'):
            self.assertEqual(getattr(self.flow.store.state,name),getattr(self.assets,name),name)
        self.assertEqual(self.flow.store.state.story_opening['receipt'],self.assets.story_opening['receipt'])
        self.flow.submit(27035,-1)

    def cold_reload(self):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session,self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.flow.store = self.flow.session.active[2].store
        self.bind_terrain()
        self.flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.assertEqual(scene['map_id'],10005)
        self.assertIsNone(self.flow.store.state.travel['instance'])
        return packets

    def test_original_children_remaining_zero_and_original_27035_source(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        expected = set(map(int,source['candidate_school_stages_patch']))-set(source['parent_order'])
        self.assertEqual(expected-set(map(int,main.SCHOOLS[4]['stages'])),set())
        self.assertEqual(len(expected),24)
        for parent in source['parent_order']:
            self.assertEqual(main.STAGES[parent],tuple(source['candidate_school_stages_patch'][str(parent)]['children']))
        audit = json.loads((ROOT/'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))
        row = audit['source']['quests']['27035']
        with Path(audit['source']['table']).open('rb') as stream:
            stream.seek(row['offset'])
            raw = stream.read(row['end_offset']-row['offset'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
        self.assertEqual(row['requests'][0]['attributes']['enumGoal'],'QRT_COMPLETE_EVENT')
        self.assertEqual(row['requests'][0]['attributes']['dwGoalParam1'],'19033')

    def test_zero_counter_entry_waits_for_original_interaction_and_real_first_two_dialogues(self):
        event,_ = self.enter()
        for _ in range(3):
            self.clock.now += 100
            self.d.poll_replies()
            self.assertEqual(event.step,0)
        self.begin()
        self.finish_lines()
        self.assertEqual(event.step,1)
        self.assertIsNone(self.world.talking)
        self.begin()
        self.finish_lines()
        self.assertEqual(event.step,2)
        self.assertEqual(self.d.context['phase'],'active')
        self.assertEqual(self.d.context['dead'],[])
        self.assets_unchanged()

    def test_each_opening_dialogue_commit_failure_rolls_back_and_retries_without_replaying_cues(self):
        event,_ = self.enter()
        for step in (0,1):
            self.assertEqual(event.step,step)
            self.begin()
            while event.lines:
                self.clock.now = max(self.clock.now,event.next_line)
                self.d.poll_replies()
            self.clock.now = event.next_line
            live,before,raw = self.flow.store.state,copy.deepcopy(self.flow.store.state),self.flow.store.path.read_bytes()
            old_next_line = event.next_line
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('唐门对白落盘失败')) as write:
                with self.assertRaises(OSError):
                    self.d.poll_replies()
            write.assert_called_once()
            self.assertIs(self.flow.store.state,live)
            self.assertEqual(self.flow.store.state,before)
            self.assertEqual(self.flow.store.path.read_bytes(),raw)
            retained_deadline = event.next_line
            packets = self.d.poll_replies()
            _,first_cue,slot = event.dialogue_cues[step][0]
            actor = self.world.points[slot]['actor'] if slot else 0
            first_cue_replayed = event.cue(first_cue,actor) in packets
            observed = dict(step_before=step,retry_step=event.step,deadline_before=old_next_line,
                            deadline_after_failure=retained_deadline,first_cue_replayed=first_cue_replayed)
            self.assertEqual(event.step,step+1,observed)
            self.assertEqual(retained_deadline,old_next_line)
            self.assertFalse(first_cue_replayed)
            for _,cue,slot in event.dialogue_cues[step]:
                actor = self.world.points[slot]['actor'] if slot else 0
                self.assertNotIn(event.cue(cue,actor),packets)
        self.assets_unchanged()

    def test_cold_relogin_mid_dialogue_reenters_unfinished_scene_and_then_preserves_committed_step(self):
        event,_ = self.enter()
        self.begin()
        self.assertGreater(len(event.lines),0)
        self.assertEqual(event.step,0)
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'],0)
        event,_ = self.enter()
        self.assertEqual(event.step,0)
        self.begin()
        self.finish_lines()
        self.assertEqual(event.step,1)
        self.cold_reload()
        self.assertEqual(self.flow.store.state.story_opening['bits'],1)
        event,_ = self.enter()
        self.assertEqual(event.step,1)
        self.begin()
        self.finish_lines()
        self.assertEqual(event.step,2)
        self.assertEqual(self.d.context['phase'],'active')
        self.assertEqual(self.d.context['dead'],[])
        self.assets_unchanged()


if __name__=='__main__':
    unittest.main()
