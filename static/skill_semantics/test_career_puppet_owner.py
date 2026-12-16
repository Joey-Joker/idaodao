"""Actual CareerPuppet+MovementState+native codec;isolated in-memory Store.

No game/native process/socket/real save. Test transport/native reader receipts
are explicitly fixtures,never claimed as live client observations.
"""
from pathlib import Path
import copy,hashlib,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_zhenwu_shadow import CareerPuppet
from native_movement_state import MovementState
from native_career_puppet_owner import CareerPuppetOwner,config_candidates,NAMESPACE,LOCAL,STRICT
from career_profiles import load_profiles
import native_tangmen_mechanics as tm
A=0x1000000000001;SCOPE=(A,10001,'puppet-owner-fixture',0)
class MemoryStore:
    def __init__(self):self.data={};self.serial=0;self.fail=False
    def commit(self,state):
        if self.fail:raise OSError('isolated Store failure')
        self.data=copy.deepcopy(state);self.serial+=1;return 'memory-commit:'+str(self.serial)
class PuppetOwnerTests(unittest.TestCase):
    def setUp(self):self.events=[];self.store=MemoryStore();self.native_row={}
    def make(self,policy=LOCAL,career=4,gender=0,created=False,reader=False):
        role=dict(actor_id=A,career=career,model=gender.to_bytes(4,'big').hex())
        shadow=CareerPuppet(role,lambda *a,**kw:self.events.append((a,kw)))if career==4 else None
        if shadow:shadow.created=created
        own=CareerPuppetOwner(role,SCOPE,shadow,connection_id='actual-session-fixture',position_policy=policy,
            fixed_pose_reader=(lambda:copy.deepcopy(self.native_row))if reader else None,reader_source='isolated codec receiver fixture;NOT live client'if reader else None)
        return own,shadow
    def ctx(self,event_id='event1',now=10,position=(0,0,0,0),**kw):
        p=list(position);c=dict(scope=SCOPE,event_id=event_id,now=now,position=p,
            ground=dict(owner=A,scope=SCOPE,verified=True,position=p,source='isolated actual terrain owner fixture',version=1))
        c.update(kw);return c
    def commit(self,o,p,state,c):
        self.assertTrue(p.validate(o,state,c));proposed=p.proposed_state(state);receipt=self.store.commit(proposed)
        packets,events=o.install_committed(p,self.store.data,store_commit_id=receipt);return self.store.data,packets,events
    def initialize(self,o,state=None):
        state=state or{};m=MovementState(A,(0,0,0,0));m.sampled=True;c=self.ctx(movement=m)
        p=o.prepare('initialize',state,c);state,packets,_=self.commit(o,p,state,c);return state,packets[0]
    def delivery(self,o,state,packet,now=10.1,eid='delivery1',write_id='write1'):
        pending=state[NAMESPACE]['4']['pending']
        c=self.ctx(event_id=eid,now=now,transport=dict(success=True,scope=SCOPE,connection_id=o.connection_id,
            packet_sha256=hashlib.sha256(packet).hexdigest(),write_id=write_id,pending_event=pending['token']))
        p=o.prepare('transport',state,c);return self.commit(o,p,state,c)[0]
    def placed(self,o,state):
        dest=[100,0,0,0];c=self.ctx(event_id='place1',now=10.2,actions=[dict(kind='delegate_mechanic',feature='puppet.place',puppet_actor=o.shadow.actor,position=dest)],
            ground=dict(owner=A,scope=SCOPE,verified=True,position=dest,source='isolated verified ground',version=2))
        p=o.prepare('actions',state,c);state,packets,_=self.commit(o,p,state,c);return state,packets[0]
    def receiver_row(self,o,packet,now,pending):
        actor,owner,config,raw,selectable,index,x,y,z,layer=struct.unpack_from('>QQIBBBiiiB',packet,24)
        self.native_row=dict(actor=actor,owner=owner,config=config,raw_native_state=raw,scope=SCOPE,position=[x,y,z,layer],
            observed_at=now,ground_verified=True,arrival_verified=True,pending_event=pending)

    def test_original198_configs_gender_and_purpose_limits(self):
        for gender,config in ((0,1),(1,3),(2,5)):
            o,s=self.make(gender=gender);self.assertEqual(o.config_row['config'],config);self.assertEqual(s.config,config)
        self.assertEqual(len(config_candidates(9,0)['candidates']),4)
        self.assertTrue(all(not r['purpose_binding_verified']for r in config_candidates(9,0)['candidates']))
        self.assertEqual(config_candidates(11,0)['candidates'],[])

    def test_prepare_never_mutates_existing_owner_emits_or_store_and_native_bytes_match(self):
        o,s=self.make();m=MovementState(A,(10,20,30,0));m.sampled=True;c=self.ctx(position=m.position,movement=m)
        p=o.prepare('initialize',{},c);self.assertFalse(s.created);self.assertEqual(self.events,[]);self.assertEqual(self.store.data,{})
        self.assertEqual(struct.unpack_from('>QQIBBBiiiB',p.packets[0],24),(s.actor,A,s.config,2,0,0,10,20,30,0))
        state,packets,_=self.commit(o,p,{},c);self.assertTrue(s.created);self.assertIsNone(o.snapshot(10));self.assertEqual(self.events,[])
        state=self.delivery(o,state,packets[0]);self.assertEqual(o.snapshot(10.2)['mode'],'following')
        self.assertIn('not client physics ACK',o.snapshot(10.2)['pose_origin'])

    def test_failed_store_no_created_packets_or_lifecycle_install(self):
        o,s=self.make();m=MovementState(A,(0,0,0,0));m.sampled=True;c=self.ctx(movement=m);p=o.prepare('initialize',{},c)
        self.store.fail=True
        with self.assertRaises(OSError):self.commit(o,p,{},c)
        self.assertFalse(s.created);self.assertIsNone(o.snapshot(10));self.assertEqual(self.store.data,{})
        with self.assertRaisesRegex(ValueError,'persist'):o.install_committed(p,{},store_commit_id='not-really-persisted')

    def test_failed_socket_retry_uses_exact_committed_bytes_without_changing_revision(self):
        o,s=self.make();state,packet=self.initialize(o);before=copy.deepcopy(state)
        self.assertEqual(o.pending_outbox(10.1),(packet,));self.assertEqual(self.store.data,before)
        state=self.delivery(o,state,packet);self.assertEqual(o.pending_outbox(10.2),())

    def test_mutated_movement_ground_or_real_object_rejects_before_store(self):
        o,s=self.make();m=MovementState(A,(0,0,0,0));m.sampled=True;c=self.ctx(movement=m);p=o.prepare('initialize',{},c)
        m.position=(1,0,0,0)
        with self.assertRaisesRegex(ValueError,'receipt changed'):p.validate(o,{},c)
        m.position=(0,0,0,0);c['ground']['version']=2
        with self.assertRaisesRegex(ValueError,'receipt changed'):p.validate(o,{},c)
        c['ground']['version']=1;s.config=3
        with self.assertRaisesRegex(ValueError,'binding'):p.validate(o,{},c)

    def test_wrong_role_config_shadow_object_or_foreign_scene_is_rejected(self):
        role=dict(actor_id=A,career=4,model='00000000');s=CareerPuppet(role,lambda *a,**kw:None);s.config=3
        with self.assertRaisesRegex(ValueError,'matching gender'):CareerPuppetOwner(role,SCOPE,s,connection_id='x')
        with self.assertRaisesRegex(ValueError,'Actual existing'):CareerPuppetOwner(role,SCOPE,object(),connection_id='x')
        o,s=self.make()
        with self.assertRaisesRegex(ValueError,'foreign scene'):o.prepare('tick',{},self.ctx(scope=(A,10002,'other',0)))

    def test_existing_created_owner_can_only_local_resync_or_strict_native_read_not_guess_current_pose(self):
        o,s=self.make(created=True);m=MovementState(A,(0,0,0,0));m.sampled=True;c=self.ctx(movement=m)
        with self.assertRaisesRegex(ValueError,'uncreated'):o.prepare('initialize',{},c)
        p=o.prepare('resync_existing',{},c);self.assertIsNone(o.snapshot(10));state,packets,_=self.commit(o,p,{},c)
        state=self.delivery(o,state,packets[0]);self.assertEqual(o.snapshot(10.2)['mode'],'following')
        strict,s=self.make(STRICT,created=True)
        with self.assertRaisesRegex(ValueError,'STRICT'):strict.prepare('resync_existing',{},c)

    def test_placement_is_pending_until_exact_successful_transport_and_revision_cas(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet)
        first=o.snapshot(10.2);state,packet=self.placed(o,state);pending=o.snapshot(10.2)
        self.assertFalse(pending['pose_fresh']);self.assertFalse(pending['arrived']);self.assertNotEqual(pending['mode'],'placed')
        state=self.delivery(o,state,packet,now=10.3,eid='delivery2',write_id='write2');snap=o.snapshot(50)
        self.assertEqual(snap['position'],[100,0,0,0]);self.assertTrue(snap['arrived']);self.assertEqual(snap['mode'],'placed');self.assertGreater(snap['revision'],first['revision'])
        c=self.ctx(event_id='tick-unrelated',now=11);p=o.prepare('tick',state,c);state,_,_=self.commit(o,p,state,c);self.assertEqual(o.snapshot(11)['revision'],snap['revision'])

    def test_wrong_failed_or_reused_write_receipt_does_not_confirm_place(self):
        o,s=self.make();state,packet=self.initialize(o)
        c=self.ctx(event_id='bad',transport=dict(success=False,connection_id=o.connection_id,scope=SCOPE,packet_sha256=hashlib.sha256(packet).hexdigest(),write_id='x',pending_event='event1'))
        with self.assertRaisesRegex(ValueError,'failed'):o.prepare('transport',state,c)
        c['transport'].update(success=True,packet_sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'wrong-packet'):o.prepare('transport',state,c)
        state=self.delivery(o,state,packet);state,packet=self.placed(o,state)
        with self.assertRaisesRegex(ValueError,'already used'):self.delivery(o,state,packet,now=10.3,eid='different',write_id='write1')
        self.assertFalse(o.snapshot(10.2)['arrived'])

    def test_strict_transport_is_not_native_arrival_and_fixed_reader_confirms_only_original_pending(self):
        o,s=self.make(STRICT,reader=True);state,packet=self.initialize(o);state=self.delivery(o,state,packet)
        self.assertIsNone(o.snapshot(10.2));self.receiver_row(o,packet,10.2,'event1')
        c=self.ctx(event_id='native-observe1',now=10.2,pose_receipt=o.read_fixed_pose());p=o.prepare('observe',state,c);state,_,_=self.commit(o,p,state,c)
        self.assertEqual(o.snapshot(10.3)['mode'],'following');state,packet=self.placed(o,state);state=self.delivery(o,state,packet,now=10.3,eid='delivery2',write_id='write2')
        self.assertFalse(o.snapshot(10.3)['pose_fresh']);self.receiver_row(o,packet,10.4,'wrong')
        with self.assertRaisesRegex(ValueError,'pending source'):o.prepare('observe',state,self.ctx(event_id='native-bad',now=10.4,pose_receipt=o.read_fixed_pose()))
        self.native_row['pending_event']='place1';c=self.ctx(event_id='native-observe2',now=10.4,pose_receipt=o.read_fixed_pose());p=o.prepare('observe',state,c);state,_,_=self.commit(o,p,state,c)
        self.assertTrue(o.snapshot(10.5)['arrived']);self.assertFalse(o.snapshot(12)['pose_fresh'])

    def test_fixed_reader_cannot_rename_state1_as_placed_or_read_foreign_actor(self):
        o,s=self.make(STRICT,created=True,reader=True);self.receiver_row(o,o._wire([0,0,0,0]),10,'none');self.native_row['raw_native_state']=1
        with self.assertRaisesRegex(ValueError,'Unrecovered native'):o.prepare('observe',{},self.ctx(pose_receipt=o.read_fixed_pose()))
        self.native_row.update(raw_native_state=2,actor=999)
        with self.assertRaisesRegex(ValueError,'foreign native'):o.prepare('observe',{},self.ctx(pose_receipt=o.read_fixed_pose()))
        self.native_row.update(actor=s.actor,observed_at=8)
        with self.assertRaisesRegex(ValueError,'stale/future'):o.prepare('observe',{},self.ctx(pose_receipt=o.read_fixed_pose()))

    def test_raw0_cleanup_reuses_exact_original_identity_and_created_changes_after_store(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet);c=self.ctx(event_id='remove1',now=11)
        p=o.prepare('remove',state,c);self.assertTrue(s.created);self.assertEqual(struct.unpack_from('>B',p.packets[0],44)[0],0)
        state,packets,_=self.commit(o,p,state,c);self.assertFalse(s.created);state=self.delivery(o,state,packets[0],now=11.1,eid='delivery-remove',write_id='write-remove')
        self.assertEqual(o.snapshot(11.1)['mode'],'missing')

    def test_pending_expiry_never_marks_arrival_and_invalidates_old_pose(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet);state,packet=self.placed(o,state)
        c=self.ctx(event_id='timeout1',now=16);p=o.prepare('tick',state,c);state,_,events=self.commit(o,p,state,c)
        self.assertTrue(events[0]['resync_required']);self.assertFalse(o.snapshot(16)['pose_fresh']);self.assertFalse(o.snapshot(16)['arrived'])

    def test_owner_ground_original_return3000_threshold_uses_new_native_packet_not_fake_immediate_mode(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet);state,packet=self.placed(o,state)
        state=self.delivery(o,state,packet,now=10.3,eid='delivery2',write_id='write2')
        m=MovementState(A,(3201,0,0,0));m.sampled=True;c=self.ctx(event_id='owner-walked-beyond-return',now=11,position=m.position,movement=m)
        p=o.prepare('owner_ground',state,c);self.assertEqual(len(p.packets),1);self.assertEqual(o.snapshot(11)['mode'],'placed')
        state,packets,_=self.commit(o,p,state,c);self.assertFalse(o.snapshot(11)['pose_fresh'])
        state=self.delivery(o,state,packets[0],now=11.1,eid='auto-return-delivered',write_id='write-auto-return')
        self.assertEqual(o.snapshot(11.2)['mode'],'following');self.assertEqual(o.snapshot(11.2)['position'],[3201,0,0,0])

    def test_new_scene_requires_old_world_release_and_fresh_actual_owner_no_old_outbox_replay(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet)
        role=dict(actor_id=A,career=4,model='00000000');fresh=CareerPuppet(role,lambda *a,**kw:None);newscope=(A,10002,'new-world',0)
        new=CareerPuppetOwner(role,newscope,fresh,state=state,connection_id='new-connection',position_policy=LOCAL)
        self.assertIsNone(new.snapshot(11))
        with self.assertRaisesRegex(ValueError,'Old scene'):new.pending_outbox(11)
        c=self.ctx(event_id='map-transition',now=11,scope=newscope)
        with self.assertRaisesRegex(ValueError,'old world'):new.prepare('reset_scene',state,c)
        c['old_scene_released_owner_verified']=True;p=new.prepare('reset_scene',state,c);state,packets,_=self.commit(new,p,state,c)
        self.assertFalse(packets);self.assertFalse(fresh.created);self.assertEqual(state[NAMESPACE]['4']['scope'],list(newscope))

    def test_yihua_and_sister_requests_have_bounded_lifecycle_but_are_not_fake_executed(self):
        for career,feature in ((9,'jieyu.create_image'),(11,'summon.native_landing')):
            with self.subTest(career=career):
                self.store=MemoryStore();o,_=self.make(career=career);c=self.ctx(actions=[dict(kind='delegate_mechanic',feature=feature,seconds=5)])
                p=o.prepare('actions',{},c);state,packets,_=self.commit(o,p,{},c)
                self.assertFalse(packets);self.assertFalse(p.requests[0]['executed']);self.assertEqual(p.requests[0]['state'],'awaiting_original_owner')
                c=self.ctx(event_id='expire',now=15);p=o.prepare('tick',state,c);state,_,_=self.commit(o,p,state,c)
                self.assertEqual(p.requests[0]['state'],'expired_without_execution');self.assertIsNone(o.snapshot(15))

    def test_double_install_stale_ledger_and_other_namespace_preserved(self):
        o,s=self.make();state={'career_semantics':{'0':{'keep':True}}};m=MovementState(A,(0,0,0,0));m.sampled=True;c=self.ctx(movement=m)
        p=o.prepare('initialize',state,c);state,_,_=self.commit(o,p,state,c);self.assertTrue(state['career_semantics']['0']['keep'])
        with self.assertRaises(ValueError):o.install_committed(p,state,store_commit_id='another')
        with self.assertRaisesRegex(ValueError,'changed'):p.validate(o,state,c)

    def test_real_tangmen_high_level_pending_accepts_only_installed_lifecycle_snapshot(self):
        o,s=self.make();state,packet=self.initialize(o);state=self.delivery(o,state,packet);profile=load_profiles(130)[4]
        c=dict(scope=SCOPE,powers={0:(500,1000),9:(100,200)},now=10.2,root=14110001,flow=1,generation=1,ordinal=1,event_id='high-place',
            accepted=True,position=[0,0,0,0],puppet=o.snapshot(10.2),placement_owner_verified=True,requested_puppet_position=[100,0,0,0])
        q=tm.evaluate('cast',profile,state,c);q.validate(profile,state,c);state=q.install(state)
        ownerctx=self.ctx(event_id='high-native-place',now=10.2,actions=q.actions,
            ground=dict(owner=A,scope=SCOPE,verified=True,position=[100,0,0,0],source='isolated terrain',version=2))
        p=o.prepare('actions',state,ownerctx);state,packets,_=self.commit(o,p,state,ownerctx)
        self.assertFalse(o.snapshot(10.3)['arrived']);state=self.delivery(o,state,packets[0],now=10.3,eid='high-delivery',write_id='high-write')
        tick=dict(c,root=None,event_id='high-confirm-tick',now=10.4,puppet=o.snapshot(10.4),jiqiao_restore_owner='existing')
        q=tm.evaluate('tick',profile,state,tick);self.assertIn('puppet.arrived',q.handled)
        state=q.install(state);self.assertNotIn('placement_pending',state['career_semantics']['4']['statuses'])

if __name__=='__main__':unittest.main()
