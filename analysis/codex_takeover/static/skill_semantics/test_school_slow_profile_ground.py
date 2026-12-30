"""真实破穴命中后，诀要刷新不能让待地形路径复用已失效的速度。"""
import copy
import unittest

from native_career_target_conditions import npc_speed, restrictions
from native_knack_effects import expand_groups
from static.skill_semantics import test_taibai_poxue_walk as walk_fixture
from static.skill_semantics import test_taibai_current_description as description_fixture
from static.skill_semantics import test_taibai_shared_debuffs as shared_fixture
from static.skill_semantics import test_school_slow_ground_deadline as ground_fixture
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol


class PrivateSlowProfileGroundTests(unittest.TestCase):
    setUpClass = classmethod(walk_fixture.PrivatePoxueWalkTests.setUpClass.__func__)
    ready = walk_fixture.PrivatePoxueWalkTests.ready
    cast = walk_fixture.PrivatePoxueWalkTests.cast
    pump = walk_fixture.PrivatePoxueWalkTests.pump
    walk = walk_fixture.PrivatePoxueWalkTests.walk
    hit = walk_fixture.PrivatePoxueWalkTests.hit

    def refresh(self, f, e, *, changed):
        profile = copy.deepcopy(e.profile)
        if changed:
            profile['_knack_deco_groups'] = [16112200]
            profile['deco_ids'] = expand_groups([16112200])
        f.skills.update_profile(profile)
        f.c.profile = profile
        f.profile = profile

    def test_changed_knack_rechecks_speed_before_accepting_old_ground(self):
        f, e = self.ready()
        self.hit(f, e, 6440)
        self.walk(f, e, answer=False)
        old = copy.deepcopy(f.r.pending_height)
        base = int(f.r.boss['row']['original_definition']['attributes']['nBattleSpeed'])
        self.assertEqual(old['speed'], int(base * .7))
        self.refresh(f, e, changed=True)
        self.assertEqual(npc_speed(f.r, e, f.r.boss['actor'], base), base)
        self.assertFalse(restrictions(e, f.r.boss['actor'])['deny_control_output'])
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertEqual(f.r.boss['walk_speed'], base)

    def test_identical_profile_keeps_valid_slow_ground(self):
        f, e = self.ready()
        self.hit(f, e, 6441)
        self.walk(f, e, answer=False)
        old = copy.deepcopy(f.r.pending_height)
        count = len(f.f.terrain.calls)
        self.refresh(f, e, changed=False)
        self.walk(f, e, answer=True)
        self.assertEqual(len(f.f.terrain.calls), count)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertEqual(f.r.boss['walk_speed'], old['speed'])
        self.assertTrue(restrictions(e, f.r.boss['actor'])['deny_control_output'])

    def test_changed_knack_stops_running_slow_at_current_position(self):
        from native_dungeon_units import position
        from native_dungeon_packets import build_npc_stop
        f, e = self.ready()
        self.hit(f, e, 6446)
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])
        f.clock.advance(.2)
        physical, wire = position(f.r.boss, f.clock())
        self.refresh(f, e, changed=True)
        self.assertIsNone(f.r.boss['step'])
        self.assertEqual(f.r.boss['physical'], physical)
        self.assertEqual(f.r.boss['wire'], wire)
        self.assertNotIn('taibai_poxue_until', f.r.boss)
        stop = build_npc_stop(f.r.boss['actor'], tuple(round(v) for v in wire[:3]) + (wire[3],), 0.)
        self.assertEqual(e._career_cleanup.count(stop), 1)
        self.walk(f, e, answer=True)
        base = int(f.r.boss['row']['original_definition']['attributes']['nBattleSpeed'])
        self.assertEqual(f.r.boss['walk_speed'], base)
        self.assertEqual(f.r.boss['step']['start'], physical)

    def test_replaced_private_target_does_not_reuse_old_slow_ground(self):
        f, e = self.ready()
        self.hit(f, e, 6442)
        self.walk(f, e, answer=False)
        old = copy.deepcopy(f.r.pending_height)
        f.r.boss = copy.deepcopy(f.r.boss)
        base = int(f.r.boss['row']['original_definition']['attributes']['nBattleSpeed'])
        self.walk(f, e, answer=True)
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertEqual(f.r.boss['walk_speed'], base)
        self.assertNotEqual(f.f.terrain.calls[-1]['id'], old['id'])

    def test_changed_speed_waits_for_new_ground_and_honors_rejection(self):
        f, e = self.ready()
        self.hit(f, e, 6443)
        self.walk(f, e, answer=False)
        old = copy.deepcopy(f.r.pending_height)
        f.f.terrain.complete()
        self.refresh(f, e, changed=True)
        self.walk(f, e, answer=False)
        new = copy.deepcopy(f.r.pending_height)
        self.assertIsNone(f.r.boss['step'])
        self.assertNotEqual(new['id'], old['id'])
        self.assertGreater(new['speed'], old['speed'])
        count = len(f.f.terrain.calls)
        self.walk(f, e, answer=False)
        self.assertEqual(f.r.pending_height['id'], new['id'])
        self.assertEqual(len(f.f.terrain.calls), count)
        f.f.terrain.complete(ok=False)
        self.walk(f, e, answer=False)
        self.assertIsNone(f.r.boss['step'])
        self.assertIsNone(f.r.pending_height)
        self.assertGreater(f.r.retry_height, f.clock())

    def test_profile_after_expiry_keeps_current_normal_walk(self):
        f, e = self.ready()
        until = self.hit(f, e, 6447)
        f.clock.advance(until - f.clock() + .01)
        self.walk(f, e, answer=True)
        step = copy.deepcopy(f.r.boss['step'])
        self.assertIsNotNone(step)
        base = int(f.r.boss['row']['original_definition']['attributes']['nBattleSpeed'])
        self.assertEqual(f.r.boss['walk_speed'], base)
        self.refresh(f, e, changed=True)
        self.assertEqual(f.r.boss['step'], step)

    def test_prepare_keeps_live_motion_and_install_cleans_only_once(self):
        from native_career_lifecycle import prepare_revoke, install_revoke, revoke
        f, e = self.ready()
        self.hit(f, e, 6448)
        self.walk(f, e, answer=True)
        before = copy.deepcopy((e.state, f.r.boss))
        disk = f.store.path.read_bytes()
        prepared = prepare_revoke(e, 'profile_changed', state=e.state,
                                  powers=f.effect.powers, at=f.clock())
        self.assertEqual((e.state, f.r.boss), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        e.state = prepared['state']
        packets = install_revoke(e, 'profile_changed', prepared)
        self.assertTrue(packets)
        self.assertIsNone(f.r.boss['step'])
        self.assertNotIn('taibai_poxue_until', f.r.boss)
        after = copy.deepcopy(f.r.boss)
        self.assertFalse(revoke(e, 'profile_changed'))
        self.assertEqual(f.r.boss, after)
        self.assertEqual(f.store.path.read_bytes(), disk)

    def test_profile_refresh_preserves_existing_forced_target_path(self):
        f, e = self.ready()
        self.hit(f, e, 6449)
        x, y, z, layer = f.r.boss['physical']
        wx, wy, wz, wl = f.r.boss['wire']
        # 仅验证既有聚拢path/wires路径的清理边界；不代替聚拢入口测试。
        step = dict(path=((x, y, z, layer), (x + 100, y, z, layer)),
                    wires=((wx, wy, wz, wl), (wx + 100, wy, wz, wl)),
                    begin=f.clock(), end_at=f.clock() + .3,
                    career_gather_direction=0., lengths=(100.,))
        f.r.boss['step'] = copy.deepcopy(step)
        self.refresh(f, e, changed=True)
        self.assertEqual(f.r.boss['step'], step)
        self.assertNotIn('taibai_poxue_until', f.r.boss)

    def test_profile_cleanup_does_not_modify_replacement_target(self):
        f, e = self.ready()
        self.hit(f, e, 6450)
        f.r.boss = copy.deepcopy(f.r.boss)
        before = copy.deepcopy(f.r.boss)
        self.refresh(f, e, changed=True)
        self.assertEqual(f.r.boss, before)

    def test_lethal_incoming_without_revoke_keeps_original_poxue_expiry(self):
        f, e = self.ready()
        until = self.hit(f, e, 6451)
        self.walk(f, e, answer=False)
        self.assertIsNotNone(f.r.pending_height)
        maximum = f.store.state.powers[0][1]
        description_fixture.CurrentDescriptionTests.powers(self, f, {0: (1, maximum)})
        description_fixture.CurrentDescriptionTests.attack(self, f, e)
        self.assertEqual(f.store.state.powers[0][0], 0)
        # 此原来袭入口只清施放队列，未调用减益撤销；不另加死亡清减益规则。
        self.assertEqual(f.r.boss['taibai_poxue_until'], until)
        row, = e.state['status']['career_target_conditions'].values()
        self.assertEqual(row['until'], until)
        # 原快照拒绝已死亡施法者；速度消费者不能继续使用其旧报价。
        self.assertEqual(npc_speed(f.r, e, f.r.boss['actor'], 300), 300)
        f.clock.advance(until - f.clock())
        self.assertEqual(npc_speed(f.r, e, f.r.boss['actor'], 300), 300)


class SharedSlowProfileGroundTests(ThreatProtocol, LongshouPartyCase):
    career_pair = (1, 1)
    expanded_config = True
    ready = shared_fixture.SharedTaibaiDebuffTests.ready
    speed = shared_fixture.SharedTaibaiDebuffTests.speed

    def check_refresh(self, owner):
        import native_taibai_mechanics as tb
        self.ready()
        self.prepare_skill_hit(tb.POXUE, 6444)
        self.flush(4)
        until = self.a.dungeon_state()['boss']['taibai_poxue_until']
        x, y, z, layer = self.a.dungeon_state()['boss']['physical']
        self.a.answer_heights = False
        def walk():
            r = self.a.c.dungeon
            packets = r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
            return copy.deepcopy((r.boss, r.pending_height)), packets
        (_, pending), _ = self.a.call(walk)
        self.assertIsNotNone(pending)
        query = copy.deepcopy(self.a.terrain_messages[-1])
        count = len(self.a.terrain_messages)
        def refresh():
            profile = copy.deepcopy(owner.e.profile)
            profile['_knack_deco_groups'] = [16112200]
            profile['deco_ids'] = expand_groups([16112200])
            owner.c.profile = profile
            owner.c.active[0].update_profile(profile)
        owner.call(refresh)
        self.assertEqual(self.speed(self.a), 210)
        self.assertEqual(self.speed(self.b), 210)
        self.assertEqual(self.a.dungeon_state()['boss']['taibai_poxue_until'], until)
        self.a.answer_heights = True
        self.a.call(lambda: self.a._terrain_command(query))
        (boss, pending_after), packets = self.a.call(walk)
        self.assertIsNotNone(boss['step'])
        self.assertIsNone(pending_after)
        self.assertTrue(packets)
        self.assertEqual(boss['walk_speed'], pending['speed'])
        self.assertEqual(len(self.a.terrain_messages), count + 1)
        self.now = until
        for member in (self.a, self.b):
            member.call(member.sample)
        self.assertEqual(self.speed(self.a), 300)
        self.assertEqual(self.speed(self.b), 300)

    def test_caster_refresh_keeps_committed_receiver_slow_and_deadline(self):
        self.check_refresh(self.b)

    def test_owner_refresh_keeps_teammate_committed_slow_and_deadline(self):
        self.check_refresh(self.a)


class PrivateHeguangProfileGroundTests(unittest.TestCase):
    setUpClass = classmethod(ground_fixture.PrivateHeguangGroundTests.setUpClass.__func__)
    ready = ground_fixture.PrivateHeguangGroundTests.ready
    arm = ground_fixture.PrivateHeguangGroundTests.arm
    settle = ground_fixture.PrivateHeguangGroundTests.settle
    next_phase = ground_fixture.PrivateHeguangGroundTests.next_phase
    walk = walk_fixture.PrivatePoxueWalkTests.walk

    def test_knack_refresh_keeps_committed_heguang_slow(self):
        f, r, e = self.ready()
        self.arm(f, r, e)
        f.route(18108001, 6445)
        self.assertTrue(e.last_result['accepted'])
        self.next_phase(f, r, e)
        until = r.boss['heguang_slow_until']
        self.walk(f, e, answer=False)
        pending = copy.deepcopy(r.pending_height)
        count = len(f.f.terrain.calls)
        profile = copy.deepcopy(e.profile)
        profile['_knack_deco_groups'] = [18108300]
        profile['deco_ids'] = expand_groups([18108300])
        f.skills.update_profile(profile)
        f.c.profile = profile
        self.walk(f, e, answer=True)
        self.assertIsNotNone(r.boss['step'])
        self.assertEqual(r.boss['walk_speed'], pending['speed'])
        self.assertEqual(r.boss['heguang_slow_until'], until)
        self.assertEqual(len(f.f.terrain.calls), count)


if __name__ == '__main__':
    unittest.main(verbosity=2)
