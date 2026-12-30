"""和光驱影描述契约：实际随机选敌、阶段、原伤害与临时 Store。"""
from pathlib import Path
import copy,sys,unittest
from dataclasses import replace
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.dungeons.test_dungeon_runtime import request as dungeon_request
from static.skill_semantics import test_career_driver_parent as fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture
from native_knack_effects import expand_groups
import native_career_driver_parent as driver
import native_shenbing_hit as damage


class HeguangContractTests(unittest.TestCase):
    def test_pojun_uses_original_forward_rectangle_dimensions(self):
        from native_player_combat_heguang import (
            POJUN_AREA_BROAD_PHASE_CM, POJUN_AREA_HEIGHT_CM, POJUN_AREA_RANGE_CM,
            POJUN_AREA_WIDTH_CM, pojun_area_contains,
        )

        origin = (100, 100, 1000, 0)
        geometry = dict(direction_radians=0.)
        self.assertEqual((POJUN_AREA_RANGE_CM, POJUN_AREA_WIDTH_CM, POJUN_AREA_HEIGHT_CM), (2000, 600, 1000))
        self.assertTrue(pojun_area_contains(geometry, origin, (2100, 400, 2000, 0)))
        self.assertFalse(pojun_area_contains(geometry, origin, (2100, 401, 1000, 0)))
        self.assertFalse(pojun_area_contains(geometry, origin, (2101, 100, 1000, 0)))
        self.assertFalse(pojun_area_contains(geometry, origin, (99, 100, 1000, 0)))
        self.assertFalse(pojun_area_contains(geometry, origin, (2100, 400, 2000, 1)))
        self.assertEqual(POJUN_AREA_BROAD_PHASE_CM, 2300)

        from native_player_combat_zhenwu_area import _admitted
        area = dict(geometry, shape='LOCAL_Heguang_Pojun_forward_rectangle', center=origin,
                    source_root=18108001, distanceMin=0,
                    scalar_max=POJUN_AREA_BROAD_PHASE_CM)
        self.assertTrue(_admitted(area, origin, (2100, 400, 2000, 0)))
        self.assertFalse(_admitted(area, origin, (2100, 401, 1000, 0)))

    def test_pojun_rectangle_edges_with_native_float_headings(self):
        import math,struct
        from native_player_combat_heguang import pojun_area_contains

        origin=(0,0,1000,0)
        for angle,forward,side in ((0.,(1,0),(0,1)),(math.pi/2,(0,1),(-1,0)),
                (math.pi,(-1,0),(0,-1)),(-math.pi/2,(0,-1),(1,0))):
            heading,=struct.unpack('>f',struct.pack('>f',angle))
            geometry=dict(direction_radians=heading)
            for reach,offset,admitted in ((0,300,True),(0,-300,True),(2000,300,True),
                    (2000,-300,True),(2001,0,False),(2000,301,False),(-1,0,False)):
                with self.subTest(angle=angle,reach=reach,offset=offset):
                    point=(reach*forward[0]+offset*side[0],reach*forward[1]+offset*side[1],1000,0)
                    self.assertEqual(pojun_area_contains(geometry,origin,point),admitted)

    def test_pojun_body_hits_only_living_npcs_in_the_original_forward_area(self):
        f,r,e=self.ready(18108300)
        origin=tuple(f.f.terrain.point)
        attack_fixture.ZhenwuAttackContractTests.set_distance(self,f,r,500)
        inside=copy.deepcopy(r.boss)
        inside.update(actor=r.boss['actor']+1,target_is_boss=False,aggro=False,
            physical=(origin[0]+2000,origin[1]+300,origin[2]+1000,origin[3]),
            wire=(origin[0]+2000,origin[1]+300,510,origin[3]))
        outside=copy.deepcopy(r.boss)
        outside.update(actor=r.boss['actor']+2,target_is_boss=False,aggro=False,
            physical=(origin[0]+1000,origin[1]+301,origin[2],origin[3]),
            wire=(origin[0]+1000,origin[1]+301,10,origin[3]))
        state=copy.deepcopy(r.store.state)
        for node in (inside,outside):
            r.dungeon_units[node['actor']]=node
            state.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
        r._commit(state)
        before={node['actor']:tuple(node['hp']) for node in (r.boss,inside,outside)}
        f.route(18108001,118)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e)
        self.assertLess(r.boss['hp'][0],before[r.boss['actor']][0])
        self.assertLess(inside['hp'][0],before[inside['actor']][0])
        self.assertEqual(outside['hp'],before[outside['actor']])
        self.assertEqual(r.context['hp'][str(inside['actor'])],list(inside['hp']))
        self.assertEqual(r.context['hp'][str(outside['actor'])],list(outside['hp']))
        hits=[row for name,row in f.events if name=='dungeon_player_hit' and row['spell']==18108001]
        self.assertEqual(len(hits),1)
        self.assertGreater(hits[0]['damage'],0)

    def test_unselected_pojun_hits_nearby_unit_with_default_boss_out_of_range(self):
        f,r,e=self.ready(18108300)
        x,y,z,layer=f.f.terrain.point
        attack_fixture.ZhenwuAttackContractTests.set_distance(self,f,r,3500)
        unit=copy.deepcopy(r.boss)
        unit.update(actor=r.boss['actor']+1,target_is_boss=False,aggro=False,
                    physical=(x+400,y,z,layer),wire=(x+400,y,10,layer))
        r.dungeon_units[unit['actor']]=unit
        draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['hp'][str(unit['actor'])]=list(unit['hp'])
        r._commit(draft)
        f.effect.powers[9]=(60,100)
        before_boss,before_unit=r.boss['hp'],unit['hp']
        # 显式锁定远处首领仍使用原施放距离；同一流水改为无锁定后可重试。
        f.route(18108001,918)
        self.assertEqual(e.last_result.get('reason'),'target_out_of_range')
        raw=dungeon_request(18108001,918)
        self.assertIsNone(r.preflight(0x172,raw))
        r.accepted(f.skills.handle_request(0x172,raw))
        self.assertTrue(e.last_result['accepted'],e.last_result)
        attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e)
        self.assertLess(unit['hp'][0],before_unit[0])
        self.assertEqual(r.boss['hp'],before_boss)
        self.assertEqual(f.effect.powers[9],(70,100))
        body_hp=unit['hp'][0]
        raw=dungeon_request(18102001,919)
        self.assertIsNone(r.preflight(0x172,raw))
        r.accepted(f.skills.handle_request(0x172,raw))
        self.assertTrue(r.casts[18102001,919]['charged'])
        self.drain(f,r,e)
        self.assertLess(unit['hp'][0],body_hp)
        self.assertEqual(r.boss['hp'],before_boss)
        self.assertEqual(f.effect.powers[9],(20,100))

    def test_pojun_body_animation_and_projectile_follow_the_forward_area(self):
        import math,struct
        from native_dungeon_packets import _cast_layout

        for group,selected in ((18108300,False),(18108300,True),(None,True)):
            with self.subTest(knack=group,selected=selected):
                f,r,e=self.ready(group)
                x,y=f.f.terrain.point[:2]
                attack_fixture.ZhenwuAttackContractTests.set_distance(self,f,r,-400)
                raw=dungeon_request(18108001,920,r.boss['actor'] if selected else 0)
                self.assertIsNone(r.preflight(0x172,raw))
                packets=r.accepted(f.skills.handle_request(0x172,raw))
                packets.extend(attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e))
                visual,=(p for p in packets if p[8:16]==struct.pack('>II',0x15f,18108001)
                         and 8 in _cast_layout(p)[3])
                targets,offset,_,tags=_cast_layout(visual)
                self.assertEqual(tags[:3],[36,1,8])
                self.assertEqual(targets,[] if group else [r.boss['actor']])
                direction=struct.unpack_from('>f',visual,offset+3)[0]
                self.assertAlmostEqual(direction,0 if group else math.pi,places=5)
                end=tuple(int.from_bytes(visual[i:i+3],'big') for i in range(offset+9,offset+18,3))
                self.assertEqual(end,(x+2000 if group else x-400,y,r.boss['wire'][2]))
                self.assertEqual(struct.unpack_from('>H',visual,offset+19)[0],510)
                self.doCleanups()

    def test_round_area_admission_does_not_require_heading(self):
        from native_career_area_owner import inside_shape

        geometry = dict(shape='round', range=500, height=300)
        self.assertTrue(inside_shape(geometry, (0, 0, 1000, 0), None, (300, 400, 1300, 0)))
        self.assertFalse(inside_shape(geometry, (0, 0, 1000, 0), None, (501, 0, 1000, 0)))

    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile=fixture.DriverParentTests.profile

    ready=fixture.DriverParentTests.ready
    prime=fixture.DriverParentTests.prime
    public=fixture.DriverParentTests.public
    drain=fixture.DriverParentTests.drain

    def step(self,f,r,e):
        active=driver._service(e).active
        due=active['pending']['retry_at']if active['pending']else active['next_at']
        f.clock.advance(max(.001,due-f.clock()+.00001))
        return r.accepted(f.skills.poll_replies())

    def test_fifth_launch_awards_yang_except_ordinary_pojun_single_wave(self):
        intervals={}
        for group,count in ((None,6),(18108100,9),(18108200,6),(18108300,1)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);self.prime(f,r,e,18108001)
                f.effect.powers[10]=(0,3);f.route(18102001,914);times=[]
                for ordinal in range(1,count+1):
                    self.step(f,r,e);times.append(f.clock())
                    events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
                    self.assertEqual(len(events),ordinal)
                    self.assertEqual(events[-1]['ordinal'],ordinal)
                    self.assertEqual(len(events[-1]['targets']),1)
                    self.assertEqual(f.effect.powers[10],(int(ordinal>=5),3))
                if count>1:intervals[group]=times[1]-times[0]
                self.drain(f,r,e)
                self.assertEqual(f.effect.powers[10],(int(count>=5),3))
                self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),count)
                self.doCleanups()
        self.assertAlmostEqual(intervals[None],.8,places=3)
        self.assertAlmostEqual(intervals[18108100],intervals[None])

    def test_wuqu_first_slash_knocks_down_then_finishes_nine(self):
        f,r,e=self.ready(18108100);self.prime(f,r,e,18108001);f.route(18102001,914)
        self.step(f,r,e)
        first=e.state['status']['career_controls'][str(r.boss['actor'])]
        self.assertEqual(first['control'],'knockdown')
        self.drain(f,r,e)
        phases=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual([v['ordinal']for v in phases],list(range(1,10)))
        self.assertTrue(all(v['targets']==[r.boss['actor']] for v in phases))

    def test_public_qisha_applies_double_hp_to_each_randomly_selected_npc(self):
        f,w,e=self.public()
        e.profile['_knack_deco_groups']=[18108200]
        e.profile['deco_ids']=expand_groups([18108200])
        self.prime(f,w,e,18108001)
        original=damage.quote_player;quotes=[]
        def capture(*args,**kwargs):
            self.assertEqual(kwargs['career_modifiers'].hp_damage_factor,2.)
            quote=original(*args,**kwargs);quotes.append(quote);return quote
        f.effect.powers[10]=(0,3);f.route(18102001,914)
        with patch.object(damage,'quote_player',side_effect=capture):self.drain(f,w,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(quotes),6)
        self.assertGreater(len({q['target'] for q in quotes}),1)
        self.assertEqual([q['target'] for q in quotes],[v['targets'][0] for v in events])
        self.assertEqual(f.effect.powers[10],(1,3))

    def test_actual_first_miss_keeps_yang_at_fifth_launch_without_late_knockdown(self):
        self.profile=copy.deepcopy(self.profile)
        self.profile['level']=73;self.profile['fight'][37]=1000
        for group,count in ((18108100,9),(18108200,6)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);self.prime(f,r,e,18108001);r.rng.seed(7)
                original=damage.quote_player;quotes=[]
                def capture(*args,**kwargs):
                    quote=original(*args,**kwargs);quotes.append(quote);return quote
                f.effect.powers[10]=(0,3);f.route(18102001,914)
                with patch.object(damage,'quote_player',side_effect=capture):self.drain(f,r,e)
                self.assertEqual(len(quotes),count)
                self.assertFalse(quotes[0]['hits'][0]['hit'])
                self.assertTrue(any(q['hits'][0]['hit'] for q in quotes[1:]))
                self.assertFalse(e.state['status']['career_controls'])
                self.assertEqual(f.effect.powers[10],(1,3));self.doCleanups()

    def test_private_heguang_keeps_slashing_neighbors_after_selected_unit_dies(self):
        for lethal_parent, boss_distance in ((False, 400), (True, 400), (False, 401), (True, 401)):
            with self.subTest(lethal_parent=lethal_parent, boss_distance=boss_distance):
                f, r, e = self.ready()
                boss = r.boss
                state = copy.deepcopy(r.store.state)
                center, wire = boss['physical'], boss['wire']
                for offset, distance in ((1, boss_distance), (2, boss_distance + 401)):
                    node = copy.deepcopy(boss)
                    node.update(actor=boss['actor'] + offset, target_is_boss=False, aggro=False,
                                physical=(center[0] + distance, *center[1:]), wire=(wire[0] + distance, *wire[1:]))
                    if offset == 1 and lethal_parent:
                        node['hp'] = (1, node['hp'][1])
                    r.dungeon_units[node['actor']] = node
                    state.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
                r._commit(state)
                unit, outside = (r.dungeon_units[boss['actor'] + i] for i in (1, 2))
                outside_hp = outside['hp']

                raw = dungeon_request(18108001, 912, unit['actor'])
                self.assertIsNone(r.preflight(0x172, raw))
                r.accepted(f.skills.handle_request(0x172, raw))
                f.drain()
                self.assertEqual(driver._service(e).window.target, unit['actor'])
                self.assertTrue(driver.can_cast(e))
                if lethal_parent:
                    self.assertEqual(unit['hp'][0], 0)
                else:
                    self.assertGreater(unit['hp'][0], 0)
                    unit['hp'] = (1, unit['hp'][1])
                    state = copy.deepcopy(r.store.state)
                    state.travel['instance']['hp'][str(unit['actor'])] = list(unit['hp'])
                    r._commit(state)
                boss_hp = boss['hp'][0]
                f.effect.powers[10] = (0, 3)
                yin = f.effect.powers[9][0]
                raw = dungeon_request(18102001, 914)
                self.assertIsNone(r.preflight(0x172, raw))
                r.accepted(f.skills.handle_request(0x172, raw))
                self.assertTrue(r.casts[(18102001, 914)]['charged'])
                if not lethal_parent:
                    r.rng.seed(0)  # 房间枚举顺序为首领、附属单位。
                    self.step(f, r, e)
                    self.assertEqual(unit['hp'][0], 0)
                    self.assertEqual(boss['hp'][0], boss_hp)
                self.assertEqual(r.context['dead'], [unit['actor']])
                self.drain(f, r, e)

                events = [row for name, row in f.events if name == 'career_driver_parent_phase_committed']
                expected = [] if lethal_parent else [[unit['actor']]]
                has_neighbor = boss_distance == 400
                if has_neighbor:
                    expected.extend([[boss['actor']]] * (6 if lethal_parent else 5))
                self.assertEqual([row['targets'] for row in events], expected)
                if has_neighbor:
                    self.assertLess(boss['hp'][0], boss_hp)
                else:
                    self.assertEqual(boss['hp'][0], boss_hp)
                self.assertEqual(r.context['hp'][str(boss['actor'])], list(boss['hp']))
                self.assertEqual(outside['hp'], outside_hp)
                self.assertEqual(r.context['hp'][str(outside['actor'])], list(outside_hp))
                self.assertEqual(r.context['phase'], 'active')
                self.assertEqual(f.effect.powers[9][0], yin - 50)
                self.assertEqual(f.effect.powers[10], (int(has_neighbor), 3))

    def test_qisha_doubles_every_npc_shadow_hp_quote_without_changing_dingli(self):
        rows=[]
        for group in (None,18108200):
            f,r,e=self.ready(group)
            r.boss['hp']=(700000,700000);r.boss['dingli']=(10000,10000)
            draft=copy.deepcopy(f.store.state)
            draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
            r._commit(draft)
            r.rng.seed(3);self.prime(f,r,e,18108001)
            hp,dp=r.boss['hp'][0],r.boss['dingli'][0]
            quotes=[];original=damage.quote_player
            def capture(*args,**kwargs):
                quote=original(*args,**kwargs);quotes.append(quote);return quote
            f.route(18102001,914)
            with patch.object(damage,'quote_player',side_effect=capture):self.drain(f,r,e)
            self.assertEqual(len(quotes),6)
            self.assertTrue(all(q['damage']>0 for q in quotes))
            self.assertEqual(hp-r.boss['hp'][0],sum(q['damage'] for q in quotes))
            self.assertEqual(dp-r.boss['dingli'][0],sum(q['dingli_damage'] for q in quotes))
            rows.append((hp,[(q['damage'],q['dingli_damage'])for q in quotes]))
            self.doCleanups()
        self.assertEqual(rows[0][0],rows[1][0])
        self.assertEqual(rows[1][1],[(2*hp,dp) for hp,dp in rows[0][1]])

    def test_qisha_sixth_store_failure_retries_only_its_real_damage_quote(self):
        f,r,e=self.ready(18108200);self.prime(f,r,e,18108001);f.route(18102001,914)
        for _ in range(5):self.step(f,r,e)
        active=driver._service(e).active;f.clock.advance(active['next_at']-f.clock()+.00001)
        raw=f.skills.poll_replies();before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,f.effect.powers))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('sixth Heguang Store failure')):r.accepted(raw)
        self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before)
        self.assertEqual(f.store.path.read_bytes(),disk)
        self.step(f,r,e)
        phase,=[v for k,v in f.events if k=='career_driver_parent_phase_committed' and v['ordinal']==6]
        self.assertGreater(phase['damage'],0)
        self.assertEqual(before[0]['hp'][0]-r.boss['hp'][0],phase['damage'])
        after=copy.deepcopy((r.boss,e.state,f.effect.powers));r.accepted(raw)
        self.assertEqual((r.boss,e.state,f.effect.powers),after)


class HeguangEmpoweredContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile=fixture.DriverParentTests.profile

    ready=attack_fixture.ZhenwuAttackContractTests.ready
    arm=attack_fixture.ZhenwuAttackContractTests.arm
    settle=attack_fixture.ZhenwuAttackContractTests.settle
    set_distance=attack_fixture.ZhenwuAttackContractTests.set_distance

    def next_phase(self,f,r,e):
        f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001))
        return r.accepted(f.skills.poll_replies())

    def test_real_three_waves_pay_three_yang_once_and_only_last_knocks_up(self):
        from native_player_combat_heguang import damage_fields
        f,r,e=self.ready();self.arm(f,r,e);learned=copy.deepcopy(e.profile['skills'])
        self.set_distance(f,r,1000);f.route(18108001,102)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[10],(0,3))
        stages=e.pending['plan']['stages']
        self.assertEqual([(s['skill'],s['hold'])for s in stages],[(18108001,.8)]*3)
        self.assertEqual([s['behavior']for s in stages],[181080]*3)
        times=[];original=damage.quote_player;quotes=[]
        def quote(*args,**kwargs):
            result=original(*args,**kwargs);quotes.append(copy.deepcopy(result));return result
        with patch.object(damage,'quote_player',side_effect=quote):
            for ordinal in range(1,4):
                self.next_phase(f,r,e);times.append(f.clock())
                self.assertEqual(len(quotes),ordinal)
                self.assertEqual(quotes[-1]['hits'][0]['original_fields'],damage_fields(ordinal))
                self.assertEqual(f.effect.powers[10],(0,3))
                controls=e.state['status']['career_controls']
                if ordinal<3:self.assertNotIn(str(r.boss['actor']),controls)
                else:self.assertEqual(controls[str(r.boss['actor'])]['control'],'knockup')
        self.assertAlmostEqual(times[1]-times[0],.8,places=4)
        self.assertAlmostEqual(times[2]-times[1],.8,places=4)
        self.assertEqual(e.profile['skills'],learned)
        self.settle(f,r,e);f.clock.advance(10);f.route(18108001,103)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(len(e.pending['plan']['stages']),1)

    def test_empowered_body_opens_shadow_with_original_ordinary_damage_row(self):
        from native_dungeon_damage import _raw_node
        f,r,e=self.ready();f.effect.powers[9]=(70,100);self.arm(f,r,e)
        f.route(18108001,102);self.assertTrue(e.last_result['accepted'])
        self.settle(f,r,e)
        window=driver._service(e).window
        fields=_raw_node(e.stage_row(18108001,18108001))['fields']
        self.assertNotEqual(_raw_node(window.paid.plan['stages'][0]['row'])['fields'],fields)
        self.assertTrue(all(s.catalog['nodes']['18108001']['fields']==fields for s in window.specs))
        f.route(18102001,103)
        self.assertTrue(e.last_result['accepted'])
        fixture.DriverParentTests.drain(self,f,r,e)
        self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),6)

    def test_pojun_empowered_npc_nine_launches_do_not_award_yang(self):
        self.profile=copy.deepcopy(self.profile)
        self.profile['_knack_deco_groups']=[18108300]
        self.profile['deco_ids']=expand_groups([18108300])
        f,r,e=self.ready();f.effect.powers[9]=(70,100);self.arm(f,r,e)
        r.boss['hp']=(700000,700000)
        draft=copy.deepcopy(f.store.state)
        draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
        r._commit(draft)
        f.route(18108001,102);self.settle(f,r,e)
        f.route(18102001,103)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        for ordinal in range(1,10):
            HeguangContractTests.step(self,f,r,e)
            phases=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
            self.assertEqual(len(phases),ordinal)
            self.assertEqual(f.effect.powers[10],(0,3))

    def test_all_three_real_waves_gain_more_damage_at_greater_distance(self):
        totals=[]
        for distance in (100,1000,1900):
            with self.subTest(distance=distance):
                f,r,e=self.ready();self.arm(f,r,e);self.set_distance(f,r,distance)
                original=damage.quote_player;quotes=[];factors=[]
                def quote(*args,**kwargs):
                    result=original(*args,**kwargs);quotes.append(copy.deepcopy(result))
                    factors.append(kwargs['career_modifiers'].damage_factor);return result
                with patch.object(damage,'quote_player',side_effect=quote):
                    f.route(18108001,102);self.settle(f,r,e)
                self.assertEqual(len(quotes),3)
                self.assertEqual(factors,[1+distance/3000]*3)
                totals.append(sum(q['damage']for q in quotes));self.doCleanups()
        self.assertLess(totals[0],totals[1]);self.assertLess(totals[1],totals[2])

    def test_final_double_dingli_uses_same_original_quote_and_clamps_to_actual_pool(self):
        for remaining in (10000,7):
            with self.subTest(remaining=remaining):
                f,r,e=self.ready();self.arm(f,r,e);r.boss['dingli']=(remaining,10000)
                original=damage.quote_player;quotes=[];baseline=[];factors=[]
                def quote(*args,**kwargs):
                    plain=dict(kwargs,rng=copy.deepcopy(kwargs['rng']),
                        career_modifiers=replace(kwargs['career_modifiers'],dingli_factor=1.))
                    baseline.append(original(*args,**plain))
                    result=original(*args,**kwargs);quotes.append(copy.deepcopy(result))
                    factors.append(kwargs['career_modifiers'].dingli_factor);return result
                with patch.object(damage,'quote_player',side_effect=quote):
                    f.route(18108001,102);self.settle(f,r,e)
                self.assertEqual(factors,[1.,1.,2.])
                self.assertEqual([q['damage']for q in quotes],[q['damage']for q in baseline])
                self.assertEqual(quotes[-1]['dingli_damage'],min(quotes[-1]['expected_dingli'][0],baseline[-1]['dingli_damage']*2))
                self.assertEqual(r.boss['dingli'],(remaining-sum(q['dingli_damage']for q in quotes),10000))
                self.doCleanups()

    def test_pojun_empowered_first_npc_hit_knocks_up_only_nearby_targets_once(self):
        self.profile=copy.deepcopy(self.profile)
        self.profile['_knack_deco_groups']=[18108300]
        self.profile['deco_ids']=expand_groups([18108300])
        f,r,e=self.ready();self.arm(f,r,e)
        center=tuple(r.boss['physical']);inside=copy.deepcopy(r.boss);outside=copy.deepcopy(r.boss)
        inside.update(actor=r.boss['actor']+1,target_is_boss=False,aggro=False,
            physical=(center[0]+200,center[1],center[2],center[3]),
            wire=(r.boss['wire'][0]+200,r.boss['wire'][1],r.boss['wire'][2],r.boss['wire'][3]))
        outside.update(actor=r.boss['actor']+2,target_is_boss=False,aggro=False,
            physical=(center[0]+401,center[1],center[2],center[3]),
            wire=(r.boss['wire'][0]+401,r.boss['wire'][1],r.boss['wire'][2],r.boss['wire'][3]))
        state=copy.deepcopy(r.store.state)
        for node in (inside,outside):
            r.dungeon_units[node['actor']]=node
            state.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
        r._commit(state)
        f.route(18108001,102);self.assertTrue(e.last_result['accepted'],e.last_result)
        f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));raw=f.skills.poll_replies()
        with patch.object(r.store,'_commit',side_effect=OSError('Heguang first-area Store failure')):
            self.assertEqual(r.accepted(raw),[])
        self.assertFalse(e.state['status']['career_controls'])
        f.clock.advance(.3);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
        controls=e.state['status']['career_controls']
        self.assertEqual(controls[str(r.boss['actor'])]['control'],'knockup')
        self.assertEqual(controls[str(inside['actor'])]['control'],'knockup')
        self.assertNotIn(str(outside['actor']),controls)
        self.next_phase(f,r,e)
        self.assertEqual(e.state['status']['career_controls'][str(inside['actor'])]['control'],'knockup')
        self.settle(f,r,e)
        self.assertEqual(len([row for name,row in f.events if name=='career_description_phase_committed'
                              and row['root']==18108001]),3)

    def test_failed_wave_cast_does_not_spend_arm_or_create_extra_phases(self):
        f,r,e=self.ready();self.arm(f,r,e)
        before=copy.deepcopy((e.state,f.effect.powers,r.cooldowns,r.boss));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('empowered Heguang cast failure')):f.route(18108001,102)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state,f.effect.powers,r.cooldowns,r.boss),before)
        self.assertEqual(r.store.path.read_bytes(),disk);self.assertIsNone(e.pending)

    def test_failed_last_wave_has_no_damage_or_knockup_until_same_phase_commits(self):
        f,r,e=self.ready();self.arm(f,r,e);f.route(18108001,102)
        for _ in range(2):self.next_phase(f,r,e)
        f.clock.advance(e.pending['next_at']-f.clock()+.00001);raw=f.skills.poll_replies()
        before=copy.deepcopy((e.state,f.effect.powers,r.boss,r.rng.getstate()));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('empowered Heguang final failure')):r.accepted(raw)
        self.assertEqual((e.state,f.effect.powers,r.boss,r.rng.getstate()),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
        self.assertNotIn(str(r.boss['actor']),e.state['status']['career_controls'])
        f.clock.advance(.3);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
        self.assertLess(r.boss['hp'][0],before[2]['hp'][0])
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockup')
        after=copy.deepcopy((e.state,f.effect.powers,r.boss));r.accepted(raw)
        self.assertEqual((e.state,f.effect.powers,r.boss),after)
        hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18108001]
        self.assertEqual(len(hits),3)


if __name__=='__main__':unittest.main()
