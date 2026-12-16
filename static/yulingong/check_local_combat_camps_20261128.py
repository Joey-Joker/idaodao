"""羽林宫离线真实 Coordinator 战斗验收；不改血量、死亡、通关或奖励状态。"""
from collections import Counter, deque
from contextlib import ExitStack
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import time
import traceback
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/dungeons')]

# 验收调度边界，不作为通关次数或玩法难度标准。
CAST_LIMIT = 900
NODE_SECONDS = 900
REPORT = Path(__file__).with_suffix('.report.json')
DIAGNOSTIC_REPORTS = {camp: Path(__file__).with_suffix(f'.camp{camp}.diagnostic.json') for camp in (2, 4)}
DIAGNOSTIC_CASTS = CAST_LIMIT
DIAGNOSTIC_SECONDS = NODE_SECONDS
STALL_CASTS = 5
SOURCES = ('native_yulingong.py', 'tianbofu_dungeon.py', 'yulingong_combat.py',
           'yulingong_affixes.py', 'native_dungeon_runtime.py', 'native_entry_skills.py',
           'native_entry_runtime.py', 'native_dungeon_damage.py', 'native_dungeon_units.py',
           'static/yulingong/runtime.json')


def diagnostic_value(value):
    if isinstance(value, dict):
        return {str(key): diagnostic_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [diagnostic_value(item) for item in value]
    if isinstance(value, bytes):
        return dict(hex=value.hex())
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


class NoDamageTrace:
    """只旁路观察真实调用；不补样本、不推进时钟、不额外计算伤害。"""
    def __init__(self, runtime, game):
        self.runtime, self.game = runtime, game
        self.current = None
        self.last_trace = None
        self.recent = deque(maxlen=STALL_CASTS)
        self.hooks = ExitStack()

    def frame(self):
        from native_dungeon_units import position
        r, game = self.runtime, self.game
        entry = r.c.active[0].entry_skills
        now = r.clock()
        actor = self.current['actor']
        target = r.dungeon_units.get(actor)
        unit = None
        if target is not None:
            physical, wire = position(target, now)
            unit = dict(actor=actor, row=target['row']['boss_id'],
                        source_position=copy.deepcopy(target['row']['position']),
                        stored_physical=target['physical'], stored_wire=target['wire'],
                        interpolated_physical=physical, interpolated_wire=wire,
                        hp=target['hp'], dingli=target['dingli'],
                        visible=target.get('visible'), enemy=target.get('enemy'), aggro=target['aggro'],
                        step=copy.deepcopy(target['step']),
                        control_fields={key: value for key, value in target.items() if 'control' in key})
        record = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'], fresh=False)
        geometry = None
        if record is not None:
            record['age_seconds'] = now - record['received_at']
            record['fresh_at_bridge'] = 0 <= record['age_seconds'] <= 1
            if unit is not None:
                player = record['sample']['physical_position']
                live = unit['interpolated_physical']
                geometry = dict(distance_3d=math.dist(player, live[:3]),
                                distance_2d=math.dist(player[:2], live[:2]),
                                height_delta=live[2] - player[2],
                                player_layer=record['sample']['position'][3], target_layer=live[3],
                                bearing_radians=math.atan2(live[1] - player[1], live[0] - player[0]),
                                request_caster_direction=self.current['request']['caster_direction'],
                                native_facing=copy.deepcopy(record['sample'].get('native_facing')),
                                facing_note='Request direction is not proof of native facing; null means unobserved.')
        pending = entry.pending
        timing = None if pending is None else dict(
            **{key: pending.get(key) for key in ('index', 'mode', 'next_at', 'end', 'valid')},
            due_in=pending['next_at'] - entry.clock(),
            root=pending['plan']['spell'], flow=pending['plan']['flow'],
            stages=[{key: stage.get(key) for key in ('skill', 'delay', 'hold', 'split_open')}
                    for stage in pending['plan']['stages']])
        state = entry.state
        control = r.document_control
        return copy.deepcopy(dict(
            clock=now, entry_clock=entry.clock(), wall_clock=game.wall_clock(),
            action_at=None if getattr(r, '_action_read', None) is None else r._action_read.at,
            target=unit, persisted_target_hp=r.context['hp'].get(str(actor)),
            primary=None if r.boss is None else dict(actor=r.boss['actor'], hp=r.boss['hp']),
            player_sample=record, geometry=geometry, player_hp=r.store.state.powers[0],
            player_dingli=r.effect.powers.get(3),
            player_control_fields=None if state is None else state['status'],
            buffs=None if state is None else {str(who): state['buffs'].get(str(who), {})
                                            for who in (r.mall.actor, actor)},
            document_control=dict(actor=control.actor, no_jump_until=control.no_jump_until,
                                  stagger_until=control.stagger_until, stop_at=control.stop_at),
            generation=entry.generation, pending=timing,
            issued=[{key: phase.get(key) for key in
                     ('root', 'skill', 'flow', 'ordinal', 'kind', 'generation', 'valid', 'done', 'expires', 'cancel_reason')}
                    for phase in entry.issued.values()],
            phase=r.context['phase'], wave=r.context['yulingong']['wave']))

    @staticmethod
    def context_values(context):
        return copy.deepcopy({key: context[key] for key in
                              ('scope', 'now', 'position', 'wire_position', 'target', 'target_position',
                               'distance', 'powers', 'target_powers', 'battle', 'native_status',
                               'native_position_sequence', 'native_grounded', 'original_native_facing',
                               'original_native_facing_radians', 'original_native_facing_origin') if key in context})

    def quote(self, original, skill, caster, target, **kwargs):
        if self.current is None or caster.actor_id != self.runtime.mall.actor or target.kind != 'npc':
            return original(skill, caster, target, **kwargs)
        def combatant(subject):
            return {key: copy.deepcopy(getattr(subject, key)) for key in
                    ('actor_id', 'position', 'hp', 'max_hp', 'dingli', 'max_dingli', 'visible', 'enemy',
                     'alive', 'hp_floor', 'dingli_locked', 'cannot_block_until', 'rear_dingli_facing')}
        observation = dict(boundary='native_dungeon_damage.quote_attack', skill=skill,
                           resolved_spell=kwargs.get('resolved_spell'), quoted_at=kwargs.get('now'),
                           caster=combatant(caster), target=combatant(target), frame=self.frame())
        self.current['quotes'].append(observation)
        try:
            plan = original(skill, caster, target, **kwargs)
        except ValueError as error:
            observation['rejected'] = dict(type=type(error).__name__, reason=str(error))
            raise
        observation['plan'] = copy.deepcopy({key: plan[key] for key in
            ('skill_id', 'resolved_spell', 'quoted_at', 'expected_hp', 'new_hp', 'expected_dingli',
             'new_dingli', 'damage', 'dingli_damage', 'non_damaging', 'minimum_reach', 'maximum_reach',
             'distance', 'hits', 'notes') if key in plan})
        return plan

    def install(self):
        import native_dungeon_damage as damage
        import native_entry_runtime as entry_runtime
        r = self.runtime
        entry = r.c.active[0].entry_skills
        original_quote, original_snapshot, original_range = damage.quote_attack, entry_runtime._snapshot, entry.range_reason

        def quote(*args, **kwargs):
            return self.quote(original_quote, *args, **kwargs)

        def snapshot(owner, request, **kwargs):
            observation = None
            if self.current is not None and owner is r:
                observation = dict(request=copy.deepcopy(request), clock=r.clock())
                self.current['snapshots'].append(observation)
            try:
                context = original_snapshot(owner, request, **kwargs)
            except ValueError as error:
                if observation is not None:
                    observation['rejected'] = str(error)
                raise
            if observation is not None:
                observation['context'] = self.context_values(context)
            return context

        def range_reason(root, row, context):
            reason = original_range(root, row, context)
            if self.current is not None:
                self.current['range_checks'].append(dict(root=root, skill=row['id'], reason=reason,
                    context=self.context_values(context)))
            return reason

        def observe_emit(original, source):
            def emit(event, **values):
                if self.current is not None and event in (
                    'career_entry_accepted', 'career_entry_rejected', 'career_entry_phase_committed',
                    'entry_sequence_cancelled', 'dungeon_player_hit', 'dungeon_hit_rejected',
                    'dungeon_cast_rejected', 'dungeon_feedback_rejected'):
                    self.current['events'].append(dict(source=source, event=event, clock=r.clock(),
                                                       values=copy.deepcopy(values)))
                return original(event, **values)
            return emit

        self.hooks.enter_context(patch.object(damage, 'quote_attack', quote))
        self.hooks.enter_context(patch.object(entry_runtime, '_snapshot', snapshot))
        self.hooks.enter_context(patch.object(entry, 'range_reason', range_reason))
        self.hooks.enter_context(patch.object(r, 'emit', observe_emit(r.emit, 'runtime')))
        self.hooks.enter_context(patch.object(entry, 'emit', observe_emit(entry.emit, 'entry')))

    def begin(self, actor, number, flow, request):
        from skill_protocol import decode_cast_request
        self.current = dict(actor=actor, number=number, flow=flow, request=decode_cast_request(request),
                            snapshots=[], range_checks=[], quotes=[], events=[], checkpoints=[])
        self.current['before'] = self.frame()

    def mark(self, label):
        if self.current is not None:
            self.current['checkpoints'].append(dict(label=label, frame=self.frame()))

    def finish(self, accepted):
        trace = self.current
        trace.update(accepted=accepted, after=self.frame())
        self.current = None
        self.last_trace = trace
        return self.add(trace)

    def add(self, trace):
        before, after = trace['before']['target'], trace['after']['target']
        unchanged = (trace['accepted'] is True and before is not None and after is not None
                     and before['hp'][0] > 0 and before['hp'][0] == after['hp'][0])
        if not unchanged or self.recent and self.recent[-1]['actor'] != trace['actor']:
            self.recent.clear()
        if unchanged:
            self.recent.append(trace)
        return len(self.recent) == STALL_CASTS


def fingerprints():
    return {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCES}


def inventory(state):
    from native_items import NormalItem
    result = Counter()
    for item in state.items:
        result[item.template_id] += item.count if isinstance(item, NormalItem) else 1
    return result


def inspect_slots(camp):
    from yulingong_catalog import challenge_node, node_at
    slots = []
    for slot in range(1, 6):
        node = node_at(1, camp, slot)
        if node is None:
            slots.append(dict(slot=slot, exists=False))
            continue
        selected = challenge_node(1, camp, slot, [])
        slots.append(dict(slot=slot, node=int(node['Id']), plane=int(node['PlaneId']),
                          locked=node['Locked'], legal=selected is not None))
    return slots


def exercise(camp, slot, result, *, cast_limit=CAST_LIMIT, diagnose=False, capture=None):
    from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
    from native_dungeon_runtime import actor_id
    from native_dungeon_units import position
    from native_yulingong import random_reward_items, rows_for_wave
    from test_dungeon_runtime import request as cast_request
    from yulingong_catalog import node_at
    from yulingong_state import progress
    import dungeon_journal
    import yulingong_protocol as wire
    fixture = LocalCoordinatorFixture()
    packet_counts = Counter()
    finishes = []
    polls = 0
    observer = None
    started = time.monotonic()
    deadline = started + (DIAGNOSTIC_SECONDS if diagnose else NODE_SECONDS)

    def record(packets):
        packet_counts.update(hex(opcode(packet)) for packet in packets)
        for packet in packets:
            if opcode(packet) == wire.FINISH:
                values = struct.unpack_from('>7iB', packet, 12)
                finishes.append(dict(route=values[0], camp=values[1] + 1, slot=values[2] + 1,
                                     won=bool(values[3]), elapsed=values[4], kills=values[5],
                                     double=values[6], training=bool(values[7])))

    def poll(count=1, advance=0):
        nonlocal polls
        for _ in range(count):
            if advance:
                fixture.game.clock.advance(advance)
                fixture.game.wall_clock.advance(advance)
            record(fixture.c.poll_replies())
            polls += 1
            if observer is not None:
                observer.mark(f'after_poll_{polls}')

    try:
        fixture.setUp()
        c, game, store = fixture.c, fixture.game, fixture.store
        assert store.path.is_relative_to(game.fixture.f.root)
        assert progress(store.state.travel)['cleared_nodes'] == []
        result.update(temporary_store=str(store.path), initial_cleared=[],
                      initial_fixture_mutations=[], role_level=c.role['level'], career=c.role['career'],
                      initial_player_hp=list(store.state.powers[0]), casts=[], cast_budget=cast_limit)
        if not c.scene_ready:
            record(game.load(c, c.travel.location['map_id']))
        before_entry = copy.deepcopy(store.state)
        node = node_at(1, camp, slot)
        packets = fixture.send(wire.CHALLENGE, struct.pack('>4iB', 1, camp - 1, slot - 1, 0, 0))
        record(packets)
        reply = fixture.reply(packets, wire.CHALLENGE_REPLY)
        assert struct.unpack_from('>4iQ', reply, 12) == (1, camp - 1, slot - 1, 0, fixture.actor)
        loading = copy.deepcopy(store.state.travel['instance'])
        assert loading['phase'] == 'loading' and not loading['yulingong']['training']
        record(game.load(c, loading['map_id']))
        runtime = c._dungeon_runtime()
        assert runtime is c.yulingong_dungeon
        if diagnose:
            observer = NoDamageTrace(runtime, game)
            fixture.addCleanup(observer.hooks.close)
            observer.install()
            result['diagnostic_hook'] = dict(installed=True, before_first_combat_cast=True,
                battle_path='Same formal CHALLENGE/load, complete resource rows/waves and Coordinator.handle_request(0x172) loop.',
                stop='First five consecutive accepted casts on the same positive-HP target with unchanged HP.')
        assert runtime.context['phase'] == 'active' and store.state.travel['pending'] is None
        assert progress(store.state.travel)['stamina'] == progress(before_entry.travel)['stamina'] - int(node['Tili'])
        after_entry = copy.deepcopy(store.state)
        result.update(node=int(node['Id']), map=loading['map_id'], plane=loading['plane_id'],
                      total_rows=len(runtime.rows), configured_waves=sorted({row['wave'] for row in runtime.rows}),
                      stamina_before=progress(before_entry.travel)['stamina'],
                      stamina_after_entry=progress(after_entry.travel)['stamina'],
                      entry_currency_delta={key: after_entry.wallets.get(key, 0) - before_entry.wallets.get(key, 0)
                                            for key in after_entry.wallets
                                            if after_entry.wallets.get(key, 0) != before_entry.wallets.get(key, 0)},
                      spawned_by_wave={}, visited_waves=[], first_spawn_hp=None)
        last_player = (runtime.rows[0]['position']['x'] - 2000, runtime.rows[0]['position']['y'])
        stop_reason = 'cast_limit'
        for index in range(cast_limit):
            if time.monotonic() >= deadline:
                stop_reason = 'wall_time_limit'
                break
            if runtime.context['phase'] == 'complete':
                stop_reason = 'terminal'
                break
            if store.state.powers[0][0] <= 0:
                stop_reason = 'player_dead'
                break
            wave = runtime.context['yulingong']['wave']
            if wave not in result['visited_waves']:
                result['visited_waves'].append(wave)
                rows = rows_for_wave(runtime.rows, runtime.context)
                point = rows[0]['position']
                game.sample(c, point['x'] - 2000, point['y'], runtime.context['map_id'])
                expected = {actor_id(runtime.instance, row['boss_id']) for row in rows}
                for _ in range(2 * math.ceil(len(rows) / 64) + 4):
                    poll()
                    if expected <= set(runtime.dungeon_units):
                        break
                assert expected <= set(runtime.dungeon_units), ('incomplete_spawn', wave, len(expected), len(runtime.dungeon_units))
                result['spawned_by_wave'][str(wave)] = len(expected)
                if result['first_spawn_hp'] is None:
                    result['first_spawn_hp'] = list(runtime.dungeon_units[min(expected)]['hp'])
            living = [unit for unit in runtime.dungeon_units.values()
                      if unit['hp'][0] > 0 and unit['row']['wave'] == wave]
            assert living, ('no_living_current_wave', wave, len(runtime.context['dead']))
            target = min(living, key=lambda unit: math.dist(unit['physical'][:2], last_player))
            game.clock.advance(2)
            game.wall_clock.advance(2)
            physical, _ = position(target, game.clock())
            last_player = (physical[0] - 100, physical[1])
            game.sample(c, *last_player, runtime.context['map_id'])
            before_hp = {actor: hp[0] for actor, hp in runtime.context['hp'].items()}
            before_dead = set(runtime.context['dead'])
            flow = 3000 + index
            raw = cast_request(17100001, flow, target['actor'], actor=fixture.actor)
            if observer is not None:
                observer.begin(target['actor'], index + 1, flow, raw)
                observer.current['aim'] = dict(
                    selection_metric='nearest stored unit.physical XY to previous player XY',
                    position_source='native_dungeon_units.position(target, game.clock()) after +2 seconds',
                    interpolated_target=physical, submitted_player_xy=last_player,
                    offset_xy=(-100, 0), sample_fixture='wire_z=500, physical_z=1000, layer=0; no native_facing supplied')
            record(c.handle_request(0x172, raw))
            cast_result = copy.deepcopy(c.active[0].entry_skills.last_result)
            if observer is not None:
                observer.mark('after_handle_request')
            poll(advance=1)
            poll()
            changes = [dict(actor=actor, before=hp, after=runtime.context['hp'][actor][0])
                       for actor, hp in before_hp.items()
                       if actor in runtime.context['hp'] and runtime.context['hp'][actor][0] < hp]
            deaths = sorted(set(runtime.context['dead']) - before_dead)
            result['casts'].append(dict(number=index + 1, flow=flow, target=str(target['actor']),
                                        wave=wave, result=cast_result, hp_changes=changes,
                                        deaths=[str(actor) for actor in deaths],
                                        dead_total=len(runtime.context['dead']),
                                        player_hp=store.state.powers[0][0]))
            if observer is not None:
                stalled = observer.finish(cast_result.get('accepted') is True)
                result['casts'][-1]['same_target_unchanged_streak'] = len(observer.recent)
                if stalled:
                    stop_reason = 'five_accepted_same_target_hp_unchanged'
                    break
            if not cast_result.get('accepted'):
                stop_reason = 'skill_rejected'
                break
            if index == 0 or deaths or (index + 1) % 20 == 0:
                print(f'camp={camp} cast={index + 1} wave={wave} dead={len(runtime.context["dead"])}/{len(runtime.rows)} '
                      f'hits={len(changes)} player_hp={store.state.powers[0][0]}', flush=True)
        if runtime.context['phase'] == 'complete':
            stop_reason = 'terminal'
        if observer is not None:
            # 首次触发即保留现场；不再推进奖励/AI时钟，也不宣称全程验收通过。
            result.update(status='diagnostic_captured' if len(observer.recent) == STALL_CASTS else 'bounded_no_stall',
                          stop_reason=stop_reason, cast_count=len(result['casts']),
                          accepted_casts=sum(row['result'].get('accepted') is True for row in result['casts']),
                          dead_count=len(runtime.context['dead']), final_wave=runtime.context['yulingong']['wave'],
                          final_phase=runtime.context['phase'], final_player_hp=list(store.state.powers[0]),
                          diagnostic_traces=list(observer.recent) or ([observer.last_trace] if observer.last_trace else []),
                          reason_policy='Only actual range_checks, quote rejections/plans and emitted phase reasons; absence is unobserved.',
                          pre_exit_context=copy.deepcopy(runtime.context))
            if capture is not None:
                capture(result, 'before_exit')
            quit_packets = fixture.send(wire.QUIT, struct.pack('>i', 0))
            record(quit_packets)
            assert struct.unpack_from('>i', fixture.reply(quit_packets, wire.QUIT_REPLY), 12) == (0,)
            record(game.load(c, result['pre_exit_context']['origin']['map_id']))
            assert store.state.travel['instance'] is None and store.state.travel['pending'] is None
            fixture.assert_saved()
            result['exit_verified'] = True
            return result
        # 正常奖励轮询与重复轮询均走 Coordinator，不直接调用结算函数。
        poll(4, advance=2)
        state = store.state
        saved = copy.deepcopy(runtime.context)
        won = (saved['phase'] == 'complete' and len(saved['dead']) == len(runtime.rows)
               and int(node['Id']) in progress(state.travel)['cleared_nodes'])
        expected_rewards = Counter()
        if won:
            for item in random_reward_items(saved):
                expected_rewards[item['template']] += item['count']
        delivered = inventory(state) - inventory(after_entry)
        assert delivered == expected_rewards, ('unexpected_item_delivery', delivered, expected_rewards)
        journal = state.travel.get('dungeons', {})
        reward_key = dungeon_journal.reward_key(f'yulingong:{saved["id"]}:{node["Id"]}')
        if won:
            assert reward_key in journal.get('delivered', {})
            assert reward_key not in journal.get('pending', {})
            assert any(finish['won'] for finish in finishes)
            assert progress(state.travel)['forge_total_score'] == int(node.get('FirstPassForgeScore', 0))
        else:
            assert progress(state.travel)['cleared_nodes'] == []
            assert progress(state.travel)['forge_total_score'] == 0
            assert reward_key not in journal.get('pending', {}) and reward_key not in journal.get('delivered', {})
            assert not any(finish['won'] for finish in finishes)
        before_repeat = (copy.deepcopy(state.wallets), inventory(state), copy.deepcopy(journal))
        poll(2, advance=2)
        assert (store.state.wallets, inventory(store.state), store.state.travel.get('dungeons', {})) == before_repeat
        fixture.assert_saved()
        result.update(status='passed' if won else 'bounded_incomplete', stop_reason=stop_reason,
                      cast_count=len(result['casts']), accepted_casts=sum(bool(row['result'].get('accepted')) for row in result['casts']),
                      damaged_rows=sum(len(row['hp_changes']) for row in result['casts']),
                      dead_count=len(saved['dead']), final_wave=saved['yulingong']['wave'],
                      final_phase=saved['phase'], final_player_hp=list(store.state.powers[0]),
                      cleared_nodes=list(progress(store.state.travel)['cleared_nodes']),
                      forge_score=progress(store.state.travel)['forge_total_score'],
                      reward_poll_verified=True, reward_key=reward_key, expected_rewards=dict(expected_rewards),
                      delivered_items=dict(delivered), repeat_reward_poll_unchanged=True,
                      finish_packets=finishes, pre_exit_context=saved)
        quit_packets = fixture.send(wire.QUIT, struct.pack('>i', 0))
        record(quit_packets)
        quit_reply = fixture.reply(quit_packets, wire.QUIT_REPLY)
        assert struct.unpack_from('>i', quit_reply, 12) == (0,)
        record(game.load(c, saved['origin']['map_id']))
        assert store.state.travel['instance'] is None and store.state.travel['pending'] is None
        fixture.assert_saved()
        result['exit_verified'] = True
    except Exception as error:
        result.update(status='failed', error=f'{type(error).__name__}: {error}', traceback=traceback.format_exc())
        if observer is not None and observer.current is not None:
            result['interrupted_trace'] = observer.current
        print(f'camp={camp} FAILED: {error}', flush=True)
    finally:
        result.update(wall_seconds=round(time.monotonic() - started, 3), coordinator_polls=polls,
                      packets=dict(packet_counts), finish_packets=finishes)
        fixture.doCleanups()
    return result


def self_check():
    """纯内存检查诊断器，不导入宿主夹具、不创建Coordinator。"""
    import unittest
    from types import SimpleNamespace

    def trace(actor=1, before=612, after=612, accepted=True, number=1):
        return dict(actor=actor, accepted=accepted, number=number,
                    before=dict(target=dict(hp=(before, 3000))), after=dict(target=dict(hp=(after, 3000))))

    class Checks(unittest.TestCase):
        def test_fifth_same_target_unchanged_triggers(self):
            observer = NoDamageTrace(None, None)
            for number in range(1, 6):
                row = trace(number=number)
                row['other_target_damage'] = 1194
                self.assertEqual(observer.add(row), number == 5)
            self.assertEqual([row['number'] for row in observer.recent], [1, 2, 3, 4, 5])

        def test_switch_rejection_damage_healing_or_missing_target_resets(self):
            missing = trace()
            missing['after']['target'] = None
            for change in (trace(actor=2), trace(accepted=False), trace(after=404), trace(after=800), missing):
                observer = NoDamageTrace(None, None)
                for _ in range(4):
                    observer.add(trace())
                self.assertFalse(observer.add(change))
                self.assertEqual(len(observer.recent), int(change['actor'] == 2))

        def test_quote_returns_exact_result_and_records_zero_damage(self):
            observer, caster, target = self.quote_fixture()
            plan = dict(damage=0, distance=999, hits=[dict(hit=False, damage=0)])
            calls = []
            def original(*args, **kwargs):
                calls.append((args, kwargs))
                return plan
            self.assertIs(observer.quote(original, 17100001, caster, target, now=7), plan)
            self.assertEqual(len(calls), 1)
            self.assertEqual(observer.current['quotes'][0]['plan'], plan)
            self.assertEqual((caster.hp, target.hp), (100, 612))

        def test_quote_propagates_original_valueerror_and_oserror(self):
            for error in (ValueError('out_of_range'), OSError('fixture_io_error')):
                observer, caster, target = self.quote_fixture()
                def original(*args, **kwargs):
                    raise error
                with self.assertRaises(type(error)) as caught:
                    observer.quote(original, 17100001, caster, target)
                self.assertIs(caught.exception, error)
                observation = observer.current['quotes'][0]
                if isinstance(error, ValueError):
                    self.assertEqual(observation['rejected']['reason'], 'out_of_range')
                else:
                    self.assertNotIn('rejected', observation)

        def test_json_and_snapshot_copy(self):
            source = dict(position=[1, 2, 3, 0], target=1, original_native_facing_radians=0.5)
            snapshot = NoDamageTrace.context_values(source)
            source['position'][0] = 99
            self.assertEqual(snapshot['position'][0], 1)
            value = diagnostic_value(dict(trace=snapshot, expires=float('inf'), raw=b'abc'))
            self.assertEqual(json.loads(json.dumps(value, allow_nan=False)), value)

        def test_moving_live_pose_is_distinct_from_source_and_stored(self):
            source = dict(x=0, y=0, layer=0)
            node = dict(actor=9, row=dict(boss_id=326, position=source), hp=(612, 3000), dingli=(0, 100),
                        physical=(1000, 2000, 1000, 0), wire=(1000, 2000, 500, 0),
                        visible=True, enemy=True, aggro=True,
                        step=dict(begin=0, end_at=10, start=(1000, 2000, 1000, 0),
                                  end=(2000, 2000, 1000, 0), wire_end=(2000, 2000, 500, 0)))
            sample = dict(received_at=5, sample=dict(physical_position=[1400, 2000, 1000],
                                                    position=[1400, 2000, 500, 0]))
            entry = SimpleNamespace(clock=lambda: 5, pending=None, issued={}, generation=1,
                                    state=dict(status={}, buffs={}))
            runtime = SimpleNamespace(clock=lambda: 5, scene='fixture', mall=SimpleNamespace(actor=7),
                c=SimpleNamespace(active=[SimpleNamespace(entry_skills=entry)]), dungeon_units={9: node},
                terrain=SimpleNamespace(player_sample_record=lambda *args, **kwargs: copy.deepcopy(sample)),
                context=dict(map_id=44001, hp={'9': [612, 3000]}, phase='active', yulingong=dict(wave=1)),
                boss=node, store=SimpleNamespace(state=SimpleNamespace(powers={0: (100, 100)})),
                effect=SimpleNamespace(powers={3: (0, 100)}),
                document_control=SimpleNamespace(actor=9, no_jump_until=0, stagger_until=0, stop_at=0))
            observer = NoDamageTrace(runtime, SimpleNamespace(wall_clock=lambda: 17))
            observer.current = dict(actor=9, request=dict(caster_direction=0.0))
            before = copy.deepcopy(node)
            frame = observer.frame()
            self.assertEqual(frame['target']['source_position'], source)
            self.assertEqual(frame['target']['stored_physical'][0], 1000)
            self.assertEqual(frame['target']['interpolated_physical'][0], 1500)
            self.assertEqual(frame['target']['interpolated_wire'][0], 1500)
            self.assertEqual(frame['geometry']['distance_3d'], 100)
            self.assertEqual(frame['geometry']['bearing_radians'], 0)
            self.assertIsNone(frame['geometry']['native_facing'])
            self.assertTrue(frame['player_sample']['fresh_at_bridge'])
            self.assertEqual(node, before)

        def quote_fixture(self):
            observer = NoDamageTrace(SimpleNamespace(mall=SimpleNamespace(actor=7)), None)
            observer.current = dict(quotes=[])
            observer.frame = lambda: dict(clock=7)
            fields = dict(position=(1, 2, 1000, 0), hp=612, max_hp=3000, dingli=0, max_dingli=100,
                          visible=True, enemy=True, alive=True, hp_floor=0, dingli_locked=False,
                          cannot_block_until=0, rear_dingli_facing=None)
            caster = SimpleNamespace(**dict(fields, actor_id=7, hp=100, kind='player'))
            target = SimpleNamespace(**dict(fields, actor_id=9, kind='npc'))
            return observer, caster, target

    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    return 0 if result.wasSuccessful() else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camps', type=int, nargs='+', choices=(2, 4), default=(2, 4))
    parser.add_argument('--run-diagnostic', action='store_true', help='协调重型位后才显式运行一个营地')
    parser.add_argument('--diagnostic-casts', type=int, default=DIAGNOSTIC_CASTS,
                        help='正式入场完整战斗路径，最多900次；首次连续5次无伤立即停止')
    parser.add_argument('--self-check', action='store_true', help='仅测试诊断器，无Coordinator/存档/战斗')
    args = parser.parse_args()
    if args.self_check:
        if args.run_diagnostic:
            parser.error('--self-check与--run-diagnostic不能同时使用')
        return self_check()
    if not 1 <= args.diagnostic_casts <= DIAGNOSTIC_CASTS:
        parser.error('--diagnostic-casts仅允许1..900')
    if not args.run_diagnostic:
        print(json.dumps(dict(status='prepared_not_run', heavy_slot='released_for_Hilbert',
            trigger='same actor, five consecutive accepted casts with unchanged positive target HP',
            aim='live interpolated target XY minus (100,0); source row only used for wave spawn setup',
            diagnostic_casts=args.diagnostic_casts, wall_seconds=DIAGNOSTIC_SECONDS,
            battle_path='Full existing exercise path; hook observes every cast from formal entry through natural waves.',
            restart='Fresh temporary LocalCoordinatorFixture and formal challenge; no seeded deaths or cleared nodes.',
            reports_by_camp={str(camp): str(path) for camp, path in DIAGNOSTIC_REPORTS.items()}, coordinator_initialized=False,
            execution='After coordination: --run-diagnostic --camps 2 OR --run-diagnostic --camps 4'),
            ensure_ascii=False, indent=2))
        return 0
    camps = tuple(dict.fromkeys(args.camps))
    if len(camps) != 1:
        parser.error('每次完整路径诊断只允许--camps 2或--camps 4')
    camp = camps[0]
    report = dict(policy='local-offline-five-accepted-no-damage-diagnostic-v1', route=1,
        cast_limit_per_node=args.diagnostic_casts, wall_seconds_per_node=DIAGNOSTIC_SECONDS,
        trigger_count=STALL_CASTS, source_before=fingerprints(), production_writes=False,
        npc_hp_dead_completion_reward_mutations=False,
        scope='Fresh formal entry through all natural resource waves; no seeded HP/deaths/progress or historical snapshot reconstruction. Stop at first stall; no post-trigger reward/AI polls.',
        reason_policy='No reason means unobserved, not an invented no-hit diagnosis.', camps=[])

    def capture(row, stage):
        report['camps'] = [row]
        report['source_after'] = fingerprints()
        report['concurrent_source_changes'] = [name for name in SOURCES
            if report['source_before'][name] != report['source_after'][name]]
        report['status'] = row['status']
        report['write_stage'] = stage
        DIAGNOSTIC_REPORTS[camp].write_text(json.dumps(diagnostic_value(report), ensure_ascii=False,
                                                      indent=2, allow_nan=False), encoding='utf8')

    with patch('gm_core.backup_store'):
        slots = inspect_slots(camp)
        row = dict(camp=camp, slots_from_empty_progress=slots)
        legal = [entry for entry in slots if entry.get('legal')]
        if not legal:
            row.update(status='locked_no_legal_node', cast_count=0)
        else:
            row = exercise(camp, legal[0]['slot'], row, cast_limit=args.diagnostic_casts, diagnose=True, capture=capture)
    capture(row, 'after_cleanup')
    print(f'{report["status"]}: {DIAGNOSTIC_REPORTS[camp]}', flush=True)
    return 2 if report['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
