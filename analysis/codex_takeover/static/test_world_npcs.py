"""Scene/ownership/terrain boundaries for original service NPC restoration."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge
from native_world_npcs import WorldNpcs,npc_actor_id
from achievement_visits import worlds as achievement_visit_worlds
from native_movement_state import MovementState
from npc_protocol import NpcSpawn,build_npc_spawn

OWNER=0x10000034fa034
def request(mid,npc,owner=OWNER):
    return struct.pack('>IIQQIQ',36,mid,0,owner,mid,npc)
def opcode(packet):return int.from_bytes(packet[4:8],'big')

class TerrainTests(unittest.TestCase):
    def setUp(self):
        self.now=0;self.sent=[];self.bridge=TerrainBridge(lambda:self.now);self.bridge.bind(self.sent.append)
    def issue(self):
        return self.bridge.request('scene',OWNER,10001,[dict(key='n',x=271638,y=361088,layer=0)],5625)
    def result(self):
        p=copy.deepcopy(self.sent[-1]['payload']);p.update(kind='npc_height_result')
        p['points'][0].update(ok=True,physical_z=11250.5,wire_z=5625,z_factor=2)
        return p
    def test_actual_matching_result_only(self):
        rid=self.issue();r=self.result();bad=copy.deepcopy(r);bad['scene']='old'
        self.assertFalse(self.bridge.receive(bad));self.assertIsNone(self.bridge.take(rid))
        self.assertTrue(self.bridge.receive(r));self.assertEqual(self.bridge.take(rid)['points'][0]['wire_z'],5625)
        self.assertIsNone(self.bridge.take(rid))
    def test_reject_changed_coordinates_or_nonfinite_height(self):
        self.issue();r=self.result();r['points'][0]['x']+=1
        self.assertFalse(self.bridge.receive(r));r=self.result();r['points'][0]['physical_z']=float('nan')
        self.assertFalse(self.bridge.receive(r))
    def test_no_sender_timeout_and_invalid_points(self):
        self.bridge.bind(None);self.assertIsNone(self.issue());self.bridge.bind(self.sent.append)
        rid=self.issue();self.now=9;self.assertTrue(self.bridge.take(rid)['timeout'])
        self.assertFalse(self.bridge.receive(self.result()))
        with self.assertRaises(ValueError):self.bridge.request('s',OWNER,10001,[],0)
    def test_player_layer_byte_survives_sampling_without_height_inference(self):
        self.bridge.activate('scene',OWNER,10001)
        payload=dict(kind='npc_player_sample',scene='scene',actor=str(OWNER),map_id=10001,
            position=[1,-2,3,0],physical_position=[1.75,-2.5,6.9],z_factor=2)
        for layer in (0,1,255):
            with self.subTest(layer=layer):
                payload['position'][3]=layer
                self.assertTrue(self.bridge.receive(payload))
                self.assertEqual(self.bridge.player_sample('scene',OWNER,10001)['position'],[1,-2,3,layer])
        before=self.bridge.player_sample('scene',OWNER,10001)
        for layer in (True,-1,256,1.5,'1',None):
            with self.subTest(invalid=layer):
                payload['position'][3]=layer
                self.assertFalse(self.bridge.receive(payload))
                self.assertEqual(self.bridge.player_sample('scene',OWNER,10001),before)
        payload['position']=[1,-2,4,1]
        self.assertFalse(self.bridge.receive(payload))

class WorldTests(unittest.TestCase):
    def setUp(self):
        self.sent=[];self.now=0;self.events=[]
        self.bridge=TerrainBridge(lambda:self.now);self.bridge.bind(self.sent.append)
        self.world=WorldNpcs(dict(actor_id=OWNER),self.bridge,lambda *a,**kw:self.events.append((a,kw)),clock=lambda:self.now)
        self.move=MovementState(OWNER,(269200,362800,5625,0))


    def start(self):
        self.world.scene_ready(10001);self.move.sampled=True;self.world.observe_movement(self.move)
    def resolve(self,ok=True):
        p=copy.deepcopy(self.sent[-1]['payload']);p['kind']='npc_height_result'
        for point in p['points']:point.update(ok=ok,physical_z=11250,wire_z=5625,z_factor=2)
        self.assertTrue(self.bridge.receive(p));return self.world.poll_replies()
    def native_position(self,x,y,z,map_id=10001):
        return self.bridge.receive(dict(kind='npc_player_sample',scene=self.world.scene,actor=str(OWNER),map_id=map_id,
            position=[int(x),int(y),int(z/2),0],physical_position=[x,y,z],z_factor=2))
    def test_wait_for_ready_and_real_sample(self):
        self.world.observe_movement(self.move);self.assertEqual(self.sent,[])
        self.world.scene_ready(10001);self.world.observe_movement(self.move)
        self.assertFalse([s for s in self.sent if s['type']=='npc_height_query'])
        self.move.sampled=True;self.world.observe_movement(self.move);self.assertTrue(self.sent)
        self.assertEqual(self.world.visible,set())
    def test_only_measured_heights_spawn_and_duplicate_ready_does_not_duplicate(self):
        self.start();packets=self.resolve()
        self.assertEqual([opcode(p) for p in packets],[0x58d]*len(self.world.visible))
        self.assertIn(npc_actor_id(10001,55031),self.world.visible)
        self.assertIn(npc_actor_id(10001,172),self.world.visible)
        for packet in packets:
            name_size=int.from_bytes(packet[12+0x36:12+0x3a],'big')
            self.assertEqual(struct.unpack_from('>IBii',packet,12+0x84+name_size-7),(1,1,1,1))
            self.assertEqual(struct.unpack_from('>ii',packet,12+0x5c+name_size-7),(10,5))
        self.assertEqual(len(self.world.visible),len(packets))
        self.assertEqual(self.world.scene_ready(10001),[]);self.assertEqual(self.world.poll_replies(),[])
    def test_height_failure_does_not_spawn_at_zero(self):
        self.start();self.assertEqual(self.resolve(False),[]);self.assertFalse(self.world.visible)
        self.assertEqual(len([s for s in self.sent if s['type']=='npc_height_query']),1)
        self.now=3;self.world.poll_replies()
        self.assertEqual(len([s for s in self.sent if s['type']=='npc_height_query']),2)
    def test_leave_range_and_map_reset(self):
        self.start();self.resolve();self.move.position=(0,0,0,0)
        visible=len(self.world.visible)
        self.assertEqual([opcode(p) for p in self.world.observe_movement(self.move)],[0x597]*visible)
        self.world.scene_ready(10050);self.assertFalse(self.world.ready);self.assertFalse(self.world.heights)
    def test_talk_scoped_to_present_npc_and_owner(self):
        self.start();self.resolve();actor=npc_actor_id(10001,55031)
        achievement_talks=[]
        self.world.achievement_talk=lambda point: achievement_talks.append(point['template_id']) or [b'achievement']
        self.assertEqual(self.world.handle_request(0xcdc,request(0xcdc,actor)),[])
        self.assertEqual(achievement_talks,[])
        self.now=3;far=self.world.poll_replies()[0]
        self.assertEqual(int.from_bytes(far[20:24],'big',signed=True),-1)
        self.move.position=(271638,361100,5488,0);self.world.observe_movement(self.move)
        packets=self.world.handle_request(0xcdc,request(0xcdc,actor))
        self.assertEqual([opcode(p) for p in packets[:2]],[0xb,0xce5])
        self.assertEqual(packets[2:],[b'achievement'])
        self.assertEqual(achievement_talks,[20104701])
        with self.assertRaises(ValueError):self.world.handle_request(0xcdc,request(0xcdc,actor,OWNER+1))
        self.world.scene_ready(10050)
        self.assertEqual(opcode(self.world.handle_request(0xcf0,request(0xcf0,actor))[0]),0xcef)
        p=self.world.handle_request(0xcdc,request(0xcdc,actor))[0]
        self.assertEqual(int.from_bytes(p[20:24],'big',signed=True),-1)
    def test_native_auto_path_position_overrides_stale_move_and_completes_pending_talk(self):
        self.start();self.resolve();actor=npc_actor_id(10001,55031)
        self.assertEqual(self.world.handle_request(0xcdc,request(0xcdc,actor)),[])
        self.assertTrue(self.native_position(271650,361088,10976.607421875))
        self.assertEqual([opcode(p) for p in self.world.poll_replies()],[0xb,0xce5])
        self.assertEqual(self.world.talking,actor)
    def test_story_actor_rejects_interaction_after_its_scene_phase(self):
        self.start()
        self.resolve()
        actor = npc_actor_id(10001, 55031)
        self.assertTrue(self.native_position(271650, 361088, 10976.607421875))
        self.world.poll_replies()
        step = 1
        self.world.story_progress = lambda: step
        point = self.world.by_actor[actor]
        point.update(story_min_progress=1, story_before_progress=3, story_steps=(0, 1, 3))
        self.assertIs(self.world.interaction_point(actor), point)
        self.assertIn(actor, {p['actor'] for _, p in self.world._nearby()})
        for step in (0, 2, 3):
            # Visibility still reflects the previous scene poll when the player clicks.
            self.assertIn(actor, self.world.visible)
            self.assertIsNone(self.world.interaction_point(actor))
            self.assertNotIn(actor, {p['actor'] for _, p in self.world._nearby()})
            response, = self.world.handle_request(0xcdc, request(0xcdc, actor))
            self.assertEqual(int.from_bytes(response[20:24], 'big', signed=True), -1)
            self.assertIsNone(self.world.talking)
        step = 1
        self.now += 2
        self.assertEqual(self.world.handle_request(0xcdc, request(0xcdc, actor)), [])
        self.assertIsNotNone(self.world.pending_talk)
        step = 2
        self.assertTrue(self.native_position(271650, 361088, 10976.607421875))
        response, = (p for p in self.world.poll_replies() if opcode(p) == 0xce5)
        self.assertEqual(int.from_bytes(response[20:24], 'big', signed=True), -1)
        self.assertIsNone(self.world.talking)

    def test_native_loaded_position_starts_npcs_without_manual_walking(self):
        self.world.scene_ready(10001);self.assertTrue(self.native_position(269200,362800,11250.0))
        self.world.poll_replies();packets=self.resolve()
        self.assertEqual([opcode(p) for p in packets],[0x58d]*len(self.world.visible));self.assertFalse(self.move.sampled)
    def test_scene_initializes_complete_neutral_prestige_before_npc_creation(self):
        from camp_protocol import decode_camp_info_body
        packets=self.world.scene_ready(10001);self.assertEqual([opcode(p) for p in packets],[0x100f])
        camp=decode_camp_info_body(packets[0][12:]);self.assertEqual(camp.prestige_values,(0,)*256)
        self.assertEqual(camp.hostile_flags,bytes(32));self.assertFalse(self.world.visible)
    def test_expired_physics_is_not_reused_as_a_movement_sample(self):
        self.start();self.resolve();actor=npc_actor_id(10001,55031)
        self.native_position(271650,361088,10976.607421875);self.world.poll_replies()
        self.now=2;self.assertIsNone(self.world.interaction_point(actor))
        self.assertEqual(self.world.handle_request(0xcdc,request(0xcdc,actor)),[])
        self.assertIsNotNone(self.world.pending_talk)
    def test_new_target_supersedes_pending_conversation(self):
        self.start();self.resolve();a=npc_actor_id(10001,55031);b=npc_actor_id(10001,172)
        self.world.handle_request(0xcdc,request(0xcdc,a))
        self.native_position(271980,356924,11335.7666015625)
        packets=self.world.handle_request(0xcdc,request(0xcdc,b))
        self.assertEqual([opcode(p) for p in packets],[0xb,0xce5])
        self.assertIsNone(self.world.pending_talk);self.assertEqual(self.world.poll_replies(),[])
    def test_duplicate_pending_request_does_not_extend_timeout(self):
        self.start();self.resolve();actor=npc_actor_id(10001,55031)
        self.world.handle_request(0xcdc,request(0xcdc,actor));deadline=self.world.pending_talk['deadline']
        self.now=1;self.world.handle_request(0xcdc,request(0xcdc,actor))
        self.assertEqual(self.world.pending_talk['deadline'],deadline)
        self.now=3;packet=self.world.handle_request(0xcdc,request(0xcdc,actor))[0]
        self.assertEqual(int.from_bytes(packet[20:24],'big',signed=True),-1);self.assertIsNone(self.world.pending_talk)
    def test_service_templates_and_actor_ids_are_original_unique_and_type_two(self):
        ids=[p['actor'] for p in self.world.points.values()]
        self.assertEqual(len(set(ids)),len(self.world.points));self.assertTrue(all((rid>>48)&15==2 for rid in ids))
        self.assertEqual({p['template_id'] for p in self.world.points.values() if p.get('force_task')},{31120000,31120064,31120020})
        self.assertNotIn(30105001,{p['template_id'] for p in self.world.points.values()})
        from achievement_visits import worlds as achievement_visit_worlds
        visitors=achievement_visit_worlds()[10001][0]['npcs']
        self.assertTrue({point['instance_id'] for point in visitors}
                        <= {point['instance_id'] for point in self.world.points.values()})

    def test_public_luqing_spawns_without_force_assignment_and_keeps_conditional_menu_gated(self):
        self.world.force_assignment_visible=lambda point:False
        self.world.scene_ready(10011)
        move=MovementState(OWNER,(129631,217162,5625,0));move.sampled=True
        self.world.observe_movement(move);self.resolve()
        lu=self.world.points['960'];zhu=self.world.points['4821']
        self.assertEqual(lu['template_id'],10105911);self.assertFalse(lu['force_task'])
        self.assertIn(lu['actor'],self.world.visible);self.assertNotIn(zhu['actor'],self.world.visible)
        binding=self.world.functions['npcs']['10105911']
        self.assertEqual(binding['unconditional_roots'],[]);self.assertTrue(binding['excluded'])
        self.assertEqual([opcode(p) for p in self.world.handle_request(0xcdc,request(0xcdc,lu['actor']))],[0xb,0xce5])
        self.assertEqual(self.world.talking,lu['actor'])
        self.now=3;self.world.poll_replies()
        self.assertIn(lu['actor'],self.world.visible)

    def test_adoption_guide_spawns_at_original_kaifeng_point_without_unconditional_menu(self):
        self.world.scene_ready(10012)
        self.move=MovementState(OWNER,(256487,97679,3834,0));self.move.sampled=True
        self.assertTrue(self.native_position(256487,97679,7668,10012))
        packets=self.world.observe_movement(self.move)

        point=self.world.points['5213']
        self.assertEqual((point['template_id'],point['x'],point['y']),(20300025,256487,97679))
        self.assertEqual((point['definition']['name'],point['definition']['level'],point['definition']['avatar_id']),
                         ('教养嬷嬷',50,90001481))
        expected=build_npc_spawn(NpcSpawn(point['actor'],20300025,256487,97679,1917,
                                          name='教养嬷嬷',level=50,instance_id=5213,hp=(1,1),
                                          camp=10,nature=5))
        self.assertIn(expected,packets)
        self.assertEqual(self.world.height_details['5213'],dict(wire_z=1917,physical_z=3834,z_factor=2))
        self.assertFalse(any(point['key']=='5213' for query in self.sent if query['type']=='npc_height_query'
                             for point in query['payload']['points']))
        self.assertEqual(self.world.functions['npcs'].get('20300025',{}).get('unconditional_roots',[]),[])

    def test_adoption_fixed_height_spawns_without_native_position_sample(self):
        self.world.scene_ready(10012)
        self.move=MovementState(OWNER,(247587,71314,1678,0));self.move.sampled=True
        packets=self.world.observe_movement(self.move)
        point=self.world.points['5213']
        expected=build_npc_spawn(NpcSpawn(point['actor'],20300025,256487,97679,1917,
                                          name='教养嬷嬷',level=50,instance_id=5213,hp=(1,1),
                                          camp=10,nature=5))
        self.assertIn(expected,packets)
        self.assertEqual(self.world.height_details['5213'],dict(wire_z=1917,physical_z=3834,z_factor=2))
        self.assertFalse(any(query['type']=='npc_height_query' and
                             any(row['key']=='5213' for row in query['payload']['points'])
                             for query in self.sent))

    def test_adoption_guide_spawns_from_kaifeng_arrival_point(self):
        self.world.scene_ready(10012)
        self.move=MovementState(OWNER,(247587,71314,1678,0));self.move.sampled=True
        self.assertTrue(self.native_position(247587,71314,3356,10012))
        packets=self.world.observe_movement(self.move)

        point=self.world.points['5213']
        expected=build_npc_spawn(NpcSpawn(point['actor'],20300025,256487,97679,1917,
                                          name='教养嬷嬷',level=50,instance_id=5213,hp=(1,1),
                                          camp=10,nature=5))
        self.assertIn(expected,packets)
        self.assertIn(point['actor'],self.world.visible)

class AchievementVisitVisibilityTests(unittest.TestCase):
    def make_world(self, map_id, status):
        manifest, functions = achievement_visit_worlds()[map_id]
        world = WorldNpcs(dict(actor_id=OWNER), None, lambda *a, **kw: None,
                          manifest=manifest, functions=functions)
        world.story_quest_status = lambda: status
        return world

    def test_quest_2040_hides_all_four_yanyun_visit_npcs_only_while_accepted(self):
        ids = {10102088, 10102096, 10102097, 10102101}
        hidden = self.make_world(10004, dict(known={2040}, accepted={2040}, committed=set()))
        visible = self.make_world(10004, dict(known={2040}, accepted=set(), committed=set()))
        hidden_rows = [p for p in hidden.points.values() if p['template_id'] in ids]
        visible_rows = [p for p in visible.points.values() if p['template_id'] in ids]
        self.assertEqual({p['template_id'] for p in hidden_rows}, ids)
        self.assertEqual({p['template_id'] for p in visible_rows}, ids)
        self.assertTrue(all(not hidden._story_visible(p) for p in hidden_rows))
        self.assertTrue(all(visible._story_visible(p) for p in visible_rows))

    def test_main_story_projection_reports_quest_2040_as_accepted(self):
        from story_opening import quest_status
        status = quest_status(dict(quest=2040, route=0, since=1, bits=0, receipt=''), 50, 100)
        self.assertIn(2040, status['known'])
        self.assertIn(2040, status['accepted'])
        self.assertNotIn(2040, status['committed'])
        self.assertNotIn(23824, status['known'])

    def test_unknown_committed_quest_keeps_dugu_feiyun_hidden(self):
        unknown = self.make_world(10009, dict(known={2040}, accepted=set(), committed=set()))
        known_uncommitted = self.make_world(10009, dict(known={2040, 23824}, accepted=set(), committed=set()))
        committed = self.make_world(10009, dict(known={2040, 23824}, accepted=set(), committed={23824}))
        unknown_row = next(p for p in unknown.points.values() if p['template_id'] == 10103060)
        known_row = next(p for p in known_uncommitted.points.values() if p['template_id'] == 10103060)
        committed_row = next(p for p in committed.points.values() if p['template_id'] == 10103060)
        self.assertFalse(unknown._story_visible(unknown_row))
        self.assertTrue(known_uncommitted._story_visible(known_row))
        self.assertFalse(committed._story_visible(committed_row))

    def test_quest_gated_points_require_a_quest_state_provider(self):
        world = self.make_world(10004, dict(known={2040}, accepted=set(), committed=set()))
        point = next(p for p in world.points.values() if p['template_id'] == 10102088)
        world.story_quest_status = None
        with self.assertRaisesRegex(RuntimeError, 'quest-state provider'):
            world._story_visible(point)


if __name__=='__main__':unittest.main()
