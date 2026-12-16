"""实际Coordinator/ReplaySession入口、双owner与socket发送完成回执。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import copy,select,socket,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
from test_fashion_youyu_cast import YouyuCastTests,request as root_request
from test_fashion_youyu_delivery import YouyuDeliveryTests
from test_fashion_youyu_peers import request as invite_request
from native_local_server import ReplaySession,LocalServer
from native_items import response
from skill_protocol import build_cast_visual_probe
from fashion_youyu_effects import SOLO,material
from fashion_youyu_peers import Packet as PeerPacket
import fashion_youyu_protocol as wire


class YouyuSessionTests(unittest.TestCase):
    coordinator=YouyuDeliveryTests.coordinator
    no_packet=YouyuDeliveryTests.no_packet

    @classmethod
    def setUpClass(cls):YouyuCastTests.setUpClass()

    def setUp(self):
        f=self.f=YouyuCastTests();f.setUp();self.addCleanup(f.doCleanups)
        for owner in(f.a,f.b):
            c=self.coordinator(owner);c._iter_replies=lambda:iter(())
            owner.c=c;owner.replay=ReplaySession(CORE/'player_speed_candidate.dat',[c])
            owner.call(lambda owner=owner:owner.tx.publish(owner.current))

    def respond(self,owner,packet):return owner.call(lambda:owner.replay.respond(packet))

    def send(self,owner,packet):
        owner.call(lambda:LocalServer._send_response(None,owner.server,packet,owner.replay))
        if type(packet)is PeerPacket and not select.select([owner.client],[],[],.02)[0]:return False
        self.assertEqual(owner.receive(),bytes(packet))
        return True

    def drain(self,owner):
        iterator=owner.c.iter_replies();end=object();packets=[]
        while True:
            packet=owner.call(lambda:next(iterator,end))
            if packet is end:return packets
            if self.send(owner,packet):packets.append(packet)

    def consent(self):
        f=self.f;self.drain(f.a);self.drain(f.b)
        self.assertEqual(self.respond(f.a,invite_request(f.a.actor,f.b.actor)),[])
        self.assertIn(wire.INVITED,[int.from_bytes(p[4:8],'big')for p in self.drain(f.b)])
        self.assertEqual(self.respond(f.b,invite_request(f.b.actor,f.a.actor,mid=wire.ANSWER,result=0)),[])
        self.assertIn(wire.RESULT,[int.from_bytes(p[4:8],'big')for p in self.drain(f.a)])

    def start(self):
        self.consent();f=self.f;packet=root_request(f.a.actor,f.b.actor)
        self.assertEqual(self.respond(f.a,packet),[])
        return packet

    def committed(self):
        packet=self.start();f=self.f;packets={f.a.actor:[],f.b.actor:[]}
        for owner in(f.a,f.b,f.a,f.b,f.a,f.b,f.a,f.b):packets[owner.actor].extend(self.drain(owner))
        self.assertTrue(f.a.e.last_result['accepted']);return packet,packets

    def normal(self,owner,trace):
        packet=struct.pack('>IIIIQI',28,0xbeef,0,99,owner.actor,0xbeef)
        owner.c.experience=SimpleNamespace(recover=lambda:(trace.append('recover')or[]),pending=False)
        owner.c._handle_request=lambda mid,raw:[response(0xbeef,b'ordinary')]
        return packet

    def fallback(self,owner):
        packet=struct.pack('>IIIIQI',28,0xbeef,0,99,owner.actor,0xbeef)
        owner.c._handle_request=lambda mid,raw:None
        payload=response(0xbeef,b'fallback')
        owner.replay.groups[0xbeef]=[[(0xbeef,0,payload)]]
        return packet,payload

    def pending_solo(self):
        f=self.f;e=f.b.e
        raw=build_cast_visual_probe(SOLO,e.actor,70,routine=0x101,caster_direction=0.)
        ack=build_cast_visual_probe(SOLO,e.actor,70,routine=1,caster_direction=0.)
        row=copy.deepcopy(material()['raw_skills'][str(SOLO)])
        stage=dict(skill=SOLO,row=row,delay=0,hold=.8,open=raw,default=raw,behavior=row['behaviorID'])
        plan=dict(spell=SOLO,flow=70,scope=e.scope,generation=e.generation,stages=[stage],literal_book_anchor=SOLO)
        pending=dict(plan=plan,index=0,mode='open',next_at=f.now,binding={'charged':True},valid=True)
        def install():
            e.pending=pending;e.issued={ack:dict(valid=True,generation=e.generation,kind='root')}
            e.seen[(SOLO,70)]=True;f.b.speed_owner.cooldowns[SOLO]=f.now+3
        f.b.call(install)
        return pending,ack

    def test_actual_invite_cast_default_pipeline_and_duplicate_claim_never_replays_buffs(self):
        f=self.f;before=f.bytes();packet,roots=self.committed()
        self.assertEqual(f.bytes(),before)
        for packets in roots.values():self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 for p in packets))
        self.assertEqual(self.respond(f.a,packet),[])
        def phases():yield from f.a.c.accepted_combat(f.a.e._next_entry_phase())
        f.a.c._iter_replies=phases
        a=self.drain(f.a);b=self.drain(f.b)
        a_phase=[p for p in a if int.from_bytes(p[4:8],'big')==0x15f]
        b_phase=[p for p in b if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(len(a_phase),1);self.assertEqual(a_phase,b_phase)
        late=self.drain(f.a)+self.drain(f.b)
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0xda3 for p in a+b+late if p not in a_phase))
        self.assertEqual(self.drain(f.a),[]);self.assertEqual(self.drain(f.b),[])
        self.assertEqual(f.bytes(),before)

    def test_whole_normal_request_is_deferred_before_experience_and_replayed_once_after_commit(self):
        f=self.f;self.start();trace=[];packet=self.normal(f.a,trace)
        self.assertEqual(self.respond(f.a,packet),[]);self.assertEqual(trace,[])
        self.assertEqual(len(f.a.c._youyu_requests),1)
        for owner in(f.a,f.b,f.a,f.b,f.a,f.b,f.a,f.b):self.drain(owner)
        self.assertEqual(trace,['recover']);self.assertEqual(list(f.a.c._youyu_requests),[])
        self.drain(f.a);self.assertEqual(trace,['recover'])

    def test_ordinary_response_keeps_target_busy_until_actual_last_socket_send_and_failure_does_not_release(self):
        f=self.f;trace=[];packet=self.normal(f.b,trace);replies=self.respond(f.b,packet)
        self.assertEqual(trace,['recover']);self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        with patch.object(socket.socket,'sendall',side_effect=OSError('pending ordinary write')):
            with self.assertRaises(OSError):f.b.call(lambda:LocalServer._send_response(None,f.b.server,replies[0],f.b.replay))
        self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        self.send(f.b,replies[0]);self.assertNotIn(f.b.lease.token,f.casts.transactions.reply_busy)

    def test_target_iterator_is_protected_across_yield_and_source_cannot_reserve_before_drain(self):
        f=self.f;self.consent();trace=[]
        def ordinary():
            trace.append('first');yield response(0xbeef,b'first')
            trace.append('second');yield response(0xbeef,b'second')
        f.b.c._iter_replies=ordinary;iterator=f.b.c.iter_replies()
        first=f.b.call(lambda:next(iterator));self.assertEqual(trace,['first'])
        packet=root_request(f.a.actor,f.b.actor)
        self.assertEqual(self.respond(f.a,packet),[])
        self.assertIsNone(f.a.tx.tx.active);self.assertEqual(f.a.tx._deferred_cast,packet)
        self.send(f.b,first);second=f.b.call(lambda:next(iterator));self.assertEqual(trace,['first','second'])
        self.send(f.b,second);end=object();self.assertIs(f.b.call(lambda:next(iterator,end)),end)
        self.drain(f.a);self.assertIsNotNone(f.a.tx.tx.active)
        self.assertEqual(f.a.tx.root['plan']['flow'],71)

    def test_queued_requests_are_cleared_when_actual_role_is_cleared_before_old_entry(self):
        f=self.f;self.start();packet=self.normal(f.a,[]);self.respond(f.a,packet)
        f.a.call(f.a.c.clear_role)
        self.assertEqual(list(f.a.c._youyu_requests),[]);self.assertIsNone(f.a.c.fashion_youyu)
        self.assertNotIn(f.a.lease.token,f.casts.transactions.reply_busy)

    def test_exact_old_default_is_consumed_before_generic_combat_handlers(self):
        f=self.f;self.committed();default=f.a.call(f.a.e._next_entry_phase)[0]
        f.a.call(lambda:f.a.tx.run_gameplay(f.a.e.cancel,'other_accepted_cast'))
        with patch.object(f.a.c,'_accepted_normal_combat',return_value=[])as generic:
            result=f.a.call(lambda:f.a.c.accepted_combat([default]))
        self.assertEqual(result,[]);self.assertEqual(generic.call_args.args[0],[])

    def test_paused_ordinary_iterator_resumes_before_queued_request_without_losing_committed_packet(self):
        f=self.f;trace=[]
        def ordinary():
            trace.append('first');yield response(0xbeef,b'first')
            trace.append('second');yield response(0xbeef,b'second')
        f.a.c._iter_replies=ordinary;iterator=f.a.c.iter_replies()
        # 初次可见性包先沿实际send回执交付。
        self.drain(f.a);trace.clear()
        first=f.a.call(lambda:next(iterator));self.send(f.a,first)
        iterator.close()
        request=self.normal(f.a,trace)
        self.assertEqual(self.respond(f.a,request),[])
        packets=self.drain(f.a)
        self.assertEqual([p[12:]for p in packets],[b'second',b'ordinary'])
        self.assertEqual(trace,['first','second','recover'])

    def test_completed_private_instance_keeps_original_cosmetic_cast_permission(self):
        f=self.f;f.private()
        for owner in(f.a,f.b):
            draft=copy.deepcopy(owner.speed_owner.store.state);draft.travel['instance']['phase']='complete'
            owner.speed_owner.store._commit(draft)
            owner.call(lambda owner=owner:owner.tx.publish(owner.current))
        self.committed()
        self.assertEqual(len(f.a.speed_owner.store.state.travel['instance']['casts']),1)

    def test_fallback_reply_is_busy_until_socket_send_then_original_cast_resumes_without_client_retry(self):
        f=self.f;self.consent();request,payload=self.fallback(f.b)
        self.assertEqual(self.respond(f.b,request),[payload])
        self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        packet=root_request(f.a.actor,f.b.actor)
        self.assertEqual(self.respond(f.a,packet),[]);self.assertEqual(self.respond(f.a,packet),[])
        self.assertIsNone(f.a.tx.tx.active);self.assertEqual(f.a.tx._deferred_cast,packet)
        self.send(f.b,payload);self.assertEqual(f.b.replay.cursors[0xbeef],1)
        self.drain(f.a);self.assertIsNotNone(f.a.tx.tx.active)
        self.assertEqual(f.a.tx.root['plan']['sequence_id'],901)

    def test_deferred_unhandled_request_reaches_original_fallback_exactly_once(self):
        f=self.f;self.start();request,payload=self.fallback(f.b)
        self.assertEqual(self.respond(f.b,request),[]);self.assertEqual(f.b.replay.cursors[0xbeef],0)
        delivered=[]
        for owner in(f.a,f.b,f.a,f.b,f.a,f.b,f.a,f.b):
            packets=self.drain(owner)
            if owner is f.b:delivered.extend(packets)
        self.assertEqual(delivered.count(payload),1)
        self.assertEqual(f.b.replay.cursors[0xbeef],1)
        self.assertEqual(list(f.b.c._youyu_requests),[])
        self.assertNotIn(f.b.lease.token,f.casts.transactions.reply_busy)

    def test_deferred_cast_expires_with_original_consent_and_preserves_state_and_store(self):
        f=self.f;self.consent();request,payload=self.fallback(f.b);self.respond(f.b,request)
        packet=root_request(f.a.actor,f.b.actor);old=f.a.e.state;before=f.bytes()
        self.assertEqual(self.respond(f.a,packet),[]);f.now+=10.01
        delivered=self.drain(f.a)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in delivered],[0x17d,0x583])
        self.assertIsNone(f.a.tx._deferred_cast);self.assertIsNone(f.a.tx.tx.active)
        self.assertIs(f.a.e.state,old);self.assertEqual(f.bytes(),before)
        self.assertNotIn((20201199,71),f.a.e.seen)

    def test_join_retires_target_pending_solo_after_commit_without_recharging_or_installing_own_join_seen(self):
        f=self.f;pending,ack=self.pending_solo();cooldowns=dict(f.b.speed_owner.cooldowns)
        self.committed()
        self.assertIsNone(f.b.e.pending);self.assertIsNone(f.b.e.authorize(ack))
        self.assertEqual(f.b.call(f.b.e._next_entry_phase),[])
        self.assertEqual(f.b.speed_owner.cooldowns,cooldowns)
        self.assertNotIn((20201199,71),f.b.e.seen)
        self.assertIn((SOLO,70),f.b.e.seen)

    def test_aborted_join_preserves_target_pending_solo_and_issued_object(self):
        f=self.f;pending,ack=self.pending_solo();issued=f.b.e.issued
        self.start()
        with patch.object(f.a.tx.tx,'commit',side_effect=OSError('source authority failed')):
            for owner in(f.a,f.b,f.a,f.b,f.a,f.b,f.a,f.b):self.drain(owner)
        self.assertIs(f.b.e.pending,pending);self.assertIs(f.b.e.issued,issued)
        self.assertIsNotNone(f.b.e.authorize(ack))

    def test_queued_input_during_deferred_cast_does_not_stop_old_ordinary_poll(self):
        f=self.f;self.consent();request,payload=self.fallback(f.b);self.respond(f.b,request)
        packet=root_request(f.a.actor,f.b.actor);self.assertEqual(self.respond(f.a,packet),[])
        trace=[];ordinary=self.normal(f.a,trace);self.assertEqual(self.respond(f.a,ordinary),[])
        def old_poll():trace.append('old_poll');return iter(())
        f.a.c._iter_replies=old_poll
        self.assertEqual(self.drain(f.a),[])
        self.assertEqual(trace,['old_poll']);self.assertEqual(len(f.a.c._youyu_requests),1)
        self.assertEqual(f.a.tx._deferred_cast,packet)

    def test_deferred_old_cast_cannot_borrow_a_new_explicit_consent_after_target_pose_changes(self):
        f=self.f;self.consent();request,payload=self.fallback(f.b);self.respond(f.b,request)
        old_request=root_request(f.a.actor,f.b.actor);self.respond(f.a,old_request)
        old=f.a.tx._deferred_approval
        # 原273姿态退出后，以原SOLO脚本建立新姿态；底层原邀请通道再次明确同意。
        f.b.call(lambda:f.b.e.state['buffs'][str(f.b.actor)].pop('401273'))
        f.publish(f.b);f.solo(f.b);f.b.call(lambda:f.b.tx.publish(f.b.current));f.consent()
        current=f.a.call(lambda:f.service.approval(f.a.lease,f.b.actor));self.assertIsNot(current,old)
        self.send(f.b,payload);failed=self.drain(f.a)
        self.assertEqual(len(failed),1);self.assertEqual(int.from_bytes(failed[0][4:8],'big'),0x17d)
        self.assertIs(f.a.call(lambda:f.service.approval(f.a.lease,f.b.actor)),current)
        new_request=root_request(f.a.actor,f.b.actor,flow=72)
        self.assertEqual(self.respond(f.a,new_request),[])
        self.assertIs(f.a.tx.root['effects'].approval,current)

    def test_semantic_invite_rejection_returns_original_negative_result_without_disconnecting(self):
        f=self.f;packet=invite_request(f.a.actor,(1<<48)|99999)
        rejected=self.respond(f.a,packet)
        self.assertEqual(len(rejected),1);self.assertEqual(int.from_bytes(rejected[0][4:8],'big'),wire.RESULT)
        self.assertEqual(struct.unpack_from('>i',rejected[0],32)[0],1)
        self.send(f.a,rejected[0]);self.assertGreaterEqual(f.a.server.fileno(),0)
        self.assertEqual(f.casts.transactions.reserved,{})


if __name__=='__main__':unittest.main()
