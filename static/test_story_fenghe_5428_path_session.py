"""枫荷桥5428终点保存失败：真实临时Store/Session，仅父级顺序执行。"""
import copy,json,os,struct,tempfile,unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('FENGHE_5428_PATH_SESSION_OUT',str(ROOT/'tmp/story_fenghe_5428_path_session_run_parent_20261126')))


def opcode(p):return int.from_bytes(p[4:8],'big')


class Fenghe5428PathSessionChecks(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.environ.get('FENGHE_5428_PATH_SESSION_RUNNER'),'1','Use exclusive run_session_tests.py')
        self.assertTrue(OUT.is_dir())

    def checkpoints(self):
        step=os.environ.get('FENGHE_5428_PATH_CHECKPOINT')
        return (int(step),) if step is not None else (32,34)

    @contextmanager
    def case(self,step):
        from static.test_story_opening import OpeningTests
        from native_dungeon_runtime import MAPS,POLICY
        from native_travel_catalog import tables,transfer_location
        from story_opening import PAID,SCHOOL_PATHS,restore_saved_story
        from static.world_mobs.test_world_mob_runtime import Clock,Terrain
        self.flow=OpeningTests()
        try:
            with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
            f=self.flow
            self.assertTrue(f.fixture.root.is_relative_to(OUT))
            (f.fixture.root/'offline_dungeon_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))))
            f.start(2)
            path=SCHOOL_PATHS[2];s=copy.deepcopy(f.store.state)
            # 单次建立合法未完成检查点；不伪造完成位/击杀，不改等级HP伤害。
            s.story_opening.update(quest=5428,bits=step,route=2,
                receipt=[f"{'a'*32}.{i:064x}" for i in path[:path.index(5428)] if i in PAID])
            self.assertEqual(restore_saved_story(s.story_opening),s.story_opening)
            f.store._commit(s)
            f.session.travel.story_transfer(1031,transfer_location(tables()[1][1031]))
            f.send(0xd47,struct.pack('>III',10010,0,0))
            f.session.dungeon.clock=Clock();f.session.dungeon.terrain=Terrain()
            self.delivered=[]
            yield self.join(step)
        finally:
            self.flow.doCleanups()

    def sample(self):
        x,y,z,layer=self.flow.session.npcs.position
        return dict(position=(x,y,z,layer),physical_position=(x,y,z*2),z_factor=2)

    def join(self,step):
        from story_hangzhou import FengheBridge
        f=self.flow;world=f.session.npcs
        world.position=(203570,179679,500,0)
        with patch.object(world,'_refresh_native_position',self.sample):
            packets=f.session.calendar.force_quick.story.poll()
        self.assertIn(0x3fd,map(opcode,packets))
        f.send(0xd47,struct.pack('>III',10702,0,0))
        e=f.session.dungeon.hangzhou_battle
        self.assertIs(type(e),FengheBridge)
        self.assertEqual((e.spec.quest,e.spec.event,e.spec.done),(5428,14004,35))
        self.assertEqual((e.step,e.path.leg,e.path.finished),(step,1,False))
        self.assertEqual((e.lines,e.next_line),([],0))
        self.assertEqual(f.store.state.travel['instance']['phase'],'active')
        self.assertNotIn(step,e.combat_steps);self.assertLess(step,e.spec.done)
        return e

    def poll(self,e):
        from story_dungeon import YanwuRuntime
        world=self.flow.session.npcs;actor=world.points['9759']['actor']
        world.visible.add(actor);world.height_details.setdefault('9759',dict(z_factor=2))
        with (patch.object(world,'_refresh_native_position',self.sample),
              patch.object(YanwuRuntime,'poll_replies',side_effect=AssertionError('5428 path test entered combat'))):
            packets=e.d.poll_replies()
        self.delivered+=packets
        return packets

    def arrive(self,e):
        import native_purchase_store as purchase
        route=e.stage['li_paths'][int(e.step==34)];step=e.step
        with patch.object(purchase,'_replace_purchase_bytes',wraps=purchase._replace_purchase_bytes) as early:
            for _ in range(64):
                self.poll(e)
                if e.path.leg==len(route):break
                deadlines=[e.d.clock.now+0.001]
                if e.path.ready_at is not None:deadlines.append(e.path.ready_at)
                if e.path.jump_at is not None:deadlines.append(e.path.jump_at)
                if e.path.walk is not None:deadlines.append(e.path.walk.arrival)
                # 只推进时钟到实际路线计时；不写leg/finished/walk/ready_at/jump_at/进度位。
                e.d.clock.now=max(deadlines)
            early.assert_not_called()
        self.assertEqual((e.step,e.path.leg,e.path.finished),(step,len(route),False))
        self.assertTrue(any(opcode(p)==7 for p in self.delivered))
        self.assertFalse(any(opcode(p) in (0x533,0x53d) for p in self.delivered))
        point=self.flow.session.npcs.points['9759']
        self.assertEqual((point['x'],point['y'],point['layer']),(route[-1][0],route[-1][1],route[-1][3]))
        return route

    def fail_save(self,e,route):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        store=self.flow.store;step=e.step;live=store.state;before=copy.deepcopy(live)
        raw=store.path.read_bytes();digest=store.persisted_sha256
        with patch.object(purchase,'_replace_purchase_bytes',side_effect=OSError('5428 terminal atomic failure')) as failed:
            with self.assertRaisesRegex(OSError,'5428 terminal atomic failure'):self.poll(e)
            failed.assert_called_once();self.assertEqual(failed.call_args.args[0],store.path)
            proposal=json.loads(failed.call_args.args[1])
            self.assertEqual(proposal['story_opening']['bits'],step+1)
            self.assertEqual(proposal['travel']['instance']['phase'],'complete' if step==34 else 'active')
        self.assertIs(store.state,live);self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(store.persisted_sha256,digest)
        self.assertEqual((e.step,e.path.leg,e.path.finished),(step,len(route),False))
        self.assertIsNotNone(e.path.ready_at);self.assertIsNone(e.path.walk);self.assertIsNone(e.path.jump_at)
        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state.story_opening,before.story_opening)
        self.assertEqual(store.path.read_bytes(),raw)

    def commit(self,e):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        store=self.flow.store;step=e.step;before=copy.deepcopy(store.state)
        e.d.clock.now+=0.25
        with patch.object(purchase,'_replace_purchase_bytes',wraps=purchase._replace_purchase_bytes) as saved:
            packets=self.poll(e);saved.assert_called_once();self.assertEqual(saved.call_args.args[0],store.path)
        self.assertFalse(any(opcode(p) in (7,0xda3,0x597,0x533,0x53d) for p in packets))
        expected=copy.deepcopy(before);expected.story_opening['bits']+=1
        if step==34:expected.travel['instance']['phase']='complete'
        self.assertEqual(store.state,expected)
        self.assertEqual((e.step,e.path.leg,e.path.finished,e.path.ready_at),(step+1,1,True,None))
        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state.story_opening,expected.story_opening)
        # 提交后立即停在33或35，不播放后续对白/倒计时，不离场、领奖或提交任务。

    def assets(self):
        s=self.flow.store.state
        return copy.deepcopy(dict(story_opening=s.story_opening,wallets=s.wallets,items=s.items,equipped=s.equipped))

    def cold(self,step):
        from build_scene_probe import decode_scene
        from static.world_mobs.test_world_mob_runtime import Clock,Terrain
        f=self.flow;before=self.assets();old_session=f.session;old_store=f.store
        f.session=f.fixture.session=f.fixture.fresh();self.assertIsNot(f.session,old_session)
        f.fixture.login(f.session);packets=f.fixture.select(f.session,f.role)
        location=decode_scene(next(p for p in packets if opcode(p)==0x3fd));self.assertEqual(location['map_id'],10010)
        f.store=f.session.active[2].store;self.assertIsNot(f.store,old_store)
        f.send(0xd47,struct.pack('>III',10010,0,0))
        self.assertEqual(self.assets(),before);self.assertEqual(f.store.state.story_opening['bits'],step)
        f.session.dungeon.clock=Clock();f.session.dungeon.terrain=Terrain();self.delivered=[]
        e=self.join(step);self.assertEqual(self.assets(),before)
        return e

    def record(self,step,**details):
        row=dict(test=self.id(),quest=5428,event=14004,checkpoint=step,real_store=True,real_session=True,
            natural_original_path=True,final_step=self.flow.store.state.story_opening['bits'],
            final_phase=self.flow.store.state.travel['instance']['phase'],
            combat_callback_entered=False,post_commit_poll=False,**details)
        (OUT/f'{self._testMethodName}_step{step}.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_failed_terminal_save_immediate_retry_commits_once_without_rewalk(self):
        for step in self.checkpoints():
            with self.subTest(step=step),self.case(step) as e:
                route=self.arrive(e);self.fail_save(e,route);self.commit(e)
                self.record(step,failed_disk_state_arrival_preserved=True,retry_replaces=1,replayed_walk_packets=0)

    def test_failed_checkpoint_cold_session_rebuilds_original_path_then_commits(self):
        for step in self.checkpoints():
            with self.subTest(step=step),self.case(step) as e:
                route=self.arrive(e);self.fail_save(e,route);resumed=self.cold(step)
                self.assertIsNot(resumed,e);self.arrive(resumed);self.commit(resumed)
                self.record(step,new_session=True,receipts_assets_progress_preserved_on_reentry=True,retry_replaces=1)


if __name__=='__main__':unittest.main()
