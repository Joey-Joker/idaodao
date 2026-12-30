"""太白当前文字：真实输入/原阶段/临时 Store，控制记录单独标为消费者测试。"""
from pathlib import Path
import copy,unittest
from unittest.mock import patch

from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics import test_career_area_owner as public_fixture
from native_entry_runtime import _snapshot
from native_knack_effects import expand_groups
import native_career_phase_bridge as phase
import native_career_self_conditions as self_conditions
import native_career_speed_owner as speed
import native_taibai_mechanics as taibai


class TaibaiLongzhuSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)

    def ready(self,group=None,*,sword=None,roles=False,miss=False):
        p=copy.deepcopy(self.profiles[1]);p['_description_semantics_enabled']=True
        p['_knack_deco_groups']=[]if group is None else[group]
        p['deco_ids']=[]if group is None else expand_groups([group])
        if miss:p['level']=73;p['fight'][37]=1000
        f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
        if sword is not None:f.effect.powers[9]=(sword,5)
        if miss:f.r.rng.seed(2)
        if roles:
            from native_roles import Roles
            f.c.role=dict(actor_id=e.actor,career=1)
            f.c.roles=Roles(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',
                Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
        return f,f.r,e

    def step(self,f):
        for q in f.f.terrain.calls:
            if q['id']not in f.f.terrain.results:
                f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,
                    physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
        packets=f.r.accepted(f.skills.poll_replies());f.clock.advance(.05);return packets

    def settle(self,f,e):
        packets=[]
        for _ in range(800):
            packets.extend(self.step(f))
            if not e.pending and not f.skills.pending:break
        self.assertFalse(e.pending)
        self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
        return packets

    def cast(self,f,e,root,flow=101):
        rows=[];original=phase.quote_player
        def capture(p,*args,**kw):
            q=original(p,*args,**kw);rows.append((p,q,args[2].stats,args[3].stats));return q
        with patch.object(phase,'quote_player',side_effect=capture):
            audit.route(f,root,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
            packets=self.settle(f,e)
        return rows,packets

    def last_packet(self,f,e):
        for _ in range(800):
            packets=f.skills.poll_replies()
            if any((e.authorize(p)or{}).get('last')and(e.authorize(p)or{}).get('kind')=='default'for p in packets):return packets
            f.r.accepted(packets);f.clock.advance(.05)
        self.fail('真实最后 DEFAULT 未发出')

    def facts(self,r,e):return self_conditions.facts(e,_snapshot(r,dict(spell=0,flow=0,target=0,observe_only=True)))
    def speeds(self,packets):return [speed.decode(p)['walk']for p in packets if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]

    def test_current_four_hearts_only_change_appearance_not_numeric_progress(self):
        from native_longzhu import normalize
        from native_growth_profile import compose_profile
        f,r,e=self.ready();state=copy.deepcopy(f.store.state);current=normalize({},1)
        for row in current['slots']:
            if row['teji_id']in(21100,21200,21300,21400):row['teji_id']+=1
        state.cultivation=dict(state.cultivation,longzhu=current)
        before=compose_profile(copy.deepcopy(self.profiles[1]),f.store.state)
        after=compose_profile(copy.deepcopy(self.profiles[1]),state)
        self.assertEqual(len(after['_longzhu_effects']),4)
        self.assertTrue(all(not x['attr_ids']and not x['deco_ids']and x['behavior_decorators']for x in after['_longzhu_effects']))
        self.assertEqual(before['fight'],after['fight']);self.assertEqual(before['deco_ids'],after['deco_ids'])

    def test_huifeng_actual_cast_adds410_to_each_defense_for_six_seconds(self):
        f,r,e=self.ready();base=r._player(f.f.terrain.point).stats;profile=copy.deepcopy(e.profile)
        audit.route(f,taibai.HUIFENG,101);self.assertTrue(e.last_result['accepted'],e.last_result)
        actual=r._player(f.f.terrain.point).stats
        self.assertEqual(actual.external_defense,base.external_defense+410)
        self.assertEqual(actual.internal_defense,base.internal_defense+410)
        self.assertEqual(actual.external_attack,base.external_attack);self.assertEqual(e.profile,profile)
        f.clock.advance(6);self.assertEqual(r._player(f.f.terrain.point).stats,base)

    def test_huifeng_defense_reduces_actual_original_npc_hp_damage(self):
        losses=[]
        for cast in(False,True):
            f,r,e=self.ready()
            if cast:audit.route(f,taibai.HUIFENG,101)
            r.rng.seed(1);hp=r.store.state.powers[0][0];r._attack(f.f.terrain.point)
            losses.append(hp-r.store.state.powers[0][0])
        self.assertGreater(losses[0],losses[1]);self.assertGreater(losses[1],0)

    def test_canglong_real_hit_sends750_and_original_tick_restores500(self):
        f,r,e=self.ready(roles=True);rows,packets=self.cast(f,e,taibai.CANGLONG)
        self.assertTrue(rows[-1][1]['damage']);self.assertEqual(self.speeds(packets),[750])
        lease=next(v for k,v in e.state['status']['career_effect_leases'].items()if k.endswith(':longzhu.speed'))
        self.assertAlmostEqual(lease['until']-rows[-1][0].facts['now'],5)
        f.clock.advance(lease['until']-f.clock());self.assertEqual(self.speeds(e.poll()),[500])
        self.assertFalse(self.speeds(e.poll()))

    def test_canglong_and_yuluo_actual_miss_grant_no_hit_effect(self):
        for root in(taibai.CANGLONG,taibai.YULUO):
            with self.subTest(root=root):
                f,r,e=self.ready(roles=True,miss=True);rows,packets=self.cast(f,e,root)
                self.assertTrue(rows);self.assertTrue(all(not q['hits'][0]['hit']for p,q,_,_ in rows))
                self.assertFalse(self.speeds(packets));self.assertFalse(e.state['status']['career_effect_leases'])

    def test_yuluo_real_hit_lowers_actual_npc_hit_rate_and_expires(self):
        f,r,e=self.ready();base=r._npc().stats.hit_rate;rows,_=self.cast(f,e,taibai.YULUO)
        self.assertTrue(rows[-1][1]['damage']);self.assertAlmostEqual(r._npc().stats.hit_rate,base-.15)
        lease=next(v for k,v in e.state['status']['career_effect_leases'].items()if k.endswith(':longzhu.hit_rate'))
        self.assertAlmostEqual(lease['until']-rows[-1][0].facts['now'],4)
        f.clock.advance(lease['until']-f.clock());self.assertEqual(r._npc().stats.hit_rate,base)

    def test_feiyan_completion_real_miss_still_debits12_once(self):
        f,r,e=self.ready(sword=1,miss=True);rows,_=self.cast(f,e,taibai.FEIYAN)
        self.assertTrue(all(not q['hits'][0]['hit']for p,q,_,_ in rows))
        self.assertEqual(r.boss['dingli'],(9988,10000))
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),2)

    def test_feiyan_completion_preserves_primary_debit_then_extra12(self):
        f,r,e=self.ready(sword=1);rows,_=self.cast(f,e,taibai.FEIYAN)
        final=rows[-1][1]['new_dingli'];self.assertEqual(r.boss['dingli'],(final[0]-12,final[1]))
        self.assertTrue(all(q['damage']>0 for p,q,_,_ in rows))

    def test_feiyan_changed_target_layer_never_fabricates_completion_damage(self):
        f,r,e=self.ready(sword=1);audit.route(f,taibai.FEIYAN,101);raw=self.last_packet(f,e)
        before=r.boss['dingli'];position=r.boss['physical'];r.boss['physical']=(*position[:3],position[3]+1)
        out=r.accepted(raw);self.assertTrue(out);self.assertEqual(r.boss['dingli'],before)
        errors=[v for k,v in f.events if k=='career_description_phase_exception']
        self.assertEqual(len(errors),1);self.assertEqual(errors[0]['error'],'Actual target fact is on another physical layer')

    def test_feiyan_last_store_failure_rolls_back_and_retry_never_double_debits(self):
        f,r,e=self.ready(sword=1);audit.route(f,taibai.FEIYAN,101);raw=self.last_packet(f,e)
        before=copy.deepcopy((e.state,r.boss,f.effect.powers,r.rng.getstate()));disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('太白末段临时Store失败')):self.assertEqual(r.accepted(raw),[])
        self.assertEqual((e.state,r.boss,f.effect.powers,r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
        f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw)
        rows=[];original=phase.quote_player
        def capture(*a,**kw):
            q=original(*a,**kw);rows.append(q);return q
        with patch.object(phase,'quote_player',side_effect=capture):r.accepted(retry)
        self.assertEqual(r.boss['dingli'][0],rows[-1]['new_dingli'][0]-12)
        after=copy.deepcopy((e.state,r.boss,f.effect.powers));r.accepted(raw)
        self.assertEqual((e.state,r.boss,f.effect.powers),after)

    def test_yanhui_real_npc_break_clear_keeps_zero_dp_and_costs_sword(self):
        f,r,e=self.ready(sword=3);maximum=f.effect.powers[3][1];f.effect.powers[3]=(1,maximum);r.rng.seed(1)
        r._attack(f.f.terrain.point);self.assertTrue(self.facts(r,e)['source_dingli_broken'])
        with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:
            audit.route(f,taibai.YANHUI,101);self.assertEqual(saves.call_count,1)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertFalse(self.facts(r,e)['source_dingli_broken'])
        self.assertEqual(f.effect.powers[3],(0,maximum));self.assertEqual(f.effect.powers[9],(0,5))
        self.assertEqual(e.state['status'][self_conditions.KEY]['cleared_by']['root'],taibai.YANHUI)

    def test_yanhui_empty_dp_without_npc_source_never_claims_break(self):
        f,r,e=self.ready();f.effect.powers[3]=(0,f.effect.powers[3][1])
        self.assertIsNone(self.facts(r,e)['source_dingli_broken']);audit.route(f,taibai.YANHUI,101)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertNotIn(self_conditions.KEY,e.state['status'])
        self.assertIsNone(self.facts(r,e)['source_dingli_broken'])

    def test_yanhui_qisha_has_no_speed_change_and_preserves_threat_request(self):
        f,r,e=self.ready(16112200,roles=True);audit.route(f,taibai.YANHUI,101)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertNotIn(speed.KEY,e.state['status'])
        self.assertEqual(self.speeds(f.outputs),[])
        deferred=[a for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())]
        threat=[a for a in deferred if a.get('kind')=='threat_modify_request']
        self.assertEqual(len(threat),1);self.assertFalse(threat[0]['executed'])
        f.clock.advance(3);self.assertEqual(self.speeds(e.poll()),[])

    def test_yanhui_failed_store_preserves_source_break_and_has_no_speed(self):
        f,r,e=self.ready(16112200,roles=True);f.effect.powers[3]=(1,f.effect.powers[3][1]);r.rng.seed(1)
        r._attack(f.f.terrain.point);self.assertTrue(self.facts(r,e)['source_dingli_broken'])
        before=copy.deepcopy((e.state,f.effect.powers,r.cooldowns,r.store.state));disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('燕回临时Store失败')):audit.route(f,taibai.YANHUI,101)
        self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,r.cooldowns,r.store.state),before)
        self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(self.speeds(f.outputs))
        audit.route(f,taibai.YANHUI,102);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(self.facts(r,e)['source_dingli_broken']);self.assertEqual(self.speeds(f.outputs),[])

    def test_yanhui_control_consumer_only_clears_supported_local_record_kinds(self):
        # 隔离控制记录验证消费者选择性；不是声称 NPC 已产生这些控制。
        import native_career_effects as effects
        for kind,clears in(('suppression',True),('airborne',True),('bind',False),('knockdown',False)):
            with self.subTest(kind=kind):
                f,r,e=self.ready();c=_snapshot(r,dict(spell=taibai.YANHUI,flow=0,target=0,observe_only=True))
                c.update(root=taibai.YANHUI,now=f.clock());e.scope=c['scope'];e.state=e.fresh_state(c['scope'])
                e.state['status']['career_controls']={str(e.actor):dict(control=kind,until=f.clock()+5,source=62105,scope=c['scope'])}
                action=dict(kind='clear_control',source_root=taibai.YANHUI,target=e.actor,kinds=['suppression','airborne'])
                result=effects.prepare(e,[action],e.state,c,cooldowns=r.cooldowns)
                self.assertEqual(str(e.actor)not in result.state['status']['career_controls'],clears)


class TaibaiFeiyanPublicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):public_fixture.ActualOwnerTests.setUpClass()
    def test_all_final_area_targets_retain_repeat_factor_and_each_receives12(self):
        from native_dungeon_damage import TYPE_WIRES
        for group,factor,count in((None,.25,2),(16122300,.1,4)):
            with self.subTest(group=group):
                h=public_fixture.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(1)
                p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[]if group is None else[group]
                p['deco_ids']=[]if group is None else expand_groups([group])
                for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
                f.c.profile=p;f.skills.update_profile(p)
                w.scene=f.c.npcs.scene='a'*32;w.state['scene']=w.scene
                for node in w.state['mobs'].values():node['scene']=w.scene
                f.effect.powers[9]=(1,5)
                draft=copy.deepcopy(w.store.state)
                for i in(0,1):draft.powers[i]=(p['powers'][i],p['powers'][i]);f.effect.powers[i]=draft.powers[i]
                w.store._commit(draft);f.route(taibai.WUHEN,101);self.assertTrue(e.last_result['accepted'],e.last_result)
                f.drain(f.c.fashion_summons.cooldowns[(e.actor,0)]-f.f.clock()+.05)
                rows=[];original=phase.quote_player
                def capture(p,*args,**kw):
                    q=original(p,*args,**kw)
                    if p.issued['ordinal']==count:rows.append((p,q))
                    return q
                with patch.object(phase,'quote_player',side_effect=capture):
                    f.route(taibai.FEIYAN,102);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(8)
                self.assertEqual(len(rows),len(w.state['mobs']));self.assertTrue(all(p.math.damage_factor==factor for p,q in rows))
                for p,q in rows:self.assertEqual(w.state['mobs'][q['target']]['dingli'][0],q['new_dingli'][0]-12)
                self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])


if __name__=='__main__':unittest.main(verbosity=2)
