"""啄君眸玩家实际输入、受方效果与存档重试。"""
import copy
import struct
import unittest
from unittest.mock import patch

from native_player_combat_shendao_zhuo import ROOT, tag
from native_player_combat_skills import HEGUANG
from native_dungeon_damage import player_from_profile
from skill_support import build_cast_failure
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request


class ZhuoPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = session.PlayerCombatSessionTests()
        self.x.setUp(careers=(8, 0), resource9=(100, None))
        self.addCleanup(self.x.doCleanups)
        self.x.duel()
        a = self.x.a
        def accurate():
            profile = copy.deepcopy(a.c.profile)
            profile['fight'][37] = 100000
            return a.c.sync_shenbing_profile(profile)
        for packet in a.call(accurate):
            a.send(packet)
        self.x.flush(2)

    def cast(self, flow=6201):
        x = self.x
        raw = request(ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.advance(.9)
        x.flush(5)
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{ROOT}:{flow}:')]
        self.assertEqual(len(jobs), 1, x.a.events[-12:])
        job = jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        return raw, job

    def test_hit_blinds_movement_and_skills_then_restores_and_breaks_armor(self):
        x = self.x
        a, b = x.a, x.b
        before = b.state()
        _, job = self.cast()
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(b.state()['hp'][0], before['hp'][0])
        self.assertEqual(a.state()['powers'][9][0], 50)
        state = b.state()['entry']
        blind = state['status']['career_controls'][str(b.e.actor)]
        self.assertEqual(blind['control'], 'blind')
        self.assertAlmostEqual(blind['until'], job.ack.value['plan']['quoted_at'] + 3)
        lease = state['status']['career_effect_leases'][tag(b.e.actor)]
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .9})
        base = b.call(lambda: player_from_profile(b.e.profile, b.e.actor))
        self.assertAlmostEqual(b.call(lambda: b.e.modify_combatant(base)).stats.external_defense,
                               base.stats.external_defense * .9)
        self.assertIn(build_cast_failure(HEGUANG, 6202), b.dispatch(request(HEGUANG, 6202, a.e.actor, actor=b.e.actor)))
        point = struct.pack('>iiiB', b.x + 100, b.y, 1500, 0)
        move = struct.pack('>i', 1) + point + struct.pack('>IBfIiB', 2, 0, 0., 200, 0, 0)
        position = b.call(lambda: b.c.movement.position)
        for mid, body in ((4, move), (0xc, point)):
            self.assertTrue(any(p[4:8] == b'\0\0\0\x07' for p in b.request(mid, body)))
            self.assertEqual(b.call(lambda: b.c.movement.position), position)
        x.advance(3.01)
        self.assertEqual(b.request(0xc, point), [])
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
        x.advance(max(0, lease['until'] - x.now + .01))
        self.assertEqual(b.call(lambda: b.e.modify_combatant(base)).stats.external_defense, base.stats.external_defense)

    def test_receiver_save_failure_and_replay_preserve_one_damage_and_lifetime(self):
        x = self.x
        a, b = x.a, x.b
        before = b.state()
        raw = request(ROOT, 6210, b.e.actor, actor=a.e.actor)
        a.dispatch(raw)
        with patch.object(b.store, '_commit', side_effect=OSError('啄君眸受方存档失败')) as save:
            x.advance(.9)
            x.flush(5)
            save.assert_called()
            self.assertEqual(b.state()['hp'], before['hp'])
            self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
            self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
        x.advance(.3)
        x.flush(6)
        committed = b.state()
        self.assertLess(committed['hp'][0], before['hp'][0])
        a.dispatch(raw)
        x.advance(.2)
        x.flush(3)
        self.assertEqual(b.state()['hp'], committed['hp'])
        self.assertEqual(b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)],
                         committed['entry']['status']['career_effect_leases'][tag(b.e.actor)])
        self.assertEqual(a.state()['powers'][9][0], 50)

    def test_actual_miss_does_not_blind_or_break_armor(self):
        x = self.x
        a, b = x.a, x.b
        def inaccurate():
            profile = copy.deepcopy(a.c.profile)
            profile['fight'][37] = 0
            return a.c.sync_shenbing_profile(profile)
        for packet in a.call(inaccurate):
            a.send(packet)
        x.flush(2)
        _, job = self.cast()
        self.assertFalse(job.ack.value['hit'])
        self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))

    def test_superarmor_resists_blind_but_keeps_damage_and_armor_break(self):
        x = self.x
        b = x.b
        def armor():
            state = copy.deepcopy(b.e.state)
            state.setdefault('status', {}).setdefault('career_effect_leases', {})['zhuo_test_armor'] = dict(
                target=b.e.actor, until=x.now + 30, scope=tuple(b.e.scope), kind='superarmor', modifiers={})
            b.e.state = state
        b.call(armor)
        before = b.state()['hp'][0]
        _, job = self.cast()
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(b.state()['hp'][0], before)
        self.assertIn(tag(b.e.actor), b.state()['entry']['status']['career_effect_leases'])
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))

    def test_distance_controls_duration_and_original_twenty_five_meter_limit(self):
        x = self.x
        a, b = x.a, x.b
        for index, (distance, seconds) in enumerate(((1000, 3), (1001, 2.999), (1500, 2.5), (2500, 1.5))):
            with self.subTest(distance=distance):
                b.x, b.y = a.x + distance, a.y
                b.call(b.sample)
                x.flush(2)
                a.call(lambda: a.effect.powers.update({9: (100, 100)}))
                _, job = self.cast(6260 + index)
                row = b.state()['entry']['status']['career_controls'][str(b.e.actor)]
                self.assertAlmostEqual(row['until'], job.ack.value['plan']['quoted_at'] + seconds)
                x.advance(29)
        b.x = a.x + 2501
        b.call(b.sample)
        x.flush(2)
        before = a.state()['powers'][9]
        packets = a.dispatch(request(ROOT, 6265, b.e.actor, actor=a.e.actor))
        self.assertIn(build_cast_failure(ROOT, 6265), packets)
        self.assertEqual(a.state()['powers'][9], before)

    def test_failed_cast_store_can_retry_same_input_without_double_cost(self):
        x = self.x
        a, b = x.a, x.b
        before = b.state()['hp']
        raw = request(ROOT, 6270, b.e.actor, actor=a.e.actor)
        with patch.object(a.store, '_commit', side_effect=OSError('啄君眸起手存档失败')) as save:
            a.dispatch(raw)
            x.flush(2)
            save.assert_called()
            self.assertEqual(a.state()['powers'][9][0], 100)
            self.assertEqual(b.state()['hp'], before)
        a.dispatch(raw)
        x.advance(.9)
        x.flush(5)
        self.assertEqual(a.state()['powers'][9][0], 50)
        self.assertLess(b.state()['hp'][0], before[0])

    def test_zhuo_can_interrupt_own_windfire_after_shared_cooldown(self):
        x = self.x
        a = x.a
        a.dispatch(request(19130001, 6275, 0, actor=a.e.actor))
        x.flush(2)
        self.assertTrue(a.call(lambda: a.e.last_result.get('accepted')), a.events[-12:])
        x.advance(1.2)
        _, job = self.cast(6276)
        self.assertTrue(job.ack.value['hit'])
        self.assertNotIn('fenghuo', a.state()['entry']['career_semantics']['8']['statuses'])

    def test_wuqu_and_qisha_player_inputs_apply_selected_costs(self):
        from native_career_enhancements import enhance_profile
        from native_knack_effects import expand_groups
        x = self.x
        a, b = x.a, x.b
        for index, group in enumerate((19112100, 19112200)):
            with self.subTest(group=group):
                def select():
                    profile = copy.deepcopy(a.c.profile)
                    old = expand_groups(profile['_knack_deco_groups'])
                    profile['_knack_deco_groups'] = [group]
                    profile['deco_ids'] = sorted(set(profile['deco_ids']) - set(old) | set(expand_groups([group])))
                    if '_shenbing_entry' in profile:
                        profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
                    profile = enhance_profile(profile)
                    a.c.profile = profile
                    a.c.active[0].update_profile(profile)
                    a.effect.powers[9] = (100, 100)
                a.call(select)
                x.flush(2)
                cast_at = x.now
                _, job = self.cast(6280 + index)
                self.assertTrue(job.ack.value['hit'])
                self.assertEqual(a.state()['powers'][9][0], 100)
                self.assertAlmostEqual(a.state()['cooldowns'][ROOT], cast_at + (28 if group == 19112100 else 13))
                if group == 19112200:
                    self.assertNotIn('zhuo_team', a.state()['entry']['career_semantics']['8']['statuses'])
                    self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
                    self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
                else:
                    self.assertIn(tag(b.e.actor), b.state()['entry']['status']['career_effect_leases'])
                x.advance(29)

    def test_pojun_player_anchor_hits_npc_at_five_meters_and_excludes_farther_npc(self):
        from native_career_enhancements import enhance_profile
        from native_knack_effects import expand_groups
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        a, b = x.a, x.b
        def select():
            profile = copy.deepcopy(a.c.profile)
            profile['_knack_deco_groups'] = [19112300]
            profile['deco_ids'] = sorted(set(profile['deco_ids']) | set(expand_groups([19112300])))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile = enhance_profile(profile)
            a.c.profile = profile
            a.c.active[0].update_profile(profile)
        a.call(select)
        b.x, b.y = a.x + 2500, a.y
        b.call(b.sample)
        x.flush(3)
        mobs = WujiAreaTests.spawn(self, ((b.x + 500, 3000), (b.x + 501, 3000)), hp=1000000)
        before = b.state()['hp']
        raw = request(ROOT, 6285, b.e.actor, actor=a.e.actor)
        a.dispatch(raw)
        with patch.object(a.store, '_commit', side_effect=OSError('啄君眸混合结算源方存档失败')) as save:
            x.advance(.9)
            x.flush(15)
            save.assert_called()
            self.assertEqual(a.state()['mobs']['mobs'][mobs['1']]['hp'][0], 1000000)
        committed = b.state()
        self.assertLess(committed['hp'][0], before[0], a.events[-25:])
        x.advance(.3)
        x.flush(15)
        self.assertEqual(b.state()['hp'], committed['hp'])
        self.assertEqual(b.state()['entry']['status']['career_effect_leases'][tag(b.e.actor)],
                         committed['entry']['status']['career_effect_leases'][tag(b.e.actor)])
        self.assertLess(b.state()['hp'][0], before[0], a.events[-25:])
        state = a.state()['mobs']['mobs']
        self.assertLess(state[mobs['1']]['hp'][0], 1000000, a.events[-25:])
        self.assertEqual(state[mobs['2']]['hp'][0], 1000000)
        self.assertEqual(a.state()['powers'][9][0], 50)
        after = copy.deepcopy(state)
        a.dispatch(raw)
        x.flush(5)
        self.assertEqual(a.state()['mobs']['mobs'], after)


    def ready_npc_anchor(self, *, anchor_distance=1000, player_offset=500):
        from native_career_enhancements import enhance_profile
        from native_knack_effects import expand_groups
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        a, b = x.a, x.b
        def select():
            profile = copy.deepcopy(a.c.profile)
            profile['_knack_deco_groups'] = [19112300]
            profile['deco_ids'] = sorted(set(profile['deco_ids']) | set(expand_groups([19112300])))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile = enhance_profile(profile)
            a.c.profile = profile
            a.c.active[0].update_profile(profile)
        a.call(select)
        center = a.x + anchor_distance
        b.x, b.y = center + player_offset, a.y
        b.call(b.sample)
        x.flush(3)
        mobs = WujiAreaTests.spawn(self, ((center - 300, 3000), (center, 3000),
                                        (center + 500, 3000), (center + 501, 3000)), hp=1000000)
        return mobs, request(ROOT, 6290, mobs['2'], actor=a.e.actor)

    def test_pojun_npc_anchor_hits_neighbor_player_and_preserves_main_blind(self):
        mobs, raw = self.ready_npc_anchor(anchor_distance=2500)
        x = self.x
        a, b = x.a, x.b
        before = b.state()['hp']
        a.dispatch(raw)
        x.advance(.9)
        x.flush(15)
        self.assertLess(b.state()['hp'][0], before[0], a.events[-25:])
        self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
        state = a.state()['mobs']['mobs']
        for index in ('1', '2', '3'):
            self.assertLess(state[mobs[index]]['hp'][0], 1000000)
        self.assertEqual(state[mobs['4']]['hp'][0], 1000000)
        controls = a.state()['entry']['status']['career_controls']
        self.assertEqual(controls[str(mobs['2'])]['control'], 'blind')
        for index in ('1', '3'):
            self.assertNotIn(str(mobs[index]), controls)
        self.assertEqual(a.state()['powers'][9][0], 50)
        after = copy.deepcopy(state)
        hp = b.state()['hp']
        a.dispatch(raw)
        x.flush(5)
        self.assertEqual(a.state()['mobs']['mobs'], after)
        self.assertEqual(b.state()['hp'], hp)


    def test_npc_anchor_receiver_and_source_store_retry_commit_each_target_once(self):
        mobs, raw = self.ready_npc_anchor()
        x = self.x
        a, b = x.a, x.b
        before = b.state()['hp']
        a.dispatch(raw)
        with patch.object(b.store, '_commit', side_effect=OSError('NPC邻敌玩家保存失败')) as save:
            x.advance(.9)
            x.flush(15)
            save.assert_called()
            self.assertEqual(b.state()['hp'], before)
            self.assertTrue(all(m['hp'][0] == 1000000 for m in a.state()['mobs']['mobs'].values()))
        with patch.object(a.store, '_commit', side_effect=OSError('NPC主击源方保存失败')) as save:
            x.advance(.3)
            x.flush(15)
            save.assert_called()
            self.assertTrue(all(m['hp'][0] == 1000000 for m in a.state()['mobs']['mobs'].values()))
            self.assertNotIn(str(mobs['2']), a.state()['entry']['status'].get('career_controls', {}))
        committed = b.state()['hp']
        self.assertLess(committed[0], before[0])
        x.advance(.6)
        x.flush(15)
        self.assertEqual(b.state()['hp'], committed)
        state = a.state()
        self.assertLess(state['mobs']['mobs'][mobs['2']]['hp'][0], 1000000)
        self.assertEqual(state['entry']['status']['career_controls'][str(mobs['2'])]['control'], 'blind')
        self.assertEqual(state['powers'][9][0], 50)
        a.dispatch(raw)
        x.flush(5)
        self.assertEqual(a.state()['mobs'], state['mobs'])
        self.assertEqual(b.state()['hp'], committed)
        self.assertIsNone(a.call(lambda: a.c.player_combat.zhenwu_area))

    def test_npc_anchor_keeps_distinct_primary_and_neighbor_coefficients(self):
        import native_career_image_damage as damage
        from native_career_support_damage_source import eagle_source
        from native_career_additional_owner import _coefficient_row
        from native_dungeon_damage import _raw_node

        mobs, raw = self.ready_npc_anchor()
        x = self.x
        a = x.a
        primary = _raw_node(eagle_source())['fields']
        neighbor = a.call(lambda: _raw_node(_coefficient_row(a.e, ROOT, 19170201))['fields'])
        self.assertNotEqual(primary, neighbor)
        quoted = []
        original = damage.quote_player
        def observe(phase, owner, skill, caster, target, **kwargs):
            if kwargs['root'] == ROOT:
                quoted.append((target.actor_id, copy.deepcopy(caster.skill_catalog['nodes'][str(ROOT)]['fields'])))
            return original(phase, owner, skill, caster, target, **kwargs)
        with patch.object(damage, 'quote_player', side_effect=observe):
            a.dispatch(raw)
            x.advance(.9)
            x.flush(15)
        self.assertEqual({actor for actor, _ in quoted}, {mobs['1'], mobs['2'], mobs['3']})
        for actor, fields in quoted:
            self.assertEqual(fields, primary if actor == mobs['2'] else neighbor)
        self.assertFalse([event for event in a.events if event[0] == 'career_description_phase_exception'])

    def test_npc_anchor_five_meter_player_boundary_and_original_cast_reach(self):
        mobs, raw = self.ready_npc_anchor(player_offset=501)
        x = self.x
        a, b = x.a, x.b
        before = b.state()['hp']
        a.dispatch(raw)
        x.advance(.9)
        x.flush(12)
        self.assertEqual(b.state()['hp'], before)
        self.assertLess(a.state()['mobs']['mobs'][mobs['2']]['hp'][0], 1000000)
        x.advance(29)
        def outside():
            a.effect.powers[9] = (100, 100)
            node = a.c.world_mobs.state['mobs'][mobs['2']]
            node['physical_position'] = (a.x + 2501, a.y, 3000, 0)
            node['wire_position'] = (a.x + 2501, a.y, 1500, 0)
        a.call(outside)
        before = a.state()
        packets = a.dispatch(request(ROOT, 6291, mobs['2'], actor=a.e.actor))
        self.assertIn(build_cast_failure(ROOT, 6291), packets)
        self.assertEqual(a.state()['powers'][9], before['powers'][9])
        self.assertEqual(a.state()['mobs'], before['mobs'])
        def another_layer():
            node = a.c.world_mobs.state['mobs'][mobs['2']]
            node['physical_position'] = (a.x + 1000, a.y, 3000, 1)
            node['wire_position'] = (a.x + 1000, a.y, 1500, 1)
        a.call(another_layer)
        before = a.state()
        packets = a.dispatch(request(ROOT, 6292, mobs['2'], actor=a.e.actor))
        self.assertIn(build_cast_failure(ROOT, 6292), packets)
        self.assertEqual(a.state()['powers'][9], before['powers'][9])
        self.assertEqual(a.state()['mobs'], before['mobs'])

    def test_npc_anchor_native_rid_unions_use_the_locked_target(self):
        mobs, _ = self.ready_npc_anchor()
        x = self.x
        a, b = x.a, x.b
        for kind in (1, 5):
            with self.subTest(target_type=kind):
                before = b.state()['hp'][0]
                a.call(lambda: a.effect.powers.update({9: (100, 100)}))
                raw = request(ROOT, 6293 + kind, 0, actor=a.e.actor,
                              target_type=kind, target_raw=struct.pack('>Q', mobs['2']))
                a.dispatch(raw)
                x.advance(.9)
                x.flush(15)
                self.assertLess(b.state()['hp'][0], before, a.events[-15:])
                self.assertEqual(a.state()['powers'][9][0], 50)
                self.assertEqual(a.state()['entry']['status']['career_controls'][str(mobs['2'])]['control'], 'blind')
                x.advance(29)

    def test_npc_anchor_replaced_generation_cannot_hit_new_spawn_or_player(self):
        mobs, raw = self.ready_npc_anchor()
        x = self.x
        a, b = x.a, x.b
        before = b.state()['hp']
        a.dispatch(raw)
        def replace_spawn():
            a.c.world_mobs.state['mobs'][mobs['2']]['generation'] += 1
        a.call(replace_spawn)
        x.advance(.9)
        x.flush(15)
        self.assertEqual(b.state()['hp'], before)
        self.assertTrue(all(m['hp'][0] == 1000000 for m in a.state()['mobs']['mobs'].values()))
        self.assertFalse([job for job in x.service.transfers.jobs.values()
                          if job.request.key.startswith('shendao-zhuo:') and job.target_committed])


from static.skill_semantics.test_shendao_yingji_players import YingjiFixture


class ZhuoPojunPlayerTests(YingjiFixture):
    groups = (19112300,)

    def ready_zhuo(self):
        self.a.x = self.b.x + 1000
        self.c.x = self.a.x + 500
        self.d.x = self.a.x - 300
        self.far.x = self.a.x + 501
        self.behind.x = self.b.x - 100
        self.ally.x = self.a.x + 100
        for owner in self.owners:
            owner.y = self.b.y
            owner.call(owner.sample)
        self.flush(3, extra=self.extra)
        def resource():
            self.b.effect.powers[9] = (100, 100)
            self.b.c.fashion_youyu.publish_current()
        self.b.call(resource)
        before = {owner: owner.state() for owner in self.owners}
        raw = request(ROOT, 6251, self.a.e.actor, actor=self.b.e.actor, direction=0.)
        return before, raw

    def test_selected_player_and_five_meter_neighbors_hit_once(self):
        before, raw = self.ready_zhuo()
        self.b.dispatch(raw)
        self.flush(2, extra=self.extra)
        self.advance(.9, extra=self.extra)
        self.flush(30, extra=self.extra)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-20:])
        jobs = [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith('shendao-zhuo:') and job.target_committed]
        self.assertEqual(len(jobs), 3, self.b.events[-25:])
        for owner in self.enemies:
            self.assertLess(owner.state()['hp'][0], before[owner]['hp'][0])
        for owner in (self.ally, self.far, self.behind):
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])
        self.assertIn(tag(self.a.e.actor), self.a.state()['entry']['status']['career_effect_leases'])
        for owner in (self.c, self.d):
            self.assertNotIn(tag(owner.e.actor), owner.state()['entry']['status'].get('career_effect_leases', {}))
            self.assertIsNone(owner.call(lambda owner=owner: getattr(owner.e, '_player_shendao_zhuo_blind', None)))
        self.assertEqual(self.b.state()['powers'][9][0], 50)
        after = {owner: owner.state()['hp'] for owner in self.owners}
        self.b.dispatch(raw)
        self.flush(5, extra=self.extra)
        self.assertEqual({owner: owner.state()['hp'] for owner in self.owners}, after)
        self.assertFalse([event for event in self.b.events if event[0] == 'career_description_phase_exception'])

    def test_neighbor_store_and_source_completion_retry_keep_committed_targets(self):
        before, raw = self.ready_zhuo()
        self.b.dispatch(raw)
        with patch.object(self.c.store, '_commit', side_effect=OSError('啄君眸邻敌存档失败')) as save:
            self.flush(2, extra=self.extra)
            self.advance(.9, extra=self.extra)
            self.flush(30, extra=self.extra)
            save.assert_called()
            self.assertEqual(self.c.state()['hp'], before[self.c]['hp'])
        primary = self.a.state()['hp']
        lease = self.a.state()['entry']['status']['career_effect_leases'][tag(self.a.e.actor)]
        with patch.object(self.b.store, '_commit', side_effect=OSError('啄君眸源方末段存档失败')) as save:
            self.advance(.3, extra=self.extra)
            self.flush(30, extra=self.extra)
            save.assert_called()
        self.advance(.6, extra=self.extra)
        self.flush(30, extra=self.extra)
        self.assertEqual(self.a.state()['hp'], primary)
        self.assertEqual(self.a.state()['entry']['status']['career_effect_leases'][tag(self.a.e.actor)], lease)
        for owner in (self.c, self.d):
            self.assertLess(owner.state()['hp'][0], before[owner]['hp'][0])
        self.assertEqual(self.b.state()['powers'][9][0], 50)
        self.assertIsNone(self.b.call(lambda: self.b.c.player_combat.zhenwu_area))

    def test_twenty_five_meter_player_anchor_hits_player_neighbors_at_five_meters(self):
        before, raw = self.ready_zhuo()
        self.a.x = self.b.x + 2500
        self.c.x = self.a.x + 500
        self.d.x = self.a.x - 300
        self.far.x = self.a.x + 501
        self.ally.x = self.a.x + 100
        for owner in self.owners:
            owner.call(owner.sample)
        self.flush(3, extra=self.extra)
        self.b.dispatch(raw)
        self.flush(2, extra=self.extra)
        self.advance(.9, extra=self.extra)
        self.flush(30, extra=self.extra)
        for owner in self.enemies:
            self.assertLess(owner.state()['hp'][0], before[owner]['hp'][0], self.b.events[-25:])
        for owner in (self.ally, self.far, self.behind):
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])
        self.assertEqual(self.b.state()['powers'][9][0], 50)
        after = {owner: owner.state()['hp'] for owner in self.owners}
        self.b.dispatch(raw)
        self.flush(5, extra=self.extra)
        self.assertEqual({owner: owner.state()['hp'] for owner in self.owners}, after)

    def test_no_selected_target_is_rejected_before_cost(self):
        from skill_support import build_cast_failure

        before, _ = self.ready_zhuo()
        packets = self.b.dispatch(request(ROOT, 6252, 0, actor=self.b.e.actor))
        self.flush(3, extra=self.extra)
        self.assertIn(build_cast_failure(ROOT, 6252), packets)
        self.assertEqual(self.b.state()['powers'], before[self.b]['powers'])
        self.assertEqual(self.b.state()['cooldowns'], before[self.b]['cooldowns'])
        for owner in self.enemies:
            self.assertEqual(owner.state()['hp'], before[owner]['hp'])


class ZhuoNpcControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.dungeons import test_document_control as fixture
        fixture.ActualCareerControlTests.setUpClass()

    def test_pojun_area_survives_real_water_stagger_at_cast(self):
        from static.dungeons import test_document_control as fixture
        from static.skill_semantics.test_zhenwu_document_control_contract import ZhenwuDocumentControlContractTests
        from static.skill_semantics.test_shendao_description_contract import ShendaoDescriptionTests
        from static.skill_semantics.test_shendao_flaw_production import FlawProductionTests
        import native_career_primary_batch as primary_batch

        helper = ZhenwuDocumentControlContractTests()
        for controlled in (True, False):
            with self.subTest(controlled=controlled):
                f = fixture.ActualCareerControlTests.case(self, 8, 3, (19112300,))
                e = f.skills.entry_skills
                point = f.r.boss['physical']
                helper.position(f, (point[0] - 450, *point[1:]))
                damage = helper.water(f, f.r)
                self.assertGreater(damage.damage_remaining, 0)
                self.assertTrue(e.controlled(e.actor))
                until = f.r.document_control.stagger_until
                if not controlled:
                    f.clock.advance(until - f.clock() + .01)
                f.effect.powers[9] = (100, 100)
                ShendaoDescriptionTests.cast(self, f, e, ROOT, 6298)
                if controlled:
                    f.clock.advance(until - f.clock() + .01)
                self.assertFalse(e.controlled(e.actor))
                raw = FlawProductionTests.next_default(self, f, e)
                hp = f.r.boss['hp'][0]
                seen = []
                original = primary_batch.quote
                def observe(*args, **kwargs):
                    batch = original(*args, **kwargs)
                    if batch is not None:
                        seen.append(batch)
                    return batch
                with patch.object(primary_batch, 'quote', side_effect=observe):
                    f.r.accepted([raw])
                self.assertTrue(seen, f.events[-10:])
                self.assertEqual(seen[-1].selection.source_geometry['radius'], 500)
                self.assertEqual(seen[-1].selection.source_geometry['anchor'][0], f.r.boss['actor'])
                self.assertLess(f.r.boss['hp'][0], hp)
                self.assertEqual(f.effect.powers[9][0], 50)
                self.assertTrue(e.authorize(raw)['done'])


if __name__ == '__main__':
    unittest.main()
