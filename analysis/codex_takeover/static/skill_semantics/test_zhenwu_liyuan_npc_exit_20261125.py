"""离渊 NPC 离阵与解控来源窄复现；仅由主线程串行执行。

离阵合同：真实共享 NPC 被队友已付费大喝击退，且击退自己的控制已经
到期后，离渊不能仅凭原四秒期限继续压制阵外目标。拒绝地形的对照例
保留相同技能来源，但 NPC 不离阵，压制和阵末浮空应继续生效。

解控来源边界：真实击水僵直存于 DungeonControl，离渊属于该 owner 的
ESCAPES；下面只刻画其既有清除行为，不把它冒称为 career_controls
忽略 states 的复现。NPC 击水没有生成带原控制类别的自身通用记录，
其“僵直”也没有已证实的原压制/浮空枚举，故该泛化疑点仍证据不足。
膝撞禁跳作为另一真实 NPC 入伤状态，验证离渊没有清除全部负面状态。

源码证据（以函数定位为准）：
* description_lua_audit.json:3493：脱离压制/击飞，控制范围内目标。
* native_zhenwu_mechanics.py:_cast/_tick/evaluate：四秒剩余时长范围控制，
  tick 只再次选取阵内目标，阵末也按原阵心选取。
* native_career_effects.py:prepare 控制分支：until=max(新期限,旧期限)；
  clear_control 分支对普通记录没有按 action.states 筛选。
* native_longshou_party_combat.py:apply_npc_patch：共享控制期限取 max。
* native_shaolin_mechanics.py:evaluate HEAR 命中分支；
  native_career_target_motion.py:authorize_effect/_shaolin_hear_knockback：
  真实大喝控制是允许移动共享 NPC 的来源，300cm 为既有 LOCAL 规则。
* native_dungeon_control.py:prepare/installed/accepted：真实击水安装僵直；
  仅成功付费的 ESCAPES 清除 stagger，膝撞 no_jump 不由真武离渊清除。
* native_player_combat_control.py:clear_action/_covers：真人控制另有
  来源凭据与状态筛选，不能手填记录替代这些来源。
"""
import copy
import math
import unittest

from static.skill_semantics import test_longshou_party_entry as entry_fixture
from static.skill_semantics import test_longshou_party_combat as combat_fixture
from static.skill_semantics import test_zhenwu_document_control_contract as document_fixture
from native_dungeon_units import position
from native_career_target_conditions import restrictions


class LiyuanNpcExitTests(entry_fixture.LongshouPartyCase):
    career_pair=(0,6)
    steady_boss=combat_fixture.SharedDriverTests.steady_boss
    launches=combat_fixture.SharedLiyuanTests.launches

    def start_array(self):
        for client in (self.a,self.b):
            def enable():
                client.c.profile['_description_semantics_enabled']=True
                client.e.update_profile(client.c.profile)
            client.call(enable)
        self.enter_pair();actor=self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.a,self.a.at(round(x),round(y-350),layer))
        self.record(self.b,self.b.at(round(x),round(y-200),layer));self.flush(3)
        raw=entry_fixture.skill_request(18106001,9250,0,actor=self.a.role['actor_id'],direction=math.pi/2)
        self.record(self.a,self.a.dispatch(raw))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-10:])
        self.advance(.2);self.flush(4)
        area=self.a.call(lambda:copy.deepcopy(self.a.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        npc=self.a.dungeon_state()['boss']
        self.assertTrue(self.a.call(lambda:self.a.e.controlled(actor)))
        self.assertEqual(npc['career_control_until'],area['until'])
        self.assertEqual(self.launches(actor),[[],[]])
        return actor,area,npc

    def hear(self,actor,*,deny_ground=False):
        self.b.answer_heights=not deny_ground
        raw=entry_fixture.skill_request(11010000,9251,actor,actor=self.b.role['actor_id'])
        self.record(self.b,self.b.dispatch(raw))
        answered=False
        for _ in range(50):
            if deny_ground and not answered:
                queries=[message['payload'] for message in self.b.terrain_messages
                    if message['type']=='npc_height_query'
                    and message['payload']['points'][0]['key'].startswith('career-npc:')]
                if queries:
                    query=queries[-1]
                    rejected=dict(kind='npc_height_result',request_id=query['request_id'],scene=query['scene'],
                        actor=query['actor'],map_id=query['map_id'],
                        points=[dict(point,ok=False) for point in query['points']])
                    self.assertTrue(self.b.call(lambda:self.b.terrain.receive(rejected)))
                    answered=True
            self.advance(.05);self.flush(3)
            controls=self.b.call(lambda:copy.deepcopy((self.b.e.state or {}).get('status',{}).get('career_controls',{})))
            control=controls.get(str(actor))
            moves=[value for kind,value in self.a.events
                if kind=='career_target_motion_committed'and value['target']==actor and not value['skipped']]
            rejected=[value for kind,value in self.b.events if kind=='career_target_motion_unexecuted']
            if control and (rejected if deny_ground else moves):break
        else:self.fail(('真实大喝控制/地形事务未完成',self.a.events[-12:],self.b.events[-12:]))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.assertTrue(self.b.call(lambda:self.b.c.dungeon.casts[(11010000,9251)]['charged']))
        self.assertEqual((control['source'],control['control']),(11010000,'knockback'))
        if deny_ground:
            self.assertTrue(answered);self.assertEqual(moves,[])
        else:
            self.assertEqual(len(moves),1)
            self.assertEqual(moves[0]['handled'],['control_area'])
            path=self.a.dungeon_state()['boss']['step']
            self.assertIsNotNone(path)
            self.assertAlmostEqual(math.dist(path['path'][0][:2],path['path'][-1][:2]),300,delta=1)
        return control['until']

    def test_paid_teammate_hear_exit_releases_pressure_before_array_expiry(self):
        actor,area,before=self.start_array()
        push_until=self.hear(actor)
        # 等真实击退控制和后续一次离渊 tick 结束，排除“大喝自身仍在控制”。
        observe_at=max(push_until+.05,area['until']-.35)
        self.assertLess(observe_at,area['until'])
        self.advance(max(0,observe_at-self.now));self.flush(5)
        physical=self.a.call(lambda:position(self.a.c.dungeon.boss,self.now)[0])
        self.assertGreater(math.dist(physical[:3],area['position'][:3]),400)
        self.assertEqual(physical[3],area['position'][3])
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        pressure=self.a.call(lambda:self.a.e.controlled(actor))
        self.assertFalse(self.a.call(lambda:restrictions(self.a.e,actor)['deny_qinggong']))
        npc_lock=self.now<self.a.dungeon_state()['boss'].get('career_control_until',0)
        next_tick=self.a.call(lambda:self.a.e.state['career_semantics']['0']['statuses']['liyuan_area']['next_tick'])
        self.assertGreater(next_tick,area['until']-1)
        self.assertEqual(self.launches(actor),[[],[]])
        self.advance(area['until']+.1-self.now);self.flush(6)
        self.assertFalse(self.a.call(lambda:self.a.e.controlled(actor)))
        self.assertEqual(self.launches(actor),[[],[]])
        self.assertEqual((pressure,npc_lock),(False,False),
            f'NPC 已由真实大喝移出原阵，且大喝控制已到期，仍保留离渊锁：{(pressure,npc_lock)}')

    def test_refused_hear_ground_keeps_inside_pressure_and_array_end_knockup(self):
        actor,area,before=self.start_array()
        push_until=self.hear(actor,deny_ground=True)
        observe_at=max(push_until+.05,area['until']-.35)
        self.assertLess(observe_at,area['until'])
        self.advance(max(0,observe_at-self.now));self.flush(5)
        physical=self.a.call(lambda:position(self.a.c.dungeon.boss,self.now)[0])
        self.assertEqual(physical,before['physical'])
        self.assertLess(math.dist(physical[:3],area['position'][:3]),400)
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertTrue(self.a.call(lambda:self.a.e.controlled(actor)))
        self.assertTrue(self.a.call(lambda:restrictions(self.a.e,actor)['deny_qinggong']))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.advance(area['until']+.1-self.now);self.flush(6)
        a,b=self.launches(actor)
        self.assertEqual(len(a),1);self.assertEqual(a,b)
        self.assertGreater(self.a.dungeon_state()['boss']['career_airborne_until'],self.now)


class LiyuanNpcCleanseSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document_fixture.ZhenwuDocumentControlContractTests.setUpClass()

    def test_paid_liyuan_clears_actual_water_stagger_via_document_owner(self):
        helper=document_fixture.ZhenwuDocumentControlContractTests();self.addCleanup(helper.doCleanups)
        x,r,e=helper.ready();helper.water(x,r)
        control=r.document_control
        self.assertEqual(control.label,'击水僵直')
        installed=[value for kind,value in x.events if kind=='dungeon_control_installed']
        self.assertEqual(installed[-1]['spell'],66611)
        self.assertGreater(control.stagger_until,x.clock())
        self.assertTrue(e.controlled(e.actor))
        # 实际来源是话本控制，不能据此声称通用 career_controls 误清已复现。
        self.assertNotIn(str(e.actor),e.state['status']['career_controls'])
        original_until=control.stagger_until
        helper.cast(x,r,e,flow=9260)
        self.assertLess(x.clock(),original_until)
        self.assertTrue(r.casts[(18106001,9260)]['charged'])
        self.assertEqual(control.stagger_until,0)
        self.assertFalse(e.controlled(e.actor))
        self.assertIn('liyuan_area',e.state['career_semantics']['0']['statuses'])

    def test_paid_liyuan_preserves_actual_knee_no_jump(self):
        from static.dungeons import test_document_control as npc_fixture
        from native_zhenwu_shadow import CareerPuppet
        helper=npc_fixture.ActualCareerControlTests();self.addCleanup(helper.doCleanups)
        x=helper.case(0,1);r=x.r;e=x.skills.entry_skills
        document_fixture.ZhenwuDocumentControlContractTests.position(self,x,x.f.terrain.point)
        x.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),x.emit)
        self.assertTrue(x.c.shadow.on_ground_sample(x.movement))
        option=next(row for row in r._phase_attack_choices()if row['skill_id']==62805)
        job=dict(root=62805,index=0,open=False,cooldown_ms=option['cooldown_ms'],
            next_skill_index=0,stages=option['stages'])
        r.boss['battle_sequence']=job
        r._open_boss_stage(r.boss,job,x.f.terrain.point,x.clock())
        x.clock.advance(option['stages'][0]['cast_ms']/1000+.001);r.rng.seed(1)
        self.assertTrue(r._attack(x.f.terrain.point))
        installed=[value for kind,value in x.events if kind=='dungeon_control_installed']
        self.assertIn(installed[-1]['spell'],(62805,62806))
        original_until=r.document_control.no_jump_until
        self.assertGreater(original_until,x.clock())
        self.assertIsNotNone(r.document_control.reject_cast(1101091))
        document_fixture.ZhenwuDocumentControlContractTests.cast(self,x,r,e,flow=9261)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertTrue(r.casts[(18106001,9261)]['charged'])
        self.assertLess(x.clock(),original_until)
        self.assertEqual(r.document_control.no_jump_until,original_until)
        self.assertIsNotNone(r.document_control.reject_cast(1101091))


if __name__=='__main__':unittest.main(verbosity=2)
