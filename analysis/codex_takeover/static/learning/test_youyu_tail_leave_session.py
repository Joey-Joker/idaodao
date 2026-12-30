"""三连接真实会话中的队尾退出与已提交反馈重试。"""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import copy,math,select,socket,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_youyu_tail_leave_transaction as fixture
from career_session import create_career_handlers
from native_local_server import LocalServer,ReplaySession
from fashion_youyu_delivery import Packet
from fashion_youyu_effects import LEAVE
from fashion_youyu_protocol import FOLLOW_ALL, FOLLOW_MODIFY, ADD, REMOVE
from fashion_follow_motion import Packet as FollowPacket
from native_career_speed_owner import KEY
from test_youyu_follow_mode_transaction import mode_fact


class YouyuTailLeaveSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuTailLeaveTests.setUpClass()

    def setUp(self):
        self.case=fixture.YouyuTailLeaveTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.f=f=self.case.f;self.c=self.case.c;self.manager=self.case.cast_owners()
        self.follow_modes={}
        original=f.context
        f.context=lambda owner:dict(original(owner),original_native_follow_mode=mode_fact(self.follow_modes.get(owner.actor)))
        for owner in(f.a,f.b,self.c):
            with patch('career_session.Roles',return_value=SimpleNamespace()):
                c=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**k:None)[0]
            c.__dict__.update(vars(owner.tail_host.c));c.fashion_youyu=owner.tail_cast
            c._iter_replies=lambda:iter(())
            owner.tail_host.c=c;owner.c=c;owner.replay=ReplaySession(CORE/'player_speed_candidate.dat',[c])
            self.assertTrue(owner.call(owner.tail_cast.publish_current))
        for owner in(f.a,f.b,self.c):self.drain(owner)

    def send(self,owner,packet):
        owner.call(lambda:LocalServer._send_response(None,owner.server,packet,owner.replay))
        if not select.select([owner.client],[],[],.02)[0]:return False
        self.assertEqual(owner.receive(),bytes(packet));return True

    def drain(self,owner):
        iterator=owner.c.iter_replies();end=object();sent=[]
        while True:
            packet=owner.call(lambda:next(iterator,end))
            if packet is end:return sent
            if self.send(owner,packet):sent.append(packet)

    def start(self):
        packet=fixture.casts_fixture.request(self.c.actor,0,sid=LEAVE,flow=95,seq=1905)
        self.assertEqual(self.c.call(lambda:self.c.replay.respond(packet)),[])
        self.assertEqual(self.c.tail_cast.root['effects'].relation[0],'tail_leave')
        return packet

    def test_native_follow_add_then_absolute_motion_and_tail_removal(self):
        f=self.f
        self.follow_modes.update({f.b.actor:'old',f.a.actor:'new',self.c.actor:'old'})
        head,front,tail=f.b.actor,f.a.actor,self.c.actor
        def motion(owner):
            return [p for p in self.drain(owner) if isinstance(p,FollowPacket)]
        def opcode(packet):return struct.unpack_from('>I',packet,4)[0]
        def link(packet):return struct.unpack_from('>QQiiB',packet,12)
        for owner in(f.b,f.a,self.c):
            out=motion(owner)
            self.assertEqual([opcode(p)for p in out],
                [FOLLOW_MODIFY,FOLLOW_MODIFY]+([FOLLOW_ALL]if owner is f.a else []))
            self.assertEqual([link(p)for p in out[:2]],[(head,front,0,60,ADD),(head,tail,0,60,ADD)])
            self.assertEqual(motion(owner),[])

        f.b.call(lambda:setattr(f.b,'current',replace(f.b.current,physical=(1210,2230,100,0),
            position=(1210,2230,100,0),direction=math.pi/2)))
        self.assertEqual(motion(f.b),[])
        self.follow_modes[f.a.actor]='old'
        self.assertEqual(motion(f.a),[])
        self.follow_modes[f.a.actor]='new'
        f.a.call(lambda:setattr(f.a,'current',replace(f.a.current,physical=(1110,2100,100,0),
            position=(1110,2100,100,0),direction=0.)))
        update,=motion(f.a)
        self.assertEqual(opcode(update),FOLLOW_ALL)
        self.assertEqual(struct.unpack_from('>iii',update,12),(3,0,60))
        self.assertEqual(struct.unpack_from('>Qii',update,24),(head,1210,2230))
        actor,x,y,angle=struct.unpack_from('>Qiif',update,44)
        self.assertEqual((actor,x,y),(front,1210,2170))
        self.assertAlmostEqual(angle,1.5*math.pi,places=5)
        self.assertEqual(struct.unpack_from('>Qii',update,64),(tail,1050,2100))
        self.assertEqual(motion(f.a),[])

        self.start()
        replies={owner.actor:[]for owner in(self.c,f.b,f.a)}
        for owner in(self.c,f.a,f.b)*5:replies[owner.actor].extend(motion(owner))
        self.assertEqual([link(p)for p in replies[tail]if opcode(p)==FOLLOW_MODIFY],[(head,head,0,60,REMOVE)])
        for actor in(front,head):
            self.assertEqual([link(p)for p in replies[actor]if opcode(p)==FOLLOW_MODIFY],[(head,tail,0,60,REMOVE)])
        self.assertIsNone(self.c.tail_cast.follow_state)
        self.assertEqual(f.a.tail_cast.follow_state.actors,(head,front))

    def test_other_fashion_effect_does_not_break_the_follow_group(self):
        from fashion_youyu_protocol import QIANYUAN

        f = self.f
        owners = (f.b, f.a, self.c)
        self.follow_modes.update({f.b.actor: 'old', f.a.actor: 'new', self.c.actor: 'old'})
        for owner in owners:
            self.drain(owner)
        group = self.manager.transactions.groups.current(f.b.lease)
        follower = f.a
        head = f.b
        actor = follower.actor
        active = follower.e.state['buffs'][str(actor)]
        pose = copy.deepcopy(active['401274'])

        def update_tie(add):
            entry = follower.e
            state = entry.fresh_state(entry.scope)
            rows = state['buffs'][str(actor)]
            if add:
                entry.add_buff(state, actor, 400673, 0, [], source=head.actor,
                               lifetime='cosmetic-scene', literal_book=True)
                rows['400673'].update(literal_book_source=QIANYUAN, literal_book_anchor=QIANYUAN,
                                      tie_source=(head.lease.token, head.e.scope))
            else:
                del rows['400673']
            state['version'] += 1
            entry.state = state

        for add in (True, False):
            follower.call(lambda: update_tie(add))
            head.call(lambda: setattr(head, 'current', replace(head.current,
                physical=(1200 + 10 * add, 2230, 100, 0), position=(1200 + 10 * add, 2230, 100, 0))))
            self.drain(head)
            frames = self.drain(follower)
            self.assertIs(self.manager.transactions.groups.current(follower.lease), group)
            self.assertEqual(follower.e.state['buffs'][str(actor)]['401274'], pose)
            self.assertEqual([struct.unpack_from('>I', p, 4)[0] for p in frames if isinstance(p, FollowPacket)],
                             [FOLLOW_ALL])

    def test_middle_member_leaves_while_original_head_and_tail_keep_following(self):
        f=self.f
        self.follow_modes.update({f.b.actor:'old',f.a.actor:'old',self.c.actor:'new'})
        owners=(f.b,f.a,self.c)
        for owner in owners:
            self.drain(owner)
        head,departing,tail=(owner.actor for owner in owners)
        group=self.case.group
        original_head_pose=copy.deepcopy(f.b.e.state['buffs'][str(head)]['401276'])
        old_tail_pose=self.c.e.state['buffs'][str(tail)]['401274']['serial']
        packet=fixture.casts_fixture.request(departing,0,sid=LEAVE,flow=97,seq=1907)
        self.assertEqual(f.a.call(lambda:f.a.replay.respond(packet)),[])
        sent={owner.actor:[] for owner in owners}
        for owner in (f.a,self.c,f.b)*5:
            sent[owner.actor].extend(self.drain(owner))
        self.assertTrue(f.a.e.last_result['accepted'])
        groups=self.manager.transactions.groups
        remaining=groups.current(self.c.lease)
        self.assertIsNotNone(remaining)
        self.assertEqual((remaining.token,remaining.version),(group.token,group.version+1))
        self.assertEqual(tuple(m.lease.actor for m in remaining.members),(head,tail))
        self.assertIsNone(groups.current(f.a.lease))
        self.assertEqual(f.a.e.state['buffs'][str(departing)],{})
        head_rows=f.b.e.state['buffs'][str(head)]
        self.assertEqual(head_rows['401276'],original_head_pose)
        self.assertEqual([head_rows[str(bid)]['source'] for bid in (401277,401280)],[tail,tail])
        tail_rows=self.c.e.state['buffs'][str(tail)]
        self.assertEqual([tail_rows[str(bid)]['source'] for bid in (401274,401279)],[head,head])
        self.assertGreater(tail_rows['401274']['serial'],old_tail_pose)
        self.assertEqual(f.a.e.state['status'][KEY]['effective'],(500,300))
        self.assertEqual(self.c.e.state['status'][KEY]['effective'],(140,0))
        for owner in owners:
            expected=head if owner is f.a else departing
            changes=[struct.unpack_from('>QQiiB',p,12) for p in sent[owner.actor]
                     if isinstance(p,FollowPacket) and int.from_bytes(p[4:8],'big')==FOLLOW_MODIFY]
            self.assertEqual(changes,[(head,expected,0,60,REMOVE)])
        motion=[p for p in sent[tail] if isinstance(p,FollowPacket) and int.from_bytes(p[4:8],'big')==FOLLOW_ALL]
        self.assertEqual(len(motion),1)
        self.assertEqual(struct.unpack_from('>Qii',motion[0],44),
                         (tail,round(f.b.current.physical[0]-60*math.cos(f.b.current.direction)),
                          round(f.b.current.physical[1]-60*math.sin(f.b.current.direction))))
        self.assertEqual(groups.retirements,{})

    def test_follow_send_failure_keeps_native_membership_pending(self):
        owner=self.f.b
        self.follow_modes[owner.actor]='new'
        first=owner.call(owner.tail_cast.network_replies)
        for packet in first:self.send(owner,packet)
        packets=owner.call(owner.tail_cast.follow_replies)
        self.assertEqual(len(packets),3)
        with patch.object(socket.socket,'sendall',side_effect=OSError('follow send failed')):
            with self.assertRaises(OSError):self.send(owner,packets[0])
        self.assertIsNone(owner.tail_cast.follow_state)
        self.assertFalse(self.send(owner,packets[1]))
        retry=owner.call(owner.tail_cast.follow_replies)
        self.assertEqual(retry,packets)
        for packet in retry:self.assertTrue(self.send(owner,packet))
        self.assertEqual(owner.call(owner.tail_cast.follow_replies),[])

    def test_leader_death_clears_old_follow_without_a_sample_and_retries_send(self):
        from native_buff_protocol import build_buff_remove
        from native_career_speed_owner import decode as decode_speed

        leader, front, tail = self.f.b, self.f.a, self.c
        self.follow_modes.update({leader.actor: 'old', front.actor: 'new', tail.actor: 'old'})
        for member in (leader, front, tail):
            self.drain(member)
            self.assertIsNotNone(member.tail_cast.follow_state)
        store = leader.tail_host.store
        draft = copy.deepcopy(store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        leader.call(lambda: store._commit(draft))
        observe = self.f.context

        def context(owner):
            if owner is leader:
                raise ValueError('entry_world_owner_inactive')
            return observe(owner)

        self.f.context = context
        old_rows = leader.e.state['buffs'][str(leader.actor)]
        removes = [build_buff_remove(leader.actor, int(bid), row['serial']) for bid, row in old_rows.items()]
        effects = leader.call(leader.tail_cast.network_replies)
        sent = [p for p in effects if self.send(leader, p)]
        for packet in removes:
            self.assertIn(packet, sent)
        speeds = [decode_speed(bytes(p)) for p in sent if p[4:8] == b'\0\0\x0d\xa3']
        self.assertEqual([(p['walk'], p['back']) for p in speeds], [(500, 300)])
        old_state = leader.tail_cast.follow_state
        detach, = leader.call(leader.tail_cast.follow_replies)
        self.assertEqual(struct.unpack_from('>QQiiB', detach, 12), (leader.actor, leader.actor, 0, 60, REMOVE))
        with patch.object(socket.socket, 'sendall', side_effect=OSError('follow detach send failed')):
            with self.assertRaises(OSError):
                self.send(leader, detach)
        self.assertIs(leader.tail_cast.follow_state, old_state)
        self.assertTrue(self.send(leader, detach))
        self.assertIsNone(leader.tail_cast.follow_state)
        self.assertFalse(self.send(leader, detach))

        for member in (front, tail):
            self.assertIn(detach, self.drain(member))
            self.assertIsNone(member.tail_cast.follow_state)
        self.assertEqual(self.manager.transactions.groups.retirements, {})

    def test_actual_three_socket_tail_leave_and_default_preserve_other_members(self):
        f=self.f;before=copy.deepcopy(f.b.e.state);old_group=self.case.group;disk=f.bytes()
        packet=self.start();sent={o.actor:[]for o in(f.a,f.b,self.c)}
        for owner in(self.c,f.a,f.b)*5:sent[owner.actor].extend(self.drain(owner))
        self.assertTrue(self.c.e.last_result['accepted'])
        self.assertEqual(self.manager.transactions.reserved,{})
        group=self.manager.transactions.groups.current(f.a.lease)
        self.assertEqual((group.token,group.version),(old_group.token,old_group.version+1))
        self.assertEqual([m.lease for m in group.members],[f.b.lease,f.a.lease])
        self.assertEqual(f.b.e.state,before);self.assertEqual(f.a.e.state['status'][KEY]['effective'],(140,0))
        self.assertEqual(self.c.e.state['status'][KEY]['effective'],(500,300))
        expected={(self.c.actor,401274),(self.c.actor,401279),(f.a.actor,401277),(f.a.actor,401280)}
        for owner in(self.c,f.a,f.b):
            removed={(int.from_bytes(p[12:20],'big'),int.from_bytes(p[28:32],'big'))
                for p in sent[owner.actor]if int.from_bytes(p[4:8],'big')==0x162}
            self.assertEqual(removed,expected)
        self.assertEqual(self.c.call(lambda:self.c.replay.respond(packet)),[])
        def phases():yield from self.c.c.accepted_combat(self.c.e._next_entry_phase())
        self.c.c._iter_replies=phases
        defaults={}
        for owner in(self.c,f.a,f.b):
            defaults[owner.actor]=[p for p in self.drain(owner)if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(len(defaults[self.c.actor]),1)
        self.assertEqual(defaults[f.a.actor],defaults[self.c.actor])
        self.assertEqual(defaults[f.b.actor],[])
        self.assertEqual(f.bytes(),disk)

    def test_committed_predecessor_socket_failure_retries_same_feedback_without_state_replay(self):
        f=self.f;self.start()
        for owner in(self.c,f.a)*3:self.drain(owner)
        source=self.drain(self.c);self.assertTrue(any(type(p)is Packet for p in source))
        packets=f.a.call(lambda:list(f.a.c.iter_replies()))
        roots=[p for p in packets if type(p)is Packet];self.assertTrue(roots)
        publication=roots[0].ticket.publication;index=publication.sent[f.a.lease.token]
        state=f.a.e.state;value=copy.deepcopy(state);disk=f.bytes()
        with patch.object(socket.socket,'sendall',side_effect=OSError('tail predecessor feedback failed')):
            with self.assertRaises(OSError):self.send(f.a,roots[0])
        self.assertEqual(publication.sent[f.a.lease.token],index)
        self.assertTrue(self.manager.delivery.blocked_lease(f.a.lease))
        self.assertIs(f.a.e.state,state);self.assertEqual(f.a.e.state,value)
        self.assertIs(f.a.call(f.a.tail_cast.delivery_replies)[0],roots[0])
        for packet in packets:self.send(f.a,packet)
        self.assertFalse(self.manager.delivery.blocked_lease(f.a.lease))
        self.assertFalse(self.send(f.a,roots[0]))
        self.assertIs(f.a.e.state,state);self.assertEqual(f.a.e.state,value);self.assertEqual(f.bytes(),disk)

    def test_unavailable_predecessor_sample_fails_without_holding_future_requests(self):
        f=self.f;group=self.manager.transactions.groups.current(self.c.lease);disk=f.bytes()
        with patch.object(f.a.tail_cast.tx,'context',side_effect=OSError('predecessor native sample unavailable')):
            self.assertFalse(f.a.call(f.a.tail_cast.publish_current))
        self.assertNotIn(f.a.lease.token,self.manager.snapshots)
        packet=fixture.casts_fixture.request(self.c.actor,0,sid=LEAVE,flow=96,seq=1906)
        replies=self.c.call(lambda:self.c.replay.respond(packet))
        self.assertTrue(replies)
        self.assertFalse(self.c.e.last_result['accepted'])
        self.assertIn('predecessor snapshot unavailable',self.c.e.last_result['reason'])
        self.assertIsNone(self.c.tail_cast._deferred_cast)
        self.assertTrue(self.c.call(lambda:self.c.tail_cast.can_dispatch))
        self.assertEqual(self.manager.transactions.reserved,{})
        self.assertEqual(self.c.tail_host.cooldowns,{})
        self.assertIs(self.manager.transactions.groups.current(self.c.lease),group);self.assertEqual(f.bytes(),disk)


if __name__=='__main__':unittest.main()
