"""化龙破军真人适配器的原选区校验与三维范围交集。"""
import copy
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import native_player_combat_damage as damage
import native_player_combat_conglong_hualong as hualong


class ConglongHualongPlayerGeometryTests(unittest.TestCase):
    def shape(self):
        return dict(shape='rectangle', method=2, modelType=4, range=750, scalar_max=750,
                    distanceMin=0, width=700, height=300, distanceOffset=-50)

    def phase_case(self, ordinal=2, now=100., until=103.):
        stages = [{'skill': hualong.OPENING}, *({'skill': hualong.LEAF} for _ in range(8))]
        plan = {'stages': stages, '_hualong_fusion': {'until': until}}
        sequence = SimpleNamespace(sequence=SimpleNamespace(plan=plan))
        phase = dict(root=hualong.ROOT, skill=hualong.LEAF, ordinal=ordinal,
                     last=ordinal == 9, career_sequence=sequence)
        row = {'_hualong_fusion': {'policy': hualong.FUSION_POLICY, 'blade': ordinal - 1}}
        entry = SimpleNamespace(profile={}, clock=lambda: now)
        return entry, phase, row

    def resolve_phase(self, entry, phase, context, row):
        with patch.object(hualong, 'selected', return_value=hualong.ROOT), \
                patch('native_career_sequence.resolve_phase_row', return_value=row), \
                patch.object(hualong, 'geometry', return_value=self.shape()):
            return hualong.phase_row(entry, phase, context)

    def test_geometry_reuses_complete_area_owner_selection_and_rejects_changes(self):
        row = {'id': hualong.LEAF}
        original = self.shape()
        with patch('native_career_area_owner.geometry', return_value=original) as read_geometry:
            self.assertIs(hualong.geometry(row), original)
        read_geometry.assert_called_once_with(row)

        for key, value in (('shape', 'round'), ('method', 5), ('modelType', 3),
                           ('range', 749), ('scalar_max', 751), ('width', 699),
                           ('height', 301), ('distanceOffset', 0)):
            changed = copy.deepcopy(original)
            changed[key] = value
            with self.subTest(key=key), patch('native_career_area_owner.geometry', return_value=changed):
                with self.assertRaises(ValueError):
                    hualong.geometry(row)

    def test_rectangle_offset_height_layer_and_three_dimensional_reach_intersect(self):
        shape = self.shape()
        origin = (1000., 2000., 3000., 0)
        self.assertTrue(hualong.contains(shape, origin, (1700., 2000., 3000., 0), 0.))
        self.assertFalse(hualong.contains(shape, origin, (1700.01, 2000., 3000., 0), 0.))
        self.assertTrue(hualong.contains(shape, origin, (1000., 2350., 3300., 0), 0.))
        self.assertFalse(hualong.contains(shape, origin, (1000., 2350.01, 3000., 0), 0.))
        self.assertFalse(hualong.contains(shape, origin, (1000., 2000., 3300.01, 0), 0.))
        self.assertFalse(hualong.contains(shape, origin, (1000., 2000., 3000., 1), 0.))
        self.assertFalse(hualong.contains(shape, origin, (1700., 2000., 3300., 0), 0.))

    def test_original_minimum_scalar_distance_is_preserved(self):
        shape = self.shape()
        shape['distanceMin'] = 100
        origin = (1000., 2000., 3000., 0)
        self.assertFalse(hualong.contains(shape, origin, origin, 0.))
        self.assertTrue(hualong.contains(shape, origin, (1100., 2000., 3000., 0), 0.))

    def test_local_damage_bonus_uses_actual_player_count_and_caps_at_fifty_percent(self):
        self.assertEqual([hualong.damage_factor(n) for n in (1, 2, 3, 6, 9)],
                         [1., 1.1, 1.2, 1.5, 1.5])
        for invalid in (0, -1, 1.5, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                hualong.damage_factor(invalid)

    def test_damage_request_facts_are_bound_to_the_signed_hualong_stage(self):
        scope = (101, 402002, 'scene-a', 7)
        snapshot = SimpleNamespace(signature='snapshot', generation=8, context={'scope': scope})
        target = SimpleNamespace(actor=202)
        facts = dict(root=hualong.ROOT, phase=hualong.LEAF, flow=42, generation=8, scope=scope,
                     target=target.actor, ordinal=2, last_phase=False, hualong_stage='contact',
                     target_count=1, target_player_count=1, player_target_count=1)
        request = SimpleNamespace(payload={'source_snapshot': snapshot.signature,
                                           'source': {'facts': facts}})
        relation = SimpleNamespace(root=hualong.ROOT, flow=42, source_snapshot=snapshot,
                                   target=target, service=SimpleNamespace(
                                       _reservation=lambda _relation: SimpleNamespace(request=request)))
        self.assertIs(damage._hualong_request_facts(relation, hualong.LEAF), facts)

        for key, value in (('ordinal', 9), ('last_phase', 1), ('target_count', True),
                           ('player_target_count', True), ('hualong_stage', 'settle')):
            changed = copy.deepcopy(facts)
            changed[key] = value
            request.payload['source']['facts'] = changed
            with self.subTest(key=key), self.assertRaises(ValueError):
                damage._hualong_request_facts(relation, hualong.LEAF)

    def test_receiver_request_rejects_invalid_blade_and_noncanonical_counts(self):
        from native_player_combat_relation import Relation

        scope = (101, 402002, 'scene-a', 7)
        origin = (1000., 2000., 3000., 0)
        target_position = (1200., 2000., 3000., 0)
        profile = {}
        source_snapshot = SimpleNamespace(signature='snapshot', generation=8,
                                           context={'scope': scope}, profile=profile)
        target = SimpleNamespace(actor=202)
        relation = SimpleNamespace(root=hualong.ROOT, source=object(), target=target, flow=42,
            source_snapshot=source_snapshot,
            target_snapshot=SimpleNamespace(context={'position': target_position}))
        service = SimpleNamespace(lease=object())
        facts = dict(root=hualong.ROOT, phase=hualong.LEAF, target=target.actor, flow=42,
                     scope=scope, generation=8, ordinal=2, last_phase=False,
                     target_count=1, target_player_count=1, player_target_count=1,
                     hualong_policy=hualong.POLICY, hualong_stage='contact',
                     hualong_origin=origin, hualong_direction=0., hualong_geometry=self.shape(),
                     position=origin)
        request = SimpleNamespace(key=hualong._key(42, 8, 2, target.actor, True),
            payload={'source': {'facts': facts}, 'pojun_probe': True}, source=object())

        with patch.object(hualong, 'selected', return_value=hualong.ROOT):
            hualong.validate_request(service, relation, request)

            for key, value in (('ordinal', 1), ('ordinal', 10), ('last_phase', 1),
                               ('target_count', True), ('player_target_count', True)):
                changed = copy.deepcopy(facts)
                changed[key] = value
                request.payload['source']['facts'] = changed
                request.key = hualong._key(42, 8, changed['ordinal'], target.actor, True)
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    hualong.validate_request(service, relation, request)

    def test_modifier_validation_uses_signed_hit_count_and_blade_identity(self):
        scope = (101, 402002, 'scene-a', 7)
        snapshot = SimpleNamespace(signature='snapshot', generation=8, context={'scope': scope})
        source = SimpleNamespace(actor=101)
        target = SimpleNamespace(actor=202)
        facts = dict(root=hualong.ROOT, phase=hualong.LEAF, flow=42, generation=8, scope=scope,
                     target=target.actor, ordinal=3, last_phase=False, hualong_stage='apply',
                     target_count=2, target_player_count=2, player_target_count=2)
        request = SimpleNamespace(payload={'source_snapshot': snapshot.signature,
                                           'source': {'facts': facts}})
        relation = SimpleNamespace(root=hualong.ROOT, flow=42, source=source, target=target,
            source_snapshot=snapshot, counter=None, wanxiang_counter=None, driver=None,
            zhenwu_area=None, heguang=None,
            service=SimpleNamespace(_reservation=lambda _relation: SimpleNamespace(request=request)))

        with patch('native_career_damage_modifiers.validate_binding') as validate_binding:
            damage._modifiers(relation, hualong.LEAF, None,
                              SimpleNamespace(damage_factor=1.1), None)
        self.assertEqual(validate_binding.call_args.kwargs['phase'], 'default:3')
        self.assertEqual(validate_binding.call_args.kwargs['generation'], snapshot.generation)

        with patch('native_career_damage_modifiers.validate_binding'):
            with self.assertRaisesRegex(ValueError, '实际命中的真人数量修正'):
                damage._modifiers(relation, hualong.LEAF, None,
                                  SimpleNamespace(damage_factor=1.2), None)

    def test_phase_rows_follow_opening_then_eight_paid_blades(self):
        for ordinal in (2, 9):
            entry, phase, row = self.phase_case(ordinal=ordinal)
            with self.subTest(ordinal=ordinal):
                self.assertIs(self.resolve_phase(entry, phase, {}, row), row)

        entry, phase, row = self.phase_case()
        row['_hualong_fusion']['blade'] = 2
        with self.assertRaisesRegex(ValueError, '已付款的原八刀阶段'):
            self.resolve_phase(entry, phase, {}, row)

        entry, phase, row = self.phase_case()
        phase['last'] = True
        with self.assertRaisesRegex(ValueError, '已付款的原八刀阶段'):
            self.resolve_phase(entry, phase, {}, row)

    def test_three_second_deadline_rejects_new_stage_but_allows_issued_settlement(self):
        entry, phase, row = self.phase_case(now=103., until=103.)
        with self.assertRaisesRegex(ValueError, '三秒期限'):
            self.resolve_phase(entry, phase, {}, row)

        with patch.object(hualong, 'selected', return_value=hualong.ROOT), \
                patch('native_career_sequence.resolve_phase_row', return_value=row), \
                patch.object(hualong, 'geometry', return_value=self.shape()):
            self.assertIs(hualong.phase_row(entry, phase, {}, settling=True), row)

    def test_player_count_is_one_during_contact_then_confirmed_hits_during_apply(self):
        entry, phase, row = self.phase_case()
        contacts = ((202, object(), None, None, 'contact-1'),
                    (203, object(), None, None, 'contact-2'))
        for applying, expected_count, expected_stage in ((False, 1, 'contact'),
                                                          (True, 2, 'apply')):
            wave = SimpleNamespace(phase=phase, applying=applying, contacts=contacts,
                                   origin=(100., 200., 300., 0), direction=0.)
            service = SimpleNamespace(entry=entry, hualong_area=wave)
            with self.subTest(stage=expected_stage), \
                    patch.object(hualong, 'selected', return_value=hualong.ROOT), \
                    patch('native_career_sequence.resolve_phase_row', return_value=row), \
                    patch.object(hualong, 'geometry', return_value=self.shape()):
                facts = hualong.source_facts(service, phase, {})
            self.assertEqual((facts['target_count'], facts['target_player_count'],
                              facts['player_target_count']), (expected_count,) * 3)
            self.assertEqual(facts['hualong_stage'], expected_stage)

    def test_zero_damage_contact_does_not_hide_later_positive_damage_resource_source(self):
        from dataclasses import replace
        from native_player_combat_transfer import Ack

        phase = object()
        targets = ((281475032261358, object(), None, None, 'contact-1'),
                   (281475032261359, object(), None, None, 'contact-2'))
        first_payload = {'relation': 'grant-1'}
        wave = hualong.Wave(phase, {}, b'', (100., 200., 300., 0), 0., self.shape(),
                            targets, (), applying=True, payload=first_payload)
        first_source, second_source = SimpleNamespace(phase=phase), SimpleNamespace(phase=phase)
        sources = {f'apply-{targets[0][0]}': first_source,
                   f'apply-{targets[1][0]}': second_source}
        relations = SimpleNamespace(grants={'grant-1': object(), 'grant-2': object()})
        entry = SimpleNamespace(actor=281475032261357, state={})
        powers = {}
        service = SimpleNamespace(
            tx=SimpleNamespace(validate_ack=lambda _request, _ack: None),
            hualong_area=wave,
            sources=sources,
            manager=SimpleNamespace(relations=relations),
            entry=entry,
            host=SimpleNamespace(store=SimpleNamespace(wall_clock=lambda: 0), c=SimpleNamespace(
                active=[None, SimpleNamespace(bag=SimpleNamespace(effect_handler=
                    SimpleNamespace(powers=powers)))])),
            c=SimpleNamespace(fashion_youyu=SimpleNamespace(publish_current=lambda: None)))
        zero_plan = dict(hits=[dict(hit=True, critical=False)], damage=0,
                         new_hp=(100, 100), new_dingli=(50, 50), killed=False, duel_defeat=False)
        positive_plan = dict(hits=[dict(hit=True, critical=False)], damage=25,
                             new_hp=(75, 100), new_dingli=(50, 50), killed=False, duel_defeat=False)
        result = SimpleNamespace(state={'settled': True}, changes={})

        with patch('native_player_combat_phase.finish_source', return_value=result) as finish_source:
            for (actor, *_), payload, plan in zip(
                    targets, (first_payload, {'relation': 'grant-2'}), (zero_plan, positive_plan)):
                if actor == 281475032261359:
                    service.hualong_area = replace(service.hualong_area, payload=payload)
                request = SimpleNamespace(key=f'apply-{actor}', payload=payload,
                                          target=SimpleNamespace(actor=actor))
                prepared = hualong.settle(service, request, Ack(True, dict(
                    plan=plan, target_facts={'target': actor})))
                prepared.install()

        finish_source.assert_called_once()
        self.assertIs(finish_source.call_args.args[0], second_source)
        self.assertIs(finish_source.call_args.args[1], positive_plan)
        self.assertEqual(finish_source.call_args.kwargs['player_hit_actors'],
                         (281475032261358, 281475032261359))

    def test_real_qisha_rejects_selected_player_and_front_cast_excludes_nearby_duel_player(self):
        from native_conglong_fusion import QISHA, selected
        from static.skill_semantics import test_player_combat_session as fixture
        from static.world_mobs.test_world_mob_runtime import request

        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, target_role_level=200, careers=(10, 0))
        x.a.request(0x1b3b, struct.pack('>ii', 11, 0))
        x.flush(2)
        self.assertEqual(selected(x.a.e.profile), QISHA)
        x.duel()
        x.a.call(lambda: x.a.effect.powers.update({9: (0, 100)}))
        before_source, before_target = x.a.state(), x.b.state()
        before_rng = x.a.call(x.a.c.player_combat.host.rng.getstate)
        service = x.a.c.player_combat
        before_jobs = set(service.manager.transfers.jobs)
        before_grants = set(service.manager.relations.grants)
        selected_raw = request(QISHA, 2082, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(selected_raw)
        self.assertFalse(x.a.call(lambda: x.a.e.last_result.get('accepted')))
        self.assertEqual(x.a.state(), before_source)
        self.assertEqual(x.b.state(), before_target)
        self.assertEqual(x.a.call(x.a.c.player_combat.host.rng.getstate), before_rng)
        self.assertEqual(set(service.manager.transfers.jobs), before_jobs)
        self.assertEqual(set(service.manager.relations.grants), before_grants)

        event_start = len(x.a.events)
        raw = request(QISHA, 2083, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        accepted = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(accepted.get('accepted'), (accepted, x.a.events[-10:]))
        cooldowns = dict(x.a.state()['cooldowns'])
        for _ in range(60):
            x.advance(.05)
            x.flush(3)
            if x.a.call(lambda: x.a.c.world_mobs.casts[(QISHA, 2083)]['hit']):
                break
        else:
            self.fail(('七杀无目标施放未完成八刀', x.a.events[-15:]))
        state = x.a.state()
        self.assertEqual(x.b.state()['hp'], before_target['hp'])
        self.assertEqual(set(service.manager.transfers.jobs), before_jobs)
        self.assertEqual(set(service.manager.relations.grants), before_grants)
        own = state['entry']['career_semantics']['10']
        self.assertFalse([token for token in own['once']
                          if token.startswith(f'once:hualong_gain:{QISHA}:2083:')])
        passive_gains = sum(1 for event, facts in x.a.events[event_start:]
                            if event == 'career_description_tick_committed' and 9 in facts['changes'])
        self.assertEqual(state['powers'][9][0], passive_gains)
        self.assertNotIn('hualong_channel', own['statuses'])
        self.assertEqual(sum(event == 'career_description_cast_committed' and facts.get('root') == QISHA
                             for event, facts in x.a.events[event_start:]), 1)
        self.assertEqual(state['cooldowns'], cooldowns)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.b.state()['hp'], before_target['hp'])
        self.assertEqual(x.a.state()['powers'][9], state['powers'][9])
        self.assertEqual(x.a.state()['cooldowns'], cooldowns)

    def test_real_public_war_hualong_pojun_commits_two_player_hits_and_bonus(self):
        from native_conglong_fusion import POJUN, selected
        from static.skill_semantics import test_player_combat_session as fixture
        from static.world_mobs.test_world_mob_runtime import request

        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, target_role_level=200, careers=(10, 0))
        x.a.request(0x1b3b, struct.pack('>ii', 24, 0))
        x.flush(2)
        self.assertEqual(selected(x.a.e.profile), POJUN)

        role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='化龙破军第二真人')
        friend_role = dict(x.b.role, actor_id=x.b.e.actor + 2, name='化龙范围内友军')
        outside_role = dict(x.b.role, actor_id=x.b.e.actor + 3, name='化龙范围外敌军')
        fixture.save_roles(x.f.root / 'offline_roles.json',
                           [x.a.role, x.b.role, role, friend_role, outside_role])
        second = fixture.ConnectionOwner(x, role, 10200)
        self.addCleanup(second.close)
        friend = fixture.ConnectionOwner(x, friend_role, 10150)
        self.addCleanup(friend.close)
        outside = fixture.ConnectionOwner(x, outside_role, 10900)
        self.addCleanup(outside.close)
        wall, guilds = x.declare_public_war()
        for peer, captain, guild, token in ((second, x.b, guilds[1], 'b'),
                                            (friend, x.a, guilds[0], 'd'),
                                            (outside, x.b, guilds[1], 'e')):
            peer.call(lambda peer=peer: setattr(peer.store, 'wall_clock', lambda: wall[0]))
            peer.call(lambda peer=peer: peer.c.social.join_alliance(peer.e.actor, 5))
            captain.call(lambda captain=captain, peer=peer, token=token:
                         captain.c.social.invite_to_family(peer.e.actor, token * 64))
            peer.call(lambda captain=captain, peer=peer, guild=guild, token=token:
                      peer.c.social.answer_family_invitation(captain.e.actor, guild, True, token * 64))
        extra = (second, friend, outside)
        x.flush(3, extra=extra)

        targets = (x.b, second)
        hp_before = {peer.e.actor: peer.state()['hp'][0] for peer in targets}
        excluded_before = {peer.e.actor: peer.state()['hp'] for peer in (friend, outside)}
        event_start = len(x.a.events)
        def ready():
            x.a.effect.powers[9] = (0, 100)
            # 原夹具命中达 609.2%，会被报价上限截为必中；设 100% 以覆盖真实漏击。
            x.a.e.profile['fight'][37] = 1000
            x.a.c.player_combat.host.rng.seed(15)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        flow = 2081
        raw = request(POJUN, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        accepted = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertTrue(accepted.get('accepted'), (accepted, x.a.events[-10:]))
        cooldowns = dict(x.a.state()['cooldowns'])

        retry_checked = False
        commit = x.b.store._commit
        def fail_first_actual_store_commit(proposed):
            nonlocal retry_checked
            if not retry_checked:
                self.assertEqual(x.b.store.state.powers[0][0], hp_before[x.b.e.actor])
                retry_checked = True
                raise OSError('temporary Hualong Pojun write failure')
            return commit(proposed)
        with patch.object(x.b.store, '_commit', side_effect=fail_first_actual_store_commit):
            for _ in range(60):
                x.advance(.05, extra=extra)
                x.flush(4, extra=extra)
                if x.a.call(lambda: x.a.c.world_mobs.casts[(POJUN, flow)]['hit']):
                    break
            else:
                self.fail(('化龙破军真人八刀未在期限内结束', x.a.events[-15:]))
        self.assertTrue(retry_checked)

        service = x.a.c.player_combat
        jobs = [job for job in service.manager.transfers.jobs.values()
                if job.request.key.startswith(f'hualong-player:{flow}:')]
        probes = [job for job in jobs if job.request.key.endswith(':contact')]
        applied = [job for job in jobs if not job.request.key.endswith(':contact')]
        self.assertEqual(len(probes), 16, (
            [(job.request.key, job.status, job.ack.accepted if job.ack else None,
              job.ack.error if job.ack else None) for job in jobs],
            x.a.events[-15:], x.a.call(lambda: x.a.e.last_result)))
        self.assertTrue(retry_checked)
        self.assertTrue(all(job.status == 'settled' and job.contact_verified and job.ack.accepted
                            and type(job.ack.value['hit']) is bool for job in probes),
                        [(job.request.key, job.status, job.target_committed,
                          job.ack.accepted if job.ack else None, job.ack.error if job.ack else None)
                         for job in probes])
        probe_hits = {}
        for job in probes:
            probe_hits.setdefault(job.request.payload['source']['facts']['ordinal'], {})[
                job.request.target.actor] = job.ack.value['hit']
        apply_actors = {}
        for job in applied:
            facts = job.request.payload['source']['facts']
            apply_actors.setdefault(facts['ordinal'], set()).add(job.request.target.actor)
            self.assertTrue(job.status == 'settled' and job.target_committed and job.ack.accepted
                            and job.ack.value['plan']['hits'][0]['hit'] is True)
        for ordinal, hits in probe_hits.items():
            expected = {actor for actor, hit in hits.items() if hit}
            self.assertEqual(apply_actors.get(ordinal, set()), expected)
            for job in (item for item in applied
                        if item.request.payload['source']['facts']['ordinal'] == ordinal):
                count = len(expected)
                self.assertEqual(job.request.payload['source']['facts']['player_target_count'], count)
                self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],
                                 hualong.damage_factor(count))
        self.assertTrue(any(all(result.values()) for result in probe_hits.values()), probe_hits)
        self.assertTrue(any(not hit for result in probe_hits.values() for hit in result.values()), probe_hits)
        self.assertEqual(sorted(probe_hits), list(range(2, 10)))
        for peer in (friend, outside):
            self.assertEqual(peer.state()['hp'], excluded_before[peer.e.actor])
        self.assertEqual({job.request.target.actor for job in jobs},
                         {peer.e.actor for peer in targets})
        for peer in targets:
            loss = sum(job.ack.value['plan']['damage'] for job in applied
                       if job.request.target.actor == peer.e.actor)
            self.assertEqual(hp_before[peer.e.actor] - peer.state()['hp'][0], loss)
            self.assertGreater(loss, 0)
        state = x.a.state()
        once = state['entry']['career_semantics']['10']['once']
        gain_tokens = [token for token in once if token.startswith(f'once:hualong_gain:{POJUN}:{flow}:')]
        self.assertEqual(len(gain_tokens), 8, gain_tokens)
        passive_gains = sum(1 for event, facts in x.a.events[event_start:]
                            if event == 'career_description_tick_committed' and 9 in facts['changes'])
        self.assertEqual(state['powers'][9][0], 8 + passive_gains)
        self.assertEqual(state['cooldowns'], cooldowns)
        self.assertEqual(sum(event == 'career_description_cast_committed' and facts.get('root') == POJUN
                             for event, facts in x.a.events[event_start:]), 1)
        self.assertNotIn('hualong_channel', state['entry']['career_semantics']['10']['statuses'])
        hp_after = {peer.e.actor: peer.state()['hp'] for peer in targets}
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(x.a.state()['powers'][9], state['powers'][9])
        self.assertEqual(x.a.state()['cooldowns'], cooldowns)
        self.assertEqual({peer.e.actor: peer.state()['hp'] for peer in targets}, hp_after)
        self.assertEqual(len([job for job in service.manager.transfers.jobs.values()
                              if job.request.key.startswith(f'hualong-player:{flow}:')]), len(jobs))


if __name__ == '__main__':
    unittest.main()
