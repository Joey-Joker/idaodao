"""真实临时Entry/Store与socket owner的关系提交；不把债务当已清理。"""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import copy,sys,unittest,uuid
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_transaction as fixture
import test_fashion_youyu_cast as cast_fixture
import test_fashion_youyu_peers as peer_fixture
from fashion_youyu_effects import quote,JOIN,LEAVE,SOLO,_view_buffs
from native_entry_skills import EntrySkills
from native_purchase_store import PurchaseStore
from native_roles import Roles
from native_follow_mode_fact import POLICY,project


class YouyuGroupsTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuTransactionTests.setUpClass()

    def setUp(self):
        self.f=f=fixture.YouyuTransactionTests();f.setUp();self.addCleanup(f.doCleanups)
        self.owners=[f.a,f.b];self.groups=f.manager.groups
        original=f.context
        def context(owner):
            value=original(owner);scope=value['scope']
            fact=dict(policy=POLICY,known=True,mode='old',reason='fixture observed selector',bytes=82,
                acl='0x20000',begin='0x30000',end='0x30000',cap='0x30000',rows=0,
                raw_cache=255,selector=[1,187,17],match_row=None)
            return project(value,dict(scene=scope[2],actor=str(owner.actor),map_id=scope[1],native_follow_mode=fact))
        f.context=context

    def third(self):
        f=self.f;owner=peer_fixture.Owner(f.service,f.a.actor+50);f.addCleanup(owner.close)
        owner.e=owner.call(lambda:EntrySkills(owner.actor,copy.deepcopy(f.profile),clock=lambda:f.now))
        scope=(owner.actor,10004,uuid.uuid4().hex,0)
        owner.publish(replace(owner.current,scope=scope,generation=id(owner.e),buffs=(),
            physical=(1020,2000,100,0),position=(1020,2000,100,0)))
        f.publish(owner)
        store=PurchaseStore(Path(f.tmp.name)/(str(owner.actor)+'.json'),owner.actor,f.catalog.policies,
            initial_powers=dict(owner.current.powers),mono_clock=lambda:f.now,wall_clock=lambda:1_700_000_000+f.now)
        store._commit(copy.deepcopy(store.state));f.stores[owner.actor]=store
        def speed_owner():
            roles=Roles(CORE/'player_speed_candidate.dat',Path(f.tmp.name)/(str(owner.actor)+'.roles.json'),
                lambda *a,**k:None,lambda *a:None,lambda *a:True,lambda *a:[])
            c=SimpleNamespace(roles=roles,active=[SimpleNamespace(entry_skills=owner.e)],profile=owner.e.profile,
                role=dict(actor_id=owner.actor),scene_ready=True,npcs=SimpleNamespace(scene=scope[2],by_actor={}))
            return SimpleNamespace(c=c,store=store,mall=SimpleNamespace(actor=owner.actor),context=None,
                map_id=scope[1],scene=scope[2],active=lambda:True)
        owner.speed_owner=owner.call(speed_owner)
        owner.tx=owner.call(lambda:f.manager.owner(owner.lease,owner.e,lambda:f.context(owner),
            commit=lambda effects:f.commit(owner,effects),speed_owner=owner.speed_owner))
        f.addCleanup(lambda:owner.call(owner.tx.close)if owner.lease.token in f.registry.peers else None)
        self.owners.append(owner);return owner

    def effects(self,source,target):
        f=self.f
        for owner in(source,target):f.publish(owner)
        for owner in(source,target):owner.flush()
        source.request(target.actor);target.flush()
        target.request(source.actor,mid=peer_fixture.wire.ANSWER,result=0);source.flush()
        a,b=f.capture(source),f.capture(target)
        return source.call(lambda:quote(a,b,entry=source.e))

    def start(self,source,target):
        value=self.effects(source,target)
        token=source.call(lambda:source.tx.start(value));return value,token

    def ready(self,source,target):
        for owner in(source,target)*3:
            result=self.f.poll(owner);self.assertEqual(result.status,'pending');self.assertEqual(result.packets,())

    def joined(self):
        f=self.f;value,token=self.start(f.a,f.b);self.ready(f.a,f.b)
        self.assertEqual(f.poll(f.a).status,'committed');self.assertEqual(f.poll(f.b).status,'committed')
        return self.groups.current(f.a.lease)

    def test_first_relation_is_absent_until_source_writer_succeeds(self):
        f=self.f;value,token=self.start(f.a,f.b);self.assertEqual(self.groups.active,{})
        self.ready(f.a,f.b);self.assertEqual(self.groups.active,{})
        original=f.a.tx.commit;during=[]
        def writer(effects):
            self.assertEqual(self.groups.active,{});original(effects)
            self.assertEqual(self.groups.active,{});during.append(True)
        f.a.call(lambda:setattr(f.a.tx,'commit',writer))
        self.assertEqual(f.poll(f.a).status,'committed');group=self.groups.current(f.a.lease)
        self.assertEqual(during,[True]);self.assertIs(group,self.groups.current(f.b.lease));self.assertEqual(group.version,1)
        self.assertEqual([m.lease for m in group.members],[f.b.lease,f.a.lease])
        self.assertEqual((group.solo.id,group.solo.source),(401273,f.b.actor))
        self.assertEqual(group.head.dispatcher,(POLICY,True,'old'))
        for member,owner in zip(group.members,(f.b,f.a)):
            self.assertEqual(member.entry,id(owner.e));self.assertEqual(member.scope,owner.current.scope)
            self.assertEqual(member.buffs,tuple(b for b in _view_buffs(owner.e.state,owner.actor)if b.packet is not None))
        self.assertEqual(f.poll(f.b).status,'committed');self.assertEqual(self.groups.reserved,{})

    def test_failed_source_store_leaves_no_group_and_keeps_original_approval(self):
        f=self.f;before=f.bytes();old=(f.a.e.state,f.b.e.state)
        value,token=self.start(f.a,f.b);self.ready(f.a,f.b)
        with patch.object(f.stores[f.a.actor],'_commit',side_effect=OSError('group writer failure')):
            self.assertEqual(f.poll(f.a).status,'aborted')
        self.assertEqual(f.poll(f.b).status,'aborted');self.assertEqual(f.bytes(),before)
        self.assertIs(f.a.e.state,old[0]);self.assertIs(f.b.e.state,old[1])
        self.assertEqual((self.groups.active,self.groups.members,self.groups.reserved),({},{},{}))
        self.assertIs(f.a.call(lambda:f.service.approval(f.a.lease,f.b.actor)),value.approval)

    def test_third_real_owner_appends_to_tail_with_stable_head_and_solo_origin(self):
        f=self.f;before_group=self.joined();third=self.third();before=f.bytes()
        value,token=self.start(third,f.a);self.ready(third,f.a)
        self.assertIs(self.groups.current(f.a.lease),before_group);self.assertEqual(self.groups.reserved,{before_group.token:token})
        self.assertEqual(f.poll(third).status,'committed');group=self.groups.current(third.lease)
        self.assertEqual((group.token,group.version),(before_group.token,2));self.assertIs(group.head,before_group.head)
        self.assertIs(group.solo,before_group.solo);self.assertEqual([m.lease for m in group.members],[f.b.lease,f.a.lease,third.lease])
        self.assertEqual(self.groups.reserved,{group.token:token})
        self.assertEqual(f.poll(f.a).status,'committed');self.assertEqual(self.groups.reserved,{})
        self.assertEqual(f.writes,[f.a.actor,third.actor]);self.assertEqual(f.bytes()[f.a.actor],before[f.a.actor])
        self.assertEqual(f.bytes()[f.b.actor],before[f.b.actor]);self.assertNotEqual(f.bytes()[third.actor],before[third.actor])
        self.assertTrue(all(self.groups.current(owner.lease)is group for owner in self.owners))

    def test_nonparticipant_head_close_aborts_append_and_records_exact_retirement_debts(self):
        f=self.f;group=self.joined();third=self.third();before=f.bytes();old=(third.e.state,f.a.e.state)
        value,token=self.start(third,f.a);self.ready(third,f.a)
        f.b.call(lambda:f.b.tx.close('nonparticipant head closed'))
        self.assertEqual(f.poll(third).status,'aborted');self.assertEqual(f.poll(f.a).status,'aborted')
        self.assertEqual(f.bytes(),before);self.assertIs(third.e.state,old[0]);self.assertIs(f.a.e.state,old[1])
        self.assertEqual(self.groups.active,{});self.assertEqual(self.groups.reserved,{})
        retired=self.groups.retirements[group.token]
        self.assertIs(retired.departed,f.b.lease);self.assertEqual(retired.group.version,2)
        self.assertEqual(retired.remaining,{f.a.lease.token,f.b.lease.token})
        for owner in(f.a,f.b):
            debt=self.groups.cleanup(owner.lease);self.assertEqual(len(debt),1)
            self.assertIs(debt[0][2].lease,owner.lease);self.assertEqual(debt[0][2].entry,id(owner.e))
            self.assertEqual(debt[0][2].buffs,next(m.buffs for m in group.members if m.lease is owner.lease))
        self.assertEqual(self.groups.cleanup(third.lease),())
        self.assertEqual(retired.remaining,{f.a.lease.token,f.b.lease.token}) # 查询不是已清理回执。
        with self.assertRaisesRegex(ValueError,'prior group cleanup is still pending'):
            third.call(lambda:third.tx.start(value))
        self.assertEqual(f.bytes(),before)

    def test_concurrent_head_leave_cannot_replace_reserved_append_version(self):
        f=self.f;group=self.joined();third=self.third();value,token=self.start(third,f.a)
        f.publish(f.b) # head未参与append；先由自己发表已完成first join的状态。
        snapshot=f.capture(f.b);leave=f.b.call(lambda:quote(snapshot,skill=LEAVE,entry=f.b.e));old=f.b.e.state
        with self.assertRaisesRegex(ValueError,'group already has a relation transaction'):
            f.b.call(lambda:f.b.tx.start(leave))
        self.assertIs(f.b.e.state,old);self.assertIs(self.groups.current(f.b.lease),group)
        self.ready(third,f.a);self.assertEqual(f.poll(third).status,'committed');self.assertEqual(f.poll(f.a).status,'committed')
        self.assertEqual(self.groups.current(f.b.lease).version,2)

    def test_target280_without_original_source_edge_is_rejected_before_writer(self):
        f=self.f;group=self.joined();third=self.third();before=f.bytes();writes=list(f.writes)
        value=self.effects(third,f.b)
        self.assertFalse(any(edge[:2]==(f.b.actor,third.actor)for edge in value.follow))
        with self.assertRaisesRegex(ValueError,'script did not create the requested follower'):
            third.call(lambda:third.tx.start(value))
        self.assertEqual(f.bytes(),before);self.assertEqual(f.writes,writes);self.assertIs(self.groups.current(f.b.lease),group)
        self.assertEqual(f.manager.reserved,{})

    def test_actual_script_edge_does_not_allow_a_recorded_nontail_target(self):
        f=self.f;group=self.joined();third=self.third()
        # 模拟独立原Buff清除已去掉head280；关系仍必须拒绝非尾目标。
        f.b.call(lambda:f.b.e.state['buffs'][str(f.b.actor)].pop('401280'))
        value=self.effects(third,f.b);self.assertTrue(any(edge[:2]==(f.b.actor,third.actor)for edge in value.follow))
        before=f.bytes();writes=list(f.writes)
        with self.assertRaisesRegex(ValueError,'not the recorded tail'):third.call(lambda:third.tx.start(value))
        self.assertEqual(f.bytes(),before);self.assertEqual(f.writes,writes);self.assertIs(self.groups.current(f.b.lease),group)
        self.assertEqual(f.manager.reserved,{})

    def test_first_group_remains_reserved_until_head_finishes_then_third_owner_can_append(self):
        f=self.f;value,token=self.start(f.a,f.b);self.ready(f.a,f.b)
        self.assertEqual(f.poll(f.a).status,'committed');group=self.groups.current(f.a.lease)
        self.assertFalse(f.a.call(lambda:f.a.tx.blocked));self.assertTrue(f.b.call(lambda:f.b.tx.blocked))
        self.assertEqual(self.groups.reserved,{group.token:token})
        third=self.third();append=self.effects(third,f.a);before=f.bytes();writes=list(f.writes)
        self.assertIn(f.a.current.key(f.a.lease),f.service.shown[third.lease.token])
        with self.assertRaisesRegex(ValueError,'group already has a relation transaction'):
            third.call(lambda:third.tx.start(append))
        self.assertEqual(f.bytes(),before);self.assertEqual(f.writes,writes)
        self.assertEqual(f.poll(f.b).status,'committed');self.assertEqual(self.groups.reserved,{})
        third.call(lambda:third.tx.start(append));self.ready(third,f.a)
        self.assertEqual(f.poll(third).status,'committed');self.assertEqual(f.poll(f.a).status,'committed')
        current=self.groups.current(third.lease)
        self.assertEqual((current.token,current.version),(group.token,2))
        self.assertEqual([m.lease for m in current.members],[f.b.lease,f.a.lease,third.lease])
        self.assertEqual(f.writes,writes+[third.actor])

    def test_tail_new_original_solo_pose_cannot_be_appended_using_old_group_binding(self):
        f=self.f;group=self.joined();third=self.third()
        f.buff(f.a,401273,anchor=SOLO)
        replacement=copy.deepcopy(f.a.e.state['buffs'][str(f.a.actor)]['401273'])
        value=self.effects(third,f.a);before=f.bytes();writes=list(f.writes)
        with self.assertRaisesRegex(ValueError,'selected tail pose changed'):third.call(lambda:third.tx.start(value))
        self.assertIs(self.groups.current(f.a.lease),group);self.assertEqual(f.bytes(),before);self.assertEqual(f.writes,writes)
        self.assertEqual(f.a.e.state['buffs'][str(f.a.actor)]['401273'],replacement)
        self.assertEqual(f.manager.reserved,{})


class YouyuGroupsPublisherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cast_fixture.YouyuCastTests.setUpClass()

    def test_own_publisher_retires_changed_pose_and_keeps_replacement_buff_instance(self):
        f=cast_fixture.YouyuCastTests();f.setUp();self.addCleanup(f.doCleanups)
        f.ready();a=f.poll(f.a);b=f.poll(f.b);f.send_root(f.a,a);f.send_root(f.b,b)
        groups=f.casts.transactions.groups;group=groups.current(f.a.lease)
        old=next(row for row in group.tail.buffs if row.id==401274)
        f.buff(f.a,401274,source=f.b.actor,anchor=JOIN)
        replacement=copy.deepcopy(f.a.e.state['buffs'][str(f.a.actor)]['401274'])
        self.assertNotEqual(replacement['serial'],old.serial);before=f.bytes()
        self.assertTrue(f.a.call(f.a.tx.publish_current))
        self.assertIsNone(groups.current(f.a.lease));self.assertIsNone(groups.current(f.b.lease))
        retired=groups.retirements[group.token]
        self.assertIs(retired.departed,f.a.lease);self.assertEqual(retired.reason,'owner_pose_changed')
        self.assertEqual(retired.remaining,{f.a.lease.token,f.b.lease.token})
        debt=groups.cleanup(f.a.lease);self.assertEqual(len(debt),1)
        self.assertEqual(next(row for row in debt[0][2].buffs if row.id==401274).serial,old.serial)
        self.assertEqual(f.a.e.state['buffs'][str(f.a.actor)]['401274'],replacement);self.assertEqual(f.bytes(),before)


if __name__=='__main__':unittest.main()
