"""Owned request/result scope, revocation and existing intro message routing."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from npc_terrain import TerrainBridge,route_bridge_message
OWNER=0x10000034fa033;NPC=0x2000000000123
class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.t=TerrainBridge(clock=lambda:self.now);self.messages=[]
        self.t.bind(lambda m:self.messages.append(copy.deepcopy(m)))
        self.scene='a'*32;self.t.activate(self.scene,OWNER,10011)
        self.bridge=self.t.enable_world_names()
    def send(self):return self.bridge.request(self.scene,OWNER,10011,NPC,20105028,1)
    def event(self,token):return dict(kind='world_mob_name_result',token=token,scene=self.scene,actor=str(OWNER),map_id=10011,
                                    target=str(NPC),template_id=20105028,generation=1,ok=True,B91=1,B90=1,AC=1)
    def test_native_context_then_command_and_actual_message_forwarding(self):
        token=self.send();self.assertEqual([m['type'] for m in self.messages[-2:]],['world_mob_name_context','world_mob_name_command'])
        self.assertEqual(self.messages[-1]['payload']['target'],str(NPC))
        self.assertTrue(route_bridge_message(self.t,dict(type='send',payload=self.event(token))))
        self.assertEqual(self.bridge.take_events()[0]['B91'],1)
        self.assertFalse(self.bridge.receive(self.event(token)))
    def test_foreign_owner_scene_template_and_generation_cannot_claim_completion(self):
        token=self.send()
        for changes in ({'actor':str(OWNER+1)},{'scene':'b'*32},{'map_id':10002},{'target':str(NPC+1)},{'generation':2},{'template_id':1},{'ok':1}):
            self.assertFalse(self.bridge.receive(dict(self.event(token),**changes)))
        self.assertTrue(self.bridge.receive(self.event(token)))
    def test_change_scene_and_deactivate_revoke_pending_native_jobs(self):
        token=self.send();self.t.activate('b'*32,OWNER,10011)
        self.assertFalse(self.bridge.receive(self.event(token)));self.assertFalse(self.bridge.pending)
        self.assertTrue(any(m['type']=='world_mob_name_context' and m['payload'] is None for m in self.messages))
        self.t.deactivate();self.assertIsNone(self.bridge.context)
    def test_no_sender_no_matching_context_and_bad_actor_kinds_are_refused(self):
        self.t.bind(None);self.assertIsNone(self.send())
        self.t.bind(lambda m:None);self.assertIsNone(self.bridge.request('b'*32,OWNER,10011,NPC,20105028,1))
        with self.assertRaises(ValueError):self.bridge.request(self.scene,OWNER,10011,OWNER,20105028,1)
        with self.assertRaises(ValueError):self.bridge.request(self.scene,OWNER,10011,NPC,20105028,0)
    def test_timeout_is_visible_and_bounded_and_late_ack_is_rejected(self):
        token=self.send();self.now+=7
        events=self.bridge.take_events();self.assertEqual(events[0]['reason'],'native_name_initialization_timeout')
        self.assertFalse(events[0]['ok']);self.assertFalse(self.bridge.receive(self.event(token)))
    def test_other_bridge_payloads_not_misrouted(self):
        self.assertFalse(route_bridge_message(self.t,dict(type='send',payload=dict(kind='world_mob_name_result'))))
        self.assertFalse(route_bridge_message(self.t,dict(type='error',payload=self.event('f'*32))))

if __name__=='__main__':unittest.main()
