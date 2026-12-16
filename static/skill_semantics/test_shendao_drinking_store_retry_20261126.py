"""笑红尘精英终结：临时Store失败、原DEFAULT重试及奖励去重。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_shendao_description_contract as description
from static.skill_semantics import test_shendao_flaw_production as original
import native_career_phase_bridge as bridge


class ShendaoDrinkingStoreRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.ShendaoDescriptionTests.setUpClass()
        cls.profiles = description.ShendaoDescriptionTests.profiles

    ready = description.ShendaoDescriptionTests.ready
    cast = description.ShendaoDescriptionTests.cast
    next_default = original.FlawProductionTests.next_default

    def _snapshot(self, f, e):
        return copy.deepcopy((
            e.state, e.scope, e.generation, e.serial,
            e.cancellation_serial, e.interruption_serial, f.store.state,
            f.r.boss, f.effect.powers, f.r.cooldowns, f.r.active_cd_bindings,
            f.r.next_stage, f.r.rng.getstate(),
        ))

    def _assert_elite_finish_retries_once(self, *, drinking):
        f, e = self.ready((19107300,))
        f.r.boss['hp'] = (1, 700000) if drinking else (100, 100)
        f.r.boss['original_definition'] = dict(attributes=dict(enumNpcType='ET_ELITE'))
        draft = copy.deepcopy(f.store.state)
        maximum = draft.powers[0][1]
        draft.powers[0] = (maximum // 2, maximum)
        draft.powers[4] = (0, draft.powers[4][1])
        actor_key = str(f.r.boss['actor'])
        draft.travel['instance']['hp'][actor_key] = list(f.r.boss['hp'])
        f.store._commit(draft)
        f.effect.powers[0] = draft.powers[0]
        f.effect.powers[4] = draft.powers[4]
        f.effect.powers[9] = (0, 100)
        windfire_key = f.r._cd_key(19130001)
        windfire_until = f.clock() + 30
        f.r.cooldowns[windfire_key] = windfire_until
        flow = 5640 if drinking else 5641
        self.cast(f, e, 19104001, flow)
        raw = self.next_default(f, e)
        phase = e.authorize(raw)
        self.assertEqual((phase['kind'], phase['root'], phase['skill']),
                         ('default', 19104001, 19104001))
        cast = f.r.casts[(19104001, flow)]
        self.assertTrue(cast['charged'])
        receipt = f"entry:{cast['entry_prefix']}:{phase['ordinal']}:{phase['skill']}"
        self.assertNotIn(receipt, f.r.context['casts'])
        with patch.object(f.store, '_commit', wraps=f.store._commit) as writes:
            self.assertEqual(f.r.accepted([raw]), [])
            writes.assert_not_called()
        for query in f.f.terrain.calls:
            f.f.terrain.results[query['id']] = dict(
                scene=query['scene'], points=[dict(
                    **point, ok=True, physical_z=f.f.terrain.point[2],
                    wire_z=f.f.terrain.wire_z) for point in query['points']])
        import native_career_motion_bridge as motion
        self.assertEqual(motion.poll(e), [raw])
        f.r.rng.seed(1)
        before = self._snapshot(f, e)
        disk_before = f.store.path.read_bytes()
        store_before = f.store.state
        event_start = len(f.events)
        quotes = []
        real_quote = bridge.quote_player

        def observe(*args, **kwargs):
            result = real_quote(*args, **kwargs)
            quotes.append(copy.deepcopy({k: v for k, v in result.items() if k != 'quoted_at'}))
            return result

        with patch.object(bridge, 'quote_player', side_effect=observe):
            with patch.object(f.store, '_commit',
                              side_effect=OSError('ShenDao elite finish Store')) as writes:
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                failed_draft = copy.deepcopy(writes.call_args.args[0])
                self.assertEqual(failed_draft.travel['instance']['hp'][actor_key][0], 0)
                self.assertEqual(failed_draft.travel['instance']['casts'].count(receipt), 1)
                self.assertEqual(failed_draft.powers[0],
                                 (maximum // 2 + maximum * 10 // 100, maximum))
                self.assertEqual(failed_draft.powers[4][0], 50)
                self.assertIs(f.store.state, store_before)
                self.assertEqual(self._snapshot(f, e), before)
                self.assertEqual(f.store.path.read_bytes(), disk_before)
                self.assertFalse(phase.get('done', False))
                queued = e._career_phase_retries[raw]
                self.assertIs(queued['phase'], phase)
                self.assertIs(queued['owner'], f.r)
                self.assertEqual(queued['attempts'], 1)
                self.assertFalse(any(k.endswith('_committed') or k == 'dungeon_player_hit'
                                     for k, _ in f.events[event_start:]))
                self.assertTrue(quotes)
                first_quotes = copy.deepcopy(quotes)
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                self.assertEqual(quotes, first_quotes)
                self.assertEqual(self._snapshot(f, e), before)

            f.clock.advance(.26)
            with patch.object(f.store, '_commit', wraps=f.store._commit) as writes:
                retries = f.skills.poll_replies()
                self.assertEqual(retries, [raw])
                self.assertIs(e.authorize(raw), phase)
                out = f.r.accepted(retries)
                writes.assert_called_once()
                self.assertTrue(out)
                self.assertTrue(phase['done'])
                self.assertNotIn(raw, e._career_phase_retries)
                self.assertEqual(f.r.context['casts'].count(receipt), 1)
                self.assertEqual(f.r.boss['hp'][0], 0)
                self.assertEqual(f.store.state.powers[0], failed_draft.powers[0])
                self.assertEqual(f.store.state.powers[4], failed_draft.powers[4])
                self.assertEqual(f.effect.powers[0], failed_draft.powers[0])
                self.assertEqual(f.effect.powers[4][0], 50)
                self.assertEqual(f.effect.powers[9], (20, 100))
                self.assertNotEqual(f.r.rng.getstate(), before[-1])
                self.assertEqual(quotes, first_quotes + first_quotes)
                for result in quotes:
                    self.assertTrue(result['killed'])
                    contract = result['career_drinking']
                    self.assertIs(contract['base_threshold_selected'], drinking)
                    self.assertIs(contract['current_force_critical'], drinking)
                    if drinking:
                        self.assertTrue(all(h['critical'] and h['crit_chance'] == 1
                                            for h in result['hits']))
                self.assertLessEqual(f.r.cooldowns.get(f.r._cd_key(19104001), 0), f.clock())
                if drinking:
                    self.assertLessEqual(f.r.cooldowns.get(windfire_key, 0), f.clock())
                else:
                    self.assertEqual(f.r.cooldowns[windfire_key], windfire_until)
                for event in ('dungeon_player_hit', 'career_description_phase_committed',
                              'career_entry_phase_committed'):
                    self.assertEqual(sum(k == event for k, _ in f.events[event_start:]), 1)
                after = self._snapshot(f, e)
                disk_after = f.store.path.read_bytes()
                after_authorization = e.authorize(raw)
                after_events = len(f.events)
                after_quotes = len(quotes)
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                self.assertEqual(self._snapshot(f, e), after)
                self.assertEqual(f.store.path.read_bytes(), disk_after)
                self.assertEqual(len(quotes), after_quotes)
                self.assertFalse(any(k.endswith('_committed') or k == 'dungeon_player_hit'
                                     for k, _ in f.events[after_events:]))
                self.assertIs(f.r.casts[(19104001, flow)], cast)
                self.assertIs(e.authorize(raw), after_authorization)

    def test_xiao_low_hp_elite_store_failure_retries_rewards_and_both_cooldowns_once(self):
        self._assert_elite_finish_retries_once(drinking=True)

    def test_xiao_above_threshold_elite_store_failure_retries_rewards_without_spin_reset(self):
        self._assert_elite_finish_retries_once(drinking=False)
