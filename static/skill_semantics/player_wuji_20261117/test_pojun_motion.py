"""无迹·破军真人水平击退的双真实owner事务集成。"""
import copy,math,struct,unittest
from unittest.mock import patch

from static.skill_semantics.player_wuji_20261117 import test_main as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from native_raid_actor_protocol import MOVE
from native_player_combat_skills import WUJI
from native_player_combat_wuji_motion import ATTR,DISTANCE,POLICY


class WujiPojunPlayerMotionTests(unittest.TestCase):
    def setUp(self):
        self.w=fixture.PlayerWujiTests();self.w.setUp();self.addCleanup(self.w.doCleanups)
        self.x=self.w.x

    def submitted(self):
        self.w.cast();x=self.x
        for _ in range(20):
            x.ground();x.a.pump()
            if self.w.jobs():return self.w.jobs()[-1]
            x.now+=.1
            for owner in(x.a,x.b):owner.call(owner.sample)
        self.fail(x.a.events[-8:])

    def immune(self):
        x=self.x;e=x.b.e;state=e.fresh_state(e.scope)
        state.setdefault('status',{}).setdefault('career_effect_leases',{})['player-wuji-test-immune']=dict(
            target=e.actor,scope=e.scope,generation=id(e),until=x.now+30,source=WUJI,kind='stats',
            modifiers={'immune_control':True})
        e.state=state;x.b.c.fashion_youyu.publish_current()

    def hit(self,*,selected=True):
        if selected:select_knack(self.x,44704,18114300)
        self.w.ready();self.w.cast();job=self.w.finish()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
        return job

    def pending_ground(self):
        x=self.x
        state=x.b.call(lambda:x.b.c.player_combat.wuji_motion)
        self.assertIsNotNone(state)
        if state.ticket is None:
            x.b.call(lambda:x.b.c.player_combat.poll())
            state=x.b.call(lambda:x.b.c.player_combat.wuji_motion)
        self.assertIsNotNone(state.ticket)
        return state

    def answer_ground(self,*,ok=True):
        x=self.x;state=self.pending_ground()
        self.assertTrue(x.b.terrain.receive(dict(kind='npc_height_result',request_id=state.ticket,
            scene=state.prepared.before_scope[2],actor=str(state.prepared.entry.actor),
            map_id=state.prepared.before_scope[1],points=[dict(point,ok=ok,physical_z=3000,
                wire_z=1500,z_factor=2)for point in state.points])))
        packets=x.b.call(lambda:x.b.c.player_combat.poll())
        return state,packets

    def test_selected_pojun_commits_then_issues_one_grounded_six_metre_path(self):
        job=self.hit();x=self.x
        state,packets=self.answer_ground()
        self.assertEqual(len(packets),2)
        self.assertEqual(int.from_bytes(packets[0][4:8],'big'),MOVE)
        self.assertEqual(int.from_bytes(packets[1][4:8],'big'),MOVE)
        self.assertEqual(int.from_bytes(packets[1][12:20],'big'),x.b.e.actor)
        live=x.b.call(lambda:getattr(x.b.e,ATTR))
        self.assertEqual(live.row['source_event'],job.request.token)
        self.assertEqual(live.row['motion_policy'],POLICY)
        path=x.b.call(lambda:x.b.c.player_combat.wuji_motion.path)
        self.assertAlmostEqual(math.dist(path[0][:2],path[-1][:2]),DISTANCE,delta=2)
        movement=x.b.call(lambda:copy.deepcopy(vars(x.b.c.movement)))
        point=struct.pack('>iiiB',x.b.x+50,x.b.y,1500,0)
        for mid,body in((4,struct.pack('>i',1)+point+struct.pack('>IBfIiB',1,1,0.,600,0,0)),(0xc,point)):
            self.assertEqual(x.b.dispatch(x.b.raw(mid,body)),[])
            self.assertEqual(x.b.call(lambda:vars(x.b.c.movement)),movement)
        self.assertEqual(x.b.call(lambda:x.b.c.player_combat.poll()),[])
        x.now+=1.01
        for owner in(x.a,x.b):owner.call(owner.sample)
        self.assertEqual(x.b.call(lambda:x.b.c.player_combat.poll()),[])
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,ATTR)))
        self.assertNotIn('knockback',x.b.state()['entry']['status']['player_control_layers'])

    def test_unselected_pojun_does_not_install_player_knockback(self):
        self.hit(selected=False)
        self.assertIsNone(self.x.b.call(lambda:self.x.b.c.player_combat.wuji_motion))

    def test_control_immunity_suppresses_player_knockback(self):
        x=self.x;select_knack(x,44704,18114300);self.w.ready();self.w.cast()
        x.b.call(self.immune)
        job=self.w.finish();self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))

    def test_store_failure_does_not_install_motion_and_retry_installs_once(self):
        x=self.x;select_knack(x,44704,18114300);self.w.ready()
        job=self.submitted();before=x.b.state()['file']
        with patch.object(x.b.store,'_commit',side_effect=OSError('pojun receiver Store retry')):
            x.b.pump()
        self.assertFalse(job.target_committed)
        self.assertEqual(x.b.state()['file'],before)
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        x.now+=.26
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.b.pump();x.a.pump()
        self.assertTrue(job.target_committed and job.ack.accepted)
        first=x.b.call(lambda:x.b.c.player_combat.wuji_motion)
        self.assertIsNotNone(first)
        x.b.call(lambda:x.b.c.player_combat.poll())
        second=x.b.call(lambda:x.b.c.player_combat.wuji_motion)
        self.assertEqual(first.prepared.token,second.prepared.token)

    def test_receiver_generation_change_cancels_pending_ground_query(self):
        self.hit();x=self.x
        state=self.pending_ground()
        x.b.call(lambda:setattr(x.b.e,'generation',x.b.e.generation+1))
        packets=x.b.call(lambda:x.b.c.player_combat.poll())
        self.assertEqual(packets,[])
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertNotIn(state.ticket,x.b.terrain.waiting)

    def test_rejected_ground_keeps_committed_damage_without_motion(self):
        self.hit();x=self.x;before=x.b.state()
        state,packets=self.answer_ground(ok=False)
        self.assertEqual(packets,[])
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,ATTR)))
        self.assertNotIn(state.ticket,x.b.terrain.waiting)
        self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(x.b.state()['hp'],before['hp'])
        reason=[row['reason']for name,row in x.b.events if name=='player_wuji_knockback_rejected'][-1]
        self.assertEqual(reason,'Counter terrain point binding failed')

    def test_latest_control_immunity_cancels_pending_query(self):
        self.hit();x=self.x;state=self.pending_ground()
        x.b.call(self.immune)
        self.assertEqual(x.b.call(lambda:x.b.c.player_combat.poll()),[])
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertNotIn(state.ticket,x.b.terrain.waiting)
        reason=[row['reason']for name,row in x.b.events if name=='player_wuji_knockback_rejected'][-1]
        self.assertEqual(reason,'latest_control_immunity')

    def test_source_disconnect_cancels_receiver_query(self):
        self.hit();x=self.x;state=self.pending_ground();hp=x.b.state()['hp']
        x.a.close()
        packets=x.b.call(lambda:x.b.c.player_combat.poll())
        self.assertFalse(any(int.from_bytes(packet[4:8],'big')==MOVE for packet in packets))
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertNotIn(state.ticket,x.b.terrain.waiting)
        self.assertEqual(x.b.state()['hp'],hp)

    def test_receiver_disconnect_closes_owner_and_cancels_query(self):
        self.hit();x=self.x;state=self.pending_ground()
        service=x.b.call(lambda:x.b.c.player_combat)
        x.b.close()
        self.assertTrue(service.closed)
        self.assertIsNone(service.wuji_motion)
        self.assertNotIn(state.ticket,x.b.terrain.waiting)

    def test_receiver_disconnect_clears_installed_knockback_control(self):
        job=self.hit();x=self.x;_,packets=self.answer_ground()
        self.assertEqual(len(packets),2)
        service=x.b.call(lambda:x.b.c.player_combat)
        x.b.call(lambda:service.close('fixture_disconnect'))
        self.assertTrue(service.closed)
        self.assertIsNone(service.wuji_motion)
        self.assertFalse(x.b.call(lambda:hasattr(x.b.e,ATTR)))
        state=x.b.state()['entry']['status']
        self.assertNotIn('knockback',state['player_control_layers'])
        row=state['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['control'],'knockup')
        self.assertNotEqual(row['source_event'],job.request.token)
        x.b.close()

    def test_duel_finish_cancels_receiver_query(self):
        self.hit();x=self.x;state=self.pending_ground();hp=x.b.state()['hp']
        x.a.call(lambda:x.service.relations.finish(x.a.c.player_combat.lease,'fixture_finished'))
        packets=x.b.call(lambda:x.b.c.player_combat.poll())
        self.assertFalse(any(int.from_bytes(packet[4:8],'big')==MOVE for packet in packets))
        self.assertIsNone(x.b.call(lambda:x.b.c.player_combat.wuji_motion))
        self.assertNotIn(state.ticket,x.b.terrain.waiting)
        self.assertEqual(x.b.state()['hp'],hp)


if __name__=='__main__':unittest.main()
