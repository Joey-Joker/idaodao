"""掠瑶台真人付款身份、范围与请求绑定契约。"""
import unittest
from types import SimpleNamespace

from native_player_combat_changsheng_right import (
    HEIGHT_CM, KEY, POLICY, ROOT, WIDTH_CM, Wave, contains, request_facts, source_facts,
)


class ChangshengRightSourceFactsTests(unittest.TestCase):
    def setup_facts(self, branch='base', *, fengling=False, ordinal=1, last=True):
        flow, generation = 1921, 8
        actor = 0x1000000000001
        phase = dict(root=ROOT, skill=ROOT, flow=flow, generation=generation,
                     ordinal=ordinal, last=last, kind='default', expires=20.)
        cast = dict(charged=True, entry_controller=17, entry_generation=generation, hit=False)
        paid = dict(source=ROOT, branch=branch, fengling=fengling)
        wave = Wave(cast, phase, b'packet', (10000, 0, 3000, 0), 0.,
                    1000 if fengling else 700, fengling, 2 if branch == 'second' else 1,
                    (actor,))
        combat = SimpleNamespace(host=SimpleNamespace(casts={(ROOT, flow): cast}),
                                  changsheng_right=wave)
        entry = SimpleNamespace(profile=dict(id=12, _description_semantics_enabled=True),
            generation=generation,
            _career_cast_owner=SimpleNamespace(c=SimpleNamespace(player_combat=combat)),
            state={'career_semantics': {'12': {'statuses': {
                f'cast:{ROOT}:{flow}:{generation}': paid}}}})
        cast['entry_controller'] = id(entry)
        facts = dict(root=ROOT, phase=ROOT, flow=flow, generation=generation,
                     ordinal=ordinal, target=actor, effect_owners={})
        return entry, phase, facts, wave, paid, actor

    def test_paid_base_and_second_branch_define_input_segment(self):
        for branch, segment in (('base', 1), ('second', 2)):
            with self.subTest(branch=branch):
                entry, phase, facts, wave, _, _ = self.setup_facts(branch, fengling=True)
                result = source_facts(entry, phase, facts)
                self.assertEqual(result['input_segment'], segment)
                self.assertEqual(result['changsheng_right_length'], 1000)
                self.assertTrue(result['changsheng_right_fengling'])
                self.assertEqual(result['effect_owners']['changsheng_right_control'], 'receiver')
                self.assertEqual(result['changsheng_right_policy'], POLICY)

    def test_actual_entry_identity_and_wave_branch_must_match_payment(self):
        entry, phase, facts, wave, _, _ = self.setup_facts()
        phase['ordinal'] = 2
        with self.assertRaisesRegex(ValueError, '已付款'):
            source_facts(entry, phase, facts)

        entry, phase, facts, wave, _, _ = self.setup_facts(branch='second')
        entry._career_cast_owner.c.player_combat.changsheng_right = Wave(
            wave.cast, wave.phase, wave.raw, wave.origin, wave.direction, wave.length,
            wave.fengling, 1, wave.targets)
        with self.assertRaisesRegex(ValueError, '已付款分支'):
            source_facts(entry, phase, facts)

    def test_local_front_rectangle_and_physical_layer_limits(self):
        origin = (10000, 0, 3000, 0)
        self.assertTrue(contains(origin, (10700, 0, 3000, 0), 0., 700))
        self.assertTrue(contains(origin, (10850, 0, 3000, 0), 0., 1000))
        self.assertFalse(contains(origin, (10850, 251, 3000, 0), 0., 1000))
        self.assertFalse(contains(origin, (10850, 0, 3301, 0), 0., 1000))
        self.assertFalse(contains(origin, (10850, 0, 3000, 1), 0., 1000))
        self.assertEqual((WIDTH_CM, HEIGHT_CM), (500, 300))

    def test_request_must_be_bound_to_real_pair_and_paid_snapshot(self):
        entry, phase, facts, _, _, actor = self.setup_facts('second', fengling=True)
        facts = source_facts(entry, phase, facts)
        source = SimpleNamespace(actor=entry._career_cast_owner.c.player_combat.host.casts[
            (ROOT, phase['flow'])]['entry_controller'], token='source')
        source.actor = actor - 1
        target = SimpleNamespace(actor=actor, token='target')
        snapshot = SimpleNamespace(signature='snapshot', generation=phase['generation'], entry_id=17)
        request = SimpleNamespace(key=f'{KEY}{phase["flow"]}:{phase["generation"]}:2:{actor}',
            source=SimpleNamespace(actor=source.actor, lease_token=source.token, entry_id=17),
            target=SimpleNamespace(actor=target.actor, lease_token=target.token),
            payload=dict(source={'facts': facts}, source_snapshot=snapshot.signature,
                         relation='relation', key=f'{KEY}{phase["flow"]}:{phase["generation"]}:2:{actor}'))
        service = SimpleNamespace(_reservation=lambda relation: SimpleNamespace(request=request))
        relation = SimpleNamespace(service=service, source=source, target=target,
            source_snapshot=snapshot, token='relation', root=ROOT, flow=phase['flow'])
        self.assertIs(request_facts(relation, facts), facts)
        request.payload['relation'] = 'other'
        with self.assertRaisesRegex(ValueError, '签名Request'):
            request_facts(relation, facts)


class ChangshengRightPlayerTests(unittest.TestCase):
    def setup_combat(self, group=None):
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
            select_knack(x, knack, group, owner=x.a)

        def enable():
            x.a.e.profile['_description_semantics_enabled'] = True
            x.a.effect.powers[9] = (0, 100)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(enable)
        return x

    def enable_fengling(self, x):
        def activate():
            e = x.a.e
            scope = x.a.c.fashion_youyu.tx.context()['scope']
            state = e.fresh_state(scope)
            own = state.setdefault('career_semantics', {}).setdefault('12',
                dict(statuses={}, once=[], counters={}))
            from native_career_mechanic_state import profile_fingerprint
            own.update(scope=list(scope), profile=profile_fingerprint(e.profile))
            own['statuses']['fengling'] = dict(until=e.clock()+30, started=e.clock(), source=11151101)
            e.scope, e.state = scope, state
            x.a.c.fashion_youyu.publish_current()
        x.a.call(activate)

    def cast_right(self, x, flow, extra=()):
        from static.world_mobs.test_world_mob_runtime import request
        raw = request(ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(result.get('accepted'), (result, x.a.events[-10:], x.b.events[-10:]))
        for _ in range(30):
            x.advance(.2, extra=extra)
            done = x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, flow)]['hit'])
            if done:
                break
        self.assertTrue(done, x.a.events[-20:])
        service = x.a.call(lambda: x.a.c.player_combat)
        jobs = [service.manager.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                if key.startswith(f'{KEY}{flow}:')]
        self.assertEqual(len(jobs), 1 + len(extra))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        return raw, jobs

    def test_two_paid_inputs_keep_root_and_each_grant_two_fengyi_once(self):
        x = self.setup_combat()
        x.declare_public_war()
        _, first_jobs = self.cast_right(x, 1941)
        first = first_jobs[0].request.payload['source']['facts']
        first_cast = x.a.c.world_mobs.casts[(ROOT, 1941)]
        statuses = x.a.e.state['career_semantics']['12']['statuses']
        first_status = statuses[f'cast:{ROOT}:1941:{first_cast["entry_generation"]}']
        self.assertEqual((first['phase'], first['ordinal'], first['input_segment']), (ROOT, 1, 1))
        self.assertEqual(first_status['branch'], 'base')

        until = x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)]
        x.advance(max(0.,until-x.now))
        _, second_jobs = self.cast_right(x, 1942)
        self.assertEqual(x.a.c.fashion_summons.shared_group_sources[(x.a.e.actor,0)][::2], (11150703,800))
        second = second_jobs[0].request.payload['source']['facts']
        second_cast = x.a.c.world_mobs.casts[(ROOT, 1942)]
        second_status = x.a.e.state['career_semantics']['12']['statuses'][
            f'cast:{ROOT}:1942:{second_cast["entry_generation"]}']
        self.assertEqual((second['phase'], second['ordinal'], second['input_segment']), (ROOT, 1, 2))
        self.assertEqual(second_status['branch'], 'second')
        self.assertEqual(x.a.state()['powers'][9][0], 4)

    def test_pojun_counts_only_actual_distinct_opponent_hits(self):
        from static.skill_semantics import test_player_combat_session as fixture
        x = self.setup_combat(group=11313100)
        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='掠瑶台第二敌对玩家')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
        second = fixture.ConnectionOwner(x, role, 10200)
        self.addCleanup(second.close)
        wall, guilds = x.declare_public_war()
        second.call(lambda: setattr(second.store, 'wall_clock', lambda: wall[0]))
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'f' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(x.b.e.actor, guilds[1], True, 'a' * 64))
        x.flush(3, extra=(second,))

        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, second)}
        _, jobs = self.cast_right(x, 1943, extra=(second,))
        self.assertEqual({job.request.target.actor for job in jobs
                          if job.ack.value.get('hit') is True}, set(before))
        for owner in (x.b, second):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])
        cast = x.a.c.world_mobs.casts[(ROOT, 1943)]
        tag = f'cast:{ROOT}:1943:{cast["entry_generation"]}'
        self.assertEqual(x.a.e.state['career_semantics']['12']['statuses'][tag]['right_player_bonus'], 5)
        self.assertEqual(x.a.state()['powers'][9][0], 7)

    def test_receiver_store_failure_does_not_pay_source_or_apply_control(self):
        from unittest.mock import patch
        from static.world_mobs.test_world_mob_runtime import request
        x = self.setup_combat()
        self.enable_fengling(x)
        x.declare_public_war()
        before_a, before_b = x.a.state(), x.b.state()
        raw = request(ROOT, 1944, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)

        def poll_receiver():
            for packet in x.b.call(lambda: x.b.c.player_combat.poll()):
                x.b.send(packet)

        with patch.object(x.b.store, '_commit', side_effect=OSError('temporary right receiver write failure')) as writer:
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
        failed_a, failed_b = x.a.state(), x.b.state()
        self.assertEqual(failed_a['powers'][9][0], before_a['powers'][9][0])
        self.assertEqual((failed_b['file'], failed_b['hp']), (before_b['file'], before_b['hp']))
        self.assertEqual(failed_b['entry'], before_b['entry'])

        x.now += .26
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        with patch.object(x.b.store, '_commit', wraps=x.b.store._commit) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        x.flush(4)
        job = x.a.call(lambda: x.a.c.player_combat.manager.transfers.jobs[
            next(token for key, (_, token) in x.a.c.player_combat.tx.history.items()
                 if key.startswith(f'{KEY}1944:'))])
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.ack.accepted and job.ack.value['hit'])
        self.assertEqual(x.a.state()['powers'][9][0], before_a['powers'][9][0])
        row = x.b.e.state['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual((row['control'], row['source']), ('knockup', ROOT))
        after_a, after_b = x.a.state(), x.b.state()
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['powers'][9][0], after_a['powers'][9][0])
        self.assertEqual((x.b.state()['file'], x.b.state()['hp']), (after_b['file'], after_b['hp']))


if __name__ == '__main__':
    unittest.main()
