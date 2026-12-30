"""无迹诀要的真实施放、伤害和饮血结算；仅使用临时Store。"""
from pathlib import Path
import copy,math,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.skill_semantics import test_career_driver_parent as driver_fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture
import native_career_phase_bridge as bridge


class WujiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver_fixture.DriverParentTests.setUpClass();cls.profile=driver_fixture.DriverParentTests.profile

    def ready(self,group=None,hp=10000,kind=None):
        f,r,e=driver_fixture.DriverParentTests.ready(self,group)
        take=f.f.terrain.take
        def ground(rid):
            call=next(c for c in f.f.terrain.calls if c['id']==rid)
            if call['points'][0]['key'].startswith('career-npc:'):
                f.f.terrain.results[rid]=dict(scene=call['scene'],points=[dict(**p,ok=True,
                    physical_z=1000,wire_z=500,z_factor=2)for p in call['points']])
                return type(f.f.terrain).take(f.f.terrain,rid)
            return take(rid)
        f.f.terrain.take=ground
        from native_career_enhancements import enhance_profile
        f.profile=r.c.profile=enhance_profile(f.profile);f.skills.update_profile(f.profile)
        self.prime_wuji(f,r,e)
        r.boss['hp']=(hp,100000);r.boss['dingli']=(10000,10000)
        if kind is not None:
            r.boss['row']=copy.deepcopy(r.boss['row'])
            r.boss['row']['original_definition']['attributes']['enumNpcType']=kind
        draft=copy.deepcopy(f.store.state)
        draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp'])
        f.store._commit(draft)
        return f,r,e

    def prime_wuji(self,f,owner,e):
        start=f.clock()
        driver_fixture.DriverParentTests.prime(self,f,owner,e,18105001)
        f.route(18102001,902);driver_fixture.DriverParentTests.drain(self,f,owner,e)
        # 道生一剑组 0 原长 1200 毫秒，无迹读取系数为 1。
        f.clock.advance(max(0.,start+1.2-f.clock()))

    def public(self):
        f,w,e=driver_fixture.DriverParentTests.public(self)
        w.c.npcs.scene='d'*32;f.f.spawn()
        take=f.f.terrain.take
        def ground(rid):
            _,scene,points=next(c for c in f.f.terrain.calls if c[0]==rid)
            f.f.terrain.results[rid]=dict(scene=scene,points=[dict(**p,ok=True,physical_z=1000,wire_z=500)for p in points])
            return take(rid)
        f.f.terrain.take=ground
        return f,w,e

    def hit(self,f,r,e):
        original=bridge.quote_player;records=[]
        def observed(p,*args,**kwargs):
            result=original(p,*args,**kwargs)
            records.append((p,result));return result
        f.route(18114001,903);self.assertTrue(e.last_result['accepted'],e.last_result)
        with patch.object(bridge,'quote_player',side_effect=observed):
            attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e)
        self.assertEqual(len(records),1)
        self.assertEqual(records[0][0].actual_leaf,18115201)
        return records[0]

    def test_wuqu_restores_original_hp_scalars_and_no_direct_dingli_multiplier(self):
        f,r,e=self.ready();_,base=self.hit(f,r,e)
        f,r,e=self.ready(18114100);phase,enhanced=self.hit(f,r,e)
        operations=next(p['scalar_operations'] for p in e.profile['_career_enhancement']['plans'] if p['skill_id']==18115201)
        self.assertEqual([(op['row_id'],op['field']) for op in operations],[(18114101,n) for n in (4,5,6)])
        self.assertEqual(phase.math.damage_factor,1.)
        self.assertEqual(phase.math.dingli_factor,1.)
        self.assertEqual(enhanced['damage'],round(base['damage']*1.15))
        self.assertTrue(all(abs(op['value']-1.15)<1e-6 for op in operations))
        self.assertAlmostEqual(enhanced['hits'][0]['raw_damage']/base['hits'][0]['raw_damage'],1.15,places=3)

    def test_wuqu_extends_paid_weiming_reach_by_two_metres_for_two_point_five_seconds(self):
        from native_zhenwu_mechanics import WUJI_WEIMING_RANGE_STATUS
        for distance,expiry,accepted in ((450,-.001,True),(451,-.001,False),(450,0.,False),(250,0.,True)):
            with self.subTest(distance=distance,expiry=expiry):
                f,r,e=self.ready(18114100,50000)
                paid_at=f.clock()
                self.hit(f,r,e)
                lease=e.state['career_semantics']['0']['statuses'][WUJI_WEIMING_RANGE_STATUS]
                self.assertEqual(lease,dict(source=18114001,started=paid_at,until=paid_at+2.5))
                f.clock.advance(lease['until']-f.clock()+expiry)
                x,y,z,layer=f.f.terrain.point
                r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer))
                hp=r.boss['hp'][0]
                f.route(18103001,904)
                self.assertIs(e.last_result['accepted'],accepted,e.last_result)
                if accepted:
                    attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e)
                    self.assertLess(r.boss['hp'][0],hp)
                else:
                    self.assertEqual(e.last_result['reason'],'target_out_of_range')
                    self.assertNotIn(r._cd_key(18103001),r.cooldowns)
                    self.assertEqual(r.boss['hp'][0],hp)
                self.doCleanups()

    def test_floating_target_checked_before_cooldown_at_original_cast_limit(self):
        f,r,e=self.ready(hp=50000);x,y,z,layer=f.f.terrain.point
        before=r.boss['hp'];saved=f.store.path.read_bytes();yin=f.effect.powers[9]
        r.boss.update(physical=(x+1001,y,z,layer),wire=(x+1001,y,10,layer))
        f.route(18114001,903)
        self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=18114001,flow=903))
        self.assertNotIn(r._cd_key(18114001),r.cooldowns)
        self.assertEqual(f.effect.powers[9],yin)
        self.assertEqual(r.boss['hp'],before)
        self.assertEqual(f.store.path.read_bytes(),saved)
        r.boss.update(physical=(x+1000,y,z,layer),wire=(x+1000,y,10,layer))
        _,plan=self.hit(f,r,e)
        self.assertEqual(r.boss['hp'][0],before[0]-plan['damage'])
        self.assertEqual(f.effect.powers[9][0],yin[0]+10)

    def test_pojun_above_finisher_threshold_keeps_original_damage(self):
        base_f,base_r,base_e=self.ready(hp=20001,kind='ET_ELITE')
        _,base=self.hit(base_f,base_r,base_e)
        f,r,e=self.ready(18114300,20001,kind='ET_ELITE');phase,plan=self.hit(f,r,e)
        self.assertEqual(phase.math.damage_factor,1.)
        self.assertEqual(plan['damage'],base['damage'])
        self.assertFalse(plan['career_drinking']['current_force_critical'])
        self.assertFalse(plan['career_drinking']['base_threshold_selected'])
        self.assertEqual(plan['career_drinking']['description_operations'],())

    def test_pojun_surviving_npc_gets_local_six_metre_knockback_once(self):
        import native_career_target_motion_bridge as motion
        f,r,e=self.ready(18114300,hp=100000)
        before=r.boss['physical'];_,plan=self.hit(f,r,e)
        self.assertFalse(plan['killed'])
        service=motion._get(r,e).service
        lease=service.active[r.boss['actor']];path=lease['path']
        self.assertAlmostEqual(math.dist(before[:2],path.physical_path[-1][:2]),600)
        self.assertEqual(path.action['feature'],'wuji.pojun_knockback')
        self.assertIn('LOCAL',path.action['policy'])
        f.clock.advance(path.duration+.001);motion.tick(e,owner=r)
        self.assertAlmostEqual(math.dist(before[:2],r.boss['physical'][:2]),600)
        self.assertEqual(r.boss['hp'][0],100000-plan['damage'])
        saved=f.store.path.read_bytes();after=r.boss['physical']
        f.route(18114001,903)
        self.assertEqual(f.store.path.read_bytes(),saved)
        self.assertEqual(r.boss['physical'],after)

    def test_unchosen_pojun_does_not_gain_six_metre_knockback(self):
        f,r,e=self.ready(hp=100000);before=r.boss['physical']
        self.hit(f,r,e)
        self.assertEqual(r.boss['physical'],before)
        self.assertFalse([v for k,v in f.events if k=='career_target_motion_committed'])

    def test_pojun_knockback_revalidates_owned_npc_control_immunity(self):
        import native_career_target_motion_bridge as motion
        f,r,e=self.ready(18114300,hp=100000);r.boss['control_immune']=True
        before=r.boss['physical'];_,plan=self.hit(f,r,e)
        self.assertEqual(r.boss['physical'],before)
        self.assertEqual(r.boss['hp'][0],100000-plan['damage'])
        self.assertNotIn(r.boss['actor'],motion._get(r,e).service.active)
        result=next(v for k,v in f.events if k=='career_target_motion_committed')
        self.assertTrue(result['skipped'])

    def test_six_metre_rule_requires_wuji_root_feature_and_selected_pojun(self):
        import native_career_action_owner as actions
        import native_career_target_motion as motion
        from native_entry_runtime import _snapshot
        for group,root,feature in ((None,18114001,'wuji.pojun_knockback'),
                (18114300,18105001,'wuji.pojun_knockback'),(18114300,18114001,'foreign.knockback'),
                (18114300,18114001,'wuji.pojun_knockback')):
            with self.subTest(group=group,root=root,feature=feature):
                f,r,e=self.ready(group,hp=100000)
                ctx=_snapshot(r,dict(spell=0,observe_only=True))
                ctx.update(root=root,flow=904,generation=e.generation,ordinal=0,event_id='wuji-push-authority:904',
                    target=r.boss['actor'],target_generation=id(r.boss),target_is_player=False)
                action=dict(kind='control',control='knockback',seconds=2,source_root=root,target=r.boss['actor'],
                    feature=feature,distance_cm=600)
                source=actions.prepare_actions(r,e,[action],e.state,ctx,cooldowns=r.cooldowns)
                if group and root==18114001 and feature=='wuji.pojun_knockback':
                    self.assertEqual(motion.authorize_effect(r,e,source,[action],ctx).actions,(action,))
                else:
                    with self.assertRaisesRegex(motion.TargetMotionRejected,'selected LOCAL rule'):
                        motion.authorize_effect(r,e,source,[action],ctx)
                self.doCleanups()

    def test_pojun_elite_at_local_twenty_percent_gate_keeps_finisher_damage(self):
        f,r,e=self.ready(18114300,20000,kind='ET_ELITE');phase,plan=self.hit(f,r,e)
        self.assertEqual(phase.math.damage_factor,1.)
        self.assertTrue(plan['career_drinking']['current_force_critical'])
        self.assertTrue(all(h['critical']and not h['blocked']for h in plan['hits']))
        self.assertEqual(plan['career_drinking']['description_operations'][1]['arguments'],['TotalDamage','Mul','1','None','0'])
        self.assertFalse(plan['shenbing_drinking']['original_operands_retained'])

    def test_unchosen_pojun_does_not_gain_drinking_at_low_hp(self):
        f,r,e=self.ready(None,10000);_,plan=self.hit(f,r,e)
        self.assertNotIn('career_drinking',plan)

    def test_pojun_actual_elite_kill_recovers_hp_and_xp_once(self):
        f,r,e=self.ready(18114300,1,kind='ET_ELITE')
        draft=copy.deepcopy(f.store.state);maximum=draft.powers[0][1]
        draft.powers[0]=(maximum//2,maximum);draft.powers[4]=(0,draft.powers[4][1]);r._commit(draft)
        f.effect.powers.update(draft.powers)
        _,plan=self.hit(f,r,e)
        self.assertTrue(plan['killed'])
        self.assertEqual(f.store.state.powers[0],(maximum//2+maximum//10,maximum))
        self.assertEqual(f.store.state.powers[4][0],50)
        after=f.store.path.read_bytes();f.route(18114001,903)
        self.assertEqual(f.store.path.read_bytes(),after)

    def test_qisha_public_single_target_hits_anchor_only_and_returns_yin_once(self):
        for group,distance in((None,100),(18114200,0),(18114200,100),(18114200,500),(18114200,501)):
            with self.subTest(group=group,distance=distance):
                f,w,e=self.public()
                if group:
                    from native_knack_effects import expand_groups
                    e.profile['_knack_deco_groups']=[group];e.profile['deco_ids']=expand_groups([group])
                self.prime_wuji(f,w,e)
                selected=f.f.target();other=next(a for a in w.state['mobs']if a!=selected)
                center=w.state['mobs'][selected]['physical_position']
                w.state['mobs'][other]['physical_position']=(center[0]+distance,*center[1:])
                before={actor:(mob['hp'],mob['dingli'])for actor,mob in w.state['mobs'].items()}
                f.effect.powers[9]=(0,100)
                _,plan=self.hit(f,w,e)
                self.assertEqual(plan['target'],selected)
                self.assertTrue(plan['hits'][0]['hit']);self.assertGreater(plan['damage'],0)
                self.assertEqual(w.state['mobs'][selected]['hp'][0],before[selected][0][0]-plan['damage'])
                self.assertEqual((w.state['mobs'][other]['hp'],w.state['mobs'][other]['dingli']),before[other])
                self.assertEqual(f.effect.powers[9],(10,100))
                if group:
                    phases=[v for k,v in f.events if k=='career_description_phase_committed'and v['root']==18114001]
                    self.assertTrue(phases)
                    self.assertFalse(any(a.get('feature')=='wuji.qisha'for p in phases for a in p['unexecuted']))
                self.assertEqual(e.row(18115201)['selection']['range'],0)
                self.assertEqual(e.row(18114001)['selection']['distanceMax'],1000)
                after=copy.deepcopy(w.state);powers=copy.deepcopy(f.effect.powers);saved=w.store.path.read_bytes()
                f.route(18114001,903)
                self.assertEqual(w.state,after);self.assertEqual(f.effect.powers,powers)
                self.assertEqual(w.store.path.read_bytes(),saved)
                self.doCleanups()

    def test_qisha_single_target_keeps_original_thousand_cm_cast_boundary(self):
        f,r,e=self.ready(18114200,hp=50000);x,y,z,layer=f.f.terrain.point
        before=r.boss['hp'];saved=f.store.path.read_bytes();yin=f.effect.powers[9]
        r.boss.update(physical=(x+1001,y,z,layer),wire=(x+1001,y,10,layer))
        f.route(18114001,903)
        self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=18114001,flow=903))
        self.assertNotIn(r._cd_key(18114001),r.cooldowns)
        self.assertEqual(f.effect.powers[9],yin);self.assertEqual(r.boss['hp'],before)
        self.assertEqual(f.store.path.read_bytes(),saved)
        r.boss.update(physical=(x+1000,y,z,layer),wire=(x+1000,y,10,layer))
        _,plan=self.hit(f,r,e)
        self.assertTrue(plan['hits'][0]['hit']);self.assertGreater(plan['damage'],0)
        self.assertEqual(r.boss['hp'][0],before[0]-plan['damage'])
        self.assertEqual(f.effect.powers[9][0],yin[0]+10)
        self.assertEqual(e.row(18114001)['selection']['distanceMax'],1000)

    def test_qisha_local_npc_hp_damage_multiplier_is_applied_to_real_quote(self):
        base_f,base_r,base_e=self.ready()
        base_yin=base_f.effect.powers[9][0]
        _,base=self.hit(base_f,base_r,base_e)
        base_yin_gain=base_f.effect.powers[9][0]-base_yin
        f,r,e=self.ready(18114200)
        qisha_yin=f.effect.powers[9][0]
        phase,enhanced=self.hit(f,r,e)
        self.assertAlmostEqual(enhanced['damage'],base['damage']*2,delta=1)
        self.assertEqual(phase.math.hp_damage_factor,2.)
        self.assertEqual(f.effect.powers[9][0]-qisha_yin,base_yin_gain)

    def test_pojun_public_normal_npc_uses_original_damage_below_threshold(self):
        f,w,e=self.public()
        from native_knack_effects import expand_groups
        e.profile['_knack_deco_groups']=[18114300];e.profile['deco_ids']=expand_groups([18114300])
        self.prime_wuji(f,w,e)
        node=w.state['mobs'][f.f.target()];node['hp']=(20,112);w.entries[node['point_id']]['hp']=node['hp']
        _,plan=self.hit(f,w,e)
        self.assertFalse(plan['career_drinking']['current_force_critical'])
        self.assertEqual(plan['career_drinking']['description_operations'],())

    def test_qisha_nearby_npcs_never_receive_splash_across_geometry_and_generation_controls(self):
        from native_knack_effects import expand_groups
        for mode in('nearby','height','layer','new_generation','cast_reach'):
            with self.subTest(mode=mode):
                f,w,e=self.public();e.profile['_knack_deco_groups']=[18114200];e.profile['deco_ids']=expand_groups([18114200])
                self.prime_wuji(f,w,e)
                selected=f.f.target();other=next(a for a in w.state['mobs']if a!=selected);node=w.state['mobs'][other]
                center=w.state['mobs'][selected]['physical_position']
                node['physical_position']=(center[0]+100,*center[1:])
                if mode=='height':node['physical_position']=(center[0]+100,center[1],center[2]+301,center[3])
                elif mode=='layer':node['physical_position']=(*node['physical_position'][:3],center[3]+1)
                elif mode=='cast_reach':
                    x,y,z,layer=f.f.terrain.pos
                    w.state['mobs'][selected]['physical_position']=(x+900,y,z,layer)
                    node['physical_position']=(x+1001,y,z,layer)
                before=(node['hp'],node['dingli']);anchor_hp=w.state['mobs'][selected]['hp'][0]
                f.effect.powers[9]=(0,100);f.route(18114001,903)
                if mode=='new_generation':node['generation']+=1
                attack_fixture.ZhenwuAttackContractTests.settle(self,f,w,e)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertLess(w.state['mobs'][selected]['hp'][0],anchor_hp)
                self.assertEqual((w.state['mobs'][other]['hp'],w.state['mobs'][other]['dingli']),before)
                self.assertEqual(f.effect.powers[9],(10,100))
                self.doCleanups()


if __name__=='__main__':unittest.main()
