"""羽林宫失败接线：内存Store、真实失败/周期函数，不起Coordinator或客户端。"""
import copy
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import native_yulingong as ylg
import tianbofu_dungeon as dungeon
import yulingong_fire as fire
from story_dungeon import StoryDungeon
from tianbofu_dungeon import TianbofuDungeon
from yulingong_state import initial


class RuntimeFailureTests(unittest.TestCase):
    def setUp(self):
        self.mono = 0.
        self.events = []
        self.commits = []
        self.failure_drafts = []
        self.save_error = None
        self.store = NS(wall_clock=lambda: 1000.25 + self.mono,
                        assert_current_save=Mock())
        self.runtime = object.__new__(TianbofuDungeon)
        r = self.runtime
        r.c = NS(active=(None, None, NS(store=self.store, actor=7)))
        r.clock = lambda: self.mono
        r.active = lambda: True
        r.instance = 123
        r.reference_run_started = 0.
        r.rows = [{'boss_id': 99}]
        r.dead_at = None
        r.checkpoint = (1, 2, 3, 0)
        r.tianbofu_notified = False
        r.tianbofu_walks = {}
        r.tianbofu_wave = NS(ground_query=None)
        r.dungeon_units = {}
        r.yulingong_phase_notice = None
        r.yulingong_event_status = None
        r.yulingong_reward_spawned = False
        r._reward_poll = lambda: []
        r._poll_wave = lambda: []
        r._clear_casts = lambda: []
        r._wood_event_sync = lambda: []
        r._wood_event_packets = lambda *names: [str(names).encode()]
        r._fire_event_packets = lambda *names: [str(names).encode()]
        r._fire_ui = lambda **kwargs: [b'fire-ui']
        r.emit = lambda *args, **kwargs: None
        self.addCleanup(patch.stopall)
        self.parent = patch.object(StoryDungeon, '_commit', autospec=True,
                                   side_effect=self.parent_commit).start()
        patch.object(StoryDungeon, 'before_leave', autospec=True,
                     side_effect=self.parent_leave).start()
        patch.object(dungeon, 'wood_event', return_value={'logic_id': 44101}).start()
        patch.object(dungeon, 'actor_membership', return_value=b'leave-event').start()
        patch.object(dungeon.yulingong_wire, 'finished', return_value=b'finished').start()
        patch.object(ylg, 'campaign_nodes', return_value=(list(range(1, 7)), 6,
                                                        list(range(1, 6)))).start()
        patch.object(ylg, 'scene_for', side_effect=lambda route, plane:
                     dict(activity_map_id=plane, plane_id=plane, node_id=6)).start()
        self.real_failure = ylg.prepare_failure
        self.failure = patch.object(ylg, 'prepare_failure',
                                    side_effect=self.prepare_failure).start()

    def seed(self, kind='plain', *, training=False, started=False, plane=43001):
        plane = plane if kind == 'fire' else 41001 if kind == 'wood' else 42001
        challenge = dict(level=1, node_id=6, camp_pos=6, node_pos=5,
                         training=training, double_drop=0, wave=0)
        context = dict(id=123, map_id=plane, plane_id=plane, created=1000,
                       phase='active', dead=[], hp={}, casts=[], yulingong=challenge)
        if kind == 'fire':
            challenge['fire'] = fire.initial(plane, 1000.25)
        if kind == 'wood':
            challenge['wood'] = dict(phase='boss' if started else 'capture', score=0,
                                     rings=5, captured=[], baby_buffs=0, reward_tier=None)
        self.store.state = NS(travel={'instance': context, 'pending': None,
                                      'yulingong': initial(1000)},
                              powers={0: (100, 100), 1: (50, 50)}, gm_history={})
        if kind == 'fire' and started and plane != 43004:
            fire.action(self.store.state, 'start', 1000.25)
        return context

    def prepare_failure(self, proposed, *, now):
        self.assertEqual(proposed.travel['instance']['phase'], 'complete')
        self.assertIs(type(now), int)
        self.assertEqual(now, int(self.store.wall_clock()))
        self.failure_drafts.append(proposed)
        self.events.append('failure')
        return self.real_failure(proposed, now=now)

    def parent_commit(self, runtime, proposed, *, after_store=None, resetting_encounter=False):
        self.events.append('store')
        if self.save_error is not None:
            raise self.save_error
        current = runtime.context
        if current and 'wood' in current.get('yulingong', {}):
            ylg.validate_wood_commit(runtime, proposed)
        self.commits.append(proposed)
        self.store.state = copy.deepcopy(proposed)
        if after_store is not None:
            after_store()
        return [b'stored']

    def parent_leave(self, runtime):
        self.events.append('leave')
        return [b'left']

    def assert_failure(self, *, training=False):
        context = self.runtime.context
        self.assertEqual(context['phase'], 'complete')
        self.assertEqual(context['yulingong']['cycle_result'], 'training' if training else 'loss')
        row = self.store.state.travel['yulingong']['local']['cycles']['1']
        self.assertEqual(row['boss_failures'], {} if training else {'6': 1})
        self.assertFalse(row['pending_round'])
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], [])
        self.assertIsNone(self.store.state.travel['yulingong']['local']['season']['observed'])
        finished = [proposed for proposed in self.commits
                    if proposed.travel['instance']['phase'] == 'complete']
        self.assertEqual(len(finished), 1)
        self.assertTrue(any(proposed is finished[0] for proposed in self.failure_drafts))

    def bind_real_transaction(self):
        self.runtime.c.profile = {'primary': [0] * 6, 'fight': [350000] + [0] * 168,
                                  '_ratings': {'zhanli': 999999}}
        prepared = {'primary': [0] * 6, 'fight': [700000] + [0] * 168,
                    '_ratings': {'zhanli': 999999}}
        prepare = Mock(return_value=(prepared, {0: (200, 200), 1: (100, 100)}))
        synchronize = Mock(return_value=[b'actual-profile'])
        service = ylg.Yulingong(self.runtime.c, lambda *args, **kwargs: None,
                               prepare_profile=prepare, post_commit=synchronize)
        self.runtime.yulingong_transaction = (service.prepare_runtime_commit, service.post_commit)
        patch.object(ylg, 'master_node_ids',
                     side_effect=lambda level: [6] if level == 4 else []).start()
        return service, prepare, synchronize

    def test_all_four_fire_deadlines_record_failure_once(self):
        for plane, limit in fire.TIME_LIMITS.items():
            with self.subTest(plane=plane):
                self.seed('fire', started=True, plane=plane)
                self.mono = limit
                self.runtime.poll_replies()
                self.assert_failure()
                self.assertEqual(self.runtime.context['yulingong']['fire']['phase'], 'failed')
                self.runtime.poll_replies()
                self.assertEqual(len(self.commits), 1)
                self.commits.clear()
                self.runtime.tianbofu_notified = False
                self.mono = 0.

    def test_fire_action_crossing_deadline_and_receipt_replay_are_idempotent(self):
        self.seed('fire', started=True)
        self.mono = 300.
        packets = self.runtime.fire_action('heat', 'a' * 32)
        self.assert_failure()
        self.assertIn(b'stored', packets)
        before = copy.deepcopy(self.store.state)
        self.runtime.fire_action('heat', 'a' * 32)
        self.assertEqual(self.store.state, before)
        self.assertEqual(len(self.commits), 1)
        self.store.assert_current_save.assert_called_once()

    def test_wood_capture_and_boss_deadlines_pass_actual_exact_commit_guard(self):
        for started in (False, True):
            with self.subTest(started=started):
                self.seed('wood', started=started)
                self.mono = 300.
                self.runtime.poll_replies()
                self.assert_failure()
                self.assertEqual(self.runtime.context['yulingong']['wood']['phase'], 'failed')
                self.runtime.poll_replies()
                self.assertEqual(len(self.commits), 1)
                self.commits.clear()
                self.runtime.tianbofu_notified = False
                self.mono = 0.

    def test_real_runtime_failure_callback_preserves_exact_wood_guard(self):
        self.seed('wood')
        service, prepare, synchronize = self.bind_real_transaction()
        with patch.object(service, '_observe', wraps=service._observe) as observe:
            self.mono = 300.
            self.runtime.poll_replies()
            self.assert_failure()
            prepare.assert_not_called()
            observe.assert_not_called()
            synchronize.assert_not_called()

    def test_first_win_observes_prepared_profile_once_and_syncs_after_store(self):
        self.seed()
        service, prepare, synchronize = self.bind_real_transaction()
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['yulingong']['local'] = {'growth': {'level': 2, 'exp': 0, 'talents': {}}}
        proposed.travel['yulingong']['cleared_nodes'] = [6]
        proposed.travel['instance']['phase'] = 'complete'
        proposed.travel['instance']['yulingong']['cycle_result'] = 'win'
        with patch.object(service, '_observe', wraps=service._observe) as observe:
            packets = self.runtime._commit(proposed)
            value = self.store.state.travel['yulingong']['local']['season']['observed']
            self.assertEqual(value, {'highest_level': 4, 'highest_zhanli': 70000})
            self.assertEqual(self.store.state.powers[0], (200, 200))
            self.assertIn(b'actual-profile', packets)
            self.runtime._commit(copy.deepcopy(self.store.state))
            prepare.assert_called_once_with(proposed)
            observe.assert_called_once()
            synchronize.assert_called_once()

    def test_win_without_growth_change_uses_actual_profile_without_recomposing(self):
        self.seed()
        service, prepare, synchronize = self.bind_real_transaction()
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['yulingong']['cleared_nodes'] = [6]
        proposed.travel['instance']['phase'] = 'complete'
        proposed.travel['instance']['yulingong']['cycle_result'] = 'win'
        with patch.object(service, '_observe', wraps=service._observe) as observe:
            self.runtime._commit(proposed)
            expected = {'highest_level': 4, 'highest_zhanli': 35000}
            self.assertEqual(self.store.state.travel['yulingong']['local']['season']['observed'],
                             expected)
            prepare.assert_not_called()
            synchronize.assert_not_called()
            later = copy.deepcopy(self.store.state)
            later.travel['yulingong']['local']['growth'] = {'level': 2, 'exp': 0, 'talents': {}}
            self.runtime._commit(later)
            prepare.assert_called_once_with(later)
            synchronize.assert_called_once()
            observe.assert_called_once()
            self.assertEqual(self.store.state.travel['yulingong']['local']['season']['observed'],
                             expected)

    def test_native_fire_death_crossing_tick_deadline_prepares_loss(self):
        self.seed('fire', started=True)
        self.mono = 301.
        proposed = copy.deepcopy(self.store.state)
        rows = [dict(boss_id=99, wave=0, template_id=2698001)]
        ylg.prepare_death(proposed, rows, ylg.actor_id(123, 99),
                          now=int(self.store.wall_clock()))
        self.runtime._commit(proposed)
        self.assert_failure()

    def test_player_death_uses_existing_five_second_window_for_each_family(self):
        for kind, started in (('plain', False), ('wood', False), ('wood', True),
                              ('fire', False), ('fire', True)):
            with self.subTest(kind=kind, started=started):
                self.seed(kind, started=started)
                self.store.state.powers[0] = (0, 100)
                self.runtime.poll_replies()
                self.assertEqual(self.runtime.context['phase'], 'active')
                self.assertFalse(self.commits)
                self.mono = 5.
                self.runtime.poll_replies()
                self.assert_failure()
                if kind == 'fire':
                    fire.validate(self.runtime.context['yulingong']['fire'], self.runtime.context)
                self.commits.clear()
                self.runtime.tianbofu_notified = False
                self.mono = 0.

    def test_active_early_leave_records_before_parent_cleanup_and_only_once(self):
        for kind in ('plain', 'wood', 'fire'):
            with self.subTest(kind=kind):
                self.seed(kind)
                self.events.clear()
                self.runtime.before_leave()
                self.assert_failure()
                self.assertLess(self.events.index('failure'), self.events.index('store'))
                self.assertLess(self.events.index('store'), self.events.index('leave'))
                self.runtime.before_leave()
                self.assertEqual(len(self.commits), 1)
                if kind == 'fire':
                    fire.validate(self.runtime.context['yulingong']['fire'], self.runtime.context)
                self.commits.clear()

    def test_expired_wood_leave_does_not_double_charge_after_poll(self):
        self.seed('wood')
        self.mono = 300.
        self.runtime.before_leave()
        self.assert_failure()

    def test_training_timeout_death_and_early_leave_never_consume_budget(self):
        cases = [(kind, operation) for kind in ('fire', 'wood', 'plain')
                 for operation in ('timeout', 'death', 'leave')
                 if kind != 'plain' or operation != 'timeout']
        for kind, operation in cases:
            with self.subTest(kind=kind, operation=operation):
                self.seed(kind, training=True, started=True)
                if operation == 'timeout':
                    self.mono = 300.
                    self.runtime.poll_replies()
                elif operation == 'death':
                    self.store.state.powers[0] = (0, 100)
                    self.runtime.dead_at = 0.
                    self.runtime.poll_replies()
                else:
                    self.runtime.before_leave()
                self.assert_failure(training=True)
                self.runtime.before_leave()
                self.assertEqual(len(self.commits), 1)
                self.commits.clear()
                self.runtime.tianbofu_notified = False
                self.mono = 0.

    def test_already_completed_win_or_loss_is_not_reclassified_on_leave(self):
        for result in ('win', 'loss', 'training'):
            with self.subTest(result=result):
                context = self.seed()
                context['phase'] = 'complete'
                context['yulingong']['cycle_result'] = result
                before = copy.deepcopy(self.store.state)
                self.runtime.before_leave()
                self.assertEqual(self.store.state, before)
                self.assertFalse(self.commits)
                self.failure.assert_not_called()

    def test_failure_save_error_leaves_original_draft_retryable(self):
        self.seed('wood')
        self.mono = 300.
        before = copy.deepcopy(self.store.state)
        self.save_error = OSError('failure disk')
        with self.assertRaisesRegex(OSError, 'failure disk'):
            self.runtime.poll_replies()
        self.assertEqual(self.store.state, before)
        self.assertFalse(self.commits)
        self.assertFalse(self.runtime.tianbofu_notified)
        self.save_error = None
        self.runtime.poll_replies()
        self.assert_failure()

    def test_failure_preparation_error_does_not_reach_store_or_cleanup(self):
        self.seed()
        before = copy.deepcopy(self.store.state)
        self.failure.side_effect = ValueError('cycle input')
        with self.assertRaisesRegex(ValueError, 'cycle input'):
            self.runtime.before_leave()
        self.assertEqual(self.store.state, before)
        self.parent.assert_not_called()
        self.assertNotIn('leave', self.events)

    def test_early_leave_save_error_keeps_active_state_and_does_not_cleanup(self):
        self.seed('fire')
        before = copy.deepcopy(self.store.state)
        self.save_error = OSError('leave disk')
        with self.assertRaisesRegex(OSError, 'leave disk'):
            self.runtime.before_leave()
        self.assertEqual(self.store.state, before)
        self.assertNotIn('leave', self.events)
        self.save_error = None
        self.runtime.before_leave()
        self.assert_failure()

    def test_other_dungeon_leave_does_not_call_failure_or_transaction(self):
        context = self.seed()
        del context['yulingong']
        self.runtime.yulingong_transaction = (Mock(), Mock())
        with patch.object(dungeon, 'encounter', return_value=None):
            self.assertEqual(self.runtime.before_leave(), [b'left'])
        self.failure.assert_not_called()
        self.parent.assert_not_called()
        self.runtime.yulingong_transaction[0].assert_not_called()

    def test_transaction_prepare_store_after_store_sync_order_and_arguments(self):
        self.seed()
        proposed = copy.deepcopy(self.store.state)
        profile = {'zhanli': 123}
        def prepare(value):
            self.assertIs(value, proposed)
            self.events.append('prepare')
            value.powers[0] = (150, 150)
            return profile
        def synchronize(value):
            self.assertIs(value, profile)
            self.assertEqual(self.store.state.powers[0], (150, 150))
            self.events.append('sync')
            return [b'profile']
        self.runtime.yulingong_transaction = (prepare, synchronize)
        after = lambda: self.events.append('after_store')
        packets = self.runtime._commit(proposed, after_store=after, resetting_encounter=True)
        self.assertEqual(self.events, ['prepare', 'store', 'after_store', 'sync'])
        self.assertEqual(packets, [b'stored', b'profile'])
        self.parent.assert_called_once_with(self.runtime, proposed, after_store=after,
                                            resetting_encounter=True)

    def test_transaction_none_profile_does_not_synchronize(self):
        self.seed()
        prepare, synchronize = Mock(return_value=None), Mock()
        self.runtime.yulingong_transaction = (prepare, synchronize)
        proposed = copy.deepcopy(self.store.state)
        self.assertEqual(self.runtime._commit(proposed), [b'stored'])
        prepare.assert_called_once_with(proposed)
        synchronize.assert_not_called()

    def test_transaction_is_skipped_without_callback_or_yulingong_instance(self):
        self.seed()
        self.assertIsNone(TianbofuDungeon.yulingong_transaction)
        self.assertEqual(self.runtime._commit(copy.deepcopy(self.store.state)), [b'stored'])
        for context in (None, {}, {'shensi': {}}, {'map_id': 10041}):
            with self.subTest(context=context):
                proposed = copy.deepcopy(self.store.state)
                proposed.travel['instance'] = context
                prepare, synchronize = Mock(), Mock()
                self.runtime.yulingong_transaction = (prepare, synchronize)
                self.assertEqual(self.runtime._commit(proposed), [b'stored'])
                prepare.assert_not_called()
                synchronize.assert_not_called()

    def test_transaction_prepare_error_does_not_store_or_synchronize(self):
        self.seed()
        before = copy.deepcopy(self.store.state)
        prepare, synchronize = Mock(side_effect=ValueError('growth')), Mock()
        self.runtime.yulingong_transaction = (prepare, synchronize)
        with self.assertRaisesRegex(ValueError, 'growth'):
            self.runtime._commit(copy.deepcopy(before))
        self.parent.assert_not_called()
        synchronize.assert_not_called()
        self.assertEqual(self.store.state, before)

    def test_transaction_save_error_does_not_synchronize(self):
        self.seed()
        before = copy.deepcopy(self.store.state)
        prepare, synchronize = Mock(return_value={}), Mock()
        self.runtime.yulingong_transaction = (prepare, synchronize)
        self.save_error = OSError('transaction disk')
        with self.assertRaisesRegex(OSError, 'transaction disk'):
            self.runtime._commit(copy.deepcopy(before))
        synchronize.assert_not_called()
        self.assertEqual(self.store.state, before)

    def test_reset_keeps_explicit_transaction_callback(self):
        callback = (Mock(), Mock())
        self.runtime.yulingong_transaction = callback
        with patch.object(StoryDungeon, 'reset'):
            self.runtime.reset()
        self.assertIs(self.runtime.yulingong_transaction, callback)

    def test_fire_action_preserves_post_store_profile_packets(self):
        self.seed('fire', started=True)
        self.runtime.yulingong_transaction = (Mock(return_value={}),
                                              Mock(return_value=[b'profile']))
        packets = self.runtime.fire_action('heat')
        self.assertIn(b'profile', packets)
        self.assertLess(packets.index(b'stored'), packets.index(b'profile'))
        self.failure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
