"""实际Coordinator/ReplaySession/LocalServer socket路径的本方退组补偿。"""
from pathlib import Path
from unittest.mock import patch
import copy,select,socket,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_session as fixture
from fashion_youyu_group_cleanup import Packet
from fashion_youyu_effects import JOIN,LEAVE
from native_career_speed_owner import decode,KEY
from native_local_server import LocalServer


class YouyuGroupCleanupSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuSessionTests.setUpClass()

    def setUp(self):
        self.case=fixture.YouyuSessionTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.f=self.case.f;self.case.committed()
        self.groups=self.f.casts.transactions.groups;self.group=self.groups.current(self.f.b.lease)

    def collect(self,owner):
        packets=owner.call(lambda:list(owner.c.iter_replies()))
        return [packet for packet in packets if type(packet)is Packet]

    def send(self,owner,packet,*,expected=True):
        owner.call(lambda:LocalServer._send_response(None,owner.server,packet,owner.replay))
        ready=bool(select.select([owner.client],[],[],.02)[0])
        self.assertIs(ready,expected)
        if ready:self.assertEqual(owner.receive(),bytes(packet))

    def queue_survivor(self):
        f=self.f;f.a.call(f.a.tx.close);packets=self.collect(f.b)
        self.assertTrue(packets);self.assertTrue(all(p.owner is f.b.tx for p in packets))
        self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        return packets

    def test_source_close_delivers_own_removes_and_speed_and_acknowledges_only_after_last_feedback(self):
        f=self.f;before=f.bytes();foreign=copy.deepcopy(f.a.e.state);packets=self.queue_survivor()
        removed=[(int.from_bytes(p[28:32],'big'),int.from_bytes(p[24:28],'big'))for p in packets if int.from_bytes(p[4:8],'big')==0x162]
        self.assertEqual(set(removed),{(b.id,b.serial)for b in self.group.head.buffs})
        speeds=[decode(bytes(p))for p in packets if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertEqual([(p['actor'],p['walk'],p['back'])for p in speeds],[(f.b.actor,500,300)])
        self.assertEqual(f.b.e.state['status'][KEY]['effective'],(500,300))
        self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)],{})
        self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        for packet in packets[:-1]:
            self.send(f.b,packet);self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        notify=f.b.replay.response_sent
        with patch.object(f.b.replay,'response_sent',return_value=None):self.send(f.b,packets[-1])
        self.assertTrue(packets[-1].sent);self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        f.b.call(lambda:notify(f.b.server,packets[-1]))
        self.assertNotIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        self.assertNotIn(f.b.lease.token,f.casts.transactions.reply_busy)
        self.assertEqual(f.a.e.state,foreign);self.assertEqual(f.bytes(),before)

    def test_out_of_order_duplicate_and_failed_send_never_ack_unsent_current_packet(self):
        f=self.f;before=f.bytes();packets=self.queue_survivor();first=packets[0];last=packets[-1]
        self.send(f.b,last,expected=False);self.assertFalse(last.sent)
        self.assertIs(f.b.tx._reply_packets[0],first)
        with patch.object(socket.socket,'sendall',side_effect=OSError('actual cleanup socket failure')),\
             patch.object(f.b.replay,'response_sent',wraps=f.b.replay.response_sent)as notify:
            with self.assertRaises(OSError):f.b.call(lambda:LocalServer._send_response(None,f.b.server,first,f.b.replay))
            self.assertEqual(notify.call_count,0)
        self.assertFalse(first.sent);self.assertIs(f.b.tx._reply_packets[0],first)
        self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        self.send(f.b,first);next_packet=f.b.tx._reply_packets[0]
        self.send(f.b,first,expected=False);self.assertIs(f.b.tx._reply_packets[0],next_packet)
        for packet in packets[1:]:self.send(f.b,packet)
        self.assertNotIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        self.assertEqual(f.bytes(),before)

    def test_foreign_owner_and_retired_entry_scope_packets_are_consumed_without_generic_socket_write(self):
        f=self.f;before=f.bytes();packets=self.queue_survivor();first=packets[0]
        self.send(f.a,first,expected=False);self.assertFalse(first.sent)
        self.assertIs(f.b.tx._reply_packets[0],first)
        self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        f.b.call(f.b.e.clear) # 既有场景生命周期失效接口；旧绑定不能向复位后的Entry发包。
        self.assertIsNone(f.b.e.scope);self.assertIsNone(f.b.e.state)
        for packet in packets:
            self.send(f.b,packet,expected=False);self.assertFalse(packet.sent)
        self.assertIsNone(f.b.e.state);self.assertEqual(f.bytes(),before)
        self.assertNotIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)

    def test_survivor_replacement_serial_is_preserved_and_no_store_writer_runs(self):
        f=self.f;old=next(b for b in self.group.head.buffs if b.id==401279)
        f.buff(f.b,401279,source=f.b.actor,anchor=JOIN)
        replacement=copy.deepcopy(f.b.e.state['buffs'][str(f.b.actor)]['401279'])
        self.assertNotEqual(replacement['serial'],old.serial);before=f.bytes()
        with patch.object(f.b.speed_owner.store,'_commit',side_effect=AssertionError('cleanup must not write Store')):
            packets=self.queue_survivor()
            self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)]['401279'],replacement)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x162 and int.from_bytes(p[28:32],'big')==401279 for p in packets))
            for packet in packets:self.send(f.b,packet)
        self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)]['401279'],replacement);self.assertEqual(f.bytes(),before)

    def test_peer_retirement_before_source_cleanup_still_cancels_source_own_default(self):
        f=self.f;pending=f.a.e.pending;foreign=copy.deepcopy(f.a.e.state)
        self.assertIsNotNone(pending);self.assertEqual(pending['plan']['spell'],JOIN)
        f.buff(f.b,401279,source=f.b.actor,anchor=JOIN)
        packets=self.collect(f.b);self.assertTrue(packets) # B先retire共享publication，不触碰A Entry。
        self.assertIs(f.a.e.pending,pending);self.assertEqual(f.a.e.state,foreign)
        source=f.a.call(f.a.tx.cleanup_replies)
        self.assertTrue(f.a.e.pending is None,'Source JOIN DEFAULT remains after peer retired publication')
        self.assertTrue(source)

    def test_real_leave_keeps_its_original_default_and_settles_both_owners(self):
        f=self.f;before=f.bytes()
        def phases():yield from f.a.c.accepted_combat(f.a.e._next_entry_phase())
        f.a.c._iter_replies=phases
        self.case.drain(f.a);self.case.drain(f.b)
        f.now+=1;self.case.drain(f.a);self.case.drain(f.b)
        self.assertIsNone(f.a.e.pending)
        request=fixture.root_request(f.a.actor,0,sid=LEAVE,flow=91)
        self.assertEqual(self.case.respond(f.a,request),[])
        packets=[]
        for _ in range(8):
            packets.extend(self.case.drain(f.a))
            if f.a.e.last_result.get('accepted')and(LEAVE,91)in f.a.e.seen:break
            self.case.drain(f.b)
        self.assertIn((LEAVE,91),f.a.e.seen);self.assertIsNone(self.groups.current(f.a.lease))
        self.assertIsNone(self.groups.current(f.b.lease))
        default=f.a.tx.current[3]
        self.assertIn(default,[bytes(p)for p in packets])
        self.assertIsNotNone(f.a.e.pending);self.assertEqual(f.a.e.pending['plan']['spell'],LEAVE)
        self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)],{})
        self.assertEqual(f.b.e.state['status'][KEY]['effective'],(500,300))
        head_replies=self.case.drain(f.b)
        f.now+=1;self.case.drain(f.a);self.case.drain(f.a)
        head_replies.extend(self.case.drain(f.b))
        speed=[decode(bytes(p)) for p in head_replies if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertIn((f.b.actor,500,300),[(p['actor'],p['walk'],p['back']) for p in speed])
        self.assertIsNone(f.a.e.pending);self.assertNotIn(self.group.token,self.groups.retirements)
        self.assertEqual(self.case.respond(f.a,request),[]);self.assertEqual(f.bytes(),before)

    def test_last_follower_can_leave_while_head_has_no_position_sample(self):
        f=self.f
        def phases():yield from f.a.c.accepted_combat(f.a.e._next_entry_phase())
        f.a.c._iter_replies=phases
        self.case.drain(f.a);self.case.drain(f.b)
        f.now+=1;self.case.drain(f.a);self.case.drain(f.b)

        with patch.object(f.b.tx.tx,'context',side_effect=ValueError('fresh_native_position_unavailable')):
            self.assertFalse(f.b.call(f.b.tx.publish_current))
            request=fixture.root_request(f.a.actor,0,sid=LEAVE,flow=92)
            self.assertEqual(self.case.respond(f.a,request),[])
            for _ in range(8):
                self.case.drain(f.a)
                if (LEAVE,92) in f.a.e.seen:break
            self.assertIn((LEAVE,92),f.a.e.seen)
            self.assertIsNone(self.groups.current(f.a.lease))
            self.assertEqual(f.a.e.state['buffs'][str(f.a.actor)],{})
            self.assertIn('401276',f.b.e.state['buffs'][str(f.b.actor)])
        self.case.drain(f.b)
        self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)],{})
        self.assertEqual(f.b.e.state['status'][KEY]['effective'],(500,300))

    def test_resample_failure_after_apply_keeps_all_feedback_until_actual_send(self):
        f=self.f;before=f.bytes();f.a.call(f.a.tx.close)
        original=f.b.tx.tx.context;calls=0
        def context():
            nonlocal calls
            calls+=1
            if calls==3:raise OSError('native resample failed after cleanup apply')
            return original()
        with patch.object(f.b.tx.tx,'context',side_effect=context):packets=f.b.call(f.b.tx.cleanup_replies)
        self.assertTrue(packets);self.assertEqual(f.b.e.state['buffs'][str(f.b.actor)],{})
        self.assertIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        self.assertEqual(list(f.b.tx._reply_packets),packets)
        self.assertIn(f.b.lease.token,f.casts.transactions.reply_busy)
        self.assertNotIn(f.b.lease.token,f.service.views)
        retry=f.b.call(f.b.tx.cleanup_replies);self.assertEqual(retry,packets)
        for packet in retry:self.send(f.b,packet)
        self.assertNotIn(f.b.lease.token,self.groups.retirements[self.group.token].remaining)
        self.assertEqual(f.bytes(),before)


if __name__=='__main__':unittest.main()
