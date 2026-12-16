"""原动作书经真实Entry/场景速度包与临时Store的速度生命周期。"""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
import test_literal_skill_books as literal_tests
import test_skill_books as books
import audit_normal_skill_routes as audit
from native_roles import Roles
from literal_skill_books import buff_material,material
from native_items import NormalItem
from native_career_speed_owner import decode,KEY


class FashionSpeedTests(unittest.TestCase):
    case=literal_tests.LiteralBookTests.case
    error=literal_tests.LiteralBookTests.error

    @classmethod
    def setUpClass(cls):
        literal_tests.LiteralBookTests.setUpClass();audit.fixture.RuntimeTests.setUpClass()
        cls.catalog=literal_tests.LiteralBookTests.catalog;cls.profiles=literal_tests.LiteralBookTests.profiles

    def start(self,tid=2020049,gender=1,*,hold=False,fashions=()):
        c=self.case(tid,gender=gender,count=1);result=c.handler.handle_request(0x3e80,books.use())
        self.assertEqual(self.error(result),0)
        if hold:
            state=copy.deepcopy(c.mall.store.state);state.items.append(NormalItem(2460109,89,1,0,flags=1))
            c.mall.store._commit(state);c.mall._restore()
            self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use(flow=2))),0)
        route=audit.RouteCase(dict(c.current[0],_description_semantics_enabled=True,_literal_fashion_equipped=list(fashions)))
        self.addCleanup(route.close);e=route.skills.entry_skills
        route.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        route.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(route.f.tmp.name)/'roles.json',route.emit,
            lambda *a:None,lambda *a:True,lambda *a:[])
        base=next(p for p in route.c.roles.scene_packets if len(p)==32 and p[4:8]==b'\0\0\x0d\xa3'and p[22]==11)
        return route,e,decode(base)

    def speeds(self,packets):
        return [decode(p)for p in packets if len(p)==32 and p[4:8]==b'\0\0\x0d\xa3'and p[22]==11]

    def requires_hold(self,skill):
        return any(o['operation_name']=='IsHaveBuff'and [a['value']for a in o['arguments']][1:3]==['ID','400731']
            for frame in material()['rows'][skill]['functions']['NeedsStatusFunc']['frames']for o in frame['conditions'])

    def test_yiqi_fafa_pose_grants_its_exit_and_restores_speed(self):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_remove
        from skill_protocol import SkillEntry,build_learn_all

        route,e,base=self.start(2020305)
        root,pose,leave=20201655,402043,20201656
        self.assertTrue(e.handles(leave))
        route.route(leave,1)
        self.assertFalse(e.last_result['accepted'])
        route.route(root,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        row=e.state['buffs'][str(e.actor)][str(pose)]
        self.assertEqual((row['source'],row['literal_book_anchor']),(e.actor,root))
        speed=self.speeds(route.outputs)[-1]
        self.assertEqual((speed['walk'],speed['back']),(max(0,base['walk']-395),max(0,base['back']-395)))
        self.assertTrue(e.handles(leave))
        self.assertIn(build_skill_change(leave,forget=False,source_type=1),route.outputs)

        route.outputs.clear();route.route(leave,3);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        speed=self.speeds(route.outputs)[-1]
        self.assertEqual((speed['walk'],speed['back']),(base['walk'],base['back']))
        self.assertIn(build_buff_remove(e.actor,pose,row['serial']),route.outputs)
        self.assertIn(build_skill_change(leave,forget=True,source_type=1),route.outputs)
        saved=next(SkillEntry(**row) for row in route.profile['skill_entries'] if row['skill_id']==leave)
        self.assertIn(build_learn_all(e.actor,[saved]),route.outputs)

    def test_fish_original_properties_and_scene_clear_restore_exact_baseline(self):
        route,e,base=self.start()
        route.route(20201198,1);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-10:])
        speeds=self.speeds(route.outputs);self.assertTrue(speeds,route.events[-10:])
        original=[(op['operation_name'],[a['value']for a in op['arguments']])
            for frame in buff_material()[401273]['functions']['PersistFunc']['frames']for op in frame['operations']]
        delta={a[0]:int(a[2])for name,a in original if name=='ModifyProperty'}
        self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),
            (max(0,base['walk']+delta.get('SpeedWalk',0)),max(0,base['back']+delta.get('SpeedBack',0))))
        cleared=self.speeds(e.clear());self.assertTrue(cleared)
        self.assertEqual((cleared[-1]['walk'],cleared[-1]['back']),(base['walk'],base['back']))
        self.assertNotIn('_literal_book_skills',json.loads(route.store.path.read_bytes()))

    def test_expiry_restores_once_on_original_poll(self):
        route,e,base=self.start();route.route(20201198,1);route.drain()
        e.state['buffs'][str(e.actor)]['401273']['until']=e.clock()+1
        route.clock.advance(1.1);packets=route.r.accepted(route.skills.poll_replies())
        speeds=self.speeds(packets);self.assertTrue(speeds,route.events[-10:])
        self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))
        route.clock.advance(.2);again=route.r.accepted(route.skills.poll_replies())
        self.assertEqual(self.speeds(again),[])

    def test_failed_store_never_installs_buff_or_speed(self):
        route,e,base=self.start();before=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('unavailable')):
            route.route(20201198,1)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(route.store.path.read_bytes(),before)
        self.assertFalse(self.speeds(route.outputs));self.assertIsNone(e.state)

    def test_disabled_role_speed_owner_rejects_without_partial_pose(self):
        route,e,base=self.start();route.profile['_description_semantics_enabled']=False
        before=route.store.path.read_bytes();route.route(20201198,1)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state)
        self.assertEqual(route.store.path.read_bytes(),before);self.assertFalse(self.speeds(route.outputs))

    def test_yibu_event_target_is_current_self_for_all_original_genders(self):
        for gender,buff in((0,400680),(1,400682),(2,400683)):
            with self.subTest(gender=gender):
                route,e,base=self.start(20182855,gender=gender)
                route.route(20182855,1);route.drain()
                self.assertTrue(e.last_result['accepted'],route.events[-12:])
                self.assertIn(str(buff),e.state['buffs'][str(e.actor)])
                self.assertTrue(self.speeds(route.outputs))

    def test_original_sm_self_relation_filter_does_not_require_an_external_actor(self):
        ids=(20201346,20201321,20201802,20201323,20182894,20164142,20201327,20201332,20201334)
        data=material()
        for sid in ids:
            book=next(t for t,b in data['books'].items()if sid in b['learns'])
            with self.subTest(skill=sid):
                fashions=[int(op['arguments'][0]['value'])for frame in data['rows'][sid]['functions']['PreCastFunc']['frames']
                    for op in frame['conditions']if op['operation_name']=='IsFashionEquip']
                hold=self.requires_hold(sid);route,e,base=self.start(book,hold=hold,fashions=fashions)
                self.assertEqual(data['rows'][sid]['selection']['method'],5)
                self.assertIn(data['rows'][sid]['selection']['identity'],(3,8))
                if hold:
                    route.route(20182894,1);route.drain();self.assertTrue(e.last_result['accepted'])
                route.route(sid,2 if hold else 1);route.drain()
                self.assertTrue(e.last_result['accepted'],route.events[-12:])
                self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==sid and v['reason']is None for k,v in route.events))

    def test_hold_and_matching_garment_gates_remain_required(self):
        route,e,base=self.start(2020064);route.route(20201246,1)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'original_NeedsStatusFunc_blocked')
        self.assertIsNone(e.state)
        book=next(t for t,b in material()['books'].items()if 20201323 in b['learns'])
        route,e,base=self.start(book,hold=True);route.route(20182894,1);route.drain()
        before=copy.deepcopy(e.state);route.outputs.clear();route.route(20201323,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'original_cosmetic_PreCastFunc_blocked')
        self.assertEqual(e.state,before);self.assertFalse(self.speeds(route.outputs))

    def test_original_hold_panel_opens_equipped_props_and_releases_them(self):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_remove

        cases = ((0, 5004, 20200958, 401066, 20182906),
                 (1, 5004, 20200958, 401068, 20182906),
                 (2, 5004, 20200958, 401068, 20182906),
                 (1, 5678, 20201560, 401887, 20201561))
        for gender, garment, action, pose, release in cases:
            with self.subTest(gender=gender, action=action):
                route, entry, base = self.start(2460109, gender=gender)
                self.assertFalse(entry.handles(action))
                route.route(20182894, 1)
                route.drain()
                self.assertFalse(entry.handles(action))
                self.assertNotIn(action, entry.profile['_literal_book_skills'])
                entry.profile['_literal_fashion_equipped'] = [garment]
                self.assertTrue(entry.handles(action))
                route.outputs.clear()
                route.route(action, 2)
                route.drain()
                self.assertTrue(entry.last_result['accepted'], route.events[-10:])
                row = entry.state['buffs'][str(entry.actor)][str(pose)]
                self.assertEqual((row['literal_book_source'], row['literal_book_anchor']), (action, 20182894))
                self.assertIn(bytes.fromhex(row['literal_native_add']), route.outputs)
                self.assertFalse(entry.handles(action))
                self.assertIn(release, entry.entries)
                if release != 20182906:
                    self.assertIn(build_skill_change(release, forget=False, source_type=1), route.outputs)
                route.outputs.clear()
                route.clock.advance(3)
                route.route(release, 3)
                route.drain()
                self.assertTrue(entry.last_result['accepted'], route.events[-10:])
                self.assertIn(build_buff_remove(entry.actor, pose, row['serial']), route.outputs)
                speed = self.speeds(route.outputs)[-1]
                self.assertEqual((speed['walk'], speed['back']), (base['walk'], base['back']))

    def test_wardrobe_commit_clears_held_prop_only_after_saving(self):
        from types import SimpleNamespace
        from fashion_protocol import build_set_wire
        from native_buff_protocol import build_buff_remove
        from native_fashion import Fashion
        from native_fashion_mount import prepare
        from role_fashion_projection import _catalog

        for garment, action, pose, speed_changed in ((5004, 20200958, 401068, True),
                                                     (4526, 20200796, 400871, False)):
            with self.subTest(garment=garment):
                route, entry, base = self.start(2460109, fashions=(garment,))
                mall = route.r.mall
                mall.items = SimpleNamespace(bag=SimpleNamespace(items={}, effect_handler=route.effect), equipment=[])
                fashion = Fashion(mall, dict(actor_id=entry.actor), route.emit,
                                  prepare_effects=lambda draft: prepare(route.c, draft))
                ids = [0] * 35
                ids[_catalog()['fashions'][str(garment)]['allowed_set_slots'][0]] = garment
                fashion.commit(owned={garment: 0}, sets={1: build_set_wire(ids).hex()}, active=1)
                route.route(20182894, 1)
                route.drain()
                route.route(action, 2)
                route.drain()
                before = copy.deepcopy(entry.state)
                row = before['buffs'][str(entry.actor)][str(pose)]
                disk = route.store.path.read_bytes()
                with patch.object(route.store, '_commit', side_effect=OSError('outfit save failed')):
                    with self.assertRaisesRegex(OSError, 'outfit save failed'):
                        fashion.commit(active=0)
                self.assertEqual(entry.state, before)
                self.assertEqual(route.store.path.read_bytes(), disk)
                packets = fashion.commit(active=0)
                self.assertIn(build_buff_remove(entry.actor, pose, row['serial']), packets)
                self.assertNotIn(str(pose), entry.state['buffs'][str(entry.actor)])
                if speed_changed:
                    self.assertEqual(self.speeds(packets)[-1]['walk'], base['walk'])
                else:
                    self.assertFalse(self.speeds(packets))

    def test_summer_balloon_books_use_original_hold_and_balloon_transitions(self):
        from itertools import product

        cases = ((2020065, 20201247, 401339, 401329),
                 (2020066, 20201248, 401340, 401330),
                 (2020067, 20201249, 401341, 401331),
                 (2020068, 20201250, 401342, 401332),
                 (2020072, 20201255, 401344, 401360))
        for gender, (book, spell, held, alternate) in product(range(3), cases):
            with self.subTest(book=book, gender=gender):
                route, entry, _ = self.start(book, gender=gender, hold=True)

                def cast(sid, flow):
                    route.route(sid, flow)
                    route.drain()
                    self.assertTrue(entry.last_result.get('accepted'), route.events[-8:])
                    self.assertEqual(entry.last_result['flow'], flow)
                    return entry.state['buffs'][str(entry.actor)]

                route.route(spell, 1)
                self.assertEqual(entry.last_result['reason'], 'original_NeedsStatusFunc_blocked')
                self.assertIn('400731', cast(20182894, 2))
                route.clock.advance(1.01)
                self.assertTrue({str(held), '401437'} <= set(cast(spell, 3)))
                route.clock.advance(1.01)
                active = cast(20201254, 4)
                self.assertIn(str(alternate), active)
                self.assertNotIn(str(held), active)
                route.clock.advance(5.01)
                active = cast(20201254, 5)
                self.assertIn(str(held), active)
                self.assertNotIn(str(alternate), active)

    def test_summer_bonus_book_uses_original_held_and_floating_buffs(self):
        from native_buff_protocol import build_buff_remove

        release=20201260
        for book,root,kind,leave_from in ((2020069,20201251,401333,401365),(2020070,20201252,401334,401351)):
            with self.subTest(book=book):
                route,entry,base=self.start(book,hold=True)
                self.assertTrue(entry.handles(release))
                route.route(release,1)
                self.assertEqual(entry.last_result['reason'],'original_NeedsStatusFunc_blocked')
                cases=[(20182894,{400731}),(root,{kind,401351,401437}),
                       (20201265,{kind,401352}),(20201259,{kind,401364}),(20201264,{kind,401365})]
                if leave_from==401351:cases.append((20201265,{kind,401351}))
                for flow,(spell,expected) in enumerate(cases,2):
                    route.route(spell,flow);route.drain()
                    self.assertTrue(entry.last_result['accepted'],route.events[-8:])
                    self.assertEqual(entry.last_result['flow'],flow)
                    current=entry.state['buffs'][str(entry.actor)]
                    self.assertTrue(expected<=set(map(int,current)),(spell,list(current)))
                    route.clock.advance(10.01)
                removals={build_buff_remove(entry.actor,row['id'],row['serial'])for row in current.values()}
                route.outputs.clear()
                route.route(release,len(cases)+2);route.drain()
                self.assertTrue(entry.last_result['accepted'],route.events[-8:])
                self.assertFalse(entry.state['buffs'].get(str(entry.actor)))
                self.assertLessEqual(removals,set(route.outputs))
                speed=self.speeds(route.outputs)[-1]
                self.assertEqual((speed['walk'],speed['back']),(base['walk'],base['back']))

    def test_sheep_balloon_box_learns_switches_and_releases_all_five(self):
        from native_buff_protocol import build_buff_remove
        from native_gifts import Gifts
        from native_growth_profile import compose_profile
        from native_purchase_store import PurchaseStore
        from test_native_mall import request as buy
        from test_nonrepeat_fashion_gift import buy_code

        c = self.case(2460109, count=1)
        mall = c.mall
        order = buy([(9946, 3, 17400, 0), (9947, 2, 19600, 1)], actor=books.ACTOR)
        window = self.catalog.sale_windows[9946]
        mall.store.wall_clock = lambda: window['closes_at'] + 1
        saved = mall.store.path.read_bytes()
        self.assertNotEqual(buy_code(mall.handle_request(0x3a6b, order)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        mall.store.wall_clock = lambda: window['opens_at'] + 1
        wallets = mall.store.state.wallets.copy()
        self.assertEqual(buy_code(mall.handle_request(0x3a6b, order)), 0)
        self.assertEqual(mall.store.state.wallets['points'], wallets['points'] - 17400)
        self.assertEqual(mall.store.state.wallets['bound_points'], wallets['bound_points'] - 19600)

        gifts = Gifts(mall, c.handler.role, 'book-test', lambda *a, **kw: None, randbelow=lambda total: 0)
        boxes = [(item.position, item.count) for item in mall.store.state.items if item.template_id == 2220433]
        self.assertEqual(sum(count for _, count in boxes), 5)
        for flow, (position, count) in enumerate(boxes, 20):
            request = books.use(position, flow, batch=count)
            self.assertEqual(self.error(gifts.handle_request(0x3e80, request)), 0)

        balloon_books = tuple(range(2020102, 2020107))
        owned = {item.template_id: item for item in mall.store.state.items}
        self.assertEqual(set(owned), {2460109, *balloon_books})
        self.assertTrue(all((owned[tid].flags, owned[tid].count) == (1, 1) for tid in balloon_books))
        for flow, tid in enumerate((2460109, *balloon_books), 30):
            self.assertEqual(self.error(c.handler.handle_request(0x3e80, books.use(owned[tid].position, flow))), 0)
        loaded = PurchaseStore(mall.store.path, books.ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.items, [])
        profile = compose_profile(c.base, loaded.state)
        self.assertEqual(set(profile['_literal_book_skills']), {20182894, *range(20201357, 20201362), 20201367, 20201368})

        route = audit.RouteCase(dict(profile, _description_semantics_enabled=True))
        self.addCleanup(route.close)
        entry = route.skills.entry_skills
        route.c.role = dict(actor_id=entry.actor, career=entry.profile['id'])
        route.c.roles = Roles(CORE/'player_speed_candidate.dat', Path(route.f.tmp.name)/'roles.json',
                              route.emit, lambda *a: None, lambda *a: True, lambda *a: [])
        base = self.speeds(route.c.roles.scene_packets)[0]
        for flow, spell in enumerate((20201357, 20201367, 20201368), 1):
            route.route(spell, flow)
            self.assertEqual(entry.last_result['reason'], 'original_NeedsStatusFunc_blocked')
        for index, root in enumerate(range(20201357, 20201362)):
            with self.subTest(skill=root):
                floating = 401544 + index * 2
                held = floating - 1
                for step, (spell, expected, removed, delta) in enumerate((
                    (20182894, {400731}, set(), None),
                    (root, {401437, floating}, {400731}, -395),
                    (20201367, {401437, held}, {floating}, -150),
                    (20201367, {401437, floating}, {held}, -395),
                    (20201368, set(), {401437, floating}, 0),
                )):
                    flow = 10 + 5 * index + step
                    previous = entry.state.get('buffs', {}).get(str(entry.actor), {}) if entry.state else {}
                    route.outputs.clear()
                    route.route(spell, flow)
                    route.drain()
                    self.assertTrue(entry.last_result['accepted'], route.events[-8:])
                    self.assertEqual(entry.last_result['flow'], flow)
                    active = entry.state['buffs'].get(str(entry.actor), {})
                    self.assertEqual(set(map(int, active)), expected)
                    for buff_id in removed:
                        self.assertIn(build_buff_remove(entry.actor, buff_id, previous[str(buff_id)]['serial']),
                                      route.outputs)
                    for buff_id in expected - set(map(int, previous)):
                        self.assertIn(bytes.fromhex(active[str(buff_id)]['literal_native_add']), route.outputs)
                    if delta is not None:
                        speed = self.speeds(route.outputs)[-1]
                        self.assertEqual((speed['walk'], speed['back']),
                                         (max(0, base['walk']+delta), max(0, base['back']+delta)))
                    route.clock.advance(6)

    def test_wardrobe_retires_four_owned_speed_poses_after_save(self):
        import struct
        from fashion_protocol import build_set_wire
        from native_buff_protocol import build_buff_remove
        from static.movement.test_timed_mount_fashion import TimedMountFashionTests

        cases = ((2020091, 20201323, 2306, 5, 401472),
                 (2020092, 20201327, 2307, 4, 401473),
                 (2020093, 20201332, 4457, 5, 401511),
                 (2020094, 20201334, 2737, 4, 401512))
        for book, skill, fashion_id, slot, buff in cases:
            with self.subTest(skill=skill):
                route, e, base = self.start(book, hold=True, fashions=(fashion_id,))
                wardrobe = TimedMountFashionTests.wardrobe(self, route)
                ids = [0] * 35
                ids[slot] = fashion_id
                wardrobe.commit(owned={fashion_id: 1001}, sets={1:build_set_wire(ids).hex()}, active=1)
                route.route(20182894, 1)
                route.drain()
                route.route(skill, 2)
                route.drain()
                self.assertTrue(e.last_result['accepted'], e.last_result)
                own = e.state['buffs'][str(e.actor)]
                old = copy.deepcopy(own[str(buff)])
                foreign = e.actor + 1
                e.add_buff(e.state, foreign, 11007, 10000, [], source=foreign)
                foreign_state = copy.deepcopy(e.state['buffs'][str(foreign)])
                self.assertNotEqual(e.state['status'][KEY]['effective'], (base['walk'],base['back']))

                if skill == 20201323:
                    before = copy.deepcopy(e.state)
                    disk = route.store.path.read_bytes()
                    with patch.object(route.store, '_commit', side_effect=OSError('wardrobe save failed')):
                        with self.assertRaisesRegex(OSError, 'wardrobe save failed'):
                            wardrobe.commit(active=0)
                    self.assertEqual(e.state, before)
                    self.assertEqual(route.store.path.read_bytes(), disk)
                if skill == 20201334:
                    self.now = 1001
                    packets = wardrobe.expire()
                    self.assertEqual(route.store.state.fashion_active, 1)
                    self.assertEqual(wardrobe.expire(), [])
                else:
                    request = struct.pack('>IIIIQI',34,0x48a,0,3,e.actor,0x48a)+b'\x03\x00'+bytes(4)
                    packets = wardrobe.handle_request(0x48a, request)
                    self.assertEqual(route.store.state.fashion_active, 0)
                self.assertIn(build_buff_remove(e.actor, buff, old['serial']), packets)
                own = e.state['buffs'][str(e.actor)]
                self.assertNotIn(str(buff), own)
                self.assertEqual(e.state['buffs'][str(foreign)], foreign_state)
                self.assertEqual([(p['walk'],p['back'])for p in self.speeds(packets)],[(base['walk'],base['back'])])
                self.assertEqual(e.state['status'][KEY]['literal_buffs'], [])
                self.assertIn(1, route.store.state.fashion_sets)

    def test_native_temporary_stop_actions_restore_and_revoke_permissions(self):
        from fashion_skill_protocol import build_skill_change
        for tid,root,stop,buff in((2020049,20201198,20201204,401273),(2020095,20201336,20201341,401513)):
            with self.subTest(root=root):
                route,e,base=self.start(tid);self.assertFalse(e.handles(stop))
                route.route(root,1);route.drain();self.assertTrue(e.handles(stop))
                self.assertIn(build_skill_change(stop,forget=False,source_type=1),route.outputs)
                route.outputs.clear();route.route(stop,2);route.drain()
                self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertFalse(e.handles(stop))
                self.assertNotIn(str(buff),e.state['buffs'].get(str(e.actor),{}))
                self.assertIn(build_skill_change(stop,forget=True,source_type=1),route.outputs)
                speeds=self.speeds(route.outputs);self.assertTrue(speeds)
                self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))

    def test_original_intrinsic_cancel_gate_cleanup_and_no_learning(self):
        from fashion_skill_protocol import build_skill_change
        route,e,base=self.start();profile=copy.deepcopy(route.profile)
        self.assertTrue(e.handles(20182906));self.assertNotIn(20182906,route.profile['skills'])
        route.route(20182906,1);self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state)
        self.assertEqual(e.last_result['reason'],'original_NeedsStatusFunc_blocked')
        route.route(20201198,2);route.drain();self.assertTrue(e.handles(20201204))
        foreign=e.actor+1;e.add_buff(e.state,foreign,11007,10000,[],source=foreign)
        other=copy.deepcopy(e.state['buffs'][str(foreign)])
        route.outputs.clear();route.route(20182906,3);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertNotIn('401273',e.state['buffs'].get(str(e.actor),{}))
        self.assertEqual(e.state['buffs'][str(foreign)],other);self.assertFalse(e.handles(20201204))
        speeds=self.speeds(route.outputs);self.assertTrue(speeds)
        self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))
        self.assertIn(build_skill_change(20201204,forget=True,source_type=1),route.outputs)
        self.assertNotIn(build_skill_change(20182906,forget=False,source_type=1),route.outputs)
        self.assertEqual(route.profile,profile)
        self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==20182906 and v['reason']is None for k,v in route.events))

    def test_intrinsic_cancel_failed_store_preserves_pose_speed_and_permissions(self):
        route,e,base=self.start();route.route(20201198,1);route.drain()
        before=copy.deepcopy(e.state);disk=route.store.path.read_bytes();route.outputs.clear()
        with patch.object(route.store,'_commit',side_effect=OSError('cancel save failed')):route.route(20182906,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before)
        self.assertEqual(route.store.path.read_bytes(),disk);self.assertTrue(e.handles(20201204))
        self.assertFalse(self.speeds(route.outputs));self.assertFalse(any(p[4:8]==b'\0\0\x01\x62'for p in route.outputs))

    def test_refresh_never_adds_properties_to_previous_emitted_speed(self):
        route,e,base=self.start();route.route(20201198,1);route.drain()
        original=self.speeds(route.outputs)[-1];route.outputs.clear()
        route.clock.advance(20);route.route(20201198,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertEqual(self.speeds(route.outputs),[])
        self.assertEqual(tuple(e.state['status'][KEY]['effective']),(original['walk'],original['back']))

    def test_public_world_original_menu_stop_and_scene_clear(self):
        import test_entry_world as public
        c=self.case(2020049,gender=1,count=1);c.handler.handle_request(0x3e80,books.use())
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests()
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='c'*32;world.f.spawn()
        world.c.profile=dict(c.current[0],_description_semantics_enabled=True)
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills
        sample=world.f.terrain.player_sample
        def nonbattle_sample(*args):
            current=sample(*args)
            return dict(current,native_status=dict(current.get('native_status',{}),
                battle=dict(known=True,value=False,actor_state=0)))
        world.f.terrain.player_sample=nonbattle_sample
        world.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        world.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(world.f.tmp.name)/'roles.json',e.emit,
            lambda *a:None,lambda *a:True,lambda *a:[])
        packets=[]
        def cast(sid,flow):
            raw=public.fixture.request(sid,flow,0);pre=world.w.preflight(0x172,raw)
            packets.extend(pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[]))
            packets.extend(world.drain(2));self.assertTrue(e.last_result['accepted'],world.events[-10:])
        cast(20201198,1);self.assertTrue(e.handles(20201204));self.assertTrue(self.speeds(packets))
        packets.clear();cast(20201204,2);self.assertFalse(e.handles(20201204))
        self.assertEqual(self.speeds(packets)[-1]['walk'],500)
        world.f.clock.now+=20;cast(20201198,3);packets.clear();cast(20182906,4)
        self.assertNotIn('401273',e.state['buffs'].get(str(e.actor),{}))
        self.assertEqual(self.speeds(packets)[-1]['walk'],500)
        self.assertNotIn(20182906,world.c.profile['skills'])
        self.assertFalse([v for k,v in world.events if 'exception'in k or k=='career_world_entry_phase_committed'and v['reason']])

    def test_attack_interrupt_restores_original_speed_and_keeps_original_motion(self):
        route,e,base=self.start();route.route(20201198,1);route.drain();route.outputs.clear()
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.clock.advance(20);route.route(attack,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        speeds=self.speeds(route.outputs);self.assertTrue(speeds,route.events[-12:])
        self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))
        self.assertNotIn('401273',e.state['buffs'].get(str(e.actor),{}))

    def test_all_source_speed_actions_have_no_accepted_phase_errors(self):
        candidates=json.loads((CORE/'static/mall/fashion_resources/speed_action_candidate_audit.json').read_bytes())
        seen=set();self.audit_rows=[];data=material()
        for candidate in candidates:
            for sid in candidate['skills']:
                if sid in seen:continue
                seen.add(sid)
                with self.subTest(book=candidate['name'],skill=sid):
                    declared=data['books'][candidate['item']]['learns']
                    holder=[s for s in declared if self.requires_hold(s)]
                    route,e,base=self.start(candidate['item'],hold=bool(holder))
                    if holder:
                        route.route(20182894,1);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-10:])
                        if sid not in holder:
                            route.route(holder[0],2);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-10:])
                    route.route(sid,3);route.drain()
                    errors=[v for k,v in route.events if 'exception'in k or k=='career_entry_phase_committed'and v['reason']]
                    self.assertFalse(errors,route.events[-12:])
                    self.audit_rows.append(dict(book=candidate['name'],skill=sid,held=bool(holder),accepted=e.last_result.get('accepted'),
                        reason=e.last_result.get('reason'),speeds=self.speeds(route.outputs)))
                    if e.last_result.get('accepted'):
                        self.assertTrue(any(p[4:8]==b'\0\0\x01\x61'for p in route.outputs))
                        self.assertTrue(self.speeds(route.outputs),route.events[-12:])
                    else:
                        self.assertIn(e.last_result.get('reason'),
                            ('original_NeedsStatusFunc_blocked','original_cosmetic_PreCastFunc_blocked'),route.events[-12:])
        self.assertEqual(len(seen),32)


if __name__=='__main__':unittest.main()
