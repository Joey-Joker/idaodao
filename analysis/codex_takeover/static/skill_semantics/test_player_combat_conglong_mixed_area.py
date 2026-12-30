"""真实双连接同场：化龙七杀只结算原范围内 NPC。"""
import copy
import struct
import unittest
from types import SimpleNamespace

from native_conglong_fusion import QISHA, selected
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import Catalog, request


class ConglongMixedAreaTests(unittest.TestCase):
    def test_qisha_front_cast_hits_two_real_spawned_npcs_and_excludes_duel_player(self):
        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, target_role_level=200, careers=(10, 0))
        x.a.request(0x1b3b, struct.pack('>ii', 11, 0))
        x.flush(2)
        self.assertEqual(selected(x.a.e.profile), QISHA)
        x.duel()

        def install_original_spawns():
            world = x.a.c.world_mobs
            resource = copy.deepcopy(Catalog().data)
            resource['map_id'] = x.a.c.npcs.map_id
            for index, point in enumerate(resource['points']):
                point.update(x=x.a.x + 150 + index * 150, y=x.a.y, layer=0)
            definition = resource['definitions']['original']
            definition['original_definition']['attributes']['nMAX_HP'] = 700000
            world.reset()
            world.catalog = SimpleNamespace(map=lambda mid: copy.deepcopy(resource)
                if mid == resource['map_id'] else None)
            return world.scene_loaded(resource['map_id'])

        for packet in x.a.call(install_original_spawns):
            x.a.send(packet)
        x.flush()

        def answer_original_height_query():
            world = x.a.c.world_mobs
            self.assertIsNotNone(world.pending)
            original = x.a.terrain.waiting[world.pending][1]
            self.assertTrue(x.a.terrain.receive(dict(
                kind='npc_height_result', request_id=world.pending,
                scene=original['scene'], actor=original['actor'], map_id=original['map_id'],
                points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                        for point in original['points']],
            )))

        x.a.call(answer_original_height_query)
        x.flush(2)
        actors = x.a.call(lambda: sorted(x.a.c.world_mobs.visible))
        self.assertEqual(len(actors), 2)

        def prepare_health():
            world = x.a.c.world_mobs
            for actor in actors:
                mob = world.state['mobs'][actor]
                mob['hp'] = world.entries[mob['point_id']]['hp'] = (700000, 700000)
            x.a.effect.powers[9] = (0, 100)

        x.a.call(prepare_health)
        self.assertEqual(x.b.x - x.a.x, 100)
        self.assertEqual(x.b.y, x.a.y)
        self.assertEqual(x.a.c.npcs.map_id, x.b.c.npcs.map_id)
        player_before = x.b.state()['hp']
        service = x.a.c.player_combat
        jobs_before = set(service.manager.transfers.jobs)
        event_start = len(x.a.events)
        flow = 2084
        raw = request(QISHA, flow, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result.get('accepted')), x.a.events[-10:])
        cooldowns = dict(x.a.state()['cooldowns'])
        for _ in range(60):
            x.advance(.05)
            x.flush(3)
            if x.a.call(lambda: x.a.c.world_mobs.casts[(QISHA, flow)]['hit']):
                break
        else:
            self.fail(('七杀混合范围未完成', x.a.events[-15:]))

        hits = [facts for event, facts in x.a.events[event_start:]
                if event == 'world_mob_hit' and facts['spell'] == QISHA]
        self.assertEqual(len(hits), 16, x.a.events[-15:])
        self.assertEqual({facts['actor'] for facts in hits}, set(actors))
        for actor in actors:
            self.assertEqual(sum(facts['actor'] == actor for facts in hits), 8)
            loss = sum(facts['damage'] for facts in hits if facts['actor'] == actor)
            self.assertGreater(loss, 0)
            self.assertEqual(700000 - x.a.state()['mobs']['mobs'][actor]['hp'][0], loss)
        self.assertEqual(x.b.state()['hp'], player_before)
        self.assertEqual(set(service.manager.transfers.jobs), jobs_before)
        state = x.a.state()
        own = state['entry']['career_semantics']['10']
        gain_tokens = [token for token in own['once']
                       if token.startswith(f'once:hualong_gain:{QISHA}:{flow}:')]
        self.assertEqual(len(gain_tokens), 8)
        passive = sum(event == 'career_description_tick_committed' and 9 in facts['changes']
                      for event, facts in x.a.events[event_start:])
        self.assertEqual(state['powers'][9][0], 8 + passive)
        self.assertEqual(state['cooldowns'], cooldowns)
        self.assertNotIn('hualong_channel', own['statuses'])
        npc_hp = {actor: state['mobs']['mobs'][actor]['hp'] for actor in actors}
        x.a.dispatch(raw)
        x.flush(2)
        replayed = x.a.state()
        self.assertEqual({actor: replayed['mobs']['mobs'][actor]['hp'] for actor in actors}, npc_hp)
        self.assertEqual(x.b.state()['hp'], player_before)
        self.assertEqual(replayed['powers'][9], state['powers'][9])
        self.assertEqual(replayed['cooldowns'], cooldowns)
        self.observed = dict(
            root=QISHA, flow=flow, original_definition_with_fixture_points=True,
            real_coordinator_socket_owners=2, nearby_duel_player_offset_cm=100,
            npc_count=len(actors), npc_hits=len(hits),
            npc_hp_before={str(actor): 700000 for actor in actors},
            npc_hp_after={str(actor): state['mobs']['mobs'][actor]['hp'][0] for actor in actors},
            npc_damage={str(actor): sum(row['damage'] for row in hits if row['actor'] == actor)
                        for actor in actors},
            player_hp_before=list(player_before), player_hp_after=list(x.b.state()['hp']),
            new_player_transfers=len(set(service.manager.transfers.jobs) - jobs_before),
            per_blade_longmang_receipts=len(gain_tokens), passive_longmang=passive,
            longmang_after=state['powers'][9][0],
            cooldowns_unchanged_after_blades=state['cooldowns'] == cooldowns,
            replay_without_additional_hp_or_resource_change=True, channel_cleared=True,
        )


if __name__ == '__main__':
    unittest.main()
