import copy
import struct
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture


class XueyiPlayerCombatSessionTests(unittest.TestCase):
    def setUp(self, knack=61704):
        import career_session
        import family_league as league
        import knack_state
        from actor_activity_state import DAY
        from native_purchase_store import PurchaseStore

        # Use the simulated league clock from login so ranking periods never run backward.
        self.league_wall = [league.SEASONS['8'].starts - 8 * DAY]

        def league_store(*args, **kwargs):
            return PurchaseStore(*args, **dict(kwargs, wall_clock=lambda: self.league_wall[0]))

        store_patch = patch('native_mall.PurchaseStore', side_effect=league_store)
        store_patch.start()
        self.addCleanup(store_patch.stop)

        knack_groups = knack_state.active_deco_ids
        from native_knack_catalog import KnackCatalog

        catalog = KnackCatalog()
        slot = next(row['iKnackPointPos'] for row in catalog.slots(11)
                    if knack in row['iSelectKnackIDGroupArray'])
        groups = catalog.selection_deco_ids(11, 130, slot, knack)
        knack_patch = patch.object(
            knack_state, 'active_deco_ids',
            side_effect=lambda progress, career, level:
            groups if career == 11 else knack_groups(progress, career, level))
        knack_patch.start()
        self.addCleanup(knack_patch.stop)

        load_profiles = career_session.load_profiles

        def load_test_profiles(*args, **kwargs):
            profiles = load_profiles(*args, **kwargs)
            for profile in profiles.values():
                if profile['id'] not in (0, 11):
                    continue
                profile['_description_semantics_enabled'] = True
                profile['fight'][37 if profile['id'] == 11 else 38] = 0
            return profiles

        with patch.object(career_session, 'load_profiles', side_effect=load_test_profiles):
            fixture.PlayerCombatSessionTests.setUp(self, careers=(11, 0))

    def flush(self, rounds=1, *, extra=()):
        fixture.PlayerCombatSessionTests.flush(self, rounds, extra=extra)

    def prepare_league(self):
        from actor_activity_state import DAY
        import family_league as league

        week = league.SEASONS['8'].starts
        wall = self.league_wall
        a, b = self.a.role['actor_id'], self.b.role['actor_id']
        targets = [dict(self.b.role, actor_id=b + index, name=f'雪衣范围目标{index}')
                   for index in (1, 2)]
        fixture.save_roles(self.f.root / 'offline_roles.json', [self.a.role, self.b.role, *targets])
        owners = [fixture.ConnectionOwner(self, role, 10200 + index * 100)
                  for index, role in enumerate(targets)]
        for owner in owners:
            self.addCleanup(owner.close)
            self.sent[owner.role['actor_id']] = []
        self.a.call(lambda: fixture.PlayerCombatSessionTests.create_league_guild(self, self.a))
        opponent_guild = self.b.call(lambda: fixture.PlayerCombatSessionTests.create_league_guild(self, self.b))
        for owner in owners:
            actor = owner.role['actor_id']
            owner.call(lambda owner=owner, actor=actor: owner.c.social.join_alliance(actor, 5))
            owner.call(lambda owner=owner, actor=actor: owner.c.social.join_family(actor, opponent_guild, ''))
        ids = [owner.role['actor_id'] for owner in owners]
        self.b.call(lambda: self.b.c.social.join_list(self.b.e.actor, applicant_ids=ids,
                                                       agree=True, request_key='b' * 64))
        for owner in owners:
            owner.call(owner.c.social.receive_reviews)

        wall[0] = week + DAY
        for owner in (self.a, self.b):
            packets = owner.request(league.APPLY_REQ, b'\0')
            self.assertIn(struct.pack('>I', league.APPLY_RSP), [packet[4:8] for packet in packets])

        wall[0] = week + league.NORMAL_ENTRY
        participants = (self.a, self.b, *owners)
        for index, owner in enumerate(participants):
            packets = owner.request(league.ENTER_REQ, b'\0')
            self.assertIn(struct.pack('>I', 0x3fd), [packet[4:8] for packet in packets])
            owner.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
            owner.x, owner.y = 100000 + index * 100, 100000
            owner.call(owner.sample)
        self.flush(3, extra=owners)
        instance = self.a.call(lambda: self.a.c.instance_id)
        for owner in participants:
            self.assertEqual(owner.call(lambda: owner.c.instance_id), instance)
            self.assertTrue(any(packet[4:8] == struct.pack('>I', 0x579)
                                for packet in self.sent[owner.role['actor_id']]))
        return owners, wall

    def configure_profiles(self, targets):
        self.a.call(lambda: self.a.c.world_mobs.rng.seed(4))

    def pump(self, owner):
        self.sent.setdefault(owner.role['actor_id'], []).extend(owner.pump())

    def poll_receiver(self, owner):
        for packet in owner.call(lambda: owner.c.player_combat.poll()):
            owner.send(packet)

    def test_pojun_counts_confirmed_hits_retries_receiver_commit_and_ignores_replay(self):
        import native_player_combat_xueyi_area as xueyi

        targets, wall = self.prepare_league()
        self.configure_profiles(targets)
        self.assertEqual(self.a.e.profile['_knack_deco_groups'], [xueyi.POJUN_GROUP])
        import family_league as league
        wall[0] = league.SEASONS['8'].starts + league.FIRST_START
        self.flush(extra=targets)
        for owner in (self.a, self.b, *targets):
            side = owner.call(lambda owner=owner: self.casts.snapshots[
                owner.c.fashion_youyu.tx.lease.token].context.get('league_pvp'))
            self.assertIsNotNone(side, f'联赛开战身份尚未发表: actor={owner.role["actor_id"]}')
        raw = fixture.skill_request(xueyi.ROOT, 73, self.b.role['actor_id'],
                                    actor=self.a.role['actor_id'], direction=0.)
        before_targets = {owner.role['actor_id']: owner.state() for owner in (self.b, *targets)}
        before_seen = self.a.call(lambda: set(self.a.e.seen))
        replies = self.a.dispatch(raw)

        owners = (self.b, *targets)
        first_target = self.b
        for _ in range(16):
            for owner in owners:
                self.pump(owner)
            self.pump(self.a)
            wave = self.a.call(lambda: self.a.c.player_combat.xueyi_area)
            if (wave is not None and wave.applying and wave.payload is not None
                    and wave.targets[0][0] == first_target.role['actor_id']):
                break
        else:
            wave = self.a.call(lambda: self.a.c.player_combat.xueyi_area)
            summary = None if wave is None else dict(phase=wave.phase, targets=[t[0] for t in wave.targets],
                contacts=wave.contacts, hits=wave.hits, feedback=wave.feedback,
                applying=wave.applying, payload=wave.payload)
            jobs = [(job.request.key, job.request.target.actor, job.ack.value)
                    for job in self.service.transfers.jobs.values()]
            events = self.a.call(lambda: self.a.events[-8:])
            result = self.a.call(lambda: self.a.e.last_result)
            seen_delta = self.a.call(lambda: set(self.a.e.seen) - before_seen)
            views = {owner.role['actor_id']: owner.call(lambda owner=owner: dict(
                family=owner.store.state.social['family_id'],
                league=tuple(owner.c.instances.context['league_match'][k] for k in ('pair', 'side')),
                pvp=tuple(__import__('family_league').pvp_identity(owner.c.world_mobs, verify_result=True).__dict__.values()),
                published=tuple(self.casts.snapshots[owner.c.fashion_youyu.tx.lease.token].context.get('league_pvp', ()))))
                for owner in (self.a, self.b, *owners)}
            def inspect_relation():
                relations = self.a.c.player_combat.manager.relations
                source = self.a.c.player_combat.lease
                target_token = relations.registry.actors[self.b.role['actor_id']]
                target = relations.registry.peers[target_token].lease
                a, b = relations._pair(source, target, battlefield=True)
                return dict(source=relations._battle_side(source), target=relations._battle_side(target),
                            battlefield=relations._battlefield(source, target, a, b))
            try:
                relation = self.a.call(inspect_relation)
            except Exception as error:
                relation = (type(error).__name__, str(error))
            self.fail(f'雪衣第一阶段未推进到首个真人伤害提交: relation={relation!r}, replies={[int.from_bytes(p[4:8], "big") for p in replies]!r}, '
                      f'wave={summary!r}, transfers={jobs!r}, last_result={result!r}, '
                      f'seen_delta={seen_delta!r}, views={views!r}, events={events!r}')

        before_a = self.a.state()
        before_b = self.b.state()
        with patch.object(self.b.store, '_commit', side_effect=OSError('temporary receiver write failure')):
            self.poll_receiver(self.b)
        self.assertEqual(self.b.state()['file'], before_b['file'])
        self.assertEqual(self.b.state()['hp'], before_b['hp'])
        self.assertEqual(self.a.state()['powers'], before_a['powers'])

        self.now += .26
        for owner in (self.a, *owners):
            owner.call(owner.sample)
        with patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as writer:
            self.poll_receiver(self.b)
            self.assertEqual(writer.call_count, 1)

        for _ in range(16):
            for owner in owners:
                self.pump(owner)
            self.pump(self.a)
            if self.a.call(lambda: self.a.c.player_combat.xueyi_area) is None:
                break
        else:
            self.fail('雪衣第一阶段的真人接触未完成结算')

        actor_ids = {owner.role['actor_id'] for owner in owners}
        jobs = [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith(f'{xueyi.KEY}73:')]
        probes = [job for job in jobs if job.request.payload.get('pojun_probe') is True]
        applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None]
        self.assertEqual({job.request.target.actor for job in probes}, actor_ids)
        self.assertEqual({job.request.target.actor for job in applies},
                         actor_ids)
        self.assertEqual({job.request.target.actor for job in probes if job.ack.value['hit']},
                         actor_ids)
        self.assertTrue(all(job.request.payload['source']['facts']['player_target_count'] == 3
                            for job in applies))
        self.assertTrue(all(owner.state()['hp'][0] < before_targets[owner.role['actor_id']]['hp'][0]
                            for owner in targets))
        self.assertLess(self.b.state()['hp'][0], before_b['hp'][0])

        snapshots = {owner.role['actor_id']: owner.state() for owner in (self.a, *owners)}
        job_count = len(self.service.transfers.jobs)
        self.a.dispatch(raw)
        self.flush(3, extra=targets)
        self.assertEqual({owner.role['actor_id']: owner.state() for owner in (self.a, *owners)}, snapshots)
        self.assertEqual(len(self.service.transfers.jobs), job_count)

    def test_three_phases_count_only_actual_hits_and_keep_original_contact_rolls(self):
        import family_league as league
        import native_player_combat_xueyi_area as xueyi

        targets, wall = self.prepare_league()
        wall[0] = league.SEASONS['8'].starts + league.FIRST_START
        owners = (self.b, *targets)
        for owner in owners:
            def durable_target(owner=owner):
                profile = copy.deepcopy(owner.c.profile)
                profile['fight'][0] = profile['powers'][0] = 1000000
                if owner is targets[-1]:
                    profile['level'] = 1000
                packets = owner.c.sync_shenbing_profile(profile)
                draft = copy.deepcopy(owner.store.state)
                draft.powers[0] = (800000, 1000000)
                owner.store._commit(draft)
                owner.effect.powers[0] = draft.powers[0]
                return packets
            for packet in owner.call(durable_target):
                owner.send(packet)
        self.flush(3, extra=targets)
        self.a.call(lambda: self.a.c.world_mobs.rng.seed(2))
        flow = 74
        raw = fixture.skill_request(xueyi.ROOT, flow, self.b.e.actor,
                                    actor=self.a.e.actor, direction=0.)
        before_hp = {owner.e.actor: owner.state()['hp'][0] for owner in owners}
        self.a.dispatch(raw)
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
        for _ in range(60):
            fixture.PlayerCombatSessionTests.advance(self, .2, extra=targets)
            jobs = [job for job in self.service.transfers.jobs.values()
                    if job.request.key.startswith(f'{xueyi.KEY}{flow}:')]
            ordinals = {job.request.payload['source']['facts']['ordinal'] for job in jobs}
            if ordinals == {1, 2, 3} and self.a.call(
                    lambda: self.a.c.player_combat.xueyi_area is None):
                break
        else:
            self.fail(f'未满真人三段没有完成: ordinals={ordinals}, '
                      f'jobs={[(job.request.key, job.status) for job in jobs]}, '
                      f'events={self.a.events[-12:]}')

        mixed_phase = False
        damage = {owner.e.actor: 0 for owner in owners}
        for ordinal in (1, 2, 3):
            probes = [job for job in jobs if job.request.payload.get('pojun_probe') is True
                      and job.request.payload['source']['facts']['ordinal'] == ordinal]
            applies = [job for job in jobs if job.request.payload.get('pojun_apply') is not None
                       and job.request.payload['source']['facts']['ordinal'] == ordinal]
            self.assertEqual({job.request.target.actor for job in probes}, set(damage))
            self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in probes))
            actual = {job.request.target.actor for job in probes if job.ack.value['hit']}
            mixed_phase |= 0 < len(actual) < len(owners)
            self.assertEqual({job.request.target.actor for job in applies}, actual)
            for job in applies:
                self.assertTrue(job.status == 'settled' and job.target_committed and job.ack.accepted)
                facts = job.request.payload['source']['facts']
                self.assertEqual((facts['target_count'], facts['target_player_count'],
                                  facts['player_target_count']), (len(actual),) * 3)
                self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'],
                                       xueyi.multiplier(len(actual)))
                original = self.service.transfers.jobs[job.request.payload['pojun_apply']]
                self.assertEqual(job.request.payload['rng'], original.request.payload['rng'])
                self.assertTrue(original.contact_verified and original.ack.value['hit'])
                self.assertEqual(job.ack.value['after_rng'], original.ack.value['after_rng'])
                from native_xueyi_description_source import sources
                fields = job.ack.value['plan']['hits'][0]['original_fields']
                from native_dungeon_damage import _raw_node
                row = copy.deepcopy(self.a.e.rows[xueyi.ROOT])
                row['words'][24:29] = list(sources()[xueyi.LEAVES[ordinal - 1]])
                self.assertEqual(fields, _raw_node(row)['fields'])
                damage[job.request.target.actor] += job.ack.value['plan']['damage']
        self.assertTrue(mixed_phase, '固定原始RNG应产生同段部分命中，不能只验证全命中')
        self.assertEqual({owner.e.actor: before_hp[owner.e.actor] - owner.state()['hp'][0]
                          for owner in owners}, damage)
        snapshots = {owner.e.actor: owner.state() for owner in (self.a, *owners)}
        count = len(self.service.transfers.jobs)
        self.a.dispatch(raw)
        self.assertEqual({owner.e.actor: owner.state() for owner in (self.a, *owners)}, snapshots)
        self.assertEqual(len(self.service.transfers.jobs), count)


class XueyiWuquPlayerTests(unittest.TestCase):
    def setUp(self):
        XueyiPlayerCombatSessionTests.setUp(self, knack=61702)

    flush = XueyiPlayerCombatSessionTests.flush
    prepare_league = XueyiPlayerCombatSessionTests.prepare_league

    def test_wuqu_enhanced_single_player_suppression(self):
        import native_player_combat_xueyi_area as xueyi
        import family_league as league
        targets, wall = self.prepare_league()
        wall[0] = league.SEASONS['8'].starts + league.FIRST_START
        for owner in targets:
            owner.x += 2000
            owner.call(owner.sample)
        self.flush(3, extra=targets)
        def prepare_cast():
            # 从待强化状态测试玩家入口。满影获得此状态由副本命中测试覆盖。
            entry = self.a.e
            state = entry.fresh_state(entry.scope)
            from native_career_mechanic_state import NAMESPACE
            own = state.setdefault(NAMESPACE, {}).setdefault('11', dict(statuses={}, once=[], counters={}))
            own['statuses']['weiman_ready'] = dict(source=11141017, until=entry.clock()+15)
            entry.state = state
            self.a.c.world_mobs.rng.seed(1)
            self.a.c.fashion_youyu.publish_current()
        self.a.call(prepare_cast)
        raw = fixture.skill_request(xueyi.ROOT, 75, self.b.e.actor, actor=self.a.e.actor, direction=0.)
        self.a.dispatch(raw)
        self.assertTrue(self.a.e.last_result.get('accepted'), (self.a.e.last_result, self.a.events[-10:]))
        for _ in range(15):
            fixture.PlayerCombatSessionTests.advance(self, .1, extra=targets)
            effect = self.b.state()['entry']['status'].get('career_controls', {}).get(str(self.b.e.actor))
            if effect:
                break
        self.assertIsNotNone(effect, self.b.events[-5:])
        self.assertEqual((effect['source'], effect['control']), (xueyi.ROOT, 'suppression'))
        applies = [job for job in self.service.transfers.jobs.values()
                   if job.request.payload.get('pojun_apply') and job.ack and job.ack.accepted]
        self.assertTrue(applies)
        self.assertEqual(applies[0].ack.value['source_modifiers']['damage_factor'], 1.5)


class XueyiGuardPlayerTests(unittest.TestCase):
    flush = XueyiPlayerCombatSessionTests.flush
    prepare_league = XueyiPlayerCombatSessionTests.prepare_league

    def setUp(self):
        XueyiPlayerCombatSessionTests.setUp(self, knack=62103)

    def test_bianchi_qisha_allows_player_hit_during_paid_guard(self):
        import family_league as league
        others, wall = self.prepare_league()
        wall[0] = league.SEASONS['8'].starts + league.FIRST_START
        self.flush(3, extra=others)
        defender, attacker = self.a, self.b
        self.assertEqual(defender.e.profile['_knack_deco_groups'], [11241038])
        defender.dispatch(fixture.skill_request(11141032, 8860, 0, actor=defender.e.actor))
        self.assertTrue(defender.e.last_result.get('accepted'), defender.e.last_result)
        fixture.PlayerCombatSessionTests.advance(self, .4, extra=others)
        hp = defender.state()['hp'][0]
        until = defender.state()['entry']['career_semantics']['11']['statuses']['guard']['until']
        attacker.call(lambda: attacker.c.world_mobs.rng.seed(1))
        attacker.dispatch(fixture.skill_request(18108001, 8861, defender.e.actor, actor=attacker.e.actor))
        self.flush(4, extra=others)
        jobs = [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith('player:18108001:8861:')]
        self.assertEqual(len(jobs), 1, (attacker.e.last_result, attacker.events[-8:]))
        job = jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        plan = job.ack.value['plan']
        self.assertLess(plan['quoted_at'], until)
        self.assertGreater(plan['damage'], 0)
        self.assertTrue(any(hit['hit'] for hit in plan['hits']))
        self.assertFalse(any(hit['blocked'] for hit in plan['hits']))
        self.assertEqual(hp - defender.state()['hp'][0], plan['damage'])
        self.assertNotIn('guard_follow', defender.state()['entry']['career_semantics']['11']['statuses'])


if __name__ == '__main__':
    unittest.main()
