"""Real TerrainBridge with a detached sender/clock; no client/process/save IO.

These are transport ownership contracts, including negative tests for stale
handshakes. Native playback itself is covered by the separate fake-frame tests.
"""
from pathlib import Path
import copy
from dataclasses import replace
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge
from native_dungeon_intro_lifecycle import IntroLifecycle, Scope


class FakeSender:
    def __init__(self): self.messages=[]; self.failures=0
    def __call__(self,message):
        if self.failures:
            self.failures-=1
            raise RuntimeError('detached channel unavailable')
        self.messages.append(copy.deepcopy(message))
    def of(self,kind): return [m for m in self.messages if m['type']==kind]


class IntroBridgeTests(unittest.TestCase):
    def setUp(self):
        self.now=100.0
        self.t=TerrainBridge(clock=lambda:self.now)
        self.sender=FakeSender();self.t.bind(self.sender)
        self.bridge=self.t.enable_intros()
        self.scope=Scope(0x1000000004321,0x65A1234,10940,'ab'*16)
        self.npc=0x2000000006789
        self.arm()
        self.life=IntroLifecycle()
        self.life.context(self.scope,ready=True,alive=True,now=self.now)
        self.action=self.life.boss_spawned(1,'fixture:exact-resource',duration=5,now=self.now)[0]

    def arm(self,scope=None):
        s=scope or self.scope
        self.t.activate(s.scene,s.actor,s.map_id)
        self.t.set_instance_ui(s.scene,s.actor,s.instance,s.map_id,expanded=True)

    def start(self,*,action=None,mode='original',**changes):
        args=dict(npc_actor=self.npc,target_id=1182,duration_ms=5000,mode=mode)
        args.update(changes)
        return self.bridge.start(action or self.action,**args)

    def command(self): return self.sender.of('boss_intro_camera_command')[-1]['payload']

    def reply(self,*,status='prepared',op='start',command=None,**changes):
        c=command or self.command()
        result={k:c[k] for k in ('token','actor','instance','map_id','scene','logic_id','boss_id')}
        result.update(kind='boss_intro_camera_result',op=op,status=status,reason='fixture')
        result.update(changes)
        return result

    def test_enable_is_idempotent_and_uses_real_terrain(self):
        self.assertIs(self.bridge,self.t.enable_intros())
        self.assertIs(self.bridge.t,self.t)

    def test_heartbeat_requires_current_native_ui_and_scene(self):
        self.t.clear_instance_ui()
        self.assertFalse(self.bridge.heartbeat(self.scope))
        self.assertEqual(self.sender.of('boss_intro_camera_context'),[])
        self.arm()
        for changes in (dict(actor=self.scope.actor+1),dict(instance=self.scope.instance+1),
                        dict(scene='cd'*16),dict(map_id=10906)):
            self.assertFalse(self.bridge.heartbeat(replace(self.scope,**changes)))

    def test_exact_heartbeat_and_rate_limit(self):
        self.assertTrue(self.bridge.heartbeat(self.scope))
        want=dict(active=True,actor=str(self.scope.actor),instance=str(self.scope.instance),
                  map_id=10940,scene=self.scope.scene,logic_id=13200)
        self.assertEqual(self.sender.of('boss_intro_camera_context')[-1]['payload'],want)
        self.now+=.1;self.assertTrue(self.bridge.heartbeat(self.scope))
        self.assertEqual(len(self.sender.of('boss_intro_camera_context')),1)
        self.now+=.31;self.assertTrue(self.bridge.heartbeat(self.scope))
        self.assertEqual(len(self.sender.of('boss_intro_camera_context')),2)

    def test_start_only_sends_bound_plain_data_not_game_packets(self):
        self.assertTrue(self.start())
        c=self.command()
        self.assertEqual(c,dict(op='start',token=self.action.token,boss_id=1,
            actor=str(self.scope.actor),instance=str(self.scope.instance),map_id=10940,
            scene=self.scope.scene,logic_id=13200,target_id=1182,npc_actor=str(self.npc),
            duration_ms=5000,mode='original'))
        self.assertTrue(all(type(m)is dict and 'type'in m and 'payload'in m for m in self.sender.messages))
        self.assertEqual(self.t.waiting,{})
        self.assertEqual(self.t.results,{})

    def test_bad_start_types_and_ranges_reject(self):
        for changes in (dict(npc_actor=True),dict(npc_actor=0),dict(target_id=0),dict(target_id=2**31),
                        dict(duration_ms=True),dict(duration_ms=0),dict(duration_ms=15001),dict(mode='arbitrary')):
            with self.assertRaises(ValueError):self.start(**changes)
        with self.assertRaises(ValueError):self.start(action=replace(self.action,token=True))
        with self.assertRaises(ValueError):self.start(action=replace(self.action,token=2**53))
        self.assertEqual(self.sender.of('boss_intro_camera_command'),[])

    def test_start_foreign_scope_never_queues(self):
        for changes in (dict(actor=self.scope.actor+1),dict(instance=self.scope.instance+1),
                        dict(scene='cd'*16),dict(map_id=10906)):
            self.assertFalse(self.start(action=replace(self.action,scope=replace(self.scope,**changes))))
        self.assertEqual(self.sender.of('boss_intro_camera_command'),[])
        self.assertEqual(self.bridge.pending,{})

    def test_exit_only_map_has_no_fake_original_event(self):
        s=replace(self.scope,map_id=11611,scene='ef'*16)
        self.arm(s)
        action=replace(self.action,scope=s)
        self.assertTrue(self.start(action=action,mode='fallback'))
        self.assertIsNone(self.command()['logic_id'])
        # No original designer event exists here; original mode must be refused.
        try: accepted=self.start(action=replace(action,token=2),mode='original')
        except ValueError: accepted=False
        self.assertFalse(accepted)

    def test_each_result_identity_field_is_exact(self):
        self.start()
        for change in (dict(actor=str(self.scope.actor+1)),dict(instance=str(self.scope.instance+1)),
                       dict(map_id=10906),dict(scene='cd'*16),dict(logic_id=11001),dict(token=999)):
            self.assertFalse(self.t.receive(self.reply(**change)),change)
        self.assertEqual(self.bridge.take_events(),[])
        self.assertTrue(self.t.receive(self.reply()))

    def test_result_boss_identity_is_exact(self):
        self.start()
        self.assertFalse(self.t.receive(self.reply(boss_id=2)))
        self.assertFalse(self.t.receive(self.reply(boss_id=True)))

    def test_result_shape_and_pairing_rejects_unsupported_routes(self):
        self.start()
        for change in (dict(op='exit'),dict(status='done'),dict(token=True),dict(reason=['not text']),
                       dict(reason='x'*257),dict(op='stop',status='prepared'),
                       dict(op='stop',status='started'),dict(op='start',status='stopped')):
            self.assertFalse(self.t.receive(self.reply(**change)),change)
        self.assertFalse(self.t.receive(None))

    def test_original_started_requires_prepared_handshake(self):
        self.start()
        self.assertFalse(self.t.receive(self.reply(status='started')))
        self.assertTrue(self.t.receive(self.reply(status='prepared')))
        self.assertTrue(self.t.receive(self.reply(status='started')))

    def test_fallback_never_claims_original_prepared(self):
        self.start(mode='fallback')
        self.assertFalse(self.t.receive(self.reply(status='prepared')))
        self.assertTrue(self.t.receive(self.reply(status='started')))

    def test_adapted_only_three_exact_blood_cloth_targets_and_direct_start(self):
        for boss,target in((1,1099),(2,1216),(3,1292)):
            s=Scope(self.scope.actor,self.scope.instance,10298,self.scope.scene)
            self.arm(s);action=replace(self.action,scope=s,boss_id=boss,token=self.action.token+boss)
            self.assertTrue(self.start(action=action,mode='adapted',target_id=target))
            self.assertEqual(self.command()['mode'],'adapted');self.assertEqual(self.command()['logic_id'],13202)
            self.assertFalse(self.t.receive(self.reply(status='prepared')))
            self.assertTrue(self.t.receive(self.reply(status='started',reason='offline_original_target_without_near')))
            self.assertFalse(self.t.receive(self.reply(status='started')))
            self.bridge.revoke()

    def test_adapted_foreign_map_target_logic_or_boss_fails_closed(self):
        with self.assertRaisesRegex(ValueError,'exact Blood-cloth'):self.start(mode='adapted',target_id=1099)
        s=Scope(self.scope.actor,self.scope.instance,10298,self.scope.scene);self.arm(s)
        for boss,target in((1,1216),(2,1099),(3,1216),(4,1292)):
            action=replace(self.action,scope=s,boss_id=boss)
            with self.assertRaisesRegex(ValueError,'exact Blood-cloth'):self.start(action=action,mode='adapted',target_id=target)
        self.t.instance_ui_context['logic_id']=13200
        self.assertFalse(self.start(action=replace(self.action,scope=s),mode='adapted',target_id=1099))

    def test_malformed_result_cannot_consume_valid_handshake_phase(self):
        self.start()
        self.assertFalse(self.t.receive(self.reply(status='prepared',reason=['invalid'])))
        self.assertTrue(self.t.receive(self.reply(status='prepared')))
        self.assertFalse(self.t.receive(self.reply(status='started',reason='x'*257)))
        self.assertTrue(self.t.receive(self.reply(status='started')))

    def test_event_queue_is_detached_from_caller_mutation(self):
        self.start();event=self.reply()
        self.assertTrue(self.t.receive(event));event['reason']='mutated'
        events=self.bridge.take_events();self.assertEqual(events[0]['reason'],'fixture')
        self.assertEqual(self.bridge.take_events(),[])

    def test_prepared_after_two_second_start_deadline_is_rejected(self):
        self.start();self.now+=2.001
        self.assertFalse(self.t.receive(self.reply(status='prepared')))
        self.assertEqual(self.bridge.take_events(),[])

    def test_stop_feedback_can_arrive_after_start_deadline_within_playback(self):
        self.start();self.assertTrue(self.t.receive(self.reply(status='prepared')))
        self.now+=.1;self.assertTrue(self.t.receive(self.reply(status='started')))
        self.now+=3
        self.assertTrue(self.t.receive(self.reply(op='stop',status='stopped')))

    def test_ui_cleared_result_does_not_reactivate_old_context(self):
        self.start();reply=self.reply();self.t.clear_instance_ui()
        self.assertFalse(self.t.receive(reply))
        self.assertEqual(self.bridge.take_events(),[])

    def test_native_context_mismatch_result_is_rejected_even_if_pending_retained(self):
        self.start();reply=self.reply()
        # Models a stale native-ready owner sample before higher-level revoke.
        with self.t.lock:self.t.context={**self.t.context,'map_id':10906}
        self.assertFalse(self.t.receive(reply))

    def test_scoped_stop_and_cleanup_permission(self):
        self.start()
        stop=self.life.finish(self.action.token,self.scope,now=self.now)[0]
        self.assertTrue(self.bridge.stop(stop))
        want=dict(op='stop',token=self.action.token,actor=str(self.scope.actor),
                  instance=str(self.scope.instance),map_id=10940,scene=self.scope.scene,logic_id=13200)
        self.assertEqual(self.command(),want)
        self.assertFalse(self.bridge.stop(stop))

    def test_foreign_stop_does_not_consume_real_pending_token(self):
        self.start()
        stop=self.life.finish(self.action.token,self.scope,now=self.now)[0]
        self.assertFalse(self.bridge.stop(replace(stop,scope=replace(self.scope,instance=self.scope.instance+1))))
        self.assertTrue(self.t.receive(self.reply()))
        self.assertTrue(self.bridge.stop(stop))

    def test_no_native_cleanup_sent_for_unowned_stop(self):
        self.start();before=len(self.sender.of('boss_intro_camera_command'))
        stop=self.life.context(None,ready=False,alive=False,now=self.now)[0]
        self.assertFalse(stop.cleanup_allowed)
        self.assertFalse(self.bridge.stop(stop))
        self.assertEqual(len(self.sender.of('boss_intro_camera_command')),before)
        self.assertEqual(self.bridge.pending,{})

    def test_revoke_and_real_deactivate_drop_all_late_replies(self):
        self.start();reply=self.reply();self.t.receive(reply)
        self.t.deactivate()
        self.assertIsNone(self.bridge.context);self.assertEqual(self.bridge.pending,{})
        self.assertEqual(self.bridge.take_events(),[]);self.assertFalse(self.t.receive(reply))
        self.assertEqual(self.sender.of('boss_intro_camera_context')[-1]['payload'],None)

    def test_real_actor_map_change_revokes_before_new_scene(self):
        self.start();reply=self.reply()
        self.t.activate('cd'*16,self.scope.actor+1,10906)
        self.assertFalse(self.t.receive(reply));self.assertIsNone(self.bridge.context)
        self.assertEqual(self.bridge.pending,{})

    def test_failed_heartbeat_send_does_not_cache_a_false_delivery(self):
        self.sender.failures=1
        self.assertFalse(self.bridge.heartbeat(self.scope))
        self.now+=.1;self.assertTrue(self.bridge.heartbeat(self.scope))
        self.assertEqual(len(self.sender.of('boss_intro_camera_context')),1)

    def test_sender_disconnect_cannot_return_cached_heartbeat_success(self):
        self.assertTrue(self.bridge.heartbeat(self.scope))
        self.t.bind(None);self.now+=.1
        self.assertFalse(self.bridge.heartbeat(self.scope))


if __name__=='__main__':unittest.main()
