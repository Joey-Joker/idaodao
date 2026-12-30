"""天峰五云剑通过真实双连接输入的逐式结算。"""
import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import TIANFENG, FEIYAN, WUHEN
from static.skill_semantics.test_player_combat_taibai_ordinary_area import TaibaiOrdinaryAreaTests
from static.world_mobs.test_world_mob_runtime import request


class TianfengPlayerTests(unittest.TestCase):
    def prepare(self, *, public=False, inaccurate=False, fusion_serial=None, target_career=0):
        fixture = TaibaiOrdinaryAreaTests()
        self.addCleanup(fixture.doCleanups)
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        setup = PlayerCombatSessionTests.setUp
        def initialize(test, **kwargs):
            kwargs['careers'] = (1, target_career)
            return setup(test, role_level=200, **kwargs)
        with patch.object(PlayerCombatSessionTests, 'setUp', initialize):
            self.x = fixture.prepare(public=public)
        self.extra = fixture.extra
        self.deadline = fixture.deadline
        x = self.x
        if inaccurate or fusion_serial is not None:
            def configure():
                profile = copy.deepcopy(x.a.c.profile)
                if inaccurate:
                    profile['fight'][37] = 0
                if fusion_serial is not None:
                    from native_fusion import quote
                    profile = quote(dict(actor_id=x.a.e.actor, career=1, level=profile['level']),
                                    profile, {}, dict(action='merge', serial=fusion_serial,
                                                      op=0))['prepared_profile']
                return x.a.c.sync_shenbing_profile(profile)
            for packet in x.a.call(configure):
                x.a.send(packet)
            x.flush(3, extra=self.extra)
            if fusion_serial is not None:
                x.duel()
        return x

    def empower(self, flow):
        x = self.x
        root = x.a.c.profile.get('_fusion', {}).get('target') or WUHEN
        x.a.dispatch(request(root, flow, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=self.extra)
        statuses = x.a.state()['entry']['career_semantics']['1']['statuses']
        self.assertIn('wuhen' if root == WUHEN else 'jiandang_counter', statuses)
        if root == WUHEN:
            until = x.a.call(lambda: x.a.c.fashion_summons.cooldowns[(x.a.e.actor, 0)])
            x.advance(max(0., until - x.now) + .01, extra=self.extra)
        else:
            x.advance(.9, extra=self.extra)
        self.deadline = x.now + 30
        def baseline():
            x.a.effect.powers[9] = (0, 5)
            x.a.c.world_mobs.cooldowns[FEIYAN] = self.deadline
        x.a.call(baseline)


    def cast(self, flow):
        x = self.x
        raw = request(TIANFENG, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        reply = x.a.dispatch(raw)
        x.sent[x.a.e.actor].extend(reply)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, TIANFENG, flow), (result, x.a.events[-8:]))
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:{flow}:')]
        self.assertEqual(len(jobs), 1, (x.a.events[-10:], x.b.events[-10:]))
        self.assertEqual(jobs[0].status, 'pending')
        self.assertFalse(jobs[0].target_committed)
        x.advance(.1, extra=self.extra)
        x.flush(6, extra=self.extra)
        return raw, jobs[0]

    def equip_town(self):
        from equipment_state import active_container
        from native_equipment_effects import project
        from native_zhenpai import base

        x = self.x
        b = x.b

        def equip():
            draft = copy.deepcopy(b.store.state)
            career = b.c.profile['id']
            progress = {'slots': {str(pos): dict(group=base(career, pos, 1)['group'], level=1, cuixing=False)
                                  for pos in (0, 1)}}
            draft.cultivation['zhenpai'] = progress
            b.store._commit(draft)
            profile = project(b.c.profile, draft.equipped, active_container(draft.cultivation['equipment']),
                              zhenpai=progress)
            self.assertEqual(profile['_equipment_town']['id'], 2500400)
            return b.c.sync_shenbing_profile(profile)

        for packet in b.call(equip):
            b.send(packet)
        x.flush(3, extra=self.extra)

    def cast_town(self, flow):
        x = self.x
        target = x.b
        target.dispatch(request(2500400, flow, 0, actor=target.e.actor))
        result = target.call(lambda: target.e.last_result)
        self.assertEqual((result['accepted'], result['spell'], result['flow']), (True, 2500400, flow), result)
        row = target.state()['entry']['buffs'][str(target.e.actor)]['161140']
        self.assertEqual((row['id'], row['source'], row['layers']), (161140, target.e.actor, 1))
        self.assertAlmostEqual(row['until'], x.now + 2.)
        return row

    def test_original_target_tag_refuses_second_input_without_payment_until_expiry(self):
        from skill_support import build_cast_failure

        for public in (False, True):
            with self.subTest(public=public):
                x = self.prepare(public=public)
                self.equip_town()
                self.empower(4610)
                until = self.cast_town(4611)['until']
                before_hp = x.b.state()['hp'][0]
                _, first = self.cast(4612)
                self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
                self.assertLess(x.b.state()['hp'][0], before_hp)
                ready = x.a.call(lambda: x.a.c.fashion_summons.cooldowns[(x.a.e.actor, 0)])
                x.advance(ready - x.now + .001, extra=self.extra)
                self.assertLess(x.now, until)
                flow = 4613
                stage = request(TIANFENG, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
                before = x.a.state()
                generation = x.a.call(lambda: x.a.e.generation)
                groups = x.a.call(lambda: dict(x.a.c.fashion_summons.shared_group_sources))
                target_hp = x.b.state()['hp']
                self.assertIn(build_cast_failure(TIANFENG, flow), x.a.dispatch(stage))
                rejected = x.a.call(lambda: x.a.e.last_result)
                self.assertIn('original_NeedsStatusFunc_blocked', rejected['reason'])
                self.assertEqual(x.a.call(lambda: x.a.e.generation), generation)
                after = x.a.state()
                self.assertEqual((after['file'], after['cooldowns'], after['entry']['combos']),
                                 (before['file'], before['cooldowns'], before['entry']['combos']))
                self.assertEqual(x.a.call(lambda: dict(x.a.c.fashion_summons.shared_group_sources)), groups)
                self.assertEqual(x.b.state()['hp'], target_hp)
                self.assertEqual([job.status for job in x.service.transfers.jobs.values()
                                  if job.request.key.startswith(f'player:{TIANFENG}:{flow}:')], [])
                self.assertAlmostEqual(after['cooldowns'][FEIYAN], self.deadline - 1)
                x.advance(until - x.now, extra=self.extra)
                _, second = self.cast(4614)
                self.assertTrue(second.target_committed and second.ack.accepted and second.ack.value['hit'])
                self.assertEqual(second.ack.value['plan']['skill_id'], 16101201)
                self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 2)
                self.doCleanups()

    def test_original_target_tag_gained_before_receiver_blocks_final_without_release_reward(self):
        import random
        from native_taibai_player_tianfeng import TARGET_TAG_BLOCKED

        x = self.prepare(inaccurate=True)
        self.equip_town()
        self.empower(4620)
        for index in range(4):
            x.a.call(lambda: setattr(x.a.c.world_mobs, 'rng', random.Random(0)))
            _, job = self.cast(4621 + index)
            self.assertTrue(job.target_committed and job.ack.accepted)
            self.assertFalse(job.ack.value['hit'])
            x.advance(.81, extra=self.extra)
        actor, target = x.a.e.actor, x.b.e.actor
        flow = 4625
        before = x.b.state()['hp']
        x.a.dispatch(request(TIANFENG, flow, target, actor=actor, direction=0.))
        pending, = [job for job in x.service.transfers.jobs.values()
                    if job.request.key.startswith(f'player:{TIANFENG}:{flow}:')]
        self.assertEqual(pending.status, 'pending')
        self.assertNotIn('161140', x.b.state()['entry']['buffs'].get(str(target), {}))
        self.cast_town(4626)
        x.flush(5, extra=self.extra)
        self.assertEqual(pending.status, 'settled')
        self.assertFalse(pending.target_committed)
        self.assertEqual(pending.ack.error, TARGET_TAG_BLOCKED)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 4)

    def test_five_real_inputs_use_original_leaves_and_commit_control_and_one_sword(self):
        import struct

        x = self.prepare()
        actor = x.a.e.actor
        cooldown = None
        for index in range(5):
            installed = x.now
            target = x.b.e.actor
            sent = len(x.sent[target])
            actor_offset = len(x.sent[actor])
            raw, job = self.cast(4710 + index)
            actor_buffs = x.a.state()['entry']['buffs'][str(actor)]
            bind_ms = (900, 833, 800, 1000, 1600)[index]
            combo_ms = (903, 833, 800, 1000, 1600)[index]
            for buff, ms in ((1002, bind_ms), (1066, combo_ms)):
                row = actor_buffs[str(buff)]
                self.assertEqual((row['source'], row['career_effect_source']), (actor, TIANFENG))
                self.assertAlmostEqual(row['until'] - installed, ms/1000)
            self.assertNotIn('1024', actor_buffs)
            source_packets = x.sent[actor][actor_offset:]
            root_ack = next(i for i, p in enumerate(source_packets) if p[4:8] == bytes.fromhex('0000015f')
                            and int.from_bytes(p[12:16], 'big') == TIANFENG)
            new_actor_buffs = [(i, int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                               for i, p in enumerate(source_packets) if p[4:8] == bytes.fromhex('00000161')
                               and int.from_bytes(p[12:20], 'big') == actor
                               and int.from_bytes(p[24:28], 'big') in (1002, 1066)]
            self.assertEqual([(buff, ms) for _, buff, ms in new_actor_buffs], [(1002, bind_ms), (1066, combo_ms)])
            self.assertTrue(all(i > root_ack for i, _, _ in new_actor_buffs))
            if index == 0:
                standing = x.a.call(lambda: tuple(x.a.c.movement.position))
                attempted = (standing[0]+35, *standing[1:])
                step = struct.pack('>iiiB', *attempted)
                x.a.request(0xc, step)
                self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), standing)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertTrue(job.ack.value['hit'], job.ack.value)
            self.assertEqual(job.ack.value['plan']['skill_id'], 16101101 + index * 100)
            self.assertEqual(job.request.payload['source']['facts']['input_segment'], index + 1)
            duration = (667, 433, 533, 767, 1450)[index]
            groups = x.a.call(lambda: dict(x.a.c.fashion_summons.shared_group_sources))
            self.assertEqual(groups[(x.a.e.actor, 0)], (16101101 + index*100, installed+duration/1000, duration))
            if index == 4:
                self.assertEqual(groups[(x.a.e.actor, 9)], (16101501, installed+.8, 800))
            from native_player_combat_control import BRACE_RELATED, LAYERS, PURSUIT, airborne
            state = x.b.state()['entry']
            controls = state['status'][LAYERS]
            expected = (1000, 900, 1000, 1200, 1200)[index]
            for buff, slot in ((1005, PURSUIT), (1049, BRACE_RELATED)):
                native = state['buffs'][str(target)][str(buff)]
                self.assertEqual(native['original_lifetime_literal'], expected)
                self.assertEqual(native['until'], controls[slot]['until'])
                self.assertEqual(controls[slot]['source_event'], job.request.token)
                self.assertAlmostEqual(native['until'], x.now + expected/1000)
            delivered = [(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                         for p in x.sent[target][sent:] if p[4:8] == bytes.fromhex('00000161')
                         and int.from_bytes(p[12:20], 'big') == target
                         and int.from_bytes(p[24:28], 'big') in (1004, 1005, 1049)]
            expected_buffs = [(1005, expected), (1049, expected)]
            if index == 4:
                expected_buffs.append((1004, 800))
                float_buff = state['buffs'][str(target)]['1004']
                self.assertEqual((float_buff['group'], float_buff['serial']), (1004, controls['knockup']['buff_serial']))
                self.assertAlmostEqual(float_buff['until'], x.now + .8)
            self.assertCountEqual(delivered, expected_buffs)
            self.assertEqual(x.b.call(lambda: airborne(x.b.e, x.b.e.state, x.b.e.scope, x.now)), index == 4)
            self.assertEqual(x.a.state()['powers'][9], (int(index == 4), 5))
            if cooldown is None:
                cooldown = x.a.state()['cooldowns'][TIANFENG]
            self.assertEqual(x.a.state()['cooldowns'][TIANFENG], cooldown)
            self.assertEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline)
            hp = x.b.state()['hp']
            x.a.dispatch(raw)
            x.flush(3, extra=self.extra)
            self.assertEqual(x.b.state()['hp'], hp)
            if index < 4:
                from native_career_manual_groups import _module
                eligible = x.a.call(lambda: _module()._rows(x.a.e)[TIANFENG].eligible_at)
                self.assertAlmostEqual(eligible - installed, (667,433,533,767)[index]/1000)
                x.advance(eligible - x.now, extra=self.extra)
        x.advance(actor_buffs['1002']['until'] - x.now + .01, extra=self.extra)
        x.a.request(0xc, step)
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), attempted)

    def test_actual_tianfeng_actor_combo_is_interrupted_by_committed_rumeng(self):
        import math
        from native_player_combat_skills import RUMENG

        x = self.prepare(target_career=9)
        caster = x.a.e.actor
        opponent = x.b.e.actor

        def guard():
            x.b.e.state['status'].setdefault('career_effect_leases', {})['fixture_rumeng_guard'] = dict(
                target=opponent, until=x.now + 10, scope=x.b.e.scope, kind='stats', modifiers={'immune_control': True})
            x.b.c.fashion_youyu.publish_current()

        x.b.call(guard)
        _, hit = self.cast(4861)
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        state = x.a.state()['entry']
        buffs = state['buffs'][str(caster)]
        self.assertIn('1066', buffs)
        self.assertNotIn('bind', state['status'].get('player_control_layers', {}))
        baseline = x.a.call(lambda: x.a.e.interruption_serial)
        with patch.object(x.a.store, '_commit', side_effect=OSError('入梦引受方保存暂缓')):
            x.b.dispatch(request(RUMENG, 4860, caster, actor=opponent, direction=math.pi))
            self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
            x.advance(.1)
            x.flush(2)
            incoming, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('rumeng:')]
            self.assertFalse(incoming.target_committed)
            self.assertEqual(x.a.call(lambda: x.a.e.interruption_serial), baseline)
            self.assertEqual(x.a.call(lambda: x.a.e.pending['plan']['spell']), TIANFENG)
        x.advance(.26)
        x.flush(3)
        self.assertTrue(incoming.target_committed and incoming.ack.value['applied'], incoming.ack)
        self.assertIsNone(x.a.call(lambda: x.a.e.pending))
        self.assertEqual(x.a.call(lambda: x.a.e.interruption_serial), baseline+1)
        self.assertEqual(x.a.state()['entry']['status']['player_control_layers']['bind']['source'], RUMENG)
        self.assertEqual(x.a.state()['entry']['buffs'][str(caster)]['1066'], buffs['1066'])

    def test_actual_tianfeng_actor_combo_is_interrupted_by_original_curtain_bind(self):
        import math
        from native_player_combat_tianxiang_curtain import STATUS
        from native_tianxiang_mechanics import CURTAIN

        x = self.prepare(target_career=7, inaccurate=True)
        caster = x.a.e.actor
        opponent = x.b.e.actor
        x.b.dispatch(request(CURTAIN, 4862, caster, actor=opponent, direction=math.pi))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        due = x.b.state()['entry']['status'][STATUS]['until']
        x.advance(due - x.now - .3)
        x.a.call(lambda: x.a.c.world_mobs.rng.seed(0))
        _, hit = self.cast(4863)
        self.assertTrue(hit.target_committed and hit.ack.accepted)
        self.assertFalse(hit.ack.value['hit'])
        state = x.a.state()['entry']
        combo = state['buffs'][str(caster)]['1066']
        self.assertNotIn('bind', state['status'].get('player_control_layers', {}))
        baseline = x.a.call(lambda: x.a.e.interruption_serial)
        x.advance(due - x.now + .025)
        x.flush(4)
        self.assertEqual(x.a.state()['entry']['status']['player_control_layers']['bind']['source'], CURTAIN)
        self.assertEqual(x.a.state()['entry']['buffs'][str(caster)]['1066'], combo)
        self.assertEqual(x.a.call(lambda: x.a.e.interruption_serial), baseline+1)
        self.assertIsNone(x.a.call(lambda: x.a.e.pending))

    def test_original_eagle_uses_fifth_float_and_clears_its_native_statuses(self):
        from native_player_combat_control import airborne
        from skill_support import build_cast_failure

        x = self.prepare()
        eagle = 1114001
        actor = x.b.e.actor
        x.b.call(lambda: x.b.effect.powers.update({3: (100000, 100000)}))
        self.assertTrue(x.b.call(lambda: x.b.e.handles(eagle)))
        for index in range(5):
            _, job = self.cast(4715 + index)
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            self.assertFalse(job.ack.value['plan']['hits'][0]['blocked'])
            if index == 3:
                before = x.b.call(lambda: x.b.e.generation)
                early = request(eagle, 4818, 0, actor=actor, direction=0.)
                self.assertIn(build_cast_failure(eagle, 4818), x.b.dispatch(early))
                self.assertEqual(x.b.call(lambda: x.b.e.generation), before)
            if index < 4:
                x.advance(.8)
        buffs = x.b.state()['entry']['buffs'][str(actor)]
        self.assertTrue({'1004', '1005', '1049'} <= buffs.keys())
        for buff in ('1004', '1005', '1049'):
            self.assertEqual(buffs[buff]['source'], x.a.e.actor)
        x.advance(.799)
        out = x.b.dispatch(request(eagle, 4819, 0, actor=actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        after = x.b.state()['entry']['buffs'][str(actor)]
        self.assertFalse({'1004', '1005', '1049'} & after.keys())
        self.assertIn('11004', after)
        self.assertFalse(x.b.call(lambda: airborne(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        cleared = [int.from_bytes(p[28:32], 'big') for p in out if p[4:8] == bytes.fromhex('00000162')]
        self.assertCountEqual([b for b in cleared if b in (1004, 1005, 1049)], [1004, 1005, 1049])

    def test_original_eagle_at_fifth_float_expiry_has_no_admission(self):
        from skill_support import build_cast_failure

        x = self.prepare()
        eagle = 1114001
        actor = x.b.e.actor
        for index in range(5):
            self.cast(4820 + index)
            if index < 4:
                x.advance(.8)
        x.advance(.8)
        before = x.b.state()
        passed = x.b.dispatch(request(eagle, 4825, 0, actor=actor, direction=0.))
        self.assertIn(build_cast_failure(eagle, 4825), passed)
        buffs = x.b.state()['entry']['buffs'][str(actor)]
        self.assertTrue({'1005', '1049'} <= buffs.keys())
        self.assertNotIn('11004', buffs)
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])

    def test_wuhen_five_inputs_keep_double_damage_and_reduce_feiyan_six_point_five(self):
        x = self.prepare()
        self.empower(4720)
        for index in range(5):
            _, job = self.cast(4721 + index)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2.)
            self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN],
                                   self.deadline - (index + 1 if index < 4 else 6.5))
            self.assertEqual(x.a.state()['powers'][9], (int(index == 4), 5))
            self.assertNotIn('wuhen', x.a.state()['entry']['career_semantics']['1']['statuses'])
            x.advance(.8)

    def test_slow_first_payment_still_allows_five_actual_player_releases(self):
        x = self.prepare()
        self.empower(4900)
        original = x.a.store._commit

        def refresh(owner):
            owner.sample()
            self.assertTrue(owner.c.fashion_youyu.publish_current())

        def slow_save(draft):
            x.now += 2.4
            x.b.call(lambda: refresh(x.b))
            refresh(x.a)
            return original(draft)

        raw = request(TIANFENG, 4901, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        with patch.object(x.a.store, '_commit', side_effect=slow_save) as save:
            x.a.dispatch(raw)
        self.assertEqual(save.call_count, 1)
        outcome = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((outcome.get('accepted'), outcome.get('flow')), (True, 4901), outcome)
        original_cd = x.a.state()['cooldowns'][TIANFENG]
        x.advance(.1)
        x.flush(6)
        first, = [job for job in x.service.transfers.jobs.values()
                  if job.request.key.startswith(f'player:{TIANFENG}:4901:')]
        self.assertTrue(first.target_committed and first.ack.accepted)
        self.assertEqual(first.ack.value['plan']['skill_id'], 16101101)
        for index in range(1, 5):
            x.advance(.81)
            _, job = self.cast(4901 + index)
            self.assertTrue(job.target_committed and job.ack.accepted)
            self.assertEqual(job.ack.value['plan']['skill_id'], 16101101 + index * 100)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2.)
            self.assertEqual(x.a.state()['cooldowns'][TIANFENG], original_cd)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)

    def test_all_five_actual_misses_still_complete_sword_and_release_cooldowns(self):
        x = self.prepare(inaccurate=True)
        self.empower(4730)
        before = x.b.state()['hp']
        for index in range(5):
            x.a.call(lambda: x.a.c.world_mobs.rng.seed(0))
            _, job = self.cast(4731 + index)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertFalse(job.ack.value['hit'], job.ack.value['plan'])
            self.assertEqual(x.b.state()['hp'], before)
            state = x.b.state()['entry']
            self.assertNotIn(str(x.b.e.actor), state['status'].get('career_controls', {}))
            self.assertFalse({'1004', '1005', '1049'} & state['buffs'].get(str(x.b.e.actor), {}).keys())
            self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN],
                                   self.deadline - (index + 1 if index < 4 else 6.5))
            self.assertEqual(x.a.state()['powers'][9], (int(index == 4), 5))
            x.advance(.8)

    def test_final_receiver_save_failure_keeps_rewards_then_commits_once(self):
        x = self.prepare()
        self.empower(4740)
        for index in range(4):
            self.cast(4741 + index)
            x.advance(.8)
        hp = x.b.state()['hp']
        target = str(x.b.e.actor)
        before = {buff: x.b.state()['entry']['buffs'][target][buff]['serial'] for buff in ('1005', '1049')}
        with patch.object(x.b.store, '_commit', side_effect=OSError('天峰第五式受方保存暂缓')):
            raw, job = self.cast(4745)
            self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['hp'], hp)
            self.assertEqual({buff: x.b.state()['entry']['buffs'][target][buff]['serial'] for buff in before}, before)
            self.assertNotIn('1004', x.b.state()['entry']['buffs'][target])
            source_rows = x.a.state()['entry']['buffs'][str(x.a.e.actor)]
            self.assertEqual([source_rows[b]['original_lifetime_literal'] for b in ('1002', '1066')], [1600, 1600])
            self.assertEqual(x.a.state()['powers'][9], (0, 5))
            self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 4)
        x.advance(.26)
        x.flush(8)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        after_source = x.a.state()['entry']['buffs'][str(x.a.e.actor)]
        for buff in ('1002', '1066'):
            self.assertEqual(after_source[buff], source_rows[buff])
        buffs = x.b.state()['entry']['buffs'][target]
        self.assertAlmostEqual(buffs['1004']['until'], x.now + .8)
        float_serial = buffs['1004']['serial']
        for buff in before:
            self.assertNotEqual(buffs[buff]['serial'], before[buff])
            self.assertAlmostEqual(buffs[buff]['until'], x.now + 1.2)
        hp = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.b.state()['entry']['buffs'][target]['1004']['serial'], float_serial)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)

    def test_wuhen_clears_same_tianfeng_hit_pressure_and_related_bind(self):
        from native_player_combat_control import controlled

        x = self.prepare(target_career=1)
        _, job = self.cast(4748)
        self.assertTrue(job.ack.accepted and job.ack.value['hit'])
        target = x.b.e.actor
        buffs = x.b.state()['entry']['buffs'][str(target)]
        self.assertTrue({'1005', '1049'} <= buffs.keys())
        raw = request(WUHEN, 4749, 0, actor=target, direction=0.)
        out = x.b.dispatch(raw)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        self.assertFalse(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=x.now)))
        self.assertFalse({'1005', '1049'} & x.b.state()['entry']['buffs'].get(str(target), {}).keys())
        removed = [int.from_bytes(p[28:32], 'big') for p in out if p[4:8] == bytes.fromhex('00000162')]
        self.assertCountEqual([buff for buff in removed if buff in (1005, 1049)], [1005, 1049])

    def test_public_war_all_five_inputs_damage_only_selected_enemy(self):
        x = self.prepare(public=True)
        other_hp = self.extra[0].state()['hp']
        for index in range(5):
            _, job = self.cast(4750 + index)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertEqual(job.request.target.actor, x.b.e.actor)
            self.assertEqual(self.extra[0].state()['hp'], other_hp)
            x.advance(.8, extra=self.extra)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_control_immunity_and_superarmor_resist_all_five_controls(self):
        for kind, modifiers in (('stats', {'immune_control': True}), ('superarmor', {})):
            with self.subTest(kind=kind):
                x = self.prepare()
                def protect():
                    x.b.e.state['status'].setdefault('career_effect_leases', {})['tianfeng_test_guard'] = dict(
                        target=x.b.e.actor, until=x.now + 30, scope=x.b.e.scope,
                        kind=kind, modifiers=modifiers)
                x.b.call(protect)
                x.flush(3)
                for index in range(5):
                    _, job = self.cast(4760 + index)
                    self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
                    self.assertGreater(job.ack.value['plan']['damage'], 0)
                    state = x.b.state()['entry']
                    self.assertNotIn(str(x.b.e.actor), state['status'].get('career_controls', {}))
                    self.assertFalse({'1004', '1005', '1049'} & state['buffs'].get(str(x.b.e.actor), {}).keys())
                    x.advance(.8)
                self.doCleanups()

    def test_expired_combo_cannot_skip_remaining_inputs_or_gain_sword(self):
        from skill_support import build_cast_failure
        x = self.prepare()
        self.cast(4770)
        x.advance(3.2)
        hp = x.b.state()['hp']
        packets = x.a.dispatch(request(TIANFENG, 4771, x.b.e.actor,
                                       actor=x.a.e.actor, direction=0.))
        self.assertIn(build_cast_failure(TIANFENG, 4771), packets)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        self.assertEqual(x.b.state()['hp'], hp)
        cooldown = x.a.state()['cooldowns'][TIANFENG]
        x.advance(max(0., cooldown - x.now) + .01)
        _, job = self.cast(4772)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.ack.value['plan']['skill_id'], 16101101)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_fusion_pojun_consumes_guard_once_and_empowers_all_five_inputs(self):
        from native_taibai_fusion import GUARD, POJUN_STATUS
        x = self.prepare(fusion_serial=16)
        self.empower(4780)
        for index in range(5):
            _, job = self.cast(4781 + index)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2.)
            statuses = x.a.state()['entry']['career_semantics']['1']['statuses']
            self.assertNotIn(GUARD, statuses)
            self.assertIn(POJUN_STATUS, statuses)
            self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN],
                                   self.deadline - (index + 1 if index < 4 else 6.5))
            x.advance(.8)


    def test_initial_payment_failure_preserves_wuhen_then_retry_consumes_once(self):
        x = self.prepare()
        self.empower(4790)
        before = x.a.state()
        hp = x.b.state()['hp']
        raw = request(TIANFENG, 4791, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        with patch.object(x.a.store, '_commit', side_effect=OSError('天峰初始付款暂缓')):
            x.a.dispatch(raw)
        self.assertEqual(x.a.state()['powers'], before['powers'])
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertIn('wuhen', x.a.state()['entry']['career_semantics']['1']['statuses'])
        self.assertEqual(x.b.state()['hp'], hp)
        _, job = self.cast(4792)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2.)
        self.assertNotIn('wuhen', x.a.state()['entry']['career_semantics']['1']['statuses'])

    def test_no_target_and_hidden_final_leaf_cannot_start_combo(self):
        from skill_support import build_cast_failure
        x = self.prepare()
        before = x.a.state()
        hp = x.b.state()['hp']
        for root, target, flow in ((TIANFENG, 0, 4800), (16101501, x.b.e.actor, 4801)):
            packets = x.a.dispatch(request(root, flow, target, actor=x.a.e.actor, direction=0.))
            self.assertIn(build_cast_failure(root, flow), packets)
        self.assertEqual(x.a.state()['powers'], before['powers'])
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['hp'], hp)
        _, job = self.cast(4802)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.ack.value['plan']['skill_id'], 16101101)


    def test_released_final_target_out_of_range_keeps_completion_and_release_reward(self):
        x = self.prepare()
        self.empower(4810)
        for index in range(4):
            self.cast(4811 + index)
            x.advance(.8)
        hp = x.b.state()['hp']
        raw = request(TIANFENG, 4815, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.a.pump()
        x.b.x += 1000
        x.b.call(x.b.sample)
        x.flush(6)
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:4815:')]
        self.assertEqual(len(jobs), 1, x.a.events[-10:])
        self.assertFalse(jobs[0].target_committed)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        x.a.dispatch(raw)
        x.flush(3)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))


    def test_first_released_target_moves_away_then_next_original_input_continues(self):
        x = self.prepare()
        self.empower(4820)
        raw = request(TIANFENG, 4821, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.a.pump()
        original_x = x.b.x
        x.b.x += 1000
        x.b.call(x.b.sample)
        x.flush(6)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:4821:')]
        self.assertFalse(job.target_committed)
        self.assertEqual(job.status, 'settled')
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 1)
        x.b.x = original_x
        x.b.call(x.b.sample)
        x.advance(.9)
        _, second = self.cast(4822)
        self.assertTrue(second.target_committed and second.ack.accepted, second.ack)
        self.assertEqual(second.ack.value['plan']['skill_id'], 16101201)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 2)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_committed_final_receiver_disconnect_keeps_completion_reward_once(self):
        x = self.prepare()
        self.empower(4830)
        for index in range(4):
            self.cast(4831 + index)
            x.advance(.8)
        raw = request(TIANFENG, 4835, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.a.pump()
        x.b.pump()
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:4835:')]
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.status, 'acknowledged')
        x.b.close()
        x.a.pump()
        x.a.pump()
        self.assertEqual(job.status, 'settled')
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        x.a.dispatch(raw)
        x.a.pump()
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)


    def test_target_leaves_range_before_original_phase_still_settles_release(self):
        x = self.prepare()
        self.empower(4840)
        raw = request(TIANFENG, 4841, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        hp = x.b.state()['hp']
        next_phase = x.a.e._next_entry_phase
        def depart():
            x.b.x += 1000
            x.b.sample()
        def release_after_departure():
            x.b.call(depart)
            return next_phase()
        with patch.object(x.a.e, '_next_entry_phase', side_effect=release_after_departure) as release:
            x.a.dispatch(raw)
        release.assert_called_once()
        x.advance(.1)
        x.flush(6)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 1)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:4841:')]
        self.assertEqual(len(jobs), 1, x.a.events[-10:])
        self.assertEqual(jobs[0].status, 'settled')
        self.assertFalse(jobs[0].target_committed)

    def test_paid_final_target_leaves_visibility_before_original_phase(self):
        x = self.prepare()
        self.empower(4860)
        for index in range(4):
            self.cast(4861 + index)
            x.advance(.8)
        hp = x.b.state()['hp']
        raw = request(TIANFENG, 4865, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        next_phase = x.a.e._next_entry_phase
        def depart():
            x.b.x += 100000
            x.b.sample()
            x.b.c.fashion_youyu.publish_current()
        def release_after_departure():
            x.b.call(depart)
            return next_phase()
        with patch.object(x.a.e, '_next_entry_phase', side_effect=release_after_departure) as release:
            x.a.dispatch(raw)
        release.assert_called_once()
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('flow')), (True, 4865), result)
        x.advance(.1)
        x.flush(6)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5,
                               msg=repr(x.a.events[-12:]))
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertEqual([job.status for job in x.service.transfers.jobs.values()
                          if job.request.key.startswith(f'player:{TIANFENG}:4865:')], [])
        x.a.dispatch(raw)
        x.flush(3)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_first_released_target_leaves_visibility_then_original_second_input(self):
        x = self.prepare(public=True)
        self.empower(4880)
        original_x = x.b.x
        hp = x.b.state()['hp']
        x.a.dispatch(request(TIANFENG, 4881, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        x.b.x += 100000
        def publish():
            x.b.sample()
            x.b.c.fashion_youyu.publish_current()
        x.b.call(publish)
        x.advance(.1, extra=self.extra)
        x.flush(6, extra=self.extra)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 1)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        x.b.x = original_x
        x.b.call(publish)
        x.advance(.8, extra=self.extra)
        x.flush(3, extra=self.extra)
        _, second = self.cast(4882)
        self.assertTrue(second.target_committed and second.ack.accepted)
        self.assertEqual(second.ack.value['plan']['skill_id'], 16101201)
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 2)

    def test_paid_final_target_disconnect_before_original_phase_keeps_release_once(self):
        x = self.prepare()
        self.empower(4890)
        for index in range(4):
            self.cast(4891 + index)
            x.advance(.8)
        raw = request(TIANFENG, 4895, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        next_phase = x.a.e._next_entry_phase
        def release_after_disconnect():
            x.b.close()
            return next_phase()
        with patch.object(x.a.e, '_next_entry_phase', side_effect=release_after_disconnect) as release:
            x.a.dispatch(raw)
        release.assert_called_once()
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        for _ in range(3):
            x.now += .05
            x.a.call(x.a.sample)
            x.a.pump()
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5,
                               msg=repr(x.a.events[-12:]))
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        x.a.dispatch(raw)
        x.a.pump()
        self.assertAlmostEqual(x.a.state()['cooldowns'][FEIYAN], self.deadline - 6.5)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
