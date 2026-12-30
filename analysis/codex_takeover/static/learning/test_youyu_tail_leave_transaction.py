"""真实三owner临时关系的尾部退出；只从sealed前驱快照补偿277/280。"""
from pathlib import Path
from contextlib import ExitStack
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import copy,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_youyu_groups_transaction as fixture
import test_fashion_youyu_cast as casts_fixture
from fashion_youyu_effects import quote,LEAVE
from fashion_youyu_cast import Casts
from native_gameplay import Skills
from native_career_speed_owner import KEY
from native_items import response
from skill_protocol import decode_cast_request
from native_local_server import wire


class YouyuTailLeaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuGroupsTransactionTests.setUpClass()

    def setUp(self):
        self.case=fixture.YouyuGroupsTransactionTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.f=f=self.case.f;self.case.joined();self.c=self.case.third()
        self.case.start(self.c,f.a);self.case.ready(self.c,f.a)
        self.assertEqual(f.poll(self.c).status,'committed');self.assertEqual(f.poll(f.a).status,'committed')
        self.groups=self.case.groups;self.group=self.groups.current(self.c.lease)
        self.assertEqual([m.lease for m in self.group.members],[f.b.lease,f.a.lease,self.c.lease])

    def effects(self,*,extra=True):
        f=self.f
        for owner in(self.c,f.a):f.publish(owner)
        source=f.capture(self.c);predecessor=f.capture(f.a)
        raw=self.c.call(lambda:quote(source,skill=LEAVE,entry=self.c.e))
        if not extra:return raw
        return self.c.call(lambda:self.groups.exit_effects(raw,{f.a.lease.token:predecessor}))

    def ready(self):
        for owner in(self.c,self.f.a)*3:
            result=self.f.poll(owner);self.assertEqual(result.status,'pending');self.assertEqual(result.packets,())

    def before(self):
        return dict(disk=self.f.bytes(),writes=list(self.f.writes),owners={o.actor:dict(
            state=o.e.state,value=copy.deepcopy(o.e.state),serial=o.e.serial,generation=o.e.generation,
            cancellation=o.e.cancellation_serial,seen=copy.deepcopy(o.e.seen))for o in(self.f.a,self.f.b,self.c)})

    def rolled_back(self,before):
        self.assertEqual(self.f.bytes(),before['disk'])
        for owner in(self.c,self.f.a,self.f.b):
            old=before['owners'][owner.actor];e=owner.e
            self.assertIs(e.state,old['state']);self.assertEqual(e.state,old['value'])
            self.assertEqual((e.serial,e.generation,e.cancellation_serial),(old['serial'],old['generation'],old['cancellation']))
            self.assertEqual(e.seen,old['seen'])
        self.assertEqual(self.groups.reserved,{});self.assertEqual(self.f.manager.reserved,{})

    def cast_owners(self):
        """沿既有Cast fixture构建真实Skills；复用已提交关系和实际Entry/Store。"""
        f=self.f;manager=Casts(f.service);manager.transactions.groups=self.groups
        for owner in(f.a,f.b,self.c):
            values=vars(owner.speed_owner).copy();values.pop('context')
            host=casts_fixture.Host(**values,cooldowns={});host._commit=host.store._commit
            host.c.connection=owner.server;host.c.role=dict(zip(('actor_id','name','model','career','level'),owner.current.role))
            host.c.world_mobs=None
            host.c.family=None
            host.c.npcs.map_id=owner.current.scope[1]
            owner.e.effect=SimpleNamespace(powers=dict(owner.current.powers))
            skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,
                profile=owner.e.profile,actor=owner.actor,clock=lambda:f.now)
            skills.entry_skills=owner.e;skills.skillbar.root=Path(f.tmp.name)
            skills.skillbar.path=Path(f.tmp.name)/(str(owner.actor)+'.tail.skillbar.json')
            host.c.active[0]=skills;owner.tail_host=host
            owner.tail_cast=owner.call(lambda owner=owner:manager.owner(owner.lease,owner.e,lambda:f.context(owner),host=owner.tail_host))
            f.addCleanup(lambda owner=owner:owner.call(owner.tail_cast.close)if owner.lease.token in f.registry.peers else None)
        return manager

    def test_typed_tail_leave_keeps_head_and_predecessor_and_charges_only_source_lifecycle(self):
        f=self.f;manager=self.cast_owners();value=self.effects();before=self.before()
        expected={bid:copy.deepcopy(f.a.e.state['buffs'][str(f.a.actor)][str(bid)])for bid in(401274,401279)}
        self.assertEqual(self.groups.leave_participants(self.c.lease),(self.c.lease,f.a.lease))
        packet=casts_fixture.request(self.c.actor,0,sid=LEAVE,flow=81,seq=1801)
        with ExitStack()as stack:
            for owner in(f.a,f.b,self.c):
                stack.enter_context(patch.object(owner.tail_host,'_commit',side_effect=AssertionError('public tail exit must not write Store')))
                stack.enter_context(patch.object(owner.tail_host.store,'_commit',side_effect=AssertionError('public tail exit must not write Store')))
            self.assertEqual(self.c.call(lambda:self.c.tail_cast.cast(packet,value)),[])
            for owner in(self.c,f.a)*3:self.assertEqual(owner.call(owner.tail_cast.poll).status,'pending')
            source=self.c.call(self.c.tail_cast.poll);target=f.a.call(f.a.tail_cast.poll)
        self.assertEqual((source.status,target.status),('committed','committed'))
        group=self.groups.current(f.a.lease)
        self.assertEqual((group.token,group.version),(self.group.token,self.group.version+1))
        self.assertEqual([m.lease for m in group.members],[f.b.lease,f.a.lease]);self.assertIsNone(self.groups.current(self.c.lease))
        self.assertIs(f.b.e.state,before['owners'][f.b.actor]['state']);self.assertEqual(f.b.e.state,before['owners'][f.b.actor]['value'])
        self.assertEqual(f.b.e.serial,before['owners'][f.b.actor]['serial'])
        self.assertEqual(set(f.a.e.state['buffs'][str(f.a.actor)]),{'401274','401279'})
        for bid,row in expected.items():self.assertEqual(f.a.e.state['buffs'][str(f.a.actor)][str(bid)],row)
        self.assertEqual(f.a.e.state['status'][KEY]['effective'],(140,0));self.assertEqual(self.c.e.state['status'][KEY]['effective'],(500,300))
        self.assertEqual(self.c.e.state['buffs'][str(self.c.actor)],{})
        self.assertEqual(f.a.tail_host.cooldowns,{});self.assertEqual(f.a.e.seen,before['owners'][f.a.actor]['seen'])
        self.assertEqual(self.c.tail_host.cooldowns,{LEAVE:f.now+3});self.assertIn((LEAVE,81),self.c.e.seen)
        self.assertEqual(f.bytes(),before['disk']) # 原public MP0，只source记原CD，任何Store均无新写。

    def test_source_store_failure_rolls_back_both_and_keeps_three_member_group(self):
        f=self.f;before=self.before();value=self.effects();self.c.call(lambda:self.c.tx.start(value));self.ready()
        with patch.object(f.stores[self.c.actor],'_commit',side_effect=OSError('tail Store failure')):
            source=f.poll(self.c)
        target=f.poll(f.a);self.assertEqual((source.status,target.status),('aborted','aborted'))
        self.rolled_back(before);self.assertIs(self.groups.current(self.c.lease),self.group)
        self.assertEqual(self.groups.retirements,{})

    def test_middle_leave_rolls_back_both_neighbors_when_source_write_fails(self):
        f=self.f
        owners=(f.a,f.b,self.c)
        before=self.before()
        for owner in owners:
            f.publish(owner)
        source,predecessor,successor=(f.capture(owner) for owner in owners)
        self.assertEqual(self.groups.leave_participants(f.a.lease),(f.a.lease,f.b.lease,self.c.lease))
        raw=f.a.call(lambda:quote(source,skill=LEAVE,entry=f.a.e))
        neighbors={snapshot.lease.token:snapshot for snapshot in (predecessor,successor)}
        value=f.a.call(lambda:self.groups.exit_effects(raw,neighbors))
        f.a.call(lambda:f.a.tx.start(value))
        for owner in owners*3:
            self.assertEqual(f.poll(owner).status,'pending')
        for owner in owners[1:]:
            self.assertIsNot(owner.e.state,before['owners'][owner.actor]['state'])
        with patch.object(f.stores[f.a.actor],'_commit',side_effect=OSError('middle leave Store failure')):
            self.assertEqual(f.poll(f.a).status,'aborted')
        for owner in owners[1:]:
            self.assertEqual(f.poll(owner).status,'aborted')
        self.rolled_back(before)
        for owner in owners:
            self.assertIs(self.groups.current(owner.lease),self.group)
        self.assertEqual(self.groups.retirements,{})

    def test_predecessor_power_change_after_install_rolls_back_without_writer(self):
        f=self.f;before=self.before();value=self.effects();self.c.call(lambda:self.c.tx.start(value))
        for owner in(self.c,f.a)*2:self.assertEqual(f.poll(owner).status,'pending')
        def changed_power():
            powers=dict(f.a.current.powers);powers[0]=(99,100)
            f.a.current=replace(f.a.current,powers=tuple(sorted(powers.items())))
        f.a.call(changed_power)
        target=f.poll(f.a);source=f.poll(self.c);self.assertEqual((source.status,target.status),('aborted','aborted'))
        self.rolled_back(before);self.assertEqual(f.writes,before['writes']);self.assertIs(self.groups.current(self.c.lease),self.group)
        self.assertEqual(f.context(f.a)['powers'][0],(99,100))

    def test_replaced_group_version_before_writer_rejects_stale_compensation(self):
        f=self.f;before=self.before();value=self.effects();self.c.call(lambda:self.c.tx.start(value));self.ready()
        changed=replace(self.group,version=self.group.version+1)
        with f.registry.lock:self.groups.active[self.group.token]=changed # 独立模拟外部已换代的关系对象。
        source=f.poll(self.c);target=f.poll(f.a);self.assertEqual((source.status,target.status),('aborted','aborted'))
        self.rolled_back(before);self.assertEqual(f.writes,before['writes'])
        self.assertIs(self.groups.current(self.c.lease),changed)

    def test_raw_three_person_tail_leave_without_extra_proof_is_rejected(self):
        before=self.before();value=self.effects(extra=False)
        self.assertEqual(value.relation,());self.assertEqual(len(value.sides),1)
        with self.assertRaisesRegex(ValueError,'exact neighbor compensation'):self.c.call(lambda:self.c.tx.start(value))
        self.rolled_back(before);self.assertEqual(self.f.writes,before['writes'])
        self.assertIs(self.groups.current(self.c.lease),self.group)

    def test_real_predecessor_ordinary_reply_gate_defers_typed_tail_leave_without_charge(self):
        f=self.f;manager=self.cast_owners();before=self.before();ordinary=response(0xbeef,b'predecessor ordinary')
        for owner in(self.c,f.a):
            f.publish(owner)
            owner.call(lambda owner=owner:owner.tail_cast.publish(owner.current,context=f.context(owner)))
        packet=casts_fixture.request(self.c.actor,0,sid=LEAVE,flow=82,seq=1802)
        self.assertFalse(self.c.call(lambda:self.c.tail_cast._waiting_for_replies(decode_cast_request(packet))))
        packets=f.a.call(lambda:f.a.tail_cast.dispatch(lambda:[ordinary]));self.assertEqual(packets,[ordinary])
        self.assertIn(f.a.lease.token,manager.transactions.reply_busy)
        self.assertEqual(self.c.call(lambda:self.c.tail_cast.handle_request(0x172,packet)),[])
        self.assertEqual(self.c.tail_cast._deferred_cast,packet);self.assertEqual(manager.transactions.reserved,{})
        self.assertEqual(self.c.tail_host.cooldowns,{});self.assertEqual(f.a.tail_host.cooldowns,{})
        self.assertEqual(f.bytes(),before['disk']);self.assertIs(self.groups.current(self.c.lease),self.group)

    def test_automatic_typed_tail_exit_commits_while_both_owners_keep_moving_across_barriers(self):
        f=self.f;manager=self.cast_owners();before=self.before()
        for owner in(self.c,f.a):
            f.publish(owner)
            owner.call(lambda owner=owner:owner.tail_cast.publish(owner.current,context=f.context(owner)))
        original={o.actor:f.service._view(o.lease).physical for o in(self.c,f.a)}
        packet=casts_fixture.request(self.c.actor,0,sid=LEAVE,flow=83,seq=1803)
        self.c.client.sendall(wire(packet))
        def receive_request():
            def take(n):
                raw=b''
                while len(raw)<n:
                    chunk=self.c.server.recv(n-len(raw))
                    if not chunk:raise AssertionError('temporary typed request socket closed')
                    raw+=chunk
                return raw
            raw=take(struct.unpack('<I',take(4))[0]);self.assertEqual(raw,packet)
            return self.c.tail_cast.handle_request(0x172,raw)
        self.assertEqual(self.c.call(receive_request),[])
        auto=self.c.tail_cast.root['effects']
        self.assertEqual(auto.relation[0],'tail_leave')
        self.assertEqual([s.snapshot.lease for s in auto.sides],[self.c.lease,f.a.lease])
        def move(step):
            for owner,start in((self.c,1020),(f.a,1000)):
                point=(start+step*9,2000+step*3,100,0)
                owner.call(lambda owner=owner,point=point:setattr(owner,'current',replace(owner.current,physical=point,position=point)))
                blocked=owner.call(lambda owner=owner:owner.tail_cast.blocked)
                self.assertEqual(owner.call(owner.tail_cast.publish_current),not blocked)
                self.assertEqual(f.service._view(owner.lease).physical,original[owner.actor]if blocked else point)
        def send(owner,result):
            for output in result.packets:
                self.assertTrue(owner.call(lambda owner=owner,output=output:owner.tail_cast.send_owned_response(owner.server,output)))
                self.assertEqual(owner.receive(),bytes(output))
        for step,owner in enumerate((self.c,f.a)*3,1):
            move(step);result=owner.call(owner.tail_cast.poll)
            self.assertEqual(result.status,'pending');self.assertEqual(result.packets,())
        move(7);source=self.c.call(self.c.tail_cast.poll)
        self.assertEqual(source.status,'committed')
        send(self.c,source)
        self.assertFalse(self.c.call(lambda:self.c.tail_cast.blocked))
        self.assertTrue(f.a.call(lambda:f.a.tail_cast.blocked))
        move(8);target=f.a.call(f.a.tail_cast.poll);self.assertEqual(target.status,'committed')
        send(f.a,target)
        self.assertEqual([m.lease for m in self.groups.current(f.a.lease).members],[f.b.lease,f.a.lease])
        self.assertIsNone(self.groups.current(self.c.lease));self.assertEqual(f.bytes(),before['disk'])
        self.assertEqual(self.c.tail_host.cooldowns,{LEAVE:f.now+3});self.assertEqual(f.a.tail_host.cooldowns,{})


if __name__=='__main__':unittest.main()
