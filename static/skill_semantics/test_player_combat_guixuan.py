"""原付费入口与双方真实 Store 的归玄回归。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_skills import DAFA, DAOSHENG, DRIVER, GUIXUAN as ROOT, GUIXUAN_ENERGY as ENERGY, HEGUANG, WEIMING
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class GuixuanTests(unittest.TestCase):
    def setUp(self):
        self.prepare()
        self.x.duel()

    def prepare(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        x = self.x
        def accurate():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(accurate):
            x.a.send(packet)
        x.flush(2)

    def jobs(self):
        return [job for job in self.x.service.transfers.jobs.values() if job.request.key.startswith('guixuan:')]

    def cast(self, target=0, duration=5.8, *, extra=()):
        x = self.x
        x.a.dispatch(request(ROOT, 1293, target, actor=x.a.e.actor, direction=0.))
        x.advance(duration, extra=extra)
        x.flush(4, extra=extra)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
        return self.jobs()

    def xiaoye_with_second_enemy(self):
        from actor_activity_state import DAY
        import family_xiaoye
        from native_role_store import save_roles

        x = self.x
        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='归玄另一敌对')
        save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        rival = fixture.ConnectionOwner(x, role, 10200)
        self.addCleanup(rival.close)
        week, wall = fixture.prepare_xiaoye(x, ((x.a, 5, 0), (x.b, 6, 0), (rival, 6, 1)))
        for owner, offset in ((x.a, 0), (x.b, 100), (rival, 180)):
            fixture.load_xiaoye(x, owner, week, offset)
        wall[0] = week + 2 * DAY + family_xiaoye.WINDOWS[family_xiaoye.FINAL][1]
        x.flush(3, extra=(rival,))
        return rival

    def test_league_guixuan_counts_hit_tower_and_enemy_player_in_one_wave(self):
        x = self.x
        ally, instance, tower, actor = x.prepare_league_tower()
        before_hp, ally_hp = x.b.state()['hp'][0], ally.state()['hp']
        first, = self.cast(actor, duration=2.4, extra=(ally,))
        self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
        tower_hp = x.a.state()['mobs']['mobs'][actor]['hp'][0]
        self.assertLess(tower_hp, tower.hp)
        self.assertLess(x.b.state()['hp'][0], before_hp)
        self.assertEqual(ally.state()['hp'], ally_hp)
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))
        self.assertNotIn(str(actor), x.a.state()['entry']['status'].get('career_controls', {}))
        committed = x.a.call(lambda: x.a.store.state.social['league_towers'][str(instance)][tower.point])
        self.assertEqual(committed[0], tower.hp - tower_hp)
        self.assertEqual(x.b.call(lambda: x.b.c.world_mobs.entries[tower.point]['hp'][0]), tower_hp)

    def test_league_guixuan_counts_fully_guarded_tower_as_a_hit(self):
        x = self.x
        ally, _, tower, actor = x.prepare_league_tower(covered=True)
        before = x.b.state()['hp'][0]
        first, = self.cast(actor, duration=2.4, extra=(ally,))
        self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], before)
        mob = x.a.state()['mobs']['mobs'][actor]
        self.assertEqual(mob['league_base_guards'], 3)
        self.assertEqual(mob['hp'][0], tower.hp)
        self.assertTrue(any(name == 'world_mob_hit' and data['actor'] == actor and data['damage'] == 0
                            for name, data in x.a.events))
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))
        self.assertEqual(first.request.payload['source']['facts']['target_count'], 1)
        lease = x.a.state()['entry']['status']['career_effect_leases'][f'{actor}:zhenwu.longzhu.external_defense']
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .91})

    def test_league_daofa_hit_on_fully_guarded_tower_returns_yin_and_applies_longzhu(self):
        x = self.x
        ally, _, tower, actor = x.prepare_league_tower(covered=True, player_in_range=False)
        before_yin = x.a.state()['powers'][9][0]
        before = x.a.state()['mobs']['mobs'][actor]
        before_player = x.b.state()['hp']
        self.assertEqual(before['league_base_guards'], 3)
        raw = request(DAFA, 1297, actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.advance(.81, extra=(ally,))
        x.flush(3, extra=(ally,))
        after = x.a.state()
        self.assertEqual(after['mobs']['mobs'][actor]['hp'], (tower.hp, tower.hp))
        self.assertEqual(after['mobs']['mobs'][actor]['dingli'], before['dingli'])
        self.assertEqual(x.b.state()['hp'], before_player)
        self.assertTrue(any(name == 'world_mob_hit' and data['actor'] == actor and data['damage'] == 0
                            for name, data in x.a.events))
        self.assertEqual(after['powers'][9][0], before_yin + 10)
        lease = after['entry']['status']['career_effect_leases'][f'{actor}:zhenwu.longzhu.external_defense']
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .91})
        x.a.dispatch(raw)
        x.flush(2, extra=(ally,))
        self.assertEqual(x.a.state()['powers'][9][0], before_yin + 10)

    def test_league_daofa_guarded_tower_and_enemy_player_share_one_yin_reward(self):
        x = self.x
        ally, _, tower, actor = x.prepare_league_tower(covered=True)
        before_yin = x.a.state()['powers'][9][0]
        before_hp, ally_hp = x.b.state()['hp'][0], ally.state()['hp']
        x.a.dispatch(request(DAFA, 1297, actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=(ally,))
        x.flush(3, extra=(ally,))

        job, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('daofa-area:')]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], before_hp)
        self.assertEqual(ally.state()['hp'], ally_hp)
        self.assertEqual(x.a.state()['mobs']['mobs'][actor]['hp'], (tower.hp, tower.hp))
        self.assertEqual(x.a.state()['powers'][9][0], before_yin + 10)

    def cast_at_guarded_tower(self, root):
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests

        x = self.x
        ally, _, tower, actor = x.prepare_league_tower(covered=True, player_in_range=False)
        before = x.a.state()
        x.a.dispatch(request(root, 1298, actor, actor=x.a.e.actor, direction=0.))
        for _ in range(16):
            PlayerWeimingTests.ground(x)
            x.advance(.1, extra=(ally,))
            impacts = [data for name, data in x.a.events if name == 'world_mob_hit' and data['actor'] == actor
                       and data['spell'] == root]
            if impacts:
                break
        self.assertEqual([hit['damage'] for hit in impacts], [0], x.a.events[-8:])
        after = x.a.state()
        self.assertEqual(after['mobs']['mobs'][actor]['hp'], (tower.hp, tower.hp))
        self.assertEqual(after['mobs']['mobs'][actor]['dingli'], before['mobs']['mobs'][actor]['dingli'])
        return before, after

    def test_league_daosheng_at_guarded_tower_still_awards_ten_yin(self):
        before, after = self.cast_at_guarded_tower(DAOSHENG)
        self.assertEqual(after['powers'][9][0], before['powers'][9][0] + 10)

    def test_league_heguang_at_guarded_tower_still_awards_yin_and_dingli(self):
        before, after = self.cast_at_guarded_tower(HEGUANG)
        self.assertEqual(after['powers'][9][0], before['powers'][9][0] + 10)
        self.assertEqual(after['powers'][3][0], before['powers'][3][0] + 5)

    def test_league_weiming_at_guarded_tower_still_applies_hit_rate_lease(self):
        _, after = self.cast_at_guarded_tower(WEIMING)
        leases = after['entry']['status'].get('career_effect_leases', {})
        self.assertTrue(any(lease['modifiers'] == {'hit_rate_add': .09} for lease in leases.values()))

    def test_league_driver_at_guarded_tower_still_awards_one_yang(self):
        x = self.x
        ally, _, tower, actor = x.prepare_league_tower(covered=True, player_in_range=False)
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1297, actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=(ally,))
        x.flush(3, extra=(ally,))
        before = x.a.state()
        self.assertEqual(before['powers'][9], (70, 100))
        raw = request(DRIVER, 1299, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.advance(.81, extra=(ally,))
        x.flush(3, extra=(ally,))
        phase, = [data for name, data in x.a.events if name == 'career_driver_parent_phase_committed'
                  and data['flow'] == 1299]
        self.assertEqual(phase['targets'], [actor])
        self.assertEqual(phase['damage'], 0)
        after = x.a.state()
        self.assertEqual(after['mobs']['mobs'][actor]['hp'], (tower.hp, tower.hp))
        self.assertEqual(after['mobs']['mobs'][actor]['dingli'], before['mobs']['mobs'][actor]['dingli'])
        self.assertEqual(after['powers'][9], (20, 100))
        self.assertEqual(after['powers'][10], (1, 3))
        x.a.dispatch(raw)
        x.flush(2, extra=(ally,))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_xiaoye_single_enemy_takes_four_waves_and_knockdown_uses_original_hit(self):
        x = self.x
        fixture.start_xiaoye(x)
        before = x.b.state()['hp'][0]
        early = self.cast(x.b.e.actor, duration=2.5)
        self.assertTrue(early and all(job.ack.accepted for job in early))
        status = x.b.state()['entry']['status']
        self.assertEqual(status['player_control_layers']['knockdown']['source_event'], early[0].request.token)
        x.advance(3.3)
        x.flush(4)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 4)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))
        damage = sum(job.ack.value['plan']['damage'] for job in jobs)
        self.assertEqual(before - x.b.state()['hp'][0], damage)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), damage)

    def test_xiaoye_two_enemies_take_damage_without_single_target_knockdown(self):
        x = self.x
        rival = self.xiaoye_with_second_enemy()
        jobs = self.cast(duration=6.4, extra=(rival,))
        self.assertEqual(len(jobs), 8)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))
        for owner in (x.b, rival):
            self.assertEqual(sum(job.request.target.actor == owner.e.actor for job in jobs), 4)
            status = owner.state()['entry']['status']
            self.assertNotIn('knockdown', status.get('player_control_layers', {}))
            reduction = status['career_effect_leases'][str(owner.e.actor) + ':zhenwu.longzhu.external_defense']
            self.assertEqual(reduction['modifiers'], {'external_defense_multiplier': .91})

    def test_xiaoye_miss_on_second_enemy_allows_first_enemy_knockdown(self):
        x = self.x
        rival = self.xiaoye_with_second_enemy()

        def evasive():
            e = rival.e
            scope = (*rival.c.player_combat.tx.binding.scope[:3], 0)
            e.scope = scope
            e.state = e.fresh_state(scope)
            e.state['status'].setdefault('career_effect_leases', {})['fixture-evasion'] = dict(
                target=e.actor, scope=scope, source=ROOT, kind='stats',
                until=x.now + 10, modifiers={'evasion_add': 1000}, generation=None)
            rival.c.fashion_youyu.publish_current()

        rival.call(evasive)
        x.flush(2, extra=(rival,))
        with patch.object(rival.store, '_commit', side_effect=OSError('归玄第二受方写盘失败')):
            jobs = self.cast(duration=2.5, extra=(rival,))
            first, retry = jobs[:2]
            self.assertTrue(first.target_committed)
            self.assertFalse(retry.target_committed)
            self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))
        x.advance(.4, extra=(rival,))
        x.flush(4, extra=(rival,))
        jobs = self.jobs()
        hit, miss = jobs[:2]
        self.assertEqual((hit.request.target.actor, miss.request.target.actor), (x.b.e.actor, rival.e.actor))
        self.assertTrue(hit.ack.value['hit'])
        self.assertFalse(miss.ack.value['hit'])
        lock = x.b.state()['entry']['status']['player_control_layers']['knockdown']
        self.assertEqual(lock['source_event'], hit.request.token)
        self.assertNotIn('knockdown', rival.state()['entry']['status'].get('player_control_layers', {}))

    def test_xiaoye_warded_enemy_still_counts_as_a_connected_hit(self):
        x = self.x
        rival = self.xiaoye_with_second_enemy()
        rival.y = x.a.y + 420
        rival.call(rival.sample)
        x.flush(2, extra=(rival,))
        rival.dispatch(request(18106001, 1294, 0, actor=rival.e.actor, direction=0.))
        self.assertTrue(rival.call(lambda: rival.e.last_result['accepted']))
        before_hp = rival.state()['hp']
        jobs = self.cast(duration=2.5, extra=(rival,))
        first = [job for job in jobs if job.request.payload['source']['facts']['ordinal'] == 1]
        self.assertEqual(len(first), 2)
        self.assertTrue(all(job.ack.value['hit'] for job in first))
        warded = next(job for job in first if job.request.target.actor == rival.e.actor)
        self.assertEqual(warded.ack.value['plan']['damage'], 0)
        self.assertEqual(rival.state()['hp'], before_hp)
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))

    def test_xiaoye_wuqu_suppresses_both_enemies_on_first_wave(self):
        x = self.x
        self.select(44102, 18112100)
        rival = self.xiaoye_with_second_enemy()
        jobs = self.cast(duration=2.1, extra=(rival,))
        first = [job for job in jobs if job.request.payload['source']['facts']['ordinal'] == 1]
        self.assertEqual(len(first), 2)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in first))
        for owner in (x.b, rival):
            status = owner.state()['entry']['status']['player_control_layers']
            self.assertEqual(status['suppression']['source'], ROOT)
            self.assertNotIn('knockdown', status)

    def test_xiaoye_pojun_scales_two_confirmed_first_wave_contacts_and_shortens_cooldown(self):
        from native_career_public_combat import NS, SECONDS
        from native_skill_cooldowns import binding

        self.select(44104, 18112300)
        rival = self.xiaoye_with_second_enemy()
        x = self.x
        raw=request(ROOT,1293,0,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        cd_key=binding(ROOT)['cd_id']
        initial=x.a.state()['cooldowns'][cd_key]
        x.advance(6,extra=(rival,));x.flush(4,extra=(rival,))
        probes=[job for job in self.jobs() if job.request.key.endswith(':contact')]
        hits=[job for job in self.jobs() if not job.request.key.endswith(':contact')]
        self.assertEqual(len(probes),2)
        self.assertTrue(all(job.contact_verified and job.ack.value['hit'] and not job.target_committed for job in probes))
        self.assertEqual({job.request.target.actor for job in hits},{x.b.e.actor,rival.e.actor})
        self.assertEqual(len(hits),2)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in hits),x.a.events[-12:])
        self.assertTrue(all(job.request.payload['source']['facts']['ordinal']==1 for job in hits))
        for job in hits:self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],1.1)
        self.assertEqual(x.a.state()['cooldowns'][cd_key],initial-1)
        until=max(job.ack.value['plan']['quoted_at'] for job in hits)+SECONDS
        self.assertEqual(x.a.state()['entry']['status'][NS]['until'],until)
        for owner in (x.b,rival):
            job=next(job for job in hits if job.request.target.actor==owner.e.actor)
            self.assertEqual(owner.state()['entry']['status'][NS]['until'],job.ack.value['plan']['quoted_at']+SECONDS)
            self.assertNotIn('knockdown',owner.state()['entry']['status'].get('player_control_layers',{}))
        x.a.dispatch(raw);x.flush(4,extra=(rival,))
        self.assertEqual(x.a.state()['cooldowns'][cd_key],initial-1)
        self.assertEqual(x.a.state()['entry']['status'][NS]['until'],until)
        self.assertEqual(len(self.jobs()),4)

    def test_pojun_first_wave_needs_two_committed_player_hits_to_shorten_cooldown(self):
        from native_career_public_combat import NS, SECONDS
        from native_skill_cooldowns import binding

        self.select(44104, 18112300)
        rival = self.xiaoye_with_second_enemy()
        x = self.x
        raw = request(ROOT, 1293, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        key = binding(ROOT)['cd_id']
        initial = x.a.state()['cooldowns'][key]
        before = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('second recipient unavailable')):
            x.advance(1.6, extra=(rival,))
            x.flush(12, extra=(rival,))
            jobs = [job for job in self.jobs() if job.request.payload.get('pojun_apply')]
            self.assertEqual(len(jobs), 2)
            applied, pending = jobs
            self.assertTrue(applied.target_committed and applied.ack.value['hit'])
            self.assertFalse(pending.target_committed)
            x.advance(max(0, pending.request.deadline-x.now)+.1, extra=(rival,))
            x.flush(12, extra=(rival,))
        self.assertFalse(pending.ack.accepted)
        self.assertEqual(rival.state()['hp'], before)
        source=x.a.state()
        self.assertEqual(source['entry']['status'][NS]['until'], applied.ack.value['plan']['quoted_at']+SECONDS)
        self.assertEqual(source['cooldowns'][key], initial)

    def test_xiaoye_qisha_moves_each_wave_and_pulls_both_enemies(self):
        x = self.x
        self.select(44103, 18112200)
        rival = self.xiaoye_with_second_enemy()
        origin_y = x.a.y
        endpoints = {owner: [] for owner in (x.b, rival)}
        x.a.dispatch(request(ROOT, 1293, 0, actor=x.a.e.actor, direction=0.))
        for _ in range(65):
            x.advance(.12, extra=(rival,))
            for owner in endpoints:
                def answer(owner=owner):
                    gather = owner.c.player_combat.zhenwu_gather
                    if gather is None or gather.ticket is None:
                        return
                    query = owner.terrain.waiting[gather.ticket][1]
                    self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                        dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']])))
                owner.call(answer)
            x.flush(extra=(rival,))
            for owner in endpoints:
                issued = [data['endpoint'] for event, data in owner.events
                          if event == 'player_guixuan_gather_issued']
                if len(issued) > len(endpoints[owner]):
                    endpoints[owner] = issued
                    owner.x, owner.y = issued[-1][:2]
                    owner.call(owner.sample)
            if all(len(positions) == 5 for positions in endpoints.values()):
                break
        for positions in endpoints.values():
            self.assertEqual([point[:2] for point in positions],
                             [(x.a.x, origin_y + distance) for distance in (400, 899, 1398, 1897, 2396)])
        jobs = self.jobs()
        self.assertEqual(len(jobs), 10)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))

    def mixed(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        return actor

    def select(self, option, group):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        select_knack(self.x, option, group)
        self.x.flush(2)

    def test_all_four_waves_reach_an_unselected_duel_opponent(self):
        from native_career_public_combat import NS, SECONDS
        x = self.x
        before = x.b.state()['hp'][0]
        jobs = self.cast()
        phase_errors = [event for event in x.a.events if 'phase' in event[0] and
                        ('exception' in event[0] or 'rejected' in event[0])]
        self.assertEqual(len(jobs), 4, phase_errors or x.a.events[-20:])
        self.assertTrue(all(job.ack.accepted for job in jobs), [job.ack for job in jobs])
        self.assertTrue(all(job.ack.value['plan']['skill_id'] == ENERGY and
                            job.ack.value['plan']['damage'] > 0 for job in jobs))
        self.assertEqual(before - x.b.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in jobs))
        until = max(job.ack.value['plan']['quoted_at'] for job in jobs) + SECONDS
        for role in (x.a, x.b):
            self.assertEqual(role.state()['entry']['status'][NS]['until'], until)
        status = x.b.state()['entry']['status']
        self.assertEqual(status['career_effect_leases'][str(x.b.e.actor) + ':zhenwu.longzhu.external_defense']['modifiers'],
                         {'external_defense_multiplier': .91})
        self.assertTrue(jobs[0].ack.value['target_facts']['control_used'] is False)
        self.assertTrue(all(job.ack.value['target_facts']['control_used'] for job in jobs[1:]))

    def test_selected_duel_opponent_still_uses_original_area(self):
        jobs = self.cast(self.x.b.e.actor)
        self.assertEqual(len(jobs), 4, self.x.a.events[-18:])
        self.assertTrue(all(job.ack.accepted for job in jobs), [job.ack for job in jobs])

    def test_one_player_receives_the_original_single_target_knockdown(self):
        x = self.x
        jobs = self.cast(duration=2.5)
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        lock = x.b.state()['entry']['status']['player_control_layers']['knockdown']
        self.assertEqual((lock['source'], lock['source_event']), (ROOT, jobs[0].request.token))

    def test_selected_duel_opponent_beyond_the_center_radius_is_untouched(self):
        x = self.x
        x.b.call(lambda: (setattr(x.b, 'x', 10000), setattr(x.b, 'y', 20901)))
        x.advance(.01)
        before = x.b.state()['hp']
        self.assertEqual(self.cast(x.b.e.actor), [])
        self.assertEqual(x.b.state()['hp'], before)

    def test_mixed_hits_keep_both_health_changes_and_do_not_knock_down(self):
        x = self.x
        actor = self.mixed()
        before = x.b.state()['hp'][0]
        jobs = self.cast(actor, duration=2.5)
        self.assertTrue(jobs, x.a.events[-12:])
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        self.assertEqual(jobs[0].request.payload['source']['facts']['target_count'], 1)
        self.assertGreater(jobs[0].ack.value['plan']['damage'], 0)
        self.assertLess(x.b.state()['hp'][0], before)
        state = x.a.state()
        self.assertLess(state['mobs']['mobs'][actor]['hp'][0], 1000000)
        self.assertNotIn(str(actor), state['entry']['status'].get('career_controls', {}))
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))

    def test_player_miss_restores_only_the_successful_npc_knockdown(self):
        x = self.x
        actor = self.mixed()
        def evasive():
            e = x.b.e
            scope = x.b.c.player_combat.tx.binding.scope
            e.state = e.fresh_state(scope)
            e.scope = scope
            e.state['status'].setdefault('career_effect_leases', {})['fixture-evasion'] = dict(
                target=e.actor, scope=scope, source=ROOT, kind='stats',
                until=x.now+10, modifiers={'evasion_add': 1000}, generation=None)
        x.b.call(evasive)
        x.flush(2)
        before = x.b.state()['hp']
        jobs = self.cast(actor, duration=2.5)
        self.assertTrue(jobs, x.a.events[-12:])
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        self.assertFalse(jobs[0].ack.value['hit'])
        self.assertEqual(x.b.state()['hp'], before)
        state = x.a.state()
        self.assertLess(state['mobs']['mobs'][actor]['hp'][0], 1000000)
        self.assertEqual(state['entry']['status']['career_controls'][str(actor)]['control'], 'knockdown')

    def test_warded_duel_hit_counts_toward_guixuan_single_target(self):
        x = self.x
        actor = self.mixed()
        x.b.y = x.a.y + 420
        x.advance(.05)
        x.b.dispatch(request(18106001, 1294, 0, actor=x.b.e.actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        x.flush(2)
        before = x.b.state()

        jobs = self.cast(actor, duration=2.5)

        self.assertTrue(jobs, x.a.events[-12:])
        first = jobs[0]
        self.assertTrue(first.target_committed and first.ack.accepted, first.ack)
        self.assertTrue(first.ack.value['hit'])
        self.assertEqual(first.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        state = x.a.state()
        self.assertLess(state['mobs']['mobs'][actor]['hp'][0], 1000000)
        self.assertNotIn(str(actor), state['entry']['status'].get('career_controls', {}))
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))

    def first_wave_into_ruoshui(self):
        x = self.x
        x.a.dispatch(request(ROOT, 1293, 0, actor=x.a.e.actor, direction=0.))
        # Poll the opening stage separately, then cast Ruoshui during the 800 ms read.
        x.advance(.65)
        x.advance(.30)
        self.assertEqual(len(self.jobs()), 0)
        x.b.dispatch(request(18110001, 1294, 0, actor=x.b.e.actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        before_hp = x.b.state()['hp']

        x.advance(.75)
        x.flush(4)

        self.assertEqual(len(self.jobs()), 1, x.a.events[-8:])
        first = self.jobs()[0]
        self.assertTrue(first.target_committed and first.ack.accepted)
        self.assertTrue(first.ack.value['hit'])
        self.assertEqual(first.ack.value['plan']['damage'], 0)
        self.assertFalse(first.ack.value['target_facts']['target_control_immune'])
        self.assertEqual(x.b.state()['hp'], before_hp)
        return first

    def test_single_duel_hit_still_knocks_down_through_ruoshui_damage_immunity(self):
        x = self.x
        first = self.first_wave_into_ruoshui()
        lock = x.b.state()['entry']['status'].get('player_control_layers', {}).get('knockdown')
        self.assertIsNotNone(lock)
        self.assertEqual((lock['source'], lock['source_event']), (ROOT, first.request.token))

        x.advance(1.)
        x.flush(3)
        self.assertGreaterEqual(len(self.jobs()), 2)
        self.assertTrue(self.jobs()[1].ack.value['target_facts']['control_used'])

    def test_qisha_still_pulls_player_when_ruoshui_only_blocks_damage(self):
        x = self.x
        self.select(44103, 18112200)
        first = self.first_wave_into_ruoshui()
        pull = first.ack.value['guixuan_gather']
        self.assertIsNotNone(pull)
        self.assertEqual(pull['event'], first.request.token)

        def confirm_ground():
            gather = x.b.c.player_combat.zhenwu_gather
            self.assertIsNotNone(gather)
            query = x.b.terrain.waiting[gather.ticket][1]
            return x.b.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in query['points']]))

        self.assertTrue(x.b.call(confirm_ground))
        x.flush(3)
        pulls = [row for event, row in x.b.events if event == 'player_guixuan_gather_issued']
        self.assertEqual(len(pulls), 1)
        self.assertEqual(pulls[0]['source_event'], first.request.token)

    def test_wuqu_first_wave_suppresses_the_player_and_npc(self):
        from native_dungeon_damage import catalog_from_profile
        x = self.x
        fields=catalog_from_profile(x.a.e.profile)['nodes']['18112201']['fields']
        self.select(44102, 18112100)
        actor = self.mixed()
        jobs = self.cast(actor, duration=2.1)
        self.assertTrue(jobs, x.a.events[-12:])
        self.assertTrue(jobs[0].ack.accepted, jobs[0].ack)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(actor)]['control'], 'suppression')
        self.assertEqual(x.b.state()['entry']['status']['player_control_layers']['suppression']['source'], ROOT)
        x.advance(3.6);x.flush(4)
        self.assertEqual(len(self.jobs()),4)
        for job in self.jobs():
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            actual=job.ack.value['plan']['hits'][0]['original_fields']
            self.assertAlmostEqual(actual['m_fLifeDamageFactor'],fields['m_fLifeDamageFactor']*1.2,delta=1e-6)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1)

    def test_pojun_duel_moves_past_stationary_player_without_knockdown_or_gather(self):
        self.select(44104, 18112300)
        job,=self.cast(duration=7)
        self.assertTrue(job.target_committed and job.ack.value['hit'],job.ack)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1)
        self.assertNotIn('knockdown',self.x.b.state()['entry']['status'].get('player_control_layers',{}))
        self.assertIsNone(self.x.b.call(lambda:self.x.b.c.player_combat.zhenwu_gather))

    def test_qisha_five_forward_centers_and_grounded_player_gather(self):
        self.check_qisha_grounded_player_gather()

    def answer_gather(self, receiver):
        def answer():
            gather = receiver.c.player_combat.zhenwu_gather
            if gather is None or gather.ticket is None:
                return
            query = receiver.terrain.waiting[gather.ticket][1]
            self.assertTrue(receiver.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']])))
        receiver.call(answer)

    def check_qisha_grounded_player_gather(self):
        x = self.x
        self.select(44103, 18112200)
        x.a.dispatch(request(ROOT, 1293, 0, actor=x.a.e.actor, direction=0.))
        endpoints = []
        for _ in range(52):
            x.advance(.12)
            self.answer_gather(x.b)
            x.flush()
            issued = [v['endpoint'] for k, v in x.b.events if k == 'player_guixuan_gather_issued']
            if len(issued) > len(endpoints):
                self.assertEqual(len(issued), len(endpoints)+1)
                endpoints = issued
                # Feed the next real position message to the receiver's TerrainBridge.
                x.b.x, x.b.y = issued[-1][:2]
                x.b.call(x.b.sample)
            if len(endpoints) == 5:
                break
        self.assertEqual([position[:2] for position in endpoints],
                         [(10000, y) for y in (20400, 20899, 21398, 21897, 22396)])
        moves = [raw for raw in x.sent[x.b.e.actor] if int.from_bytes(raw[4:8], 'big') == 7
                 and int.from_bytes(raw[12:20], 'big') == x.b.e.actor
                 and int.from_bytes(raw[20:22], 'big') == 600]
        self.assertEqual(len(moves), 5)
        self.assertEqual(len(self.jobs()), 5)
        self.assertTrue(all(job.ack.accepted and job.ack.value['plan']['damage'] > 0 for job in self.jobs()))

class GuixuanPublicWarTests(unittest.TestCase):
    jobs = GuixuanTests.jobs
    cast = GuixuanTests.cast
    select = GuixuanTests.select
    answer_gather = GuixuanTests.answer_gather

    def setUp(self):
        GuixuanTests.prepare(self)
        self.wall, self.guilds = self.x.declare_public_war()
        self.assertFalse(self.x.a.c.instance_id)
        self.assertFalse(self.x.service.relations.duels)

    def member(self, actor, captain, guild, offset):
        from native_purchase_store import PurchaseStore
        from native_role_store import save_roles

        x = self.x
        role = dict(x.b.role, actor_id=actor, name=f'归玄宣战{actor % 1000}')
        self.roles.append(role)
        save_roles(x.f.root / 'offline_roles.json', self.roles)
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kw:
                   PurchaseStore(*args, **dict(kw, wall_clock=lambda: self.wall[0]))):
            owner = fixture.ConnectionOwner(x, role, x.a.x + offset)
        self.addCleanup(owner.close)

        def join():
            owner.store.wall_clock = lambda: self.wall[0]
            owner.c.social.join_alliance(actor, 5)
            owner.c.social.join_family(actor, guild, '')

        owner.call(join)
        captain.call(lambda: captain.c.social.join_list(
            captain.e.actor, applicant_ids=[actor], agree=True, request_key=f'{actor:064x}'))
        owner.call(owner.c.social.receive_reviews)
        return owner

    def test_public_war_guixuan_commits_four_waves_and_actual_single_target_knockdown(self):
        x = self.x
        before = x.b.state()['hp'][0]
        early = self.cast(x.b.e.actor, duration=2.5)
        self.assertTrue(early and all(job.target_committed and job.ack.value['hit'] for job in early))
        layer = x.b.state()['entry']['status']['player_control_layers']['knockdown']
        self.assertEqual(layer['source_event'], early[0].request.token)
        x.advance(3.4)
        x.flush(4)
        jobs = self.jobs()
        self.assertEqual([job.request.payload['source']['facts']['ordinal'] for job in jobs], [1, 2, 3, 4])
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in jobs))
        self.assertEqual(before - x.b.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in jobs))
        lease = x.b.state()['entry']['status']['career_effect_leases'][str(x.b.e.actor) + ':zhenwu.longzhu.external_defense']
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .91})

    def test_public_war_guixuan_groups_both_targets_after_store_retry_and_excludes_ally(self):
        x = self.x
        self.roles = [x.a.role, x.b.role]
        second = self.member(x.b.e.actor + 1, x.b, self.guilds[1], 160)
        ally = self.member(x.b.e.actor + 2, x.a, self.guilds[0], 120)
        x.flush(4, extra=(second, ally))
        before = {owner: owner.state()['hp'][0] for owner in (x.b, second, ally)}
        with patch.object(second.store, '_commit', side_effect=OSError('归玄受方写盘失败')):
            jobs = self.cast(duration=2.5, extra=(second, ally))
            self.assertEqual(len(jobs), 2)
            self.assertTrue(jobs[0].target_committed)
            self.assertFalse(jobs[1].target_committed)
            self.assertEqual(second.state()['hp'][0], before[second])
            self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))
        x.advance(.4, extra=(second, ally))
        x.flush(5, extra=(second, ally))
        first = self.jobs()[:2]
        self.assertEqual([job.request.target.actor for job in first], [x.b.e.actor, second.e.actor])
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in first))
        for owner in (x.b, second):
            self.assertLess(owner.state()['hp'][0], before[owner])
            self.assertNotIn('knockdown', owner.state()['entry']['status'].get('player_control_layers', {}))
        self.assertEqual(ally.state()['hp'][0], before[ally])
        self.assertNotIn(ally.e.actor, [job.request.target.actor for job in self.jobs()])

    def test_public_war_pojun_caps_first_wave_cooldown_and_excludes_ally(self):
        from native_skill_cooldowns import binding

        x=self.x
        self.select(44104,18112300)
        self.roles=[x.a.role,x.b.role]
        enemies=[x.b]+[self.member(x.b.e.actor+i,x.b,self.guilds[1],120+10*i) for i in range(1,5)]
        ally=self.member(x.b.e.actor+5,x.a,self.guilds[0],125)
        extra=(*enemies[1:],ally)
        x.flush(4,extra=extra)
        ally_hp=ally.state()['hp']
        x.a.dispatch(request(ROOT,1293,0,actor=x.a.e.actor,direction=0.))
        cd_key=binding(ROOT)['cd_id']
        initial=x.a.state()['cooldowns'][cd_key]
        for _ in range(16):
            x.advance(.15,extra=extra);x.flush(3,extra=extra)
        jobs=self.jobs()
        contacts=[job for job in jobs if job.request.key.endswith(':contact')]
        hits=[job for job in jobs if job.target_committed]
        self.assertEqual(len(contacts),5)
        self.assertEqual(len(hits),5,x.a.events[-12:])
        self.assertEqual({job.request.target.actor for job in hits},{owner.e.actor for owner in enemies})
        self.assertTrue(all(job.ack.accepted and job.ack.value['hit'] for job in hits))
        for job in hits:self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],1.6)
        self.assertEqual(x.a.state()['cooldowns'][cd_key],initial-3)
        self.assertEqual(ally.state()['hp'],ally_hp)

    def test_public_war_qisha_gathers_each_wave_at_the_confirmed_ground(self):
        GuixuanTests.check_qisha_grounded_player_gather(self)

    def test_public_war_qisha_revalidates_both_guilds_after_ground_wait(self):
        import family_free_war as war

        x = self.x
        self.select(44103, 18112200)
        x.a.dispatch(request(ROOT, 1293, 0, actor=x.a.e.actor, direction=0.))
        for _ in range(26):
            x.advance(.12)
            pending = x.b.call(lambda: x.b.c.player_combat.zhenwu_gather)
            if pending is not None and pending.ticket is not None:
                break
        self.assertIsNotNone(pending)
        self.assertIsNotNone(pending.ticket)
        hit, = self.jobs()
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        before = x.b.state()['hp']
        self.wall[0] += war.DURATION
        self.answer_gather(x.b)
        x.flush(4)
        self.assertIsNone(x.b.call(lambda: x.b.c.player_combat.zhenwu_gather))
        self.assertFalse(any(name == 'player_guixuan_gather_issued' for name, _ in x.b.events))
        self.assertEqual(x.b.state()['hp'], before)

    def test_public_war_guixuan_checks_war_when_the_receiver_commits(self):
        import family_free_war as war
        from native_social import free_war_combat_sides

        x = self.x
        before = x.b.state()['hp']

        def expire(*args):
            self.wall[0] += war.DURATION
            return free_war_combat_sides(*args)

        with patch('native_player_combat_service.free_war_combat_sides', side_effect=expire) as commit_gate:
            jobs = self.cast()
        self.assertEqual(commit_gate.call_count, 1)
        job, = jobs
        self.assertFalse(job.target_committed)
        self.assertIn('在命中提交前结束', job.ack.error)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertNotIn('knockdown', x.b.state()['entry']['status'].get('player_control_layers', {}))
