"""真实施放生成的本体路径：原单组消费者应到达地形裁剪后的终点。"""
import copy
import unittest
from unittest.mock import patch

import native_career_motion_owner as motion
from static.skill_semantics import test_career_driver_parent as driver
from static.skill_semantics.test_zhenwu_attack_contract import ZhenwuAttackContractTests
from static.skill_semantics.test_zhenwu_wuji_contract import WujiContractTests
from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
from static.movement.roll_path_consumer_model_20261103 import group_endpoint_indexes
from static.skill_semantics.test_career_motion_owner import CPU


class ComboMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver.DriverParentTests.setUpClass()

    def observe(self, proposals):
        original = motion.CareerMotionOwner.poll_prepare
        def poll(service, job):
            result = original(service, job)
            if result is not None and job.authority.root in (18103001,18114001):
                proposals.append(result)
            return result
        return patch.object(motion.CareerMotionOwner,'poll_prepare',poll)

    def endpoints(self, proposals):
        self.assertTrue(proposals)
        for p in proposals:
            a = p.job.authority
            with self.subTest(root=a.root,skill=a.skill,behavior=a.behavior,
                              wire=int.from_bytes(p.packet[12:16],'big')):
                self.assertEqual(len(p.job.points),4)
                event, = [ev for ev in motion._events(p.packet) if ev[0]==31 and ev[1]==0]
                points = [tuple(int.from_bytes(event[5+10*i+j:8+10*i+j],'big')
                                for j in (0,3,6)) for i in range(event[4])]
                index, = group_endpoint_indexes(len(points),1)
                self.assertEqual(points[index],p.path[-1][:3])
                self.assertEqual(len(points),2)
                self.assertEqual(CPU(p.packet[12:]).run(0x3BEFEF0),(0,len(p.packet)-12))
                self.assertFalse(p.state['status']['career_motion_issued']['arrival_verified'])

    def published(self,packets,proposals):
        from native_dungeon_packets import _cast_layout
        for p in proposals:
            a=p.job.authority;wire=int.from_bytes(p.packet[12:16],'big')
            expected,=[ev for ev in motion._events(p.packet) if ev[0]==31 and ev[1]==0]
            found=[]
            for raw in packets:
                if raw[4:8]!=bytes.fromhex('0000015f') or int.from_bytes(raw[12:16],'big')!=wire:
                    continue
                start=38+8*raw[32]
                if int.from_bytes(raw[start-5:start-3],'big')!=a.flow:continue
                _,_,end,tags=_cast_layout(raw)
                if 31 in tags:
                    self.assertEqual(tags.count(31),1)
                    self.assertEqual(raw[start:end].count(expected),1)
                    self.assertEqual(CPU(raw[12:]).run(0x3BEFEF0),(0,len(raw)-12))
                    found.append(expected)
            self.assertEqual(found,[expected],(a.skill,a.flow))

    def npc_chain(self, empowered=False):
        helper=ZhenwuAttackContractTests();helper.profile=driver.DriverParentTests.profile
        self.addCleanup(helper.doCleanups)
        f,r,e=helper.ready()
        r.boss['hp']=(1000000,1000000);r.boss['dingli']=(100000,100000)
        draft=copy.deepcopy(f.store.state)
        draft.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp']);f.store._commit(draft)
        if empowered:helper.arm(f,r,e)
        helper.set_distance(f,r,150)
        before=f.f.terrain.point;proposals=[];packets=[]
        with self.observe(proposals):
            for i in range(5):
                packets.extend(f.route(18103001,4100+i))
                self.assertTrue(e.last_result['accepted'],e.last_result)
                packets.extend(helper.settle(f,r,e))
                from native_changsheng_five_source import _rows
                eligible=_rows(e)[18103001].eligible_at
                f.clock.advance(max(0,eligible-f.clock()+.001))
        self.assertEqual({p.job.authority.skill for p in proposals},set(range(18103101,18103502,100)))
        self.assertEqual(f.f.terrain.point,before)
        self.assertLess(r.boss['hp'][0],1000000)
        self.endpoints(proposals)
        self.published(packets,proposals)

    def test_npc_plain_five_inputs_reach_each_validated_endpoint(self):
        self.npc_chain()

    def test_npc_empowered_five_inputs_reach_each_validated_endpoint(self):
        self.npc_chain(True)

    def player_chain(self,native=False):
        helper=PlayerWeimingTests();helper.setUp();self.addCleanup(helper.doCleanups);helper.duel()
        from static.world_mobs.test_world_mob_runtime import request
        if native:
            from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
            helper.a.call(lambda:helper.a.effect.powers.update({10:(3,3)}))
            helper.a.dispatch(arm_request(4199,0,helper.a.e.actor));helper.advance(1.1);helper.flush(2)
        before=helper.b.state()['hp'][0];proposals=[]
        with self.observe(proposals):
            for i in range(5):
                raw=request(18104001 if native else 18103001,4200+i,helper.b.e.actor,
                            actor=helper.a.e.actor,direction=0.)
                helper.a.dispatch(raw)
                self.assertTrue(helper.a.call(lambda:helper.a.e.last_result['accepted']),helper.a.events[-5:])
                helper.settle()
        wires={int.from_bytes(p.packet[12:16],'big') for p in proposals}
        self.assertEqual(wires,set(range(18104101 if native else 18103101,
                                        18104502 if native else 18103502,100)))
        self.assertLess(helper.b.state()['hp'][0],before)
        self.endpoints(proposals)
        self.published(helper.sent[helper.a.e.actor],proposals)

    def test_player_plain_five_inputs_reach_each_validated_endpoint(self):
        self.player_chain()

    def test_player_native_empowered_five_inputs_reach_each_validated_endpoint(self):
        self.player_chain(True)

    def test_wuji_paid_approach_reaches_selected_target(self):
        helper=WujiContractTests();helper.profile=driver.DriverParentTests.profile
        self.addCleanup(helper.doCleanups);f,r,e=helper.ready(hp=100000)
        proposals=[]
        with self.observe(proposals):helper.hit(f,r,e)
        self.endpoints(proposals)

    def test_player_wuji_reaches_target_then_pays_hit_reward_once(self):
        from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests
        helper=PlayerWujiTests();helper.setUp();self.addCleanup(helper.doCleanups)
        proposals=[]
        with self.observe(proposals):helper.test_actual_driver_knockup_allows_lead_then_single_damage_and_ten_yin()
        self.endpoints(proposals)
        self.published(helper.x.sent[helper.x.a.e.actor],proposals)

    def test_native_empowered_solo_npc_keeps_shadow_controls_and_body_endpoint(self):
        from static.skill_semantics.test_longshou_party_combat import SharedWeimingTargetTests
        helper=SharedWeimingTargetTests();helper.setUp();self.addCleanup(helper.doCleanups)
        proposals=[]
        with self.observe(proposals):helper.test_original_weiming_terminal_shadow_controls_solo_npc()
        self.assertEqual({int.from_bytes(p.packet[12:16],'big') for p in proposals},set(range(18104101,18104502,100)))
        self.endpoints(proposals)
        self.published(helper.sent[helper.a.e.actor],proposals)

    def test_weiming_keeps_middle_terrain_rejection_before_damage(self):
        helper=ZhenwuAttackContractTests();helper.profile=driver.DriverParentTests.profile
        self.addCleanup(helper.doCleanups);f,r,e=helper.ready();helper.set_distance(f,r,150)
        f.route(18103001,4300);hp=r.boss['hp'];saved=f.store.path.read_bytes()
        with patch.object(f.f.terrain,'take',return_value=None):
            r.accepted(f.skills.poll_replies())
        service=e._career_motion_bridge.service
        job,=service.jobs.values()
        answer=dict(scene=job.authority.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in job.points])
        answer['points'][1]['physical_z']+=81
        with patch.object(f.f.terrain,'take',return_value=answer):
            with self.assertRaisesRegex(motion.MotionRejected,'ground step'):service.poll_prepare(job)
        self.assertEqual(r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),saved)


if __name__=='__main__':
    unittest.main(verbosity=2)
