"""双真实socket/owner线程、原Entry与临时PurchaseStore的玩家事务测试。

这里的prepare回调是受控报价，验证事务边界；不冒充原和光伤害/防护集成。
"""
from concurrent.futures import Future
from pathlib import Path
from queue import Queue
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,socket,sys,tempfile,threading,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_purchase_store import PurchaseStore
from native_raid_team import Registry,TeamRejected
from native_player_combat_transfer import Transfers,Prepared,TransferRejected,CommittedTransferError
from native_dungeon_packets import build_unit_powers
from native_local_server import wire
from skill_support import build_cast_failure


class Peer:
    def __init__(self,test,actor):
        self.test=test;self.actor=actor;self.tasks=Queue();self.server,self.client=socket.socketpair()
        self.client.settimeout(.05);self.thread=threading.Thread(target=self._work,daemon=True);self.thread.start()
        self.call(self._create)

    def _work(self):
        while True:
            task=self.tasks.get()
            if task is None:return
            callback,future=task
            try:future.set_result(callback())
            except BaseException as error:future.set_exception(error)

    def call(self,callback):
        future=Future();self.tasks.put((callback,future));return future.result(timeout=10)

    def _create(self):
        t=self.test;scope=(self.actor,10011,str(self.actor),0)
        profile=copy.deepcopy(t.profile);self.entry=EntrySkills(self.actor,profile,clock=lambda:t.now)
        self.entry.scope=scope;self.entry.state=self.entry.fresh_state(scope)
        self.powers={0:(100,100),1:(200,200),3:(20,100),9:(0,100),10:(0,3)}
        self.store=PurchaseStore(Path(t.tmp.name)/(str(self.actor)+'.json'),self.actor,{},
            initial_powers={0:(100,100),1:(200,200)},mono_clock=lambda:t.now,wall_clock=lambda:1_700_000_000+t.now)
        self.store._commit(copy.deepcopy(self.store.state))
        member=dict(actor=self.actor,name=str(self.actor&0xffff),map_id=10011,instance=0,
            x=100,y=100,hp=100,max_hp=100,mp=200,max_mp=200,dingli=20,max_dingli=100,
            career=0,level=200,gender=0,gongli=1,zhanli=1)
        self.lease=t.registry.register(self.actor,'nonce:'+str(self.actor),self.server,member,scene=scope[2],ready=True)
        c=NS(connection=self.server,session_nonce='nonce:'+str(self.actor),profile=profile,
            team=NS(registry=t.registry,lease=self.lease),active=[NS(entry_skills=self.entry)],scene_ready=True,role=dict(actor_id=self.actor))
        self.host=NS(c=c,store=self.store)
        self.owner=t.transfers.bind(self.lease,self.host,self.entry,snapshot=self.snapshot,
            validate_request=self.validate,prepare_target=self.target,prepare_source=self.source)
        self.relation=True;self.events=[];self.target_install_failure=False;self.source_install_failure=False
        self.source_prepare_failure=False;self.target_mutation=False;self.source_persistent=False
        self.prepare_delay=0
        self.target_store_mutation=False;self.source_store_mutation=False

    def _thread(self):
        if threading.get_ident()!=self.lease.owner_thread:raise AssertionError('callback crossed owner thread')

    def snapshot(self):
        self._thread()
        return dict(scope=self.entry.scope,state=copy.deepcopy(self.entry.state),generation=self.entry.generation,
            cancellation=self.entry.cancellation_serial,serial=self.entry.serial,powers=dict(self.powers),
            persisted=self.store.persisted_sha256)

    def validate(self,request):
        self._thread()
        if not self.relation:raise TransferRejected('关系已撤销')
        if request.payload['root']!=18108001:raise TransferRejected('未认证的原主击')

    def target(self,request):
        self._thread();self.events.append(('target_prepare',threading.get_ident()))
        self.test.now+=self.prepare_delay
        hp=self.store.state.powers[0];damage=request.payload['damage'];after=(max(0,hp[0]-damage),hp[1])
        store=copy.deepcopy(self.store.state);store.powers[0]=after
        state=copy.deepcopy(self.entry.state);state['player_test_target_receipts']=[request.key]
        new_dp=(max(0,self.powers[3][0]-3),self.powers[3][1])
        if self.target_mutation:self.entry.serial+=1
        def install():
            self._thread();self.events.append(('target_install',threading.get_ident()))
            self.entry.state=state
            if self.target_install_failure:raise ValueError('受方Store之后安装失败')
            self.powers[0]=after;self.powers[3]=new_dp
            if self.target_store_mutation:self.store.state.powers[0]=(1,100)
        packets=(build_unit_powers(self.actor,powers={0:after}),build_unit_powers(self.actor,powers={3:new_dp}))
        return Prepared(store,lambda:None,install,dict(damage=damage,before_hp=hp,after_hp=after),packets,{0:after,3:new_dp})

    def source(self,request,ack):
        self._thread();self.events.append(('source_prepare',threading.get_ident()))
        if self.source_prepare_failure:raise OSError('源方准备暂不可用')
        state=copy.deepcopy(self.entry.state);state['player_test_source_receipts']=[request.key]
        changes={3:(25,100),9:(10,100)}if ack.accepted else{}
        if self.source_persistent:changes[0]=(99,100)
        def install():
            self._thread();self.events.append(('source_install',threading.get_ident()))
            self.entry.state=state
            if self.source_install_failure:raise ValueError('源方内存安装失败')
            self.powers.update(changes)
            if self.source_store_mutation:self.store.state.powers[0]=(1,100)
        packets=(build_unit_powers(self.actor,powers=changes),)if changes else(build_cast_failure(18108001,9),)
        return Prepared(None,lambda:None,install,{},packets,changes)

    def poll(self):return self.call(self.owner.poll)
    def submit(self,target,key='phase:1',payload=None,deadline=None):
        return self.call(lambda:self.owner.submit(key,target.lease,payload or dict(root=18108001,damage=7),
            deadline=self.test.now+1 if deadline is None else deadline))
    def view(self):return self.call(self.snapshot)
    def send(self,packets=None):
        packets=self.poll()if packets is None else packets
        for packet in packets:
            self.call(lambda packet=packet:self.owner.send(self.server,packet))
            self.test.assertEqual(self.client.recv(8192),wire(packet))
        return packets
    def close(self):
        def retire():
            if not self.owner.closed:self.owner.close()
            if self.lease.token in self.test.registry.peers:self.test.registry.unregister(self.lease)
        try:self.call(retire)
        finally:
            self.tasks.put(None);self.thread.join(timeout=2);self.server.close();self.client.close()


class PlayerTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=load_profiles(200)[0]

    def setUp(self):
        self.now=100.;self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.registry=Registry(clock=lambda:self.now);self.transfers=Transfers(self.registry)
        self.a=Peer(self,0x1000000000101);self.addCleanup(self.a.close)
        self.b=Peer(self,0x1000000000102);self.addCleanup(self.b.close)

    def receive(self):
        token=self.a.submit(self.b);packets=self.b.poll();return token,packets

    def test_receiver_real_store_then_ack_then_source_session_only(self):
        before_a=self.a.store.path.read_bytes();before_b=self.b.store.path.read_bytes()
        with patch.object(self.a.store,'_commit',side_effect=AssertionError('源命中不能再次写Store')):
            token=self.a.submit(self.b);self.assertEqual(self.a.poll(),())
            self.assertEqual(self.a.view()['powers'][9],(0,100));self.assertEqual(self.b.store.path.read_bytes(),before_b)
            target=self.b.poll();job=self.transfers.jobs[token]
            self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted)
            self.assertEqual(self.b.store.state.powers[0],(93,100));self.assertEqual(len(target),2)
            self.assertEqual(self.a.view()['powers'][9],(0,100))
            source=self.a.poll();self.assertEqual(self.a.view()['powers'][9],(10,100))
            self.assertEqual(self.a.view()['powers'][3],(25,100));self.assertEqual(job.status,'settled')
            self.assertEqual(self.a.store.path.read_bytes(),before_a)
            self.assertNotEqual(self.b.store.path.read_bytes(),before_b)
            self.b.send(target);self.a.send(source)
            self.assertFalse(self.a.call(lambda:self.a.owner.blocked))

    def test_callback_owner_threads_and_bind_thread_are_real(self):
        with self.assertRaises(TeamRejected):self.a.owner.poll()
        with self.assertRaises(TeamRejected):
            self.transfers.bind(self.a.lease,self.a.host,self.a.entry,snapshot=self.a.snapshot,
                validate_request=self.a.validate,prepare_target=self.a.target,prepare_source=self.a.source)
        self.receive();self.a.poll()
        self.assertNotEqual(self.a.lease.owner_thread,self.b.lease.owner_thread)
        self.assertTrue(all(thread==self.a.lease.owner_thread for _,thread in self.a.events))
        self.assertTrue(all(thread==self.b.lease.owner_thread for _,thread in self.b.events))

    def test_source_gameplay_is_reserved_until_ack_and_feedback_send(self):
        self.a.submit(self.b)
        with self.assertRaises(TransferRejected):self.a.call(lambda:self.a.owner.run_gameplay(lambda:None))
        self.b.poll();packets=self.a.poll()
        with self.assertRaises(TransferRejected):self.a.call(lambda:self.a.owner.run_gameplay(lambda:None))
        self.a.send(packets)
        self.assertEqual(self.a.call(lambda:self.a.owner.run_gameplay(lambda:7)),7)

    def test_duplicate_submit_poll_ack_and_send_do_not_repeat_damage_or_gain(self):
        token=self.a.submit(self.b);self.assertEqual(self.a.submit(self.b),token)
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
            target=self.b.poll();self.assertEqual(self.b.poll(),target);self.assertEqual(writer.call_count,1)
            source=self.a.poll();self.assertEqual(self.a.poll(),source)
            self.b.send(target);self.a.send(source)
            self.assertEqual(self.a.submit(self.b),token);self.assertEqual(self.b.poll(),())
            self.assertEqual(self.a.poll(),());self.assertEqual(writer.call_count,1)
        self.assertEqual(self.a.view()['powers'][9],(10,100))
        self.a.call(lambda:self.a.owner.send(self.a.server,source[0]))
        with self.assertRaises(socket.timeout):self.a.client.recv(1)

    def test_input_is_detached_and_live_objects_rejected(self):
        payload=dict(root=18108001,damage=7)
        self.a.submit(self.b,payload=payload);payload['damage']=50;self.b.poll()
        self.assertEqual(self.b.store.state.powers[0],(93,100))
        self.a.send(self.a.poll());self.b.send()
        for value in(self.a.entry,self.a.store,lambda:None):
            with self.assertRaises(ValueError):self.a.submit(self.b,key='bad',payload=dict(root=18108001,damage=7,obj=value))

    def test_cached_request_fingerprint_avoids_repeated_full_signature_walks(self):
        import native_player_combat_transfer as transfer
        self.a.submit(self.b)
        with patch.object(transfer,'_request_signature',wraps=transfer._request_signature) as full_walk:
            self.b.poll()
        full_walk.assert_not_called()
        self.assertEqual(self.b.store.state.powers[0],(93,100))

    def test_nested_request_tampering_falls_back_to_signature_and_rejects_before_store(self):
        token=self.a.submit(self.b);job=self.transfers.jobs[token]
        before=self.b.store.path.read_bytes()
        job.request.payload['damage']=99
        with self.assertRaisesRegex(ValueError,'玩家事务请求凭据已改变'):
            self.b.poll()
        self.assertEqual(self.b.store.path.read_bytes(),before)
        self.assertEqual(self.b.store.state.powers[0],(100,100))
        self.assertIsNone(job.ack)

    def test_same_phase_key_with_different_input_is_rejected(self):
        self.a.submit(self.b)
        with self.assertRaises(ValueError):self.a.submit(self.b,payload=dict(root=18108001,damage=8))

    def test_crossed_outgoing_requests_cannot_deadlock(self):
        self.a.submit(self.b)
        with self.assertRaises(TransferRejected):self.b.submit(self.a)
        self.b.poll();self.a.poll();self.assertEqual(self.b.store.state.powers[0],(93,100))

    def test_receiver_requotes_current_local_hp_and_state(self):
        self.a.submit(self.b)
        def change():
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(80,100)
            self.b.store._commit(draft);self.b.powers[0]=(80,100)
        self.b.call(lambda:self.b.owner.run_gameplay(change));self.b.poll()
        self.assertEqual(self.b.store.state.powers[0],(73,100))

    def test_relation_revocation_is_negative_ack_without_store_or_reward(self):
        before=self.b.store.path.read_bytes();token=self.a.submit(self.b);self.b.relation=False
        self.assertEqual(self.b.poll(),());self.assertFalse(self.transfers.jobs[token].ack.accepted)
        self.a.poll();self.assertEqual(self.b.store.path.read_bytes(),before)
        self.assertEqual(self.a.view()['powers'][9],(0,100))

    def test_store_failure_does_not_ack_and_retry_commits_once(self):
        token=self.a.submit(self.b);before=self.b.store.path.read_bytes();state=self.b.view()
        with patch.object(self.b.store,'_commit',side_effect=OSError('磁盘失败')):
            with self.assertRaises(OSError):self.b.poll()
        self.assertEqual(self.b.store.path.read_bytes(),before);self.assertEqual(self.b.view(),state)
        self.assertIsNone(self.transfers.jobs[token].ack);self.assertEqual(self.a.poll(),())
        self.b.poll();self.a.poll();self.assertEqual(self.b.store.state.powers[0],(93,100))

    def test_target_post_store_install_failure_is_preserved_and_never_rehit(self):
        token=self.a.submit(self.b);self.b.target_install_failure=True
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
            with self.assertRaises(CommittedTransferError):self.b.poll()
            self.assertTrue(self.transfers.jobs[token].target_committed)
            self.assertEqual(self.transfers.jobs[token].status,'target_fault')
            self.assertIsNone(self.transfers.jobs[token].ack)
            self.assertTrue(self.b.call(lambda:self.b.owner.blocked))
            with self.assertRaises(TransferRejected):self.b.call(lambda:self.b.owner.run_gameplay(lambda:None))
            self.b.target_install_failure=False
            with self.assertRaises(CommittedTransferError):self.b.poll()
            with self.assertRaises(CommittedTransferError):self.a.poll()
            self.assertEqual(writer.call_count,1)
        self.assertEqual(self.b.store.state.powers[0],(93,100));self.assertEqual(self.a.view()['powers'][9],(0,100))

    def test_source_prepare_failure_retains_committed_ack_for_retry(self):
        token,_=self.receive();self.a.source_prepare_failure=True
        with self.assertRaises(OSError):self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'acknowledged')
        self.a.source_prepare_failure=False;self.a.poll()
        self.assertEqual(self.b.store.state.powers[0],(93,100));self.assertEqual(self.a.view()['powers'][9],(10,100))

    def test_source_install_fault_is_not_replayed(self):
        token,_=self.receive();self.a.source_install_failure=True
        with self.assertRaises(CommittedTransferError):self.a.poll()
        self.a.source_install_failure=False
        with self.assertRaises(CommittedTransferError):self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'source_fault')
        self.assertEqual(sum(name=='source_install'for name,_ in self.a.events),1)

    def test_target_install_cannot_silently_mutate_committed_store_in_memory(self):
        token=self.a.submit(self.b);self.b.target_store_mutation=True
        with self.assertRaises(CommittedTransferError):self.b.poll()
        self.assertEqual(self.transfers.jobs[token].status,'target_fault')
        self.assertIsNone(self.transfers.jobs[token].ack)

    def test_source_session_install_cannot_mutate_persistent_state_in_place(self):
        token,_=self.receive();self.a.source_store_mutation=True
        with self.assertRaises(CommittedTransferError):self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'source_fault')

    def test_source_persistent_change_is_rejected_before_install(self):
        token,_=self.receive();self.a.source_persistent=True
        with self.assertRaises(ValueError):self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'acknowledged')
        self.assertEqual(self.a.view()['powers'][9],(0,100));self.a.source_persistent=False;self.a.poll()
        self.assertEqual(self.b.store.state.powers[0],(93,100))

    def test_source_state_cas_catches_ungated_mutation_after_target_commit(self):
        token,_=self.receive();self.a.call(lambda:self.a.powers.update({9:(1,100)}))
        with self.assertRaises(CommittedTransferError):self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'source_fault')
        self.assertEqual(self.a.view()['powers'][9],(1,100))

    def test_target_prepare_cas_prevents_store_after_state_mutation(self):
        token=self.a.submit(self.b);before=self.b.store.path.read_bytes();self.b.target_mutation=True
        self.b.poll();self.assertFalse(self.transfers.jobs[token].ack.accepted)
        self.assertEqual(self.b.store.path.read_bytes(),before)

    def test_deadline_is_rechecked_after_quote_and_before_store(self):
        token=self.a.submit(self.b);before=self.b.store.path.read_bytes();self.b.prepare_delay=2
        self.b.poll();self.assertFalse(self.transfers.jobs[token].ack.accepted)
        self.assertFalse(self.transfers.jobs[token].target_committed)
        self.assertEqual(self.b.store.path.read_bytes(),before)

    def test_successful_slow_store_is_acknowledged_without_post_write_expiry(self):
        token=self.a.submit(self.b);writer=self.b.store._commit
        def slow_store(draft):
            writer(draft);self.now+=2
        with patch.object(self.b.store,'_commit',side_effect=slow_store):self.b.poll()
        self.assertTrue(self.transfers.jobs[token].ack.accepted);self.a.poll()
        self.assertEqual(self.a.view()['powers'][9],(10,100))

    def test_timeout_removes_mailbox_before_receipt_history_retirement(self):
        token=self.a.submit(self.b);self.now+=2;self.a.poll()
        self.assertNotIn(token,self.transfers.inbox[self.b.lease.token])

    def test_timeout_before_target_commit_rejects_but_committed_ack_never_expires(self):
        token=self.a.submit(self.b);self.now+=2;self.a.poll();self.b.poll()
        self.assertFalse(self.transfers.jobs[token].ack.accepted);self.assertEqual(self.b.store.state.powers[0],(100,100))
        self.a.send();token=self.a.submit(self.b,key='phase:2');self.b.poll();self.now+=60;self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'settled');self.assertEqual(self.a.view()['powers'][9],(10,100))

    def test_target_close_before_commit_rejects_old_request(self):
        token=self.a.submit(self.b);self.b.call(self.b.owner.close);self.a.poll()
        self.assertFalse(self.transfers.jobs[token].ack.accepted);self.assertEqual(self.b.store.state.powers[0],(100,100))

    def test_target_close_after_commit_does_not_destroy_source_ack(self):
        token,_=self.receive();self.b.call(self.b.owner.close);self.a.poll()
        self.assertEqual(self.transfers.jobs[token].status,'settled');self.assertEqual(self.a.view()['powers'][9],(10,100))

    def test_source_close_cancels_only_uncommitted_request(self):
        token=self.a.submit(self.b);self.a.call(self.a.owner.close);self.b.poll()
        self.assertEqual(self.b.store.state.powers[0],(100,100));self.assertNotIn(token,self.transfers.jobs)

    def test_old_recipient_binding_cannot_reach_new_session(self):
        token=self.a.submit(self.b);self.b.call(self.b.owner.close)
        def replace_owner():
            self.b.owner=self.transfers.bind(self.b.lease,self.b.host,self.b.entry,snapshot=self.b.snapshot,
                validate_request=self.b.validate,prepare_target=self.b.target,prepare_source=self.b.source)
        self.b.call(replace_owner);self.b.poll();self.a.poll()
        self.assertFalse(self.transfers.jobs[token].ack.accepted);self.assertEqual(self.b.store.state.powers[0],(100,100))

    def test_send_failure_preserves_exact_frame_until_actual_sendall(self):
        _,packets=self.receive()
        with patch.object(socket.socket,'sendall',side_effect=OSError('发送失败')):
            with self.assertRaises(OSError):self.b.call(lambda:self.b.owner.send(self.b.server,packets[0]))
        self.assertEqual(self.b.poll(),packets);self.b.send(packets);self.assertEqual(self.b.poll(),())
        self.b.call(lambda:self.b.owner.send(self.b.server,packets[0]))
        with self.assertRaises(socket.timeout):self.b.client.recv(1)

    def test_feedback_connection_and_order_are_enforced(self):
        _,packets=self.receive()
        with self.assertRaises(TeamRejected):self.b.call(lambda:self.b.owner.send(self.a.server,packets[0]))
        with self.assertRaises(ValueError):self.b.call(lambda:self.b.owner.send(self.b.server,packets[1]))
        self.b.send(packets)

    def test_ack_payload_tampering_is_detected(self):
        token,_=self.receive();self.transfers.jobs[token].ack.value['damage']=1000
        with self.assertRaises(ValueError):self.a.poll()
        self.assertEqual(self.a.view()['powers'][9],(0,100))

    def test_source_callback_only_accepts_exact_committed_ack_for_its_request(self):
        from dataclasses import replace
        token,_=self.receive();job=self.transfers.jobs[token]
        request=replace(job.request,payload=copy.deepcopy(job.request.payload))
        ack=replace(job.ack,value=copy.deepcopy(job.ack.value))
        self.assertTrue(self.a.call(lambda:self.a.owner.validate_ack(request,ack)))
        altered=replace(ack,value=dict(ack.value,quotation='source invented result'))
        with self.assertRaises(ValueError):self.a.call(lambda:self.a.owner.validate_ack(request,altered))
        foreign=replace(request,key='other issued phase')
        with self.assertRaises(ValueError):self.a.call(lambda:self.a.owner.validate_ack(foreign,ack))
        with self.assertRaises(ValueError):self.b.call(lambda:self.b.owner.validate_ack(request,ack))
        self.assertEqual(job.status,'acknowledged');self.assertEqual(self.a.view()['powers'][9],(0,100))
        self.a.poll();self.assertEqual(self.a.view()['powers'][9],(10,100))


if __name__=='__main__':unittest.main()
