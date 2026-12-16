"""开元道场首段实际对白的保存失败重试；入口为隔离角色检查点。"""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from build_scene_probe import decode_scene
import story_opening as main
import quest_protocol as quest
from static import test_story_opening as support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock,Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_zhenwu_dojo_dialogue_recovery_20261126'


class ZhenwuDojoDialogueRecoveryTests(unittest.TestCase):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        self.flow = support.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.addCleanup(lambda:self.flow.session.close())
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(0)
        state = copy.deepcopy(self.flow.store.state)
        path = main.story_path(31243)
        state.story_opening.update(quest=31243,bits=0,receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(31243)] if qid in main.PAID])
        self.flow.store._commit(state)
        school = main.SCHOOLS[0]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10007,0,0))
        self.clock = Clock()
        self.clock.now = 100.
        self.bind()
        self.at(252379,302555,1)
        self.assertIn(quest.EVENT_NOTIFY,map(op,self.flow.session.calendar.force_quick.story.poll()))
        self.flow.submit(31243)
        self.assertEqual(self.flow.store.state.story_opening['quest'],31241)
        self.at(247710,306051)
        self.assertIn(0x3fd,map(op,self.flow.session.calendar.force_quick.story.poll()))
        self.flow.send(0xd47,struct.pack('>III',13700,0,0))
        self.event = self.d.school_event
        self.assertEqual(self.event.step,0)

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.d.clock = self.clock
        self.d.terrain = self.terrain = Terrain()
        self.enterContext(patch.object(self.world,'_refresh_native_position',self.sample))
        self.enterContext(patch.object(self.terrain,'player_sample',self.sample))

    def sample(self,*_):
        return dict(position=self.world.position,physical_position=self.terrain.pos[:3],z_factor=2)

    def at(self,x,y,layer=0):
        self.terrain.pos = x,y,1000,layer
        self.world.position = x,y,500,layer

    def dialogue_to_commit(self):
        self.at(247623,303557)
        self.world.visible.update(p['actor'] for _,p in self.world._nearby())
        packets = self.d.poll_replies()
        self.assertTrue(self.event.next_line)
        self.assertIn(self.event.cue(2055),packets)
        while self.event.lines:
            self.clock.now = self.event.next_line
            packets += self.d.poll_replies()
        self.clock.now = self.event.next_line
        self.assertEqual(self.event.step,0)
        return self.event.next_line

    def test_failed_final_dialogue_save_keeps_deadline_then_retries_without_first_cue(self):
        deadline = self.dialogue_to_commit()
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('dojo dialogue save')) as write:
            with self.assertRaises(OSError):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertEqual(self.event.step,0)
        self.assertEqual(self.event.next_line,deadline)
        packets = self.d.poll_replies()
        self.assertEqual((self.event.step,self.event.next_line),(1,0))
        self.assertNotIn(self.event.cue(2055),packets)
        self.assertEqual(store.state.story_opening['bits'],1)
        for name in ('items','equipped','wallets','actor_experience'):
            self.assertEqual(getattr(store.state,name),getattr(before,name),name)
        self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.flow.submit(31241,-1)
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session,self.flow.role)
        self.flow.store = self.flow.session.active[2].store
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],10007)
        self.flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.assertIsNone(self.flow.store.state.travel['instance'])
        self.bind()
        self.at(247710,306051)
        self.assertIn(0x3fd,map(op,self.flow.session.calendar.force_quick.story.poll()))
        self.flow.send(0xd47,struct.pack('>III',13700,0,0))
        self.event = self.d.school_event
        self.assertEqual((self.event.step,self.d.index),(1,0))
        self.assertEqual(self.event.next_line,0)
        self.assertEqual(self.d.rows[0]['template_id'],20118001)
        for name in ('items','equipped','wallets','actor_experience'):
            self.assertEqual(getattr(self.flow.store.state,name),getattr(before,name),name)
        self.flow.submit(31241,-1)


if __name__=='__main__':
    unittest.main()
