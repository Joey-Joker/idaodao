"""All-14-career regression tests for unified basic-attack GCDs and CustomResourceRestore."""
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from career_profiles import load_profiles
import native_basic_attacks as nba
from native_entry_runtime import shared_entry_binding, check_shared_entry, checked_snapshot
from native_entry_skills import EntrySkills
from native_mana_restore import CustomResourceRestore, AUTO_CUSTOM0_CAREERS
from native_skill_cooldowns import binding as cd_binding


class _Clock:
    def __init__(self, t=1000.0):
        self.t = float(t)

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += float(dt)


class _DummySummons:
    def __init__(self, clock):
        self.clock = clock
        self.cooldowns = {}
        self.performance_gcd_records = {}
        self.shared_group_records = {}
        self.shared_group_sources = {}

    def install(self, actor, binding, now):
        for g in binding['groups']:
            ms = int(g['duration_ms'])
            if ms <= 0:
                continue
            until = now + ms / 1000.0
            self.cooldowns[(actor, g['id'])] = until
            if g['id'] == 0:
                self.performance_gcd_records[actor] = (until, ms)
            else:
                self.shared_group_records[(actor, g['id'])] = (until, ms)
            self.shared_group_sources[(actor, g['id'])] = (binding['id'], until, ms)


class AllCareersBasicGcdAndResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = load_profiles(130)

    def test_1_all_14_careers_basic_attack_live_gcd_per_stage_and_spam_block(self):
        expected_first_g0 = {
            0: 700, 1: 600, 2: 430, 3: 340, 4: 300, 5: 256, 6: 533,
            7: 633, 8: 500, 9: 400, 10: 350, 11: 300, 12: 450, 13: 400,
        }
        for cid in range(14):
            prof = dict(self.profiles[cid], _description_semantics_enabled=True)
            root = nba.ROOTS.get(cid) or nba.DIRECT_ONLY[cid]
            clk = _Clock(500.0)
            entry = EntrySkills(0x10000034fa000 + cid, prof, clock=clk)
            scope = (entry.actor, 10010, 'a' * 32, 0)
            entry.scope = scope
            entry.state = entry.fresh_state(scope)
            summons = _DummySummons(clk)
            owner = types.SimpleNamespace(c=types.SimpleNamespace(fashion_summons=summons))
            ctx = dict(scope=scope)

            # Offline default (TD_FAST_MOVEMENT unset) keeps original root_gcd unchanged
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop('TD_FAST_MOVEMENT', None)
                b_off = shared_entry_binding(owner, entry, cd_binding(root), ctx)
                if cid != 4:
                    g0_off = [g['duration_ms'] for g in b_off['groups'] if g['id'] == 0]
                    self.assertEqual(g0_off, [0.0], f'career={cid} offline g0 changed: {g0_off}')

            # Live mode returns positive per-stage GCD & blocks premature spam even during own_repeat!
            with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
                b1 = shared_entry_binding(owner, entry, cd_binding(root), ctx)
                g0 = next((g for g in b1['groups'] if g['id'] == 0), None)
                self.assertIsNotNone(g0, f'career={cid} missing group 0')
                self.assertEqual(int(g0['duration_ms']), expected_first_g0[cid], f'career={cid}')
                self.assertEqual(g0['factor'], 1.0, f'career={cid} group 0 factor must be 1.0')

                # Install GCD, mark pending as own_repeat (simulating rapid spam click!)
                summons.install(entry.actor, b1, clk())
                entry.pending = dict(plan=dict(spell=root))
                req = dict(spell=root, flow=101, target=0)
                clk.advance(0.05)  # 50ms later -> MUST reject!
                with self.assertRaises(ValueError):
                    checked_snapshot(owner, entry, req, lambda o, r: ctx, True)

                # Advance past GCD -> MUST accept!
                clk.advance(g0['duration_ms'] / 1000.0 + 0.05)
                _, accepted_bind = checked_snapshot(owner, entry, req, lambda o, r: ctx, True)
                self.assertIsNotNone(accepted_bind)

                # Verify finisher stage also resolves distinct non-zero GCD for multi-stage basics
                if cid in nba.ROOTS and cid != 2:
                    n_groups = len(entry.data['entries'][root]['input_groups'])
                    entry.state['combos'][str(root)] = dict(index=n_groups - 1, until=clk() + 5.0)
                    b_last = shared_entry_binding(owner, entry, cd_binding(root), ctx)
                    g0_last = next(g for g in b_last['groups'] if g['id'] == 0)
                    self.assertGreaterEqual(g0_last['duration_ms'], 500.0, f'career={cid} finisher g0 too small')

    def test_2_all_14_careers_custom_resource_restore(self):
        expected_in = {0: 10, 2: 246, 4: 25, 5: 3898 // 20, 7: 2, 8: 0, 9: 3, 10: 0, 13: 2}
        expected_out = {0: 10, 2: 246, 4: 25, 5: 3898 // 10, 7: 10, 8: 10, 9: 10, 10: 10, 13: 10}

        for cid in range(14):
            prof = self.profiles[cid]
            max_p9 = prof['powers'][9]
            clk = _Clock(2000.0)
            actor = 0x10000034fa100 + cid
            store = types.SimpleNamespace(actor=actor, state=types.SimpleNamespace(powers={0: (10000, 10000)}))
            effect = types.SimpleNamespace(powers={9: (0, max_p9)})
            entry = types.SimpleNamespace(state={'career_semantics': {}})
            combat = [True]
            scope_dict = dict(actor=actor, map_id=10010, scene='b' * 32, instance=0)
            restorer = CustomResourceRestore(
                store, effect, lambda p=prof: p, lambda s=scope_dict: s,
                lambda e=entry: e, lambda c=combat: c[0], lambda *a, **k: None, clock=clk,
            )

            # Offline mode (TD_FAST_MOVEMENT unset) must do nothing
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop('TD_FAST_MOVEMENT', None)
                restorer.poll()
                clk.advance(1.0)
                self.assertEqual(restorer.poll(), [])
                self.assertEqual(effect.powers[9][0], 0)

            with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
                # 1) In combat
                restorer.poll()
                clk.advance(1.0)
                restorer.poll()
                if cid in AUTO_CUSTOM0_CAREERS:
                    self.assertEqual(effect.powers[9][0], expected_in[cid], f'career={cid} in_combat')
                else:
                    self.assertEqual(effect.powers[9][0], 0, f'career={cid} should not auto-fill')

                # 2) Out of combat
                effect.powers[9] = (0, max_p9)
                combat[0] = False
                restorer.poll()
                clk.advance(1.0)
                restorer.poll()
                if cid in AUTO_CUSTOM0_CAREERS:
                    self.assertEqual(effect.powers[9][0], expected_out[cid], f'career={cid} out_of_combat')
                else:
                    self.assertEqual(effect.powers[9][0], 0, f'career={cid} should not auto-fill')

        # 3) Shenwei backwater pauses Baqi restore
        prof2 = self.profiles[2]
        clk = _Clock(3000.0)
        actor = 0x10000034fa202
        store = types.SimpleNamespace(actor=actor, state=types.SimpleNamespace(powers={0: (10000, 10000)}))
        effect = types.SimpleNamespace(powers={9: (1000, prof2['powers'][9])})
        entry = types.SimpleNamespace(state={'career_semantics': {'2': {'statuses': {'backwater': {'until': 3020.0}}}}})
        scope_dict = dict(actor=actor, map_id=10010, scene='c' * 32, instance=0)
        restorer = CustomResourceRestore(
            store, effect, lambda: prof2, lambda: scope_dict, lambda: entry,
            lambda: True, lambda *a, **k: None, clock=clk,
        )
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            restorer.poll()
            clk.advance(1.0)
            self.assertEqual(restorer.poll(), [])
            self.assertEqual(effect.powers[9][0], 1000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
