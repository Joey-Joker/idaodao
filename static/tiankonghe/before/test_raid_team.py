"""原CPU codec、真实本地socket连接、队伍确认与owner线程隔离。"""
from pathlib import Path
from types import SimpleNamespace
import copy,queue,socket,struct,sys,threading,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
import native_raid_team_protocol as wire
from native_raid_team import Registry,RaidTeam,TeamRejected,PeerLease

A=(1<<48)|100;B=A+1;TEAM=0x3000000000000001
def member(actor=A,**kw):
    value=dict(actor=actor,name='角色'+str(actor&0xffff),map_id=10004,instance=0,x=123503,y=101988,
        hp=48002,max_hp=48002,mp=808,max_mp=808,dingli=7,max_dingli=10,
        career=5,level=130,gender=0,gongli=36277,zhanli=34292)
    value.update(kw);return value
def req(mid,body,actor=A):return struct.pack('>IIIIQI',28+len(body),mid,0,123,actor,mid)+body
def op(packet):return int.from_bytes(packet[4:8],'big')
def original_encode(members,team_type=2,entered=None):
    entered={}if entered is None else entered
    cpu=CPU(b'');buffer=OUTPUT+0x100000
    cpu.write(STREAM,buffer,8);cpu.write(STREAM+8,0,8);cpu.write(STREAM+16,0x10000,8)
    for off,size,value in((0,8,TEAM),(8,4,team_type),(12,8,members[0]['actor']),(0xb10,4,len(members))):cpu.write(OUTPUT+off,value,size)
    for index,m in enumerate(members):
        p=OUTPUT+0xb14+index*0x8f
        fields=((0,8,m['actor']),(8,4,m['map_id']),(0xc,8,m.get('instance',0)),(0x14,4,m['x']),
            (0x18,4,m['y']),(0x1c,1,int(m['hp']>0)),(0x1d,4,m['hp']),(0x21,4,m['max_hp']),
            (0x25,4,m['mp']),(0x29,4,m['max_mp']),(0x2d,4,m.get('max_dingli',0)),(0x31,4,m.get('dingli',0)),
            (0x35,4,1),(0x3d,4,entered.get(m['actor'],0)),(0x41,4,index),(0x56,4,m['career']),
            (0x7a,4,m.get('scene_id',0)),(0x7e,4,m['level']),(0x82,1,m.get('gender',0)),
            (0x83,4,m['gongli']),(0x87,4,m['zhanli']))
        for off,size,value in fields:cpu.write(p+off,value,size)
        for i,c in enumerate(m['name'].encode()+b'\0'):cpu.write(p+0x5a+i,c,1)
    code,size=cpu.run(0x3971540)
    if code:raise AssertionError(('原编码器拒绝',code))
    return cpu.bytes(buffer,size)
def native_decode(mid,body):
    cpu=CPU(body);cpu.reg['rdx']=mid;cpu.reg['r8']=STREAM
    code,used=cpu.run(0x39792d0)
    return cpu,code,used

class WireTests(unittest.TestCase):
    def test_actual_original_encoder_matches_two_ten_and_forty_member_sequences(self):
        for count in(2,10,40):
            with self.subTest(count=count):
                members=[member(A+i,name=('太白'if i%2 else'五毒')+str(i))for i in range(count)]
                entered={m['actor']:123+i for i,m in enumerate(members)}
                packet=wire.info(TEAM,2,A,members,entered=entered)
                self.assertEqual(packet[12:],original_encode(members,entered=entered))
                cpu,code,used=native_decode(0x233b,packet[12:])
                self.assertEqual((code,used),(0,len(packet)-12));self.assertEqual(cpu.read(OUTPUT+0xb10,4),count)
                for index,m in enumerate(members):
                    p=OUTPUT+0xb14+index*0x8f
                    self.assertEqual(cpu.read(p,8),m['actor']);self.assertEqual(cpu.read(p+0x41,4),index)
                    self.assertEqual(cpu.bytes(p+0x5a,len(m['name'].encode())),m['name'].encode())
    def test_single_member_stays_exact_historical_native_fixture(self):
        m=dict(actor=281475032260659,name='yuan1',map_id=10004,x=123503,y=101988,hp=48002,max_hp=48002,
            mp=808,max_mp=808,career=5,level=130,gongli=36277,zhanli=34292)
        self.assertEqual(wire.info(TEAM,1,m['actor'],[m])[12:],(ROOT/'static/dungeons/team_protocol/one_member_fixture.bin').read_bytes())
    def test_invite_notify_join_leave_and_type_packets_use_original_namespace_decoder(self):
        for packet in(wire.invite_result(0,'太白'),wire.invite_notify(member(),TEAM,2,A,9),wire.entered(TEAM),
                wire.joined(member(B),entered=123,index=9),wire.left(B,TEAM),wire.leader_changed(TEAM,B),wire.type_changed(2)):
            with self.subTest(mid=hex(op(packet))):
                cpu,code,used=native_decode(op(packet),packet[12:])
                self.assertEqual((code,used),(0,len(packet)-12))
        cpu,_,_=native_decode(0x2331,wire.invite_notify(member(),TEAM,2,A,9)[12:])
        self.assertEqual(cpu.read(OUTPUT,8),A);self.assertEqual(cpu.read(OUTPUT+0x30,4),9)
        self.assertEqual(cpu.read(OUTPUT+0x34,8),TEAM);self.assertEqual(cpu.read(OUTPUT+0x40,8),A)
    def test_original_invite_request_and_answer_parse_exact_body_without_guessed_padding(self):
        body=struct.pack('>QI',B,7)+'太白'.encode()+b'\0'
        decoded=wire.decode_request(0x232f,req(0x232f,body),A)
        self.assertEqual(decoded,dict(target=B,name='太白'))
        cpu,code,used=native_decode(0x232f,body);self.assertEqual((code,used),(0,len(body)))
        self.assertEqual(cpu.read(OUTPUT,8),B)
        body=struct.pack('>iQQi',0,A,TEAM,0)
        self.assertEqual(wire.decode_request(0x2332,req(0x2332,body,B),B),dict(result=0,inviter=A,team_id=TEAM,server=0))
        cpu,code,used=native_decode(0x2332,body);self.assertEqual((code,used),(0,24))
        self.assertEqual(cpu.read(OUTPUT+4,8),A);self.assertEqual(cpu.read(OUTPUT+12,8),TEAM)
        with self.assertRaises(ValueError):wire.decode_request(0x232f,req(0x232f,struct.pack('>QI',B,1)+b'\0extra'),A)
    def test_vector_count_identity_and_name_boundaries(self):
        for rows in([], [member()]*2,[member(A+i)for i in range(41)]):
            with self.assertRaises(ValueError):wire.info(TEAM,2,A,rows)
        with self.assertRaises(ValueError):wire.info(TEAM,2,B,[member()])
        with self.assertRaises(ValueError):wire.info(TEAM,2,A,[member(name='字'*11)])
        changed=bytearray(wire.info(TEAM,2,A,[member()])[12:]);struct.pack_into('>i',changed,25,2)
        _,code,_=native_decode(0x233b,bytes(changed))
        self.assertNotEqual(code,0) # 只把count改成2不产生第二个合法原record。

class RegistryTests(unittest.TestCase):
    def test_member_multiple_relay_checks_room_then_commits_before_delivery(self):
        import member_multiple_protocol as mult
        leader=self.peer(A);self.registry.create(leader);other=self.join(leader,B)
        self.registry.poll(leader);self.registry.poll(other)
        packet=mult.notify(0,self.registry.room_snapshot(self.registry.peers[leader.token].team_id)['team_id'],[A,B],A,2,0)
        committed=[]
        self.registry.member_multiple_relay(leader,[A,B],packet,leader_only=True,commit=lambda:committed.append(True))
        self.assertEqual(committed,[True]);self.assertEqual(self.registry.poll(other),[packet]);self.assertEqual(self.registry.poll(leader),[])
        def failed():raise OSError('save failed')
        with self.assertRaises(OSError):self.registry.member_multiple_relay(leader,[A,B],packet,leader_only=True,commit=failed)
        self.assertEqual(self.registry.poll(other),[])
        with self.assertRaises(TeamRejected):self.registry.member_multiple_relay(other,[A,B],packet,leader_only=True,commit=lambda:committed.append(False))
        with self.assertRaises(TeamRejected):self.registry.member_multiple_relay(leader,[A,B+1],packet,leader_only=True,commit=lambda:committed.append(False))
        self.assertEqual(committed,[True])
    def setUp(self):
        self.now=100.;self.registry=Registry(clock=lambda:self.now,wall_clock=lambda:123)
        self.sockets=[];self.leases=[]
        self.addCleanup(self.cleanup)
    def cleanup(self):
        for lease in self.leases:
            if lease.token in self.registry.peers:self.registry.unregister(lease)
        for s in self.sockets:s.close()
    def peer(self,actor):
        server,client=socket.socketpair();self.sockets.extend((server,client))
        lease=self.registry.register(actor,'session:'+str(actor),server,member(actor),scene='scene:'+str(actor))
        self.leases.append(lease);return lease
    def join(self,leader,actor):
        target=self.peer(actor);token=self.registry.invite(leader,actor)
        self.assertTrue(self.registry.answer(target,token,True));return target
    def test_ten_actual_socket_leases_create_raid_and_every_real_peer_has_native_info(self):
        leader=self.peer(A);tid=self.registry.create(leader);self.registry.change_type(leader,2)
        peers=[leader]+[self.join(leader,A+i)for i in range(1,10)]
        view=self.registry.room_snapshot(tid)
        self.assertEqual(view['members'],tuple(A+i for i in range(10)))
        self.assertEqual(view['leader'],A);self.assertEqual(view['team_type'],2)
        self.assertEqual(len({scope[2]for scope in view['scopes']}),10)
        for lease in peers:
            packets=self.registry.poll(lease);info=next(p for p in reversed(packets)if op(p)==0x233b)
            cpu,code,_=native_decode(0x233b,info[12:]);self.assertEqual(code,0)
            self.assertEqual(cpu.read(OUTPUT+0xb10,4),10)
    def test_only_invitee_actual_lease_can_accept_no_portal_invented_member(self):
        leader=self.peer(A);self.registry.create(leader);target=self.peer(B)
        token=self.registry.invite(leader,B)
        self.assertEqual(self.registry.room_snapshot(self.registry.peers[leader.token].team_id)['members'],(A,))
        with self.assertRaises(TeamRejected):self.registry.answer(leader,token,True)
        forged=PeerLease(target.actor,target.token,target.owner_thread)
        with self.assertRaises(TeamRejected):self.registry.answer(forged,token,True)
        self.assertTrue(self.registry.answer(target,token,True))
        with self.assertRaises(TeamRejected):self.registry.answer(target,token,True)
        with self.assertRaises(TeamRejected):self.registry.invite(leader,A+99)
        with self.assertRaises(TeamRejected):self.registry.register(A+2,'x',object(),member(A+2),scene='s')
    def test_leave_hands_real_leadership_to_remaining_and_disconnect_revokes_invites(self):
        leader=self.peer(A);tid=self.registry.create(leader);second=self.join(leader,B)
        third=self.peer(B+1);invitation=self.registry.invite(leader,B+1)
        self.registry.leave(leader)
        view=self.registry.room_snapshot(tid);self.assertEqual((view['members'],view['leader']),((B,),B))
        with self.assertRaises(TeamRejected):self.registry.answer(third,invitation,True)
        self.registry.unregister(second);self.assertIsNone(self.registry.room_snapshot(tid))
        self.assertEqual(self.registry.pending(third),())
    def test_expired_declined_invite_and_nonleader_permissions_do_not_join(self):
        leader=self.peer(A);tid=self.registry.create(leader);target=self.peer(B)
        token=self.registry.invite(leader,B);self.now=161.
        with self.assertRaises(TeamRejected):self.registry.answer(target,token,True)
        token=self.registry.invite(leader,B);self.assertFalse(self.registry.answer(target,token,False))
        self.assertEqual(self.registry.room_snapshot(tid)['members'],(A,))
        token=self.registry.invite(leader,B);self.registry.answer(target,token,True)
        with self.assertRaises(TeamRejected):self.registry.dismiss(target)
        with self.assertRaises(TeamRejected):self.registry.change_type(target,2)
    def test_disconnect_revocation_survives_another_members_full_outbox(self):
        leader=self.peer(A);tid=self.registry.create(leader);target=self.join(leader,B)
        self.registry.peers[target.token].outbox.extend([wire.type_changed(1)]*512)
        self.registry.unregister(leader)
        self.assertEqual(self.registry.room_snapshot(tid)['members'],(B,))
        self.assertNotIn(A,self.registry.actors)
        last=self.registry.poll(target)[-1]
        self.assertEqual(op(last),0x233b)
    def test_native_adapter_enforces_body_actor_leave_and_uses_cached_foreign_snapshots(self):
        server,client=socket.socketpair();self.sockets.extend((server,client));seen=[]
        c=SimpleNamespace(role=dict(actor_id=A),session_nonce='native',connection=server,scene_ready=True,npcs=SimpleNamespace(scene='scene-A'),team_member=lambda:member(A))
        team=RaidTeam(self.registry,c,lambda *a,**k:seen.append((a,k)));self.leases.append(team.lease)
        self.assertEqual(team.handle_request(0x23ab,req(0x23ab,b'\0',10)),[])
        packets=team.handle_request(0x23bd,req(0x23bd,b'\1'))
        self.assertEqual([op(p)for p in packets],[0x233b,0x23be]);tid=team.team_id
        target=self.peer(B);packets=team.handle_request(0x232f,req(0x232f,struct.pack('>QI',B,1)+b'\0'))
        self.assertEqual([op(p)for p in packets],[0x2330]);self.assertEqual(op(self.registry.poll(target)[0]),0x2331)
        invitation=self.registry.pending(target)[0]
        self.registry.answer(target,invitation['token'],True)
        self.assertEqual(team.member_actor_ids,(A,B))
        self.assertTrue(self.registry.room_snapshot(tid)['member_readiness'][A])
        c.scene_ready=False;team.poll_replies()
        self.assertFalse(self.registry.room_snapshot(tid)['member_readiness'][A])
        wrong=team.handle_request(0x2338,req(0x2338,struct.pack('>Q',tid)))
        self.assertEqual(op(wrong[0]),0x2339);self.assertEqual(team.team_id,tid)
        team.handle_request(0x2338,req(0x2338,struct.pack('>Q',A)))
        self.assertEqual(team.team_id,0);self.assertEqual(self.registry.room_snapshot(tid)['leader'],B)
    def test_other_socket_thread_has_only_queue_delivery_no_foreign_coordinator_calls(self):
        commands=[queue.Queue(),queue.Queue()];answers=queue.Queue();ready=queue.Queue()
        sockets=[]
        for _ in range(2):
            pair=socket.socketpair();sockets.append(pair[0]);self.sockets.extend(pair)
        def worker(index):
            lease=self.registry.register(A+index,'worker'+str(index),sockets[index],member(A+index),scene='worker-scene'+str(index))
            ready.put((index,lease))
            while True:
                action,args=commands[index].get()
                try:
                    if action=='stop':self.registry.unregister(lease);answers.put((index,None));return
                    result=getattr(self.registry,action)(lease,*args);answers.put((index,result))
                except Exception as error:answers.put((index,error))
        threads=[threading.Thread(target=worker,args=(i,))for i in range(2)]
        for thread in threads:thread.start()
        leases=dict(ready.get(timeout=3)for _ in range(2))
        def run(index,action,*args):
            commands[index].put((action,args));who,result=answers.get(timeout=3);self.assertEqual(who,index)
            if isinstance(result,Exception):raise result
            return result
        try:
            tid=run(0,'create');token=run(0,'invite',B)
            with self.assertRaisesRegex(TeamRejected,'socket线程'):self.registry.answer(leases[1],token,True)
            self.assertTrue(run(1,'answer',token,True))
            self.assertEqual(self.registry.room_snapshot(tid)['members'],(A,B))
            self.assertTrue(any(op(p)==0x2333 for p in run(1,'poll')))
        finally:
            for i in range(2):run(i,'stop')
            for thread in threads:thread.join(timeout=3);self.assertFalse(thread.is_alive())

if __name__=='__main__':unittest.main()
