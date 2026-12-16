"""唐门5421零计数入口连续到枫荷桥；原请求故障恢复，非fresh chain。"""
import copy
import json
from pathlib import Path
import random
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

import native_purchase_store
import quest_protocol as q
import story_opening as main
from npc_protocol import build_npc_talk_response
from static import test_story_opening as opening_support
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_hangzhou_5428_recovery_20261126'


class TangmenHangzhou5428RecoveryTests(unittest.TestCase):
    def setUp(self):
        (OUT/'runs').mkdir(parents=True, exist_ok=True)
        self.observed = []
        self.flow = opening_support.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.addCleanup(self.record)
        self.flow.use_expanded_dungeon_rules()
        self.clock = Clock()
        self.clock.now = 100.

    def record(self):
        path = OUT/'runs'/f'{self._testMethodName}_{time.time_ns()}.json'
        path.write_text(json.dumps(dict(test=self.id(),observations=self.observed,
            fixture_root=str(self.flow.fixture.root),
            boundary='唯一5421 bits=0/route=4及前章receipt入口；后续无完成位注入，不执行5409，非fresh chain。'),
            ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        print('OBSERVATIONS', path)

    def bind(self):
        self.d = self.flow.session.dungeon
        self.world = self.flow.session.npcs
        self.story = self.flow.session.calendar.force_quick.story
        self.skills = self.flow.session.active[0]
        self.d.clock = self.world.clock = self.clock
        self.skills.clock = self.skills.entry_skills.clock = self.clock
        self.flow.session.travel.clock = self.clock
        self.d.rng = random.Random(0)
        self.d.terrain = Terrain()
        self.world.terrain = self.terrain = Terrain()

    def start(self):
        from native_travel_catalog import tables,transfer_location
        self.flow.start(4)
        route = main.story_path(5421,4)
        self.assertEqual(route[route.index(5409):route.index(5428)+1],(5409,5421,5428))
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening.update(quest=5421,bits=0,route=4,receipt=[
            f"{'a'*32}.{prior:064x}" for prior in route[:route.index(5421)] if prior in main.PAID])
        self.flow.store._commit(state)
        self.flow.session.travel.story_transfer(1031,transfer_location(tables()[1][1031]))
        self.load(10010)
        self.bind()

    def load(self, mid):
        return self.flow.send(0xd47,struct.pack('>III',mid,0,0))

    def stand(self, slot, layer=None):
        point = self.world.points[str(slot)]
        self.terrain.pos = (point['x'],point['y'],1000,point['layer'] if layer is None else layer)
        self.clock.now = max(self.clock.now,self.world.retry_at)
        self.world.poll_replies()
        if self.world.pending:
            self.terrain.complete()
            self.world.poll_replies()

    def meet(self, slot):
        self.stand(slot)
        actor = self.world.points[str(slot)]['actor']
        self.assertIn(actor,self.world.visible)
        self.assertIn(build_npc_talk_response(actor,(),npc_type=1),
            self.flow.send(0xcdc,struct.pack('>Q',actor)))
        return actor

    def assets(self):
        state = self.flow.store.state
        return copy.deepcopy({key:getattr(state,key) for key in
            ('items','equipped','wallets','actor_experience')}) | dict(receipt=copy.deepcopy(state.story_opening['receipt']))

    def failed_write(self, action, marker, raises=False):
        live = self.flow.store.state
        before = copy.deepcopy(live)
        raw = self.flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError(marker)) as write:
            if raises:
                with self.assertRaisesRegex(OSError,marker):
                    action()
            else:
                action()
        write.assert_called_once()
        self.assertIs(self.flow.store.state,live)
        self.assertEqual(self.flow.store.state,before)
        self.assertEqual(self.flow.store.path.read_bytes(),raw)
        self.observed.append(dict(kind='store_failure',marker=marker,state_and_disk_rolled_back=True))

    def cold_reload(self):
        self.flow.session.close()
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        packets = self.flow.fixture.select(self.flow.session,self.flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(packet for packet in packets if op(packet)==0x3fd))
        self.assertEqual(scene['map_id'],10010)
        self.flow.store = self.flow.session.active[2].store
        self.bind()
        self.load(10010)

    def enter_bridge(self):
        self.terrain.pos = (203570,179679,1000,1)
        self.assertNotIn(0x3fd,map(op,self.story.poll()))
        self.terrain.pos = (203570,179679,1000,0)
        self.assertIn(0x3fd,map(op,self.story.poll()))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'],10702)
        packets = self.load(10702)
        event = self.d.hangzhou_battle
        self.assertEqual(event.spec.event,14004)
        return event,packets

    def dialogue_retry(self, event):
        step = event.step
        self.assertIn(step,(0,26,33))
        packets = self.d.poll_replies()
        self.assertTrue(event.next_line)
        while event.lines:
            self.clock.now = max(self.clock.now+.01,event.next_line)
            packets += self.d.poll_replies()
        self.clock.now = max(self.clock.now+.01,event.next_line)
        deadline,panel = event.next_line,event.last_panel
        self.failed_write(self.d.poll_replies,f'5428对白{step}提交失败',raises=True)
        retained = dict(deadline=event.next_line,last_panel=event.last_panel)
        retry = self.d.poll_replies()
        first_cue = event.cue(event.speeches[step][0][1])
        self.observed.append(dict(kind='dialogue_retry',before=step,after=event.step,
            deadline_before=deadline,panel_before=panel,cache_after_failure=retained,
            first_cue_replayed=first_cue in retry))
        self.assertEqual(event.step,step+1,self.observed[-1])
        self.assertEqual(retained,dict(deadline=deadline,last_panel=panel))
        self.assertNotIn(first_cue,retry)
        return packets+retry

    def walk_route(self, event, step):
        self.assertEqual(event.step,step)
        packets = []
        for _ in range(48):
            self.stand(9759)
            self.world.height_details['9759'] = dict(z_factor=2)
            packets += self.d.poll_replies()
            if event.step != step:
                break
            self.clock.now += 5
        self.assertEqual(event.step,step+1)
        self.assertIn(7,map(op,packets))
        self.observed.append(dict(kind='original_li_route',before=step,after=event.step,
            move_packets=sum(op(packet)==7 for packet in packets)))

    def test_first_post5409_failure_after_5421_actual_dialogue_battle_cold_and_reward_once(self):
        self.start()
        initial = self.assets()
        self.assertNotIn(1102090,self.flow.session.profile['skills'])
        actor = self.meet(9542)
        talk = lambda: self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',5421,actor,0))
        self.failed_write(talk,'5421原对白写失败')
        self.assertIn(q.EVENT_NOTIFY,map(op,talk()))
        self.failed_write(lambda:self.flow.submit(5421,-1),'5421原奖励写失败')
        self.assertEqual(self.assets(),initial)
        self.assertNotIn(1102090,self.flow.session.profile['skills'])
        self.flow.submit(5421)
        self.assertIn(1102090,self.flow.session.profile['skills'])
        self.assertEqual(self.flow.store.state.wallets['bound_silver'],initial['wallets'].get('bound_silver',0)+110)
        self.assertEqual((self.flow.store.state.story_opening['quest'],self.flow.store.state.story_opening['route']),(5428,4))
        awarded_5421 = self.assets()
        self.cold_reload()
        self.assertIn(1102090,self.flow.session.profile['skills'])
        self.flow.submit(5421,-1)
        self.assertEqual(self.assets(),awarded_5421)
        self.observed.append(dict(kind='earlier_5421_verified',dialogue_failure_retried=True,
            reward_failure_retried=True,cold_skill=1102090,bound_silver_delta=110,
            next_quest=5428,cold_duplicate_reward_unchanged=True))
        event,_ = self.enter_bridge()
        self.stand(9752)
        self.dialogue_retry(event)
        self.assertEqual((event.step,self.d.index),(1,0))
        self.assertEqual(self.assets(),awarded_5421)
        self.cold_reload()
        event,packets = self.enter_bridge()
        self.assertEqual((event.step,self.d.index),(1,0))
        self.assertNotIn(event.cue(3857),packets)
        failure = []
        replace = native_purchase_store._replace_purchase_bytes

        def fail_first_defeat(path,data):
            doc = json.loads(data)
            if Path(path)==self.flow.store.path and not failure and doc['story_opening']['bits']==2:
                self.assertEqual(event.step,1)
                self.assertEqual(self.d.context['dead'],[])
                self.assertGreater(self.d.boss['hp'][0],0)
                failure.append(dict(proposed_bits=2,dead=doc['travel']['instance']['dead']))
                raise OSError('5428实际首敌击败写失败')
            return replace(path,data)

        with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_first_defeat):
            self.flow.defeat_hangzhou_opponent(event,0)
        self.assertEqual(len(failure),1)
        self.assertEqual(self.assets(),awarded_5421)
        self.cold_reload()
        event,_ = self.enter_bridge()
        self.assertEqual((event.step,self.d.index),(2,1))
        expected_first_remaining = main.SHARED_STAGES['5428']['combat_points'][1][0]
        self.assertEqual(self.d.rows[self.d.index]['boss_id'],expected_first_remaining)
        self.observed.append(dict(kind='real_defeat_cold_retry',failed_proposals=failure,
            restored_bits=2,next_original_boss=expected_first_remaining,rewards_unchanged=True))
        for index in range(1,len(self.d.rows)):
            if index==25:
                self.dialogue_retry(event)
            self.flow.defeat_hangzhou_opponent(event,index)
        self.assertEqual(event.step,32)
        self.walk_route(event,32)
        self.cold_reload()
        event,_ = self.enter_bridge()
        self.assertEqual(event.step,33)
        li = self.world.points['9759']
        self.assertEqual((li['x'],li['y'],li['layer']),(200997,188875,0))
        self.stand(9759,layer=1)
        self.assertFalse(self.d.poll_replies())
        self.stand(9759)
        self.dialogue_retry(event)
        self.walk_route(event,34)
        self.assertEqual(event.step,35)
        self.assertIn(event.cue(4428),self.d.poll_replies())
        self.assertFalse(self.d.poll_replies())
        self.clock.now += 5
        self.assertIn(0x3fd,map(op,self.d.poll_replies()))
        self.load(10010)
        self.assertEqual(self.assets(),awarded_5421)
        self.failed_write(lambda:self.flow.submit(5428,-1),'5428奖励写失败')
        self.assertEqual(self.assets(),awarded_5421)
        silver = self.flow.store.state.wallets.get('bound_silver',0)
        count = sum(item.count for item in self.flow.store.state.items if item.template_id==2002013)
        self.flow.submit(5428)
        self.assertEqual(self.flow.store.state.wallets['bound_silver'],silver+530)
        self.assertEqual(sum(item.count for item in self.flow.store.state.items if item.template_id==2002013),count+5)
        self.assertEqual((self.flow.store.state.story_opening['quest'],self.flow.store.state.story_opening['route']),(5605,4))
        awarded = self.assets()
        self.assertEqual(len(awarded['receipt']),len(awarded_5421['receipt'])+1)
        self.cold_reload()
        self.flow.submit(5428,-1)
        self.assertEqual(self.assets(),awarded)
        self.observed.append(dict(kind='bridge_completed',actual_original_enemies=30,
            dialogue_fault_steps=[0,26,33],cold_checkpoint_bits=[1,2,33],
            silver_delta=530,item=2002013,item_count_delta=5,receipt_added=1,
            following=5605,cold_duplicate_reward_unchanged=True))


if __name__=='__main__':
    unittest.main()
