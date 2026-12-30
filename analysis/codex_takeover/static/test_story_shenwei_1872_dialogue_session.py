"""1872六个合法未完成检查点的真实Store/Session；仅父级顺序执行。"""
import copy
from contextlib import contextmanager
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('SHENWEI_1872_SESSION_OUT',str(ROOT/'tmp/story_shenwei_1872_dialogue_session_run_parent_20261126')))
STEPS=(0,8,10,12,19,25)
CUES={0:[12295,285],8:[483],10:[13356,13364],12:[13409,13407],19:[755],25:[12114,1034,10136]}


def opcode(p):return int.from_bytes(p[4:8],'big')
def cues(ps):return [struct.unpack_from('>i',p,20)[0] for p in ps if opcode(p)==0x138D]


class Shenwei1872DialogueSessionChecks(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.environ.get('SHENWEI_1872_SESSION_RUNNER'),'1','Use exclusive run_session_tests.py')
        self.assertTrue(OUT.is_dir())

    def checkpoints(self):
        value=os.environ.get('SHENWEI_1872_CHECKPOINT')
        return (int(value),) if value is not None else STEPS

    @contextmanager
    def case(self,step):
        from static.test_story_opening import OpeningTests
        from story_opening import restore_saved_story
        self.flow=OpeningTests()
        try:
            with patch.object(tempfile,'tempdir',str(OUT)):
                self.flow.setUp()
            self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
            self.flow.prepare_shenwei_camp(step,1872)
            self.assertEqual(restore_saved_story(self.flow.store.state.story_opening),self.flow.store.state.story_opening)
            self.delivered=[]
            yield self.join(step)
        finally:
            self.flow.doCleanups()

    def join(self,step):
        from story_shenwei import YangjiaAssault
        flow=self.flow
        npc=flow.meet(20,[1010201700])
        packets=flow.send(0x151a,struct.pack('>QiI',npc,1010201700,0))
        self.assertIn(0x3fd,map(opcode,packets))
        packets+=flow.send(0xd47,struct.pack('>III',10304,0,0))
        e=flow.session.dungeon.school_event
        self.assertIs(type(e),YangjiaAssault)
        self.assertEqual((e.spec.quest,e.spec.event,e.spec.done),(1872,15006,26))
        self.assertEqual((e.step,e.lines,e.next_line),(step,[],0))
        self.assertNotIn(step,e.combat_steps);self.assertLess(step,e.spec.done)
        self.assertEqual(flow.store.state.travel['instance']['phase'],'active')
        self.assertEqual(flow.store.state.story_opening['quest'],1872)
        self.assertFalse(any(c in CUES[step] for c in cues(packets)))
        return e

    def poll(self,e):
        from story_dungeon import YanwuRuntime
        world=self.flow.session.npcs
        for track in e.marches.values():
            for slot in track.routes:
                world.visible.add(world.points[slot]['actor'])
                world.height_details.setdefault(slot,dict(z_factor=2))
        # 使用真实StoryDungeon.poll_replies；战斗回调一旦进入即失败，不生成/击杀任何敌人。
        with patch.object(YanwuRuntime,'poll_replies',side_effect=AssertionError('1872 test crossed combat boundary')):
            packets=e.d.poll_replies()
        self.delivered+=packets
        return packets

    def play(self,e):
        step=e.step
        self.assertEqual((e.lines,e.next_line),([],0))
        self.poll(e)
        for _ in range(4):
            if not e.lines:break
            # 只推进测试时钟到实际deadline，不写lines/next_line/step。
            e.d.clock.now=e.next_line
            self.poll(e)
        self.assertEqual(e.lines,[]);self.assertEqual(e.step,step)
        actual=[c for c in cues(self.delivered) if c in CUES[step]]
        self.assertEqual(actual,CUES[step])
        self.assertEqual(sum(opcode(p)==0x1343 for p in self.delivered),int(step==10))
        self.assertFalse(any(opcode(p) in (0x533,0x53d) for p in self.delivered))
        deadline=e.next_line
        self.assertGreater(deadline,e.d.clock.now)
        import native_purchase_store as purchase
        e.d.clock.now=deadline-0.001
        with patch.object(purchase,'_replace_purchase_bytes',wraps=purchase._replace_purchase_bytes) as early:
            self.poll(e);early.assert_not_called()
        self.assertEqual((e.step,e.next_line),(step,deadline))
        return deadline

    def fail_save(self,e,deadline):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        e.d.clock.now=deadline
        store=self.flow.store;live=store.state;before=copy.deepcopy(live)
        raw=store.path.read_bytes();digest=store.persisted_sha256;lines=e.lines;step=e.step
        with patch.object(purchase,'_replace_purchase_bytes',side_effect=OSError('1872 dialogue atomic failure')) as failed:
            with self.assertRaisesRegex(OSError,'1872 dialogue atomic failure'):self.poll(e)
            failed.assert_called_once();self.assertEqual(failed.call_args.args[0],store.path)
            proposed=json.loads(failed.call_args.args[1])
            self.assertEqual(proposed['story_opening']['bits'],step+1)
            self.assertEqual(proposed['travel']['instance']['phase'],'complete' if step==25 else 'active')
        self.assertIs(store.state,live);self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(store.persisted_sha256,digest)
        self.assertIs(e.lines,lines);self.assertEqual((e.step,e.lines,e.next_line),(step,[],deadline))
        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state.story_opening,before.story_opening)
        self.assertEqual(store.path.read_bytes(),raw)

    def commit(self,e):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        store=self.flow.store;before=copy.deepcopy(store.state);step=e.step;delivered=list(self.delivered)
        e.d.clock.now=max(e.d.clock.now,e.next_line)+0.75
        with patch.object(purchase,'_replace_purchase_bytes',wraps=purchase._replace_purchase_bytes) as saved:
            packets=self.poll(e);saved.assert_called_once()
            self.assertEqual(saved.call_args.args[0],store.path)
        self.assertFalse(any(c in CUES[step] for c in cues(packets)))
        self.assertFalse(any(opcode(p) in (0x1343,0x533,0x53d) for p in packets))
        expected=copy.deepcopy(before);expected.story_opening['bits']+=1
        if step==25:expected.travel['instance']['phase']='complete'
        self.assertEqual(store.state,expected)
        self.assertEqual((e.step,e.lines,e.next_line),(step+1,[],0))
        loaded=PurchaseStore(store.path,store.actor,store.policies)
        self.assertEqual(loaded.state.story_opening,expected.story_opening)
        self.assertEqual(loaded.state.travel['instance']['phase'],expected.travel['instance']['phase'])
        self.assertEqual([c for c in cues(delivered) if c in CUES[step]],CUES[step])
        # 提交后立即停止；不poll下一战斗step，也不执行26的离场/任务提交。

    def assets(self):
        s=self.flow.store.state
        return copy.deepcopy(dict(story_opening=s.story_opening,wallets=s.wallets,items=s.items,equipped=s.equipped))

    def cold(self,step):
        from build_scene_probe import decode_scene
        from static.world_mobs.test_world_mob_runtime import Clock,Terrain
        flow=self.flow;before=self.assets();old_session=flow.session;old_store=flow.store
        flow.session=flow.fixture.session=flow.fixture.fresh()
        self.assertIsNot(flow.session,old_session)
        flow.fixture.login(flow.session);packets=flow.fixture.select(flow.session,flow.role)
        loc=decode_scene(next(p for p in packets if opcode(p)==0x3fd));self.assertEqual(loc['map_id'],10004)
        flow.store=flow.session.active[2].store;self.assertIsNot(flow.store,old_store)
        flow.send(0xd47,struct.pack('>III',10004,0,0))
        self.assertEqual(self.assets(),before);self.assertEqual(flow.store.state.story_opening['bits'],step)
        flow.session.dungeon.clock=Clock();flow.session.dungeon.terrain=Terrain()
        self.delivered=[];e=self.join(step);self.assertEqual(self.assets(),before)
        return e

    def record(self,step,**details):
        s=self.flow.store.state
        row=dict(test=self.id(),checkpoint=step,quest=1872,parent=1927,event=15006,
            real_store=True,real_session=True,natural_dialogue=True,expected_cues=CUES[step],
            final_step=s.story_opening['bits'],final_phase=s.travel['instance']['phase'],
            no_combat_callback=True,no_post_commit_poll=True,**details)
        (OUT/f'{self._testMethodName}_step{step}.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_atomic_failure_retry_once_without_replay_all_six(self):
        for step in self.checkpoints():
            with self.subTest(step=step),self.case(step) as e:
                due=self.play(e);self.fail_save(e,due);self.commit(e)
                self.record(step,failed_state_disk_timer_unchanged=True,successful_replaces=1,cue_replay=False)

    def test_failed_checkpoint_cold_session_naturally_replays_then_commits_all_six(self):
        for step in self.checkpoints():
            with self.subTest(step=step),self.case(step) as e:
                due=self.play(e);self.fail_save(e,due)
                warm=[c for c in cues(self.delivered) if c in CUES[step]]
                resumed=self.cold(step);self.assertIsNot(e,resumed)
                self.play(resumed);self.commit(resumed)
                self.record(step,warm_cues=warm,cold_cues=CUES[step],new_session=True,successful_replaces=1)


if __name__=='__main__':unittest.main()
