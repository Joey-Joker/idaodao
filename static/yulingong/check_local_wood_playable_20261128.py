"""临时真实 Coordinator 的震木闭环；只通过原生请求改变玩法结果。"""
from pathlib import Path
from collections import Counter
import copy
import json
import struct
import sys

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.yulingong.test_yulingong_session import YulingongSessionTests
from static.dungeons.test_dungeon_runtime import request as cast_request
from native_dungeon_units import position
from native_dungeon_runtime import actor_id
from native_yulingong import wood_reward_row, random_reward_items
from dungeon_journal import reward_key
from skill_protocol import decode_learn_all
import yulingong_protocol as wire


def record(stage, **values):
    print(json.dumps(dict(stage=stage, **values), ensure_ascii=False), flush=True)


def main():
    game = YulingongSessionTests()
    try:
        game.setUp()
        coordinator = game.c
        context, _ = game.enter(coordinator, level=1, camp=5, node=1)
        runtime = coordinator.yulingong_dungeon
        store = runtime.store
        temporary_root = Path(game.fixture.f.root).resolve()
        if not store.path.resolve().is_relative_to(temporary_root):
            raise AssertionError('震木探针只允许 fixture 临时存档')
        record('entered', map_id=context['map_id'], plane_id=context['plane_id'],
               node_id=context['yulingong']['node_id'], wood=context['yulingong']['wood'],
               temporary_store=str(store.path))
        tree_row = next(row for row in runtime.rows if row['template_id'] == 2692001)
        game.spawn_rows(coordinator, tree_row, context['map_id'])
        entry = coordinator.active[0].entry_skills
        learned_packet, = [p for p in coordinator.handle_request(0x1ca, game.req(0x1ca, b''))
                            if int.from_bytes(p[4:8], 'big') == 0x187]
        scene_skills = {e.skill_id for e in decode_learn_all(learned_packet)[1]}
        record('entry_support', skills=[
            dict(spell=spell, career_learned=spell in coordinator.active[0].spells,
                 scene_granted=spell in scene_skills, handled=entry.handles(spell))
            for spell in (341015, 341017, 341019, 341009, 17100001)])
        before_items = copy.deepcopy(store.state.items)
        for flow, spell in enumerate((341015, 341017, 341019), 701):
            tree = next(node for node in runtime.dungeon_units.values()
                        if node['row']['template_id'] == 2692001 and node['visible'] and node['hp'][0] > 0)
            physical, _ = position(tree, game.clock())
            offset = 900 if spell == 341017 else 300
            game.sample(coordinator, round(physical[0]) - offset, round(physical[1]), context['map_id'])
            before_hp = list(tree['hp'])
            event_offset = len(game.fixture.events)
            packets = coordinator.handle_request(0x172, cast_request(spell, flow, tree['actor'], actor=game.actor))
            packets += coordinator.poll_replies()
            cast = runtime.casts.get((spell, flow))
            saved = json.loads(store.path.read_bytes())
            persisted_wood = saved['travel']['instance']['yulingong']['wood']
            game.assertEqual(persisted_wood, runtime.context['yulingong']['wood'])
            record('capture', spell=spell, flow=flow, target=tree['actor'],
                   accepted=bool(cast and cast['accepted']), hit=bool(cast and cast['hit']),
                   target_hp_before=before_hp, target_hp_after=list(tree['hp']),
                   wood=runtime.context['yulingong']['wood'], persisted_wood=persisted_wood,
                   save_version=saved['version'], inventory_unchanged=store.state.items == before_items,
                   opcodes=[hex(int.from_bytes(packet[4:8], 'big')) for packet in packets],
                   events=[event for event in game.fixture.events[event_offset:]
                           if event[0][0] in ('unsupported_spell', 'skill_cast_restricted',
                                              'dungeon_cast_rejected', 'dungeon_hit_rejected')])
            if not cast or not cast['accepted'] or not cast['hit'] or tree['hp'][0] != 0:
                record('blocked', reason='原生捕捉请求未捕获实际目标', spell=spell, reward_checked=False)
                return 1
        coordinator.handle_request(0x172, cast_request(341009, 704, actor=game.actor))
        start = runtime.casts[(341009, 704)]
        game.assertTrue(start['accepted'] and start['charged'] and start['hit'])
        game.assertEqual(runtime.context['yulingong']['wood']['phase'], 'boss')
        row = next(row for row in runtime.rows if row['template_id'] == 2692003)
        game.spawn_rows(coordinator, row, context['map_id'])
        boss = runtime.dungeon_units[actor_id(context['id'], row['boss_id'])]
        record('boss_started', spell=341009, accepted=start['accepted'], boss_hp=list(boss['hp']),
               wood=runtime.context['yulingong']['wood'])
        for count in range(250):
            physical, _ = position(boss, game.clock())
            game.sample(coordinator, round(physical[0]) - 100, round(physical[1]), context['map_id'])
            hp_before = boss['hp'][0]
            event_offset = len(game.fixture.events)
            flow = 800 + count
            coordinator.handle_request(0x172, cast_request(17100001, flow, boss['actor'], actor=game.actor))
            coordinator.poll_replies()
            cast = runtime.casts.get((17100001, flow))
            record('boss_hit', spell=17100001, flow=flow, accepted=bool(cast and cast['accepted']),
                   hp_before=hp_before, hp_after=boss['hp'][0], player_hp=list(store.state.powers[0]))
            if not cast or not cast['accepted'] or boss['hp'][0] >= hp_before:
                record('blocked', reason='真实普攻未形成首领伤害', last_result=entry.last_result,
                       events=game.fixture.events[event_offset:])
                return 1
            if boss['hp'][0] == 0:
                break
            game.clock.advance(1)
            game.wall_clock.advance(1)
        else:
            record('blocked', reason='250次真实普攻预算内首领未死亡', boss_hp=list(boss['hp']))
            return 1
        completed = runtime.context
        game.assertEqual(completed['yulingong']['wood']['phase'], 'complete')
        game.assertIn(boss['actor'], completed['dead'])
        reward = wood_reward_row(completed)
        reward_actor = actor_id(completed['id'], reward['boss_id'])
        key = reward_key(f'yulingong:{completed["id"]}:{completed["yulingong"]["node_id"]}')
        expected = Counter()
        for item in random_reward_items(completed):
            expected[item['template'], int(item['bound'])] += item['count']
        before_reward = Counter()
        for item in store.state.items:
            before_reward[item.template_id, item.flags] += item.count
        game.spawn_rows(coordinator, reward, context['map_id'])
        coordinator.handle_request(0xCDC, game.req(0xCDC, struct.pack('>Q', reward_actor)))
        after_reward = Counter()
        for item in store.state.items:
            after_reward[item.template_id, item.flags] += item.count
        game.assertEqual(after_reward, before_reward + expected)
        game.assertEqual(store.state.travel['dungeons']['delivered'].count(key), 1)
        settled = copy.deepcopy((store.state.items, store.state.wallets))
        coordinator.handle_request(0xCDC, game.req(0xCDC, struct.pack('>Q', reward_actor)))
        game.assertEqual((store.state.items, store.state.wallets), settled)
        game.assertEqual(store.state.travel['dungeons']['delivered'].count(key), 1)
        record('reward', npc=reward_actor, template=reward['template_id'],
               items=[dict(template=t, flags=f, count=n) for (t, f), n in expected.items()],
               delivered_count=1, duplicate_talk_unchanged=True)
        packets = coordinator.handle_request(wire.QUIT, game.req(wire.QUIT, struct.pack('>i', 0)))
        game.assertIn(wire.QUIT_REPLY, [int.from_bytes(p[4:8], 'big') for p in packets])
        game.load(coordinator, completed['origin']['map_id'])
        resumed, scene = game.relog(coordinator)
        restored = resumed.active[2].store.state
        game.assertEqual((scene['map_id'], scene['instance']), (completed['origin']['map_id'], 0))
        game.assertIsNone(restored.travel['instance'])
        game.assertEqual((restored.items, restored.wallets), settled)
        game.assertEqual(restored.travel['dungeons']['delivered'].count(key), 1)
        game.assertIn(completed['yulingong']['node_id'], restored.travel['yulingong']['cleared_nodes'])
        record('complete', boss_hits=count + 1, rings=completed['yulingong']['wood']['rings'],
               score=completed['yulingong']['wood']['score'], boss_hp=list(boss['hp']),
               reward_persisted=True, exit_persisted=True, delivered_count=1, save_version=256)
        return 0
    finally:
        game.doCleanups()


if __name__ == '__main__':
    raise SystemExit(main())
