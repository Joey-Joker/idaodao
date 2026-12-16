"""天将鸣破军：真实雪夜活动中的公共NPC反击与范围边界。"""
import copy
import random
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_family_npc_combat import strike
import native_career_counter_owner as counter


class ShendaoPublicCounterTests(unittest.TestCase):
    def setUp(self):
        import career_session
        import family_xiaoye
        import knack_state

        original_profiles = career_session.load_profiles

        def profiles(*args, **kwargs):
            result = original_profiles(*args, **kwargs)
            for profile in result.values():
                if profile['id'] == 8:
                    profile['_description_semantics_enabled'] = True
                    profile['fight'][37] = 0
            return result

        original_decos = knack_state.active_deco_ids
        forms = [] if self._testMethodName == 'test_base_guard_does_not_gain_pojun_splash' else [19103030]
        deco_patch = patch.object(
            knack_state, 'active_deco_ids',
            side_effect=lambda progress, career, level:
            forms if career == 8 else original_decos(progress, career, level))
        deco_patch.start()
        self.addCleanup(deco_patch.stop)

        self.x = fixture.PlayerCombatSessionTests()
        with patch.object(career_session, 'load_profiles', side_effect=profiles):
            self.x.setUp(careers=(8, 0))
        self.addCleanup(self.x.doCleanups)

        route_x, route_y = next(
            row[1:] for row in family_xiaoye.routes(family_xiaoye.FINAL)[1].values()
            if row[0] == 402002)
        original_scene = family_xiaoye.scene

        def clustered_scene(map_id):
            resource = original_scene(map_id)
            if map_id != 402002:
                return resource
            return dict(resource, points=[
                dict(point, x=route_x + 200 + index * 100, y=route_y)
                for index, point in enumerate(resource['points'])])

        with patch.object(family_xiaoye, 'scene', side_effect=clustered_scene):
            fixture.start_xiaoye(self.x)
        for owner in (self.x.a, self.x.b):
            def ground(owner=owner):
                world = owner.c.world_mobs
                self.assertIsNotNone(world.pending)
                query = owner.terrain.waiting[world.pending][1]
                self.assertTrue(owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                    for point in query['points']])))
            owner.call(ground)
        self.x.flush(2)

    def ready(self, *, pojun=True, second_target='near'):
        owner = self.x.a

        def prepare():
            world, entry = owner.c.world_mobs, owner.e
            actors = sorted(world.visible)
            self.assertEqual(len(actors), 2, owner.events[-12:])
            self.assertEqual(19103030 in entry.profile['_knack_deco_groups'], pojun)
            owner.effect.powers[9] = (0, 100)
            world.rng.seed(1)
            sample = world._sample()
            origin = tuple(sample['physical_position']) + (sample['position'][3],)
            primary, secondary = (world.state['mobs'][actor] for actor in actors)
            primary.update(physical_position=(origin[0] + 200, origin[1], origin[2], origin[3]),
                           wire_position=(origin[0] + 200, origin[1], sample['position'][2], origin[3]))
            distance, layer, enemy = {
                'near': (450, origin[3], True),
                'outside': (501, origin[3], True),
                'other-layer': (300, origin[3] + 1, True),
                'friendly': (300, origin[3], False),
            }[second_target]
            secondary.update(physical_position=(origin[0] + 200 + distance, origin[1], origin[2], layer),
                             wire_position=(origin[0] + 200 + distance, origin[1], sample['position'][2], layer),
                             enemy=enemy)
            world.c.shenbing_combat = None
            world.xiaoye_attack_rng = random.Random(1)
            return world, entry, actors

        world, entry, actors = owner.call(prepare)
        owner.dispatch(request(19191001, 7391, 0, actor=entry.actor))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        return owner, world, entry, actors

    def incoming(self, owner, world, actor, *, confirm=lambda: True):
        def run():
            serial = world.xiaoye_attack_flow + 1
            rng = copy.deepcopy(world.xiaoye_attack_rng)
            result = strike(world, world._sample(), actor, 62105, owner.e.clock(), serial,
                            rng, event='family_xiaoye', encounter=world.xiaoye_scope,
                            confirm=confirm)
            if result is not None and result[0]:
                world.xiaoye_attack_ready[actor] = result[1]
                world.xiaoye_attack_flow = serial
                world.xiaoye_attack_rng = rng
            return result
        return owner.call(run)

    def snapshot(self, owner):
        return owner.call(lambda: (copy.deepcopy(owner.c.world_mobs.state),
                                  copy.deepcopy(owner.e.state),
                                  copy.deepcopy(owner.store.state),
                                  copy.deepcopy(owner.effect.powers),
                                  dict(owner.c.world_mobs.cooldowns),
                                  owner.c.world_mobs.xiaoye_attack_flow,
                                  owner.c.world_mobs.xiaoye_attack_rng.getstate()))

    def test_pojun_hits_original_and_nearby_registered_enemy_once(self):
        owner, world, entry, actors = self.ready()
        before = owner.call(lambda: {actor: copy.deepcopy(world.state['mobs'][actor]['hp']) for actor in actors})
        hp = owner.store.state.powers[0]
        plans = []
        original = counter.prepare

        def capture(*args, **kwargs):
            plan = original(*args, **kwargs)
            if plan is not None:
                plans.append(plan)
            return plan

        with patch.object(counter, 'prepare', side_effect=capture), \
                patch.object(owner.store, '_commit', wraps=owner.store._commit) as saves:
            result = self.incoming(owner, world, actors[0])
            self.assertEqual(saves.call_count, 1)
        self.assertIsNotNone(result)
        self.assertTrue(result[0])
        self.assertEqual(owner.store.state.powers[0], hp)
        self.assertEqual(owner.effect.powers[9], (20, 100))
        self.assertEqual({quote['target'] for quote in plans[0].quotes}, set(actors))
        for actor in actors:
            self.assertLess(world.state['mobs'][actor]['hp'][0], before[actor][0])
        self.assertNotIn('parry', entry.state['career_semantics']['8']['statuses'])
        committed = self.snapshot(owner)
        rng = owner.call(world.rng.getstate)
        with self.assertRaises(ValueError):
            owner.call(lambda: counter.validate(plans[0]))
        with patch.object(owner.store, '_commit', wraps=owner.store._commit) as saves:
            with self.assertRaisesRegex(ValueError, 'already committed'):
                owner.call(lambda: strike(world, world._sample(), actors[0], 62105, entry.clock(),
                    world.xiaoye_attack_flow, copy.deepcopy(world.xiaoye_attack_rng),
                    event='family_xiaoye', encounter=world.xiaoye_scope, confirm=lambda: True))
            self.assertEqual(saves.call_count, 0)
        self.assertEqual(self.snapshot(owner), committed)
        self.assertEqual(owner.call(world.rng.getstate), rng)

    def excluded(self, mode):
        owner, world, _, actors = self.ready(second_target=mode)
        before = owner.call(lambda: copy.deepcopy(world.state['mobs'][actors[1]]['hp']))
        self.incoming(owner, world, actors[0])
        self.assertEqual(world.state['mobs'][actors[1]]['hp'], before)

    def test_pojun_excludes_outside_radius(self):
        self.excluded('outside')

    def test_pojun_excludes_other_layer(self):
        self.excluded('other-layer')

    def test_pojun_excludes_friendly(self):
        self.excluded('friendly')

    def test_store_failure_preserves_guard_and_retry_has_one_splash(self):
        owner, world, _, actors = self.ready()
        before = self.snapshot(owner)
        rng = owner.call(world.rng.getstate)
        with patch.object(owner.store, '_commit', side_effect=OSError('神刀公共反击Store失败')):
            result = self.incoming(owner, world, actors[0])
            self.assertEqual(result[0], [])
        self.assertEqual(self.snapshot(owner), before)
        self.assertEqual(owner.call(world.rng.getstate), rng)
        with patch.object(owner.store, '_commit', wraps=owner.store._commit) as saves:
            self.incoming(owner, world, actors[0])
            self.assertEqual(saves.call_count, 1)
        self.assertEqual(owner.effect.powers[9], (20, 100))
        self.assertTrue(all(world.state['mobs'][actor]['hp'][0] < before[0]['mobs'][actor]['hp'][0]
                            for actor in actors))

    def test_base_guard_does_not_gain_pojun_splash(self):
        owner, world, _, actors = self.ready(pojun=False)
        hp = owner.call(lambda: copy.deepcopy(world.state['mobs'][actors[1]]['hp']))
        self.incoming(owner, world, actors[0])
        self.assertEqual(world.state['mobs'][actors[1]]['hp'], hp)
        self.assertEqual(owner.effect.powers[9], (20, 100))

    def test_rejected_incoming_confirmation_does_not_consume_guard(self):
        owner, world, _, actors = self.ready()
        before = self.snapshot(owner)
        with patch.object(owner.store, '_commit', wraps=owner.store._commit) as saves:
            self.assertIsNone(self.incoming(owner, world, actors[0], confirm=lambda: False))
            self.assertEqual(saves.call_count, 0)
        self.assertEqual(self.snapshot(owner), before)

    def test_original_npc_miss_preserves_guard_and_does_not_counter(self):
        owner, world, entry, actors = self.ready()
        owner.call(lambda: setattr(world, 'xiaoye_attack_rng', random.Random(2)))
        before = owner.call(lambda: (copy.deepcopy(world.state['mobs']),
                                    copy.deepcopy(entry.state),
                                    copy.deepcopy(owner.store.state),
                                    copy.deepcopy(owner.effect.powers)))
        result = self.incoming(owner, world, actors[0])
        self.assertIsNotNone(result)
        self.assertTrue(result[0])
        self.assertEqual(owner.store.state.powers[0], before[2].powers[0])
        self.assertEqual(owner.effect.powers[9], before[3][9])
        self.assertEqual(entry.state['career_semantics']['8']['statuses']['parry'],
                         before[1]['career_semantics']['8']['statuses']['parry'])
        self.assertEqual(world.state['mobs'][actors[0]]['hp'], before[0][actors[0]]['hp'])

    def test_actual_counter_miss_grants_parry20_without_refresh(self):
        owner, world, entry, actors = self.ready()

        def configure_miss():
            # TEST-owned equal-level NPC and seed exercise a real quote miss;
            # no hit result or counter permission is injected.
            node = world.state['mobs'][actors[0]]
            node['original_definition'] = copy.deepcopy(node['original_definition'])
            node['original_definition']['attributes']['nLevel'] = entry.profile['level']
            world.rng.seed(52)
            world.cooldowns[19106001] = entry.clock() + 30
            return {actor: copy.deepcopy(world.state['mobs'][actor]['hp']) for actor in actors}

        before = owner.call(configure_miss)
        ready = world.cooldowns[19106001]
        plans = []
        original = counter.prepare

        def capture(*args, **kwargs):
            plan = original(*args, **kwargs)
            if plan is not None:
                plans.append(plan)
            return plan

        with patch.object(counter, 'prepare', side_effect=capture):
            result = self.incoming(owner, world, actors[0])
        self.assertIsNotNone(result)
        self.assertTrue(result[0])
        self.assertEqual(len(plans), 1)
        quotes = {quote['target']: quote['damage_plan'] for quote in plans[0].quotes}
        self.assertIn(actors[0], quotes)
        primary = quotes[actors[0]]
        self.assertFalse(any(hit['hit'] for hit in primary['hits']),
                         (entry.profile['fight'][37], primary['hits']))
        self.assertEqual(world.state['mobs'][actors[0]]['hp'], before[actors[0]])
        self.assertEqual(owner.effect.powers[9], (20, 100))
        self.assertEqual(world.cooldowns[19106001], ready)
        self.assertNotIn('parry', entry.state['career_semantics']['8']['statuses'])
        for actor in actors:
            if actor not in quotes:
                self.assertEqual(world.state['mobs'][actor]['hp'], before[actor])
                continue
            if actor != actors[0]:
                self.assertEqual(quotes[actor]['counter_splash']['center_actor'], actors[0])
            self.assertEqual(tuple(quotes[actor]['expected_hp']), tuple(before[actor]))
            self.assertEqual(tuple(world.state['mobs'][actor]['hp']), tuple(quotes[actor]['new_hp']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
