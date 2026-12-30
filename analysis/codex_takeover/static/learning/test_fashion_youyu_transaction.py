"""真实临时socket/两个owner、实际Entry和单个PurchaseStore writer；没有正式角色。"""
from dataclasses import replace
from pathlib import Path
import copy,sys,tempfile,threading,unittest
from types import SimpleNamespace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_effects as fixture
from fashion_youyu_effects import quote,LEAVE
from fashion_youyu_transaction import Transactions
from native_purchase_store import PurchaseStore
from native_raid_team import TeamRejected
from native_roles import Roles
from native_career_speed_owner import decode as decode_speed,KEY as SPEED_KEY
from fashion_speed_skills import YOUYU_CAUSES


class YouyuTransactionTests(unittest.TestCase):
    context=fixture.YouyuEffectsTests.context
    publish=fixture.YouyuEffectsTests.publish
    solo=fixture.YouyuEffectsTests.solo
    buff=fixture.YouyuEffectsTests.buff
    consent=fixture.YouyuEffectsTests.consent
    capture=fixture.YouyuEffectsTests.capture
    joined_draft=fixture.YouyuEffectsTests.joined_draft

    @classmethod
    def setUpClass(cls):fixture.YouyuEffectsTests.setUpClass.__func__(cls)

    def setUp(self):
        fixture.YouyuEffectsTests.setUp(self)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.stores={}
        for owner in(self.a,self.b):
            store=PurchaseStore(Path(self.tmp.name)/(str(owner.actor)+'.json'),owner.actor,self.catalog.policies,
                initial_powers=dict(owner.current.powers),mono_clock=lambda:self.now,wall_clock=lambda:1_700_000_000+self.now)
            store._commit(copy.deepcopy(store.state));self.stores[owner.actor]=store
        self.manager=Transactions(self.service);self.writes=[];self.committed_skills=[];self.slow=False
        for owner in(self.a,self.b):
            # 两个真实Roles与PurchaseStore；本测试仍是受控owner容器，非正式Coordinator。
            def speed_owner(owner=owner):
                roles=Roles(CORE/'player_speed_candidate.dat',Path(self.tmp.name)/(str(owner.actor)+'.roles.json'),
                    lambda *a,**k:None,lambda *a:None,lambda *a:True,lambda *a:[])
                c=SimpleNamespace(roles=roles,active=[SimpleNamespace(entry_skills=owner.e)],profile=owner.e.profile,
                    role=dict(actor_id=owner.actor),scene_ready=True,npcs=SimpleNamespace(scene=owner.current.scope[2],by_actor={}))
                return SimpleNamespace(c=c,store=self.stores[owner.actor],mall=SimpleNamespace(actor=owner.actor),
                    context=None,map_id=owner.current.scope[1],scene=owner.current.scope[2],active=lambda:True)
            owner.speed_owner=owner.call(speed_owner)
            owner.tx=owner.call(lambda owner=owner:self.manager.owner(owner.lease,owner.e,lambda:self.context(owner),
                commit=lambda effects,owner=owner:self.commit(owner,effects),speed_owner=owner.speed_owner))
            self.addCleanup(lambda owner=owner:owner.call(lambda:owner.tx.close())if owner.lease.token in self.registry.peers else None)

    def commit(self,owner,effects):
        self.assertEqual(threading.get_ident(),owner.lease.owner_thread)
        self.writes.append(owner.actor);store=self.stores[owner.actor]
        # 合法Store字段只作可观察写入标记，不把道具ready_at伪装技能CD。
        draft=copy.deepcopy(store.state);draft.next_guid+=1
        store._commit(draft)
        self.committed_skills.append(effects.skill)
        if self.slow:self.now+=2

    def poll(self,owner):return owner.call(owner.tx.poll)

    def start(self):
        value=self.joined_draft();token=self.a.call(lambda:self.a.tx.start(value));return value,token

    def staged(self):
        value,token=self.start()
        for owner in(self.a,self.b,self.a,self.b):
            result=self.poll(owner);self.assertEqual(result.status,'pending');self.assertEqual(result.packets,())
        return value,token

    def ready(self):
        value,token=self.staged()
        for owner in(self.a,self.b):self.assertEqual(self.poll(owner).status,'pending')
        return value,token

    def bytes(self):return {actor:store.path.read_bytes()for actor,store in self.stores.items()}

    def test_target_stage_and_both_final_votes_before_source_writer_and_any_client_packets(self):
        before=self.bytes();value,token=self.start()
        original_a=self.a.e.state;original_b=self.b.e.state
        self.assertTrue(self.a.call(lambda:self.a.tx.blocked));self.assertTrue(self.b.call(lambda:self.b.tx.blocked))
        for owner in(self.a,self.b):
            self.assertEqual(self.poll(owner).status,'pending')
        self.assertIs(self.a.e.state,original_a);self.assertIs(self.b.e.state,original_b)
        self.assertEqual(self.poll(self.a).packets,());self.assertIs(self.b.e.state,original_b)
        self.assertIs(self.a.e.state,original_a) # 真正源authority在writer前仍见旧state。
        self.assertEqual(self.poll(self.b).packets,());self.assertEqual(self.writes,[])
        self.assertEqual(self.bytes(),before)
        self.assertIsNot(self.b.e.state,original_b)
        self.assertEqual(self.poll(self.a).status,'pending')
        self.assertEqual(self.poll(self.a).status,'pending');self.assertEqual(self.writes,[])
        self.assertEqual(self.poll(self.b).status,'pending')
        self.assertEqual(self.poll(self.b).status,'pending');self.assertEqual(self.writes,[])
        result_a=self.poll(self.a);self.assertEqual((result_a.status,result_a.token),('committed',token))
        self.assertEqual(self.writes,[self.a.actor]);self.assertEqual(result_a.packets[:len(value.shared_packets)],value.shared_packets)
        speed_a=[decode_speed(p)for p in result_a.packets if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertEqual([(s['actor'],s['walk'],s['back'])for s in speed_a],[(self.a.actor,140,0)])
        result_b=self.poll(self.b);self.assertEqual(result_b.status,'committed')
        self.assertEqual(result_b.packets[:len(value.shared_packets)],value.shared_packets)
        speed_b=[decode_speed(p)for p in result_b.packets if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertEqual([(s['actor'],s['walk'],s['back'])for s in speed_b],[(self.b.actor,140,0)])
        self.assertEqual(self.bytes()[self.b.actor],before[self.b.actor])
        self.assertNotEqual(self.bytes()[self.a.actor],before[self.a.actor])
        self.assertEqual(self.manager.reserved,{});self.assertIsNone(self.poll(self.a));self.assertIsNone(self.poll(self.b))
        self.assertEqual(self.a.e.state['buffs'],value.sides[0].state['buffs'])
        self.assertEqual(self.b.e.state['buffs'],value.sides[1].state['buffs'])
        self.assertEqual(self.a.e.state['status'][SPEED_KEY]['effective'],(140,0))
        self.assertEqual(self.b.e.state['status'][SPEED_KEY]['effective'],(140,0))
        with self.assertRaises(TeamRejected):self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor))

    def test_source_write_failure_restores_both_exact_entry_objects_and_can_retry(self):
        before=self.bytes();before_state=(self.a.e.state,self.b.e.state);before_serial=(self.a.e.serial,self.b.e.serial)
        value,token=self.ready()
        with patch.object(self.stores[self.a.actor],'_commit',side_effect=OSError('disk unavailable')):
            result=self.poll(self.a)
        self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,());self.assertIn('disk unavailable',result.error)
        self.assertIs(self.a.e.state,before_state[0]);self.assertTrue(self.b.call(lambda:self.b.tx.blocked))
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertIs(self.b.e.state,before_state[1])
        self.assertEqual((self.a.e.serial,self.b.e.serial),before_serial);self.assertEqual(self.bytes(),before)
        self.assertIs(self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor)),value.approval)
        retry=self.a.call(lambda:self.a.tx.start(value));self.assertNotEqual(retry,token)
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b):self.poll(owner)
        self.assertEqual(self.poll(self.a).status,'committed');self.assertEqual(self.poll(self.b).status,'committed')
        self.assertEqual(self.writes,[self.a.actor,self.a.actor])

    def test_target_disappears_after_target_install_before_writer_no_half_pose(self):
        before=self.bytes();original=self.a.e.state;self.ready()
        self.b.call(lambda:self.b.tx.close('target disconnected'))
        self.b.call(lambda:self.registry.unregister(self.b.lease))
        result=self.poll(self.a);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertIs(self.a.e.state,original);self.assertEqual(self.writes,[]);self.assertEqual(self.bytes(),before)
        self.assertEqual(self.manager.reserved,{})

    def test_prepare_timeout_after_tentative_installs_rolls_back_before_writer(self):
        before=self.bytes();original=(self.a.e.state,self.b.e.state);self.ready();self.now+=1.001
        for owner in(self.a,self.b):
            result=self.poll(owner);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertIs(self.a.e.state,original[0]);self.assertIs(self.b.e.state,original[1])
        self.assertEqual(self.writes,[]);self.assertEqual(self.bytes(),before)

    def test_context_move_after_install_rolls_back_without_requiring_old_native_position(self):
        original=(self.a.e.state,self.b.e.state);self.ready()
        moved=replace(self.a.current,physical=(1001,2000,100,0),position=(1001,2000,100,0))
        self.a.call(lambda:setattr(self.a,'current',moved)) # 模拟原生采样更新；普通状态发布在gate内暂停。
        result=self.poll(self.a);self.assertEqual(result.status,'aborted');self.assertIn('owner changed',result.error)
        self.assertEqual(self.poll(self.b).status,'aborted')
        self.assertIs(self.a.e.state,original[0]);self.assertIs(self.b.e.state,original[1]);self.assertEqual(self.writes,[])

    def test_acceptance_linearized_before_slow_successful_source_writer(self):
        value,token=self.ready();self.slow=True
        result_a=self.poll(self.a);self.assertEqual(result_a.status,'committed')
        self.assertGreater(self.now-value.source.observed_at,1)
        result_b=self.poll(self.b);self.assertEqual(result_b.status,'committed')
        self.assertEqual(self.writes,[self.a.actor]);self.assertEqual(self.manager.reserved,{})
        self.assertNotIn(value.approval.invite.token,self.service.approvals)

    def test_ordinary_state_work_is_gated_until_owner_has_committed_outcome(self):
        self.ready();calls=[]
        for owner in(self.a,self.b):
            with self.assertRaisesRegex(ValueError,'reserved'):
                owner.call(lambda owner=owner:owner.tx.run_gameplay(calls.append,owner.actor))
        self.assertEqual(calls,[]);self.poll(self.a)
        self.a.call(lambda:self.a.tx.run_gameplay(calls.append,self.a.actor))
        with self.assertRaisesRegex(ValueError,'reserved'):
            self.b.call(lambda:self.b.tx.run_gameplay(calls.append,self.b.actor))
        self.poll(self.b);self.b.call(lambda:self.b.tx.run_gameplay(calls.append,self.b.actor))
        self.assertEqual(calls,[self.a.actor,self.b.actor])

    def test_duplicate_or_wrong_owner_start_and_foreign_poll_cannot_commit(self):
        value,token=self.start()
        with self.assertRaises(ValueError):self.a.call(lambda:self.a.tx.start(value))
        with self.assertRaises(ValueError):self.b.call(lambda:self.b.tx.start(value))
        with self.assertRaises(TeamRejected):self.a.tx.poll()
        with self.assertRaises(TeamRejected):self.a.call(self.b.tx.poll)
        self.assertEqual(self.writes,[]);self.assertEqual(len(self.manager.reserved),2)

    def test_recipient_changed_before_its_prepare_aborts_without_erasing_its_change(self):
        value,token=self.start();self.poll(self.a)
        self.b.call(lambda:self.b.e.state['status'].update(private_change=1))
        result=self.poll(self.b);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertEqual(self.poll(self.a).status,'aborted');self.assertEqual(self.b.e.state['status']['private_change'],1)
        self.assertEqual(self.writes,[])

    def test_close_before_any_prepare_releases_both_without_source_write(self):
        self.start();self.a.call(lambda:self.a.tx.close('role leaving'))
        self.assertEqual(self.poll(self.b).status,'aborted')
        self.assertEqual(self.manager.reserved,{});self.assertEqual(self.writes,[])

    def test_leave_commits_only_its_own_script_and_no_second_store_writer(self):
        self.ready();self.poll(self.a);self.poll(self.b)
        self.publish(self.a);self.publish(self.b)
        before_b=copy.deepcopy(self.b.e.state);snapshot=self.capture(self.a)
        value=self.a.call(lambda:quote(snapshot,skill=LEAVE,entry=self.a.e));self.a.call(lambda:self.a.tx.start(value))
        for _ in range(3):self.assertEqual(self.poll(self.a).status,'pending')
        result=self.poll(self.a);self.assertEqual(result.status,'committed')
        self.assertEqual(self.a.e.state['buffs'][str(self.a.actor)],{})
        self.assertEqual(self.b.e.state,before_b);self.assertEqual(self.writes,[self.a.actor,self.a.actor])
        self.assertEqual(self.committed_skills[-1],LEAVE)
        self.assertNotIn(YOUYU_CAUSES,self.a.e.state['status'])
        self.assertEqual(self.a.e.state['status'][SPEED_KEY]['effective'],(500,300))
        self.assertEqual(self.b.e.state['status'][SPEED_KEY]['effective'],(140,0))
        speeds=[decode_speed(p)for p in result.packets if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertEqual([(s['actor'],s['walk'],s['back'])for s in speeds],[(self.a.actor,500,300)])

    def test_target_movement_during_final_vote_aborts_before_source_writer(self):
        original=(self.a.e.state,self.b.e.state);before=self.bytes();self.staged()
        moved=replace(self.b.current,physical=(1011,2000,100,0),position=(1011,2000,100,0))
        self.b.call(lambda:setattr(self.b,'current',moved))
        result=self.poll(self.b);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertEqual(self.poll(self.a).status,'aborted')
        self.assertIs(self.a.e.state,original[0]);self.assertIs(self.b.e.state,original[1])
        self.assertEqual(self.bytes(),before);self.assertEqual(self.writes,[])

    def test_target_movement_after_ready_is_checked_again_on_its_writing_poll(self):
        before=self.bytes();self.ready()
        moved=replace(self.b.current,physical=(1011,2000,100,0),position=(1011,2000,100,0))
        self.b.call(lambda:setattr(self.b,'current',moved))
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertEqual(self.poll(self.a).status,'aborted')
        self.assertEqual(self.bytes(),before);self.assertEqual(self.writes,[])

    def test_real_source_writer_reads_nonempty_old_entry_until_its_write_succeeds(self):
        self.solo(self.a);old=self.a.e.state;serial=self.a.e.serial
        self.ready();write=self.a.tx.commit;observed=[]
        def authority(effects):
            self.assertIs(self.a.e.state,old);self.assertIn('401273',old['buffs'][str(self.a.actor)])
            self.assertEqual(self.a.e.serial,serial);observed.append(True)
            write(effects)
            self.assertIs(self.a.e.state,old) # Store已成功，外层才装Entry草稿。
        self.a.call(lambda:setattr(self.a.tx,'commit',authority))
        self.assertEqual(self.poll(self.a).status,'committed');self.assertEqual(self.poll(self.b).status,'committed')
        self.assertEqual(observed,[True]);self.assertIsNot(self.a.e.state,old)
        self.assertNotIn('401273',self.a.e.state['buffs'][str(self.a.actor)])

    def test_committed_target_without_join_can_be_invited_by_another_actual_peer(self):
        self.b.call(lambda:self.b.e.profile.update(skill_entries=[r for r in self.b.e.profile['skill_entries']if r['skill_id']!=fixture.JOIN]))
        self.publish(self.b);self.ready();self.poll(self.a);self.poll(self.b)
        self.publish(self.a);self.publish(self.b)
        self.assertNotIn(fixture.JOIN,self.b.current.learned)
        self.assertIn(401276,{buff.id for buff in self.b.current.buffs})
        other=fixture.peers.Owner(self.service,self.b.actor+1);self.addCleanup(other.close)
        self.b.flush();other.flush()
        invitation=other.request(self.b.actor)
        self.assertIs(invitation.target,self.b.lease) # 只验证邀请权限；尾节点转发/实际队列仍未实现。

    def test_speed_cause_belongs_to_cast_creator_not_recipients_own_book_label(self):
        self.a.call(lambda:self.a.e.profile.update(_literal_book_skills=[]))
        def recipient_permission():
            self.b.e.profile['_literal_book_skills']=[fixture.SOLO]
            self.b.e.profile['skill_entries']=[r for r in self.b.e.profile['skill_entries']if r['skill_id']!=fixture.JOIN]
        self.b.call(recipient_permission);self.publish(self.a);self.publish(self.b)
        self.ready();a=self.poll(self.a);b=self.poll(self.b)
        self.assertEqual((a.status,b.status),('committed','committed'))
        for owner,buff,source in((self.a,401274,self.b.actor),(self.b,401276,self.a.actor)):
            cause=owner.e.state['status'][YOUYU_CAUSES][str(buff)]
            self.assertEqual((cause['creator'],cause['skill']),(self.a.actor,fixture.JOIN))
            self.assertEqual(cause['buff']['source'],source)
            self.assertEqual(owner.e.state['status'][SPEED_KEY]['effective'],(140,0))
        self.publish(self.b);snapshot=self.capture(self.b)
        leave=self.b.call(lambda:quote(snapshot,skill=LEAVE,entry=self.b.e));self.b.call(lambda:self.b.tx.start(leave))
        for _ in range(3):self.assertEqual(self.poll(self.b).status,'pending')
        self.assertEqual(self.poll(self.b).status,'committed')
        self.assertEqual(self.b.e.state['status'][SPEED_KEY]['effective'],(500,300))

    def test_solo_to_pair_replaces_speed_source_without_publishing_double_slow(self):
        from fashion_speed_skills import stage
        self.solo(self.a)
        for owner in(self.a,self.b):
            def initial_speed(owner=owner):
                packets=[];owner.e._career_cast_owner=owner.speed_owner
                owner.e.state=stage(owner.e,copy.deepcopy(owner.e.state),self.context(owner),packets)
                return packets
            packets=owner.call(initial_speed)
            self.assertEqual([(decode_speed(p)['walk'],decode_speed(p)['back'])for p in packets],[(140,0)])
            self.publish(owner)
        self.ready();results=(self.poll(self.a),self.poll(self.b))
        for owner,result in zip((self.a,self.b),results):
            self.assertEqual(result.status,'committed')
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 for p in result.packets))
            self.assertNotIn('401273',owner.e.state['buffs'][str(owner.actor)])
            self.assertEqual(owner.e.state['status'][SPEED_KEY]['effective'],(140,0))
            self.assertEqual(len(owner.e.state['status'][SPEED_KEY]['literal_buffs']),1)

    def test_foreign_pose_requires_exact_recipient_entry_scope_and_buff_cause(self):
        from fashion_speed_skills import sources
        value=self.joined_draft()
        for owner,side in zip((self.a,self.b),value.sides):
            for mode in('missing','entry','scope','buff'):
                with self.subTest(actor=owner.actor,mode=mode):
                    state=copy.deepcopy(side.state);causes=state['status'][YOUYU_CAUSES]
                    if mode=='missing':state['status'].pop(YOUYU_CAUSES)
                    elif mode=='entry':next(iter(causes.values()))['entry']+=1
                    elif mode=='scope':next(iter(causes.values()))['scope']=(owner.actor,99999,'another',0)
                    else:
                        bid=str(next(iter(causes.values()))['buff']['id'])
                        state['buffs'][str(owner.actor)][bid]['serial']+=1
                    self.assertEqual(owner.call(lambda:sources(owner.e,state,scope=owner.current.scope)),[])

    def test_changed_target_roles_baseline_after_tentative_install_aborts_without_speed_or_writer(self):
        from native_career_speed_owner import encode
        before=self.bytes();original=(self.a.e.state,self.b.e.state);self.staged()
        def changed():
            roles=self.b.speed_owner.c.roles
            roles.scene_packets=[encode(p,decode_speed(p)['actor'],600,360)
                if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11 else p for p in roles.scene_packets]
        self.b.call(changed)
        result=self.poll(self.b);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertEqual(self.poll(self.a).status,'aborted');self.assertEqual(self.writes,[])
        self.assertEqual(self.bytes(),before);self.assertIs(self.a.e.state,original[0]);self.assertIs(self.b.e.state,original[1])

    def test_changed_source_speed_baseline_before_writer_aborts(self):
        before=self.bytes();self.ready()
        self.a.call(lambda:setattr(self.a.speed_owner.c,'scene_ready',False))
        result=self.poll(self.a);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertEqual(self.writes,[]);self.assertEqual(self.bytes(),before)

    def test_recipient_store_changes_before_final_vote_are_preserved_and_cancel_pair(self):
        original=self.b.e.state;self.staged()
        def changed():
            store=self.stores[self.b.actor];draft=copy.deepcopy(store.state);draft.next_guid+=5;store._commit(draft)
        self.b.call(changed);disk=self.bytes()
        result=self.poll(self.b);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertEqual(self.poll(self.a).status,'aborted');self.assertEqual(self.bytes(),disk);self.assertEqual(self.writes,[])
        self.assertIs(self.b.e.state,original)

    def test_missing_or_disabled_actual_speed_owner_rejects_before_reserving_pair(self):
        value=self.joined_draft();original=self.a.e.state;before=self.bytes();roles=self.a.speed_owner.c.roles
        self.a.call(lambda:setattr(self.a.speed_owner.c,'roles',object()))
        with self.assertRaisesRegex(ValueError,'Roles speed baseline'):
            self.a.call(lambda:self.a.tx.start(value))
        self.assertFalse(self.manager.reserved);self.assertEqual(self.writes,[])
        self.assertIs(self.a.e.state,original);self.assertEqual(self.bytes(),before)
        self.a.call(lambda:setattr(self.a.speed_owner.c,'roles',roles))
        self.a.call(lambda:self.a.e.profile.update(_description_semantics_enabled=False));self.publish(self.a)
        a,b=self.capture(self.a),self.capture(self.b);value=self.a.call(lambda:quote(a,b,entry=self.a.e))
        with self.assertRaisesRegex(ValueError,'speed transaction unavailable'):
            self.a.call(lambda:self.a.tx.start(value))
        self.assertFalse(self.manager.reserved);self.assertIs(self.a.e.state,original)

    def test_foreign_speed_owner_is_rejected_before_any_store_or_speed_preparation(self):
        import fashion_youyu_transaction as transaction
        with patch.object(transaction,'prepare_speed',side_effect=AssertionError('foreign speed prepare'))as prepare:
            with self.assertRaisesRegex(ValueError,'does not own this Entry'):
                self.a.call(lambda:self.manager.owner(self.a.lease,self.a.e,lambda:self.context(self.a),
                    commit=lambda value:None,speed_owner=self.b.speed_owner))
        self.assertFalse(prepare.called);self.assertFalse(self.manager.reserved)


    def test_common_meditation_write_failure_rolls_back_then_retry_shares_removal(self):
        from native_buff_protocol import build_buff_remove
        self.buff(self.a,1102);self.buff(self.a,3000)
        before=self.bytes();old=(self.a.e.state,self.b.e.state);serial=self.a.e.serial
        value,token=self.ready()
        with patch.object(self.stores[self.a.actor],'_commit',side_effect=OSError('common source save failure')):
            self.assertEqual(self.poll(self.a).status,'aborted')
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertEqual(self.bytes(),before)
        self.assertIs(self.a.e.state,old[0]);self.assertIs(self.b.e.state,old[1]);self.assertEqual(self.a.e.serial,serial)
        self.a.call(lambda:self.a.tx.start(value))
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b):self.poll(owner)
        a,b=self.poll(self.a),self.poll(self.b)
        removal=build_buff_remove(self.a.actor,1102,old[0]['buffs'][str(self.a.actor)]['1102']['serial'])
        self.assertIn(removal,a.packets);self.assertIn(removal,b.packets)
        self.assertNotIn('1102',self.a.e.state['buffs'][str(self.a.actor)])
        self.assertNotIn('3000',self.a.e.state['buffs'][str(self.a.actor)])

    def test_changed_common_result_during_final_vote_aborts_without_writer(self):
        self.buff(self.a,1102)
        self.a.call(lambda:self.a.e.state['buffs'][str(self.a.actor)]['1102'].update(until=self.now+.1))
        self.publish(self.a);old=(self.a.e.state,self.b.e.state);before=self.bytes();self.staged()
        self.now+=.2
        result=self.poll(self.a);self.assertEqual(result.status,'aborted');self.assertEqual(result.packets,())
        self.assertIn('common SkillOut changed',result.error)
        self.assertEqual(self.poll(self.b).status,'aborted');self.assertEqual(self.writes,[]);self.assertEqual(self.bytes(),before)
        self.assertIs(self.a.e.state,old[0]);self.assertIs(self.b.e.state,old[1])

    def test_common_draft_uses_actual_raid_recipient_without_swapping_live_entry(self):
        from native_raid_team import Registry,RaidTeam
        def attach():
            c=self.a.speed_owner.c;c.session_nonce='source-common-team';c.connection=self.a.server
            c.team_member=lambda:fixture.peers.member(self.a.actor)
            c.team=RaidTeam(Registry(clock=lambda:self.now),c,lambda *a,**k:None)
            self.a.e._career_cast_owner=self.a.speed_owner
            return c.team
        team=self.a.call(attach);self.addCleanup(lambda:self.a.call(team.detach))
        old=(self.a.e.state,self.a.e.serial,self.a.speed_owner.c.active[0].entry_skills)
        value=self.joined_draft()
        self.a.call(lambda:self.a.tx.start(value))
        self.assertIs(self.a.e.state,old[0]);self.assertEqual(self.a.e.serial,old[1])
        self.assertIs(self.a.speed_owner.c.active[0].entry_skills,old[2])
        for owner in(self.a,self.b,self.a,self.b,self.a,self.b):self.poll(owner)
        self.assertEqual(self.poll(self.a).status,'committed');self.assertEqual(self.poll(self.b).status,'committed')


if __name__=='__main__':unittest.main()
