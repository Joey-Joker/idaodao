"""真武攻击描述契约：实际 Entry、临时 Store 与原驱影结算路径。"""
from pathlib import Path
import sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.skill_semantics import test_career_driver_parent as driver_fixture
import native_career_driver_parent as driver


class ZhenwuAttackContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver_fixture.DriverParentTests.setUpClass()
        cls.profile=driver_fixture.DriverParentTests.profile

    def ready(self):return driver_fixture.DriverParentTests.ready(self)

    def settle(self,f,r,e):
        packets=[]
        for _ in range(30):
            if not e.pending:return packets
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001))
            packets.extend(r.accepted(f.skills.poll_replies()))
        self.fail('真武已接受阶段未结束')

    def arm(self,f,r,e):
        f.effect.powers[10]=(3,3)
        driver_fixture.arm_chongying(f,100)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.settle(f,r,e)

    def set_distance(self,f,r,distance):
        x,y,z,layer=f.f.terrain.point
        r.boss['physical']=(x+distance,y,z,layer)
        r.boss['wire']=(x+distance,y,10,layer)

    def test_weiming_checks_current_walk_position_before_cost(self):
        f,r,e=self.ready();x,y,z,layer=f.f.terrain.point;root=18103001
        saved=f.store.path.read_bytes();hp=r.boss['hp'];now=f.clock()
        for start,end in ((200,400),(300,100)):
            self.set_distance(f,r,start)
            r.boss['step']=dict(start=r.boss['physical'],end=(x+end,y,z,layer),
                                wire_end=(x+end,y,10,layer),begin=now-1,end_at=now+1)
            f.route(root,101)
            if start==200:
                self.assertEqual(e.last_result['reason'],'target_out_of_range')
                self.assertNotIn(r._cd_key(root),r.cooldowns)
                self.assertEqual(f.store.path.read_bytes(),saved)
                self.assertEqual(r.boss['hp'],hp)
        self.assertTrue(e.last_result['accepted'])
        self.settle(f,r,e)
        self.assertLess(r.boss['hp'][0],hp[0])
        self.assertTrue(e.state['status']['career_motion_issued']['motion_issued'])

    def test_weiming_walk_progress_during_ground_and_store_retry_commits_one_hit(self):
        from native_dungeon_units import position
        f,r,e=self.ready();x,y,z,layer=f.f.terrain.point;now=f.clock()
        self.set_distance(f,r,300)
        r.boss['step']=dict(start=r.boss['physical'],end=(x+100,y,z,layer),
                            wire_end=(x+100,y,10,layer),begin=now-1,end_at=now+.35)
        f.route(18103001,101)
        hp=r.boss['hp'];saved=f.store.path.read_bytes()
        with patch.object(f.f.terrain,'take',return_value=None):
            self.assertEqual(r.accepted(f.skills.poll_replies()),[])
        f.clock.advance(.2);r.boss['physical']=position(r.boss,f.clock())[0]
        with patch.object(f.store,'_commit',side_effect=OSError('movement and damage write failed')):
            self.assertEqual(r.accepted(f.skills.poll_replies()),[])
        self.assertEqual(r.boss['hp'],hp)
        self.assertEqual(f.store.path.read_bytes(),saved)
        f.clock.advance(.31);r.boss['physical'],r.boss['wire']=position(r.boss,f.clock());r.boss['step']=None
        r.accepted(f.skills.poll_replies());self.settle(f,r,e)
        self.assertLess(r.boss['hp'][0],hp[0])
        self.assertEqual(r.context['hp'][str(r.boss['actor'])],list(r.boss['hp']))
        phases=[v for k,v in f.events if k=='career_description_phase_committed'and v['flow']==101]
        self.assertEqual(len(phases),1)
        self.assertTrue(phases[0]['motion_issued'])
        self.assertEqual(r.context['casts'].count(phases[0]['motion_receipt']),1)

    def test_daosheng_suppresses_an_already_broken_target(self):
        f,r,e=self.ready();r.boss['dingli']=(0,100)
        f.route(18105001,101);self.settle(f,r,e)
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'suppression')

    def test_zero_dingli_capacity_is_not_a_broken_target(self):
        f,r,e=self.ready();r.boss['dingli']=(0,0)
        f.route(18105001,101);self.settle(f,r,e)
        self.assertNotIn(str(r.boss['actor']),e.state['status']['career_controls'])

    def test_chongying_daosheng_reaches_exactly_twenty_five_meters(self):
        for distance,hit in ((2300,True),(2500,True),(2501,False)):
            with self.subTest(distance=distance):
                f,r,e=self.ready();self.arm(f,r,e);self.set_distance(f,r,distance)
                f.effect.powers[9]=(0,100);before=r.boss['hp'][0]
                f.route(18105001,101);self.settle(f,r,e)
                self.assertEqual(r.boss['hp'][0]<before,hit)
                self.assertEqual(f.effect.powers[9],(10 if hit else 0,100))
                self.assertEqual(e.row(18105001)['selection']['distanceMax'],2000)
                self.doCleanups()

    def test_ordinary_daosheng_keeps_twenty_meter_reach(self):
        f,r,e=self.ready();self.set_distance(f,r,2300)
        f.effect.powers[9]=(0,100);before=r.boss['hp']
        f.route(18105001,101);self.settle(f,r,e)
        self.assertEqual(r.boss['hp'],before)
        self.assertEqual(f.effect.powers[9],(0,100))

    def test_empowered_heguang_pays_only_within_original_range(self):
        f,r,e=self.ready();self.arm(f,r,e)
        root=18108001;flow=103
        self.set_distance(f,r,2001)
        saved=f.store.path.read_bytes();cooldowns=dict(r.cooldowns)
        f.route(root,flow)
        self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=root,flow=flow))
        self.assertEqual(f.effect.powers[10],(3,3))
        self.assertIn('chongying_armed',e.state['career_semantics']['0']['statuses'])
        self.assertEqual(r.cooldowns,cooldowns)
        self.assertEqual(f.store.path.read_bytes(),saved)
        self.set_distance(f,r,2000);before=r.boss['hp']
        first_write=[];commit=r.store._commit;target=str(r.boss['actor'])
        def slow_commit(draft):
            commit(draft)
            if not first_write and draft.travel['instance']['hp'][target][0]<before[0]:
                f.clock.advance(.25)
                first_write.append(f.clock())
        with patch.object(r.store,'_commit',side_effect=slow_commit):
            packets=f.route(root,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(e.last_result['stages'],3)
            self.assertEqual(f.effect.powers[10],(0,3))
            packets.extend(self.settle(f,r,e))
        self.assertEqual(len(first_write),1)
        self.assertAlmostEqual(r.boss['heguang_slow_until']-first_write[0],2.5)
        self.assertLess(r.boss['hp'][0],before[0])
        slow,=(p for p in packets if p[4:8]==bytes.fromhex('00000161')
               and int.from_bytes(p[12:20],'big')==r.boss['actor'] and int.from_bytes(p[24:28],'big')==180115)
        self.assertEqual(int.from_bytes(slow[41:45],'big'),2500)
        self.assertGreater(r.boss['heguang_slow_until'],f.clock())

    def test_heguang_checks_original_height_before_payment(self):
        for empowered in (False,True):
            with self.subTest(empowered=empowered):
                f,r,e=self.ready()
                if empowered:self.arm(f,r,e)
                root=18108001;flow=104
                x,y,z,layer=f.f.terrain.point
                target=r.boss
                saved=f.store.path.read_bytes();powers=dict(f.effect.powers);cooldowns=dict(r.cooldowns)
                target['physical']=(x+100,y,z+1001,layer)
                target['wire']=(x+100,y,510,layer)
                f.route(root,flow)
                self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_height',spell=root,flow=flow))
                self.assertEqual(f.effect.powers,powers)
                self.assertEqual(r.cooldowns,cooldowns)
                self.assertEqual(f.store.path.read_bytes(),saved)
                target['physical']=(x+100,y,z+1000,layer)
                self.assertTrue(f.route(root,flow))
                self.assertTrue(e.last_result['accepted'])
                self.assertEqual(e.last_result['stages'],3 if empowered else 1)
                self.settle(f,r,e)
                self.doCleanups()

    def test_daofa_each_actual_input_hit_restores_ten_yin(self):
        f,r,e=self.ready();f.effect.powers[9]=(0,100)
        for index in range(3):
            f.route(18101001,101+index)
            self.assertEqual(f.effect.powers[9],(index*10,100))
            self.settle(f,r,e)
            self.assertEqual(f.effect.powers[9],((index+1)*10,100))

    def test_daosheng_yin_is_settled_after_hit_once(self):
        f,r,e=self.ready();f.effect.powers[9]=(0,100)
        f.route(18105001,101)
        self.assertEqual(f.effect.powers[9],(0,100))
        self.settle(f,r,e)
        self.assertEqual(f.effect.powers[9],(10,100))
        f.route(18105001,101);self.settle(f,r,e)
        self.assertEqual(f.effect.powers[9],(10,100))

    def test_daofa_driver_pays_fifty_yin_once_and_delays_one_knockup_hit(self):
        f,r,e=self.ready();f.effect.powers[9]=(70,100);f.effect.powers[10]=(0,3)
        self.set_distance(f,r,100)
        f.route(18101001,101);self.settle(f,r,e)
        self.assertEqual(f.effect.powers[9],(80,100));before=r.boss['hp']
        out=f.route(18102001,102)
        self.assertEqual(f.effect.powers[9],(30,100))
        self.assertEqual(f.effect.powers[10],(0,3));self.assertEqual(r.boss['hp'],before)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==18101501 for p in out))
        f.clock.advance(.59);r.accepted(f.skills.poll_replies());self.assertEqual(r.boss['hp'],before)
        driver_fixture.DriverParentTests.drain(self,f,r,e)
        self.assertLess(r.boss['hp'][0],before[0]);self.assertEqual(f.effect.powers[10],(1,3))
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockup')
        self.assertTrue(e._buff(e.state,r.boss['actor'],1004,f.clock()))
        after=r.boss['hp'];f.route(18102001,102)
        self.assertEqual(r.boss['hp'],after);self.assertEqual(f.effect.powers[9],(30,100))
        phases=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(phases),1);self.assertEqual(phases[0]['parent'],18101001)

    def test_daofa_driver_insufficient_yin_keeps_original_window(self):
        f,r,e=self.ready();f.route(18101001,101);self.settle(f,r,e)
        f.effect.powers[9]=(49,100);before=r.boss['hp'];out=f.route(18102001,102)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
        self.assertTrue(driver.can_cast(e));self.assertTrue(f.skills.zhenwu_window.marker_active)
        self.assertEqual(f.effect.powers[9],(49,100));self.assertEqual(r.boss['hp'],before)
        f.effect.powers[9]=(50,100);f.route(18102001,103)
        self.assertEqual(f.effect.powers[9],(0,100))

    def test_daofa_driver_actual_hit_uses_half_full_three_input_coefficients(self):
        import copy,native_shenbing_hit
        from native_dungeon_damage import catalog_from_profile
        f,r,e=self.ready();self.set_distance(f,r,100)
        original=catalog_from_profile(e.profile);source=copy.deepcopy(original['nodes']['18101501'])
        f.route(18101001,101);self.settle(f,r,e)
        quoted=native_shenbing_hit.quote_player;records=[]
        def observed(owner,skill,caster,target,**kwargs):
            result=quoted(owner,skill,caster,target,**kwargs)
            records.append((skill,copy.deepcopy(caster.skill_catalog['nodes'][str(skill)]['fields']),result))
            return result
        f.route(18102001,102)
        with patch.object(native_shenbing_hit,'quote_player',side_effect=observed):
            driver_fixture.DriverParentTests.drain(self,f,r,e)
        self.assertEqual(len(records),1);skill,fields,result=records[0]
        self.assertEqual(skill,18101501);self.assertGreater(result['damage'],0)
        for key in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'):
            self.assertEqual(fields[key],sum(original['nodes'][str(sid)]['fields'][key]for sid in(18101101,18101301,18101401))*.5)
        self.assertEqual(catalog_from_profile(e.profile)['nodes']['18101501'],source)

    def test_daofa_driver_failed_store_keeps_yin_and_paid_parent(self):
        f,r,e=self.ready();f.route(18101001,101);self.settle(f,r,e)
        f.effect.powers[9]=(80,100);before=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('driver cast Store unavailable')):
            out=f.route(18102001,102)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
        self.assertEqual(f.effect.powers[9],(80,100));self.assertEqual(f.store.path.read_bytes(),before)
        self.assertTrue(driver.can_cast(e));self.assertTrue(f.skills.zhenwu_window.marker_active)
        f.route(18102001,102);self.assertEqual(f.effect.powers[9],(30,100))

    def test_daofa_driver_whiff_spends_yin_without_yang_or_knockup(self):
        f,r,e=self.ready();f.route(18101001,101);self.settle(f,r,e)
        f.effect.powers[9]=(80,100);f.effect.powers[10]=(0,3)
        self.set_distance(f,r,401);before=r.boss['hp'];f.route(18102001,102)
        driver_fixture.DriverParentTests.drain(self,f,r,e)
        self.assertEqual(f.effect.powers[9],(30,100));self.assertEqual(f.effect.powers[10],(0,3))
        self.assertEqual(r.boss['hp'],before);self.assertFalse(e.controlled(r.boss['actor']))

    def test_daofa_driver_public_hit_pays_once_gains_yang_and_knocks_up(self):
        f,w,e=driver_fixture.DriverParentTests.public(self)
        f.effect.powers[9]=(70,100);f.effect.powers[10]=(0,3)
        f.route(18101001,101);self.settle(f,w,e)
        target=f.f.target();before=w.state['mobs'][target]['hp']
        f.route(18102001,102);self.assertEqual(f.effect.powers[9],(30,100))
        driver_fixture.DriverParentTests.drain(self,f,w,e)
        self.assertLess(w.state['mobs'][target]['hp'][0],before[0]);self.assertEqual(f.effect.powers[10],(1,3))
        self.assertEqual(e.state['status']['career_controls'][str(target)]['control'],'knockup')
        after=w.state['mobs'][target]['hp'];f.route(18102001,102)
        self.assertEqual(w.state['mobs'][target]['hp'],after);self.assertEqual(f.effect.powers[9],(30,100))

    def test_daofa_driver_hits_all_front_targets_and_gains_one_yang(self):
        f,w,e=driver_fixture.DriverParentTests.public(self)
        f.route(18101001,101);self.settle(f,w,e);f.effect.powers[10]=(0,3)
        before={a:m['hp'][0]for a,m in w.state['mobs'].items()}
        f.route(18102001,102);driver_fixture.DriverParentTests.drain(self,f,w,e)
        self.assertEqual(f.effect.powers[10],(1,3))
        for actor,hp in before.items():
            self.assertLess(w.state['mobs'][actor]['hp'][0],hp)
            self.assertEqual(e.state['status']['career_controls'][str(actor)]['control'],'knockup')

    def test_daofa_driver_front_area_excludes_back_outside_height_layer_and_new_spawn(self):
        for mode in('back','outside','height','layer','new_spawn'):
            with self.subTest(mode=mode):
                f,w,e=driver_fixture.DriverParentTests.public(self)
                f.route(18101001,101);self.settle(f,w,e)
                other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other]
                point={'back':(800,1000,1000,0),'outside':(1401,1000,1000,0),
                    'height':(1200,1000,1301,0),'layer':(1200,1000,1000,1)}
                if mode in point:node['physical_position']=point[mode]
                before=node['hp'];f.route(18102001,102)
                if mode=='new_spawn':node['generation']+=1
                driver_fixture.DriverParentTests.drain(self,f,w,e)
                self.assertEqual(w.state['mobs'][other]['hp'],before)
                self.assertNotIn(str(other),e.state['status']['career_controls'])
                self.doCleanups()

    def driver_factors(self,f,r,e,flow):
        original=driver._phase;factors=[]
        def observed(*args,**kwargs):
            phase=original(*args,**kwargs)
            if phase.math:factors.append(phase.math.damage_factor)
            return phase
        f.route(18102001,flow)
        with patch.object(driver,'_phase',side_effect=observed):
            driver_fixture.DriverParentTests.drain(self,f,r,e)
        return factors

    def test_slow_valid_weiming_keeps_empowerment_for_remaining_driver_hits(self):
        f,r,e=self.ready();self.arm(f,r,e);started=f.clock()
        for index in range(3):
            f.route(18103001,101+index);self.settle(f,r,e)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            if index<2:f.clock.advance(1.6)
        self.assertGreater(f.clock()-started,5)
        self.assertEqual(f.effect.powers[10][0],0)
        self.assertEqual(self.driver_factors(f,r,e,110),[2.,2.])
        self.assertEqual(f.effect.powers[10][0],1)

    def test_new_weiming_chain_does_not_inherit_old_empowerment(self):
        f,r,e=self.ready();self.arm(f,r,e)
        f.route(18103001,101);self.settle(f,r,e)
        f.clock.advance(21)
        f.route(18103001,102);self.settle(f,r,e)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(self.driver_factors(f,r,e,110),[1.,1.,1.,1.])


if __name__=='__main__':unittest.main()
