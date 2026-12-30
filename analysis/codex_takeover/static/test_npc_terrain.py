import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge,show_committed_damage

class TerrainBridgeTests(unittest.TestCase):
    def setUp(self):
        self.now=100.0;self.sent=[];self.bridge=TerrainBridge(clock=lambda:self.now)
        self.bridge.bind(self.sent.append)
        self.actor=0x1000000004321
    def sample(self,**updates):
        result=dict(kind='npc_player_sample',scene='scene1',actor=str(self.actor),map_id=10001,
                    position=[269465,362800,5594,0],physical_position=[269465.5,362800.75,11189.5],z_factor=2)
        result.update(updates);return result
    def activate(self):self.bridge.activate('scene1',self.actor,10001)
    def test_unactivated_samples_rejected(self):
        self.assertFalse(self.bridge.receive(self.sample()))
        self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
    def test_activation_sends_exact_context(self):
        self.activate()
        self.assertEqual(self.sent, [dict(type='npc_scene_context',payload=dict(scene='scene1',actor=str(self.actor),map_id=10001))])
        self.assertTrue(self.bridge.receive(self.sample()))
        got=self.bridge.player_sample('scene1',self.actor,10001)
        self.assertEqual(got,self.sample());got['position'][0]=0
        self.assertEqual(self.bridge.player_sample('scene1',self.actor,10001)['position'][0],269465)
    def test_villa_height_recheck_is_bound_to_current_actor_and_scene(self):
        ground=dict(x=96900,y=316944,physical_z=50117.375)
        self.assertFalse(self.bridge.recheck_villa_height('villa',self.actor,ground,0))
        self.bridge.activate('villa',self.actor,260007);before=len(self.sent)
        self.assertFalse(self.bridge.recheck_villa_height('old',self.actor,ground,0))
        self.assertFalse(self.bridge.recheck_villa_height('villa',self.actor+1,ground,0))
        self.assertEqual(len(self.sent),before)
        self.assertTrue(self.bridge.recheck_villa_height('villa',self.actor,ground,0))
        self.assertEqual(self.sent[-1],dict(type='npc_villa_height_recheck',payload=dict(
            scene='villa',actor=str(self.actor),map_id=260007,**ground,layer=0)))
        self.bridge.deactivate();self.assertFalse(self.bridge.recheck_villa_height('villa',self.actor,ground,0))
    def test_sample_age_and_new_sample(self):
        self.activate();self.bridge.receive(self.sample());self.now+=1
        self.assertIsNotNone(self.bridge.player_sample('scene1',self.actor,10001))
        self.now+=.001;self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
        self.assertEqual(self.bridge.player_sample('scene1',self.actor,10001,fresh=False),self.sample())
        self.assertTrue(self.bridge.receive(self.sample()));self.assertIsNotNone(self.bridge.player_sample('scene1',self.actor,10001))

    def test_optional_placement_generation_is_strictly_monotonic_and_bounded(self):
        self.activate();self.assertTrue(self.bridge.receive(self.sample(placement_sequence=10)))
        for bad in(0,-1,True,10,9,2**53,11.):
            self.assertFalse(self.bridge.receive(self.sample(placement_sequence=bad)))
        self.assertTrue(self.bridge.receive(self.sample(placement_sequence=11)))
        self.assertEqual(self.bridge.player_sample('scene1',self.actor,10001)['placement_sequence'],11)
    def test_paired_flight_idle_uses_only_the_fresh_owned_action_mode(self):
        from fashion_paired_flight import IDLE_POLICY,project_idle

        self.activate()
        scope=(self.actor,10001,'scene1',0)
        context=dict(scope=scope)
        for mode,expected in ((3,True),(6,False),(None,False)):
            payload=self.sample(native_paired_flight_idle=dict(policy=IDLE_POLICY,mode=mode))
            self.assertTrue(self.bridge.receive(payload))
            sample=self.bridge.player_sample('scene1',self.actor,10001)
            self.assertIs(project_idle(context,sample)['original_paired_flight_idle'],expected)
        for payload in (self.sample(native_paired_flight_idle=dict(policy=IDLE_POLICY,mode=True)),
                        self.sample(native_paired_flight_idle=dict(policy='battle',mode=3)),
                        dict(sample,actor=str(self.actor+1)),dict(sample,scene='old')):
            with self.assertRaises(ValueError):
                project_idle(context,payload)
        self.assertEqual(project_idle(context,self.sample()),context)
        self.now+=1.01
        self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
    def test_scene_role_and_map_context_rejection(self):
        self.activate();self.bridge.receive(self.sample())
        for changes in [dict(scene='old'),dict(actor=str(self.actor+1)),dict(map_id=10002)]:
            self.assertFalse(self.bridge.receive(self.sample(**changes)))
        self.bridge.activate('scene2',self.actor+1,10002)
        self.assertFalse(self.bridge.receive(self.sample()))
        self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
        self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001,fresh=False))
        self.assertIsNone(self.bridge.player_sample('scene2',self.actor+1,10002))
        self.assertTrue(self.bridge.receive(self.sample(scene='scene2',actor=str(self.actor+1),map_id=10002)))
    def test_deactivate_and_rebind_invalidate(self):
        self.activate();self.bridge.receive(self.sample());self.bridge.deactivate()
        self.assertFalse(self.bridge.receive(self.sample()));self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
        self.assertEqual(self.sent[-1],dict(type='npc_scene_context',payload=None))
        self.activate();self.bridge.receive(self.sample());other=[];self.bridge.bind(other.append)
        self.assertIsNone(self.bridge.player_sample('scene1',self.actor,10001))
        self.assertEqual(other[-1]['payload']['actor'],str(self.actor))
    def test_activation_before_sender_bind_is_delivered(self):
        b=TerrainBridge(clock=lambda:self.now);self.assertFalse(b.activate('scene1',self.actor,10001))
        b.bind(self.sent.append);self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
    def test_committed_damage_preserves_each_hit_color_and_rejects_stale_scene(self):
        self.activate()
        scope=(self.actor,10001,'scene1',0)
        target=0x2000000012345
        plans=[dict(caster=self.actor,target=target,damage=1432,new_hp=(8568,10000),hits=[
                   dict(damage=420,new_hp=9580,critical=False),
                   dict(damage=1012,new_hp=8568,critical=True)]),
               dict(caster=self.actor,target=0x2000000012346,damage=0,new_hp=(10000,10000),
                    hits=[dict(damage=0,new_hp=10000,critical=False)])]
        show_committed_damage(self.bridge,scope,plans)
        self.assertEqual(self.sent[-1],dict(type='npc_damage_numbers',payload=dict(
            scene='scene1',actor=str(self.actor),map_id=10001,
            hits=[dict(target=str(target),amount=420,critical=False),
                  dict(target=str(target),amount=1012,critical=True)])))
        self.bridge.activate('scene2',self.actor,10001)
        show_committed_damage(self.bridge,scope,plans)
        self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
    def test_committed_multihit_fallback_matches_each_native_damage_row(self):
        from native_dungeon_packets import append_damage_feedback
        from skill_protocol import build_cast_visual_probe
        self.activate()
        target=0x2000000012345
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(16105101,self.actor,110,routine=0x100)
        packets=(append_damage_feedback(visual,[(target,420,9580,0)]),
                 append_damage_feedback(visual,[(target,1012,8568,1)]))
        plan=dict(caster=self.actor,target=target,damage=1432,new_hp=(8568,10000),hits=[
            dict(damage=420,new_hp=9580,critical=False),
            dict(damage=1012,new_hp=8568,critical=True)])
        show_committed_damage(self.bridge,scope,[plan],native_packets=packets)
        self.assertEqual(self.sent[-1],dict(type='npc_damage_numbers',payload=dict(
            scene='scene1',actor=str(self.actor),map_id=10001,when_native_record_missing=True,
            hits=[dict(target=str(target),amount=420,critical=False,current_hp=9580),
                  dict(target=str(target),amount=1012,critical=True,current_hp=8568)])))
    def test_identical_damage_rows_pair_once_per_committed_hit_after_healing(self):
        from native_dungeon_packets import append_damage_feedback
        from skill_protocol import build_cast_visual_probe
        self.activate()
        target=0x2000000012345
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(16105101,self.actor,110,routine=0x100)
        packet=append_damage_feedback(visual,[(target,420,9580,0)])
        plan=dict(caster=self.actor,target=target,damage=840,new_hp=(9580,10000),hits=[
            dict(damage=420,new_hp=9580,critical=False),
            dict(damage=420,new_hp=9580,critical=False)])
        show_committed_damage(self.bridge,scope,[plan],native_packets=(packet,packet))
        self.assertEqual(len(self.sent),2)
        self.assertTrue(self.sent[-1]['payload']['when_native_record_missing'])
        self.assertEqual(self.sent[-1]['payload']['hits'],[
            dict(target=str(target),amount=420,critical=False,current_hp=9580)]*2)
    def test_native_total_row_supplements_each_hit_only_if_its_record_is_missing(self):
        from native_dungeon_packets import append_damage_feedback
        from skill_protocol import build_cast_visual_probe
        self.activate()
        target=0x2000000012345
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(16105101,self.actor,110,routine=0x100)
        packet=append_damage_feedback(visual,[(target,1432,8568,1)])
        plan=dict(caster=self.actor,target=target,damage=1432,new_hp=(8568,10000),hits=[
            dict(damage=420,new_hp=9580,critical=False),
            dict(damage=1012,new_hp=8568,critical=True)])
        show_committed_damage(self.bridge,scope,[plan],native_packets=(packet,))
        self.assertEqual(len(self.sent),2)
        self.assertTrue(self.sent[-1]['payload']['when_native_record_missing'])
        self.assertEqual(self.sent[-1]['payload']['hits'],[dict(
            target=str(target),amount=1432,current_hp=8568,critical=True,
            display_hits=[dict(amount=420,critical=False),dict(amount=1012,critical=True)])])
    def test_disjoint_critical_and_soul_hits_keep_each_split_when_native_total_missing(self):
        from native_dungeon_damage import damage_row
        from native_dungeon_packets import append_damage_feedback
        from skill_protocol import build_cast_visual_probe
        self.activate();target=0x2000000012345
        plan=dict(caster=self.actor,target=target,damage=600,new_hp=(400,1000),hits=[
            dict(damage=200,new_hp=800,critical=False,raw_damage=100,mitigation=1,extra_attack_damage=100),
            dict(damage=400,new_hp=400,critical=True,raw_damage=300,mitigation=1,extra_attack_damage=100)])
        visual=build_cast_visual_probe(18101101,self.actor,110,routine=0x100)
        row=damage_row(target,plan)
        self.assertEqual(row,(target,600,400,1,200,0))
        packet=append_damage_feedback(visual,[row])
        show_committed_damage(self.bridge,(self.actor,10001,'scene1',0),[plan],native_packets=(packet,))
        self.assertEqual(self.sent[-1]['payload']['hits'],[dict(target=str(target),amount=600,current_hp=400,
            critical=True,display_hits=[dict(amount=200,critical=False,extra=100,weather=0),
                                        dict(amount=400,critical=True,extra=100,weather=0)])])

    def test_zero_damage_critical_matches_native_total_without_recoloring_the_positive_hit(self):
        from native_dungeon_packets import append_damage_feedback
        from skill_protocol import build_cast_visual_probe
        self.activate()
        target=0x2000000012345
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(16105101,self.actor,110,routine=0x100)
        packet=append_damage_feedback(visual,[(target,420,9580,1)])
        plan=dict(caster=self.actor,target=target,damage=420,new_hp=(9580,10000),hits=[
            dict(damage=0,new_hp=10000,critical=True),dict(damage=420,new_hp=9580,critical=False)])
        show_committed_damage(self.bridge,scope,[plan],native_packets=(packet,))
        self.assertEqual(len(self.sent),2)
        self.assertTrue(self.sent[-1]['payload']['when_native_record_missing'])
        self.assertEqual(self.sent[-1]['payload']['hits'],[dict(
            target=str(target),amount=420,current_hp=9580,critical=True,
            display_hits=[dict(amount=420,critical=False)])])
    def test_cancel_groups_unfinished_height_queries_and_ignores_late_answers(self):
        self.activate()
        point=dict(key='probe',x=1,y=2,layer=0)
        tickets=[self.bridge.request('scene1',self.actor,10001,[point],0) for _ in range(3)]
        payloads=[row['payload'] for row in self.sent if row['type']=='npc_height_query']
        def answer(index):
            return self.bridge.receive(dict(payloads[index],kind='npc_height_result',points=[dict(point,ok=False)]))
        self.assertTrue(answer(2))
        self.bridge.cancel_heights(tickets)
        self.assertEqual(self.sent[-1],dict(type='npc_height_cancel',payload=dict(
            scene='scene1',actor=str(self.actor),map_id=10001,request_ids=tickets[:2])))
        self.assertTrue(all(self.bridge.take(ticket) is None for ticket in tickets))
        self.assertTrue(all(not answer(index) for index in range(len(tickets))))
        before=len(self.sent);self.bridge.cancel_heights(tickets)
        self.assertEqual(len(self.sent),before)
    def test_gather_query_reuses_only_exact_pending_geometry(self):
        args=('scene1',self.actor,10001,[dict(key='gather',x=1,y=2,layer=0)])
        ticket=self.bridge.request(*args,10,gather_group='a'*16)
        self.assertEqual(self.bridge.request(*args,10,gather_group='a'*16),ticket)
        self.assertEqual(len(self.sent),1)
        self.assertNotEqual(self.bridge.request(*args,11,gather_group='a'*16),ticket)
        self.assertNotEqual(self.bridge.request(*args,10,gather_group='b'*16),ticket)
        self.assertEqual(len(self.sent),3)
    def test_primary_number_fallback_carries_exact_committed_hp_and_critical(self):
        from native_dungeon_packets import append_damage_feedback
        from npc_terrain import show_native_damage_if_missing
        from skill_protocol import build_cast_visual_probe
        self.activate()
        target=0x2000000012345
        other_player=0x1000000012346
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(16105101,self.actor,110,routine=0x100)
        packet=append_damage_feedback(visual,[(target,27,0,1),(other_player,20,80,0)])
        show_native_damage_if_missing(self.bridge,scope,packet[:-1])
        show_native_damage_if_missing(self.bridge,scope,visual)
        show_native_damage_if_missing(self.bridge,(other_player,10001,'scene1',0),packet)
        self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
        show_native_damage_if_missing(self.bridge,scope,packet)
        self.assertEqual(self.sent[-1],dict(type='npc_damage_numbers',payload=dict(
            scene='scene1',actor=str(self.actor),map_id=10001,when_native_record_missing=True,
            hits=[dict(target=str(target),amount=27,current_hp=0,critical=True)])))
        self.bridge.activate('scene2',self.actor,10001)
        show_native_damage_if_missing(self.bridge,scope,packet)
        self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
    def test_owned_source_pairing_preserves_separate_direct_hit(self):
        from native_dungeon_packets import append_damage_feedback
        from npc_terrain import show_native_damage_if_missing
        from skill_protocol import build_cast_visual_probe
        self.activate()
        source=0x2000000012341;target=0x2000000012345
        scope=(self.actor,10001,'scene1',0)
        visual=build_cast_visual_probe(11141037,source,111,routine=0x100)
        packet=append_damage_feedback(visual,[(target,27,73,1)])
        show_native_damage_if_missing(self.bridge,scope,packet)
        show_native_damage_if_missing(self.bridge,scope,packet,owned_source=source+1)
        self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
        hit=dict(source=str(source),target=str(target),amount=27,current_hp=73,critical=True)
        show_native_damage_if_missing(self.bridge,scope,packet,owned_source=source)
        self.assertEqual(self.sent[-1]['payload']['hits'],[hit])
        plans=[dict(caster=source,target=target,damage=27,new_hp=(73,100),
                    hits=[dict(damage=27,new_hp=73,critical=True)]),
               dict(caster=source,target=target,damage=27,new_hp=(46,100),
                    hits=[dict(damage=27,new_hp=46,critical=True)])]
        self.assertTrue(show_committed_damage(self.bridge,scope,plans,native_packets=(packet,)))
        direct,conditional=[message['payload'] for message in self.sent[-2:]]
        self.assertEqual(direct['hits'],[dict(target=str(target),amount=27,critical=True,other_caster=True)])
        self.assertNotIn('when_native_record_missing',direct)
        self.assertEqual(conditional['hits'],[hit])
        self.assertTrue(conditional['when_native_record_missing'])
    def test_corrupt_coordinate_and_type_samples_rejected(self):
        self.activate()
        for changes in [dict(actor=self.actor),dict(map_id=10001.0),dict(position=[269465,362800,5594,True]),
                        dict(physical_position=[float('nan'),1,1]),dict(z_factor=True),dict(z_factor=3),
                        dict(position=[269465,362800,5593,0]),dict(physical_position=[2**31,1,1]),dict(position=[True,2,3,0])]:
            self.assertFalse(self.bridge.receive(self.sample(**changes)),changes)
        self.assertFalse(self.bridge.receive(None));self.assertFalse(self.bridge.receive({}))
    def test_negative_physics_truncation(self):
        self.activate();p=self.sample(position=[-1,-2,-3,0],physical_position=[-1.9,-2.1,-6.9])
        self.assertTrue(self.bridge.receive(p))
    def test_optional_actual_native_water_known_unknown_are_distinct_and_scoped(self):
        self.activate()
        for known,value in((True,True),(True,False),(False,None)):
            water=dict(known=known,value=value,status_enum=24,reason='stable original status tree',nodes=2,bytes=300)
            p=self.sample(native_status=dict(water=water));self.assertTrue(self.bridge.receive(p))
            self.assertEqual(self.bridge.player_sample('scene1',self.actor,10001)['native_status']['water']['value'],value)
        for change in(dict(known=False,value=False),dict(known=True,value=None),dict(status_enum=2),dict(nodes=66),dict(bytes=16385)):
            bad=dict(water,**change)
            self.assertFalse(self.bridge.receive(self.sample(native_status=dict(water=bad))))
    def test_height_query_roundtrip_is_preserved(self):
        request=self.bridge.request('scene1',self.actor,10001,[dict(key='71',x=100,y=200,layer=0)],20)
        q=self.sent[-1];self.assertEqual(q['type'],'npc_height_query')
        reply=dict(kind='npc_height_result',request_id=request,scene='scene1',actor=str(self.actor),map_id=10001,
                   points=[dict(key='71',x=100,y=200,ok=True,wire_z=25,physical_z=50,z_factor=2)])
        self.assertTrue(self.bridge.receive(reply))
        self.assertEqual(self.bridge.take(request),dict(reply,points=[dict(reply['points'][0],layer=0)]))
        self.assertNotIn('layer',reply['points'][0])

    def test_height_reply_uses_bound_request_layer_and_rejects_conflicts(self):
        request=self.bridge.request('scene1',self.actor,10001,[dict(key='upper',x=100,y=200,layer=3)],20)
        point=dict(key='upper',x=100,y=200,ok=True,wire_z=25,physical_z=50,z_factor=2)
        reply=dict(kind='npc_height_result',request_id=request,scene='scene1',actor=str(self.actor),map_id=10001,points=[point])
        for layer in (0,True,3.0,None):
            self.assertFalse(self.bridge.receive(dict(reply,points=[dict(point,layer=layer)])))
            self.assertIsNone(self.bridge.take(request))
        self.assertTrue(self.bridge.receive(reply))
        self.assertEqual(self.bridge.take(request)['points'][0]['layer'],3)

    def test_optional_original_battle_field_is_consistent_scoped_and_unknown_on_failure(self):
        self.activate()
        water=dict(known=True,value=False,status_enum=24,reason='original dry fixture',nodes=0,bytes=10)
        for state in(-2147483648,0,1,2,3,2147483647):
            battle=dict(known=True,value=state==2,actor_state=state,reason='original actor state',bytes=298)
            self.assertTrue(self.bridge.receive(self.sample(native_status=dict(water=water,battle=battle))))
        battle=dict(known=False,value=None,actor_state=None,reason='actor changed',bytes=22)
        self.assertTrue(self.bridge.receive(self.sample(native_status=dict(water=water,battle=battle))))
        for fields in(dict(known=False,value=False),dict(known=True,value=True,actor_state=0),
                      dict(known=True,value=False,actor_state=True),dict(actor_state=2**31),dict(bytes=2049)):
            bad=dict(battle,**fields)
            self.assertFalse(self.bridge.receive(self.sample(native_status=dict(water=water,battle=bad))))
    def test_height_timeout_preserved(self):
        request=self.bridge.request('scene1',self.actor,10001,[dict(key='71',x=100,y=200)],20)
        self.now+=8;self.assertEqual(self.bridge.take(request),dict(timeout=True,points=[]))

    def test_height_reply_at_bridge_deadline_is_rejected(self):
        request = self.bridge.request('scene1', self.actor, 10001, [dict(key='71', x=100, y=200)], 20)
        reply = dict(kind='npc_height_result', request_id=request, scene='scene1', actor=str(self.actor), map_id=10001,
                     points=[dict(key='71', x=100, y=200, ok=True, wire_z=25, physical_z=50, z_factor=2)])
        self.now += 8
        self.assertFalse(self.bridge.receive(reply))
        self.assertEqual(self.bridge.take(request), dict(timeout=True, points=[]))

    def test_instance_exit_control_requires_current_private_scene_and_is_revoked(self):
        scene='ab'*16
        with self.assertRaises(ValueError):self.bridge.set_instance_ui(scene,self.actor,123)
        self.bridge.activate(scene,self.actor,10940)
        self.assertTrue(self.bridge.set_instance_ui(scene,self.actor,123))
        self.assertEqual(self.sent[-1],dict(type='instance_ui_context',payload=dict(active=True,
            scene=scene,actor=str(self.actor),map_id=10940,logic_id=13200,instance='123')))
        with self.assertRaises(ValueError):self.bridge.set_instance_ui(scene,self.actor+1,123)
        rebound=[];self.bridge.bind(rebound.append)
        self.assertEqual(rebound[-1],self.sent[-1])
        self.bridge.activate('cd'*16,self.actor,10011)
        self.assertIsNone(self.bridge.instance_ui_context)
        self.assertEqual(rebound[-2],dict(type='instance_ui_context',payload=None))

if __name__=='__main__':unittest.main()
