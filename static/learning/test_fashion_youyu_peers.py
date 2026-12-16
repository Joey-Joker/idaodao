"""临时角色、两条真实socket及各自owner线程验证邀请/可见性，不连接正式角色。"""
from dataclasses import replace
from pathlib import Path
import concurrent.futures,queue,socket,struct,sys,threading,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
sys.path.insert(0,str(CORE/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
from native_raid_team import Registry,TeamRejected,PeerLease
from fashion_youyu_peers import Peers,View,Buff,JOIN,FRESH_SECONDS,INVITE_SECONDS
import fashion_youyu_peers as peers_module
import fashion_youyu_protocol as wire
from native_buff_protocol import build_buff_add

A=(1<<48)|70001
B=A+1


def pose_buff(actor,bid,source,serial,anchor):
    return Buff(bid,source,serial,anchor,float('inf'),build_buff_add(actor,bid,source,serial,0,run_forever=True))


def member(actor):
    return dict(actor=actor,name='临时'+str(actor&0xffff),map_id=10004,instance=0,x=1000,y=2000,
        hp=100,max_hp=100,mp=100,max_mp=100,dingli=10,max_dingli=10,
        career=5,level=130,gender=0,gongli=100,zhanli=100)


def view(actor,**overrides):
    role=dict(actor_id=actor,name=member(actor)['name'],career=5,level=130,model=bytes(264))
    values=dict(scope=(actor,10004,'scene:'+str(actor),0),generation=actor,
        physical=(1000+(actor-A)*10,2000,100,0),position=(1000+(actor-A)*10,2000,100,0),direction=1.,
        speed_info=(500,300,1000,1000,0),powers={0:(100,100),1:(100,100)},equipment=(0,)*51,
        learned=(20201198,JOIN,20201200),buffs=(()if actor==A else(pose_buff(actor,401273,actor,1,20201198),)))
    values.update(overrides);return View.create(role,**values)


def request(actor,peer,*,mid=wire.INVITE,result=None,opaque=0x123456789abcdef0,skill=JOIN):
    body=wire.payload(mid,opaque,peer,skill,result)
    return struct.pack('>IIIIQI',28+len(body),mid,0,123,actor,mid)+body


class Owner:
    def __init__(self,service,actor):
        self.service=service;self.actor=actor;self.inbox=queue.Queue()
        self.server,self.client=socket.socketpair();self.client.settimeout(1)
        self.thread=threading.Thread(target=self.run);self.thread.start()
        self.lease=self.call(lambda:service.registry.register(actor,'temporary:'+str(actor),self.server,
            member(actor),scene='scene:'+str(actor),ready=True))
        self.current=view(actor);self.publish(self.current)

    def run(self):
        while True:
            task=self.inbox.get()
            if task is None:return
            function,future=task
            try:future.set_result(function())
            except BaseException as error:future.set_exception(error)

    def call(self,function):
        future=concurrent.futures.Future();self.inbox.put((function,future));return future.result(timeout=5)

    def publish(self,current,*,ready=True):
        def commit():
            m=member(self.actor);m.update(map_id=current.scope[1],instance=current.scope[3])
            self.service.registry.publish(self.lease,m,scene=current.scope[2],ready=ready)
            self.service.publish(self.lease,current)
        self.call(commit);self.current=current

    def frames(self):return self.call(lambda:self.service.poll(self.lease))

    def receive(self):
        def take(count):
            result=b''
            while len(result)<count:
                chunk=self.client.recv(count-len(result))
                if not chunk:raise AssertionError('temporary socket closed before full response')
                result+=chunk
            return result
        return take(struct.unpack('<I',take(4))[0])

    def send(self,frame):
        sent=self.call(lambda:self.service.send(self.lease,self.server,frame))
        if sent:
            actual=self.receive()
            if actual!=frame.packet:raise AssertionError('actual socket frame differs from proposed native packet')
            if int.from_bytes(actual[4:8],'big')==0x579:
                cpu=CPU(actual[12:]);code,used=cpu.run(0x3ac6c70)
                decoded_pose=struct.unpack('<iiiB',cpu.bytes(OUTPUT+0xd,13))
                decoded_direction=struct.unpack('<f',cpu.bytes(OUTPUT+0x5d38,4))[0]
                if(code!=0 or used!=len(actual)-12 or cpu.read(OUTPUT+0x126,8)!=frame.subject.actor
                   or decoded_pose!=frame.pose[0] or abs(decoded_direction-frame.pose[1])>0.00001):
                    raise AssertionError('original579 decoder disagrees with actual delivered player/pose receipt')
            elif int.from_bytes(actual[4:8],'big')in(7,0x583):
                cpu=CPU(actual[12:]);start=0x393ec40 if actual[7]==7 else 0x38e8430
                if start==0x38e8430:cpu.reg.update(rcx=STREAM,rdx=OUTPUT) # 原基础u64 reader参数顺序。
                code,used=cpu.run(start)
                if(code!=0 or used!=len(actual)-12 or cpu.read(OUTPUT,8)!=frame.subject.actor):
                    raise AssertionError('original player move/leave decoder rejected actual socket response')
        return sent

    def flush(self):return [frame for frame in self.frames()if self.send(frame)]

    def request(self,peer,*,mid=wire.INVITE,**values):
        packet=request(self.actor,peer,mid=mid,**values)
        return self.call(lambda:self.service.request(self.lease,mid,packet))

    def close(self):
        if self.lease.token in self.service.registry.peers:
            self.call(lambda:self.service.registry.unregister(self.lease))
        self.inbox.put(None);self.thread.join(timeout=5)
        self.server.close();self.client.close()
        if self.thread.is_alive():raise AssertionError('temporary owner failed to stop')


class YouyuPeerTests(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.registry=Registry(clock=lambda:self.now);self.service=Peers(self.registry)
        self.a=Owner(self.service,A);self.addCleanup(self.a.close)
        self.b=Owner(self.service,B);self.addCleanup(self.b.close)

    def visible(self):
        self.assertEqual([f.kind for f in self.a.flush()],['enter','buff_add'])
        self.assertEqual([f.kind for f in self.b.flush()],['enter'])

    def test_persistent_tie_only_reaches_an_observer_with_both_live_endpoints(self):
        observer=Owner(self.service,B+1);self.addCleanup(observer.close)
        tie=replace(pose_buff(B,400673,A,7,wire.QIANYUAN),
                    source_binding=(self.a.lease.token,self.a.current.scope))
        self.b.publish(replace(self.b.current,buffs=(tie,)))
        self.assertEqual([frame.kind for frame in observer.flush()],['enter','enter'])
        self.assertEqual([frame.buff for frame in observer.flush()if frame.kind=='buff_add'],[tie])
        self.a.publish(self.a.current,ready=False)
        self.assertEqual([(frame.kind,frame.buff)for frame in observer.flush()],
                         [('leave',None),('buff_remove',tie)])

    def invite(self,*,mid=wire.INVITE):
        self.visible();inv=self.a.request(B,mid=mid)
        self.assertEqual([f.kind for f in self.b.flush()],['invited']);return inv

    def approved(self):
        inv=self.invite();self.b.request(A,mid=wire.ANSWER,result=0)
        self.assertEqual([f.kind for f in self.a.flush()],['result'])
        return self.a.call(lambda:self.service.approval(self.a.lease,B))

    def test_two_real_owner_sockets_deliver_original579_then64cb_accept64cd_once(self):
        self.visible();inv=self.a.request(B)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))
        with self.assertRaises(TeamRejected):self.b.request(A,mid=wire.ANSWER,result=0)
        invited=self.b.flush();self.assertEqual(len(invited),1)
        self.assertEqual(struct.unpack('>QQI',invited[0].packet[12:]),(inv.opaque,A,JOIN))
        self.b.request(A,mid=wire.ANSWER,result=0,opaque=0) # 答复的opaque不成为授权来源。
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))
        result=self.a.flush();self.assertEqual(struct.unpack('>QQIi',result[0].packet[12:]),(inv.opaque,B,JOIN,0))
        approval=self.a.call(lambda:self.service.approval(self.a.lease,B))
        self.assertEqual(self.a.current.buffs,());self.assertEqual(self.b.current.buffs,(pose_buff(B,401273,B,1,20201198),))
        self.assertTrue(self.a.current.scope[2]!=self.b.current.scope[2]) # 不误要求随机scene token相等。
        with self.assertRaises(TeamRejected):self.b.call(lambda:self.service.consume(self.b.lease,approval))
        self.a.call(lambda:self.service.consume(self.a.lease,approval))
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.consume(self.a.lease,approval))
        self.assertFalse(self.a.send(result[0]));self.assertFalse(self.b.send(invited[0]))
        self.assertEqual(self.service.invites,{})

    def test_invitation_requires_both_native_player_enters_actually_sent_not_just_polled(self):
        frames=self.a.frames();self.assertEqual(frames[0].kind,'enter')
        with self.assertRaises(TeamRejected):self.a.request(B)
        self.assertTrue(self.a.send(frames[0]))
        with self.assertRaises(TeamRejected):self.a.request(B)
        self.b.flush()
        with self.assertRaises(TeamRejected):self.a.request(B)
        self.assertTrue(self.a.send(frames[1]));self.assertIsNotNone(self.a.request(B))

    def test_decline_and_close_keep_original_signed_result_and_never_grant_cast(self):
        for result in(1,-197003):
            with self.subTest(result=result):
                if result==1:self.invite()
                else:self.a.request(B);self.b.flush()
                self.b.request(A,mid=wire.ANSWER,result=result)
                with self.assertRaises(TeamRejected):self.b.request(A,mid=wire.ANSWER,result=result)
                packet=self.a.flush()[0].packet;self.assertEqual(struct.unpack_from('>i',packet,32)[0],result)
                with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))
                self.assertEqual(self.service.invites,{})

    def test_special64ce_still_uses_explicit_original_invitation_and_shared_result_callback(self):
        self.invite(mid=wire.SPECIAL_INVITE)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))
        self.b.request(A,mid=wire.ANSWER,result=0)
        frame=self.a.flush()[0];self.assertEqual(int.from_bytes(frame.packet[4:8],'big'),wire.RESULT)
        self.assertIsNotNone(self.a.call(lambda:self.service.approval(self.a.lease,B)))

    def test_owner_thread_socket_and_lease_identity_cannot_be_forged(self):
        frame=self.a.frames()[0]
        with self.assertRaises(TeamRejected):self.service.send(self.a.lease,self.a.server,frame)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.send(self.a.lease,self.b.server,frame))
        with self.assertRaises(TeamRejected):self.b.call(lambda:self.service.send(self.b.lease,self.b.server,frame))
        fake=PeerLease(self.a.lease.actor,self.a.lease.token,self.a.lease.owner_thread)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.poll(fake))
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.publish(self.a.lease,self.b.current))

    def test_stale_enter_pose_is_not_sent_and_move_is_receiver_owned_original7(self):
        stale=self.a.frames()[0]
        moved=replace(self.b.current,position=(1025,2020,100,0),physical=(1025,2020,100,0),direction=2.)
        self.b.publish(moved)
        self.assertFalse(self.a.send(stale));current=self.a.flush()
        self.assertEqual(current[0].pose,(moved.position,2.,500))
        self.b.flush()
        self.b.publish(replace(moved,position=(1030,2020,100,0),physical=(1030,2020,100,0)))
        frame=self.a.flush()[0]
        self.assertEqual(frame.kind,'move');self.assertEqual(int.from_bytes(frame.packet[4:8],'big'),7)
        self.assertEqual(int.from_bytes(frame.packet[12:20],'big'),B)
        self.assertEqual(frame.packet[30],2) # 原一节点分支只Stop，不能伪装移动成功。
        self.assertFalse(self.a.send(frame))

    def test_air_move_normalizes_full_height_and_rejects_an_outdated_motion_mode(self):
        self.a.flush()
        self.b.flush()
        rising=replace(self.b.current,position=(1020,2000,300,0),physical=(1020,2000,300,0),
                       air_movement=(1,(4,500,100,0,1000)))
        self.b.publish(rising)
        stale,=self.a.frames()
        self.b.publish(replace(rising,air_movement=(1,(1,300,200,0,1000))))
        self.assertFalse(self.a.send(stale))
        frame,=self.a.flush()
        self.assertEqual(frame.packet[-7],1)
        self.assertEqual(struct.unpack_from('>4H',frame.packet,20),(300,200,0,1000))
        self.assertEqual((int.from_bytes(frame.packet[37:40],'big'),int.from_bytes(frame.packet[47:50],'big')),
                         (50,150))

    def test_enter_with_stale_resources_or_acceleration_is_rebuilt_before_receipt(self):
        stale=self.a.frames()[0]
        self.b.publish(replace(self.b.current,powers=((0,(40,100)),(1,(100,100))),speed_info=(500,300,1100,1100,0)))
        self.assertFalse(self.a.send(stale))
        current=self.a.flush()[0];self.assertNotEqual(current.packet,stale.packet)
        self.assertEqual(current.packet,self.b.current.enter)

    def test_actual_socket_send_failure_does_not_ack_invitation_or_enable_answer(self):
        self.visible();inv=self.a.request(B);frame=self.b.frames()[0]
        self.b.call(lambda:self.b.server.shutdown(socket.SHUT_WR))
        with self.assertRaises(OSError):self.b.send(frame)
        self.assertNotIn(inv.token,self.service.invited)
        self.assertIn(frame,self.service.pending[self.b.lease.token])
        with self.assertRaises(TeamRejected):self.b.request(A,mid=wire.ANSWER,result=0)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))

    def test_full_receiving_queue_has_no_partial_second_invitation_and_can_retry(self):
        c=Owner(self.service,B+1);self.addCleanup(c.close)
        self.a.flush();self.b.flush();c.flush()
        with patch.object(peers_module,'MAX_OUTBOX',1):
            first=self.a.request(B);before=dict(self.service.invites)
            with self.assertRaises(TeamRejected):c.request(B)
            self.assertEqual(self.service.invites,before)
            self.assertEqual([f.invitation for f in self.b.flush()],[first])
            second=c.request(B);self.assertNotEqual(second.token,first.token)
            self.assertEqual([f.invitation for f in self.b.flush()],[second])

    def test_leave_before_new_generation_enter_and_outfit_change_does_not_reset_receiver_receipts(self):
        self.visible()
        self.b.publish(replace(self.b.current,generation=self.b.current.generation+1))
        frames=self.a.frames();self.assertEqual([f.kind for f in frames],['leave','enter','buff_add'])
        self.assertFalse(self.a.send(frames[1]));self.assertTrue(self.a.send(frames[0]));self.assertTrue(self.a.send(frames[1]))
        self.assertTrue(self.a.send(frames[2]))
        self.b.publish(replace(self.b.current,equipment=(1234,)+(0,)*50))
        self.assertEqual(self.b.frames(),[]) # 本人换衣没有令远端A从本客户端场景消失。
        self.assertEqual([f.kind for f in self.a.flush()],['leave','enter','buff_add'])

    def test_actual_pose_lost_or_recreated_invalidates_accepted_grant_and_queued_result(self):
        self.invite();self.b.request(A,mid=wire.ANSWER,result=0);stale=self.a.frames()[0]
        self.b.publish(replace(self.b.current,buffs=(pose_buff(B,401273,B,2,20201198),)))
        self.assertFalse(self.a.send(stale));self.assertEqual(self.service.invites,{})
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))

    def test_unknown_unlearned_self_and_original_source_guard_buffs_reject_without_invention(self):
        self.visible()
        for target in(A,A+99):
            with self.subTest(target=target),self.assertRaises(TeamRejected):self.a.request(target)
        with self.assertRaises(ValueError):request(A,(2<<48)|9)
        with self.assertRaises(TeamRejected):self.a.request(B,skill=20201198)
        with self.assertRaises(TeamRejected):self.b.request(A,mid=wire.ANSWER,result=0)
        for blocked in(401274,401276,401513,401514,401515):
            with self.subTest(blocked=blocked):
                self.a.publish(replace(self.a.current,buffs=(Buff(blocked,A,1,0,float('inf')),)))
                with self.assertRaises(TeamRejected):self.a.request(B)
        self.a.publish(replace(self.a.current,buffs=(),learned=frozenset((20201198,))))
        with self.assertRaises(TeamRejected):self.a.request(B)

    def test_foreign_applied_target_pose_does_not_require_target_to_know_creator_skill(self):
        self.b.publish(replace(self.b.current,learned=frozenset((20201198,20201200)),
            buffs=(pose_buff(B,401276,A,2,JOIN),)))
        self.visible()
        self.assertIsNotNone(self.a.request(B))

    def test_scene_layer_range_readiness_and_freshness_invalidate_existing_invitation(self):
        self.invite();self.b.publish(self.b.current,ready=False)
        self.assertEqual(self.service.invites,{})
        self.b.publish(self.b.current)
        for modified in(replace(self.b.current,scope=(B,10005,self.b.current.scope[2],0)),
                         replace(self.b.current,scope=(B,10004,self.b.current.scope[2],99)),
                         replace(self.b.current,physical=(1010,2000,100,1),position=(1010,2000,100,1)),
                         replace(self.b.current,physical=(10000,2000,100,0),position=(10000,2000,100,0))):
            with self.subTest(scope=modified.scope,position=modified.position):
                self.b.publish(modified)
                with self.assertRaises(TeamRejected):self.a.request(B)
        self.now+=FRESH_SECONDS+0.001
        self.assertEqual(self.a.frames(),[])
        with self.assertRaises(TeamRejected):self.a.request(B)

    def test_invite_deadline_while_both_owner_snapshots_keep_refreshing(self):
        self.invite();self.b.request(A,mid=wire.ANSWER,result=0);result=self.a.flush()[0]
        for _ in range(int(INVITE_SECONDS*2)-1):
            self.now+=0.5;self.a.publish(self.a.current);self.b.publish(self.b.current)
        self.assertIsNotNone(self.a.call(lambda:self.service.approval(self.a.lease,B)))
        self.now+=0.5;self.a.publish(self.a.current);self.b.publish(self.b.current)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,B))
        self.assertFalse(self.a.send(result));self.assertEqual(self.service.invites,{})

    def test_disconnect_removes_real_player583_and_prevents_grant_replay_on_same_rid_reconnect(self):
        approval=self.approved();old_lease=self.b.lease
        self.b.call(lambda:self.registry.unregister(self.b.lease))
        frame=self.a.flush()[0];self.assertEqual(frame.kind,'leave')
        self.assertEqual(int.from_bytes(frame.packet[4:8],'big'),0x583)
        self.assertEqual(int.from_bytes(frame.packet[12:20],'big'),B)
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.consume(self.a.lease,approval))
        fresh=Owner(self.service,B);self.addCleanup(fresh.close)
        self.assertNotEqual(fresh.lease.token,old_lease.token)
        self.a.flush();fresh.flush()
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.consume(self.a.lease,approval))


if __name__=='__main__':unittest.main()
