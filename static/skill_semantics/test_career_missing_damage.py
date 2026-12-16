"""Real typed request -> original Entry/phase/Store; no source hook mocks."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
import native_career_missing_damage as repair

class MissingDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
    def ready(self,career,group=None):
        profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
        if group:profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group])
        f=fixture.RouteCase(profile);self.addCleanup(f.close)
        if career in(1,2):
            x,y,z,layer=f.f.terrain.point
            f.r.boss.update(physical=(x+100,y,z,layer),wire=(x+100,y,10,layer))
        f.effect.powers[9]=(0,f.effect.powers[9][1])
        return f,f.r,f.skills.entry_skills
    def test_yuluo_two_real_inputs_use_original_positive_children_and_second_bonus(self):
        f,r,e=self.ready(1);source=copy.deepcopy(e.profile)
        with patch.object(f.store,'_commit',side_effect=OSError('Yuluo first input Store')):
            f.route(repair.YULUO,1001)
        self.assertEqual(f.effect.powers[9],(0,5))
        f.route(repair.YULUO,1001)
        self.assertTrue(e.last_result['accepted']);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[16113101])
        self.assertEqual(f.effect.powers[9],(1,5))
        cd=copy.deepcopy(r.cooldowns);r.accepted(f.skills.poll_replies());f.clock.advance(.861)
        f.route(repair.YULUO,1002);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[16113201]);self.assertEqual(r.cooldowns,cd)
        import native_career_phase_bridge as bridge
        original=bridge.quote_player;mods=[];plans=[]
        def capture(p,*args,**kwargs):
            result=original(p,*args,**kwargs);plans.append(result)
            if p is not None:mods.append((p.facts['ordinal'],p.math.damage_factor))
            return result
        with patch.object(bridge,'quote_player',side_effect=capture):f.drain()
        hits=[v for k,v in f.events if k=='dungeon_player_hit']
        self.assertEqual([h['resolved']for h in hits],[16113101,16113201]);self.assertTrue(all(h['damage']>0 for h in hits))
        self.assertIn((2,1.5),mods);self.assertEqual(plans[0]['hits'][0]['original_fields']['m_nLifeDamageValue'],7)
        self.assertEqual(e.profile,source);self.assertNotIn(16113101,e.profile['skills']);self.assertNotIn(16113201,e.profile['skills'])
        count=len(hits);f.route(repair.YULUO,1003)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),count)
        self.assertEqual(r.cooldowns,cd)
    def test_yuluo_selected_wuqu_original_gcd_allows_second_at600ms_not860(self):
        f,r,e=self.ready(1,16113100);f.route(repair.YULUO,1004);r.accepted(f.skills.poll_replies())
        self.assertAlmostEqual(e.state['status'][repair.NS]['ready_at'],100.6)
        f.clock.advance(.60001);f.route(repair.YULUO,1005)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'],16113201);f.drain()
        self.assertEqual(f.effect.powers[9][0],1)
    def test_yuluo_slow_first_payment_preserves_original_gcd_and_second_input_window(self):
        from skill_support import build_cast_failure
        for group,gcd in ((None,.86),(16113100,.6)):
            for elapsed,accepted in ((.1,False),(gcd-.01,False),(gcd,True),(2.99,True),(3.,False)):
                with self.subTest(group=group,elapsed=elapsed):
                    f,r,e=self.ready(1,group);commit=f.store._commit
                    def slow_save(draft):
                        if draft.travel['instance']['casts'][-1].endswith(':cost'):
                            f.clock.advance(2.45)
                        return commit(draft)
                    with patch.object(f.store,'_commit',side_effect=slow_save) as save:
                        f.route(repair.YULUO,1020)
                    self.assertEqual(save.call_count,2)
                    cost,hit=r.context['casts']
                    self.assertTrue(cost.endswith(':cost'))
                    self.assertEqual(hit,cost[:-4]+'1:16113101')
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                    installed=f.clock();cd=copy.deepcopy(r.cooldowns)
                    r.accepted(f.skills.poll_replies())
                    hits=[v['resolved']for k,v in f.events if k=='dungeon_player_hit']
                    self.assertEqual(hits,[16113101])
                    f.clock.now=installed+elapsed
                    before=e.generation,f.store.path.read_bytes()
                    packets=f.route(repair.YULUO,1021)
                    if accepted:
                        self.assertEqual((e.last_result['accepted'],e.last_result['flow']),(True,1021),e.last_result)
                        f.drain()
                        self.assertEqual([v['resolved']for k,v in f.events if k=='dungeon_player_hit'],[16113101,16113201])
                    else:
                        self.assertIn(build_cast_failure(repair.YULUO,1021),packets)
                        self.assertEqual((e.generation,f.store.path.read_bytes()),before)
                    self.assertEqual(f.effect.powers[9],(1,5))
                    self.assertEqual(r.cooldowns,cd)
                    self.doCleanups()
    def test_yuluo_clock_alone_cannot_skip_uncommitted_first_default(self):
        f,r,e=self.ready(1)
        # 首式已在付款回复内命中。只令命中保存失败，保留真实的已付款、未命中阶段。
        save=f.store._commit
        def fail_hit(draft):
            if f.effect.powers[9][0]==1:raise OSError('雨落首击待保存')
            save(draft)
        with patch.object(f.store,'_commit',side_effect=fail_hit):f.route(repair.YULUO,1006)
        self.assertTrue(e.last_result['accepted'])
        phase,=[q for q in e.issued.values()if q['kind']=='default'and q['skill']==16113101]
        self.assertFalse(phase.get('done'))
        self.assertTrue(any(k=='career_description_phase_exception'and v['retry']and v['error']=='雨落首击待保存'
                            for k,v in f.events))
        f.clock.advance(.9)
        self.assertFalse(repair.allows_recast(e,e.scope,repair.YULUO))
        before=r.store.path.read_bytes();out=f.route(repair.YULUO,1007)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out));self.assertEqual(r.store.path.read_bytes(),before)
    def test_jifeng_six_real_half_second_damage_ticks_and_rage_once_each(self):
        f,r,e=self.ready(2);before=copy.deepcopy(next(row for row in e.profile['resources']['rows']if row['id']==repair.JIFENG))
        times=[];original=f.emit
        def emit(kind,**fields):
            original(kind,**fields)
            if kind=='dungeon_player_hit'and fields.get('spell')==repair.JIFENG:times.append(f.clock())
        r.emit=emit;f.route(repair.JIFENG,1008)
        self.assertTrue(e.last_result['accepted']);self.assertEqual(len(e.pending['plan']['stages']),6)
        stage=e.pending['plan']['stages'][0];self.assertEqual(stage['row']['words'][24:26],[1,3])
        self.assertEqual(stage['row']['selection'],e.stage_row(repair.JIFENG,repair.JIFENG)['selection'])
        self.assertEqual(stage['row']['behaviorID'],before['behaviorID'])
        import native_career_phase_bridge as bridge
        original_quote=bridge.quote_player;plans=[]
        def quote(*args,**kwargs):
            plan=original_quote(*args,**kwargs);plans.append(plan);return plan
        with patch.object(bridge,'quote_player',side_effect=quote):f.drain()
        self.assertEqual(len(times),6);self.assertTrue(all(plan['damage']>0 for plan in plans))
        for a,b in zip(times,times[1:]):self.assertAlmostEqual(b-a,.5,places=3)
        for plan in plans:
            fields=plan['hits'][0]['original_fields'];self.assertEqual(fields['m_eLifeDamageType'],1);self.assertEqual(fields['m_nLifeDamageValue'],3)
            self.assertAlmostEqual(fields['m_fLifeDamageFactor'],.143,places=6)
        maximum=f.effect.powers[9][1];self.assertEqual(f.effect.powers[9][0],6*(maximum*2//100))
        self.assertEqual(next(row for row in e.profile['resources']['rows']if row['id']==repair.JIFENG),before)
    def test_jifeng_qisha_ten_real_ticks_progressive_damage_and_rage_once_each(self):
        f,r,e=self.ready(2,15304200);f.route(repair.JIFENG,1009)
        self.assertEqual(len(e.pending['plan']['stages']),10)
        import native_career_phase_bridge as bridge
        source=bridge.quote_player;factors=[]
        def quote(p,*args,**kwargs):
            if p is not None:factors.append((p.facts['ordinal'],p.math.damage_factor))
            return source(p,*args,**kwargs)
        with patch.object(bridge,'quote_player',side_effect=quote):f.drain()
        hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==repair.JIFENG]
        self.assertEqual(len(hits),10);self.assertTrue(all(h['damage']>0 for h in hits))
        self.assertEqual([n for n,_ in factors],list(range(1,11)));self.assertAlmostEqual(factors[-1][1],1.9)
        maximum=f.effect.powers[9][1];self.assertEqual(f.effect.powers[9][0],10*(maximum*2//100))
    def test_jifeng_failed_first_phase_store_replays_same_issued_default_without_double_rage(self):
        f,r,e=self.ready(2);f.route(repair.JIFENG,1010);raw=f.skills.poll_replies()
        before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('temporary exact Jifeng phase save failure')):
            self.assertEqual(r.accepted(raw),[])
        self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
        f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
        value=f.effect.powers[9];r.accepted(retry);self.assertEqual(f.effect.powers[9],value)
        self.assertEqual(value[0],value[1]*2//100)
    def test_jifeng_new_accepted_skill_cancels_old_channel_generation(self):
        from native_skill_cooldowns import binding

        f,r,e=self.ready(2);f.route(repair.JIFENG,1011);r.accepted(f.skills.poll_replies())
        next_skill=15305001
        cooldowns=f.c.fashion_summons.cooldowns
        ready=max(cooldowns.get((e.actor,g['id']),0.)for g in binding(next_skill)['groups'])
        f.clock.now=e.pending['next_at'];r.accepted(f.skills.poll_replies())
        self.assertLess(ready,e.pending['next_at'])
        f.clock.now=ready+.001
        f.route(next_skill,1012);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain()
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==repair.JIFENG]),2)

if __name__=='__main__':unittest.main()
