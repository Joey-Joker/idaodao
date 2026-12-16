"""独立窄审：三个实际SourceCast的旧JOIN与新LEAVE阶段交叉，无客户端进程。"""
from pathlib import Path
from types import SimpleNamespace
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_cast as fixture
import test_youyu_groups_transaction as group_fixture
from native_gameplay import Skills
from fashion_youyu_effects import JOIN,LEAVE


class TailLeavePhaseReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuCastTests.setUpClass()

    def setUp(self):
        self.f=f=fixture.YouyuCastTests();f.setUp();self.addCleanup(f.doCleanups)
        f.manager=f.casts.transactions

    def root(self,owner,result):
        self.assertEqual(result.status,'committed')
        self.f.send_root(owner,result)

    def commit(self,source,target):
        for owner in(source,target)*3:self.assertEqual(self.f.poll(owner).status,'pending')
        a=self.f.poll(source);b=self.f.poll(target)
        self.root(source,a);self.root(target,b)

    def third(self):
        f=self.f;container=SimpleNamespace(f=f,owners=[f.a,f.b])
        owner=group_fixture.YouyuGroupsTransactionTests.third(container)
        values=vars(owner.speed_owner).copy();values.pop('context')
        host=fixture.Host(**values,cooldowns={});host._commit=host.store._commit
        host.c.connection=owner.server
        host.c.world_mobs=None
        host.c.role=dict(zip(('actor_id','name','model','career','level'),owner.current.role))
        host.c.npcs.map_id=owner.current.scope[1]
        owner.e.effect=SimpleNamespace(powers=dict(owner.current.powers))
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=owner.e.profile,actor=owner.actor,clock=lambda:f.now)
        skills.entry_skills=owner.e;skills.skillbar.root=Path(f.tmp.name)
        skills.skillbar.path=Path(f.tmp.name)/(str(owner.actor)+'.phase-review.skillbar.json')
        host.c.active[0]=skills;owner.speed_owner=host
        owner.tx=owner.call(lambda:f.casts.owner(owner.lease,owner.e,lambda:f.context(owner),host=host))
        return container,owner

    def publish(self,owner):
        self.assertTrue(owner.call(owner.tx.publish_current))

    def send_phase(self,owner):
        phases=owner.call(owner.e._next_entry_phase);self.assertEqual(len(phases),1)
        packets=owner.call(lambda:owner.tx.accepted(phases))
        for packet in packets:
            self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packet)))
            self.assertEqual(owner.receive(),bytes(packet))
        return phases[0]

    def test_predecessor_old_join_default_after_tail_leave_does_not_restore_edge_or_block_delivery(self):
        f=self.f;f.cast();self.commit(f.a,f.b)
        old_pending=f.a.e.pending;old_default=f.a.tx.current[3]
        container,c=self.third()
        value=group_fixture.YouyuGroupsTransactionTests.effects(container,c,f.a)
        packet=fixture.request(c.actor,f.a.actor,sid=JOIN,flow=83,seq=1803)
        self.assertEqual(c.call(lambda:c.tx.cast(packet,value)),[])
        self.commit(c,f.a)
        self.assertIs(f.a.e.pending,old_pending)
        self.assertEqual(set(f.a.e.state['buffs'][str(f.a.actor)]),{'401274','401279','401277','401280'})
        for owner in(c,f.a):self.publish(owner)
        leave=fixture.request(c.actor,0,sid=LEAVE,flow=84,seq=1804)
        self.assertEqual(c.call(lambda:c.tx.handle_request(0x172,leave)),[])
        self.assertIsNotNone(c.tx.root)
        self.commit(c,f.a)
        remaining=f.casts.transactions.groups.current(f.a.lease)
        self.assertEqual([m.lease for m in remaining.members],[f.b.lease,f.a.lease])
        self.assertIs(f.a.e.pending,old_pending)
        self.assertEqual(set(f.a.e.state['buffs'][str(f.a.actor)]),{'401274','401279'})
        predecessor=copy.deepcopy(f.a.e.state);head=copy.deepcopy(f.b.e.state)
        for owner in(f.a,f.b,c):self.publish(owner)
        self.assertEqual(self.send_phase(f.a),old_default)
        for packet in f.b.call(f.b.tx.delivery_replies):
            self.assertTrue(f.b.call(lambda:f.b.tx.send_owned_response(f.b.server,packet)))
            self.assertEqual(f.b.receive(),bytes(packet))
        leave_default=self.send_phase(c)
        self.assertEqual(int.from_bytes(leave_default[12:16],'big'),LEAVE)
        for packet in f.a.call(f.a.tx.delivery_replies):
            self.assertTrue(f.a.call(lambda:f.a.tx.send_owned_response(f.a.server,packet)))
            self.assertEqual(f.a.receive(),bytes(packet))
        self.assertEqual(f.a.e.state,predecessor);self.assertEqual(f.b.e.state,head)
        self.assertFalse(any(owner.call(lambda owner=owner:owner.tx.blocked)for owner in(f.a,f.b,c)))
        self.assertEqual((f.casts.transactions.reserved,f.casts.transactions.groups.reserved),({},{}))
        self.assertEqual(f.casts.frames,{})


if __name__=='__main__':unittest.main()
