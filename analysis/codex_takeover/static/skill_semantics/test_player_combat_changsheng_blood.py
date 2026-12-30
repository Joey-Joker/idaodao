"""祭仙风·破军真人阶段适配合同。"""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import copy

from native_player_combat_changsheng_blood import (DISORDER_SECONDS, FIRST, POLICY, ROOT, SECOND,
                                                 denies_lightness, disorder_tag, expected_node, source_facts)


class ChangshengBloodSourceFactsTests(unittest.TestCase):
    def context(self, *, selected=True, fengling=True):
        generation, flow = 8, 1913
        entry = SimpleNamespace(profile=dict(id=12, _description_semantics_enabled=True),
                                 generation=generation)
        cast = dict(charged=True, entry_controller=id(entry), entry_generation=generation, hit=False)
        service = SimpleNamespace(host=SimpleNamespace(casts={(ROOT, flow): cast}))
        entry._career_cast_owner = SimpleNamespace(c=SimpleNamespace(player_combat=service))
        entry.state = {'career_semantics': {'12': {'statuses': {
            f'cast:{ROOT}:{flow}:{generation}': {'fengling': fengling}}}}}
        phase = dict(root=ROOT, skill=SECOND, flow=flow, generation=generation)
        facts = dict(root=ROOT, phase=SECOND, flow=flow, generation=generation,
                     target=0x1000000000001)
        return entry, phase, facts, selected, cast

    def adapt(self, entry, phase, facts, selected):
        with patch('native_career_mechanic_state.selected_knack', return_value=selected):
            return source_facts(entry, phase, facts)

    def test_only_paid_fengling_second_leaf_maps_to_po(self):
        entry, phase, facts, selected, _ = self.context()
        result = self.adapt(entry, phase, facts, selected)
        self.assertEqual(result['branch'], 'po')
        self.assertEqual(result['changsheng_blood_pojun_policy'], POLICY)

    def test_preview_declares_receiver_ownership_without_claiming_payment(self):
        entry = SimpleNamespace(profile=dict(id=12, _description_semantics_enabled=True))
        facts = dict(root=ROOT, phase=FIRST, effect_owners={'drinking': 'changsheng'})
        result = source_facts(entry, None, facts)
        self.assertEqual(result['effect_owners'], dict(drinking='changsheng',
            changsheng_blood_control='receiver', changsheng_blood_disorder='receiver'))
        self.assertNotIn('changsheng_blood_fengling', result)
        self.assertNotIn('branch', result)
        self.assertEqual(facts['effect_owners'], {'drinking': 'changsheng'})

    def test_fengling_catalog_extends_both_original_leaves_without_changing_damage(self):
        from career_profiles import load_profiles
        from native_career_phase_sources import catalog
        from native_player_combat_weiming import reader
        profile = dict(load_profiles(200)[12], _description_semantics_enabled=True)
        actor, clock = 0x1000000000001, lambda: 100.
        entry = reader(profile, actor, clock)
        for leaf in (FIRST, SECOND):
            with self.subTest(leaf=leaf):
                row = entry.stage_row(ROOT, leaf)
                original = catalog(entry, row)[0]['nodes'][str(leaf)]
                base = expected_node(profile, actor, clock,
                    dict(phase=leaf, changsheng_blood_fengling=False))
                self.assertEqual(base, original)
                extended = expected_node(profile, actor, clock,
                    dict(phase=leaf, changsheng_blood_fengling=True))
                self.assertEqual(extended['selection']['distanceMax'], 1200)
                self.assertEqual(extended['selection']['range'], 0)
                extended['selection']['distanceMax'] -= 700
                self.assertEqual(extended, original)
                self.assertEqual(entry.stage_row(ROOT, leaf), row)

    def test_first_leaf_unselected_knack_and_non_fengling_cast_do_not_map(self):
        entry, phase, facts, selected, _ = self.context()
        phase['skill'] = facts['phase'] = FIRST
        self.assertNotIn('branch', self.adapt(entry, phase, facts, selected))

        entry, phase, facts, _, _ = self.context(selected=False)
        self.assertNotIn('branch', self.adapt(entry, phase, facts, False))

        entry, phase, facts, selected, _ = self.context(fengling=False)
        self.assertNotIn('branch', self.adapt(entry, phase, facts, selected))

    def test_unpaid_or_already_settled_cast_is_rejected(self):
        entry, phase, facts, selected, cast = self.context()
        cast['charged'] = False
        with self.assertRaisesRegex(ValueError, '已付款cast'):
            self.adapt(entry, phase, facts, selected)

        entry, phase, facts, selected, cast = self.context()
        cast['hit'] = True
        with self.assertRaisesRegex(ValueError, '已付款cast'):
            self.adapt(entry, phase, facts, selected)

    def test_phase_fact_must_match_issued_paid_stage(self):
        entry, phase, facts, selected, _ = self.context()
        facts['generation'] += 1
        with self.assertRaisesRegex(ValueError, '已签发血雨阶段'):
            self.adapt(entry, phase, facts, selected)


class ChangshengBloodPlayerTests(unittest.TestCase):
    def setup_combat(self, *, fengling=True, group=11311100):
        from static.skill_semantics import test_player_combat_session as fixture
        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(12, 12))
        if group is not None:
            from knack_state import catalog
            from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
            knack = next(option['iKnackID'] for row in catalog().slots(12)
                         for option in catalog().options(12, row['iKnackPointPos'])
                         if option['iSkillDecoID'] == group)
            select_knack(x, knack, group)
        x.declare_public_war()

        def ready():
            e = x.a.e
            e.profile['_description_semantics_enabled'] = True
            scope = x.a.c.fashion_youyu.tx.context()['scope']
            state = e.fresh_state(scope)
            own = state.setdefault('career_semantics', {}).setdefault('12',
                dict(statuses={}, once=[], counters={}))
            from native_career_mechanic_state import profile_fingerprint
            own.update(scope=list(scope), profile=profile_fingerprint(e.profile))
            if fengling:
                own['statuses']['fengling'] = dict(until=e.clock()+30, started=e.clock(), source=11151101)
            e.scope, e.state = scope, state
            x.a.effect.powers[9] = (0, 100)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        return x

    def issue_stage(self, x, flow):
        from static.world_mobs.test_world_mob_runtime import request
        raw = request(ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.call(lambda: setattr(x.a.e, 'last_result', {}))
        x.a.dispatch(raw)
        result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(result.get('accepted'), (result, x.a.events[-10:], x.b.events[-10:]))
        return raw

    def stage_receipt(self, x, flow):
        def receipt():
            service = x.a.c.player_combat
            jobs = [service.manager.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                    if key.startswith(f'player:{ROOT}:{flow}:')]
            self.assertEqual(len(jobs), 1, (jobs, x.a.events[-15:], x.b.events[-15:]))
            job, = jobs
            self.assertEqual(job.status, 'settled')
            self.assertTrue(job.ack.accepted, job.ack.value)
            return job
        return x.a.call(receipt)

    def cast_stage(self, x, flow):
        raw = self.issue_stage(x, flow)
        for _ in range(12):
            x.advance(.2)
            if x.a.call(lambda: x.a.c.world_mobs.casts.get((ROOT, flow), {}).get('hit')):
                break
        return raw, self.stage_receipt(x, flow)

    def low_hp(self, x):
        def change():
            draft = copy.deepcopy(x.b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            x.b.store._commit(draft)
            x.b.c.active[2]._restore()
            x.b.c.fashion_youyu.publish_current()
        x.b.call(change)
        x.flush(2)

    def test_paid_second_player_kill_grants_fifty_once_after_ack(self):
        x = self.setup_combat()
        _, first = self.cast_stage(x, 1912)
        self.assertEqual(first.ack.value['plan']['skill_id'], FIRST)
        self.assertFalse(first.ack.value['plan']['killed'])
        self.assertEqual(x.a.state()['powers'][9][0], 0)
        self.low_hp(x)
        raw, second = self.cast_stage(x, 1913)
        self.assertEqual(second.ack.value['plan']['skill_id'], SECOND)
        self.assertTrue(second.ack.value['plan']['killed'])
        self.assertEqual(x.b.state()['hp'][0], 0)
        self.assertEqual(x.a.state()['powers'][9][0], 50)
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.a.state()['powers'][9][0], 50)

    def test_fengling_nonlethal_first_hit_suppresses_for_one_second_without_reward(self):
        from native_player_combat_control import controlled
        x = self.setup_combat()
        _, job = self.cast_stage(x, 1920)
        self.assertEqual(job.ack.value['plan']['skill_id'], FIRST)
        self.assertFalse(job.ack.value['plan']['killed'])
        row = x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((row['control'], row['source'], row['source_actor']),
                         ('suppression', ROOT, x.a.e.actor))
        self.assertGreater(row['until'], x.now)
        self.assertLessEqual(row['until'] - x.now, 1)
        self.assertEqual(x.a.state()['powers'][9][0], 0)
        self.assertTrue(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state,
                                                   scope=x.b.e.scope, now=x.now)))
        x.advance(1.01)
        self.assertFalse(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state,
                                                    scope=x.b.e.scope, now=x.now)))

    def test_fengling_first_hit_respects_receiver_immunity(self):
        x = self.setup_combat()
        def make_immune():
            e = x.b.e
            scope = x.b.c.fashion_youyu.tx.context()['scope']
            state = e.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['test:blood-immunity'] = dict(
                kind='superarmor', target=e.actor, scope=scope, until=e.clock()+30,
                modifiers={'immune_control': True})
            e.scope, e.state = scope, state
        x.b.call(make_immune)
        before = x.b.state()['hp'][0]
        _, job = self.cast_stage(x, 1921)
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], before)
        row = x.b.state()['entry']['status'].get('career_controls', {}).get(str(x.b.e.actor))
        self.assertFalse(row and row['source'] == ROOT)
        self.assertEqual(x.a.state()['powers'][9][0], 0)

    def test_normal_second_player_kill_grants_stage_and_fifty_fengyi(self):
        x = self.setup_combat(fengling=False)
        self.cast_stage(x, 1922)
        self.low_hp(x)
        _, job = self.cast_stage(x, 1923)
        self.assertEqual(job.ack.value['plan']['skill_id'], SECOND)
        self.assertTrue(job.ack.value['plan']['killed'])
        self.assertEqual(x.a.state()['powers'][9][0], 52)
        row = x.b.state()['entry']['status'].get('career_controls', {}).get(str(x.b.e.actor))
        self.assertFalse(row and row['source'] == ROOT)

    def test_fengling_first_player_kill_grants_fifty(self):
        x = self.setup_combat()
        self.low_hp(x)
        _, job = self.cast_stage(x, 1924)
        self.assertEqual(job.ack.value['plan']['skill_id'], FIRST)
        self.assertTrue(job.ack.value['plan']['killed'])
        self.assertEqual(x.a.state()['powers'][9][0], 50)
        row = x.b.state()['entry']['status'].get('career_controls', {}).get(str(x.b.e.actor))
        self.assertFalse(row and row['source'] == ROOT)

    def test_receiver_store_retry_does_not_install_control_or_reward_early(self):
        x = self.setup_combat()
        self.cast_stage(x, 1925)
        self.low_hp(x)
        before = x.b.state()
        raw = self.issue_stage(x, 1926)
        def poll_receiver():
            for packet in x.b.call(lambda: x.b.c.player_combat.poll()):
                x.b.send(packet)
        with patch.object(x.b.store, '_commit', side_effect=OSError('temporary blood receiver write failure')) as writer:
            for _ in range(15):
                if x.a.call(lambda: x.a.c.player_combat.tx.active is not None):
                    break
                x.now += .05
                for owner in (x.a, x.b):
                    owner.call(owner.sample)
                x.a.pump()
            self.assertIsNotNone(x.a.call(lambda: x.a.c.player_combat.tx.active), x.a.events[-12:])
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        failed = x.b.state()
        self.assertEqual((failed['file'], failed['hp']), (before['file'], before['hp']))
        self.assertEqual(failed['entry']['status'].get('career_controls'),
                         before['entry']['status'].get('career_controls'))
        self.assertEqual(x.a.state()['powers'][9][0], 0)
        x.now += .26
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        with patch.object(x.b.store, '_commit', wraps=x.b.store._commit) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        x.flush(4)
        job = self.stage_receipt(x, 1926)
        self.assertTrue(job.ack.value['plan']['killed'])
        self.assertEqual(x.b.state()['hp'][0], 0)
        self.assertEqual(x.a.state()['powers'][9][0], 50)
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.a.state()['powers'][9][0], 50)

    def test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once(self):
        x = self.setup_combat()
        self.cast_stage(x, 1927)
        self.low_hp(x)
        raw = self.issue_stage(x, 1928)
        for _ in range(15):
            if x.a.call(lambda: x.a.c.player_combat.tx.active is not None):
                break
            x.now += .05
            for owner in (x.a, x.b):
                owner.call(owner.sample)
            x.a.pump()
        tx = x.a.c.player_combat.tx
        token = x.a.call(lambda: tx.active)
        self.assertIsNotNone(token, x.a.events[-12:])
        for packet in x.b.call(lambda: x.b.c.player_combat.poll()):
            x.b.send(packet)
        job = x.service.transfers.jobs[token]
        self.assertEqual(job.status, 'acknowledged')
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertTrue(job.ack.value['plan']['killed'])
        self.assertFalse(job.ack.value['plan']['duel_defeat'])
        target = x.b.state()
        self.assertEqual(target['hp'][0], 0)
        before = x.a.state()
        self.assertEqual(before['powers'][9][0], 0)
        with patch.object(tx, 'prepare_source', side_effect=OSError('temporary blood source prepare failure')):
            with self.assertRaisesRegex(OSError, 'source prepare failure'):
                x.a.call(tx.poll)
        self.assertEqual(job.status, 'acknowledged')
        self.assertEqual(x.a.state(), before)
        self.assertEqual(x.b.state(), target)
        x.flush(4)
        self.assertEqual(self.stage_receipt(x, 1928).request.token, token)
        self.assertEqual(x.a.state()['powers'][9][0], 50)
        self.assertEqual(x.b.state()['file'], target['file'])
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.a.state()['powers'][9][0], 50)
        self.assertEqual(x.b.state()['file'], target['file'])

    def test_wuqu_second_hit_denies_lightness_then_expires_without_blocking_ordinary_skills(self):
        from native_career_flight import HOP
        from native_player_combat_control import cast_request
        from skill_support import build_cast_failure
        from static.world_mobs.test_world_mob_runtime import request
        x = self.setup_combat(fengling=False, group=11311300)
        self.cast_stage(x, 1930)
        self.assertNotIn(disorder_tag(x.b.e.actor),
                         x.b.state()['entry']['status'].get('career_effect_leases', {}))
        raw, job = self.cast_stage(x, 1931)
        self.assertEqual(job.ack.value['plan']['skill_id'], SECOND)
        self.assertFalse(job.ack.value['plan']['killed'])
        lease = x.b.state()['entry']['status']['career_effect_leases'][disorder_tag(x.b.e.actor)]
        self.assertEqual(lease['until'], job.ack.value['plan']['quoted_at'] + DISORDER_SECONDS)
        self.assertTrue(x.b.call(lambda: denies_lightness(x.b.e.state, x.b.e.actor, x.b.e.scope, x.now)))
        self.assertIn(build_cast_failure(HOP, 1932),
                      x.b.dispatch(request(HOP, 1932, x.a.e.actor, actor=x.b.e.actor, direction=0.)))
        ordinary = request(ROOT, 1933, x.a.e.actor, actor=x.b.e.actor, direction=0.)
        self.assertIsNone(x.b.call(lambda: cast_request(x.b.c, 0x172, ordinary)))
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][disorder_tag(x.b.e.actor)], lease)
        self.assertEqual(x.a.state()['powers'][9][0], 2)
        x.advance(lease['until'] - x.now + .01)
        self.assertFalse(x.b.call(lambda: denies_lightness(x.b.e.state, x.b.e.actor, x.b.e.scope, x.now)))
        hop = request(HOP, 1934, x.a.e.actor, actor=x.b.e.actor, direction=0.)
        self.assertIsNone(x.b.call(lambda: cast_request(x.b.c, 0x172, hop)))

    def test_wuqu_receiver_store_failure_retries_disorder_once_without_replay_extension(self):
        x = self.setup_combat(group=11311300)
        self.cast_stage(x, 1935)
        before = x.b.state()
        raw = self.issue_stage(x, 1936)
        with patch.object(x.b.store, '_commit', side_effect=OSError('temporary blood Qisha write failure')) as writer:
            x.advance(.3)
            x.flush(2)
            writer.assert_called()
            self.assertEqual(x.b.state()['hp'], before['hp'])
            self.assertEqual(x.b.state()['file'], before['file'])
            self.assertNotIn(disorder_tag(x.b.e.actor),
                             x.b.state()['entry']['status'].get('career_effect_leases', {}))
        x.advance(.3)
        x.flush(4)
        job = self.stage_receipt(x, 1936)
        self.assertTrue(job.ack.value['hit'])
        lease = x.b.state()['entry']['status']['career_effect_leases'][disorder_tag(x.b.e.actor)]
        self.assertEqual(lease['until'], job.ack.value['plan']['quoted_at'] + DISORDER_SECONDS)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][disorder_tag(x.b.e.actor)], lease)
        self.assertEqual(x.a.state()['powers'][9][0], 0)


if __name__ == '__main__':
    unittest.main()
