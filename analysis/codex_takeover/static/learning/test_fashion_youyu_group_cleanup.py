"""真实临时Entry/双owner/Store；清理不写盘、不读foreign Entry、不运行客户端。"""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_cast as fixture
import fashion_youyu_group_cleanup as cleanup
from fashion_youyu_effects import _profile_hash,quote,LEAVE
from native_career_speed_owner import KEY,decode
from native_raid_team import TeamRejected


class YouyuGroupCleanupTests(unittest.TestCase):
    base=fixture.YouyuCastTests.base
    context=fixture.YouyuCastTests.context;publish=fixture.YouyuCastTests.publish
    solo=fixture.YouyuCastTests.solo;buff=fixture.YouyuCastTests.buff
    consent=fixture.YouyuCastTests.consent;capture=fixture.YouyuCastTests.capture
    joined_draft=fixture.YouyuCastTests.joined_draft;bytes=fixture.YouyuCastTests.bytes
    cast=fixture.YouyuCastTests.cast;poll=fixture.YouyuCastTests.poll
    ready=fixture.YouyuCastTests.ready;send_root=fixture.YouyuCastTests.send_root
    commit=fixture.YouyuCastTests.commit
    setUpClass=classmethod(fixture.YouyuCastTests.setUpClass.__func__)

    def setUp(self):fixture.YouyuCastTests.setUp(self)

    def joined(self,*,feedback=True):
        self.ready();a=self.poll(self.a);b=self.poll(self.b)
        group=self.casts.transactions.groups.current(self.a.lease)
        self.assertIsNotNone(group)
        if feedback:
            self.send_root(self.a,a);self.send_root(self.b,b)
            for owner in(self.a,self.b):
                def retire(owner=owner):
                    owner.e.cancel('youyu_group_retired')
                    for publication in tuple(self.casts.delivery.publications.values()):
                        self.casts.delivery.retire(publication)
                owner.call(retire)
        self.a.call(lambda:self.casts.transactions.groups.depart(self.a.lease,'leave'))
        return self.casts.transactions.groups.retirements[group.token].group

    def quote(self,owner,group):
        member=next(m for m in group.members if m.lease is owner.lease)
        return owner.call(lambda:cleanup.quote(owner.tx,group,'leave',member,self.a.lease))

    def apply(self,owner,draft):return owner.call(lambda:cleanup.apply(owner.tx,draft))

    def test_exact_both_owners_remove_original_instances_restore_speed_without_store_or_foreign_entry(self):
        group=self.joined();before=self.bytes()
        for owner,foreign in((self.a,self.b),(self.b,self.a)):
            own_before=owner.e.state;foreign_before=foreign.e.state;serial=owner.e.serial
            result=self.quote(owner,group);self.assertEqual(result.status,'ready')
            self.assertIs(owner.e.state,own_before)
            with patch.object(owner.speed_owner.store,'_commit',side_effect=AssertionError('no Store write')):
                done=self.apply(owner,result.draft)
            self.assertEqual(done.status,'applied');self.assertEqual(owner.e.serial,serial)
            self.assertIs(foreign.e.state,foreign_before)
            self.assertEqual(owner.e.state['buffs'][str(owner.actor)],{})
            speed=[decode(p)for p in done.packets if int.from_bytes(p[4:8],'big')==0xda3]
            self.assertEqual([(p['actor'],p['walk'],p['back'])for p in speed],[(owner.actor,500,300)])
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in done.packets))
            self.assertEqual(self.quote(owner,group).status,'noop')
            self.assertEqual(self.apply(owner,result.draft).status,'stale')
        self.assertEqual(self.bytes(),before)

    def test_new_serial_foreign_source_and_marker_replacements_are_preserved(self):
        group=self.joined();owner=self.b
        def replace_rows():
            rows=owner.e.state['buffs'][str(owner.actor)]
            rows['401276']['serial']+=1
            rows['401277']['source']+=7
            rows['401279']['literal_book_source']=0
            rows['401280']['literal_native_add']='00'
        owner.call(replace_rows);before=copy.deepcopy(owner.e.state)
        result=self.quote(owner,group);self.assertEqual(result.status,'noop')
        self.assertEqual(owner.e.state,before)

    def test_only_exact_relation_removed_while_new_pose_and_cause_are_preserved(self):
        group=self.joined();owner=self.a
        def replace_pose():
            row=owner.e.state['buffs'][str(owner.actor)]['401274'];row['serial']+=100
            cause=owner.e.state['status']['youyu_speed_causes']['401274'];cause['buff']=copy.deepcopy(row)
        owner.call(replace_pose);pose=copy.deepcopy(owner.e.state['buffs'][str(owner.actor)]['401274'])
        result=self.quote(owner,group);self.assertEqual(result.status,'ready')
        self.assertEqual(result.draft.removed,((401279,self.b.actor,group.tail.buffs[1].serial),))
        done=self.apply(owner,result.draft);self.assertEqual(done.status,'applied')
        self.assertEqual(owner.e.state['buffs'][str(owner.actor)],{'401274':pose})
        self.assertEqual(owner.e.state['status'][KEY]['effective'],(140,0))

    def test_source200_already_removed_instances_is_noop(self):
        group=self.joined()
        self.publish(self.a);self.publish(self.b);snapshot=self.capture(self.a)
        effects=self.a.call(lambda:quote(snapshot,skill=LEAVE,entry=self.a.e))
        packet=fixture.request(self.a.actor,self.b.actor,sid=LEAVE,flow=72)
        self.assertEqual(self.a.call(lambda:self.a.tx.cast(packet,effects)),[])
        for _ in range(3):self.assertEqual(self.poll(self.a).status,'pending')
        result=self.poll(self.a);self.assertEqual(result.status,'committed')
        self.send_root(self.a,result)
        def retire():
            self.a.e.cancel('youyu_group_retired')
            for publication in tuple(self.casts.delivery.publications.values()):
                self.casts.delivery.retire(publication)
        self.a.call(retire);before=self.a.e.state
        self.assertEqual(self.quote(self.a,group).status,'noop');self.assertIs(self.a.e.state,before)

    def test_changed_scene_or_entry_or_lease_is_stale_without_touching_state(self):
        group=self.joined();owner=self.a;member=group.tail;before=copy.deepcopy(owner.e.state)
        changed=replace(group,members=group.members[:-1]+(replace(member,entry=member.entry+1),))
        self.assertEqual(self.quote(owner,changed).status,'stale')
        owner.call(lambda:setattr(owner.e,'scope',(owner.actor,10005,'other',0)))
        self.assertEqual(self.quote(owner,group).status,'stale');self.assertEqual(owner.e.state,before)

    def test_root_feedback_and_default_retirement_are_explicit_barriers(self):
        group=self.joined(feedback=False);before=self.a.e.state
        self.assertEqual(self.quote(self.a,group).reason,'owner_feedback_or_transaction_pending')
        for owner in(self.a,self.b):
            for packet in owner.call(owner.tx.delivery_replies):
                self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packet)))
                owner.receive()
        result=self.quote(self.a,group)
        self.assertEqual(result.reason,'native_default_retirement_required');self.assertTrue(result.publications)
        self.assertIs(self.a.e.state,before)

    def test_ordinary_reply_pending_and_reserved_transaction_defer_without_draft(self):
        group=self.joined();owner=self.a
        owner.call(lambda:owner.tx._reply_packets.append(b'ordinary'))
        self.assertEqual(self.quote(owner,group).reason,'ordinary_or_source_reply_pending')
        owner.call(owner.tx._reply_packets.clear)
        owner.call(lambda:setattr(owner.tx.tx,'active',SimpleNamespace()))
        self.assertEqual(self.quote(owner,group).reason,'owner_feedback_or_transaction_pending')
        owner.call(lambda:setattr(owner.tx.tx,'active',None))

    def test_changed_profile_with_old_speed_marker_requires_explicit_retirement(self):
        group=self.joined();owner=self.a
        def change():owner.e.profile['_cleanup_profile_test']=True
        owner.call(change);before=copy.deepcopy(owner.e.state)
        self.assertNotEqual(group.tail.profile,_profile_hash(owner.e.profile))
        # A real profile fingerprint field, not an unrelated display field.
        owner.call(lambda:owner.e.profile.__setitem__('level',owner.e.profile['level']+1))
        result=self.quote(owner,group)
        self.assertEqual((result.status,result.reason),('deferred','profile_speed_retirement_required'))
        self.assertEqual(owner.e.state,before)

    def test_changed_profile_after_speed_retirement_can_remove_exact_old_buffs(self):
        group=self.joined();owner=self.a
        def change():
            owner.e.profile['_literal_book_skills']=[]
            owner.e.state['status'].pop(KEY)
        owner.call(change)
        result=self.quote(owner,group);self.assertEqual(result.status,'ready')
        self.assertEqual(self.apply(owner,result.draft).status,'applied')
        self.assertEqual(owner.e.state['buffs'][str(owner.actor)],{})

    def test_apply_rechecks_state_profile_scene_reply_and_speed_store_without_mutation(self):
        group=self.joined();owner=self.a;result=self.quote(owner,group)
        owner.call(lambda:owner.e.state['status'].__setitem__('new_ordinary_state',1))
        self.assertEqual(self.apply(owner,result.draft).status,'stale')
        result=self.quote(owner,group);before=owner.e.state
        owner.call(lambda:owner.tx._reply_packets.append(b'queued'))
        self.assertEqual(self.apply(owner,result.draft).status,'deferred');self.assertIs(owner.e.state,before)
        owner.call(owner.tx._reply_packets.clear)
        store=owner.speed_owner.store
        draft=copy.deepcopy(store.state);draft.next_guid+=1;store._commit(draft)
        result2=self.apply(owner,result.draft)
        self.assertEqual(result2.status,'deferred');self.assertIn('speed_projection_changed',result2.reason)
        self.assertIs(owner.e.state,before)

    def test_draft_tampering_and_foreign_owner_fail_before_install(self):
        group=self.joined();result=self.quote(self.a,group);before=self.a.e.state
        with self.assertRaisesRegex(ValueError,'Sealed own'):
            self.apply(self.a,replace(result.draft,projection=None))
        with self.assertRaisesRegex(ValueError,'Sealed own'):self.apply(self.b,result.draft)
        self.assertIs(self.a.e.state,before)

    def test_wrong_owner_thread_is_rejected(self):
        group=self.joined()
        with self.assertRaises(TeamRejected):
            cleanup.quote(self.a.tx,group,'leave',group.tail,self.a.lease)

    def test_consumed_retirement_cannot_install_old_ready_draft(self):
        group=self.joined();result=self.quote(self.a,group);before=self.a.e.state
        self.a.call(lambda:self.casts.transactions.groups.cleaned(self.a.lease,group.token))
        self.assertEqual(self.apply(self.a,result.draft).reason,'retirement_consumed_or_replaced')
        self.assertEqual(self.quote(self.a,group).reason,'retirement_consumed_or_replaced')
        self.assertIs(self.a.e.state,before)

    def test_unavailable_speed_preserves_state_and_same_debt_can_retry(self):
        group=self.joined();before=self.a.e.state;value=copy.deepcopy(before)
        with patch.object(cleanup,'prepare',side_effect=ValueError('native sample expired')):
            result=self.quote(self.a,group)
        self.assertEqual((result.status,result.reason),('deferred','speed_projection_unavailable: native sample expired'))
        self.assertIs(self.a.e.state,before);self.assertEqual(self.a.e.state,value)
        result=self.quote(self.a,group)
        self.assertEqual(self.apply(self.a,result.draft).status,'applied')


if __name__=='__main__':unittest.main()
