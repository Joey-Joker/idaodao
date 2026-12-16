"""真人切磋与帮派宣战中的惊尘寰两段结算和凤仪奖励。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class ChangshengBurstPlayerTests(unittest.TestCase):
    def setup_combat(self, group=11312100):
        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(12, 12))

        if group is not None:
            from knack_state import catalog
            knack = next(option['iKnackID'] for row in catalog().slots(12)
                         for option in catalog().options(12, row['iKnackPointPos'])
                         if option['iSkillDecoID'] == group)
            from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
            select_knack(x, knack, group, owner=x.a)

        def enable():
            x.a.e.profile['_description_semantics_enabled'] = True
            x.a.c.fashion_youyu.publish_current()
        x.a.call(enable)
        return x

    def cast_burst(self, x, *extra, bonus_per_extra=5):
        x.a.call(lambda: x.a.effect.powers.__setitem__(9, (0, 100)))
        x.a.call(x.a.c.fashion_youyu.publish_current)

        targets = (x.b, *extra)
        before = {owner.e.actor: owner.state()['hp'][0] for owner in targets}
        flow = 1911
        raw = request(11150401, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(result.get('accepted'), (result, x.a.events[-10:], x.b.events[-10:]))

        completed = False
        for _ in range(max(20, 16 * len(targets))):
            x.advance(.2, extra=extra)
            completed = x.a.call(lambda: x.a.c.world_mobs.casts[(11150401, flow)]['hit'])
            if completed:
                break
        state = x.a.call(lambda: dict(cast={key: x.a.c.world_mobs.casts[(11150401, flow)][key]
                    for key in ('charged', 'hit', 'entry_accepted')},
            issued=[{key: p.get(key) for key in ('root', 'skill', 'kind', 'flow', 'generation', 'ordinal',
                                                   'last', 'done', 'valid', 'expires')}
                    for p in x.a.e.issued.values() if p.get('flow') == flow],
            pending=(None if x.a.e.pending is None else
                     (x.a.e.pending['index'], [s['skill'] for s in x.a.e.pending['plan']['stages']])),
            wave=(None if x.a.c.player_combat.changsheng_burst is None else
                  (x.a.c.player_combat.changsheng_burst.phase, x.a.c.player_combat.changsheng_burst.index,
                   x.a.c.player_combat.changsheng_burst.targets)),
            active=x.a.c.player_combat.tx.active,
            events=x.a.events[-20:]))
        self.assertTrue(completed, state)
        for owner in targets:
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])

        def verify():
            service = x.a.c.player_combat
            jobs = [service.manager.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                    if key.startswith(f'changsheng-burst:{flow}:') and not key.endswith(':wuqu')
                    and 'plan' in service.manager.transfers.jobs[token].ack.value]
            statuses = x.a.e.state['career_semantics']['12']['statuses']
            cast_key = f'11150401:{flow}:{x.a.e.generation}'
            self.assertNotIn('burst_armor', statuses)
            self.assertFalse(any(row.get('cast_key') == cast_key for row in
                                 x.a.e.state['status']['career_effect_leases'].values()))
            self.assertIsNone(service.changsheng_burst)
            issued = {row['skill']: row for row in x.a.e.issued.values() if row['flow'] == flow}
            self.assertTrue(issued[11150402]['done'])
            self.assertEqual({(j.request.target.actor, j.ack.value['plan']['skill_id']) for j in jobs
                              if j.status == 'settled' and j.ack.accepted and j.ack.value['hit']},
                             {(actor, spell) for actor in before for spell in (11150403, 11150404)})
            self.assertEqual(statuses['cast:' + cast_key].get('burst_player_bonus', 0),
                             min(25, bonus_per_extra * len(extra)))
            return tuple((j.ack.value['plan']['skill_id'], j.ack.value['plan']['damage']) for j in jobs)

        return x.a.call(verify)

    def test_base_and_qisha_deal_same_damage_to_a_player(self):
        base = self.setup_combat(group=None)
        base.duel()
        normal = self.cast_burst(base)

        qisha = self.setup_combat(group=11312200)
        qisha.duel()
        self.assertEqual(self.cast_burst(qisha), normal)

    def test_two_hits_on_one_duel_opponent_do_not_grant_bonus(self):
        x = self.setup_combat()
        x.duel()
        self.cast_burst(x)

    def test_wuqu_suppresses_single_duel_player_after_confirmed_hit(self):
        x = self.setup_combat(group=11312300)
        x.duel()
        self.cast_burst(x)
        row = x.b.e.state['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((row['control'], row['source'], row['source_actor']),
                         ('suppression', 11150401, x.a.e.actor))

    def test_wuqu_suppresses_airborne_duel_player_after_confirmed_hit(self):
        x = self.setup_combat(group=11312300)
        x.duel()

        def launch():
            import copy
            from native_player_combat_control import install_movement_lock, movement_lock
            e = x.b.e
            context = x.b.c.fashion_youyu.tx.context()
            scope = context['scope']
            state = e.fresh_state(scope)
            player = x.b.c.player_combat
            lease = movement_lock(player, state, scope, context['wire_position'], control='knockup',
                                  source=x.a.e.actor, root=11150401, flow=777, event='test:airborne',
                                  until=e.clock()+10)
            install_movement_lock(e, state, lease)

        x.b.call(launch)
        self.cast_burst(x)
        layers = x.b.e.state['status']['player_control_layers']
        self.assertEqual(layers['suppression']['source'], 11150401)
        self.assertEqual(layers['knockup']['source_event'], 'test:airborne')

    def test_wuqu_suppresses_one_battlefield_player_after_both_hits(self):
        x = self.setup_combat(group=11312300)
        x.declare_public_war()
        self.cast_burst(x)
        row = x.b.e.state['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((row['control'], row['source'], row['source_actor']),
                         ('suppression', 11150401, x.a.e.actor))

    def test_wuqu_does_not_suppress_multiple_battlefield_players(self):
        x = self.setup_combat(group=11312300)
        wall, guilds = x.declare_public_war()
        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='惊尘寰多人目标')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        second = fixture.ConnectionOwner(x, role, 10200, wall_clock=lambda: wall[0])
        self.addCleanup(second.close)
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'd' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(x.b.e.actor, guilds[1], True, 'e' * 64))
        x.flush(3, extra=(second,))
        try:
            self.cast_burst(x, second, bonus_per_extra=0)
            for owner in (x.b, second):
                row = owner.e.state.get('status', {}).get('career_controls', {}).get(str(owner.e.actor))
                self.assertFalse(row and row.get('source') == 11150401)
        finally:
            second.close()

    def test_wuqu_suppression_is_resisted_by_receiver_immunity(self):
        x = self.setup_combat(group=11312300)
        x.duel()

        def make_immune():
            e = x.b.e
            context = x.b.c.fashion_youyu.tx.context()
            scope = context['scope']
            state = e.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['test:control-immunity'] = dict(
                kind='superarmor', target=e.actor, scope=scope, until=e.clock()+30,
                modifiers={'immune_control': True})
            e.scope, e.state = scope, state

        x.b.call(make_immune)
        self.cast_burst(x)
        controls = x.b.e.state.get('status', {}).get('career_controls', {})
        row = controls.get(str(x.b.e.actor))
        self.assertFalse(row and row.get('source') == 11150401)

    def test_two_distinct_opponents_grant_one_bonus_across_both_phases(self):
        x = self.setup_combat()
        wall, guilds = x.declare_public_war()
        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='惊尘寰第二敌对玩家')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        second = fixture.ConnectionOwner(x, role, 10200, wall_clock=lambda: wall[0])
        self.addCleanup(second.close)
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'b' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(x.b.e.actor, guilds[1], True, 'c' * 64))
        x.flush(3, extra=(second,))
        try:
            self.cast_burst(x, second)
        finally:
            second.close()

    def test_final_wave_keeps_sequence_immunity_until_every_player_ack_is_installed(self):
        from dataclasses import replace
        import native_player_combat_changsheng_burst as burst
        from native_career_sequence_immunity import active

        x = self.setup_combat()
        wall, guilds = x.declare_public_war()
        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='惊尘寰最终回执目标')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        second = fixture.ConnectionOwner(x, role, 10200, wall_clock=lambda: wall[0])
        self.addCleanup(second.close)
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'd' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(
            x.b.e.actor, guilds[1], True, 'e' * 64))
        x.flush(3, extra=(second,))

        settle = burst.settle
        final_ack_states = []

        def record_final_ack(service, request, ack):
            prepared = settle(service, request, ack)
            wave = service.changsheng_burst
            if (wave is None or wave.phase is None or not wave.phase['last']
                    or wave.index != len(wave.targets) - 1):
                return prepared
            install = prepared.install

            def install_last_receiver():
                entry = service.entry
                statuses = entry.state['career_semantics']['12']['statuses']
                cast_key = f'11150401:{wave.phase["flow"]}:{wave.phase["generation"]}'
                leases = [row for row in entry.state['status']['career_effect_leases'].values()
                          if row.get('cast_key') == cast_key]
                final_ack_states.append((
                    request.target.actor, len(wave.targets), bool(statuses.get('burst_armor')),
                    bool(leases) and all(active(entry, row, entry.clock()) for row in leases)))
                install()
                statuses = service.entry.state['career_semantics']['12']['statuses']
                leases = service.entry.state['status']['career_effect_leases']
                final_ack_states.append((
                    service.changsheng_burst is None,
                    not any(row.get('cast_key') == cast_key for row in leases.values()),
                    'burst_armor' not in statuses))

            return replace(prepared, install=install_last_receiver)

        with patch.object(burst, 'settle', side_effect=record_final_ack):
            self.cast_burst(x, second)

        self.assertEqual(final_ack_states[0][0:2], (second.e.actor, 2))
        self.assertEqual(final_ack_states[0][2:], (True, True), final_ack_states)
        self.assertEqual(final_ack_states[1], (True, True, True), final_ack_states)

    def test_pojun_caps_bonus_after_six_extra_distinct_player_hits(self):
        x = self.setup_combat()
        wall, guilds = x.declare_public_war()
        enemies = []
        roles = [x.a.role, x.b.role]
        for index in range(1, 7):
            role = dict(x.b.role, actor_id=x.b.e.actor + index,
                        name=f'惊尘寰破军封顶目标{index}')
            roles.append(role)
            fixture.save_roles(x.f.root / 'offline_roles.json', roles)
            enemy = fixture.ConnectionOwner(x, role, x.a.x + 200 + index * 30, wall_clock=lambda: wall[0])
            self.addCleanup(enemy.close)
            enemy.call(lambda enemy=enemy: enemy.c.social.join_alliance(enemy.e.actor, 5))
            x.b.call(lambda enemy=enemy, index=index: x.b.c.social.invite_to_family(
                enemy.e.actor, f'{index:064x}'))
            enemy.call(lambda index=index: enemy.c.social.answer_family_invitation(
                x.b.e.actor, guilds[1], True, f'{index:064x}'))
            enemies.append(enemy)
        x.flush(3, extra=tuple(enemies))

        self.cast_burst(x, *enemies)

        cast = x.a.c.world_mobs.casts[(11150401, 1911)]
        generation = cast['entry_generation']
        status = x.a.e.state['career_semantics']['12']['statuses'][
            f'cast:11150401:1911:{generation}']
        self.assertEqual(status['burst_player_bonus'], 25)


if __name__ == '__main__':
    unittest.main()
