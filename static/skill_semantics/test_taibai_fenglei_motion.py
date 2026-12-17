"""风雷穿目标的真实Entry、地形查询、临时Store和双连接回归。"""
import copy
import math
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FENGLEI, WUHEN
from native_career_cast_bridge import PRECAST_TOLERANCE
from static.skill_semantics import test_taibai_current_description as description
from static.skill_semantics import test_player_combat_taibai_fenglei as player
from static.skill_semantics import test_player_combat_weiming as weiming
from static.world_mobs.test_world_mob_runtime import request

# 客户端预输入容差对应的毫秒数。
margin = round(PRECAST_TOLERANCE * 1000)


class FengleiMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.CurrentDescriptionTests.setUpClass()
        cls.profiles = description.CurrentDescriptionTests.profiles

    ready = description.CurrentDescriptionTests.ready
    pump = description.CurrentDescriptionTests.pump
    cast = description.CurrentDescriptionTests.cast

    def player(self, **kwargs):
        fixture = player.FengleiPlayerTests()
        self.addCleanup(fixture.doCleanups)
        return fixture, fixture.ready(**kwargs)

    def paths(self, x, flow):
        from native_dungeon_packets import _cast_layout
        from common_motion_protocol import _one
        out = []
        for packet in x.sent[x.a.e.actor]:
            if (len(packet) < 46 or int.from_bytes(packet[4:8], 'big') != 0x15f
                    or int.from_bytes(packet[12:16], 'big') != FENGLEI
                    or int.from_bytes(packet[33+8*packet[32]:35+8*packet[32]], 'big') != flow):
                continue
            _, count_at, _, _ = _cast_layout(packet)
            offset = count_at+1
            for _ in range(packet[count_at]):
                tag = packet[offset]
                end = offset+3+18*packet[offset+2] if tag==37 else offset+2 if tag==13 else _one(packet,offset)
                event=packet[offset:end];offset=end
                if event[0] == 31:
                    points = [tuple(int.from_bytes(event[5+i*10+j:8+i*10+j], 'big')
                                    for j in (0, 3, 6)) for i in range(event[4])]
                    out.append(points)
        return out

    def test_npc_original_range_and_wuqu_pass_beyond_selected_target(self):
        for groups, distance in (((), 500), ((16107100,), 700)):
            with self.subTest(groups=groups):
                f, e = self.ready(groups)
                x, y, z, layer = f.f.terrain.point
                f.r.boss.update(physical=(x+distance,y,z,layer),wire=(x+distance,y,10,layer))
                hp = f.r.boss['hp'][0]
                self.cast(f,e,FENGLEI,6020)
                self.pump(f,1.)
                motion = e.state['status']['career_motion_issued']
                self.assertEqual(motion['endpoint'], (x+distance+150,y,10,layer))
                self.assertLess(f.r.boss['hp'][0],hp)
                self.assertFalse(motion['arrival_verified'])
                self.assertEqual(len(f.f.terrain.calls[-1]['points']),4)
                self.doCleanups()

    def test_npc_side_and_coincident_target_use_correct_pass_direction(self):
        for dx,dy in ((0,300),(-300,0),(180,240),(0,0)):
            with self.subTest(dx=dx,dy=dy):
                f,e=self.ready()
                x,y,z,layer=f.f.terrain.point
                f.r.boss.update(physical=(x+dx,y+dy,z,layer),wire=(x+dx,y+dy,10,layer))
                self.cast(f,e,FENGLEI,6021);self.pump(f,1.)
                direction=math.atan2(dy,dx)if dx or dy else 0
                self.assertEqual(e.state['status']['career_motion_issued']['endpoint'][:2],
                                 (round(x+dx+150*math.cos(direction)),round(y+dy+150*math.sin(direction))))
                self.doCleanups()

    def test_npc_wait_and_failed_damage_store_do_not_issue_then_retry_once(self):
        f,e=self.ready();hp=f.r.boss['hp'];self.cast(f,e,FENGLEI,6022)
        self.assertNotIn('career_motion_issued',e.state['status'])
        with patch.object(f.store,'_commit',side_effect=OSError('风雷主击写入暂缓')):
            self.pump(f,.2)
        self.assertEqual(f.r.boss['hp'],hp)
        self.assertNotIn('career_motion_issued',e.state['status'])
        self.pump(f,1.)
        self.assertLess(f.r.boss['hp'][0],hp[0])
        state=copy.deepcopy(e.state['status']['career_motion_receipts'])
        f.route(FENGLEI,6022);self.pump(f,.2)
        self.assertEqual(e.state['status']['career_motion_receipts'],state)

    def test_players_all_knacks_emit_one_two_point_path_and_damage(self):
        for group,reach in ((None,500),(16107100,700),(16107200,500),(16107300,500)):
            with self.subTest(group=group):
                fixture,x=self.player(group=group,distance=reach)
                raw=fixture.dispatch(x,6030);fixture.settled(x,6030)
                self.assertEqual(self.paths(x,6030),[[(x.a.x,x.a.y,1500),(x.b.x+150,x.b.y,1500)]])
                receipt=x.a.state()['entry']['status']['career_motion_receipts']
                paid=(x.a.state()['powers'][9],x.b.state()['hp'])
                x.a.dispatch(raw);x.flush(3)
                self.assertEqual((x.a.state()['powers'][9],x.b.state()['hp']),paid)
                self.assertEqual(x.a.state()['entry']['status']['career_motion_receipts'],receipt)
                self.assertEqual(len(self.paths(x,6030)),1)
                self.doCleanups()

    def test_empowered_wuqu_twelve_meter_range_reaches_beyond_target(self):
        fixture,x=self.player(distance=1200)
        x.a.dispatch(request(WUHEN,6031,0,actor=x.a.e.actor,direction=0.));x.flush(2)
        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0,until-x.now)+.01)
        fixture.dispatch(x,6032);fixture.settled(x,6032)
        self.assertEqual(self.paths(x,6032)[0][-1],(x.b.x+150,x.b.y,1500))
        self.assertNotIn('wuhen',x.a.state()['entry']['career_semantics']['1']['statuses'])

    def test_fenglei_groups_and_exact_followup_boundaries(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_skill_cooldowns import binding
        from native_taibai_mechanics import HUIFENG, POXUE, YANHUI
        from skill_support import build_cast_failure

        for empowered, group0 in ((False, 1000), (True, 500)):
            for follow, ms in ((HUIFENG, group0*4//5), (POXUE, group0), (YANHUI, 500)):
                with self.subTest(empowered=empowered, follow=follow):
                    f, e = self.ready()
                    if empowered:
                        self.cast(f, e, WUHEN, 6910)
                        self.pump(f, .4)
                    start = f.clock()
                    packets = self.cast(f, e, FENGLEI, 6911)
                    rows = [row for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269
                            for row in decode_cooldown(p)[1] if row.type == 0]
                    self.assertCountEqual(rows, [CooldownRow(0, 0, group0, group0), CooldownRow(0, 9, 500, 500)])
                    groups = f.r.c.fashion_summons.shared_group_sources
                    for row in rows:
                        self.assertEqual(groups[e.actor, row.id], (FENGLEI, start+row.total/1000, row.total))
                    own = binding(FENGLEI)['cd_id']
                    self.pump(f, .3)
                    self.assertEqual(f.r.cooldowns[own], start+6)
                    f.clock.now = start+(ms-margin-1)/1000
                    before = e.generation, f.store.path.read_bytes(), dict(groups)
                    self.assertIn(build_cast_failure(follow, 6912), f.route(follow, 6912))
                    self.assertIn('公共调息', e.last_result['reason'])
                    self.assertEqual((e.generation, f.store.path.read_bytes(), groups), before)
                    f.clock.now = start+(ms-margin)/1000
                    self.cast(f, e, follow, 6913)
                    self.assertEqual(f.r.cooldowns[own], start+6)
                    self.doCleanups()

    def test_fenglei_range_buff_and_counter_only_do_not_accelerate_followup(self):
        from native_taibai_mechanics import CANGLONG

        for source in (CANGLONG, WUHEN):
            f, e = self.ready((16122100,) if source == WUHEN else ())
            self.cast(f, e, source, 6920)
            if source == WUHEN:
                self.pump(f, 1.55)
                self.cast(f, e, WUHEN, 6921)
            self.pump(f, .55)
            start = f.clock()
            self.cast(f, e, FENGLEI, 6922)
            self.assertEqual(f.r.c.fashion_summons.shared_group_sources[e.actor, 0], (FENGLEI, start+1, 1000))
            self.doCleanups()

    def test_fenglei_payment_failure_and_replay_keep_group_deadlines(self):
        f, e = self.ready()
        self.cast(f, e, WUHEN, 6930)
        groups = f.r.c.fashion_summons.shared_group_sources
        original = dict(groups)
        f.clock.now = groups[e.actor, 0][1]-margin/1000-.001
        f.route(FENGLEI, 6931)
        self.assertIn('公共调息', e.last_result['reason'])
        f.clock.now = groups[e.actor, 0][1]
        with patch.object(f.store, '_commit', side_effect=OSError('风雷扣费失败')):
            f.route(FENGLEI, 6932)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual(groups, original)
        self.assertIn('wuhen', e.state['career_semantics']['1']['statuses'])
        paid = f.clock()
        self.cast(f, e, FENGLEI, 6933)
        self.assertEqual(groups[e.actor, 0], (FENGLEI, paid+.5, 500))
        written = dict(groups)
        self.pump(f, .2)
        f.route(FENGLEI, 6933)
        self.assertEqual(groups, written)
        self.assertEqual(f.effect.powers[9], (1, 5))

    def test_duel_fenglei_releases_huifeng_at_the_paid_boundary(self):
        from cooldown_protocol import decode_cooldown
        from native_taibai_mechanics import HUIFENG
        from skill_support import build_cast_failure

        for empowered, ms in ((False, 800), (True, 400)):
            _, x = self.player(distance=500)
            if empowered:
                x.a.dispatch(request(WUHEN, 6940, 0, actor=x.a.e.actor, direction=0.))
                x.advance(.4)
            paid = x.now
            out = x.a.dispatch(request(FENGLEI, 6941, x.b.e.actor, actor=x.a.e.actor, direction=0.))
            rows = [(row.id, row.total) for p in out if int.from_bytes(p[4:8], 'big') == 0x4269
                    for row in decode_cooldown(p)[1] if row.type == 0]
            self.assertCountEqual(rows, [(0, 500 if empowered else 1000), (9, 500)])
            x.flush(6)
            self.assertLess(x.b.state()['hp'][0], 800000)
            x.advance((ms-margin-1)/1000)
            out = x.a.dispatch(request(HUIFENG, 6942, 0, actor=x.a.e.actor, direction=0.))
            self.assertIn(build_cast_failure(HUIFENG, 6942), out)
            x.advance(paid+(ms-margin)/1000-x.now)
            x.a.dispatch(request(HUIFENG, 6943, 0, actor=x.a.e.actor, direction=0.))
            result = x.a.call(lambda: x.a.e.last_result)
            self.assertTrue(result['accepted'], result)
            self.assertEqual((result['flow'], result['spell']), (6943, HUIFENG))
            self.assertEqual(x.a.state()['cooldowns'][FENGLEI], paid+6)
            self.doCleanups()

    def test_waiting_ground_does_not_damage_or_duplicate_payment(self):
        fixture,x=self.player(group=None,distance=300,auto_ground=False)
        hp=x.b.state()['hp'];raw=fixture.dispatch(x,6033);x.flush(2)
        self.assertFalse(x.service.transfers.jobs)
        self.assertFalse(self.paths(x,6033))
        self.assertNotIn('1002', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertEqual(x.a.state()['powers'][9],(1,5))
        x.a.dispatch(raw);x.flush(2)
        self.assertEqual(x.a.state()['powers'][9],(1,5))
        weiming.PlayerWeimingTests.ground(x);x.flush(4)
        fixture.settled(x,6033)
        self.assertEqual(len(self.paths(x,6033)),1)

    def test_moving_player_requeries_ground_and_ignores_previous_endpoint(self):
        fixture,x=self.player(group=None,distance=300,auto_ground=False)
        fixture.dispatch(x,6034);x.flush(2)
        bridge=x.a.e._career_motion_bridge
        old=x.a.call(lambda:next(iter(bridge.service.jobs.values())))
        x.b.x+=100;x.b.call(x.b.sample);x.b.pump()
        weiming.PlayerWeimingTests.ground(x);x.flush(2)
        new=x.a.call(lambda:next(iter(bridge.service.jobs.values())))
        self.assertNotEqual(new.ticket,old.ticket)
        self.assertEqual(new.commit_deadline,old.commit_deadline)
        self.assertEqual(new.points[-1]['x'],x.b.x+150)
        self.assertFalse(self.paths(x,6034))
        weiming.PlayerWeimingTests.ground(x);x.flush(4);fixture.settled(x,6034)
        self.assertEqual(self.paths(x,6034)[0][-1],(x.b.x+150,x.b.y,1500))

    def test_blocked_ground_never_issues_path_or_damage(self):
        fixture,x=self.player(group=None,distance=300,auto_ground=False)
        hp=x.b.state()['hp'];fixture.dispatch(x,6035);x.flush(2)
        def block():
            job=next(iter(x.a.e._career_motion_bridge.service.jobs.values()))
            query=x.a.terrain.waiting[job.ticket][1]
            self.assertTrue(x.a.terrain.receive(dict(query,kind='npc_height_result',points=[
                dict(p,ok=False)for p in query['points']])))
        x.a.call(block);x.flush(3)
        self.assertNotIn('1002', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))
        x.advance(4.)
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertFalse(self.paths(x,6035))
        self.assertFalse(x.service.transfers.jobs)

    def test_changed_source_or_target_rejects_old_ground_without_hit(self):
        for change in ('source_drift','source_height','target_range','target_moved_and_hp','timeout','duel_end'):
            with self.subTest(change=change):
                fixture,x=self.player(group=None,distance=300,auto_ground=False)
                fixture.dispatch(x,6040);x.flush(2)
                bridge=x.a.e._career_motion_bridge
                old=x.a.call(lambda:next(iter(bridge.service.jobs.values())))
                if change=='source_drift':
                    x.a.x-=61;x.a.call(x.a.sample);x.a.call(x.a.c.fashion_youyu.publish_current)
                elif change=='source_height':
                    x.a.call(lambda:x.a.sample(height=81));x.a.call(x.a.c.fashion_youyu.publish_current)
                elif change=='target_range':
                    x.b.x=x.a.x+501;x.b.call(x.b.sample);x.b.pump()
                elif change=='target_moved_and_hp':
                    def hurt():
                        draft=copy.deepcopy(x.b.store.state)
                        draft.powers[0]=(draft.powers[0][0]-1,draft.powers[0][1])
                        x.b.store._commit(draft);x.b.effect.powers[0]=draft.powers[0]
                        x.b.c.fashion_youyu.publish_current()
                    x.b.call(hurt)
                    x.b.x+=100;x.b.call(x.b.sample);x.b.pump()
                elif change=='timeout':x.now=old.commit_deadline+.01
                else:x.a.call(lambda:x.service.relations.finish(x.a.c.player_combat.lease,'fixture_end'))
                hp=x.b.state()['hp']
                x.a.call(lambda:x.a.terrain.receive(dict(kind='npc_height_result',request_id=old.ticket,
                    scene=old.authority.scope[2],actor=str(old.authority.scope[0]),map_id=old.authority.scope[1],
                    points=[dict(q,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for q in old.points])))
                x.flush(3)
                self.assertEqual(x.b.state()['hp'],hp)
                self.assertFalse(self.paths(x,6040))
                self.assertFalse(x.service.transfers.jobs)
                self.assertFalse(bridge.service.jobs)
                self.doCleanups()

    def test_failed_target_requery_restores_relation_and_does_not_hit(self):
        fixture,x=self.player(group=None,distance=300,auto_ground=False)
        fixture.dispatch(x,6041);x.flush(2)
        bridge=x.a.e._career_motion_bridge
        old=x.a.call(lambda:next(iter(bridge.service.jobs.values())))
        relation=old.target.relation
        grants=set(relation.service.grants)
        hp=x.b.state()['hp']
        x.b.x+=100;x.b.call(x.b.sample);x.b.pump()
        with patch.object(x.a.terrain,'request',return_value=None):
            x.flush(2)
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertFalse(self.paths(x,6041))
        self.assertFalse(x.service.transfers.jobs)
        self.assertFalse(bridge.service.jobs)
        self.assertFalse(set(relation.service.grants)-grants)
        self.assertIs(x.a.c.player_combat.relations[x.b.e.actor],relation)

    def test_target_disconnect_during_ground_wait_never_issues_or_damages(self):
        fixture,x=self.player(group=None,distance=300,auto_ground=False)
        fixture.dispatch(x,6042);x.flush(2)
        bridge=x.a.e._career_motion_bridge
        old=x.a.call(lambda:next(iter(bridge.service.jobs.values())))
        target_path=x.b.store.path
        x.b.close();saved=target_path.read_bytes()
        x.a.call(lambda:x.a.terrain.receive(dict(kind='npc_height_result',request_id=old.ticket,
            scene=old.authority.scope[2],actor=str(old.authority.scope[0]),map_id=old.authority.scope[1],
            points=[dict(q,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for q in old.points])))
        for _ in range(3):x.sent[x.a.e.actor].extend(x.a.pump())
        self.assertEqual(target_path.read_bytes(),saved)
        self.assertFalse(self.paths(x,6042))
        self.assertFalse(x.service.transfers.jobs)
        self.assertFalse(bridge.service.jobs)

    def test_receiver_retry_keeps_exactly_one_motion_and_one_hit(self):
        fixture,x=self.player(group=None,distance=300)
        hp=x.b.state()['hp']
        with patch.object(x.b.store,'_commit',side_effect=OSError('风雷受方写入暂缓')):
            raw=fixture.dispatch(x,6036);x.advance(.9);x.flush(3)
            self.assertEqual(x.b.state()['hp'],hp)
        fixture.settled(x,6036)
        after=x.b.state()['hp'];self.assertLess(after[0],hp[0])
        self.assertEqual(len(self.paths(x,6036)),1)
        x.a.dispatch(raw);x.flush(3)
        self.assertEqual(x.b.state()['hp'],after)
        self.assertEqual(len(self.paths(x,6036)),1)

    def test_low_air_250_cm_path_starts_in_air_and_ends_beyond_target_on_ground(self):
        from static.skill_semantics.test_native_air_fact import ZhenwuCloudBodyTests
        fixture,x=self.player(group=None,distance=300)
        ZhenwuCloudBodyTests.prove_height(self,x,FENGLEI,250)
        fixture.dispatch(x,6037);fixture.settled(x,6037)
        path,=self.paths(x,6037)
        self.assertEqual(path,[(x.a.x,x.a.y,1625),(x.b.x+150,x.b.y,1500)])
        self.assertEqual(x.a.state()['entry']['status']['career_motion_issued']['low_airborne_height_cm'],250)


if __name__=='__main__':
    unittest.main()
