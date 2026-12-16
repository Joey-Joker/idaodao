"""云海原飞行与落地对白保存失败重试；隔离30609零计数入口。"""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from build_scene_probe import decode_scene
import story_opening as main
from story_places import CLOUD_LANDING
from static import test_story_opening as support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_zhenwu_cloud_dialogue_recovery_20261126'


class ZhenwuCloudDialogueRecoveryTests(unittest.TestCase):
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
        path = main.story_path(30609)
        state.story_opening.update(quest=30609,bits=0,receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(30609)] if qid in main.PAID])
        self.flow.store._commit(state)
        school = main.SCHOOLS[0]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.load(10007)
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.d.clock = self.clock = Clock()
        self.clock.now = 100.
        npc = self.flow.meet(7,[1011800500])
        self.assertIn(0x3fd,map(op,self.answer(npc,1011800501)))
        self.load(13701)
        self.event = self.d.school_event
        self.assertEqual(self.event.step,0)
        npc = self.flow.meet(433,[1011806500])
        self.answer(npc,1011806501)
        self.assertEqual(self.event.step,1)

    def load(self,map_id):
        return self.flow.send(0xd47,struct.pack('>III',map_id,0,0))

    def answer(self,npc,function):
        return self.flow.send(0x151a,struct.pack('>QiI',npc,function,0))

    def play_to_commit(self,step,first_cue):
        self.assertEqual(self.event.step,step)
        packets = self.d.poll_replies()
        self.assertTrue(self.event.next_line)
        self.assertIn(self.event.cue(first_cue),packets)
        while self.event.lines:
            self.clock.now = self.event.next_line
            packets += self.d.poll_replies()
        self.clock.now = self.event.next_line
        self.assertEqual(self.event.step,step)
        return self.event.next_line

    def fail_then_retry(self,step,deadline,first_cue):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('cloud dialogue save')) as write:
            with self.assertRaises(OSError):
                self.d.poll_replies()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertEqual(self.event.step,step)
        self.assertEqual(self.event.next_line,deadline)
        packets = self.d.poll_replies()
        self.assertEqual((self.event.step,self.event.next_line),(step+1,0))
        self.assertNotIn(self.event.cue(first_cue),packets)
        for name in ('items','equipped','wallets','actor_experience'):
            self.assertEqual(getattr(store.state,name),getattr(before,name),name)
        self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
        return packets

    def test_flight_and_disciple_dialogue_retries_preserve_transfer_and_single_reward(self):
        prepare = (3807,3801,4014)[self.flow.session.profile['_role_gender']]
        deadline = self.play_to_commit(1,prepare)
        self.assertIn(0x3fd,map(op,self.fail_then_retry(1,deadline,prepare)))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'],13701)
        self.load(13701)
        self.event = self.d.school_event
        self.assertEqual(self.event.step,2)
        self.world.position = CLOUD_LANDING['x'],CLOUD_LANDING['y'],500,0
        self.world.visible.update(p['actor'] for _,p in self.world._nearby())
        deadline = self.play_to_commit(2,3059)
        self.fail_then_retry(2,deadline,3059)
        self.assertIn(0x3fd,map(op,self.d.poll_replies()))
        self.load(10007)
        before = copy.deepcopy(self.flow.store.state)
        self.flow.submit(30609)
        self.flow.submit(30609,-1)
        state = self.flow.store.state
        self.assertEqual(state.wallets['bound_silver'],before.wallets['bound_silver']+50)
        self.assertEqual(sum(i.template_id==6503002 and bool(i.flags&1) for i in state.items),1)
        self.assertEqual(state.story_opening['quest'],30610)
        rewarded = copy.deepcopy(state)
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session,self.flow.role)
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.flow.store = self.flow.session.active[2].store
        self.load(scene['map_id'])
        self.flow.submit(30609,-1)
        for name in ('items','equipped','wallets','actor_experience','story_opening'):
            self.assertEqual(getattr(self.flow.store.state,name),getattr(rewarded,name),name)


if __name__=='__main__':
    unittest.main()
