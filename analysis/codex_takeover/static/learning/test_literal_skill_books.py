"""真实洛神赋道具：学习事务、重登、失败恢复与原始施法链。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static/combat')]
import test_skill_books as fixture
from native_items import NormalItem
from native_purchase_store import Offer,PurchaseStore
from native_growth_profile import compose_profile
from skill_protocol import decode_learn_all
from literal_skill_books import material,condition_skills,unlocked


class LiteralBookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BookTests.setUpClass();cls.catalog=fixture.BookTests.catalog;cls.profiles=fixture.BookTests.profiles

    def case(self,tid=2020146,*,count=2,gender=1):
        c=fixture.BookTests.case(self)
        c.handler.role['model']=struct.pack('>I',gender).hex()
        c.base['_role_gender']=gender
        state=copy.deepcopy(c.mall.store.state);state.items=[NormalItem(tid,88,count,0,flags=1)]
        c.mall.store._commit(state);c.mall._restore()
        return c

    def error(self,packets):return fixture.BookTests.error(self,packets)

    def test_luoshen_one_debit_complete_learning_and_reload(self):
        c=self.case();before=copy.deepcopy(c.mall.store.state)
        with patch.object(c.mall.store,'_commit',wraps=c.mall.store._commit)as writer:
            result=c.handler.handle_request(0x3e80,fixture.use());self.assertEqual(writer.call_count,1)
        self.assertEqual(self.error(result),0);self.assertEqual(c.mall.store.state.items[0].count,1)
        packets=[p for p in result if int.from_bytes(p[4:8],'big')==0x187];self.assertEqual(len(packets),1)
        self.assertIn(20201496,{e.skill_id for e in decode_learn_all(packets[0])[1]})
        self.assertNotIn(20201493,c.current[0]['skills'])
        self.assertEqual(unlocked(c.mall.store.state.skill_books),[20201496])
        for key,value in before.__dict__.items():
            if key not in('items','skill_books'):self.assertEqual(getattr(c.mall.store.state,key),value,key)
        loaded=PurchaseStore(c.mall.store.path,fixture.ACTOR,self.catalog.policies)
        self.assertIn(20201496,compose_profile(c.base,loaded.state)['skills'])
        disk=c.mall.store.path.read_bytes();c.handler.handle_request(0x3e80,fixture.use())
        self.assertEqual(c.mall.store.path.read_bytes(),disk)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use(flow=2))),0)
        self.assertEqual(c.mall.store.path.read_bytes(),disk)

    def test_older_session_cannot_overwrite_a_newer_purchase(self):
        c=self.case();store=c.mall.store
        latest=PurchaseStore(store.path,fixture.ACTOR,self.catalog.policies)
        latest.purchase(Offer('new.order',1000929,1,'points',1,1),1,'new-order')
        saved=latest.path.read_bytes();before=copy.deepcopy(store.state)
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(store.state,before)
        self.assertFalse(c.calls)
        self.assertEqual(PurchaseStore(store.path,fixture.ACTOR,self.catalog.policies).state,latest.state)

    def test_gender_and_level_and_batch_gates_preserve_item(self):
        male_book=next(r['id']for r in material()['books'].values()if r['sex']==[1])
        c=self.case(male_book,gender=1);disk=c.mall.store.path.read_bytes()
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        self.assertEqual(c.mall.store.path.read_bytes(),disk)
        c=self.case();disk=c.mall.store.path.read_bytes()
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use(batch=2))),0)
        self.assertEqual(c.mall.store.path.read_bytes(),disk)
        c.handler.role['level']=0
        self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        self.assertEqual(c.mall.store.path.read_bytes(),disk)

    def test_failed_write_and_profile_never_consume_or_publish(self):
        for target in('write','profile'):
            c=self.case();disk=c.mall.store.path.read_bytes();before=copy.deepcopy(c.current[0])
            with patch.object(c.mall.store if target=='write'else c.handler,
                    '_commit'if target=='write'else'prepare_profile',side_effect=OSError('failure')if target=='write'else ValueError('failure')):
                if target=='write':
                    with self.assertRaises(OSError):c.handler.handle_request(0x3e80,fixture.use())
                else:self.assertNotEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
            self.assertEqual(c.mall.store.path.read_bytes(),disk);self.assertEqual(c.current[0],before)

    def test_all_source_conditions_and_multi_skill_book(self):
        for row in material()['books'].values():condition_skills(row['condition'])
        c=self.case(2020034);result=c.handler.handle_request(0x3e80,fixture.use())
        self.assertEqual(self.error(result),0)
        self.assertTrue({20200842,20200841}<=set(c.current[0]['skills']))

    def test_old_career_book_and_literal_book_coexist_both_orders(self):
        for literal_first in(True,False):
            c=self.case()
            state=copy.deepcopy(c.mall.store.state);state.items.append(NormalItem(2490080,89,1,1,flags=1))
            c.mall.store._commit(state);c.mall._restore()
            for pos in((0,1)if literal_first else(1,0)):
                self.assertEqual(self.error(c.handler.handle_request(0x3e80,fixture.use(pos,flow=pos+1))),0)
            self.assertTrue({20201496,1200000,1109460}<=set(c.current[0]['skills']))
            loaded=PurchaseStore(c.mall.store.path,fixture.ACTOR,self.catalog.policies)
            self.assertTrue({20201496,1200000,1109460}<=set(compose_profile(c.base,loaded.state)['skills']))

    def test_original_paired_flight_switch_uses_the_buff_replacement(self):
        import audit_normal_skill_routes as audit
        from fashion_paired_flight import ENABLE, DISABLE, MODE
        from native_buff_protocol import build_buff_add, build_buff_remove
        audit.fixture.RuntimeTests.setUpClass()
        c=self.case(2460114,count=1)
        self.assertEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        entry=route.skills.entry_skills
        self.assertFalse(entry.handles(DISABLE))
        route.route(ENABLE,1);route.drain()
        self.assertTrue(entry.last_result.get('accepted'),route.events[-10:])
        active=entry.state['buffs'][str(entry.actor)][str(MODE)]
        self.assertIn(build_buff_add(entry.actor,MODE,entry.actor,active['serial'],0,run_forever=True),route.outputs)
        self.assertEqual(active['original_lifetime_literal'],-1)
        self.assertTrue(entry.handles(DISABLE))
        route.clock.advance(10)
        route.route(DISABLE,2);route.drain()
        self.assertTrue(entry.last_result.get('accepted'),route.events[-10:])
        self.assertIn(build_buff_remove(entry.actor,MODE,active['serial']),route.outputs)
        self.assertFalse(entry.handles(DISABLE))
        self.assertNotIn(DISABLE,{r['skill_id'] for r in c.current[0]['skill_entries']})

    def test_original_same_group_script_order_preserves_every_declared_permission(self):
        from native_skill_entries import entry_from_resource
        for name in('望繁花','凤偕','夜上海','鲛游','挽月','龙契'):
            tid=next(t for t,b in material()['books'].items()if b['name']==name)
            with self.subTest(book=name):
                c=self.case(tid,count=1);result=c.handler.handle_request(0x3e80,fixture.use())
                self.assertEqual(self.error(result),0)
                declared=material()['books'][tid]['learns']
                self.assertTrue(set(declared)<=set(c.current[0]['_literal_book_skills']))
                wanted={}
                for sid in declared:
                    entry=entry_from_resource(material()['rows'][sid]);wanted[entry.group_id]=sid
                wire=decode_learn_all(next(p for p in result if int.from_bytes(p[4:8],'big')==0x187))[1]
                actual={e.group_id:e.skill_id for e in wire}
                self.assertTrue(all(actual[group]==sid for group,sid in wanted.items()))
                loaded=PurchaseStore(c.mall.store.path,fixture.ACTOR,self.catalog.policies)
                self.assertTrue(set(declared)<=set(compose_profile(c.base,loaded.state)['_literal_book_skills']))

    def test_luoshen_real_skills_entry_and_native_phase(self):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        c=self.case();c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        self.assertTrue(route.skills.entry_skills.handles(20201496))
        route.route(20201496,7);route.drain()
        self.assertTrue(route.skills.entry_skills.last_result.get('accepted'),route.events[-12:])
        phases=[p for p in route.outputs if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertTrue(phases)
        self.assertTrue(any(int.from_bytes(p[12:16],'big')==20201496 for p in phases))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17d for p in route.outputs))

    def test_original_continuous_dance_buff_and_expiry(self):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if 20201462 in b['learns'])
        c=self.case(tid);self.assertEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        route.route(20201462,9);route.drain()
        e=route.skills.entry_skills
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        buff=e.state['buffs'][str(e.actor)]['401704']
        self.assertTrue(buff['native']);self.assertTrue(buff['extra_categories_captured'])
        self.assertEqual(buff['literal_book_source'],20201462)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 for p in route.outputs))
        route.clock.advance(63);expired=e.poll()
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in expired))
        self.assertNotIn('401704',e.state['buffs'].get(str(e.actor),{}))

    def test_liuli_shen_shows_original_buff_and_blocks_recast_until_expiry(self):
        import audit_normal_skill_routes as audit
        from fashion_liuli import CANCEL
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        audit.fixture.RuntimeTests.setUpClass()
        c=self.case(2020041,count=1)
        self.assertEqual(self.error(c.handler.handle_request(0x3e80,fixture.use())),0)
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        e=route.skills.entry_skills
        self.assertTrue(e.handles(20200957))
        sample=route.f.terrain.player_sample
        def battle_sample(*args):
            current=sample(*args)
            return dict(current,native_status=dict(current['native_status'],
                battle=dict(known=True,value=True,actor_state=1)))
        route.f.terrain.player_sample=battle_sample
        route.route(20200957,1);route.drain()
        self.assertEqual(e.last_result.get('reason'),'original_NeedsStatusFunc_blocked')
        route.f.terrain.player_sample=sample
        started=route.clock()
        route.route(20200957,2);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        active=e.state['buffs'][str(e.actor)]['401079']
        serial=active['serial']
        self.assertEqual(active['literal_book_source'],20200957)
        self.assertEqual(active['until'],started+300)
        self.assertIn(build_buff_add(e.actor,401079,e.actor,serial,300000),route.outputs)
        self.assertTrue(e.handles(CANCEL))
        route.clock.advance(21)
        route.route(20200957,3);route.drain()
        self.assertEqual(e.last_result.get('reason'),'original_cosmetic_SkillOutFunc_blocked')
        self.assertEqual(e.state['buffs'][str(e.actor)]['401079']['serial'],serial)
        route.clock.advance(280)
        expired=e.poll()
        self.assertIn(build_buff_remove(e.actor,401079,serial),expired)
        self.assertIn(build_skill_change(CANCEL,forget=True,source_type=1),expired)
        self.assertFalse(e.handles(CANCEL))
        route.route(20200957,4);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        self.assertNotEqual(e.state['buffs'][str(e.actor)]['401079']['serial'],serial)

    def test_liuli_shen_cancel_and_right_click_require_the_current_owned_pose(self):
        import audit_normal_skill_routes as audit
        from fashion_liuli import CANCEL, POSE, ROOT
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import BUFF_REMOVE_REQUEST, build_buff_remove
        from native_fashion_summons import FashionSummons

        audit.fixture.RuntimeTests.setUpClass()
        book = self.case(2020041, count=1)
        self.assertEqual(self.error(book.handler.handle_request(0x3e80, fixture.use())), 0)
        route = audit.RouteCase(book.current[0]);self.addCleanup(route.close)
        e = route.skills.entry_skills
        learn = build_skill_change(CANCEL, forget=False, source_type=1)
        forget = build_skill_change(CANCEL, forget=True, source_type=1)
        self.assertFalse(e.handles(CANCEL))
        with patch.object(route.store, '_commit', side_effect=OSError('cast write failed')):
            route.route(ROOT, 1);route.drain()
        self.assertFalse(e.handles(CANCEL))
        self.assertNotIn(learn, route.outputs)

        route.route(ROOT, 2);route.drain()
        self.assertIn(learn, route.outputs)
        self.assertTrue(e.handles(CANCEL))
        serial = e.state['buffs'][str(e.actor)][str(POSE)]['serial']
        route.c.role = dict(actor_id=e.actor)
        route.c.instance_id = e.scope[3]
        summons = FashionSummons(route.c, route.f.terrain, route.emit, clock=route.clock)

        def click(instance, *, actor=e.actor):
            opcode = BUFF_REMOVE_REQUEST
            packet = struct.pack('>IIQQIIIH', 38, opcode, opcode, actor, opcode, POSE, instance, 0)
            return summons.handle(opcode, packet)

        self.assertEqual(click(serial+1), [])
        self.assertEqual(click(serial, actor=e.actor+1), [])
        with patch.object(route.store, '_commit', side_effect=OSError('cancel write failed')):
            route.route(CANCEL, 3);route.drain()
        self.assertTrue(e.handles(CANCEL))
        self.assertEqual(e.state['buffs'][str(e.actor)][str(POSE)]['serial'], serial)
        self.assertNotIn(forget, route.outputs)
        route.route(CANCEL, 4);route.drain()
        self.assertIn(build_buff_remove(e.actor, POSE, serial), route.outputs)
        self.assertIn(forget, route.outputs)
        self.assertFalse(e.handles(CANCEL))

        route.route(ROOT, 5);route.drain()
        self.assertNotIn(str(POSE), e.state['buffs'].get(str(e.actor), {}))
        route.clock.advance(21)
        route.route(ROOT, 6);route.drain()
        new_serial = e.state['buffs'][str(e.actor)][str(POSE)]['serial']
        self.assertNotEqual(new_serial, serial)
        self.assertEqual(click(serial), [])
        self.assertEqual(click(new_serial), [build_buff_remove(e.actor, POSE, new_serial), forget])
        self.assertFalse(e.handles(CANCEL))
        self.assertEqual(click(new_serial), [])

    def test_original_dance_incoming_interrupt_removes_only_issued_instance(self):
        from literal_skill_books import before_add_buff
        from native_entry_skills import EntrySkills
        c=self.case();c.handler.handle_request(0x3e80,fixture.use())
        e=EntrySkills(fixture.ACTOR,c.current[0]);state=e.fresh_state((fixture.ACTOR,10001,'a'*32,0));packets=[]
        e.add_buff(state,e.actor,401704,62000,packets)
        state['buffs'][str(e.actor)]['401704']['literal_book_source']=20201462
        e.add_buff(state,e.actor,11007,1000,packets)
        before_add_buff(e,state,e.actor,1012,packets)
        self.assertNotIn('401704',state['buffs'][str(e.actor)])
        self.assertIn('11007',state['buffs'][str(e.actor)])
        self.assertEqual(int.from_bytes(packets[-1][4:8],'big'),0x162)

    def test_other_real_entry_interrupts_dance_only_after_accepted_transaction(self):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if 20201462 in b['learns'])
        c=self.case(tid);c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        route.route(20201462,9);route.drain();e=route.skills.entry_skills
        self.assertIn('401704',e.state['buffs'][str(e.actor)])
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        start=len(route.outputs);route.route(attack,10);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-12:])
        self.assertNotIn('401704',e.state['buffs'].get(str(e.actor),{}))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in route.outputs[start:]))

    def test_original_event_id_does_not_match_shared_group_alias(self):
        from native_common_skills import _event_predicate
        from native_entry_skills import EntrySkills
        c=self.case();c.handler.handle_request(0x3e80,fixture.use());e=EntrySkills(fixture.ACTOR,c.current[0])
        state=e.fresh_state((fixture.ACTOR,10001,'a'*32,0))
        event=material()['rows'][20201680]
        self.assertEqual(event['group_at8'],20201679)
        cell=lambda sid:dict(operation_name='IsEventSkillAttrib',arguments=[dict(value='ID'),dict(value=str(sid))])
        self.assertTrue(_event_predicate(e,[cell(20201680)],event,state,{}))
        self.assertFalse(_event_predicate(e,[cell(20201679)],event,state,{}))

    def test_original_pose_block_preserves_state_and_escape_removes_it(self):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if 20201714 in b['learns'])
        c=self.case(tid);c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        route.route(20201714,1);route.drain();e=route.skills.entry_skills
        self.assertTrue(e.last_result.get('accepted'))
        before=copy.deepcopy(e.state);powers=copy.deepcopy(route.effect.powers);start=len(route.outputs)
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.route(attack,2);route.drain()
        self.assertEqual(e.last_result.get('reason'),'original_cosmetic_SkillOutFunc_blocked')
        self.assertEqual(e.state,before);self.assertEqual(route.effect.powers,powers)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x15f,0x162)for p in route.outputs[start:]))
        route.route(1107001,3);route.drain()
        self.assertTrue(e.last_result.get('accepted'))
        self.assertNotIn('400492',e.state['buffs'].get(str(e.actor),{}))
        self.assertNotIn('401858',e.state['buffs'].get(str(e.actor),{}))

    def test_original_bind_parameter_and_interaction_expire_with_dance(self):
        import audit_normal_skill_routes as audit
        from literal_skill_books import in_status
        from native_buff_protocol import build_buff_add,build_buff_remove
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if 20200759 in b['learns'])
        c=self.case(tid);c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        route.route(20200759,1);route.drain();e=route.skills.entry_skills
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        buff=e.state['buffs'][str(e.actor)]['20716']
        self.assertIn(build_buff_add(e.actor,20716,e.actor,buff['serial'],54000,statuses=((12,1),(54,1))),route.outputs)
        self.assertTrue(in_status(e,e.state,'StatusBind'))
        self.assertTrue(in_status(e,e.state,'StatusInteraction'))
        route.clock.advance(55);packets=e.poll()
        self.assertIn(build_buff_remove(e.actor,20716,buff['serial']),packets)
        self.assertFalse(in_status(e,e.state,'StatusBind'));self.assertFalse(in_status(e,e.state,'StatusInteraction'))

    def test_zero_duration_toggle_keeps_pose_until_second_click_or_scene_clear(self):
        import audit_normal_skill_routes as audit
        from native_buff_protocol import build_buff_add,build_buff_remove
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if 20201924 in b['learns'])
        c=self.case(tid);c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(c.current[0]);self.addCleanup(route.close)
        route.route(20201924,1);route.drain();e=route.skills.entry_skills
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        buff=e.state['buffs'][str(e.actor)]['402416']
        self.assertEqual(buff['until'],float('inf'));self.assertEqual(buff['original_lifetime_literal'],0)
        self.assertIn(build_buff_add(e.actor,402416,e.actor,buff['serial'],0,run_forever=True),route.outputs)
        route.clock.advance(120);e.poll()
        self.assertIn('402416',e.state['buffs'][str(e.actor)])
        route.route(20201924,2);route.drain();self.assertTrue(e.last_result.get('accepted'))
        self.assertNotIn('402416',e.state['buffs'].get(str(e.actor),{}))
        self.assertIn(build_buff_remove(e.actor,402416,buff['serial']),route.outputs)
        route.clock.advance(120);route.route(20201924,3);route.drain()
        last=e.state['buffs'][str(e.actor)]['402416']
        self.assertIn(build_buff_remove(e.actor,402416,last['serial']),e.clear())
        self.assertIsNone(e.state)

    def temporary_case(self,*,gender=0,fashions=(4645,)):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        tid=next(t for t,b in material()['books'].items()if b['name']=='宜裳')
        c=self.case(tid,gender=gender);c.handler.handle_request(0x3e80,fixture.use())
        route=audit.RouteCase(dict(c.current[0],_literal_fashion_equipped=list(fashions)))
        self.addCleanup(route.close)
        return c,route

    def test_temporary_actions_require_pose_and_use_original_native_phase(self):
        from fashion_skill_protocol import build_skill_change
        c,route=self.temporary_case();e=route.skills.entry_skills
        saved=c.mall.store.path.read_bytes();learned=copy.deepcopy(route.profile['skill_entries'])
        self.assertFalse(e.handles(20200937));route.route(20200937,1);route.drain()
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in route.outputs))
        route.route(20200841,2);route.drain();self.assertTrue(e.handles(20200937))
        for sid in(20200937,20200939):self.assertIn(build_skill_change(sid,forget=False,source_type=1),route.outputs)
        route.route(20200937,3);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-10:])
        self.assertIn('401050',e.state['buffs'][str(e.actor)])
        phases=[v for k,v in route.events if k=='career_entry_phase_committed'and v['root']==20200937]
        self.assertEqual(len(phases),1);self.assertIsNone(phases[0]['reason'])
        self.assertFalse(any('exception'in k for k,v in route.events))
        # 两个子技能属于类别257，原姿态保留，允许再次点击还原。
        self.assertTrue(e.handles(20200937))
        for sid in(20200937,20200939):self.assertNotIn(build_skill_change(sid,forget=True,source_type=1),route.outputs)
        route.clock.advance(20);route.route(20200937,4);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-10:])
        self.assertNotIn('401050',e.state['buffs'][str(e.actor)])
        cleanup=e.clear()
        self.assertFalse(e.handles(20200937))
        for sid in(20200937,20200939):self.assertIn(build_skill_change(sid,forget=True,source_type=1),cleanup)
        route.clock.advance(20);start=len(route.outputs);route.route(20200937,5);route.drain()
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in route.outputs[start:]))
        self.assertEqual(c.mall.store.path.read_bytes(),saved)
        self.assertEqual(route.profile['skill_entries'],learned)

    def test_temporary_action_gender_and_equipped_fashion_gates(self):
        for gender,fashions,sid,allowed in((1,(4660,),20200939,True),(1,(4660,),20200937,False),(0,(),20200937,False)):
            with self.subTest(gender=gender,fashions=fashions,skill=sid):
                c,route=self.temporary_case(gender=gender,fashions=fashions);e=route.skills.entry_skills
                route.route(20200841,1);route.drain();before=copy.deepcopy(e.state)
                route.route(sid,2);route.drain()
                self.assertEqual(e.last_result.get('accepted'),allowed,route.events[-10:])
                if allowed:self.assertIn('401052',e.state['buffs'][str(e.actor)])
                else:self.assertEqual(e.state,before)

    def test_jincheng_worn_markers_grant_real_subskills_and_toggle_all_parts(self):
        from fashion_skill_protocol import build_skill_change
        c,route=self.temporary_case(gender=1,fashions=(4590,4591,4592,4593));e=route.skills.entry_skills
        saved=c.mall.store.path.read_bytes();learned=copy.deepcopy(route.profile['skill_entries'])
        self.assertFalse(e.handles(20200858))
        route.route(20200841,1);route.drain()
        for sid in(20200858,20200859,20200860):
            self.assertTrue(e.handles(sid));self.assertIn(build_skill_change(sid,forget=False,source_type=1),route.outputs)
        for bid in(400959,400960,400961,400962):
            self.assertTrue(e.state['buffs'][str(e.actor)][str(bid)]['native'])
        route.route(20200858,2);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-12:])
        for bid in(400950,400963,400964,400965):self.assertIn(str(bid),e.state['buffs'][str(e.actor)])
        self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==20200858 and v['reason']is None for k,v in route.events))
        route.clock.advance(20);route.route(20200858,3);route.drain()
        self.assertTrue(e.last_result.get('accepted'),route.events[-12:])
        for bid in(400950,400963,400964,400965):self.assertNotIn(str(bid),e.state['buffs'][str(e.actor)])
        self.assertEqual(c.mall.store.path.read_bytes(),saved);self.assertEqual(route.profile['skill_entries'],learned)

    def test_jincheng_partial_wear_subskills_and_removal(self):
        from fashion_skill_protocol import build_skill_change
        for fashions,expected in(((4591,),{20200858,20200860}),((4590,),{20200858,20200859}),((4592,4593),set())):
            with self.subTest(fashions=fashions):
                c,route=self.temporary_case(gender=1,fashions=fashions);e=route.skills.entry_skills
                route.route(20200841,1);route.drain()
                self.assertEqual({s for s in(20200858,20200859,20200860)if e.handles(s)},expected)
                if 20200860 in expected:
                    route.route(20200860,2);route.drain();self.assertTrue(e.last_result.get('accepted'),route.events[-12:])
                    self.assertIn('400963',e.state['buffs'][str(e.actor)])
                profile=dict(route.profile,_literal_fashion_equipped=[]);route.skills.update_profile(profile)
                packets=e.poll()
                for bid in(400959,400960,400961,400962,400963):self.assertNotIn(str(bid),e.state['buffs'].get(str(e.actor),{}))
                for sid in expected:
                    self.assertFalse(e.handles(sid));self.assertIn(build_skill_change(sid,forget=True,source_type=1),packets)

    def test_jincheng_failed_store_never_publishes_wear_grants(self):
        c,route=self.temporary_case(gender=1,fashions=(4590,4591));e=route.skills.entry_skills
        before=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('unavailable')):
            route.route(20200841,1);route.drain()
        self.assertFalse(e.handles(20200858));self.assertEqual(route.store.path.read_bytes(),before)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x161,0x10cf)for p in route.outputs))

    def test_jincheng_removing_a_single_part_retires_only_its_appearance(self):
        import test_fashion_spatial_cast as session_fixture
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_remove
        session=session_fixture.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(20200841,gender=1)
        c,e,store=session.c,session.e,session.store
        draft=copy.deepcopy(store.state)
        draft.fashion_owned.update(dict.fromkeys((4590,4591,4592,4593),0))
        store._commit(draft)
        session.mall._restore()

        def wardrobe(body,flow):
            packet=struct.pack('>IIIIQI',28+len(body),0x48a,0,flow,e.actor,0x48a)+body
            return c.handle_request(0x48a,packet)

        parts={0:4590,2:4591,3:4592,6:4593}
        for index, omitted in ((1,set()),(2,{4592}),(3,{4590,4592})):
            ids=[parts.get(slot,0) for slot in range(35)]
            wire=build_set_wire([0 if part in omitted else part for part in ids])
            replies=wardrobe(bytes((2,index))+wire+bytes(4),index)
            self.assertIn(0,[struct.unpack_from('>i',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0x48b])
        wardrobe(b'\3\1'+bytes(4),4)
        for spell,flow in ((20200841,5),(20200858,6)):
            session.sample()
            c.handle_request(0x172,session_fixture.request(spell,flow,actor=e.actor))
            c.poll_replies()
            self.assertTrue(e.last_result['accepted'],e.last_result)
        before=copy.deepcopy(e.state['buffs'][str(e.actor)])
        packets=wardrobe(b'\3\2'+bytes(4),7)+c.poll_replies()
        self.assertEqual(store.state.fashion_active,2)
        active=e.state['buffs'][str(e.actor)]
        self.assertNotIn('400964',active)
        self.assertIn(build_buff_remove(e.actor,400964,before['400964']['serial']),packets)
        self.assertEqual(active['400965'],before['400965'])
        self.assertTrue(e.handles(20200858))
        packets=wardrobe(b'\3\3'+bytes(4),8)+c.poll_replies()
        self.assertEqual(store.state.fashion_active,3)
        active=e.state['buffs'][str(e.actor)]
        self.assertNotIn('400950',active)
        self.assertEqual(active['400963'],before['400963'])
        self.assertEqual(active['400965'],before['400965'])
        self.assertTrue(e.handles(20200858))
        self.assertFalse(e.handles(20200859))
        self.assertIn(build_skill_change(20200859,forget=True,source_type=1),packets)
        self.assertNotIn(build_skill_change(20200858,forget=True,source_type=1),packets)

    def test_jincheng_unequip_cancels_pending_subskill(self):
        c,route=self.temporary_case(gender=1,fashions=(4591,));e=route.skills.entry_skills
        route.route(20200841,1);route.drain()
        route.route(20200860,2);self.assertIsNotNone(e.pending)
        route.skills.update_profile(dict(route.profile,_literal_fashion_equipped=[]))
        self.assertIsNone(e.pending);self.assertFalse(e.handles(20200860))
        route.drain();self.assertNotIn('400963',e.state['buffs'].get(str(e.actor),{}))

    def test_yipo_wardrobe_toggle_and_restore_for_each_original_action(self):
        import test_fashion_spatial_cast as session_fixture
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_wear_skills import YIPO_ACTIONS, YIPO_PANEL, YIPO_ROOT
        from native_buff_protocol import build_buff_remove

        session = session_fixture.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(YIPO_ROOT)
        c, e, store = session.c, session.e, session.store
        draft = copy.deepcopy(store.state)
        draft.fashion_owned.update(dict.fromkeys((3643, 3644, 3645, 3646), 0))
        ids = [0] * 35
        for slot, fashion in ((0, 3643), (2, 3644), (3, 3645), (6, 3646)):
            ids[slot] = fashion
        wire = build_set_wire(ids).hex()
        ids[6] = 0
        draft.fashion_sets.update({1: wire, 2: wire, 3: build_set_wire(ids).hex()})
        store._commit(draft)
        session.mall._restore()
        flow = 100
        actor = str(e.actor)

        def equip(index):
            nonlocal flow
            flow += 1
            body = bytes((3, index)) + bytes(4)
            packet = struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, flow, e.actor, 0x48a) + body
            result = c.handle_request(0x48a, packet) + c.poll_replies()
            self.assertEqual(store.state.fashion_active, index)
            return result

        def cast(spell, *, battle=False, advance=11):
            nonlocal flow
            flow += 1
            session.now += advance
            session.sample(battle=battle)
            result = c.handle_request(0x172, session_fixture.request(spell, flow, actor=e.actor))
            session.now += .71
            session.sample(battle=battle)
            return result + c.poll_replies()

        def effects():
            return e.state['buffs'][actor]

        cast(YIPO_ROOT)
        self.assertFalse(e.last_result['accepted'])
        equip(1)
        cast(YIPO_ROOT, battle=True)
        self.assertFalse(e.last_result['accepted'])
        authority = e.authority

        def reject_commit(action, proposal):
            if action == 'commit':
                raise OSError('outfit transaction rejected')
            return authority(action, proposal)

        with patch.object(e, 'authority', side_effect=reject_commit):
            rejected = cast(YIPO_ROOT)
        self.assertFalse(e.last_result['accepted'])
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in rejected])
        self.assertFalse(any(e.handles(skill) for skill in YIPO_ACTIONS))

        opened = cast(YIPO_ROOT)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue({str(b) for b in (*range(400967, 400971), YIPO_PANEL)} <= set(effects()))
        for skill in YIPO_ACTIONS:
            self.assertIn(build_skill_change(skill, forget=False, source_type=1), opened)
        for spell, appearance in zip(range(20200868, 20200872), range(400971, 400975), strict=True):
            cast(spell)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            effect = effects()[str(appearance)]
            self.assertIn(build_buff_remove(e.actor, appearance, effect['serial']), cast(spell))
            self.assertNotIn(str(appearance), effects())
        transformed = cast(20200867)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue({str(b) for b in range(400971, 400975)} <= set(effects()))
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x15f for p in transformed))
        cast(20200867)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse({str(b) for b in range(400971, 400975)} & set(effects()))
        cast(20200867)
        own = copy.deepcopy(effects())
        closed = equip(2)
        for appearance in (*range(400971, 400975), YIPO_PANEL):
            self.assertIn(build_buff_remove(e.actor, appearance, own[str(appearance)]['serial']), closed)
        for skill in YIPO_ACTIONS:
            self.assertFalse(e.handles(skill))
            self.assertIn(build_skill_change(skill, forget=True, source_type=1), closed)

        equip(3)
        cast(YIPO_ROOT)
        cast(20200871)
        self.assertFalse(e.last_result['accepted'])
        cast(20200867)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue({str(b) for b in range(400971, 400974)} <= set(effects()))
        self.assertNotIn('400974', effects())
        cast(YIPO_ROOT)
        self.assertNotIn(str(YIPO_PANEL), effects())
        self.assertFalse(any(e.handles(skill) for skill in YIPO_ACTIONS))

    def test_yishang_removes_changed_appearance_on_wardrobe_change_and_expiry(self):
        import test_fashion_spatial_cast as session_fixture
        from fashion_protocol import build_set_wire
        from native_buff_protocol import build_buff_remove

        session = session_fixture.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(20200841)
        c, e, store = session.c, session.e, session.store
        now = int(store.wall_clock())
        deadline = now + 300
        store.wall_clock = lambda: now
        draft = copy.deepcopy(store.state)
        draft.fashion_owned[4645] = deadline
        ids = [0] * 35
        ids[2] = 4645
        draft.fashion_sets.update({1: build_set_wire(ids).hex(), 2: build_set_wire().hex()})
        store._commit(draft)
        session.mall._restore()

        def equip(index, flow):
            body = bytes((3, index)) + bytes(4)
            packet = struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, flow, e.actor, 0x48a) + body
            return c.handle_request(0x48a, packet) + c.poll_replies()

        def cast(spell, flow):
            session.sample()
            c.handle_request(0x172, session_fixture.request(spell, flow, actor=e.actor))
            c.poll_replies()

        equip(1, 1)
        cast(20200841, 2)
        cast(20200937, 3)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        original = e.state['buffs'][str(e.actor)]['401050']['serial']
        packets = equip(2, 4)
        self.assertEqual(store.state.fashion_active, 2)
        self.assertIn(build_buff_remove(e.actor, 401050, original), packets)
        self.assertNotIn('401050', e.state['buffs'][str(e.actor)])

        session.now += 20
        equip(1, 5)
        cast(20200937, 6)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        reapplied = e.state['buffs'][str(e.actor)]['401050']['serial']
        self.assertNotEqual(original, reapplied)
        now = deadline
        packets = c.poll_replies()
        self.assertIn(build_buff_remove(e.actor, 401050, reapplied), packets)
        self.assertNotIn('401050', e.state['buffs'][str(e.actor)])
        self.assertNotIn(4645, c.profile['_literal_fashion_equipped'])
        self.assertEqual(store.state.fashion_sets[1], draft.fashion_sets[1])
        self.assertNotIn(build_buff_remove(e.actor, 401050, reapplied), c.poll_replies())
        session.now += 20
        cast(20200937, 7)
        self.assertFalse(e.last_result['accepted'])

    def test_temporary_cancel_expiry_scene_cleanup_and_failed_store(self):
        from fashion_skill_protocol import build_skill_change
        for mode in('cancel','expiry','clear','failed_store'):
            with self.subTest(mode=mode):
                c,route=self.temporary_case();e=route.skills.entry_skills
                if mode=='failed_store':
                    before=route.store.path.read_bytes()
                    with patch.object(route.store,'_commit',side_effect=OSError('unavailable')):
                        route.route(20200841,1);route.drain()
                    self.assertFalse(e.handles(20200937));self.assertEqual(route.store.path.read_bytes(),before)
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x10cf for p in route.outputs));continue
                route.route(20200841,1);route.drain();route.outputs.clear()
                if mode=='cancel':
                    route.clock.advance(20);route.route(20200841,2);route.drain();packets=route.outputs
                elif mode=='expiry':
                    e.state['buffs'][str(e.actor)]['400966']['until']=route.clock()+1
                    route.clock.advance(2);packets=e.poll()
                else:packets=e.clear()
                self.assertFalse(e.handles(20200937))
                for sid in(20200937,20200939):self.assertIn(build_skill_change(sid,forget=True,source_type=1),packets)

    def test_temporary_forget_restores_existing_permanent_native_entry(self):
        from fashion_temporary_skills import changes
        from native_skill_entries import entry_from_resource
        c,route=self.temporary_case();e=route.skills.entry_skills
        route.route(20200841,1);route.drain();before=copy.deepcopy(e.state)
        permanent=entry_from_resource(material()['rows'][20200937])
        e.profile=copy.deepcopy(e.profile)
        e.profile['skill_entries'].append(dict(group_id=permanent.group_id,level=permanent.level,skill_id=permanent.skill_id))
        e.profile['skills'].append(permanent.skill_id)
        packets=changes(e,before,None)
        restored=decode_learn_all(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x187))[1]
        self.assertEqual([r.skill_id for r in restored],[20200937])
        self.assertEqual(restored[0].group_id,permanent.group_id)
        self.assertEqual(restored[0].level,permanent.level)

    def test_temporary_actions_in_public_world_and_fresh_scene_permission(self):
        import test_entry_world as public
        from fashion_skill_protocol import build_skill_change
        tid=next(t for t,b in material()['books'].items()if b['name']=='宜裳')
        c=self.case(tid,gender=0);c.handler.handle_request(0x3e80,fixture.use())
        public.WorldEntryTests.setUpClass()
        world=public.WorldEntryTests('test_real_normal_entry_has_one_child_hit_and_no_parent_aggregate')
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='b'*32;world.f.spawn()
        world.c.profile=dict(c.current[0],_literal_fashion_equipped=[4645])
        world.skills.update_profile(world.c.profile)
        e=world.skills.entry_skills;packets=[]
        sample=world.f.terrain.player_sample
        def nonbattle_sample(*args):
            current=sample(*args)
            return dict(current,native_status=dict(current.get('native_status',{}),
                battle=dict(known=True,value=False,actor_state=0)))
        world.f.terrain.player_sample=nonbattle_sample
        def cast(sid,flow):
            raw=public.fixture.request(sid,flow,0);pre=world.w.preflight(0x172,raw)
            packets.extend(pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[]))
            packets.extend(world.drain(2))
        cast(20200841,1);self.assertTrue(e.last_result.get('accepted'),world.events[-10:])
        self.assertTrue(e.handles(20200937));cast(20200937,2)
        self.assertTrue(e.last_result.get('accepted'),world.events[-10:])
        self.assertIn('401050',e.state['buffs'][str(e.actor)])
        self.assertTrue(any(k=='career_world_entry_phase_committed'and v['root']==20200937 and v['reason']is None
            for k,v in world.events),world.events[-10:])
        self.assertNotIn(build_skill_change(20200937,forget=True,source_type=1),packets)
        self.assertTrue(e.handles(20200937))
        world.f.clock.now+=20;cast(20200937,3)
        self.assertTrue(e.last_result['accepted'],world.events[-10:])
        self.assertNotIn('401050',e.state['buffs'][str(e.actor)])
        world.c.npcs.scene='c'*32;world.f.spawn()
        world.f.clock.now+=20;start=len(packets);cast(20200937,4)
        self.assertFalse(e.last_result.get('accepted'))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in packets[start:]))

    def test_five_original_instruments_change_menu_play_and_return(self):
        import audit_normal_skill_routes as audit
        from fashion_temporary_skills import grants
        from fashion_skill_protocol import build_skill_change
        audit.fixture.RuntimeTests.setUpClass()
        for root,menu,note,back in((20201044,20201045,20201049,20201058),
                (20201059,20201060,20201064,20201073),(20201074,20201075,20201079,20201088),
                (20201089,20201090,20201094,20201103),(20201104,20201105,20201109,20201118)):
            with self.subTest(instrument=root):
                tid=next(t for t,b in material()['books'].items()if root in b['learns'])
                c=self.case(tid);c.handler.handle_request(0x3e80,fixture.use())
                route=audit.RouteCase(c.current[0]);self.addCleanup(route.close);e=route.skills.entry_skills
                route.route(root,1);route.drain();initial=set(grants(e,e.state))
                self.assertIn(menu,initial);self.assertNotIn(note,initial)
                self.assertEqual(len(initial),4)
                route.route(menu,2);route.drain();self.assertTrue(e.last_result.get('accepted'))
                playing=set(grants(e,e.state));self.assertIn(note,playing);self.assertIn(back,playing)
                self.assertNotIn(menu,playing)
                self.assertIn(build_skill_change(menu,forget=True,source_type=1),route.outputs)
                self.assertIn(build_skill_change(note,forget=False,source_type=1),route.outputs)
                route.route(note,3);route.drain();self.assertTrue(e.last_result.get('accepted'))
                expected={int(o['arguments'][2]['value'])for f in material()['rows'][note]['functions']['LogicFunc']['frames']
                    for o in f['operations']if o['operation_name']=='AddBuff'}
                self.assertTrue(expected<={r['id']for r in e.state['buffs'][str(e.actor)].values()})
                self.assertEqual(set(grants(e,e.state)),playing)
                route.route(back,4);route.drain();self.assertEqual(set(grants(e,e.state)),initial)
                self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==back and v['reason']is None for k,v in route.events))
                self.assertFalse(any('exception'in k for k,v in route.events),route.events[-10:])
                before=c.mall.store.state.skill_books
                self.assertEqual(before,{'literal':{'items':[tid],'receipts':before['literal']['receipts']}})
                attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
                route.route(attack,5);route.drain();self.assertFalse(grants(e,e.state))
                self.assertTrue(e.last_result.get('accepted'))


if __name__=='__main__':unittest.main()
