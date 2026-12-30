"""临时角色、单个真实资源NPC，验证最终技能死亡的羽林宫提交边界。

仅将营地2的战斗输入缩为首个原始NPC；不改HP/dead/完成状态，不代表全营地验收。
"""
import copy
import hashlib
import json
from pathlib import Path
from random import Random
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
from native_dungeon_runtime import actor_id
from native_dungeon_units import position
from test_dungeon_runtime import request as cast_request
from static.movement.test_native_jump_cleanup import frame
import native_entry_runtime as entry_runtime
import native_career_phase_guard as phase_guard
import native_career_speed_owner as speed
from yulingong_growth import add_exp, panel_snapshot


def store_diff(expected, actual):
    result = []

    def compare(left, right, path):
        if left == right:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys(), key=str):
                if key not in left or key not in right:
                    result.append(dict(path=path + [str(key)], expected=left.get(key), actual=right.get(key)))
                else:
                    compare(left[key], right[key], path + [str(key)])
        else:
            result.append(dict(path=path, expected=copy.deepcopy(left), actual=copy.deepcopy(right)))

    compare(vars(expected), vars(actual), [])
    return result


class VictoryPhaseCommitTests(LocalCoordinatorFixture):
    def setUp(self):
        sources = ('tianbofu_dungeon.py', 'native_career_phase_bridge.py',
                   'native_career_action_owner.py', 'native_entry_runtime.py',
                   'native_yulingong.py', 'career_session.py')
        before = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
        super().setUp()

        def versions():
            after = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
            print('victory phase versions:', json.dumps(dict(before=before,
                  changed=[name for name in sources if before[name] != after[name]])))

        self.addCleanup(versions)

    def prepare_battle(self, *, level_up=False):
        if level_up:
            draft = copy.deepcopy(self.store.state)
            amount = panel_snapshot(draft)['exp_to_next'] - 10
            add_exp(draft, amount)
            self.store._commit(draft)
        context, _ = self.game.enter(self.c, camp=2)
        runtime = self.c._dungeon_runtime()
        runtime.rng = Random(0)
        self.assertEqual(len(runtime.rows), 576)
        runtime.rows = runtime.rows[:1]
        row = runtime.rows[0]
        self.game.spawn_rows(self.c, row, context['map_id'])
        unit = runtime.dungeon_units[actor_id(context['id'], row['boss_id'])]
        self.assertEqual(unit['hp'], (row['max_hp'], row['max_hp']))
        self.game.sample(self.c, unit['physical'][0] - 100, unit['physical'][1], context['map_id'])
        self.c.handle_request(0x172, frame(1105013, self.actor, 26000))
        entry = self.c.active[0].entry_skills
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.c.poll_replies()
        self.assertIn(speed.KEY, entry.state['status'])
        return runtime, unit

    def fight(self, runtime, unit, *, stop_when=None):
        entry = self.c.active[0].entry_skills
        trace = []
        try:
            # 单次随机命中不能保证伤害；100次为隔离NPC诊断上限，不改变战斗规则。
            for index in range(100):
                self.game.clock.advance(2)
                self.game.wall_clock.advance(2)
                physical, _ = position(unit, self.game.clock())
                self.game.sample(self.c, physical[0] - 100, physical[1], runtime.context['map_id'])
                row = dict(number=index + 1, flow=27000 + index,
                           hp_before=list(unit['hp']))
                trace.append(row)
                raw = cast_request(17100001, row['flow'], unit['actor'], actor=self.actor)
                self.c.handle_request(0x172, raw)
                row.update(result=copy.deepcopy(entry.last_result), hp_after=list(unit['hp']))
                self.assertTrue(row['result']['accepted'], row)
                if stop_when is not None and stop_when():
                    return
                for _ in range(20):
                    self.game.clock.advance(.25)
                    self.game.wall_clock.advance(.25)
                    physical, _ = position(unit, self.game.clock())
                    self.game.sample(self.c, physical[0] - 100, physical[1], runtime.context['map_id'])
                    self.c.poll_replies()
                    row.update(hp_after=list(unit['hp']),
                               saved_hp=copy.deepcopy(runtime.context['hp'].get(str(unit['actor']))),
                               phase=runtime.context['phase'])
                    if stop_when is not None and stop_when():
                        return
                    if runtime.context['phase'] == 'complete':
                        return
                    if entry.pending is None:
                        break
                self.assertIsNone(entry.pending, '真实pending未在5秒测试时钟内完成：' + repr(entry.pending))
            self.fail('单个原始NPC在100次真实普攻内未完成')
        except Exception:
            if trace:
                trace[-1]['hp_after'] = list(unit['hp'])
            print('victory battle failure casts:', json.dumps(trace, ensure_ascii=False, default=str))
            raise

    def test_final_death_growth_and_speed_share_one_store_before_profile_install(self):
        runtime, unit = self.prepare_battle(level_up=True)
        events = []
        differences = []
        original_commit = self.store._commit
        original_speed = speed.install_after_store
        original_accept = entry_runtime._accept
        prepare, install = runtime.yulingong_transaction
        in_phase = False
        preparation_differences = []

        def prepare_profile(draft):
            before = copy.deepcopy(draft)
            profile = prepare(draft)
            if draft.travel['instance']['phase'] == 'complete':
                preparation_differences.append(store_diff(before, draft))
            return profile

        def accept(*args, **kwargs):
            nonlocal in_phase
            in_phase = True
            try:
                return original_accept(*args, **kwargs)
            finally:
                in_phase = False

        def commit(draft, **kwargs):
            final = in_phase and draft.travel['instance']['phase'] == 'complete'
            if final:
                events.append('store')
            return original_commit(draft, **kwargs)

        def install_speed(proposal, **kwargs):
            if in_phase and self.store.state.travel['instance']['phase'] == 'complete':
                events.append('speed')
                differences.append(store_diff(proposal.expected_store, self.store.state))
                self.assertIsNot(self.store.state, proposal.store_object)
            return original_speed(proposal, **kwargs)

        def install_profile(profile):
            if in_phase and self.store.state.travel['instance']['phase'] == 'complete':
                events.append('profile')
            return install(profile)

        runtime.yulingong_transaction = (prepare_profile, install_profile)
        try:
            with patch.object(self.store, '_commit', side_effect=commit), \
                    patch.object(entry_runtime, '_accept', side_effect=accept), \
                    patch.object(speed, 'install_after_store', side_effect=install_speed):
                self.fight(runtime, unit)
        finally:
            print('victory phase evidence:', json.dumps(dict(events=events, store_differences=differences),
                                                       ensure_ascii=False, default=str))
            print('victory preparation actual diff:', json.dumps(preparation_differences,
                                                               ensure_ascii=False, default=str))
        self.assertEqual(events, ['store', 'speed', 'profile'])
        self.assertEqual(differences, [[]])
        self.assertEqual(unit['hp'][0], 0)
        self.assertIn(unit['actor'], runtime.context['dead'])
        self.assertEqual(runtime.context['yulingong']['cycle_result'], 'win')
        self.assertEqual(panel_snapshot(self.store.state)['level'], 2)
        self.assertEqual(self.c.profile['_yulingong_local']['growth']['max_hp_multiplier'],
                         self.c.compose_live_profile(self.store.state)['_yulingong_local']['growth']['max_hp_multiplier'])
        self.assert_saved()

    def test_final_death_disk_failure_keeps_save_and_profile_uninstalled(self):
        runtime, unit = self.prepare_battle(level_up=True)
        entry = self.c.active[0].entry_skills
        prepare, install = runtime.yulingong_transaction
        original_commit = self.store._commit
        original_invoke = phase_guard.invoke
        original_speed = speed.install_after_store
        original_emit = runtime.emit
        before = {}
        delivered = {}
        events = []
        exceptions = []
        final_attempts = 0
        in_phase = False

        def snapshot():
            return dict(state=copy.deepcopy(self.store.state),
                        state_object=self.store.state, disk=self.store.path.read_bytes(),
                        profile=copy.deepcopy(self.c.profile), entry_profile=entry.profile,
                        generation=entry.generation, hp=unit['hp'])

        def commit(draft, **kwargs):
            nonlocal final_attempts
            if in_phase and draft.travel['instance']['phase'] == 'complete':
                final_attempts += 1
                if final_attempts == 1:
                    before.update(snapshot())
                    events.append('store_failed')
                    raise OSError('victory phase focused disk failure')
                events.append('store')
            return original_commit(draft, **kwargs)

        def invoke(owner, controller, packet, callback):
            nonlocal in_phase
            in_phase = True
            try:
                result = original_invoke(owner, controller, packet, callback)
                if before and not delivered:
                    queued = controller._career_phase_retries[packet]
                    delivered.update(snapshot(), packet=packet, result=list(result),
                                     attempts=queued['attempts'], next_at=queued['next_at'])
                    events.append('retry_queued')
                return result
            finally:
                in_phase = False

        def emit(event, *args, **kwargs):
            if event == 'career_description_phase_exception':
                exceptions.append(copy.deepcopy(kwargs))
            return original_emit(event, *args, **kwargs)

        def install_speed(proposal, **kwargs):
            if in_phase and self.store.state.travel['instance']['phase'] == 'complete':
                events.append('speed')
                self.assertEqual(store_diff(proposal.expected_store, self.store.state), [])
            return original_speed(proposal, **kwargs)

        def install_profile(profile):
            events.append('profile')
            return install(profile)

        runtime.yulingong_transaction = (prepare, install_profile)
        with patch.object(self.store, '_commit', side_effect=commit), \
                patch.object(phase_guard, 'invoke', side_effect=invoke), \
                patch.object(speed, 'install_after_store', side_effect=install_speed), \
                patch.object(runtime, 'emit', side_effect=emit):
            self.fight(runtime, unit, stop_when=lambda: bool(delivered))
            self.assertTrue(delivered)
            self.assertEqual(final_attempts, 1)
            self.assertEqual(events, ['store_failed', 'retry_queued'])
            self.assertIs(delivered['state_object'], before['state_object'])
            self.assertEqual(delivered['state'], before['state'])
            self.assertEqual(delivered['disk'], before['disk'])
            self.assertEqual(delivered['profile'], before['profile'])
            self.assertIs(delivered['entry_profile'], before['entry_profile'])
            self.assertEqual(delivered['generation'], before['generation'])
            self.assertEqual(delivered['hp'], before['hp'])
            self.assertGreater(delivered['hp'][0], 0)
            self.assertEqual(delivered['state'].travel['instance']['phase'], 'active')
            self.assertEqual(delivered['result'], [])
            self.assertEqual(delivered['attempts'], 1)
            self.assertEqual(len(exceptions), 1)
            self.assertEqual(exceptions[0]['error'], 'victory phase focused disk failure')
            self.assertTrue(exceptions[0]['retry'])
            self.assertTrue(exceptions[0]['store_unchanged'])
            self.assertEqual(exceptions[0]['attempt'], 1)
            self.assertIn(delivered['packet'], entry._career_phase_retries)
            print('victory failed write delivery:', json.dumps(dict(events=list(events),
                  store_differences=store_diff(before['state'], delivered['state']),
                  save_sha256=hashlib.sha256(delivered['disk']).hexdigest(),
                  profile_unchanged=delivered['profile'] == before['profile'],
                  exception_events=exceptions), ensure_ascii=False))

            # 原phase在既有IO退避后重试一次；不重发C2S、不重新注入伤害。
            delay = max(0, delivered['next_at'] - self.game.clock()) + .001
            self.game.clock.advance(delay)
            self.game.wall_clock.advance(delay)
            physical, _ = position(unit, self.game.clock())
            self.game.sample(self.c, physical[0] - 100, physical[1], runtime.context['map_id'])
            self.c.poll_replies()
        self.assertEqual(final_attempts, 2)
        self.assertEqual(events, ['store_failed', 'retry_queued', 'store', 'speed', 'profile'])
        self.assertEqual(len(exceptions), 1)
        self.assertNotIn(delivered['packet'], entry._career_phase_retries)
        self.assertEqual(runtime.context['phase'], 'complete')
        self.assertEqual(runtime.context['yulingong']['cycle_result'], 'win')
        self.assertEqual(unit['hp'][0], 0)
        self.assertEqual(panel_snapshot(self.store.state)['level'], 2)
        self.assertEqual(panel_snapshot(self.store.state)['exp'], 0)
        self.assert_saved()
        print('victory failed write single retry:', json.dumps(dict(events=events,
              final_store_attempts=final_attempts, successful_final_stores=final_attempts - 1)))


if __name__ == '__main__':
    unittest.main()
