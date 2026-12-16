"""用户确认：选和光破军后，冲盈同时授予原剑气破军换招状态。"""
import copy
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add, build_buff_remove
from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request

CHONGYING = 18109001
HEGUANG = 18108001
REPLACEMENT = 18108005
MARKER = 181538


class ChongyingPojunStateTests(unittest.TestCase):
    def ready(self, knack=44904, group=18108300):
        x = PlayerWeimingTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        if knack:
            select_knack(x, knack, group)
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.duel()
        return x

    def arm(self, x, flow=6901):
        raw = arm_request(flow, 0, x.a.e.actor)
        packets = x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts[(CHONGYING, flow)]['charged']), x.a.events[-8:])
        x.flush(2)
        return raw, packets

    def test_only_selected_pojun_receives_original_hidden_marker(self):
        for knack, group in ((None, None), (44902, 18108100), (44903, 18108200), (44904, 18108300)):
            with self.subTest(knack=knack):
                x = self.ready(knack, group)
                learned = copy.deepcopy(x.a.c.profile['skills'])
                raw, packets = self.arm(x)
                state = x.a.state()['entry']
                buffs = state['buffs'][str(x.a.e.actor)]
                self.assertIn('181091', buffs)
                self.assertEqual(str(MARKER) in buffs, knack == 44904)
                if knack == 44904:
                    marker = buffs[str(MARKER)]
                    self.assertTrue(marker['native'])
                    self.assertEqual(marker['until'], buffs['181091']['until'])
                    self.assertEqual(marker['career_effect_source'], CHONGYING)
                    expected = build_buff_add(x.a.e.actor, MARKER, x.a.e.actor, marker['serial'], 86400000)
                    self.assertEqual(packets.count(expected), 1)
                    self.assertEqual(x.a.dispatch(raw), [])
                    self.assertEqual(x.a.state()['entry']['buffs'][str(x.a.e.actor)][str(MARKER)], marker)
                self.assertEqual(x.a.c.profile['skills'], learned)
                self.assertEqual(x.a.state()['powers'][10], (3, 3))
                self.doCleanups()

    def test_failed_arm_retry_and_reset_keep_both_markers_atomic(self):
        x = self.ready()
        actor = x.a.e.actor
        raw = arm_request(6901, 0, actor)
        before = x.a.state()
        with patch.object(x.a.store, '_commit', side_effect=OSError('冲盈状态保存失败')):
            rejected = x.a.dispatch(raw)
        after = x.a.state()
        for key in ('entry', 'powers', 'file'):
            self.assertEqual(after[key], before[key])
        self.assertFalse(any(p[4:8] == b'\0\0\x01\x61' for p in rejected))
        _, packets = self.arm(x, flow=6901)
        buffs = x.a.state()['entry']['buffs'][str(actor)]
        for buff in (181091, MARKER):
            marker = buffs[str(buff)]
            self.assertEqual(packets.count(build_buff_add(actor, buff, actor, marker['serial'], 86400000)), 1)
        x.a.call(x.a.e.reset)
        for buff in (181091, MARKER):
            expected = build_buff_remove(actor, buff, buffs[str(buff)]['serial'])
            self.assertEqual(x.a.call(lambda: x.a.e._career_cleanup.count(expected)), 1)

    def test_each_eligible_skill_consumes_both_markers_once(self):
        for skill in (18103001, 18105001, HEGUANG):
            with self.subTest(skill=skill):
                x = self.ready()
                self.arm(x)
                actor = x.a.e.actor
                markers = x.a.state()['entry']['buffs'][str(actor)]
                x.advance(.2)
                raw = request(skill, 6902, x.b.e.actor, actor=actor, direction=0.)
                packets = x.a.dispatch(raw)
                self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-10:])
                after = x.a.state()
                self.assertEqual(after['powers'][10], (0, 3))
                for buff in (181091, MARKER):
                    self.assertNotIn(str(buff), after['entry']['buffs'].get(str(actor), {}))
                    self.assertEqual(packets.count(build_buff_remove(actor, buff, markers[str(buff)]['serial'])), 1)
                x.a.dispatch(raw)
                self.assertEqual(x.a.state()['powers'][10], (0, 3))
                self.doCleanups()

    def test_replacement_input_uses_paid_heguang_and_its_original_cooldowns(self):
        from cooldown_protocol import decode_cooldown

        x = self.ready()
        self.arm(x)
        x.advance(.2)
        actor = x.a.e.actor
        raw = request(REPLACEMENT, 6902, x.b.e.actor, actor=actor, direction=0.)
        packets = x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts.get((HEGUANG, 6902), {}).get('charged')), x.a.events[-10:])
        self.assertIn(REPLACEMENT, [int.from_bytes(p[12:16], 'big') for p in packets if p[4:8] == b'\0\0\x01\x5f'])
        groups = [r for p in packets if p[4:8] == b'\0\0\x42\x69' for r in decode_cooldown(p)[1] if r.type == 0]
        self.assertCountEqual([(r.id, r.left, r.total) for r in groups], [(0, 1000, 1000), (9, 500, 500), (44, 10000, 10000)])
        self.assertEqual(x.a.dispatch(raw), [])
        for alias in (HEGUANG, 18111001):
            other = x.a.dispatch(request(alias, 6902, x.b.e.actor, actor=actor, direction=0.))
            self.assertFalse(any(p[4:8] == b'\0\0\x01\x5f' for p in other))
        x.flush(3)
        x.advance(1.7)
        x.flush(3)
        jobs = [j for j in x.service.transfers.jobs.values() if j.request.key.startswith('heguang-area:6902:') and not j.request.payload.get('pojun_probe')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(all(j.target_committed and j.status == 'settled' and j.ack.value['hit'] for j in jobs))
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        self.assertNotIn(str(MARKER), x.a.state()['entry']['buffs'].get(str(actor), {}))

    def test_replacement_rejection_and_failed_payment_preserve_marker_for_retry(self):
        x = self.ready()
        actor = x.a.e.actor
        raw = request(REPLACEMENT, 6902, x.b.e.actor, actor=actor, direction=0.)
        before = x.a.state()
        rejected = x.a.dispatch(raw)
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x7d' and int.from_bytes(p[12:16], 'big') == REPLACEMENT for p in rejected))
        self.assertEqual(x.a.state()['powers'], before['powers'])
        self.arm(x)
        x.advance(.2)
        before = x.a.state()
        with patch.object(x.a.store, '_commit', side_effect=OSError('换招付款保存失败')):
            rejected = x.a.dispatch(raw)
        for key in ('entry', 'powers', 'file'):
            self.assertEqual(x.a.state()[key], before[key])
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x7d' and int.from_bytes(p[12:16], 'big') == REPLACEMENT for p in rejected))
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts.get((HEGUANG, 6902), {}).get('charged')), x.a.events[-10:])
        self.assertEqual(x.a.state()['powers'][10], (0, 3))

    def test_changing_knack_revokes_hidden_marker_and_replacement_permission(self):
        x = self.ready()
        self.arm(x)
        actor = x.a.e.actor
        self.assertIn(str(MARKER), x.a.state()['entry']['buffs'][str(actor)])
        from knack_state import catalog
        import struct
        slot = next(row['iKnackPointPos'] for row in catalog().slots(0) if 44902 in row['iSelectKnackIDGroupArray'])
        packets = x.a.request(0x196d, struct.pack('>Bi', slot, 44902))
        reply = next(p for p in packets if p[4:8] == b'\0\0\x19\x6e')
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        x.flush(2)
        state = x.a.call(lambda: x.a.e.fresh_state(x.a.e.scope))
        self.assertNotIn(str(MARKER), state['buffs'].get(str(actor), {}))
        deadline = x.a.state()['cooldowns'][CHONGYING]
        x.advance(max(0, deadline - x.now) + .01)
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        self.arm(x, flow=6903)
        x.advance(.2)
        before = x.a.state()
        raw = request(REPLACEMENT, 6904, x.b.e.actor, actor=actor, direction=0.)
        packets = x.a.dispatch(raw)
        self.assertTrue(any(p[4:8] == b'\0\0\x01\x7d' for p in packets))
        for key in ('entry', 'powers', 'file'):
            self.assertEqual(x.a.state()[key], before[key])

    def test_replacement_negative_target_ack_does_not_restore_consumed_state(self):
        x = self.ready()
        self.arm(x)
        x.advance(.2)
        actor = x.a.e.actor
        x.a.dispatch(request(REPLACEMENT, 6902, x.b.e.actor, actor=actor, direction=0.))
        for _ in range(8):
            x.a.pump()
            if any(job.request.key.startswith('heguang-area:6902:')
                   for job in x.service.transfers.jobs.values()):
                break
        self.assertTrue(any(job.request.key.startswith('heguang-area:6902:')
                            for job in x.service.transfers.jobs.values()))
        x.b.call(lambda: x.service.relations.finish(x.b.c.player_combat.lease, 'replacement_target_refused'))
        x.flush(4)
        x.advance(2.)
        x.flush(2)
        self.assertTrue(all(not job.target_committed for job in x.service.transfers.jobs.values()))
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        self.assertNotIn(str(MARKER), x.a.state()['entry']['buffs'].get(str(actor), {}))
        self.assertIsNone(x.a.call(lambda: x.a.e.pending and x.a.e.pending['index']))

    def test_unselected_replacement_still_hits_forward_duel_opponent(self):
        x = self.ready()
        self.arm(x)
        x.advance(.2)
        before = x.b.state()['hp'][0]
        x.a.dispatch(request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-10:])
        x.flush(3)
        x.advance(1.7)
        x.flush(3)
        self.assertLess(x.b.state()['hp'][0], before, x.a.events[-12:])
        self.assertEqual(x.a.state()['powers'][10], (0, 3))

    def test_shared_npc_replacement_keeps_range_retry_and_single_payment(self):
        from static.skill_semantics.test_longshou_party_combat import SharedChongyingHeguangTests
        from native_longshou_party_combat import Service
        from native_career_driver_parent import _service

        x = SharedChongyingHeguangTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        select_knack(x, 44904, 18108300, owner=x.b)
        before, raw = x.heguang(distance=900, prepare_only=True, spell=REPLACEMENT)
        quotes = []
        original = Service.stage

        def observe(owner, payload, proposed, finish, *, source_speed=None):
            original(owner, payload, proposed, finish, source_speed=source_speed)
            if owner.pending['event'].startswith('phase:18108001:852:'):
                quotes.extend(q['damage_plan'] for q in payload['quotes'])

        with patch.object(Service, 'stage', observe):
            x.record(x.b, x.b.dispatch(raw))
            for _ in range(12):
                x.advance(.1)
                pending = x.a.call(lambda: x.a.c.shared_npc.encounter.combat_active)
                if pending and pending['status'] == 'prepared':
                    break
            else:
                self.fail('破军本体未进入共享首领写入')
            with patch.object(x.a.store, '_commit', side_effect=OSError('共享破军受方保存失败')):
                x.record(x.a, x.a.pump())
            self.assertEqual(x.a.dungeon_state()['boss']['hp'], before['hp'])
            x.advance(.15)
            x.flush(5)
        self.assertEqual(len(quotes), 1)
        self.assertEqual(quotes[0]['hits'][0]['original_fields']['m_nLifeDamageValue'], 92)
        for _ in range(40):
            x.advance(.3)
            x.flush(3)
            if x.b.call(lambda: _service(x.b.e).active is None):
                break
        stages = [v for k, v in x.b.events if k == 'career_driver_parent_phase_committed' and v['flow'] == 852]
        self.assertEqual([s['ordinal'] for s in stages], list(range(1, 10)))
        self.assertTrue(all(s['damage'] > 0 and s['targets'] == [before['actor']] for s in stages))
        after = x.a.dungeon_state()['boss']
        self.assertEqual(before['hp'][0] - after['hp'][0], quotes[0]['damage'] + sum(s['damage'] for s in stages))
        self.assertEqual(x.b.dungeon_state()['powers'][9], (10, 100))
        self.assertEqual(x.b.dungeon_state()['powers'][10], (0, 3))
        self.assertNotIn(str(MARKER), x.b.dungeon_state()['entry']['buffs'].get(str(x.b.e.actor), {}))
        x.record(x.b, x.b.dispatch(raw))
        x.flush(3)
        self.assertEqual(x.a.dungeon_state()['boss']['hp'], after['hp'])

    def test_automatic_shadow_finishes_all_waves_without_manual_driver_or_extra_payment(self):
        from native_career_driver_parent import _service, can_cast

        x = self.ready()
        self.arm(x)
        x.advance(.2)
        yin = x.a.state()['powers'][9][0]
        hp = x.b.state()['hp'][0]
        raw = request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(10)
        self.assertFalse(x.a.call(lambda: can_cast(x.a.e)))
        body, = [j for j in x.service.transfers.jobs.values() if j.request.key.startswith('heguang-area:6902:') and not j.request.payload.get('pojun_probe')]
        self.assertEqual(body.ack.value['plan']['hits'][0]['original_fields']['m_nLifeDamageValue'], 92)
        self.assertEqual(body.request.payload['source']['career']['damage_factor'], 1.)
        for _ in range(70):
            x.advance(.2)
            x.flush(2)
            if x.a.call(lambda: _service(x.a.e).active is None):
                break
        jobs = [j for j in x.service.transfers.jobs.values() if j.request.payload.get('pojun_apply') and j.request.payload['source']['facts']['root']==18102001]
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in jobs], list(range(1, 10)))
        self.assertTrue(all(j.status == 'settled' and j.target_committed and j.ack.value['hit'] for j in jobs))
        self.assertTrue(all(j.ack.value['plan']['hits'][0]['original_fields']['m_nLifeDamageValue'] == 92 for j in jobs))
        self.assertEqual(hp - x.b.state()['hp'][0], body.ack.value['plan']['damage'] + sum(j.ack.value['plan']['damage'] for j in jobs))
        self.assertEqual(x.a.state()['powers'][9][0], yin + 10)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        after = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.b.state()['hp'], after)

    def test_replacement_body_and_shadow_keep_forward_world_npc_boundaries(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        from native_career_driver_parent import _service

        x = self.x = self.ready()
        mobs = WujiAreaTests.spawn(self, tuple((x.a.x + d, 3000) for d in (2000, 2001, 2200, 2201, -1)), hp=1000000)
        self.arm(x)
        x.advance(.2)
        before = {a: n['hp'][0] for a, n in x.a.state()['mobs']['mobs'].items()}
        x.a.dispatch(request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.))
        x.flush(10)
        body = {a: n['hp'][0] for a, n in x.a.state()['mobs']['mobs'].items()}
        self.assertLess(body[mobs['1']], before[mobs['1']])
        for key in ('2', '3', '4', '5'):
            self.assertEqual(body[mobs[key]], before[mobs[key]])
        for _ in range(15):
            x.advance(.2)
            x.flush(2)
            if x.a.call(lambda: _service(x.a.e).active['index'] >= 1):
                break
        self.assertGreaterEqual(x.a.call(lambda: _service(x.a.e).active['index']), 1)
        after = {a: n['hp'][0] for a, n in x.a.state()['mobs']['mobs'].items()}
        for key in ('1', '2', '3'):
            self.assertLess(after[mobs[key]], body[mobs[key]])
        for key in ('4', '5'):
            self.assertEqual(after[mobs[key]], before[mobs[key]])

    def test_automatic_shadow_hits_player_at_original_twenty_two_meter_edge(self):
        from native_career_driver_parent import _service

        x = self.ready()
        x.b.x, x.b.y = x.a.x + 2200, x.a.y + 300
        x.b.call(x.b.sample)
        self.arm(x)
        x.advance(.2)
        before = x.b.state()['hp']
        x.a.dispatch(request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.))
        x.flush(8)
        self.assertEqual(x.b.state()['hp'], before)
        for _ in range(15):
            x.advance(.2)
            x.flush(2)
            if x.a.call(lambda: _service(x.a.e).active['index'] >= 1):
                break
        jobs = [j for j in x.service.transfers.jobs.values() if j.request.payload.get('pojun_apply')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].target_committed and jobs[0].ack.value['hit'])
        self.assertEqual(jobs[0].ack.value['plan']['hits'][0]['original_fields']['m_nLifeDamageValue'], 92)
        self.assertLess(x.b.state()['hp'][0], before[0])
        self.assertEqual(x.a.state()['powers'][9][0], 20)

    def test_body_and_automatic_shadow_retry_target_store_without_duplicate_hit(self):
        from native_career_driver_parent import _service

        x = self.ready()
        self.arm(x)
        x.advance(.2)
        before = x.b.state()['hp']
        yin = x.a.state()['powers'][9]
        raw = request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        with patch.object(x.b.store, '_commit', side_effect=OSError('破军本体受方保存失败')):
            x.flush(5)
        body, = [j for j in x.service.transfers.jobs.values() if j.request.key.startswith('heguang-area:6902:') and not j.request.payload.get('pojun_probe')]
        self.assertFalse(body.target_committed)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][9], yin)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        x.advance(.3)
        x.flush(5)
        self.assertTrue(body.target_committed and body.status == 'settled')
        after_body = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('自动剑气受方保存失败')):
            x.advance(1.0)
            x.flush(8)
        jobs = [j for j in x.service.transfers.jobs.values() if j.request.payload.get('pojun_apply') and j.request.payload['source']['facts']['root']==18102001]
        self.assertEqual(len(jobs), 1)
        shadow = jobs[0]
        self.assertFalse(shadow.target_committed)
        self.assertEqual(x.b.state()['hp'], after_body)
        self.assertEqual(x.a.call(lambda: _service(x.a.e).active['index']), 0)
        x.advance(.3)
        x.flush(6)
        self.assertTrue(shadow.target_committed and shadow.status == 'settled')
        self.assertEqual(after_body[0] - x.b.state()['hp'][0], shadow.ack.value['plan']['damage'])
        self.assertEqual(x.a.call(lambda: _service(x.a.e).active['index']), 1)
        self.assertEqual(x.a.state()['powers'][9][0], yin[0] + 10)
        saved = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.b.state()['hp'], saved)

    def test_body_player_count_excludes_npcs_allies_and_outside_targets(self):
        from static.skill_semantics.test_zhenwu_heguang_pojun_player_area import HeguangPojunPlayerAreaTests
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        area = HeguangPojunPlayerAreaTests()
        area.setUp()
        self.addCleanup(area.doCleanups)
        x = self.x = area.x
        mobs = WujiAreaTests.spawn(self, ((x.a.x + 300, 3000), (x.a.x + 800, 3000)), hp=1000000)
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        outside = GuixuanPublicWarTests.member(self, x.b.e.actor + 2, x.b, guilds[1], 2200)
        ally = GuixuanPublicWarTests.member(self, x.b.e.actor + 3, x.a, guilds[0], 120)
        extra = (rival, outside, ally)
        for owner in extra:
            area.helper.set_target_health(owner)
        x.flush(4, extra=extra)
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.a.dispatch(arm_request(6901, 0, x.a.e.actor))
        x.flush(3, extra=extra)
        x.advance(.2, extra=extra)
        before = {o.e.actor: o.state()['hp'] for o in (x.b, *extra)}
        x.a.dispatch(request(REPLACEMENT, 6902, 0, actor=x.a.e.actor, direction=0.))
        x.flush(12, extra=extra)
        jobs = [j for j in x.service.transfers.jobs.values()
                if j.request.key.startswith('heguang-area:6902:') and not j.request.payload.get('pojun_probe')]
        self.assertEqual({j.request.target.actor for j in jobs}, {x.b.e.actor, rival.e.actor})
        self.assertEqual(len(jobs), 2)
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 2)
            self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'], 1.1)
        for owner in (outside, ally):
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
        for actor in mobs.values():
            self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], 1000000)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))


if __name__ == '__main__':
    unittest.main()
