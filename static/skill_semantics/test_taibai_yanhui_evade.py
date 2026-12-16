"""燕回武曲通过实际施放、原生腾空样本及真人来袭验证规避。"""
import copy
import functools
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from native_taibai_mechanics import YANHUI, HUIFENG, YANXIA
from static.skill_semantics import test_player_combat_taibai_yanhui as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


MARK = 'yanhui_evade'


class YanhuiEvadeTests(unittest.TestCase):
    live = fixture.YanhuiPlayerTests.live
    cast = fixture.YanhuiPlayerTests.cast

    def setUp(self):
        fixture.YanhuiPlayerTests.setUp(self)
        select_knack(self.x, 36902, 16112100, owner=self.x.b)

    def air(self, value):
        x = self.x
        x.b.sample = functools.partial(type(x.b).sample, x.b, height=100 if value else 0, air=value)
        x.b.call(x.b.sample)

    def marker(self):
        return self.x.b.state()['entry'].get('career_semantics', {}).get('1', {}).get('counters', {}).get(MARK)

    def retreat(self, *, airborne=True, flow=4900):
        self.air(airborne)
        raw = self.cast(flow)
        x = self.x
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-12:])
        for _ in range(30):
            def ground():
                bridge = getattr(x.b.e, '_career_motion_bridge', None)
                if bridge is None:
                    return
                for job in list(bridge.service.jobs.values()):
                    x.b.terrain.receive(dict(kind='npc_height_result', request_id=job.ticket,
                        scene=job.authority.scope[2], actor=str(job.authority.scope[0]),
                        map_id=job.authority.scope[1], points=[dict(p, ok=True,
                        physical_z=3000, wire_z=1500, z_factor=2) for p in job.points]))
            x.b.call(ground)
            x.flush(2)
            motion = x.b.state()['entry']['status'].get('career_motion_issued')
            if motion and motion['root'] == YANHUI and motion['flow'] == flow:
                return raw
            x.advance(.05)
        self.fail(('燕回原后撤未发出', x.b.events[-12:]))

    def attack(self, flow):
        self.x.cast(flow)
        return self.x.settle(flow).ack.value['plan']

    def test_airborne_wuqu_evades_real_player_damage_dingli_and_control(self):
        self.retreat()
        before = self.x.b.state()['powers']
        plan = self.attack(4901)
        after = self.x.b.state()['powers']
        self.assertEqual(after[0], before[0])
        self.assertEqual(after[3], before[3])
        self.assertEqual(after[9], (2, 5))
        self.assertFalse(any(h['hit'] for h in plan['hits']))
        self.assertEqual(self.live(), {})
        self.assertIsNotNone(self.marker())

    def test_grounded_launch_uses_new_air_sample_and_actual_landing_ends_evasion(self):
        raw = self.retreat(airborne=False)
        self.air(True)
        self.x.advance(.1)
        before = self.x.b.state()['hp']
        self.attack(4902)
        self.assertEqual(self.x.b.state()['hp'], before)
        self.air(False)
        self.x.advance(1.1)
        self.assertIsNone(self.marker())
        self.x.b.dispatch(raw)
        self.x.flush(2)
        self.assertIsNone(self.marker())
        self.air(True)
        self.x.advance(9)
        before = self.x.b.state()['hp']
        self.attack(4903)
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_failed_cast_does_not_grant_and_retry_grants_once(self):
        self.air(True)
        before = self.x.b.state()['powers']
        with patch.object(self.x.b.store, '_commit', side_effect=OSError('燕回规避施放保存失败')):
            self.cast(4904)
        self.assertIsNone(self.marker())
        self.assertEqual(self.x.b.state()['powers'], before)
        raw = self.retreat(flow=4905)
        mark = copy.deepcopy(self.marker())
        self.assertIsNotNone(mark)
        self.x.b.dispatch(raw)
        self.x.flush(2)
        self.assertEqual(self.marker(), mark)

    def test_attack_cancels_but_nonattack_does_not_cancel_evasion(self):
        self.retreat()
        x = self.x
        x.advance(1.1)
        x.b.dispatch(request(YANXIA, 4906, 0, actor=x.b.e.actor))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertIsNotNone(self.marker())
        x.advance(1.1)
        with patch.object(x.b.store, '_commit', side_effect=OSError('回风保存失败')):
            x.b.dispatch(request(HUIFENG, 4907, 0, actor=x.b.e.actor))
        self.assertIsNotNone(self.marker())
        x.b.dispatch(request(HUIFENG, 4908, 0, actor=x.b.e.actor))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertIsNone(self.marker())
        before = x.b.state()['hp']
        self.attack(4909)
        self.assertLess(x.b.state()['hp'][0], before[0])

    def test_landing_and_rejump_between_polls_cannot_reuse_evasion(self):
        self.retreat()
        self.air(False)
        self.air(True)
        before = self.x.b.state()['hp']
        self.attack(4910)
        self.assertIsNone(self.marker())
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_no_motion_issued_cannot_evade(self):
        self.air(True)
        self.cast(4911)
        self.assertNotIn('career_motion_issued', self.x.b.state()['entry']['status'])
        before = self.x.b.state()['hp']
        self.attack(4912)
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_new_ground_sample_before_first_air_is_not_a_landing(self):
        self.retreat(airborne=False)
        self.air(False)
        self.x.advance(.1)
        self.assertIsNotNone(self.marker())
        self.air(True)
        self.x.advance(.1)
        before = self.x.b.state()['hp']
        self.attack(4913)
        self.assertEqual(self.x.b.state()['hp'], before)

    def test_unknown_air_does_not_evade(self):
        self.retreat()
        self.x.b.sample = functools.partial(type(self.x.b).sample, self.x.b, height=100, air=None)
        self.x.b.call(self.x.b.sample)
        before = self.x.b.state()['hp']
        self.attack(4914)
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_expired_ground_launch_cannot_grant_on_later_jump(self):
        self.retreat(airborne=False)
        deadline = self.x.b.call(lambda: max(p['expires'] for p in self.x.b.e.issued.values()
                                            if p['kind'] == 'default' and p['root'] == YANHUI))
        self.x.advance(deadline - self.x.now + 1.2)
        self.assertIsNone(self.marker())
        self.air(True)
        self.x.advance(.1)
        before = self.x.b.state()['hp']
        self.attack(4917)
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_confirmed_airborne_evasion_does_not_expire_with_phase_permission(self):
        self.retreat()
        deadline = self.x.b.call(lambda: max(p['expires'] for p in self.x.b.e.issued.values()
                                            if p['kind'] == 'default' and p['root'] == YANHUI))
        self.x.advance(deadline - self.x.now + 1.2)
        self.assertIsNotNone(self.marker())
        before = self.x.b.state()['hp']
        self.attack(4919)
        self.assertEqual(self.x.b.state()['hp'], before)

    def test_profile_change_revokes_active_evasion(self):
        from knack_state import catalog
        self.retreat()
        self.x.advance(1.1)
        slot = next(row['iKnackPointPos'] for row in catalog().slots(1)
                    if 36904 in row['iSelectKnackIDGroupArray'])
        packets = self.x.b.request(0x196d, struct.pack('>Bi', slot, 36904))
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x196e)
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        self.x.flush(2)
        self.assertEqual(self.x.b.call(lambda: self.x.b.c.profile['_knack_deco_groups']), [16112300])
        self.assertIsNone(self.marker())
        before = self.x.b.state()['hp']
        self.attack(4918)
        self.assertLess(self.x.b.state()['hp'][0], before[0])

    def test_jianlv_attack_cancels_despite_original_category_zero(self):
        from native_taibai_mechanics import XP
        self.retreat()
        x = self.x
        x.advance(1.1)
        def xp():
            draft = copy.deepcopy(x.b.store.state)
            draft.powers[4] = (1000, 1000)
            x.b.store._commit(draft)
            x.b.effect.powers[4] = (1000, 1000)
            x.b.c.fashion_youyu.publish_current()
        x.b.call(xp)
        self.assertEqual(x.b.call(lambda: x.b.e.row(XP)['words'][11]), 0)
        x.b.dispatch(request(XP, 4915, x.a.e.actor, actor=x.b.e.actor))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertIsNone(self.marker())

    def test_receiver_save_failure_and_retry_do_not_restore_hit_or_control(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import DaoshengBoundaryTests
        self.retreat()
        x = self.x
        DaoshengBoundaryTests.submitted(self, 4916)
        job = next(j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow'] == 4916)
        before = x.b.state()
        with patch.object(x.b.store, '_commit', side_effect=OSError('燕回规避受方保存失败')):
            x.b.pump()
        self.assertFalse(job.target_committed)
        self.assertEqual(x.b.state()['file'], before['file'])
        self.assertEqual(x.b.state()['powers'], before['powers'])
        x.advance(.26)
        settled = x.settle(4916)
        self.assertIs(settled, job)
        self.assertFalse(any(h['hit'] for h in job.ack.value['plan']['hits']))
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(self.live(), {})
        saved = x.b.state()['powers']
        x.flush(3)
        self.assertEqual(x.b.state()['powers'], saved)


class YanhuiNpcEvadeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
        CurrentDescriptionTests.setUpClass()
        cls.profiles = CurrentDescriptionTests.profiles

    def ready(self, *, wuqu=True):
        from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
        from static.skill_semantics.test_shendao_cloud_body import ShendaoCloudBodyTests
        from native_air_fact import POLICY
        f, e = CurrentDescriptionTests.ready(self, (16112100,) if wuqu else (), sword=5)
        terrain = f.f.terrain
        original = terrain.player_sample
        x, y, z, layer = terrain.point
        terrain.point = x, y, z + 100, layer
        terrain.wire_z = (z + 100) / 2
        def sample(scene, actor, map_id):
            return dict(original(scene, actor, map_id), actor=str(actor), map_id=map_id,
                scene=scene, z_factor=2, placement_sequence=1,
                native_air=dict(policy=POLICY, known=True, value=True, flags=0x40000, forced=0, extra=0))
        terrain.player_sample = sample
        from native_skill_facts import SkillFacts
        f.c.world_mobs = None
        f.c.power4_scope = lambda: dict(actor=e.actor, map_id=f.r.context['map_id'],
                                        scene=f.c.npcs.scene, instance=f.r.context['id'])
        f.c.skill_facts = SkillFacts(f.c, terrain, f.emit, clock=f.clock)
        f.c.skill_facts.poll()
        ShendaoCloudBodyTests.ground(self, f)
        f.c.skill_facts.poll()
        f.route(YANHUI, 4920)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        for _ in range(30):
            ShendaoCloudBodyTests.ground(self, f)
            f.r.accepted(f.skills.poll_replies())
            f.clock.advance(.05)
            if e.state['status'].get('career_motion_issued', {}).get('root') == YANHUI:
                break
        self.assertTrue(e.state['status']['career_motion_issued']['motion_issued'])
        return f, e

    def attack(self, f):
        f.r.rng.seed(1)
        return f.r._attack(f.f.terrain.point)

    def test_actual_npc_hit_evades_but_registered_piercing_hit_damages(self):
        f, e = self.ready()
        before = copy.deepcopy(f.effect.powers)
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before[0])
        self.assertEqual(f.effect.powers[3], before[3])
        f.r.boss['pierces_immunity'] = True
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[0][0])

    def test_no_wuqu_has_no_evasion(self):
        f, e = self.ready(wuqu=False)
        before = f.effect.powers[0]
        self.assertTrue(self.attack(f))
        self.assertNotIn(MARK, e.state['career_semantics']['1']['counters'])
        self.assertLess(f.effect.powers[0][0], before[0])

    def test_npc_save_failure_preserves_state_rng_and_retry_evades(self):
        f, e = self.ready()
        f.r.rng.seed(1)
        before = copy.deepcopy((e.state, f.effect.powers, f.r.rng.getstate(), f.r.flow))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('燕回NPC受击保存失败')):
            with self.assertRaisesRegex(OSError, '燕回NPC受击保存失败'):
                self.attack(f)
        self.assertEqual((e.state, f.effect.powers, f.r.rng.getstate(), f.r.flow), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before[1][0])
        self.assertEqual(f.r.flow, before[3] + 1)

    def test_scripted_environment_and_skill_specific_piercing_are_excluded(self):
        from native_taibai_yanhui import incoming_facts
        controller = SimpleNamespace(entry=SimpleNamespace(profile={'id': 1, '_description_semantics_enabled': True}), player_source=None,
            environment_source=object(), skill=123, attacker=SimpleNamespace(before={}))
        self.assertFalse(incoming_facts(controller, {'pierces_immunity': False})['yanhui_evade_ordinary'])
        controller.environment_source = None
        controller.attacker.before = {'attack_facts': {'123': {'pierces_immunity': True}}}
        self.assertFalse(incoming_facts(controller, {'pierces_immunity': False})['yanhui_evade_ordinary'])


class YanhuiIncomingMathTests(unittest.TestCase):
    def test_historical_incoming_keeps_observation_without_reading_live_air(self):
        from native_taibai_yanhui import incoming_context
        keys = dict(original_native_is_air=True, native_position_sequence=12, native_air_landing_sequence=9)
        terrain = SimpleNamespace(player_sample=lambda *args: self.fail('历史受击不得读取当前样本'))
        ctl = SimpleNamespace(context={'scope': (1, 10001, 'a'*32, 0)},
            entry=SimpleNamespace(profile={'id': 1, '_description_semantics_enabled': True}),
            owner=SimpleNamespace(terrain=terrain), event_read=None,
            action_read=SimpleNamespace(observation=SimpleNamespace(facts=lambda: {'available': True, 'values': keys})))
        self.assertEqual(incoming_context(ctl), dict(ctl.context, **keys))
        ctl.event_read = object()
        self.assertEqual(incoming_context(ctl), ctl.context)

    def test_evasion_overrides_attacker_accuracy_and_forced_critical(self):
        from dataclasses import replace
        from native_dungeon_damage import quote_attack
        from native_career_damage_modifiers import bind, bind_incoming
        from static.skill_semantics.test_career_damage_modifiers import CareerDamageModifiersTests, A, B, SID, POLICY
        case = CareerDamageModifiersTests()
        case.setUp()
        caster, defender = replace(case.a, actor_id=B, kind='npc'), replace(case.b, actor_id=A, kind='player')
        token = bind_incoming({'hit_chance_override': 0}, attacker=B, defender=A, skill=SID,
            scope=(A, 10001, 'isolated', 0), flow=1, generation=1)
        source = bind({'hit_add': 10, 'force_crit': 1}, actor=B, target=A, root=SID, skill=SID,
            scope=(B, 10001, 'isolated', 0), flow=1, generation=1, phase='test:1')
        result = quote_attack(SID, caster, defender, policy=POLICY, rng=lambda: .5,
            catalog_data=case.data, incoming=True, incoming_modifiers=token,
            career_modifiers=source)
        self.assertEqual((result['damage'], result['dingli_damage']), (0, 0))
        self.assertFalse(result['hits'][0]['hit'])
        self.assertEqual(result['hits'][0]['hit_chance'], 0)


class YanhuiFeiyanEvadeTests(unittest.TestCase):
    air = YanhuiEvadeTests.air
    cast = YanhuiEvadeTests.cast
    retreat = YanhuiEvadeTests.retreat

    def test_actual_feiyan_misses_also_prevent_final_twelve_dingli(self):
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from native_taibai_mechanics import FEIYAN
        self.x = x = PlayerDaoshengTests()
        x.setUp(careers=(1, 1))
        self.addCleanup(x.doCleanups)
        select_knack(x, 36902, 16112100, owner=x.b)
        x.duel()
        x.a.call(lambda: x.a.effect.powers.update({9: (1, 5)}))
        x.b.call(lambda: x.b.effect.powers.update({3: (110, 110)}))
        self.retreat()
        before = x.b.state()['powers']
        x.a.dispatch(request(FEIYAN, 4930, x.b.e.actor, actor=x.a.e.actor))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-10:])
        for _ in range(60):
            x.advance(.05)
            x.flush(2)
        jobs = [j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['root'] == FEIYAN]
        self.assertEqual(len(jobs), 2, x.a.events[-10:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertTrue(all(not j.ack.value['hit'] for j in jobs))
        after = x.b.state()['powers']
        self.assertEqual((after[0], after[3]), (before[0], before[3]))


class YanhuiAirHistoryTests(unittest.TestCase):
    def test_bridge_keeps_landing_across_rejump_and_rejects_spoofed_history(self):
        from npc_terrain import TerrainBridge
        from native_air_fact import POLICY, project
        bridge = TerrainBridge(clock=lambda: 100.)
        actor, scene = (1 << 48) + 19, 'a' * 32
        bridge.activate(scene, actor, 10001)
        def sample(sequence, air):
            return dict(kind='npc_player_sample', actor=str(actor), scene=scene, map_id=10001,
                placement_sequence=sequence, physical_position=[100, 100, 1000], position=[100, 100, 500, 0],
                z_factor=2, native_air=dict(policy=POLICY, known=True, value=air, flags=0x40000 if air else 0, forced=0, extra=0),
                _owned_air_history={'landing_sequence': 0, 'air': True})
        for sequence, air in ((1, True), (2, False), (3, True)):
            self.assertTrue(bridge.receive(sample(sequence, air)))
        context = project({'scope': (actor, 10001, scene, 0)}, bridge.player_sample(scene, actor, 10001))
        self.assertTrue(context['original_native_is_air'])
        self.assertEqual(context['native_air_landing_sequence'], 2)
        malformed = sample(4, False)
        malformed['native_air']['flags'] = 0x40000
        self.assertFalse(bridge.receive(malformed))
        self.assertEqual(bridge.player_sample(scene, actor, 10001)['placement_sequence'], 3)
        bridge.activate(scene, actor, 10001)
        self.assertTrue(bridge.receive(sample(4, True)))
        context = project({'scope': (actor, 10001, scene, 0)}, bridge.player_sample(scene, actor, 10001))
        self.assertEqual(context['native_air_landing_sequence'], 0)


from static.skill_semantics import test_player_combat_taibai_area as rain
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_heguang_driver as health


class YanhuiContactTests(rain.RainFixture):
    knack = (36304, 16113300)

    def setUp(self):
        self.x = x = session.PlayerCombatSessionTests()
        x.setUp(careers=(1, 1))
        self.addCleanup(x.doCleanups)
        select_knack(x, *self.knack)
        select_knack(x, 36902, 16112100, owner=x.b)
        def prepare():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(prepare):
            x.a.send(packet)
        self.health = health.HeguangDriverTests().set_target_health
        self.health(x.b)
        x.flush(2)

    def test_grounded_retreat_becomes_airborne_after_second_contact(self):
        x = self.x
        rival, = extra = self.public()
        self.cast(4940)
        x.advance(.8, extra=extra)
        x.flush(8, extra=extra)
        x.advance(.9, extra=extra)
        helper = YanhuiEvadeTests()
        helper.x = x
        helper.retreat(airborne=False, flow=4941)
        before = x.b.state()['hp']
        self.cast(4942)
        import native_player_combat_receiver as receiver
        original = receiver.prepare
        samples = []
        def apply(owner, entry, relation, **kwargs):
            if kwargs.get('second_contact') is not None and entry is x.b.e:
                # 原IsAir标记可早于Z变化，原位置不变；在apply前收到新样本。
                x.b.sample = functools.partial(type(x.b).sample, x.b, height=0, air=True)
                x.b.sample()
                samples.append(x.b.sequence)
            return original(owner, entry, relation, **kwargs)
        with patch.object(receiver, 'prepare', side_effect=apply):
            x.advance(.9, extra=extra)
            x.flush(10, extra=extra)
        contacts = [j for j in self.jobs(4942) if j.request.key.endswith(':contact')]
        self.assertEqual(len(contacts), 2, x.a.events[-15:])
        self.assertTrue(all(j.contact_verified and j.ack.value['hit'] for j in contacts))
        self.assertTrue(samples)
        applies = [j for j in self.jobs(4942) if not j.request.key.endswith(':contact')]
        self.assertEqual(len(applies), 2, x.a.events[-20:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in applies),
                        [(j.status, j.error, j.ack) for j in applies])
        self.assertLess(x.b.state()['hp'][0], before[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
