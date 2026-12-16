"""原休憩姿态与实例授予的退出技能，经过真实学习和Entry事务。"""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/learning')]
from static.learning import test_fashion_speed_skills as speed_fixture
import audit_normal_skill_routes as audit
import test_skill_books as books
from literal_skill_books import material,buff_material,in_status,status_parameters,NATIVE_STATUSES
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add,build_buff_remove
from native_items import NormalItem
import test_fashion_panda_summons as online_fixture

ROOTS=(20200806,20200817,20200886,20200887,20200922,20201201,20201245,
       20201268,20201447,20201470,20201687,20201972)
STOP=20200814


class RestDragTests(unittest.TestCase):
    case = online_fixture.PandaSummonTests.case
    error = online_fixture.PandaSummonTests.error
    sample = online_fixture.PandaSummonTests.sample
    online = online_fixture.PandaSummonTests.online
    guest = online_fixture.PandaSummonTests.guest

    @classmethod
    def setUpClass(cls):
        online_fixture.PandaSummonTests.setUpClass()
        cls.catalog = online_fixture.PandaSummonTests.catalog
        cls.profiles = online_fixture.PandaSummonTests.profiles

    def test_two_original_drags_release_first_and_use_the_casters_current_ground_after_two_seconds(self):
        from fashion_rest_drag import ACTIONS, FALLBACKS
        from native_fashion_summons import prepare_cast_state
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe
        from static.travel.position_correction import build_physical_correction

        variants = ((2020309, 20201688, 20201687, 402073), (2020370, 20201973, 20201972, 402532))
        for (book, spell, root, pose), jinlan in ((case, gold) for case in variants for gold in (False, True)):
            with self.subTest(spell=spell, jinlan=jinlan):
                online_fixture.PandaSummonTests.start(self, book=book)
                registry = Registry(clock=lambda: self.now)
                self.online(registry, self.c, online_fixture.ACTOR, online_fixture.SCENE)
                guest, sample, sent = self.guest(registry, online_fixture.ACTOR + 1, 'a'*32)
                receiver = guest.fashion_summons
                target_store = guest.active[2].store
                target = guest.active[0].entry_skills
                origin = [10000, 20000]
                source_sample = self.sample()

                def publish_caster():
                    self.assertTrue(self.terrain.receive(dict(source_sample, position=[*origin, 1500, 0],
                                                              physical_position=[*origin, 3000])))
                    self.c.team.refresh_effects()

                blocked, child, effect, _ = ACTIONS[spell]
                host = self.e.actor
                gid = '000000000000007b'
                members = [host, target.actor, target.actor + 1]

                def configure(coordinator, store, other, position):
                    proposed = copy.deepcopy(store.state)
                    if jinlan:
                        proposed.social['jinlan'][gid] = dict(name='同行', icon=0, level=1, members=members)
                    else:
                        proposed.social['tongxin'] = dict(partner=other, id=123, created_at=1800000000)
                    store._commit(proposed)
                    original = coordinator.team_member
                    coordinator.team_member = lambda: dict(original(), x=position[0], y=position[1],
                                                           tongxin=None if jinlan else (other, 123),
                                                           jinlan=((gid, tuple(members)),) if jinlan else ())
                    coordinator.team.refresh_effects()

                configure(self.c, self.store, target.actor, origin)
                configure(guest, target_store, host, (10200, 20000))
                self.assertTrue(sample(position=[10200, 20000, 1500, 0], physical_position=[10200, 20000, 3000]))
                scope = self.m._scope()
                state, serial, _ = prepare_cast_state(self.e, material()['rows'][root], scope, None, self.store,
                                                      logic=True)
                self.e.state, self.e.scope, self.e.serial = state, scope, serial
                self.assertIn(str(pose), state['buffs'][str(host)])
                target.scope = receiver._scope()
                target.state = target.fresh_state(target.scope)
                target.add_buff(target.state, target.actor, 402073, 0, [], lifetime='cosmetic-scene', literal_book=True)
                rest = target.state['buffs'][str(target.actor)]['402073']
                rest.update(literal_book_source=20201687, literal_book_anchor=20201687)

                self.e.add_buff(self.e.state, host, blocked, 500, [])
                invalid = self.c.handle_request(0x172, online_fixture.selected_cast(spell, 11))
                self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == 0x17d for packet in invalid))
                self.assertEqual(registry.rest_drags, {})
                self.now += .5
                raw = online_fixture.selected_cast(spell, 12)
                self.assertIn(build_cast_visual_probe(spell, host, 12, routine=1, caster_direction=0.),
                              self.c.handle_request(0x172, raw))
                self.assertEqual(self.c.handle_request(0x172, raw), [])
                self.assertIn('402073', target.state['buffs'][str(target.actor)])
                if jinlan:
                    self.assertEqual(receiver.poll(), [])
                    self.now += .999
                    self.assertEqual(self.m.poll(), [])
                    self.now += .00101
                    self.assertIn(build_cast_visual_probe(FALLBACKS[spell], host, 0, routine=1, caster_direction=0.),
                                  self.m.poll())
                    self.assertTrue(sample(position=[10200, 20000, 1500, 0], physical_position=[10200, 20000, 3000]))
                publish_caster()
                released = receiver.poll()
                self.assertIn(build_buff_remove(target.actor, 402073, rest['serial']), released)
                self.assertNotIn('402073', target.state['buffs'][str(target.actor)])
                self.assertIn(str(pose), self.e.state['buffs'][str(host)])

                now = self.now
                sent.clear()
                self.now = now + 1.999
                self.assertEqual(receiver.poll(), [])
                self.assertEqual(sent, [])
                self.now = now + 2
                origin[:] = [10080, 20020]
                publish_caster()
                self.assertTrue(sample(position=[10200, 20000, 1500, 0], physical_position=[10200, 20000, 3000]))
                self.assertEqual(receiver.poll(), [])
                query = next(out['payload'] for out in sent if out['type'] == 'npc_height_query')
                self.assertEqual([(p['x'], p['y']) for p in query['points']], [(10080, 20020)])
                origin[:] = [10090, 20030]
                publish_caster()
                self.assertEqual(receiver.poll(), [])
                height = [dict(p, ok=True, wire_z=1600, physical_z=3200, z_factor=2) for p in query['points']]
                self.assertFalse(receiver.terrain.receive(dict(query, kind='npc_height_result', points=height)))
                query = sent[-1]['payload']
                self.assertEqual([(p['x'], p['y']) for p in query['points']], [(10090, 20030)])
                height = [dict(p, ok=True, wire_z=1600, physical_z=3200, z_factor=2) for p in query['points']]
                self.assertTrue(receiver.terrain.receive(dict(query, kind='npc_height_result', points=height)))
                dragged = receiver.poll()
                self.assertIn(build_cast_visual_probe(child, host, 0, routine=1, target=target.actor), dragged)
                self.assertIn(build_physical_correction(target.actor, 10090, 20030, 3200), dragged)
                mark = target.state['buffs'][str(target.actor)][str(effect)]
                self.assertEqual(mark['until'], self.now + 1)
                self.assertIn(build_buff_add(target.actor, effect, host, mark['serial'], 1000), dragged)
                self.assertEqual(registry.rest_drags, {})
                self.assertEqual(receiver.poll(), [])


class FashionRestTests(unittest.TestCase):
    case=speed_fixture.FashionSpeedTests.case
    error=speed_fixture.FashionSpeedTests.error

    @classmethod
    def setUpClass(cls):
        speed_fixture.FashionSpeedTests.setUpClass()
        cls.catalog=speed_fixture.FashionSpeedTests.catalog;cls.profiles=speed_fixture.FashionSpeedTests.profiles

    def start(self,root=20201245,gender=1,extra=()):
        data=material();tid=next(t for t,b in data['books'].items()if root in b['learns'])
        c=self.case(tid,count=1,gender=gender)
        self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use())),0)
        for i,sid in enumerate(extra,1):
            tid=next(t for t,b in data['books'].items()if sid in b['learns'])
            state=copy.deepcopy(c.mall.store.state);state.items.append(NormalItem(tid,88+i,1,i,flags=1))
            c.mall.store._commit(state);c.mall._restore()
            self.assertEqual(self.error(c.handler.handle_request(0x3e80,books.use(i,flow=i+1))),0)
        route=audit.RouteCase(dict(c.current[0],_description_semantics_enabled=True))
        self.addCleanup(route.close);return route,route.skills.entry_skills,c

    def pose(self,root=20201245,gender=1,extra=()):
        route,e,c=self.start(root,gender,extra);route.route(root,1);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertTrue(e.handles(STOP))
        return route,e,c

    def test_twelve_books_three_genders_original_pose_grant_and_exit(self):
        from fashion_youyu_effects import _view_buffs

        for root in ROOTS:
            for gender in range(3):
                with self.subTest(root=root,gender=gender):
                    route,e,c=self.start(root,gender);profile=copy.deepcopy(route.profile)
                    self.assertFalse(e.handles(STOP));route.route(root,1);route.drain()
                    self.assertTrue(e.last_result['accepted'],route.events[-12:])
                    self.assertTrue(in_status(e,e.state,'StatusTemporaryLeave'));self.assertTrue(e.handles(STOP))
                    self.assertIn(build_skill_change(STOP,forget=False,source_type=1),route.outputs)
                    active=[b for b in e.state['buffs'][str(e.actor)].values()if b.get('literal_book_anchor')==root]
                    self.assertTrue(active)
                    visible = {row.id: row.packet for row in _view_buffs(e.state, e.actor)}
                    for b in active:
                        self.assertEqual(status_parameters(b['id'],buff_material()[b['id']]),((59,1),))
                        literal=b['original_lifetime_literal']
                        packet = build_buff_add(e.actor,b['id'],e.actor,b['serial'],int(literal),
                                                statuses=((59,1),),run_forever=literal==0)
                        self.assertIn(packet,route.outputs)
                        self.assertEqual(visible[b['id']], packet)
                    route.outputs.clear();route.route(STOP,2);route.drain()
                    self.assertTrue(e.last_result['accepted'],route.events[-12:])
                    self.assertFalse(in_status(e,e.state,'StatusTemporaryLeave'));self.assertFalse(e.handles(STOP))
                    self.assertIn(build_skill_change(STOP,forget=True,source_type=1),route.outputs)
                    for b in active:self.assertIn(build_buff_remove(e.actor,b['id'],b['serial']),route.outputs)
                    self.assertEqual(route.profile,profile);self.assertNotIn(STOP,route.profile['skills'])
                    self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==STOP and v['reason']is None
                        for k,v in route.events),route.events[-12:])
                    self.assertFalse([v for k,v in route.events if 'exception'in k
                        or k=='career_entry_phase_committed'and v['reason']],route.events[-12:])

    def test_original_repeat_pose_gate_keeps_current_instance_and_exit_permission(self):
        route,e,c=self.pose();before=copy.deepcopy(e.state);route.outputs.clear()
        route.clock.advance(20);route.route(20201245,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'original_cosmetic_PreCastFunc_blocked')
        self.assertEqual(e.state,before);self.assertTrue(e.handles(STOP))
        self.assertNotIn(build_skill_change(STOP,forget=True,source_type=1),route.outputs)

    def test_elegant_idle_books_use_original_visuals_and_share_exit(self):
        for root, pose in ((202114674, 310128), (202114675, 310129)):
            with self.subTest(root=root):
                other = 202114675 if root == 202114674 else 202114674
                route, e, _ = self.start(root, extra=(other,))
                self.assertFalse(e.handles(STOP))
                route.route(root, 1); route.drain()
                self.assertTrue(e.last_result['accepted'], route.events[-12:])
                active = e.state['buffs'][str(e.actor)]
                self.assertEqual(set(active), {str(pose)})
                instance = active[str(pose)]
                self.assertEqual(instance['literal_book_source'], root)
                self.assertNotIn(120, buff_material()[pose]['all_categories'])
                self.assertIn(120, instance['effective_categories'])
                self.assertIn(build_buff_add(e.actor, pose, e.actor, instance['serial'], 0,
                                             statuses=((59, 1),), run_forever=True), route.outputs)
                self.assertTrue(in_status(e, e.state, 'StatusTemporaryLeave'))
                self.assertTrue(e.handles(STOP))
                self.assertIn(build_skill_change(STOP, forget=False, source_type=1), route.outputs)
                route.outputs.clear()
                route.route(other, 2)
                self.assertFalse(e.last_result['accepted'])
                self.assertEqual(e.last_result['reason'], 'original_cosmetic_PreCastFunc_blocked')
                self.assertEqual(e.state['buffs'][str(e.actor)], active)
                route.route(STOP, 3); route.drain()
                self.assertTrue(e.last_result['accepted'], route.events[-12:])
                self.assertIn(build_buff_remove(e.actor, pose, instance['serial']), route.outputs)
                self.assertIn(build_skill_change(STOP, forget=True, source_type=1), route.outputs)
                self.assertFalse(in_status(e, e.state, 'StatusTemporaryLeave'))
                self.assertFalse(e.handles(STOP))
                self.assertTrue(e.handles(root))
                self.assertTrue(e.handles(other))

    def test_elegant_idle_original_mount_gate_and_scene_clear(self):
        route, e, _ = self.start(202114674)
        route.route(202114674, 1); route.drain()
        self.assertTrue(e.last_result['accepted'], route.events[-12:])
        route.route(STOP, 2); route.drain()
        self.assertTrue(e.last_result['accepted'], route.events[-12:])
        e.add_buff(e.state, e.actor, 1012, 5000, [])
        mounted = copy.deepcopy(e.state)
        route.route(202114674, 3)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual(e.state, mounted)
        self.assertFalse(e.handles(STOP))
        route.clock.advance(5)
        route.route(202114674, 4); route.drain()
        self.assertTrue(e.last_result['accepted'], route.events[-12:])
        self.assertTrue(e.handles(STOP))
        self.assertIn(build_skill_change(STOP, forget=True, source_type=1), e.clear())
        self.assertFalse(e.handles(STOP))

    def test_paired_flight_uses_original_qg_state_definitions(self):
        from fashion_paired_flight import ENABLE, FLIGHT_BUFFS, original
        from native_career_enhancements import buff_material as native_buff

        records = original()['sources']['link_logic']['records']
        for buff in FLIGHT_BUFFS:
            with self.subTest(buff=buff):
                definition = buff_material()[buff]
                self.assertEqual(definition['raw_sha256'], records[str(buff)]['sha256'])
                self.assertEqual(definition['behavior'], records[str(buff)]['behavior'])
                self.assertEqual(native_buff(buff)['definition'], definition)
        follower = buff_material()[18091]
        self.assertEqual(follower['all_categories'], [0, 50, 58, 105, 107, 109, 110])
        frame, = follower['functions']['PersistFunc']['frames']
        self.assertEqual([cell['operation_name'] for cell in frame['conditions']], ['CanMoveLink'])
        self.assertEqual([cell['operation_name'] for cell in frame['operations']], ['MoveLink'])
        route, entry, _ = self.start(ENABLE)
        route.route(ENABLE, 1); route.drain()
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        packets = []
        entry.add_buff(entry.state, entry.actor, 18091, 0, packets,
                       lifetime='cosmetic-scene', source=entry.actor+1)
        instance = entry.state['buffs'][str(entry.actor)]['18091']
        self.assertEqual(packets, [build_buff_add(entry.actor, 18091, entry.actor+1,
                                                  instance['serial'], 0, run_forever=True)])
        self.assertTrue(entry.members(entry.state, entry.actor, 'Category', 58, entry.clock()))
        from fashion_holding_hands import ROOT as HANDS
        for held in (400700, 400708):
            with self.subTest(passenger_pose=held):
                state = entry.fresh_state(entry.scope)
                packets = []
                entry.add_buff(state, entry.actor, held, 0, packets, lifetime='cosmetic-scene',
                               source=entry.actor+1, literal_book=True)
                active = state['buffs'][str(entry.actor)]
                held_pose = active[str(held)]
                held_pose['literal_book_source'] = HANDS
                packets.clear()
                entry.add_buff(state, entry.actor, 18094, 0, packets, lifetime='cosmetic-scene',
                               source=entry.actor+1)
                self.assertNotIn(str(held), active)
                self.assertEqual(packets, [build_buff_remove(entry.actor, held, held_pose['serial']),
                    build_buff_add(entry.actor, 18094, entry.actor+1, active['18094']['serial'], 0, run_forever=True)])

    def test_paired_flight_source_keeps_the_original_jump_tracks(self):
        from fashion_paired_flight import original

        source = original()
        behavior = source['motion_behaviors']['rows']
        for skill, expected in ((1200033, 15052), (1200018, 15061)):
            with self.subTest(skill=skill):
                self.assertEqual(source['rows'][str(skill)]['fields']['m_nBehaviorID'], expected)
        takeoff = behavior['15052']['strikes']
        self.assertEqual([(track['group'], track['strike']) for track in takeoff],
                         [('mAttackerInfos', 0), ('mAttackerInfos', 1),
                          ('mDefenderInfos', 0), ('mDefenderInfos', 1)])
        for track in takeoff[:2]:
            self.assertEqual([event['m_nSignature'] for event in track['jump']], [3, 1, 2])
            self.assertEqual([round(event['m_fTime'], 3) for event in track['jump']], [2.7, 1.5, .467])
        for track in takeoff[2:]:
            self.assertEqual(track['jump'], [])
            self.assertEqual([event['mMessage'] for event in track['morpheme']], ['Jump'])
        recovery, = behavior['15061']['strikes']
        self.assertEqual([round(event['m_fTime'], 3) for event in recovery['jump']], [.12, .16, .42])
        self.assertEqual([event['mMessage'] for event in recovery['morpheme']], ['Fall'])

    def test_cliff_sit_native_stand_releases_pose_and_bind(self):
        from fashion_cliff_sit import BIND, PASSIVE, POSE, SIT, STAND

        route, e, _ = self.start(SIT)
        self.assertIn(PASSIVE, route.profile['_literal_book_skills'])
        self.assertFalse(e.handles(PASSIVE))
        self.assertFalse(e.handles(STAND))
        route.route(SIT, 1); route.drain()
        self.assertTrue(e.last_result['accepted'], route.events[-12:])
        self.assertTrue(e.handles(STAND))
        marks = e.state['buffs'][str(e.actor)]
        self.assertEqual({int(bid) for bid in marks}, {POSE, BIND})
        self.assertTrue(in_status(e, e.state, 'StatusBind'))
        self.assertNotIn(build_skill_change(STAND, forget=False, source_type=1), route.outputs)
        route.clock.advance(4)
        route.outputs.clear()
        route.route(STAND, 2); route.drain()
        self.assertTrue(e.last_result['accepted'], route.events[-12:])
        self.assertFalse(e.handles(STAND))
        self.assertFalse(in_status(e, e.state, 'StatusBind'))
        for bid in (POSE, BIND):
            self.assertIn(build_buff_remove(e.actor, bid, marks[str(bid)]['serial']), route.outputs)
        self.assertTrue(any(k=='career_entry_phase_committed' and v['root']==STAND and v['reason'] is None
                            for k, v in route.events))

    def test_cliff_sit_other_skill_removes_only_its_owned_bind(self):
        from fashion_cliff_sit import BIND, POSE, SIT, STAND

        for replace_bind in (False, True):
            with self.subTest(replace_bind=replace_bind):
                route, e, _ = self.start(SIT)
                route.route(SIT, 1); route.drain()
                self.assertTrue(e.last_result['accepted'], route.events[-12:])
                route.clock.advance(4)
                if replace_bind:
                    e.add_buff(e.state, e.actor, BIND, 5000, [])
                marks = e.state['buffs'][str(e.actor)]
                attack = next(s for s,m in e.data['entries'].items() if m.get('basic_attack') and e.handles(s))
                route.outputs.clear()
                route.route(attack, 2); route.drain()
                self.assertTrue(e.last_result['accepted'], route.events[-12:])
                self.assertIn(build_buff_remove(e.actor, POSE, marks[str(POSE)]['serial']), route.outputs)
                self.assertEqual(build_buff_remove(e.actor, BIND, marks[str(BIND)]['serial']) in route.outputs,
                                 not replace_bind)
                self.assertEqual(str(BIND) in e.state['buffs'].get(str(e.actor), {}), replace_bind)
                self.assertFalse(e.handles(STAND))

    def test_failed_enter_or_exit_does_not_publish_transient_changes(self):
        route,e,c=self.start();before=route.store.path.read_bytes()
        with patch.object(route.store,'_commit',side_effect=OSError('rest entry save failed')):route.route(20201245,1)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state);self.assertFalse(e.handles(STOP))
        self.assertEqual(route.store.path.read_bytes(),before)
        self.assertNotIn(build_skill_change(STOP,forget=False,source_type=1),route.outputs)
        route,e,c=self.pose();before=copy.deepcopy(e.state);disk=route.store.path.read_bytes();route.outputs.clear()
        with patch.object(route.store,'_commit',side_effect=OSError('rest exit save failed')):route.route(STOP,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before);self.assertTrue(e.handles(STOP))
        self.assertEqual(route.store.path.read_bytes(),disk)
        self.assertNotIn(build_skill_change(STOP,forget=True,source_type=1),route.outputs)

    def test_real_attack_clears_pose_and_forgets_exit_after_accepted_transaction(self):
        route,e,c=self.pose();route.outputs.clear()
        attack=next(s for s,m in e.data['entries'].items()if m.get('basic_attack')and e.handles(s))
        route.route(attack,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:])
        self.assertFalse(in_status(e,e.state,'StatusTemporaryLeave'));self.assertFalse(e.handles(STOP))
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),route.outputs)
        self.assertTrue(any(k=='career_entry_phase_committed'and v['root']==attack and v['reason']is None
            for k,v in route.events),route.events[-12:])

    def test_zero_literal_scene_lease_and_clear_revoke_without_late_grants(self):
        route,e,c=self.pose();route.clock.advance(3600)
        route.r.accepted(route.skills.poll_replies())
        self.assertTrue(in_status(e,e.state,'StatusTemporaryLeave'));self.assertTrue(e.handles(STOP))
        packets=e.clear();self.assertIn(build_skill_change(STOP,forget=True,source_type=1),packets)
        self.assertIsNone(e.state);self.assertFalse(e.handles(STOP))
        route.clock.advance(1);packets=route.r.accepted(route.skills.poll_replies())
        self.assertNotIn(build_skill_change(STOP,forget=False,source_type=1),packets)

    def test_original_finite_fugui_lifetimes_expire_and_forget_exit(self):
        for gender in range(3):
            with self.subTest(gender=gender):
                route,e,c=self.pose(20200922,gender)
                rows=e.state['buffs'][str(e.actor)];buff=next(iter(rows.values()))
                self.assertGreater(buff['original_lifetime_literal'],0)
                route.clock.advance(buff['original_lifetime_literal']/1000)
                packets=route.r.accepted(route.skills.poll_replies())
                self.assertFalse(in_status(e,e.state,'StatusTemporaryLeave'));self.assertFalse(e.handles(STOP))
                self.assertIn(build_buff_remove(e.actor,buff['id'],buff['serial']),packets)
                self.assertIn(build_skill_change(STOP,forget=True,source_type=1),packets)

    def test_original_full_status_enum_binds_native_rest_and_interaction_numbers(self):
        proof=json.loads((CORE/'static/mall/fashion_resources/temporary_leave_native_20261111_v2.json').read_bytes())
        entries={r['name']:r['value']for r in proof['original_status_enum']['entries']}
        self.assertEqual(len(entries),64)
        self.assertEqual(NATIVE_STATUSES['StatusTemporaryLeave'],entries['E_ST_TEMPORARILYLEAVE'])
        self.assertEqual(NATIVE_STATUSES['StatusInteraction'],entries['E_ST_INTERACTION'])

    def test_shared_exit_rebinds_to_replacing_original_pose(self):
        route,e,c=self.pose(20201687,extra=(20201972,));old=copy.deepcopy(e.state['buffs'][str(e.actor)])
        route.outputs.clear();route.route(20201972,2);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertTrue(e.handles(STOP))
        self.assertFalse(set(old)&set(e.state['buffs'][str(e.actor)]))
        self.assertTrue(all(b['literal_book_anchor']==20201972 for b in e.state['buffs'][str(e.actor)].values()))
        route.route(STOP,3);self.assertEqual(e.pending['plan']['literal_book_anchor'],20201972);route.drain()
        self.assertTrue(e.last_result['accepted'],route.events[-12:]);self.assertFalse(e.handles(STOP))

    def test_exit_is_not_persistent_learning_on_actual_reload(self):
        from native_purchase_store import PurchaseStore
        from native_growth_profile import compose_profile
        route,e,c=self.pose();learned=PurchaseStore(c.mall.store.path,books.ACTOR,self.catalog.policies)
        profile=compose_profile(c.base,learned.state)
        self.assertNotIn(STOP,profile['skills']);self.assertNotIn(STOP,profile['_literal_book_skills'])
        from native_entry_skills import EntrySkills
        fresh=EntrySkills(e.actor,profile,clock=route.clock)
        self.assertTrue(fresh.handles(20201245));self.assertFalse(fresh.handles(STOP))

    def test_public_world_pose_exit_and_next_scene_permission(self):
        import test_entry_world as public
        c=self.case(2020071,count=1);c.handler.handle_request(0x3e80,books.use())
        public.WorldEntryTests.setUpClass();world=public.WorldEntryTests()
        world.setUp();self.addCleanup(world.doCleanups)
        world.c.npcs.scene='e'*32;world.f.spawn()
        world.c.profile=dict(c.current[0],_description_semantics_enabled=True)
        world.skills.update_profile(world.c.profile);e=world.skills.entry_skills
        def cast(sid,flow):
            raw=public.fixture.request(sid,flow,0);pre=world.w.preflight(0x172,raw)
            return pre if pre is not None else world.w.accepted(world.skills.handle_request(0x172,raw)or[])
        self.assertFalse(e.handles(STOP));packets=cast(20201245,1);packets.extend(world.drain(1))
        self.assertTrue(e.last_result['accepted'],world.events[-12:]);self.assertTrue(e.handles(STOP))
        self.assertIn(build_skill_change(STOP,forget=False,source_type=1),packets)
        packets=cast(STOP,2);packets.extend(world.drain(1))
        self.assertTrue(e.last_result['accepted'],world.events[-12:]);self.assertFalse(e.handles(STOP))
        self.assertFalse(in_status(e,e.state,'StatusTemporaryLeave'))
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),packets)
        self.assertTrue(any(k=='career_world_entry_phase_committed'and v['root']==STOP and v['reason']is None
            for k,v in world.events),world.events[-12:])
        e.clear();world.c.npcs.scene='f'*32;world.f.spawn();self.assertFalse(e.handles(STOP))
        self.assertNotIn(STOP,world.c.profile['skills'])


if __name__=='__main__':unittest.main()
