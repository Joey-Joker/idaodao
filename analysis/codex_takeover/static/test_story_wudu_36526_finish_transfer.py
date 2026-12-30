"""36526 finish的真实Store/Session短检查点；不运行前序副本或原客户端。"""
import copy
import json
from math import radians
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import actor_experience_state
from build_scene_probe import decode_scene
import native_inventory_store
from native_purchase_store import PurchaseError, PurchaseStore
from native_travel_catalog import tables, transfer_location
import quest_protocol as q
from static import test_story_opening as opening
import story_opening as story

FLAG = 'wudu_36526_finish_transfer'
REPORT = 'wudu_36011_reported'
TARGET = dict(map_id=10006,x=355193,y=97071,z=0,layer=1,direction=radians(300))


class FinishTransferTests(unittest.TestCase):
    def checkpoint(self,qid=36526,bits=0,career=5,**fields):
        flow = self.flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda:flow.session.close())
        flow.start(career)
        flow.session.close()
        document = json.loads(flow.store.path.read_bytes())
        path = story.SCHOOL_PATHS[career]
        document['story_opening'] = dict(quest=qid,bits=bits,since=1700000000,
            receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in story.PAID],**fields)
        document['travel']['location'] = dict(story.SCHOOLS[career]['destination'])
        flow.store.path.write_text(json.dumps(document),encoding='utf8')
        self.reload()

    def reload(self):
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        scene = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        return [*selected,*flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))]

    def cold(self):
        flow = self.flow
        raw = flow.store.path.read_bytes()
        state = PurchaseStore(flow.store.path,flow.store.actor,flow.store.policies).state
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return state

    def unchanged(self,action):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        result = action()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return result

    def assets(self,before,after):
        for name in ('wallets','actor_experience','items','equipped','social'):
            self.assertEqual(getattr(after,name),getattr(before,name),name)
        self.assertEqual(after.story_opening['receipt'],before.story_opening['receipt'])

    def fail_save(self,action,*,pending=False,raises=False):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        original = native_inventory_store.atomic_replace
        attempts = []
        def replace(source,target):
            if Path(target)==flow.store.path:
                proposal = json.loads(Path(source).read_bytes())
                attempts.append((Path(source),proposal))
                self.assertEqual(proposal['travel']['pending'] is not None,pending)
                if pending:
                    self.assertEqual(proposal['travel']['pending']['teleport_id'],18107)
                    self.assertIs(proposal['story_opening'][FLAG],True)
                raise OSError('36526 test: flushed purchase temporary cannot replace main save')
            return original(source,target)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=replace):
            if raises:
                with self.assertRaisesRegex(OSError,'flushed purchase temporary'):
                    action()
            else:
                packets = action()
                for qid in (36526,36527,36011):
                    self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        self.assertEqual(len(attempts),1)
        self.assertFalse(attempts[0][0].exists())
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertEqual(self.cold(),before)
        return attempts[0][1]

    def talk(self):
        flow,world = self.flow,self.flow.session.npcs
        point = world.points['1167']
        world.position = point['x'],point['y'],round(17359/2),point['layer']
        world.height_details['1167'] = dict(wire_z=round(17359/2),physical_z=17359,z_factor=2)
        world.visible.add(point['actor'])
        self.assertIn(0xce5,[int.from_bytes(p[4:8],'big') for p in flow.send(0xcdc,struct.pack('>Q',point['actor']))])
        packets = flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',36526,point['actor'],2))
        self.assertIn(q.build_events([(1,(36526,0,1,None))]),packets)
        self.assertEqual(flow.store.state.story_opening['bits'],1)

    def commit_finish(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        packets = flow.submit(36526)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP,36526,0)),1)
        self.assertEqual(flow.store.state.story_opening['quest'],36527)
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.assertNotIn('wudu_36011_carry',flow.store.state.story_opening)
        self.assets(before,flow.store.state)
        self.assertEqual(flow.store.state.travel,before.travel)
        self.assertEqual(self.cold().story_opening,flow.store.state.story_opening)
        return flow.session.calendar.force_quick.story.transfer_token(dict(flow.store.state.story_opening,quest=36526))

    def begin(self,token):
        flow = self.flow
        self.assertEqual(transfer_location(tables()[1][18107]),TARGET)
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            packets = flow.session.calendar.force_quick.story.poll()
        transfer.assert_called_once_with(18107,TARGET,token=token)
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        self.assertEqual({key:scene[key] for key in TARGET if key!='direction'},
                         {key:value for key,value in TARGET.items() if key!='direction'})
        self.assertEqual(scene['direction'],struct.unpack('>f',struct.pack('>f',TARGET['direction']))[0])
        pending = flow.store.state.travel['pending']
        self.assertEqual((pending['token'],pending['teleport_id'],pending['target']),(token,18107,TARGET))
        self.assertEqual(self.cold().travel['pending'],pending)
        self.assertFalse(flow.session.scene_ready)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])

    def load(self,token):
        flow = self.flow
        flow.send(0xd47,struct.pack('>III',10006,0,0))
        self.assertTrue(flow.session.scene_ready)
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertEqual(flow.store.state.travel['history'][token],'complete')
        self.assertEqual(flow.store.state.travel['location'],TARGET)
        self.assertEqual(self.cold().travel,flow.store.state.travel)

    def test_commit_intent_atomic_real_talk_failure_and_retry(self):
        self.checkpoint()
        flow = self.flow
        self.unchanged(lambda:flow.submit(36526,-1))
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            flow.session.calendar.force_quick.story.poll()
            self.talk()
            flow.session.calendar.force_quick.story.poll()
        transfer.assert_not_called()
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        position = copy.deepcopy(flow.session.travel.location)
        proposal = self.fail_save(lambda:flow.submit(36526,-1))
        self.assertEqual(proposal['story_opening']['quest'],36527)
        self.assertIs(proposal['story_opening'][FLAG],True)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.session.travel.location,position)
        self.assertTrue(flow.session.scene_ready)
        self.reload()
        self.commit_finish()
        self.unchanged(lambda:flow.submit(36526,-1))

    def test_pending_failure_disconnect_wrong_load_and_parent_reward_once(self):
        self.checkpoint(bits=1,wudu_36011_carry=84)
        flow = self.flow
        token = self.commit_finish()
        before = copy.deepcopy(flow.store.state)
        self.assertEqual(before.story_opening['bits'],84)
        travel = flow.session.travel
        position,deadline = copy.deepcopy(travel.location),travel.deadline
        movement,npc_scene = flow.session.movement,flow.session.npcs.scene
        with patch.object(travel,'begin_scene',wraps=travel.begin_scene) as scene:
            proposal = self.fail_save(flow.session.calendar.force_quick.story.poll,pending=True,raises=True)
        self.assertEqual([call.kwargs['prepare'] for call in scene.call_args_list],[True])
        self.assertEqual(proposal['travel']['pending']['token'],token)
        self.assertEqual(travel.location,position)
        self.assertEqual(travel.deadline,deadline)
        self.assertIs(flow.session.movement,movement)
        self.assertEqual(flow.session.npcs.scene,npc_scene)
        self.assertTrue(flow.session.scene_ready)
        self.unchanged(lambda:flow.submit(36527,-1))
        self.unchanged(lambda:flow.submit(36011,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        self.begin(token)
        self.assertNotEqual(flow.store.state.travel['history'].get(token),'complete')
        self.assets(before,flow.store.state)
        self.unchanged(lambda:flow.submit(36527,-1))
        self.reload()
        self.assertEqual(flow.store.state.travel['history'][token],'refunded')
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.assertEqual(flow.session.travel.location,position)
        self.begin(token)
        self.assertEqual(flow.store.state.travel['history'][token],'refunded')
        self.assertEqual(self.unchanged(lambda:flow.send(0xd47,struct.pack('>III',10013,0,0))),[])
        self.assertIsNotNone(self.cold().travel['pending'])
        self.assertFalse(flow.session.scene_ready)
        self.unchanged(lambda:flow.submit(36527,-1))
        self.load(token)
        self.assets(before,flow.store.state)
        # 真实旧击杀carry完整，已完成加载后才允许消费意图推进父任务。
        proposal = self.fail_save(lambda:flow.submit(36527,-1))
        self.assertEqual(proposal['story_opening']['quest'],36011)
        self.assertIs(proposal['story_opening'][REPORT],True)
        self.assertNotIn(FLAG,proposal['story_opening'])
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        flow.submit(36527)
        self.assertEqual(flow.store.state.story_opening['quest'],36011)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assets(before,flow.store.state)
        parent_before = copy.deepcopy(flow.store.state)
        self.fail_save(lambda:flow.submit(36011,-1))
        self.reload()
        expected = copy.deepcopy(parent_before)
        actor_experience_state.credit(expected,dict(flow.session.role),80)
        packets = flow.submit(36011)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP,36011,0)),1)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(paid.story_opening['quest'],36012)
        self.assertNotIn(FLAG,paid.story_opening)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],parent_before.wallets.get('bound_silver',0)+55)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        added = [item for item in paid.items if item not in parent_before.items]
        self.assertEqual(len(added),1)
        self.assertEqual((added[0].template_id,added[0].count,added[0].flags&1),(2002009,5,1))
        self.assertEqual(paid.travel,parent_before.travel)
        self.assertEqual(paid.equipped,parent_before.equipped)
        self.assertEqual(paid.social,parent_before.social)
        self.assertEqual(len(story.reward_tokens(paid.story_opening)),len(story.reward_tokens(parent_before.story_opening))+1)
        for qid in (36526,36527,36011):
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        self.assertEqual(self.cold(),paid)
        self.reload()
        for field in ('story_opening','wallets','actor_experience','items','equipped','travel'):
            self.assertEqual(getattr(flow.store.state,field),getattr(paid,field))
        for qid in (36526,36527,36011):
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        packets = flow.session.calendar.force_quick.story.poll()
        self.assertNotIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertEqual(flow.store.state.travel,paid.travel)
        self.assets(paid,flow.store.state)

    def test_loaded_cold_poll_preserves_legal_successor_kill_events_without_replay(self):
        self.checkpoint(bits=1)
        flow = self.flow
        token = self.commit_finish()
        before = copy.deepcopy(flow.store.state)
        self.begin(token)
        self.load(token)
        self.reload()
        expected = q.build_events([(1,(36527,0,0,None)),(1,(36527,1,0,None))])
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            packets = flow.session.calendar.force_quick.story.poll()
            self.assertIn(expected,packets)
            self.assertNotIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
            self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        transfer.assert_not_called()
        self.assertEqual(flow.store.state.travel['history'][token],'complete')
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.assets(before,flow.store.state)
        self.unchanged(lambda:flow.submit(36526,-1))
        self.unchanged(lambda:flow.submit(36527,-1))
        self.assertIs(flow.store.state.story_opening[FLAG],True)

    def test_wrong_dispatch_map_and_legacy_successor_parent_do_not_create_finish(self):
        self.checkpoint(bits=1)
        flow = self.flow
        self.commit_finish()
        with patch.object(flow.session.npcs,'map_id',10013):
            with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
                self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
            transfer.assert_not_called()
        self.assertIsNone(flow.store.state.travel['pending'])
        state = copy.deepcopy(flow.store.state)
        state.story_opening.pop(FLAG)
        flow.store._commit(state)
        self.reload()
        before = copy.deepcopy(flow.store.state)
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            flow.session.calendar.force_quick.story.poll()
        transfer.assert_not_called()
        self.assertEqual(flow.store.state.travel,before.travel)
        # 合法旧36527已完成击杀但无finish意图，不新增加载门槛。
        state = copy.deepcopy(flow.store.state)
        state.story_opening['bits'] = 84
        flow.store._commit(state)
        flow.submit(36527)
        self.assertEqual(flow.store.state.story_opening['quest'],36011)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            flow.session.calendar.force_quick.story.poll()
        transfer.assert_not_called()
        self.assertEqual(flow.store.state.travel,before.travel)

    def test_other_career_keeps_existing_route(self):
        self.checkpoint(qid=3940,career=1)
        flow = self.flow
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            packets = flow.session.calendar.force_quick.story.poll()
        self.assertEqual(transfer.call_args.args[0],16227)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.travel['pending']['teleport_id'],16227)
        self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])

    def test_flag_validation_rejects_wrong_stage_or_non_true_without_commit(self):
        self.checkpoint(bits=1)
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        for value in (False,1,'true'):
            with self.subTest(value=value):
                state = copy.deepcopy(flow.store.state)
                state.story_opening.update(quest=36527,bits=0,**{FLAG:value})
                with self.assertRaises((ValueError,PurchaseError)):
                    flow.store._commit(state)
                self.assertIs(flow.store.state,live)
                self.assertEqual(flow.store.state,before)
                self.assertEqual(flow.store.path.read_bytes(),raw)
        state = copy.deepcopy(flow.store.state)
        state.story_opening[FLAG] = True
        with self.assertRaises((ValueError,PurchaseError)):
            flow.store._commit(state)
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertEqual(self.cold(),before)


if __name__=='__main__':
    unittest.main()
