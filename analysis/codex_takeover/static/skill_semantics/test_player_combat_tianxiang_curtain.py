import unittest

from native_tianxiang_mechanics import CURTAIN
from static.skill_semantics import test_player_combat_session as fixture


class CurtainTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp(careers=(7, 0))
        self.addCleanup(self.x.doCleanups)

    def cast(self, root=CURTAIN, flow=71):
        a, b = self.x.a, self.x.b
        self.x.a.dispatch(fixture.skill_request(root, flow, b.e.actor if root == CURTAIN else 0,
                                                actor=a.e.actor, direction=0.))
        return a.call(lambda: a.c.world_mobs.casts.get((root, flow), {}).get('charged') is True)

    def defenses(self):
        from native_dungeon_damage import player_from_profile

        b = self.x.b

        def read():
            context = b.c.fashion_youyu.tx.context()
            fighter = player_from_profile(b.e.profile, b.e.actor, hp=context['powers'][0],
                                          dingli=context['powers'][3], position=context['position'])
            stats = b.e.modify_combatant(fighter, context=context).stats
            return stats.external_defense, stats.internal_defense

        return b.call(read)

    def bound(self):
        b = self.x.b
        return b.state()['entry']['status'].get('player_control_layers', {}).get('bind')

    def test_active_duel_lowers_defenses_then_binds_without_damage_or_resource_change(self):
        x = self.x
        x.duel()
        before = x.b.state()
        defenses = self.defenses()
        self.assertTrue(self.cast(), x.a.events[-8:])
        x.flush(2)
        self.assertEqual(self.defenses(), tuple(value * .95 for value in defenses))
        self.assertIsNone(self.bound())
        x.advance(3.1)
        row = self.bound()
        self.assertIsNotNone(row, (x.a.events[-10:], x.a.state()['entry']['status']))
        self.assertEqual((row['source'], row['source_actor'], row['source_flow']), (CURTAIN, x.a.e.actor, 71))
        self.assertAlmostEqual(row['until'] - x.now, 4.9, delta=.15)
        self.assertEqual(self.defenses(), defenses)
        after = x.b.state()
        self.assertEqual(after['hp'], before['hp'])
        # Index 4 naturally increases while the players stay active.
        self.assertEqual({i:p for i,p in after['powers'].items() if i != 4},
                         {i:p for i,p in before['powers'].items() if i != 4})
        x.flush(3)
        self.assertEqual(self.bound(), row)

    def test_no_duel_rejects_before_payment_and_roll_interrupts_an_authorized_cast(self):
        x = self.x
        before = x.a.state()
        self.assertFalse(self.cast())
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.a.state()['powers'], before['powers'])
        x.duel()
        defenses = self.defenses()
        self.assertTrue(self.cast(flow=72))
        x.flush(2)
        self.assertEqual(self.defenses(), tuple(value * .95 for value in defenses))
        self.assertTrue(self.cast(1107005, flow=73))
        x.advance(.15)
        self.assertEqual(self.defenses(), defenses)
        x.advance(3.1)
        self.assertIsNone(self.bound())

    def test_named_target_resources_are_drained_once_only_after_bind_installs(self):
        import math

        for career in (2, 7, 6, 10):
            x = fixture.PlayerCombatSessionTests()
            x.setUp(careers=(7, career))
            try:
                x.duel()
                x.b.call(lambda: setattr(x.b.e, '_career_tick_cursor',
                    dict(x.b.e._career_tick_cursor, next_at=float('inf'))))
                maximum = x.b.state()['powers'][9][1]
                x.b.call(lambda: x.b.effect.powers.__setitem__(9, (maximum, maximum)))
                before = x.b.state()['powers'][9]
                request = fixture.skill_request(CURTAIN, 80 + career, x.b.e.actor,
                    actor=x.a.e.actor, direction=0.)
                self.assertTrue(x.a.dispatch(request))
                x.advance(3.1)
                self.assertIsNotNone(x.b.state()['entry']['status'].get('player_control_layers', {}).get('bind'))
                expected = (max(0, before[0] - math.ceil(before[1] * .2)), before[1])
                self.assertEqual(x.b.state()['powers'][9], expected, career)
                store_file = x.b.state()['file']
                x.flush(3)
                self.assertEqual(x.b.state()['powers'][9], expected, career)
                self.assertEqual(x.b.state()['file'], store_file, career)
                x.a.dispatch(request)
                x.flush(2)
                self.assertEqual(x.b.state()['powers'][9], expected, career)
            finally:
                x.doCleanups()

    def test_superarmor_resists_curtain_without_spending_resource(self):
        from native_career_effects import install, prepare

        x = self.x
        x.duel()
        x.b.call(lambda: setattr(x.b.e, '_career_tick_cursor',
            dict(x.b.e._career_tick_cursor, next_at=float('inf'))))
        x.b.call(lambda: install(prepare(x.b.e, [dict(kind='superarmor_request', source_root=CURTAIN,
            target=x.b.e.actor, seconds=10)], x.b.e.state,
            dict(x.b.c.fashion_youyu.tx.context(), now=x.now, root=CURTAIN, flow=90))))
        before = x.b.state()['powers'][9]
        request = fixture.skill_request(CURTAIN, 90, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        self.assertTrue(x.a.dispatch(request))
        x.advance(3.1)
        self.assertIsNone(self.bound())
        self.assertEqual(x.b.state()['powers'][9], before)

    def test_career_resource_nine_is_runtime_only_and_purchase_store_rejects_it(self):
        import copy
        from native_purchase_store import PurchaseError

        x = fixture.PlayerCombatSessionTests()
        x.setUp(careers=(7, 2))
        try:
            draft = copy.deepcopy(x.b.store.state)
            self.assertIn(9, x.b.effect.powers)
            self.assertNotIn(9, draft.powers)
            draft.powers[9] = x.b.effect.powers[9]
            with self.assertRaisesRegex(PurchaseError, 'Expected HP/MP with optional XP4 powers'):
                x.b.store._serialize(draft)
        finally:
            x.doCleanups()

    def test_unlisted_career_does_not_pay_named_resource_drain(self):
        x = self.x
        x.duel()
        before = x.b.state()['powers'][9]
        request = fixture.skill_request(CURTAIN, 91, x.b.e.actor,
            actor=x.a.e.actor, direction=0.)
        self.assertTrue(x.a.dispatch(request))
        x.advance(3.1)
        self.assertIsNotNone(self.bound())
        self.assertEqual(x.b.state()['powers'][9], before)
