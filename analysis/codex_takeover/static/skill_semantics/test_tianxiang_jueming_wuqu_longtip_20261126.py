"""绝命伞武曲长提示：真实连接/关系/范围回执/临时Store；不直接伪造命中人数。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_skills import TIANXIANG_BLOOD as ROOT, TIANXIANG_BLOOD_LEAF as LEAF
from native_tianxiang_current_source import BLOOD_CONTROL_SECONDS, BLOOD_SHAPE
from native_skill_cooldowns import binding
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_heguang_driver as driver
from static.skill_semantics.player_wuji_20261117 import test_area as npc_fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class JuemingWuquLongtipTests(unittest.TestCase):
    def setUp(self):
        self.x = x = session.PlayerCombatSessionTests()
        x.setUp(careers=(7, 0))
        self.addCleanup(x.doCleanups)
        select_knack(x, 46302, 12104201)

        def accurate():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            return x.a.c.sync_shenbing_profile(profile)

        for packet in x.a.call(accurate):
            x.a.send(packet)
        self.health = driver.HeguangDriverTests().set_target_health
        self.health(x.b)
        self.cd_key = binding(12114001)['cd_id']
        self.cd_end = x.now + 60
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({self.cd_key: self.cd_end}))
        x.flush(2)

    def jobs(self, flow, *, contact=None):
        jobs = [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'tianxiang-blood:{flow}:')]
        if contact is not None:
            jobs = [job for job in jobs if job.request.key.endswith(':contact') is contact]
        return jobs

    def cast(self, flow, target=None):
        x = self.x
        raw = request(ROOT, flow, x.b.e.actor if target is None else target, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result['accepted'], result['spell'], result['flow']), (True, ROOT, flow), x.a.events[-15:])
        return raw

    def finish(self, flow, *, extra=()):
        x = self.x
        for _ in range(16):
            x.advance(.1, extra=extra)
            x.flush(4, extra=extra)
            done = x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, flow)]['hit'])
            if done and all(job.status == 'settled' for job in self.jobs(flow)):
                return self.jobs(flow)
        self.fail(('绝命伞事务未结束', x.a.events[-18:],
                   [(job.request.key, job.status, job.error) for job in self.jobs(flow)]))

    def control(self, owner):
        return owner.state()['entry'].get('status', {}).get('player_control_layers', {}).get('knockup')

    def public(self):
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = guixuan.GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        self.health(rival)
        x.flush(4, extra=(rival,))
        return rival

    def lease(self, owner, modifiers, *, kind='stats'):
        x = self.x

        def install():
            e = owner.e
            scope = (*owner.c.player_combat.tx.binding.scope[:3], 0)
            e.state = e.fresh_state(scope)
            e.scope = scope
            e.state['status'].setdefault('career_effect_leases', {})['fixture-longtip'] = dict(
                target=e.actor, scope=scope, source=ROOT, kind=kind,
                until=x.now + 10, modifiers=modifiers, generation=None)
            owner.c.fashion_youyu.publish_current()

        owner.call(install)

    def assert_applied(self, flow, actors):
        probes = self.jobs(flow, contact=True)
        applies = self.jobs(flow, contact=False)
        self.assertTrue(probes)
        self.assertEqual(len(probes), len({job.request.target.actor for job in probes}))
        self.assertEqual({job.request.target.actor for job in applies}, set(actors))
        self.assertEqual(len(applies), len(actors))
        for job in applies:
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            facts = job.request.payload['source']['facts']
            self.assertEqual(facts['tianxiang_blood_players'], tuple(sorted(actors)))
            self.assertEqual(facts['target_player_count'], len(actors))
            self.assertEqual(facts['tianxiang_blood_stage'], 'apply')
            self.assertEqual(job.ack.value['plan']['skill_id'], LEAF)
            self.assertEqual(facts['area_geometry']['shape'], BLOOD_SHAPE)
            self.assertEqual(facts['area_geometry']['range'], 350)
            self.assertEqual((facts['area_geometry']['source_skill'], facts['area_geometry']['geometry_source_skill']),
                             (LEAF, 12104201))
            node = job.request.payload['source']['caster']['skill_catalog']['nodes'][str(LEAF)]
            self.assertEqual((node['selection']['method'], node['selection']['modelType'],
                              node['selection']['range'], node['selection']['distanceMax']), (0, 1, 0, 3000))
            contact = self.x.service.transfers.jobs[job.request.payload['pojun_apply']]
            self.assertTrue(contact.contact_verified and not contact.target_committed)
            self.assertEqual(set(contact.ack.value), {'hit', 'after_rng'})
            self.assertTrue(contact.ack.accepted and contact.ack.value['hit'])
            self.assertEqual(job.request.payload['source']['career'], contact.request.payload['source']['career'])
        completed = [data for event, data in self.x.a.events
                     if event == 'player_tianxiang_blood_cohort_completed' and data['flow'] == flow]
        self.assertEqual(len(completed), 1)
        self.assertTrue(completed[0]['complete'] and completed[0]['local_phase_committed'])
        self.assertEqual(completed[0]['confirmed_players'], tuple(sorted(actors)))
        self.assertEqual(completed[0]['committed_players'], tuple(sorted(actors)))
        self.assertFalse(completed[0]['uncommitted_players'] or completed[0]['failures'])
        return applies

    def test_single_duel_player_launches_with_same_store_and_replay_once(self):
        x = self.x
        x.duel()
        before = x.b.state()['hp'][0]
        committed = []
        original = x.b.store._commit

        def commit(draft):
            if draft.powers[0][0] >= x.b.store.state.powers[0][0]:
                return original(draft)
            self.assertNotIn('knockup', x.b.e.state.get('status', {}).get('player_control_layers', {}))
            committed.append(tuple(draft.powers[0]))
            result = original(draft)
            self.assertNotIn('knockup', x.b.e.state.get('status', {}).get('player_control_layers', {}))
            return result

        with patch.object(x.b.store, '_commit', side_effect=commit):
            raw = self.cast(14601)
            self.finish(14601)
        job, = self.assert_applied(14601, (x.b.e.actor,))
        self.assertEqual(committed, [tuple(job.ack.value['plan']['new_hp'])])
        self.assertEqual(x.b.state()['hp'][0], before - job.ack.value['plan']['damage'])
        control = self.control(x.b)
        self.assertEqual((control['source'], control['source_event']), (ROOT, job.request.token))
        self.assertEqual(control['until'], job.ack.value['plan']['quoted_at'] + BLOOD_CONTROL_SECONDS)
        self.assertFalse(control['native_animation_verified'])
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)
        saved = x.b.state()['hp'], control, x.a.state()['cooldowns']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], self.control(x.b), x.a.state()['cooldowns']), saved)
        self.assertEqual(len(self.jobs(14601)), 2)
        stages = x.a.call(lambda: [p['skill'] for p in x.a.e.issued.values()
                                  if p['root'] == ROOT and p['kind'] == 'default'])
        self.assertEqual(stages, [LEAF])

    def test_two_actual_players_do_not_launch_either_player(self):
        x = self.x
        rival = self.public()
        before = {owner: owner.state()['hp'][0] for owner in (x.b, rival)}
        self.cast(14602)
        self.finish(14602, extra=(rival,))
        self.assert_applied(14602, (x.b.e.actor, rival.e.actor))
        for owner in (x.b, rival):
            self.assertLess(owner.state()['hp'][0], before[owner])
            self.assertIsNone(self.control(owner))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 2)

    def test_one_player_mixed_with_multiple_npcs_launches_only_player(self):
        x = self.x
        x.duel()
        actors = npc_fixture.WujiAreaTests.spawn(self, hp=1000000)
        x.flush(4)
        # NPC夹具重载场景会清空调息；在场景准备完成后建立待测基线。
        self.cd_end = x.now + 60
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({self.cd_key: self.cd_end}))
        before = copy.deepcopy(x.a.state()['mobs']['mobs'])
        self.cast(14603)
        self.finish(14603)
        job, = self.assert_applied(14603, (x.b.e.actor,))
        self.assertEqual(job.request.payload['source']['facts']['target_count'], 3)
        self.assertIsNotNone(self.control(x.b))
        state = x.a.state()
        for actor in actors.values():
            self.assertLess(state['mobs']['mobs'][actor]['hp'][0], before[actor]['hp'][0])
            self.assertNotIn(str(actor), state['entry'].get('status', {}).get('career_controls', {}))
        self.assertEqual(state['cooldowns'][self.cd_key], self.cd_end - 3)

    def test_missed_second_player_is_excluded_from_actual_hit_set(self):
        x = self.x
        rival = self.public()
        self.lease(rival, {'evasion_add': 1000})
        x.flush(3, extra=(rival,))
        before = rival.state()['hp']
        self.cast(14604)
        self.finish(14604, extra=(rival,))
        job, = self.assert_applied(14604, (x.b.e.actor,))
        miss, = [p for p in self.jobs(14604, contact=True) if p.request.target.actor == rival.e.actor]
        self.assertTrue(miss.contact_verified and miss.ack.accepted)
        self.assertFalse(miss.ack.value['hit'])
        self.assertEqual(rival.state()['hp'], before)
        self.assertIsNone(self.control(rival))
        self.assertEqual(self.control(x.b)['source_event'], job.request.token)
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)

    def test_immune_hit_player_still_counts_in_two_player_group(self):
        x = self.x
        rival = self.public()
        self.lease(rival, {'immune_control': 1}, kind='superarmor')
        x.flush(3, extra=(rival,))
        self.cast(14605)
        self.finish(14605, extra=(rival,))
        applies = self.assert_applied(14605, (x.b.e.actor, rival.e.actor))
        self.assertTrue(all(job.ack.value['plan']['damage'] > 0 for job in applies))
        self.assertIsNone(self.control(x.b))
        self.assertIsNone(self.control(rival))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 2)

    def test_single_immune_player_counts_hit_and_reduces_mark_cooldown_without_launch(self):
        x = self.x
        x.duel()
        self.lease(x.b, {'immune_control': 1}, kind='superarmor')
        x.flush(3)
        before = x.b.state()['hp'][0]
        self.cast(14616)
        self.finish(14616)
        job, = self.assert_applied(14616, (x.b.e.actor,))
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'][0], before - job.ack.value['plan']['damage'])
        self.assertIsNone(self.control(x.b))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)

    def test_zero_final_damage_hit_still_counts_in_two_player_group(self):
        x = self.x
        rival = self.public()
        rival.dispatch(request(18110001, 14614, 0, actor=rival.e.actor, direction=0.))
        self.assertTrue(rival.call(lambda: rival.e.last_result['accepted']))
        before = rival.state()['hp']
        self.cast(14614)
        self.finish(14614, extra=(rival,))
        applies = self.assert_applied(14614, (x.b.e.actor, rival.e.actor))
        protected, = [job for job in applies if job.request.target.actor == rival.e.actor]
        self.assertTrue(protected.ack.value['hit'])
        self.assertEqual(protected.ack.value['plan']['damage'], 0)
        self.assertEqual(rival.state()['hp'], before)
        self.assertIsNone(self.control(x.b))
        self.assertIsNone(self.control(rival))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 2)

    def test_single_player_miss_never_applies_damage_or_control(self):
        x = self.x
        x.duel()
        self.lease(x.b, {'evasion_add': 1000})
        x.flush(3)
        before = x.b.state()['hp']
        self.cast(14606)
        self.finish(14606)
        probe, = self.jobs(14606)
        self.assertTrue(probe.contact_verified and probe.ack.accepted)
        self.assertFalse(probe.ack.value['hit'])
        self.assertFalse(probe.target_committed)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertIsNone(self.control(x.b))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end)

    def test_npcs_only_never_receive_wuqu_launch(self):
        x = self.x
        actors = npc_fixture.WujiAreaTests.spawn(self, hp=1000000)
        x.flush(3)
        self.cd_end = x.now + 60
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({self.cd_key: self.cd_end}))
        before = copy.deepcopy(x.a.state()['mobs']['mobs'])
        self.cast(14607, next(iter(actors.values())))
        self.finish(14607)
        self.assertFalse(self.jobs(14607))
        state = x.a.state()
        for actor in actors.values():
            self.assertLess(state['mobs']['mobs'][actor]['hp'][0], before[actor]['hp'][0])
            self.assertNotIn(str(actor), state['entry'].get('status', {}).get('career_controls', {}))
        self.assertEqual(state['cooldowns'][self.cd_key], self.cd_end - 2)

    def test_apply_store_failure_retries_same_contact_and_installs_control_once(self):
        x = self.x
        x.duel()
        before = x.b.state()
        with patch.object(x.b.store, '_commit', side_effect=OSError('jueming recipient write')):
            raw = self.cast(14608)
            x.advance(.8)
            x.flush(8)
            probe, = self.jobs(14608, contact=True)
            pending, = self.jobs(14608, contact=False)
            frozen_rolls = x.b.call(lambda: x.b.c.player_combat.pojun_sample[1].rolls)
            self.assertTrue(probe.contact_verified and probe.ack.accepted and probe.ack.value['hit'])
            self.assertFalse(probe.target_committed or pending.target_committed)
            self.assertEqual(x.b.state()['hp'], before['hp'])
            self.assertEqual(x.b.state()['file'], before['file'])
            self.assertIsNone(self.control(x.b))
            self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end)
            self.assertTrue(any(event == 'player_combat_store_retry' and data['error'] == 'jueming recipient write'
                                for event, data in x.b.events))
        self.finish(14608)
        job, = self.assert_applied(14608, (x.b.e.actor,))
        self.assertIs(job, pending)
        self.assertEqual(job.request.payload['pojun_apply'], probe.request.token)
        self.assertEqual(tuple(job.ack.value['plan']['hits'][0]['rolls']), frozen_rolls)
        self.assertEqual(x.b.state()['hp'][0], before['hp'][0] - job.ack.value['plan']['damage'])
        self.assertEqual(self.control(x.b)['source_event'], job.request.token)
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)
        saved = x.b.state()['hp'], self.control(x.b)
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], self.control(x.b)), saved)
        self.assertEqual(len(self.jobs(14608)), 2)

    def test_single_player_with_npcs_store_retry_preserves_hit_group_and_installs_once(self):
        x = self.x
        x.duel()
        actors = npc_fixture.WujiAreaTests.spawn(self, hp=1000000)
        x.flush(4)
        self.cd_end = x.now + 60
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({self.cd_key: self.cd_end}))
        before_npcs = copy.deepcopy(x.a.state()['mobs']['mobs'])
        before = x.b.state()
        with patch.object(x.b.store, '_commit', side_effect=OSError('jueming mixed recipient write')):
            raw = self.cast(14617)
            x.advance(.8)
            x.flush(8)
            probe, = self.jobs(14617, contact=True)
            pending, = self.jobs(14617, contact=False)
            frozen = copy.deepcopy(pending.request.payload)
            rolls = x.b.call(lambda: x.b.c.player_combat.pojun_sample[1].rolls)
            self.assertTrue(probe.contact_verified and probe.ack.accepted and probe.ack.value['hit'])
            self.assertFalse(pending.target_committed)
            self.assertEqual(x.b.state()['hp'], before['hp'])
            self.assertEqual(x.b.state()['file'], before['file'])
            self.assertIsNone(self.control(x.b))
            self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end)
            for actor in actors.values():
                self.assertEqual(x.a.state()['mobs']['mobs'][actor]['hp'], before_npcs[actor]['hp'])
        self.finish(14617)
        job, = self.assert_applied(14617, (x.b.e.actor,))
        self.assertIs(job, pending)
        self.assertEqual(job.request.payload, frozen)
        self.assertEqual(job.request.payload['source']['facts']['target_count'], 3)
        self.assertEqual(tuple(job.ack.value['plan']['hits'][0]['rolls']), rolls)
        self.assertEqual(self.control(x.b)['source_event'], job.request.token)
        self.assertEqual(x.b.state()['hp'][0], before['hp'][0] - job.ack.value['plan']['damage'])
        state = x.a.state()
        for actor in actors.values():
            self.assertLess(state['mobs']['mobs'][actor]['hp'][0], before_npcs[actor]['hp'][0])
            self.assertNotIn(str(actor), state['entry'].get('status', {}).get('career_controls', {}))
        self.assertEqual(state['cooldowns'][self.cd_key], self.cd_end - 3)
        saved = x.b.state()['hp'], self.control(x.b), state['mobs'], state['cooldowns']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], self.control(x.b), x.a.state()['mobs'], x.a.state()['cooldowns']), saved)
        self.assertEqual(len(self.jobs(14617)), 2)

    def test_original_root_1600_boundary_and_target_center_350_excludes_outside_player(self):
        x = self.x
        rival = self.public()
        x.b.x = x.a.x + 1600
        rival.x = x.b.x + 351
        x.advance(.01, extra=(rival,))
        x.flush(4, extra=(rival,))
        before = rival.state()['hp']
        self.cast(14609)
        self.finish(14609, extra=(rival,))
        job, = self.assert_applied(14609, (x.b.e.actor,))
        g = job.request.payload['source']['facts']['area_geometry']
        self.assertEqual((g['root_distance_max'], g['distanceMax'], g['height']), (1600, 3000, 300))
        self.assertEqual(tuple(g['center']), (x.b.x, x.b.y, 3000, 0))
        self.assertEqual(rival.state()['hp'], before)
        self.assertIsNone(self.control(rival))
        self.assertIsNotNone(self.control(x.b))

    def test_two_player_group_keeps_both_hits_while_second_store_retries(self):
        x = self.x
        rival = self.public()
        before = {owner: owner.state()['hp'] for owner in (x.b, rival)}
        with patch.object(rival.store, '_commit', side_effect=OSError('jueming second recipient write')):
            self.cast(14612)
            x.advance(.8, extra=(rival,))
            x.flush(8, extra=(rival,))
            first, pending = self.jobs(14612, contact=False)
            self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
            self.assertFalse(pending.target_committed)
            self.assertEqual(pending.request.target.actor, rival.e.actor)
            players = tuple(sorted((x.b.e.actor, rival.e.actor)))
            self.assertEqual(first.request.payload['source']['facts']['tianxiang_blood_players'], players)
            self.assertEqual(pending.request.payload['source']['facts']['tianxiang_blood_players'], players)
            self.assertIsNone(self.control(x.b))
            self.assertIsNone(self.control(rival))
            self.assertEqual(rival.state()['hp'], before[rival])
        first_hp = x.b.state()['hp']
        self.finish(14612, extra=(rival,))
        self.assert_applied(14612, (x.b.e.actor, rival.e.actor))
        self.assertEqual(x.b.state()['hp'], first_hp)
        self.assertLess(rival.state()['hp'][0], before[rival][0])
        self.assertIsNone(self.control(x.b))
        self.assertIsNone(self.control(rival))
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 2)

    def test_second_recipient_deadline_records_partial_group_without_reclassifying_first_hit(self):
        x = self.x
        rival = self.public()
        before = {owner: owner.state()['hp'] for owner in (x.b, rival)}
        with patch.object(rival.store, '_commit', side_effect=OSError('jueming permanent recipient write')):
            raw = self.cast(14615)
            x.advance(.8, extra=(rival,))
            x.flush(8, extra=(rival,))
            first, pending = self.jobs(14615, contact=False)
            self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
            self.assertFalse(pending.target_committed)
            first_hp = x.b.state()['hp']
            frozen = copy.deepcopy(pending.request.payload)
            deadline = pending.request.deadline
            x.advance(max(0, deadline - x.now) + .1, extra=(rival,))
            x.flush(12, extra=(rival,))
            self.assertEqual(pending.status, 'settled')
            self.assertFalse(pending.target_committed or pending.ack.accepted)
            self.assertIn('过期', pending.ack.error)
            self.assertEqual(pending.request.payload, frozen)
            self.assertEqual(x.b.state()['hp'], first_hp)
            self.assertLess(first_hp[0], before[x.b][0])
            self.assertEqual(rival.state()['hp'], before[rival])
            self.assertIsNone(self.control(x.b))
            self.assertIsNone(self.control(rival))
            outcome = x.a.call(lambda: copy.deepcopy(x.a.c.world_mobs.casts[(ROOT, 14615)]['tianxiang_blood_outcome']))
            self.assertEqual((outcome['status'], outcome['complete'], outcome['atomic_across_owners']),
                             ('partial', False, False))
            self.assertTrue(outcome['local_phase_committed'])
            self.assertEqual(outcome['confirmed_players'], tuple(sorted((x.b.e.actor, rival.e.actor))))
            self.assertEqual(outcome['committed_players'], (x.b.e.actor,))
            self.assertEqual(outcome['uncommitted_players'], (rival.e.actor,))
            self.assertTrue(any(stage == 'apply' and actor == rival.e.actor and '过期' in error
                                for stage, actor, error in outcome['failures']))
            self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)
            incomplete = [data for event, data in x.a.events
                          if event == 'player_tianxiang_blood_cohort_incomplete' and data['flow'] == 14615]
            self.assertEqual(len(incomplete), 1)
            self.assertFalse(any(event == 'player_tianxiang_blood_cohort_completed' and data['flow'] == 14615
                                 for event, data in x.a.events))
            self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_area))
        saved = x.b.state()['hp'], rival.state()['hp'], x.a.state()['cooldowns']
        x.a.dispatch(raw)
        x.advance(.3, extra=(rival,))
        x.flush(4, extra=(rival,))
        self.assertEqual((x.b.state()['hp'], rival.state()['hp'], x.a.state()['cooldowns']), saved)
        self.assertEqual(len(self.jobs(14615)), 4)
        self.assertEqual(sum(event == 'player_tianxiang_blood_cohort_incomplete' and data['flow'] == 14615
                             for event, data in x.a.events), 1)

    def test_source_phase_store_failure_does_not_repeat_receiver_damage_or_control(self):
        x = self.x
        x.duel()
        before = x.b.state()['hp'][0]
        raw = self.cast(14613)
        original = x.a.store._commit
        failed = []

        def commit(draft):
            if not failed:
                failed.append(True)
                raise OSError('jueming source phase write')
            return original(draft)

        with patch.object(x.a.store, '_commit', side_effect=commit):
            self.finish(14613)
        self.assertTrue(failed)
        self.assertTrue(any(event == 'career_description_phase_exception' and data['flow'] == 14613
                            and data['error'] == 'jueming source phase write' and data['retry'] is True
                            for event, data in x.a.events))
        job, = self.assert_applied(14613, (x.b.e.actor,))
        self.assertEqual(x.b.state()['hp'][0], before - job.ack.value['plan']['damage'])
        self.assertEqual(self.control(x.b)['source_event'], job.request.token)
        self.assertEqual(x.a.state()['cooldowns'][self.cd_key], self.cd_end - 1)
        saved = x.b.state()['hp'], self.control(x.b)
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], self.control(x.b)), saved)
        self.assertEqual(len(self.jobs(14613)), 2)

    def test_target_center_350_includes_player_beyond_root_cast_distance(self):
        x = self.x
        rival = self.public()
        x.b.x = x.a.x + 1600
        rival.x = x.b.x + 350
        x.advance(.01, extra=(rival,))
        x.flush(4, extra=(rival,))
        self.cast(14610)
        self.finish(14610, extra=(rival,))
        self.assert_applied(14610, (x.b.e.actor, rival.e.actor))
        self.assertIsNone(self.control(x.b))
        self.assertIsNone(self.control(rival))

    def test_original_root_rejects_selected_player_at_1601_before_charge(self):
        x = self.x
        x.duel()
        x.b.x = x.a.x + 1601
        x.advance(.01)
        x.flush(3)
        before = x.a.state(), x.b.state()['hp']
        x.a.dispatch(request(ROOT, 14611, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertFalse(self.jobs(14611))
        self.assertNotIn((ROOT, 14611), x.a.call(lambda: dict(x.a.c.world_mobs.casts)))
        self.assertEqual(x.a.state()['cooldowns'], before[0]['cooldowns'])
        self.assertEqual(x.a.state()['powers'], before[0]['powers'])
        self.assertEqual(x.b.state()['hp'], before[1])
        self.assertTrue(any(event == 'player_combat_preflight_rejected' and '1600cm' in data['reason']
                            for event, data in x.a.events))


if __name__ == '__main__':
    unittest.main()
