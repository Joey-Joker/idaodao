"""真人镇饕餮范围命中按原选区和实际玩家命中结算。"""
import copy
import math
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class ConglongTaotiePlayerTests(unittest.TestCase):
    def record_hp_commits(self, store, changes):
        commit=store._commit
        def record(state):
            before=store.state.powers[0][0]
            result=commit(state)
            after=store.state.powers[0][0]
            if before!=after:changes.append((before,after))
            return result
        return patch.object(store,'_commit',side_effect=record)

    def pojun_combat(self, player_count=2, *, target_career=0, knack=60704):
        from knack_state import catalog
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack

        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(10, target_career))
        group = {60502: 11111012, 60503: 11111011, 60504: 11111010,
                 60704: 11111034, 61104: 11111025}[knack]
        self.assertEqual(catalog().row(knack)['iSkillDecoID'], group)
        select_knack(x, knack, group, owner=x.a)
        if knack == 60704:
            self.assertTrue(x.a.call(lambda: {11111034, 11111047} <= set(x.a.e.profile['deco_ids'])))
        roles = [dict(x.b.role, actor_id=x.b.e.actor + index, name=f'饕餮回芒敌对玩家{index}')
                 for index in range(1, player_count)]
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, *roles])
        extra = []
        for index, role in enumerate(roles, 2):
            peer = fixture.ConnectionOwner(x, role, 10000 + index * 100)
            self.addCleanup(peer.close)
            extra.append(peer)
        extra = tuple(extra)
        wall, guilds = x.declare_public_war()
        for index, peer in enumerate(extra, 2):
            peer.call(lambda peer=peer: setattr(peer.store, 'wall_clock', lambda: wall[0]))
            peer.call(lambda peer=peer: peer.c.social.join_alliance(peer.e.actor, 5))
            token = str(index) * 64
            x.b.call(lambda peer=peer, token=token: x.b.c.social.invite_to_family(peer.e.actor, token))
            peer.call(lambda peer=peer, token=token: peer.c.social.answer_family_invitation(
                x.b.e.actor, guilds[1], True, token))
        x.flush(3, extra=extra)

        def ready():
            x.a.effect.powers[9] = (0, 100)
            # LOCAL必中夹具：fight37按千分比读取，1000仍只有约九成命中。
            x.a.e.profile['fight'][37] = 100000
            x.a.c.player_combat.host.rng.seed(0)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        return x, extra

    def pulao_hit(self, player_count, *, with_npc=False, instant=False, lethal=False):
        root, flow = 11121001, 61141
        x, extra = self.pojun_combat(player_count, knack=61104)
        peers = (x.b, *extra)
        if lethal:
            def low_hp():
                draft=copy.deepcopy(x.b.store.state)
                draft.powers[0]=(1,draft.powers[0][1])
                x.b.store._commit(draft)
                x.b.c.fashion_youyu.publish_current()
            x.b.call(low_hp)
        before = [p.state()['hp'][0] for p in peers]
        target=x.b.e.actor
        if with_npc:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            area=WujiAreaTests();area.x=x
            target=next(iter(area.spawn(((x.a.x+200,3000),),hp=50000).values()))
            npc_hp=x.a.state()['mobs']['mobs'][target]['hp'][0]
        if instant:
            x.a.call(lambda: x.a.effect.powers.update({9:(40,100)}))
        raw = request(root, flow, target, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        paid = x.a.state()
        self.assertIn(root, paid['cooldowns'], x.a.events[-8:])
        for _ in range(40):
            if x.a.call(lambda: x.a.c.player_combat.zhenwu_area is not None):break
            x.advance(.1, extra=extra)
        self.assertIsNotNone(x.a.call(lambda: x.a.c.player_combat.zhenwu_area))
        at_impact=x.a.state()['powers'][9][0]
        x.flush(30, extra=extra)
        after = x.a.state()
        self.assertTrue(all(p.state()['hp'][0] < hp for p, hp in zip(peers, before)), x.a.events[-8:])
        if lethal:self.assertEqual(x.b.state()['hp'][0],0)
        if with_npc:self.assertLess(after['mobs']['mobs'][target]['hp'][0],npc_hp)
        jobs=[j for j in x.service.transfers.jobs.values() if j.request.key.startswith('conglong-pulao:')
              and not j.request.key.endswith(':contact')]
        self.assertEqual({j.request.target.actor for j in jobs},{p.e.actor for p in peers})
        factor=1+.1*(player_count+int(with_npc)-1)
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'],
                                   factor*(1.5 if instant else 1))
        reward = player_count >= 2
        self.assertEqual(after['cooldowns'][root], paid['cooldowns'][root] - (20 if reward else 0))
        self.assertEqual(after['powers'][9][0]-at_impact,50 if reward else 0)
        self.assert_pojun_replay(x, extra, raw)

    def test_pulao_two_enemy_players_restore50_and_reduce20_once(self):
        self.pulao_hit(2)

    def test_pulao_killing_selected_player_keeps_original_area(self):
        self.pulao_hit(2,lethal=True)

    def test_pulao_single_enemy_player_gets_no_reward(self):
        self.pulao_hit(1, with_npc=True)

    def test_pulao_instant_npc_aim_and_two_players(self):
        self.pulao_hit(2, with_npc=True, instant=True)

    def test_pulao_second_player_commit_expires_without_reward(self):
        root,flow=11121001,61142
        x,extra=self.pojun_combat(2,knack=61104)
        rival,=extra
        hp=rival.state()['hp']
        x.a.dispatch(request(root,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        paid=x.a.state()['cooldowns'][root]
        with patch.object(rival.store,'_commit',side_effect=OSError('second recipient unavailable')):
            for _ in range(40):
                x.advance(.1,extra=extra)
                x.flush(4,extra=extra)
                jobs=[j for j in x.service.transfers.jobs.values() if j.request.key.startswith('conglong-pulao:')
                      and j.request.payload.get('pojun_apply')]
                if len(jobs)==2 and jobs[0].target_committed:break
            self.assertEqual(len(jobs),2)
            self.assertTrue(jobs[0].target_committed and jobs[0].ack.value['hit'])
            self.assertFalse(jobs[1].target_committed)
            x.advance(max(0,jobs[1].request.deadline-x.now)+.1,extra=extra)
            x.flush(12,extra=extra)
        self.assertFalse(jobs[1].ack.accepted)
        self.assertEqual(rival.state()['hp'],hp)
        after=x.a.state()
        self.assertEqual(after['cooldowns'][root],paid)
        self.assertLess(after['powers'][9][0],50)

    def publish_pojun_immunity(self, x, peers):
        for peer in peers:
            def publish(peer=peer):
                entry = peer.e
                self.assertEqual(entry.profile['id'], 10)
                entry.profile['_description_semantics_enabled'] = True
                scope = (entry.actor, peer.c.npcs.map_id, peer.c.npcs.scene, 0)
                state = entry.fresh_state(scope)
                # LOCAL延长既有退避免伤状态，覆盖来源零龙芒的1600ms前摇。
                state.setdefault('career_semantics', {})['10'] = dict(
                    scope=list(scope), once=[], counters={},
                    statuses={'retreat_immunity': dict(until=x.now + 8)},
                )
                entry.scope = scope
                entry.state = state
                peer.c.fashion_youyu.publish_current()
            peer.call(publish)

    def begin_pojun(self, x, extra, flow):
        raw = request(11124001, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertEqual((result.get('accepted'), result.get('flow')), (True, flow),
                         (result, x.a.events[-12:]))
        for _ in range(30):
            wave = x.a.call(lambda: x.a.c.player_combat.taotie_area)
            if wave is not None:
                self.assertEqual(wave.phase['flow'], flow)
                return raw
            x.now += .1
            for peer in (x.a, x.b, *extra):
                peer.call(peer.sample)
                peer.call(peer.c.fashion_youyu.publish_current)
            x.a.pump()
        self.fail(('镇饕餮未签发真人范围阶段', flow, x.a.events[-15:]))

    def finish_pojun(self, x, extra, flow, *, zero_damage_actors=()):
        import native_player_combat_phase as phases
        finish = phases.finish_source
        gains = []

        def record_gain(source, plan, **kwargs):
            result = finish(source, plan, **kwargs)
            if source.facts['root'] == 11124001 and source.facts['flow'] == flow:
                actors = kwargs['player_hit_actors']
                self.assertEqual(len(actors), len(set(actors)))
                before = source.facts['powers'][9]
                gains.append((actors, result.changes.get(9, before)[0] - before[0]))
            return result

        # 阶段已签发后保持同一时钟，区分每段回芒与自然每秒回复。
        with patch.object(phases, 'finish_source', side_effect=record_gain):
            for _ in range(40):
                x.flush(extra=extra)
                if x.a.call(lambda: x.a.c.world_mobs.casts[(11124001, flow)]['hit']):
                    break
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts[(11124001, flow)]['hit']),
                        (flow, x.a.events[-15:]))
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.taotie_area))
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'taotie-player:{flow}:')]
        probes = [job for job in jobs if job.request.key.endswith(':contact')]
        applied = [job for job in jobs if not job.request.key.endswith(':contact')]
        actors = {peer.e.actor for peer in (x.b, *extra)}
        self.assertEqual(len(probes), len(actors))
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in probes),
                        [(job.request.target.actor, job.status) for job in probes])
        self.assertEqual({job.request.target.actor: job.ack.value['hit'] for job in probes},
                         dict.fromkeys(actors, True))
        self.assertEqual(len(applied), len(actors), (flow, x.a.events[-15:]))
        self.assertEqual({job.request.target.actor for job in applied}, actors)
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted for job in jobs))
        self.assertTrue(all(job.target_committed and job.ack.value['plan']['hits'][0]['hit'] is True
                            for job in applied))
        for job in applied:
            plan = job.ack.value['plan']
            if job.request.target.actor in zero_damage_actors:
                self.assertGreater(plan['incoming_damage'], 0, plan)
                self.assertEqual(plan['damage'], 0, plan)
                self.assertEqual(plan['new_hp'], plan['expected_hp'], plan)
            else:
                self.assertGreater(plan['damage'], 0, plan)
        self.assertTrue(all(job.request.payload['source']['facts']['player_target_count'] == len(actors)
                            for job in applied))
        return applied, gains

    def wait_pojun_apply(self, x, extra, flow, settled_count):
        service = x.a.c.player_combat
        for _ in range(40):
            x.a.pump()
            token = x.a.call(lambda: service.tx.active)
            if token is not None:
                job = x.service.transfers.jobs[token]
                wave = x.a.call(lambda: service.taotie_area)
                if (job.request.key.startswith(f'taotie-player:{flow}:')
                        and not job.request.key.endswith(':contact')
                        and len(wave.hits) == settled_count):
                    self.assertEqual(job.status, 'pending')
                    return job
            for peer in (x.b, *extra):
                peer.pump()
        self.fail(('镇饕餮未到指定伤害回执', flow, settled_count, x.a.events[-15:]))

    def assert_pojun_replay(self, x, extra, raw):
        source = x.a.state()
        targets = {peer.e.actor: (peer.state()['hp'], peer.state()['file']) for peer in (x.b, *extra)}
        service = x.a.c.player_combat
        history = dict(service.tx.history)
        with patch.object(service.tx, 'prepare_source', wraps=service.tx.prepare_source) as prepare:
            for _ in range(2):
                x.a.dispatch(raw)
                x.flush(3, extra=extra)
            self.assertEqual(prepare.call_count, 0)
        self.assertEqual(service.tx.history, history)
        self.assertEqual((x.a.state()['powers'], x.a.state()['entry']),
                         (source['powers'], source['entry']))
        self.assertEqual({peer.e.actor: (peer.state()['hp'], peer.state()['file']) for peer in (x.b, *extra)},
                         targets)

    def test_pojun_each_stage_restores25_once_for_three_actual_players(self):
        x, extra = self.pojun_combat(player_count=3)
        target_entries = {peer.e.actor: peer.e for peer in (x.b, *extra)}
        first_raw = self.begin_pojun(x, extra, 1931)
        first_before = x.a.state()['powers'][9][0]
        first_jobs, gains = self.finish_pojun(x, extra, 1931)
        first_actors = tuple(job.request.target.actor for job in first_jobs)
        self.assertEqual(gains, [(first_actors[:1], 0), (first_actors[:2], 25), (first_actors, 0)])
        self.assertTrue(all(job.request.payload['source']['facts']['conglong_second_cast'] is False
                            for job in first_jobs))
        self.assertGreaterEqual(x.a.state()['powers'][9][0], first_before + 25)
        armor = copy.deepcopy(x.a.state()['entry']['career_semantics']['10']['statuses']['taotie_armor'])
        self.assertGreater(armor['until'], x.now)
        self.assert_pojun_replay(x, extra, first_raw)

        x.advance(.1, extra=extra)
        for peer in (x.b, *extra):
            self.assertGreater(peer.state()['hp'][0], 0, peer.e.actor)
            self.assertIs(peer.call(lambda peer=peer: peer.c.active[0].entry_skills),
                          target_entries[peer.e.actor])
        self.assertTrue(all(not job.ack.value['plan']['killed'] for job in first_jobs),
                        [(job.request.target.actor, job.ack.value['plan']['new_hp']) for job in first_jobs])
        second_before = x.a.state()['powers'][9][0]
        second_raw = self.begin_pojun(x, extra, 1932)
        self.assertLess(second_before, 30)
        second_jobs, gains = self.finish_pojun(x, extra, 1932)
        second_actors = tuple(job.request.target.actor for job in second_jobs)
        self.assertEqual({job.request.target.actor: job.request.target.entry_id for job in second_jobs},
                         {actor: id(entry) for actor, entry in target_entries.items()})
        self.assertEqual(gains, [(second_actors[:1], 0), (second_actors[:2], 25), (second_actors, 0)])
        self.assertGreaterEqual(x.a.state()['powers'][9][0], second_before + 25)
        self.assertTrue(all(job.request.payload['source']['facts']['conglong_second_cast'] is True
                            for job in second_jobs))
        self.assertTrue(all('instant_damage_applied' not in job.request.payload['source']['facts']
                            for job in second_jobs))
        self.assertEqual(x.a.state()['entry']['career_semantics']['10']['statuses']['taotie_armor'], armor)
        self.assert_pojun_replay(x, extra, second_raw)

    def test_pojun_same_single_player_in_both_stages_never_counts_as_multiple_players(self):
        x, extra = self.pojun_combat(player_count=1)
        for flow in (1933, 1934):
            raw = self.begin_pojun(x, extra, flow)
            before = x.a.state()['powers'][9][0]
            jobs, gains = self.finish_pojun(x, extra, flow)
            self.assertEqual(gains, [((x.b.e.actor,), 0)])
            self.assertEqual(x.a.state()['powers'][9][0], before)
            self.assertEqual(jobs[0].request.payload['source']['facts']['conglong_second_cast'], flow == 1934)
            self.assertNotIn('taotie_armor', x.a.state()['entry']['career_semantics']['10']['statuses'])
            self.assert_pojun_replay(x, extra, raw)

    def test_pojun_receiver_store_failure_retries_second_hit_and_restores25_once(self):
        x, extra = self.pojun_combat()
        raw = self.begin_pojun(x, extra, 1935)
        job = self.wait_pojun_apply(x, extra, 1935, settled_count=1)
        peer = next(peer for peer in (x.b, *extra) if peer.e.actor == job.request.target.actor)
        source, target = x.a.state(), peer.state()
        self.assertNotIn('taotie_armor', source['entry']['career_semantics']['10']['statuses'])
        with patch.object(peer.store, '_commit', side_effect=OSError('饕餮受方第二命中写入失败')) as save:
            peer.pump()
            save.assert_called_once()
        self.assertEqual(job.status, 'pending')
        self.assertFalse(job.target_committed)
        self.assertIsNone(job.ack)
        self.assertEqual(peer.state()['hp'], target['hp'])
        self.assertEqual(peer.state()['file'], target['file'])
        self.assertEqual(x.a.state(), source)

        # 只推进重试时钟；成功提交和来源结算留在下面的监视窗口内。
        x.now += .26
        for owner in (x.a, x.b, *extra):
            owner.call(owner.sample)
        hp_commits=[]
        with self.record_hp_commits(peer.store,hp_commits):
            jobs, gains = self.finish_pojun(x, extra, 1935)
        self.assertEqual(hp_commits,[(target['hp'][0],peer.state()['hp'][0])])
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(peer.state()['hp'][0], target['hp'][0] - job.ack.value['plan']['damage'])
        actors = tuple(item.request.target.actor for item in jobs)
        self.assertEqual(gains, [(actors, 25)])
        self.assertGreaterEqual(x.a.state()['powers'][9][0], source['powers'][9][0] + 25)
        self.assertIn('taotie_armor', x.a.state()['entry']['career_semantics']['10']['statuses'])
        self.assert_pojun_replay(x, extra, raw)

    def test_pojun_source_prepare_failure_retains_ack_and_restores25_once(self):
        x, extra = self.pojun_combat()
        raw = self.begin_pojun(x, extra, 1936)
        job = self.wait_pojun_apply(x, extra, 1936, settled_count=1)
        peer = next(peer for peer in (x.b, *extra) if peer.e.actor == job.request.target.actor)
        hp_before = peer.state()['hp'][0]
        for packet in peer.call(peer.c.player_combat.poll):
            peer.send(packet)
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(job.status, 'acknowledged')
        self.assertEqual(peer.state()['hp'][0], hp_before - job.ack.value['plan']['damage'])
        self.assertEqual(job.request.payload['source']['facts']['player_target_count'], 2)
        source, target = x.a.state(), peer.state()
        service = x.a.c.player_combat
        wave = x.a.call(lambda: service.taotie_area)
        ack = copy.deepcopy(job.ack)
        with patch.object(service.tx, 'prepare_source', side_effect=OSError('饕餮来源准备暂不可用')):
            for _ in range(2):
                with self.assertRaisesRegex(OSError, '饕餮来源准备暂不可用'):
                    x.a.call(service.tx.poll)
                self.assertEqual(job.status, 'acknowledged')
                self.assertEqual(job.ack, ack)
                self.assertEqual(x.a.state(), source)
                self.assertEqual(peer.state(), target)
                self.assertIs(x.a.call(lambda: service.taotie_area), wave)
                self.assertEqual(x.a.call(lambda: service.tx.active), job.request.token)
        jobs, gains = self.finish_pojun(x, extra, 1936)
        self.assertIn(job, jobs)
        actors = tuple(item.request.target.actor for item in jobs)
        self.assertEqual(gains, [(actors, 25)])
        self.assertGreaterEqual(x.a.state()['powers'][9][0], source['powers'][9][0] + 25)
        self.assertEqual(peer.state()['hp'], target['hp'])
        self.assertEqual(peer.state()['file'], target['file'])
        self.assertIn('taotie_armor', x.a.state()['entry']['career_semantics']['10']['statuses'])
        self.assert_pojun_replay(x, extra, raw)

    def test_pojun_two_zero_damage_player_hits_restore25_once(self):
        x, extra = self.pojun_combat(target_career=10)
        targets = (x.b, *extra)
        self.publish_pojun_immunity(x, targets)
        hp_before = {peer.e.actor: peer.state()['hp'] for peer in targets}
        raw = self.begin_pojun(x, extra, 1937)
        power_before = x.a.state()['powers'][9][0]
        self.assertLessEqual(power_before, 75)
        jobs, gains = self.finish_pojun(x, extra, 1937, zero_damage_actors=tuple(hp_before))
        actors = tuple(job.request.target.actor for job in jobs)
        self.assertEqual(len(actors), 2)
        self.assertEqual(gains, [(actors[:1], 0), (actors, 25)])
        self.assertEqual(x.a.state()['powers'][9][0], power_before + 25)
        self.assertEqual({peer.e.actor: peer.state()['hp'] for peer in targets}, hp_before)
        self.assertTrue(all(not job.ack.value['plan']['killed']
                            and not job.ack.value['plan']['duel_defeat'] for job in jobs))
        armor = x.a.state()['entry']['career_semantics']['10']['statuses']['taotie_armor']
        self.assertGreater(armor['until'], x.now)
        self.assert_pojun_replay(x, extra, raw)

    def test_pojun_second_zero_damage_hit_restores25_at_its_ack(self):
        x, extra = self.pojun_combat(target_career=10)
        immune, = extra
        self.publish_pojun_immunity(x, (immune,))
        hp_before = {peer.e.actor: peer.state()['hp'] for peer in (x.b, immune)}
        raw = self.begin_pojun(x, extra, 1938)
        power_before = x.a.state()['powers'][9][0]
        second = self.wait_pojun_apply(x, extra, 1938, settled_count=1)
        self.assertEqual(second.request.target.actor, immune.e.actor)
        self.assertEqual(second.status, 'pending')
        self.assertIsNone(second.ack)
        self.assertEqual(x.a.call(lambda: x.a.c.player_combat.taotie_area.hits), (x.b.e.actor,))
        self.assertLess(x.b.state()['hp'][0], hp_before[x.b.e.actor][0])
        self.assertEqual(immune.state()['hp'], hp_before[immune.e.actor])
        self.assertEqual(x.a.state()['powers'][9][0], power_before)
        self.assertNotIn('taotie_armor', x.a.state()['entry']['career_semantics']['10']['statuses'])
        self.assertLessEqual(power_before, 75)

        jobs, gains = self.finish_pojun(x, extra, 1938, zero_damage_actors=(immune.e.actor,))
        actors = tuple(job.request.target.actor for job in jobs)
        self.assertEqual(actors, (x.b.e.actor, immune.e.actor))
        self.assertIs(jobs[1], second)
        self.assertEqual(gains, [(actors, 25)])
        self.assertEqual(x.a.state()['powers'][9][0], power_before + 25)
        self.assertEqual(immune.state()['hp'], hp_before[immune.e.actor])
        self.assertEqual(x.b.state()['hp'][0], hp_before[x.b.e.actor][0] - jobs[0].ack.value['plan']['damage'])
        armor = x.a.state()['entry']['career_semantics']['10']['statuses']['taotie_armor']
        self.assertGreater(armor['until'], x.now)
        self.assert_pojun_replay(x, extra, raw)

    def test_pojun_one_actual_miss_does_not_count_as_second_player_or_grant_armor(self):
        from knack_state import catalog
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x=fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=130,target_role_level=200,careers=(10,0))
        group=11111034
        knack=next(option['iKnackID']for row in catalog().slots(10)
                   for option in catalog().options(10,row['iKnackPointPos'])
                   if option['iSkillDecoID']==group)
        select_knack(x,knack,group,owner=x.a)
        role=dict(x.b.role,actor_id=x.b.e.actor+1,name='饕餮实际命中人数')
        fixture.save_roles(x.f.root/'offline_roles.json',[x.a.role,x.b.role,role])
        second=fixture.ConnectionOwner(x,role,10200)
        self.addCleanup(second.close)
        wall,guilds=x.declare_public_war()
        second.call(lambda:setattr(second.store,'wall_clock',lambda:wall[0]))
        second.call(lambda:second.c.social.join_alliance(second.e.actor,5))
        x.b.call(lambda:x.b.c.social.invite_to_family(second.e.actor,'b'*64))
        second.call(lambda:second.c.social.answer_family_invitation(x.b.e.actor,guilds[1],True,'c'*64))
        x.flush(3,extra=(second,))
        before={peer.e.actor:peer.state()['hp']for peer in(x.b,second)}
        def ready():
            x.a.effect.powers[9]=(60,100)
            x.a.c.player_combat.host.rng.seed(15)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        raw=request(11124001,1922,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-10:])
        import native_player_combat_damage as damage
        import native_player_combat_phase as phases
        rolls=[];quote=damage.quote_attack
        gains=[];finish=phases.finish_source
        def capture(*args,**kwargs):
            plan=quote(*args,**kwargs)
            rolls.extend((row['hit_chance'],row['rolls'],row['hit'])for row in plan['hits'])
            return plan
        def capture_gain(source,plan,**kwargs):
            result=finish(source,plan,**kwargs)
            before=source.facts['powers'][9]
            gains.append((kwargs['player_hit_actors'],result.changes.get(9,before)[0]-before[0]))
            return result
        with patch.object(damage,'quote_attack',side_effect=capture), \
             patch.object(phases,'finish_source',side_effect=capture_gain):
            for _ in range(20):
                x.advance(.2,extra=(second,))
                if x.a.call(lambda:x.a.c.world_mobs.casts[(11124001,1922)]['hit']):break
        jobs=[job for job in x.a.c.player_combat.manager.transfers.jobs.values()
              if job.request.key.startswith('taotie-player:1922:')]
        probes=[job for job in jobs if job.request.key.endswith(':contact')]
        applied=[job for job in jobs if not job.request.key.endswith(':contact')]
        self.assertEqual(len(probes),2)
        self.assertTrue(all(job.status=='settled'and job.ack.accepted for job in probes))
        hits={job.request.target.actor:job.ack.value['hit']for job in probes}
        self.assertEqual(sorted(hits.values()),[False,True],rolls)
        self.assertEqual(len(applied),1)
        job=applied[0]
        self.assertTrue(job.status=='settled'and job.ack.accepted)
        self.assertTrue(hits[job.request.target.actor])
        self.assertEqual(job.request.payload['source']['facts']['player_target_count'],1)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.)
        self.assertEqual(gains,[((job.request.target.actor,),0)])
        self.assertNotIn('taotie_armor',x.a.call(lambda:x.a.e.state['career_semantics']['10']['statuses']))
        for peer in(x.b,second):
            if hits[peer.e.actor]:self.assertLess(peer.state()['hp'][0],before[peer.e.actor][0])
            else:self.assertEqual(peer.state()['hp'],before[peer.e.actor])
        self.assert_pojun_replay(x,(second,),raw)

    def test_paid_feihong_blocks_real_authorization_and_failed_exit_keeps_protection(self):
        from native_player_combat_relation import Rejected
        from native_player_combat_incoming import preflight_snapshot,attack_facts
        x=fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200,careers=(0,10));x.duel()
        raw=request(11128001,1916,0,actor=x.b.e.actor,direction=0.)
        x.b.dispatch(raw)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-10:])
        x.flush(2)
        statuses=x.b.call(lambda:x.b.e.state['career_semantics']['10']['statuses'])
        self.assertIn('wuchen',statuses)
        snapshot=x.b.call(lambda:x.b.c.player_combat.manager.relations._snapshot(x.b.c.team.lease))
        eligibility=preflight_snapshot(snapshot,x.now,attack_facts(fixture.ROOT))
        self.assertIn('conglong_wuchen_untargetable_to_others',eligibility['blocked'])
        before=x.a.state()
        x.cast(flow=1917);x.flush(2)
        self.assertEqual(x.a.state()['powers'],before['powers'])
        self.assertEqual(x.a.state()['file'],before['file'])
        with self.assertRaisesRegex(Rejected,'飞鸿无尘'):
            x.a.call(lambda:x.a.c.player_combat.manager.relations.authorize(
                x.a.c.team.lease,x.b.e.actor,root=fixture.ROOT,flow=1918))
        exit_raw=request(11131001,1919,0,actor=x.b.e.actor,direction=0.)
        x.b.dispatch(exit_raw)
        self.assertIn('公共调息',x.b.call(lambda:x.b.e.last_result['reason']))
        x.advance(.2)  # 飞鸿原公共调息结束，下一次输入才能进入保存。
        with patch.object(x.b.store,'_commit',side_effect=OSError('Wuchen exit Store failure')) as save:
            x.b.dispatch(exit_raw)
        save.assert_called_once()
        self.assertFalse(x.b.call(lambda:x.b.e.last_result['accepted']))
        self.assertIn('wuchen',x.b.call(lambda:x.b.e.state['career_semantics']['10']['statuses']))
        x.flush(2)
        with self.assertRaisesRegex(Rejected,'飞鸿无尘'):
            x.a.call(lambda:x.a.c.player_combat.manager.relations.authorize(
                x.a.c.team.lease,x.b.e.actor,root=fixture.ROOT,flow=1920))
        x.b.dispatch(exit_raw)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-10:])
        x.flush(2)
        self.assertNotIn('wuchen',x.b.call(lambda:x.b.e.state['career_semantics']['10']['statuses']))
        def authorize_after_exit():
            relations=x.a.c.player_combat.manager.relations
            grant=relations.authorize(x.a.c.team.lease,x.b.e.actor,root=fixture.ROOT,flow=1921)
            relations.grants.pop(grant.token)
        x.a.call(authorize_after_exit)

    def test_wuchen_rejects_new_real_player_attack_relation(self):
        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(0, 10))
        x.duel()

        def publish_wuchen():
            entry = x.b.e
            entry.profile['_description_semantics_enabled'] = True
            scope = (entry.actor, x.b.c.npcs.map_id, x.b.c.npcs.scene, 0)
            state = entry.fresh_state(scope)
            state.setdefault('career_semantics', {})['10'] = dict(
                scope=list(scope), once=[], counters={},
                statuses={'wuchen': dict(until=x.now + 8, origin=11128001,
                                         next_tick=x.now + 1, fast=True)},
            )
            entry.scope = scope
            entry.state = state
            x.b.c.fashion_youyu.publish_current()

        x.b.call(publish_wuchen)
        from native_player_combat_relation import Rejected
        with self.assertRaisesRegex(Rejected, '飞鸿无尘'):
            x.a.call(lambda: x.a.c.player_combat.manager.relations.authorize(
                x.a.c.team.lease, x.b.e.actor, root=fixture.ROOT, flow=1915,
            ))

    def test_front_area_hits_only_players_in_range_and_uses_actual_hit_count(self):
        x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(10, 0))

        from knack_state import catalog
        group = 11111034
        knack = next(option['iKnackID'] for row in catalog().slots(10)
                     for option in catalog().options(10, row['iKnackPointPos'])
                     if option['iSkillDecoID'] == group)
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        select_knack(x, knack, group, owner=x.a)

        def enable():
            x.a.e.profile['_description_semantics_enabled'] = True
            x.a.e.profile['fight'][37] = 100000
            x.a.effect.powers[9] = (100, 100)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(enable)

        second_role = dict(x.b.role, actor_id=x.b.e.actor + 1, name='范围内敌对玩家')
        fixture.save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, second_role])
        second = fixture.ConnectionOwner(x, second_role, 10200)
        self.addCleanup(second.close)
        wall, guilds = x.declare_public_war()
        second.call(lambda: setattr(second.store, 'wall_clock', lambda: wall[0]))
        second.call(lambda: second.c.social.join_alliance(second.e.actor, 5))
        x.b.call(lambda: x.b.c.social.invite_to_family(second.e.actor, 'b' * 64))
        second.call(lambda: second.c.social.answer_family_invitation(
            x.b.e.actor, guilds[1], True, 'c' * 64))
        x.flush(3, extra=(second,))

        targets = (x.b, second)
        hp_before = {peer.e.actor: peer.state()['hp'][0] for peer in targets}
        flow = 1912
        raw = self.begin_pojun(x, (second,), flow)
        failed_job = self.wait_pojun_apply(x, (second,), flow, settled_count=1)
        self.assertEqual(failed_job.request.target.actor, second.e.actor)
        failed_before = second.state()
        with patch.object(second.store, '_commit', side_effect=OSError('temporary Conglong Pojun write failure')) as save:
            second.pump()
            save.assert_called_once()
        self.assertEqual(failed_job.status, 'pending')
        self.assertFalse(failed_job.target_committed)
        self.assertIsNone(failed_job.ack)
        self.assertEqual(second.state()['hp'], failed_before['hp'])
        self.assertEqual(second.state()['file'], failed_before['file'])
        self.assertNotIn('taotie_armor', x.a.e.state['career_semantics']['10']['statuses'])
        x.now += .26
        for peer in (x.a, *targets):
            peer.call(peer.sample)
        hp_commits=[]
        with self.record_hp_commits(second.store,hp_commits):
            apply_jobs, _ = self.finish_pojun(x, (second,), flow)
        self.assertEqual(hp_commits,[(failed_before['hp'][0],second.state()['hp'][0])])
        self.assertTrue(failed_job.target_committed and failed_job.ack.accepted)

        self.assertLess(x.b.state()['hp'][0], hp_before[x.b.e.actor])
        self.assertLess(second.state()['hp'][0], hp_before[second.e.actor])
        self.assertTrue(all(peer.state()['hp'][0] > 0 for peer in targets),
                        [(job.request.target.actor, job.ack.value['plan']['new_hp']) for job in apply_jobs])
        service = x.a.c.player_combat
        self.assertEqual({job.request.target.actor for job in apply_jobs},
                         {x.b.e.actor, second.e.actor})
        self.assertTrue(all(job.status == 'settled' and job.target_committed and job.ack.accepted
                            and job.ack.value['plan']['hits'][0]['hit'] is True
                            for job in apply_jobs))
        self.assertTrue(all(job.request.payload['source']['facts']['target_count'] == 2
                            and job.request.payload['source']['facts']['target_player_count'] == 2
                            and job.request.payload['source']['facts']['player_target_count'] == 2
                            for job in apply_jobs))
        self.assertTrue(all(abs(job.ack.value['source_modifiers']['damage_factor'] - 1.1) < 1e-6
                            for job in apply_jobs),
                        [job.ack.value['source_modifiers']['damage_factor'] for job in apply_jobs])
        statuses = x.a.e.state['career_semantics']['10']['statuses']
        self.assertIn('taotie_armor', statuses)
        self.assertGreater(statuses['taotie_armor']['until'], x.now)
        self.assertLessEqual(statuses['taotie_armor']['until'], x.now + 2.)

        from native_player_combat_skills import DAOSHENG
        x.a.call(lambda: x.a.effect.powers.update({
            3: (1, x.a.effect.powers[3][1])
        }))
        daosheng_flow = flow + 2
        daosheng = request(DAOSHENG, daosheng_flow, x.a.e.actor,
                           actor=x.b.e.actor, direction=math.pi)
        x.b.dispatch(daosheng)
        daosheng_result = x.b.call(lambda: dict(x.b.e.last_result))
        self.assertTrue(daosheng_result.get('accepted'),
                        (daosheng_result, x.b.events[-10:]))

        def answer_ground(owner):
            def answer():
                bridge = getattr(owner.e, '_career_motion_bridge', None)
                if bridge is None:
                    return
                for job in list(bridge.service.jobs.values()):
                    self.assertTrue(owner.terrain.receive(dict(
                        kind='npc_height_result', request_id=job.ticket,
                        scene=job.authority.scope[2], actor=str(job.authority.scope[0]),
                        map_id=job.authority.scope[1],
                        points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                                for point in job.points],
                    )))
            owner.call(answer)

        for _ in range(20):
            answer_ground(x.b)
            x.flush(2, extra=(second,))
            daosheng_jobs = [job for job in x.b.c.player_combat.manager.transfers.jobs.values()
                             if job.request.payload['source']['facts']['root'] == DAOSHENG
                             and job.request.payload['source']['facts']['flow'] == daosheng_flow]
            if daosheng_jobs and daosheng_jobs[-1].status == 'settled':
                break
            x.advance(.1, extra=(second,))
        self.assertEqual(len(daosheng_jobs), 1,
                         ([(job.status, job.ack) for job in daosheng_jobs],
                          x.b.events[-10:], x.a.events[-10:]))
        daosheng_job, = daosheng_jobs
        self.assertTrue(daosheng_job.ack.accepted, daosheng_job.ack)
        daosheng_plan = daosheng_job.ack.value['plan']
        self.assertTrue(daosheng_plan['hits'][0]['hit'], daosheng_plan)
        self.assertTrue(daosheng_plan['target_dingli_broken'], daosheng_plan)
        self.assertGreater(daosheng_plan['damage'], 0, daosheng_plan)
        self.assertTrue(daosheng_job.ack.value['target_facts']['target_control_immune'],
                        daosheng_job.ack.value['target_facts'])
        self.assertNotIn('suppression', x.a.state()['entry'].get('status', {})
                         .get('player_control_layers', {}))

        first_damage = {job.request.target.actor: job.ack.value['plan']['damage'] for job in apply_jobs}
        self.assertEqual({peer.e.actor: hp_before[peer.e.actor] - peer.state()['hp'][0]
                          for peer in targets}, first_damage)
        x.a.dispatch(raw)
        x.flush(2, extra=(second,))
        self.assertEqual({peer.e.actor: hp_before[peer.e.actor] - peer.state()['hp'][0]
                          for peer in targets}, first_damage)

        energy_after_first = x.a.state()['powers'][9][0]
        second_flow = flow + 1
        raw = request(11124001, second_flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        cast_result = x.a.call(lambda: dict(x.a.e.last_result))
        self.assertEqual((cast_result.get('accepted'), cast_result.get('spell'), cast_result.get('flow')),
                         (True, 11124001, second_flow), (cast_result, x.a.events[-10:]))
        self.assertEqual(x.a.state()['powers'][9][0], energy_after_first)
        for _ in range(20):
            x.advance(.2, extra=(second,))
        self.assertIsNone(x.a.call(lambda: x.a.c.player_combat.taotie_area))
        second_jobs = [job for job in service.manager.transfers.jobs.values()
                       if job.request.key.startswith(f'taotie-player:{second_flow}:')
                       and not job.request.key.endswith(':contact')]
        self.assertEqual({job.request.target.actor for job in second_jobs},
                         {x.b.e.actor, second.e.actor})
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted
                            and job.ack.value['plan']['damage'] > 0
                            and job.ack.value['plan']['hits'][0]['hit'] is True
                            for job in second_jobs),
                        [(job.request.target.actor, job.status, job.ack) for job in second_jobs])
        self.assertTrue(all(job.request.payload['source']['facts']['conglong_second_cast'] is True
                            and 'instant_damage_applied' not in job.request.payload['source']['facts']
                            for job in second_jobs))


if __name__ == '__main__':
    unittest.main()
