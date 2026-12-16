"""两条临时真实连接、各自Entry和原QS；仅验证双方草稿，不宣称172/跟随完成。"""
from dataclasses import replace
from pathlib import Path
import copy,sys,unittest,uuid
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_peers as peers
from fashion_youyu_peers import Peers,Buff
from native_raid_team import Registry,TeamRejected
from native_entry_skills import EntrySkills
import test_literal_skill_books as literal
import test_skill_books as books
from fashion_skill_protocol import build_skill_change
from fashion_youyu_effects import capture,quote,validate_owner,validate_effects,prepare_side,permissions,material,_view_buffs,JOIN,SOLO,LEAVE


class YouyuEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        literal.LiteralBookTests.setUpClass()
        cls.catalog=literal.LiteralBookTests.catalog;cls.profiles=literal.LiteralBookTests.profiles

    def setUp(self):
        learned=literal.LiteralBookTests.case(self,2020049,count=1,gender=0)
        self.assertEqual(literal.LiteralBookTests.error(self,learned.handler.handle_request(0x3e80,books.use())),0)
        self.profile=copy.deepcopy(learned.current[0]);self.profile['_description_semantics_enabled']=True
        self.now=100.;self.registry=Registry(clock=lambda:self.now);self.service=Peers(self.registry)
        self.a=peers.Owner(self.service,peers.A);self.addCleanup(self.a.close)
        self.b=peers.Owner(self.service,peers.B);self.addCleanup(self.b.close)
        for owner in(self.a,self.b):
            owner.e=owner.call(lambda owner=owner:EntrySkills(owner.actor,copy.deepcopy(self.profile),clock=lambda:self.now))
            owner.publish(replace(owner.current,scope=(owner.actor,10004,uuid.uuid4().hex,0),generation=id(owner.e),buffs=()))
            self.publish(owner)
        self.solo(self.b)

    def context(self,owner):
        view=owner.current
        return dict(scope=view.scope,position=view.physical,wire_position=view.position,
            powers=dict(view.powers),target=0,battle=False,native_status={},original_native_facing_radians=view.direction)

    def publish(self,owner):
        def current():
            state=owner.e.fresh_state(owner.current.scope)
            return _view_buffs(state,owner.actor),permissions(owner.e,state)
        buffs,learned=owner.call(current)
        owner.publish(replace(owner.current,buffs=buffs,learned=learned))

    def solo(self,owner):
        def apply():
            e=owner.e;context=dict(self.context(owner),literal_book_root=SOLO)
            state=e.fresh_state(context['scope']);row=dict(copy.deepcopy(material()['raw_skills'][str(SOLO)]),literal_book_source=True)
            e.check(row,state,context);e.operations(row,'LogicFunc',state,context,[])
            e.state=state;e.scope=context['scope']
        owner.call(apply);self.publish(owner)

    def buff(self,owner,bid,*,source=None,anchor=0):
        def apply():
            e=owner.e;state=e.fresh_state(owner.current.scope)
            e.add_buff(state,owner.actor,bid,0,[],source=owner.actor if source is None else source,lifetime='cosmetic-scene',literal_book=bool(anchor))
            if anchor:
                row=state['buffs'][str(owner.actor)][str(bid)];row.update(literal_book_source=anchor,literal_book_anchor=anchor)
            e.state=state;e.scope=owner.current.scope
        owner.call(apply);self.publish(owner)

    def consent(self):
        self.a.flush();self.b.flush();self.a.request(self.b.actor);self.b.flush()
        self.b.request(self.a.actor,mid=peers.wire.ANSWER,result=0);self.a.flush()

    def capture(self,owner):return owner.call(lambda:capture(self.service,owner.lease,owner.e,self.context(owner)))

    def joined_draft(self):
        self.consent();a,b=self.capture(self.a),self.capture(self.b)
        return self.a.call(lambda:quote(a,b,entry=self.a.e))

    def rows(self,side):return side.state['buffs'][str(side.snapshot.lease.actor)]

    def test_original_first_pair_preserves_foreign_sources_and_each_owners_serials(self):
        serial_a=self.a.e.serial;serial_b=self.b.e.serial
        before=(copy.deepcopy(self.a.e.state),copy.deepcopy(self.b.e.state))
        value=self.joined_draft();a,b=value.sides;own=self.rows(a);leader=self.rows(b)
        self.assertEqual(set(own),{'401274','401279'})
        self.assertEqual(set(leader),{'401276','401277','401279','401280'})
        self.assertEqual((a.serial,b.serial),(serial_a+2,serial_b+4))
        self.assertEqual((own['401274']['serial'],own['401279']['serial']),(serial_a+1,serial_a+2))
        self.assertEqual(leader['401276']['source'],self.a.actor)
        self.assertEqual(own['401274']['source'],self.b.actor)
        self.assertEqual(value.follow,((self.b.actor,self.a.actor,serial_a+2),(self.b.actor,self.b.actor,serial_b+4)))
        self.assertEqual((self.a.e.state,self.b.e.state),before)
        self.assertEqual((self.a.e.serial,self.b.e.serial),(serial_a,serial_b))
        self.assertIs(self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor)),value.approval)
        self.assertTrue(self.a.call(lambda:validate_effects(value,self.a.lease)))
        for side in value.sides:
            for packet in side.packets:
                if int.from_bytes(packet[4:8],'big')in(0x161,0x162):
                    self.assertEqual(int.from_bytes(packet[12:20],'big'),side.snapshot.lease.actor)
        self.assertIn(build_skill_change(20201204,forget=True,source_type=1),b.packets)
        self.assertFalse(self.a.e.handles(JOIN)) # 不因脚本草稿而泛开入口权限。

    def test_fish_duet_requires_one_authored_branch_for_each_model_pair(self):
        from fashion_fish_duet import ROOT
        from fashion_youyu_effects import skill_row

        matrix = ((20201449, 20201451, 20201453),
                  (20201451, 20201454, 20201452),
                  (20201453, 20201452, 20201455))
        logic = skill_row(ROOT)['functions']['LogicFunc']['frames']
        for source_gender, branches in enumerate(matrix):
            profile = dict(self.profile, _role_gender=source_gender, _literal_book_skills=[ROOT])
            worker = EntrySkills(self.a.actor, profile, clock=lambda: self.now)
            state = worker.fresh_state(self.a.current.scope)
            for target_gender, expected in enumerate(branches):
                with self.subTest(source=source_gender, target=target_gender):
                    context = dict(literal_book_root=ROOT, target=self.b.actor, target_is_player=True,
                                   owned_duet_target=dict(gender=target_gender))
                    callbacks = [int(operation['arguments'][2]['value'])
                                 for frame in logic if worker.condition(frame['conditions'], state, context)
                                 for operation in frame['operations']]
                    self.assertEqual(callbacks, [expected])

    def test_logic_invocation_snapshot_keeps_leader_self_anchor_after_clearing273(self):
        value=self.joined_draft();leader=self.rows(value.sides[1])
        self.assertNotIn('401273',leader)
        self.assertEqual(leader['401279']['source'],self.b.actor)
        self.assertTrue(any(link[:2]==(self.b.actor,self.b.actor)for link in value.follow))

    def test_wangfanhua_selects_one_original_child_for_each_model_pair(self):
        from fashion_youyu_protocol import WANGFANHUA
        from fashion_youyu_effects import skill_row

        matrix=((20201678,20201679,20201684),
                (20201680,20201685,20201681),
                (20201683,20201682,20201686))
        row=dict(skill_row(WANGFANHUA),literal_book_source=True)
        for source_gender,branches in enumerate(matrix):
            profile=dict(self.profile,_role_gender=source_gender,_literal_book_skills=[WANGFANHUA])
            worker=EntrySkills(self.a.actor,profile,clock=lambda:self.now)
            state=worker.fresh_state(self.a.current.scope)
            for target_gender,child in enumerate(branches):
                with self.subTest(source=source_gender,target=target_gender):
                    context=dict(literal_book_root=WANGFANHUA,target=self.b.actor,target_is_player=True,
                                 owned_duet_target=dict(gender=target_gender))
                    casts,costs=worker.operations(row,'LogicFunc',state,context,[])
                    self.assertEqual((casts,costs),([child],{}))
                    self.assertEqual(skill_row(child)['behaviorID'],child)

    def test_delayed_duets_select_all_authored_model_pairs(self):
        from fashion_yeshanghai import summon
        from fashion_youyu_effects import skill_row
        from fashion_youyu_protocol import CHAOYI,FENGXIE,JIAOYOU,KUIJU,LINGZE,LONGQI,KOUSHU,YESHANGHAI

        matrix=((1,2,7),(3,8,4),(6,5,9))
        ranges=(227,227,226,216,210,226,227,226,226)
        for root in (FENGXIE,YESHANGHAI,JIAOYOU,LONGQI,KOUSHU,CHAOYI,LINGZE,KUIJU):
            row=dict(skill_row(root),literal_book_source=True)
            first_child=20201737 if root==FENGXIE else root+1
            for source_gender,branches in enumerate(matrix):
                profile=dict(self.profile,_role_gender=source_gender,_literal_book_skills=[root])
                worker=EntrySkills(self.a.actor,profile,clock=lambda:self.now)
                state=worker.fresh_state(self.a.current.scope)
                for target_gender,offset in enumerate(branches):
                    with self.subTest(root=root,source=source_gender,target=target_gender):
                        context=dict(literal_book_root=root,target=self.b.actor,target_is_player=True,
                                     owned_duet_target=dict(gender=target_gender))
                        child=first_child+offset-1
                        dispatched=[]
                        casts,costs=worker.operations(row,'LogicFunc',state,context,[],on_cast=dispatched.append)
                        self.assertEqual((casts,costs),([child],{}))
                        self.assertEqual(dispatched,[['EventSource','EventTarget',str(child),'100','0']])
                        branch=skill_row(child)
                        self.assertEqual(branch['behaviorID'],child+1 if root==KOUSHU else child)
                        self.assertEqual(branch['selection']['distanceMax'],ranges[offset-1])
                        if root==YESHANGHAI:
                            recipe,=[[arg['value']for arg in op['arguments']]
                                     for frame in branch['functions']['LogicFunc']['frames']
                                     for op in frame['operations'] if op['operation_name']=='RespawnMonsterByTarget']
                            self.assertEqual(summon(recipe).seconds,(98,100,100,100,105,99,99,99,98)[offset-1])

    def test_source_solo_exit_permission_forgotten_on_join_and_no_peer_buff_cache_leaked(self):
        self.solo(self.a);value=self.joined_draft();a,b=value.sides
        self.assertNotIn('401273',self.rows(a));self.assertNotIn('401273',self.rows(b))
        forget=build_skill_change(20201204,forget=True,source_type=1)
        self.assertIn(forget,a.packets);self.assertIn(forget,b.packets)
        self.assertNotIn(str(self.b.actor),a.state['buffs'])
        self.assertNotIn(str(self.a.actor),b.state['buffs'])

    def test_original_target280_branch_does_not_invent_new_follower_effects(self):
        self.buff(self.b,401280,anchor=JOIN);self.buff(self.a,1007)
        value=self.joined_draft();a,b=value.sides
        self.assertNotIn('1007',self.rows(a));self.assertNotIn('401274',self.rows(a))
        self.assertNotIn('401279',self.rows(a));self.assertEqual(len(value.follow),1)
        self.assertEqual(value.follow[0][:2],(self.b.actor,self.b.actor))
        # 尾节点重定向仍是后续关系层责任；不能把此原分支宣称成功加入队列。

    def test_raw_middle_member_target_keeps_its_own_pose_and_records_predecessor_edge(self):
        def replace_pose():
            e=self.b.e;e.state['buffs'][str(e.actor)].clear()
        self.b.call(replace_pose);self.buff(self.b,401274,source=self.a.actor,anchor=JOIN)
        value=self.joined_draft();a,b=value.sides
        self.assertIn('401274',self.rows(b));self.assertNotIn('401276',self.rows(b))
        self.assertEqual(set(self.rows(b)),{'401274','401277','401280'})
        self.assertEqual(value.follow,((self.b.actor,self.a.actor,a.serial),))

    def test_leave_uses_original_logic_and_skillout_without_clearing_other_owners_state(self):
        joined=self.joined_draft()
        for owner,side in zip((self.a,self.b),joined.sides):
            def install_fixture(owner=owner,side=side):
                owner.e.state=copy.deepcopy(side.state);owner.e.scope=owner.current.scope;owner.e.serial=side.serial
            owner.call(install_fixture)
        self.a.call(lambda:self.service.consume(self.a.lease,joined.approval))
        self.publish(self.a);self.publish(self.b)
        before=copy.deepcopy(self.b.e.state);snapshot=self.capture(self.a)
        value=self.a.call(lambda:quote(snapshot,skill=LEAVE,entry=self.a.e))
        self.assertEqual(self.rows(value.sides[0]),{})
        self.assertEqual(value.follow,());self.assertIsNone(value.approval)
        self.assertEqual(self.b.e.state,before)
        self.assertEqual(set(self.a.e.state['buffs'][str(self.a.actor)]),{'401274','401279'})

    def test_leave_root_needs_pose_and_never_uses_solo273_as_joined_permission(self):
        snapshot=self.capture(self.b)
        with self.assertRaisesRegex(ValueError,'original_NeedsStatusFunc_blocked'):
            self.b.call(lambda:quote(snapshot,skill=LEAVE,entry=self.b.e))

    def test_snapshots_and_effects_reject_mutation_or_post_capture_source_state_changes(self):
        value=self.joined_draft();a=value.source
        self.assertTrue(self.a.call(lambda:validate_owner(a,self.a.e,self.context(self.a))))
        with self.assertRaises(TeamRejected):validate_owner(a,self.a.e,self.context(self.a))
        fake=replace(a,serial=a.serial+1)
        with self.assertRaisesRegex(ValueError,'Sealed'):
            self.a.call(lambda:quote(fake,value.target,entry=self.a.e))
        self.rows(value.sides[0])['401274']['source']=self.a.actor
        with self.assertRaisesRegex(ValueError,'Sealed'):self.a.call(lambda:validate_effects(value,self.a.lease))
        self.a.call(lambda:setattr(self.a.e,'serial',self.a.e.serial+1))
        with self.assertRaisesRegex(ValueError,'owner changed'):
            self.a.call(lambda:validate_owner(a,self.a.e,self.context(self.a)))

    def test_peer_capture_requires_its_real_owner_and_matches_exact_published_buff_rows(self):
        with self.assertRaises(TeamRejected):capture(self.service,self.b.lease,self.b.e,self.context(self.b))
        self.b.call(lambda:self.b.e.state['buffs'][str(self.b.actor)]['401273'].update(serial=123))
        with self.assertRaisesRegex(ValueError,'native Buff wire differs'):self.capture(self.b)

    def test_quote_requires_actual_accepted_delivered_invitation_and_fresh_both_snapshots(self):
        a,b=self.capture(self.a),self.capture(self.b)
        with self.assertRaises(TeamRejected):self.a.call(lambda:quote(a,b,entry=self.a.e))
        self.consent();a,b=self.capture(self.a),self.capture(self.b)
        self.now+=1.001
        with self.assertRaises((ValueError,TeamRejected)):self.a.call(lambda:quote(a,b,entry=self.a.e))
        self.a.publish(self.a.current);self.b.publish(self.b.current)
        fresh=self.capture(self.a)
        with self.assertRaises(ValueError):self.a.call(lambda:quote(fresh,fresh,entry=self.a.e))

    def test_both_actual_owners_prepare_own_side_without_calling_foreign_owner(self):
        value=self.joined_draft()
        for owner,expected in zip((self.a,self.b),value.sides):
            side=owner.call(lambda owner=owner:prepare_side(value,owner.lease,owner.e,self.context(owner)))
            self.assertEqual(side.state,expected.state);self.assertIsNot(side.state,expected.state)
            self.assertEqual(side.serial,expected.serial)
            self.assertEqual(tuple(p for p in side.packets if int.from_bytes(p[4:8],'big')in(0x161,0x162)),value.shared_packets)
            self.assertTrue(owner.call(lambda owner=owner:self.service.validate_approval(owner.lease,value.approval)))
            side.state['buffs'].clear()
            self.assertTrue(owner.call(lambda owner=owner:validate_effects(value,owner.lease)))
        with self.assertRaises(TeamRejected):self.a.call(lambda:prepare_side(value,self.b.lease,self.b.e,self.context(self.b)))
        self.a.call(lambda:self.service.consume(self.a.lease,value.approval))
        with self.assertRaises(TeamRejected):self.b.call(lambda:prepare_side(value,self.b.lease,self.b.e,self.context(self.b)))

    def test_recipient_private_changes_after_publish_block_own_prepare_even_if_views_still_match(self):
        value=self.joined_draft()
        self.b.call(lambda:self.b.e.state['status'].update(other_private_write=1))
        with self.assertRaisesRegex(ValueError,'owner changed'):
            self.b.call(lambda:prepare_side(value,self.b.lease,self.b.e,self.context(self.b)))
        # 源方只读目标已发布副本，不会假称知道未发布的Entry变化。
        self.assertTrue(self.a.call(lambda:validate_effects(value,self.a.lease)))
        self.assertEqual(self.a.e.state,value.source.before)

    def test_both_client_drafts_share_original_buff_order_but_not_other_roles_private_forget(self):
        value=self.joined_draft();prepared=[]
        for owner in(self.a,self.b):
            side=owner.call(lambda owner=owner:prepare_side(value,owner.lease,owner.e,self.context(owner)))
            prepared.append(side)
        actions=[(int.from_bytes(p[4:8],'big'),int.from_bytes(p[12:20],'big'))for p in value.shared_packets]
        a,b=self.a.actor,self.b.actor
        self.assertEqual(actions,[(0x161,a),(0x161,a),(0x161,b),(0x161,b),(0x162,b),(0x161,b),(0x161,b)])
        forget=build_skill_change(20201204,forget=True,source_type=1)
        self.assertNotIn(forget,prepared[0].packets);self.assertIn(forget,prepared[1].packets)
        self.assertEqual(prepared[0].packets,value.shared_packets)
        # 保留一份全序列，不把side0+side1拼接造成跨角色事件重排。

    def test_source_effective187_permission_does_not_require_literal_book_metadata(self):
        def remove_book_label():
            self.a.e.profile['_literal_book_skills']=[]
            self.a.e._refresh_resources()
        self.a.call(remove_book_label);self.publish(self.a)
        self.assertIn(JOIN,self.a.current.learned)
        value=self.joined_draft()
        self.assertEqual(set(self.rows(value.sides[0])),{'401274','401279'})

    def test_target_pose_does_not_require_targets_own_join_permission(self):
        def remove_join():
            self.b.e.profile['skill_entries']=[r for r in self.b.e.profile['skill_entries']if r['skill_id']!=JOIN]
        self.b.call(remove_join);self.publish(self.b)
        self.assertNotIn(JOIN,self.b.current.learned);self.assertIn(SOLO,self.b.current.learned)
        value=self.joined_draft();self.assertIn('401276',self.rows(value.sides[1]))

    def test_book_label_and_dynamic_button_do_not_grant_missing_effective_skill(self):
        def remove_effective():
            self.a.e.profile['skill_entries']=[r for r in self.a.e.profile['skill_entries']if r['skill_id']!=JOIN]
        self.a.call(remove_effective);self.publish(self.a)
        self.assertIn(JOIN,self.a.e.profile['_literal_book_skills']);self.assertNotIn(JOIN,self.a.current.learned)
        self.a.flush();self.b.flush()
        with self.assertRaises(TeamRejected):self.a.request(self.b.actor)

    def test_actual_entry_scope_change_rejects_own_prepare_even_if_published_context_unchanged(self):
        value=self.joined_draft()
        self.b.call(lambda:setattr(self.b.e,'scope',None))
        with self.assertRaisesRegex(ValueError,'owner changed'):
            self.b.call(lambda:prepare_side(value,self.b.lease,self.b.e,self.context(self.b)))

    def test_capture_rejects_foreign_entry_before_reading_its_fresh_state(self):
        from unittest.mock import patch
        with patch.object(self.b.e,'fresh_state',side_effect=AssertionError('foreign Entry read'))as foreign:
            with self.assertRaisesRegex(ValueError,'owner Entry'):
                self.a.call(lambda:capture(self.service,self.a.lease,self.b.e,self.context(self.a)))
            foreign.assert_not_called()


    def test_original_root_distance_is_stricter_than_invitation_visibility(self):
        for physical in(1100.,1100.001):
            with self.subTest(physical=physical):
                self.b.publish(replace(self.b.current,physical=(physical,2000,100,0),position=(1100,2000,100,0)))
                if physical==1100.:self.consent()
                a,b=self.capture(self.a),self.capture(self.b)
                before=(copy.deepcopy(self.a.e.state),copy.deepcopy(self.b.e.state),self.a.e.serial,self.b.e.serial)
                if physical==1100.:
                    value=self.a.call(lambda:quote(a,b,entry=self.a.e))
                    self.assertIn('401274',self.rows(value.sides[0]))
                else:
                    with self.assertRaisesRegex(ValueError,'target_out_of_range'):
                        self.a.call(lambda:quote(a,b,entry=self.a.e))
                self.assertEqual((self.a.e.state,self.b.e.state,self.a.e.serial,self.b.e.serial),before)

    def test_common_meditation_and_companion_clear_in_same_shared_draft_only(self):
        from native_buff_protocol import build_buff_remove
        self.buff(self.a,1102);self.buff(self.a,3000)
        self.a.call(lambda:self.a.e.state['combos'].update({'17100001':dict(index=1,until=200.)}))
        self.publish(self.a);before=copy.deepcopy(self.a.e.state)
        value=self.joined_draft();rows=self.rows(value.sides[0])
        self.assertNotIn('1102',rows);self.assertNotIn('3000',rows)
        self.assertNotIn('17100001',value.sides[0].state['combos'])
        old=before['buffs'][str(self.a.actor)]['1102']
        removal=build_buff_remove(self.a.actor,1102,old['serial'])
        for owner in(self.a,self.b):
            side=owner.call(lambda owner=owner:prepare_side(value,owner.lease,owner.e,self.context(owner)))
            self.assertIn(removal,side.packets)
        self.assertEqual(self.a.e.state,before)

    def test_original_common_block_discards_qs_effects_and_preserves_consent(self):
        self.buff(self.a,11014);self.consent();a,b=self.capture(self.a),self.capture(self.b)
        before=(copy.deepcopy(self.a.e.state),copy.deepcopy(self.b.e.state),self.a.e.serial,self.b.e.serial)
        approval=self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor))
        with self.assertRaisesRegex(ValueError,'original_owned_Buff_SkillOut_blocked'):
            self.a.call(lambda:quote(a,b,entry=self.a.e))
        self.assertEqual((self.a.e.state,self.b.e.state,self.a.e.serial,self.b.e.serial),before)
        self.assertIs(self.a.call(lambda:self.service.approval(self.a.lease,self.b.actor)),approval)

    def test_unrelated_battle_change_does_not_add_198_gate_to_join(self):
        value=self.joined_draft();context=dict(self.context(self.a),battle=True,
            native_status=dict(battle=dict(known=True,value=True,actor_state=2)))
        side=self.a.call(lambda:prepare_side(value,self.a.lease,self.a.e,context))
        self.assertIn('401274',self.rows(side))


if __name__=='__main__':unittest.main()
