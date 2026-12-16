"""神刀三项七杀：真实0x172/DEFAULT、临时Store失败及同阶段重试。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_shendao_description_contract as description
from static.skill_semantics import test_shendao_flaw_production as original
from static.skill_semantics.audit_description_forms import pump
from native_dungeon_packets import _cast_layout
import native_career_phase_bridge as bridge


class ShendaoLongtipStoreRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.ShendaoDescriptionTests.setUpClass()
        cls.profiles = description.ShendaoDescriptionTests.profiles

    ready = description.ShendaoDescriptionTests.ready
    cast = description.ShendaoDescriptionTests.cast
    next_default = original.FlawProductionTests.next_default
    count = original.FlawProductionTests.count

    def _snapshot(self, f, e):
        return copy.deepcopy((
            e.state, e.scope, e.generation, e.serial,
            f.store.state, f.r.boss, f.effect.powers,
            f.r.cooldowns, f.r.active_cd_bindings, f.r.rng.getstate(),
        ))

    def _assert_failed_phase_retries_once(self, f, e, raw, *, root, skill, factor):
        phase = e.authorize(raw)
        self.assertIsNotNone(phase)
        self.assertEqual((phase['kind'], phase['root'], phase['skill']),
                         ('default', root, skill))
        self.assertFalse(phase.get('done', False))
        flow = phase['flow']
        cast = f.r.casts[(root, flow)]
        self.assertTrue(cast['charged'])
        receipt = f"entry:{cast['entry_prefix']}:{phase['ordinal']}:{skill}"
        self.assertNotIn(receipt, f.r.context['casts'])
        # 固定真实内核随机源的起点；失败/重试均保留原报价与随机推进。
        f.r.rng.seed(1)
        before_flaws = self.count(f, e)
        before = self._snapshot(f, e)
        store_before = f.store.state
        disk_before = f.store.path.read_bytes()
        hp_before = f.r.boss['hp'][0]
        actor_key = str(f.r.boss['actor'])
        event_start = len(f.events)
        seen = []
        real_math = bridge.bind_math

        def observe(values, **kwargs):
            bound = real_math(values, **kwargs)
            seen.append(bound)
            return bound

        with patch.object(bridge, 'bind_math', side_effect=observe):
            with patch.object(f.store, '_commit',
                              side_effect=OSError('selected ShenDao Qisha phase Store')) as writes:
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                draft = writes.call_args.args[0]
                failed_hp = tuple(draft.travel['instance']['hp'][actor_key])
                self.assertLess(failed_hp[0], hp_before)
                self.assertEqual(draft.travel['instance']['casts'].count(receipt), 1)
                self.assertIs(f.store.state, store_before)
                self.assertEqual(self._snapshot(f, e), before)
                self.assertEqual(f.store.path.read_bytes(), disk_before)
                self.assertEqual(self.count(f, e), before_flaws)
                self.assertIs(e.authorize(raw), phase)
                self.assertIs(f.r.casts[(root, flow)], cast)
                self.assertFalse(phase.get('done', False))
                retry = e._career_phase_retries[raw]
                self.assertIs(retry['owner'], f.r)
                self.assertIs(retry['phase'], phase)
                self.assertEqual(retry['attempts'], 1)
                self.assertFalse(any(k.endswith('_committed') or k == 'dungeon_player_hit'
                                     for k, _ in f.events[event_start:]))
                errors = [v for k, v in f.events[event_start:]
                          if k == 'career_description_phase_exception']
                self.assertEqual(len(errors), 1)
                self.assertEqual((errors[0]['root'], errors[0]['flow'],
                                  errors[0]['skill'], errors[0]['ordinal']),
                                 (root, flow, skill, phase['ordinal']))
                self.assertTrue(errors[0]['retry'])
                self.assertTrue(errors[0]['store_unchanged'])
                self.assertEqual(errors[0]['attempt'], 1)
                self.assertTrue(seen)
                failed_quote_count = len(seen)
                # 原重试期限前重复投递不会再次报价或提交。
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                self.assertEqual(len(seen), failed_quote_count)
                self.assertEqual(self._snapshot(f, e), before)

            f.clock.advance(.26)
            with patch.object(f.store, '_commit', wraps=f.store._commit) as writes:
                retry_packets = f.skills.poll_replies()
                self.assertEqual(retry_packets, [raw])
                self.assertIs(e.authorize(retry_packets[0]), phase)
                out = f.r.accepted(retry_packets)
                writes.assert_called_once()
                self.assertIsNot(f.store.state, store_before)
                self.assertTrue(phase['done'])
                self.assertNotIn(raw, e._career_phase_retries)
                self.assertEqual(f.r.context['casts'].count(receipt), 1)
                self.assertEqual(tuple(f.store.state.travel['instance']['hp'][actor_key]),
                                 failed_hp)
                self.assertEqual(f.r.boss['hp'], failed_hp)
                self.assertNotEqual(f.r.rng.getstate(), before[-1])
                self.assertGreater(len(seen), failed_quote_count)
                for bound in seen:
                    self.assertEqual((bound.actor, bound.target, bound.root,
                                      bound.skill, bound.flow, bound.generation, bound.phase),
                                     (e.actor, f.r.boss['actor'], root, skill, flow,
                                      phase['generation'], 'default:' + str(phase['ordinal'])))
                    self.assertAlmostEqual(bound.damage_factor, factor)
                hits = [v for k, v in f.events[event_start:] if k == 'dungeon_player_hit']
                self.assertEqual(len(hits), 1)
                self.assertEqual((hits[0]['spell'], hits[0]['resolved']), (root, skill))
                self.assertEqual(hits[0]['damage'], hp_before - failed_hp[0])
                self.assertGreater(hits[0]['damage'], 0)
                for event in ('career_description_phase_committed',
                              'career_entry_phase_committed'):
                    commits = [v for k, v in f.events[event_start:] if k == event]
                    self.assertEqual(len(commits), 1)
                    self.assertEqual((commits[0]['root'], commits[0]['flow'],
                                      commits[0]['ordinal']),
                                     (root, flow, phase['ordinal']))
                feedback = [p for p in out if int.from_bytes(p[4:8], 'big') == 0x15f
                            and p[12:16] == raw[12:16]
                            and int.from_bytes(p[16:24], 'big') == e.actor]
                self.assertEqual(len(feedback), 1)
                targets, _, _, tags = _cast_layout(feedback[0])
                self.assertIn(f.r.boss['actor'], targets)
                self.assertIn(37, tags)
                flow_at = 33 + 8 * len(targets)
                self.assertEqual(int.from_bytes(feedback[0][flow_at:flow_at + 2], 'big'), flow)
                after = self._snapshot(f, e)
                disk_after = f.store.path.read_bytes()
                after_flaws = self.count(f, e)
                after_events = len(f.events)
                after_quotes = len(seen)
                self.assertEqual(f.r.accepted([raw]), [])
                writes.assert_called_once()
                self.assertEqual(self._snapshot(f, e), after)
                self.assertEqual(f.store.path.read_bytes(), disk_after)
                self.assertEqual(self.count(f, e), after_flaws)
                self.assertEqual(len(seen), after_quotes)
                self.assertFalse(any(k.endswith('_committed') or k == 'dungeon_player_hit'
                                     for k, _ in f.events[after_events:]))
                self.assertIs(e.authorize(raw), phase)
                self.assertIs(f.r.casts[(root, flow)], cast)
                self.assertEqual(f.r.context['casts'].count(receipt), 1)

    def test_55103_yingji_qisha_real_default_store_failure_retries_once(self):
        f, e = self.ready((19108200,))
        self.assertEqual(e.profile['_knack_deco_groups'], [19108200])
        f.effect.powers[9] = (0, 100)
        self.cast(f, e, 19170201, 5510)
        raw = self.next_default(f, e)
        self._assert_failed_phase_retries_once(
            f, e, raw, root=19170201, skill=19170201, factor=1.5)
        self.assertEqual(f.effect.powers[9], (20, 100))

    def test_55303_kuang_qisha_real_body_store_failure_retries_once(self):
        f, e = self.ready((19113200,))
        self.assertEqual(e.profile['_knack_deco_groups'], [19113200])
        self.assertTrue({19113200, 19113201, 19113202} <= set(e.profile['deco_ids']))
        f.r.boss['super_armor'] = True
        self.cast(f, e, 19108001, 5530)
        self.assertEqual(e.pending['plan']['stages'][0]['delay'], 300)
        for _ in range(10):
            raw = self.next_default(f, e)
            phase = e.authorize(raw)
            if phase['skill'] == 19108201:
                break
            self.assertEqual(phase['skill'], 19108101)
            f.r.accepted([raw])
        else:
            self.fail('真实狂风七杀身体DEFAULT未发出')
        self._assert_failed_phase_retries_once(
            f, e, raw, root=19108001, skill=19108201, factor=3.5)

    def test_56303_canghai_qisha_real_first_hit_store_failure_retries_once(self):
        f, e = self.ready((19030101,))
        self.assertEqual(e.profile['_knack_deco_groups'], [19030101])
        self.cast(f, e, 19030001, 5630)
        pump(f, 2)
        self.assertEqual(e.state['career_semantics']['8']['statuses']['canghai']['source'],
                         19030001)
        self.assertEqual(self.count(f, e), 0)
        self.cast(f, e, 19101001, 5631)
        raw = self.next_default(f, e)
        self._assert_failed_phase_retries_once(
            f, e, raw, root=19101001, skill=19101101, factor=1.2)
        self.assertEqual(self.count(f, e), 1)
