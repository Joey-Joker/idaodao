"""39720 finish传送的真实Store/Session事务边界；不启动原客户端。"""
import copy
import json
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import actor_experience_state
import native_inventory_store
from native_purchase_store import PurchaseStore
from native_travel_catalog import tables, transfer_location
import quest_protocol as q
import story_opening as story
from build_scene_probe import decode_scene
from static import test_story_opening as opening

FLAG = 'shendao_39720_finish_transfer'
REPORT = 'shendao_39619_reported'


class FinishTransferTests(unittest.TestCase):
    def open_checkpoint(self,career,qid,bits=0,**fields):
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

    def cold_state(self):
        flow = self.flow
        raw = flow.store.path.read_bytes()
        cold = PurchaseStore(flow.store.path,flow.store.actor,flow.store.policies)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return cold.state

    def assert_unchanged(self,action):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        result = action()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return result

    def fail_save(self,action,*,raises=False,expected_pending=False):
        flow = self.flow
        original = native_inventory_store.atomic_replace
        attempts = []
        def fail_purchase(source,target):
            if Path(target)==flow.store.path:
                payload = json.loads(Path(source).read_bytes())
                attempts.append((Path(source),payload))
                self.assertEqual(payload['travel']['pending'] is not None,expected_pending)
                if expected_pending:
                    self.assertEqual(payload['travel']['pending']['teleport_id'],18007)
                    self.assertIs(payload['story_opening'][FLAG],True)
                raise OSError('39720 test: flushed purchase temporary cannot replace main save')
            return original(source,target)
        if raises:
            with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_purchase):
                with self.assertRaisesRegex(OSError,'flushed purchase temporary'):
                    self.assert_unchanged(action)
        else:
            with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_purchase):
                packets = self.assert_unchanged(action)
                for qid in (39720,39619):
                    self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        self.assertEqual(len(attempts),1)
        self.assertFalse(attempts[0][0].exists())
        return attempts[0][1]

    def assert_assets(self,before,after):
        for field in ('wallets','actor_experience','items','equipped','social'):
            self.assertEqual(getattr(after,field),getattr(before,field),field)
        self.assertEqual(after.story_opening['receipt'],before.story_opening['receipt'])

    def commit_child(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        packets = flow.submit(39720)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP,39720,0)),1)
        self.assertEqual(flow.store.state.story_opening['quest'],39619)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.assertEqual(flow.store.state.travel,before.travel)
        self.assert_assets(before,flow.store.state)
        self.assertEqual(self.cold_state().story_opening,flow.store.state.story_opening)
        return flow.session.calendar.force_quick.story.transfer_token(dict(flow.store.state.story_opening,quest=39720))

    def test_quest_commit_failure_is_atomic_then_retry_records_intent(self):
        self.open_checkpoint(8,39720,1)
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        location = copy.deepcopy(flow.session.travel.location)
        proposal = self.fail_save(lambda:flow.submit(39720,-1))
        self.assertEqual(proposal['story_opening']['quest'],39619)
        self.assertIs(proposal['story_opening'][FLAG],True)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(self.cold_state(),before)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.session.travel.location,location)
        self.assertTrue(flow.session.scene_ready)
        self.commit_child()
        self.assert_unchanged(lambda:flow.submit(39720,-1))

    def test_pending_failure_retry_disconnect_wrong_load_and_parent_reward_once(self):
        self.open_checkpoint(8,39720,1)
        flow = self.flow
        token = self.commit_child()
        before = copy.deepcopy(flow.store.state)
        saved = flow.store.path.read_bytes()
        travel = flow.session.travel
        position,deadline = copy.deepcopy(travel.location),travel.deadline
        movement,npc_scene = flow.session.movement,flow.session.npcs.scene
        with patch.object(travel,'begin_scene',wraps=travel.begin_scene) as scene:
            proposal = self.fail_save(flow.session.calendar.force_quick.story.poll,raises=True,expected_pending=True)
        self.assertEqual([call.kwargs['prepare'] for call in scene.call_args_list],[True])
        self.assertEqual(proposal['travel']['pending']['token'],token)
        self.assertEqual(flow.store.path.read_bytes(),saved)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(self.cold_state(),before)
        self.assertEqual(travel.location,position)
        self.assertEqual(travel.deadline,deadline)
        self.assertIs(flow.session.movement,movement)
        self.assertEqual(flow.session.npcs.scene,npc_scene)
        self.assertTrue(flow.session.scene_ready)
        self.assert_unchanged(lambda:flow.submit(39619,-1))
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        target = transfer_location(tables()[1][18007])
        packets = flow.session.calendar.force_quick.story.poll()
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        self.assertEqual({key:scene[key] for key in target},target)
        self.assertEqual(flow.store.state.travel['pending']['token'],token)
        self.assertEqual(self.cold_state().travel['pending'],flow.store.state.travel['pending'])
        self.assertNotEqual(flow.store.state.travel['history'].get(token),'complete')
        self.assert_assets(before,flow.store.state)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        self.reload()
        self.assertEqual(flow.store.state.travel['history'][token],'refunded')
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertIs(flow.store.state.story_opening[FLAG],True)
        self.assertEqual(flow.session.travel.location,position)
        packets = flow.session.calendar.force_quick.story.poll()
        self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
        self.assertEqual(flow.store.state.travel['pending']['token'],token)
        self.assertEqual(flow.store.state.travel['pending']['target'],target)
        self.assertEqual(flow.store.state.travel['history'][token],'refunded')
        self.assertEqual(self.assert_unchanged(lambda:flow.send(0xd47,struct.pack('>III',10014,0,0))),[])
        self.assertIsNotNone(self.cold_state().travel['pending'])
        self.assertFalse(flow.session.scene_ready)
        self.assert_unchanged(lambda:flow.submit(39619,-1))
        flow.send(0xd47,struct.pack('>III',10013,0,0))
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertEqual(flow.store.state.travel['history'][token],'complete')
        self.assertEqual(flow.store.state.travel['location'],target)
        self.assertEqual(self.cold_state().travel,flow.store.state.travel)
        self.assert_assets(before,flow.store.state)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])

        # 父奖励必须真正交付；失败替换、旧提交与冷重登均不得重复。
        parent_before = copy.deepcopy(flow.store.state)
        failed_proposal = self.fail_save(lambda:flow.submit(39619,-1))
        self.assertEqual(failed_proposal['story_opening']['quest'],39721)
        self.assertNotIn(FLAG,failed_proposal['story_opening'])
        self.assertEqual(self.cold_state(),parent_before)
        expected = copy.deepcopy(parent_before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        packets = flow.submit(39619)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP,39619,0)),1)
        self.assertEqual(packets.count(flow.session.active[0].learn_packet),1)
        self.assertEqual(paid.story_opening['quest'],39721)
        self.assertNotIn(FLAG,paid.story_opening)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],parent_before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        added = [item for item in paid.items if item not in parent_before.items]
        self.assertEqual(len(added),1)
        self.assertEqual((added[0].template_id,added[0].flags&1),(6009023,1))
        self.assertEqual(paid.equipped,parent_before.equipped)
        self.assertEqual(paid.travel,parent_before.travel)
        self.assertEqual(len(story.reward_tokens(paid.story_opening)),len(story.reward_tokens(parent_before.story_opening))+1)
        self.assert_unchanged(lambda:flow.submit(39619,-1))
        self.assert_unchanged(lambda:flow.submit(39720,-1))
        self.assertEqual(self.cold_state(),paid)
        self.reload()
        for field in ('story_opening','wallets','actor_experience','items','equipped','travel'):
            self.assertEqual(getattr(flow.store.state,field),getattr(paid,field))
        self.assert_unchanged(lambda:flow.submit(39619,-1))
        self.assert_unchanged(lambda:flow.submit(39720,-1))
        packets = flow.session.calendar.force_quick.story.poll()
        self.assertNotIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
        self.assertIn(q.build_events([(1,(39721,0,0,None)),(1,(39721,1,0,None))]),packets)
        self.assertIsNone(flow.store.state.travel['pending'])
        self.assertEqual(flow.store.state.travel,paid.travel)
        self.assert_assets(paid,flow.store.state)
        self.assertNotIn(FLAG,flow.store.state.story_opening)

    def test_39719_accept_and_legacy_parent_do_not_dispatch_finish(self):
        self.open_checkpoint(8,39719,1)
        flow = self.flow
        before = copy.deepcopy(flow.store.state.travel)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        packets = flow.submit(39719)
        self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,39720,0)),1)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        self.assertEqual(flow.store.state.travel,before)
        self.assert_unchanged(lambda:flow.submit(39720,-1))
        state = copy.deepcopy(flow.store.state)
        state.story_opening.update(quest=39619,bits=0,**{REPORT:True})
        flow.store._commit(state)
        self.reload()
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        transfer.assert_not_called()
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.travel,before)

    def other_route(self,career,qid,transfer_id):
        self.open_checkpoint(career,qid)
        flow = self.flow
        target = transfer_location(tables()[1][transfer_id])
        with patch.object(flow.session.travel,'story_transfer',wraps=flow.session.travel.story_transfer) as transfer:
            packets = flow.session.calendar.force_quick.story.poll()
        transfer.assert_called_once()
        self.assertEqual(transfer.call_args.args[:2],(transfer_id,target))
        self.assertNotEqual(transfer_id,18007)
        self.assertNotIn(FLAG,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.story_opening['quest'],qid)
        pending = flow.store.state.travel['pending']
        self.assertEqual((pending['teleport_id'],pending['target']),(transfer_id,target))
        self.assertEqual(self.cold_state().travel['pending'],pending)
        self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
        flow.send(0xd47,struct.pack('>III',target['map_id'],0,0))
        self.assertEqual(flow.store.state.travel['history'][pending['token']],'complete')
        self.assertEqual(flow.store.state.travel['location'],target)
        self.assertEqual(flow.session.calendar.force_quick.story.poll(),[])
        self.assertNotIn(FLAG,flow.store.state.story_opening)

    def test_other_career_1_retains_3940_transfer_16227(self):
        self.other_route(1,3940,16227)

    def test_other_career_2_retains_1920_transfer_1004(self):
        self.other_route(2,1920,1004)


if __name__ == '__main__':
    unittest.main()
