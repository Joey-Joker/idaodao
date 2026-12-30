"""真实临时Entry与socket：旁观者姿态/速度、生命周期及提交回执去重。"""
from pathlib import Path
from unittest.mock import patch
import copy,socket,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
from test_fashion_youyu_session import YouyuSessionTests
from native_career_speed_owner import prepare,validate,merge_state,decode,KEY
from fashion_youyu_effects import SOLO
from native_raid_team import TeamRejected
from dataclasses import replace


class YouyuPeerStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):YouyuSessionTests.setUpClass()

    def setUp(self):
        case=self.case=YouyuSessionTests();case.setUp();self.addCleanup(case.doCleanups);self.f=case.f

    def stage_speed(self,owner,*,clear=False):
        def stage():
            e=owner.e;state=copy.deepcopy(e.state)
            if clear:state['buffs'][str(owner.actor)].pop('401273')
            speed=prepare(owner.speed_owner,e,state,self.f.context(owner));validate(speed)
            e.state=merge_state(speed,state)
            return speed
        return owner.call(stage)

    def test_native_pose_is_delivered_after_actual_enter_and_required_before_invitation(self):
        f=self.f;f.b.call(f.b.tx.publish_current)
        frames=f.a.frames();self.assertEqual([x.kind for x in frames],['enter','buff_add'])
        self.assertFalse(f.a.send(frames[1]));self.assertTrue(f.a.send(frames[0]));f.b.flush()
        with self.assertRaisesRegex(TeamRejected,'姿态尚未交付'):f.a.request(f.b.actor)
        self.assertTrue(f.a.send(frames[1]));packet=frames[1].packet
        serial=f.b.e.state['buffs'][str(f.b.actor)]['401273']['serial']
        self.assertEqual(struct.unpack_from('>QiIQIBIHB',packet,12),(f.b.actor,1,401273,f.b.actor,serial,1,0,1,0))
        self.assertIsNotNone(f.a.request(f.b.actor))
        self.assertEqual(f.a.frames(),[])

    def test_pose_replacement_requires_old_instance_remove_before_new_add_and_rejects_stale_remove(self):
        f=self.f;self.case.drain(f.a);self.case.drain(f.b)
        old=f.b.current.buffs[0];f.buff(f.b,401273,anchor=SOLO)
        frames=f.a.frames();self.assertEqual([x.kind for x in frames],['buff_remove','buff_add'])
        self.assertEqual(frames[0].buff,old);self.assertFalse(f.a.send(frames[1]))
        self.assertTrue(f.a.send(frames[0]));self.assertTrue(f.a.send(frames[1]))
        self.assertFalse(f.a.send(frames[0]));self.case.no_packet(f.a)
        key=f.b.current.key(f.b.lease)
        self.assertEqual(f.service.shown_buffs[f.a.lease.token][key][401273].serial,frames[1].buff.serial)

    def test_speed_only_change_uses_original_da3_without_stationary_move_and_keeps_source_fields(self):
        f=self.f;f.b.call(f.b.tx.publish_current);self.case.drain(f.a);self.case.drain(f.b)
        speed=self.stage_speed(f.b);self.case.send(f.b,speed.packets[0]);f.b.call(f.b.tx.publish_current)
        frames=f.a.frames();self.assertEqual([x.kind for x in frames],['speed'])
        self.assertTrue(f.a.send(frames[0]));self.assertEqual(frames[0].packet,speed.packets[0])
        value=decode(frames[0].packet);self.assertEqual((value['actor'],value['walk'],value['back']),(f.b.actor,140,0))
        self.assertEqual(f.a.frames(),[])

    def test_failed_speed_send_does_not_ack_and_superseded_frame_does_not_publish_old_speed(self):
        f=self.f;f.b.call(f.b.tx.publish_current);self.case.drain(f.a);self.case.drain(f.b)
        self.stage_speed(f.b);f.b.call(f.b.tx.publish_current);frame=f.a.frames()[0]
        key=f.b.current.key(f.b.lease);before=f.service.shown_speed[f.a.lease.token][key]
        with patch.object(socket.socket,'sendall',side_effect=OSError('peer speed write failed')):
            with self.assertRaises(OSError):f.a.send(frame)
        self.assertEqual(f.service.shown_speed[f.a.lease.token][key],before)
        self.stage_speed(f.b,clear=True);f.b.call(f.b.tx.publish_current)
        self.assertFalse(f.a.send(frame));self.case.no_packet(f.a)

    def test_successful_root_shared_buffs_are_not_readded_by_peer_refresh(self):
        f=self.f;request,roots=self.case.committed()
        for actor,packets in roots.items():
            adds=[(int.from_bytes(p[12:20],'big'),int.from_bytes(p[24:28],'big'),int.from_bytes(p[36:40],'big'))
                for p in packets if int.from_bytes(p[4:8],'big')==0x161]
            self.assertEqual(len(adds),6);self.assertEqual(len(adds),len(set(adds)))
        for owner in(f.a,f.b,f.a,f.b):
            packets=self.case.drain(owner)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x161,0x162,7)for p in packets))

    def test_committed_overlay_suppresses_stale_precommit_pose_packet_until_own_publication(self):
        f=self.f
        stale=next(frame for frame in f.a.frames()if frame.kind=='buff_add')
        self.case.consent()
        from test_fashion_youyu_cast import request
        self.case.respond(f.a,request(f.a.actor,f.b.actor))
        for owner in(f.a,f.b,f.a,f.b,f.a,f.b):self.case.drain(owner)
        self.case.drain(f.a)
        self.assertFalse(f.a.send(stale));self.case.no_packet(f.a)
        view=f.a.call(lambda:f.service._view(f.b.lease))
        self.assertNotIn(401273,{row.id for row in view.buffs})

    def test_publication_reads_one_context_and_rejects_unknown_native_facing_without_fabrication(self):
        f=self.f;context=f.a.tx.tx.context
        with patch.object(f.a.tx.tx,'context',wraps=context)as read:
            self.assertTrue(f.a.call(f.a.tx.publish_current));self.assertEqual(read.call_count,1)
        actual=f.a.call(lambda:f.service._view(f.a.lease))
        self.assertEqual(actual.generation,id(f.a.e));self.assertEqual(actual.role,tuple(f.a.c.role[k]for k in('actor_id','name','model','career','level')))
        missing=dict(context());missing.pop('original_native_facing_radians')
        with patch.object(f.a.tx.tx,'context',return_value=missing):self.assertFalse(f.a.call(f.a.tx.publish_current))
        self.assertNotIn(f.a.lease.token,f.service.views);self.assertNotIn(f.a.lease.token,f.casts.snapshots)

    def test_scene_infinite_lifetime_is_not_mistaken_for_original_forever_pose(self):
        f=self.f;e=f.a.e;context=f.context(f.a)
        def ordinary_scene():
            state=e.fresh_state(context['scope']);e.add_buff(state,e.actor,401273,0,[],lifetime='scene',literal_book=True)
            state['buffs'][str(e.actor)]['401273'].update(literal_book_source=SOLO,literal_book_anchor=SOLO)
            e.state=state;e.scope=context['scope']
        f.a.call(ordinary_scene)
        with self.assertRaisesRegex(ValueError,'native Buff wire differs'):f.a.call(f.a.tx.publish_current)

    def test_committed_target_speed_reaches_observer_while_target_own_root_is_still_unsent(self):
        f=self.f;self.case.start()
        for owner in(f.a,f.b,f.a,f.b,f.a,f.b):self.case.drain(owner)
        first=self.case.drain(f.a)
        held=f.poll(f.b);self.assertEqual(held.status,'committed')
        self.assertTrue(f.b.call(lambda:f.b.tx.blocked))
        self.assertEqual(f.b.e.state['status'][KEY]['effective'],(140,0))
        values=[decode(bytes(p))for p in first if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertIn((f.b.actor,140,0),[(v['actor'],v['walk'],v['back'])for v in values])
        later=[]
        for _ in range(4):
            later.extend(self.case.drain(f.a));f.b.call(f.b.tx.network_replies)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 and int.from_bytes(p[12:20],'big')==f.b.actor for p in later))


if __name__=='__main__':unittest.main()
