"""通过真实学习、受击与原施放入口核验大驱影阵。"""
from concurrent.futures import ThreadPoolExecutor
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from native_zhenwu_fusion import FIELD, POJUN, POJUN_SECOND_SKILL, QISHA, QISHA_SECOND_SKILL, SECOND
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class ZhenwuFusionPlayerTests(unittest.TestCase):
    def merge(self, serial, *, source='b', duel=True):
        x = fixture.PlayerCombatSessionTests()
        x.setUp(role_level=200)
        self.addCleanup(x.doCleanups)
        replies = getattr(x, source).request(0x1b3b, struct.pack('>ii', serial, 0))
        merge = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x1b3c)
        self.assertEqual(struct.unpack_from('>i', merge, 20)[0], 0)
        x.flush(3)
        if duel:
            x.duel()
        return x

    def ready(self, serial):
        x = self.merge(serial)
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(18101001, 1320, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        x.a.dispatch(request(18102001, 1321, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        self.assertEqual(list(x.service.transfers.jobs.values())[-1].status, 'settled')
        self.assertIn('knockup', x.b.state()['entry']['status'].get('player_control_layers', {}))
        return x

    def escape(self, serial, root, distance=100):
        x = self.ready(serial)
        if distance != 100:
            x.a.x = x.b.x - distance
            x.advance(.01)
        before = x.a.state()['hp']
        source_powers = x.b.state()['powers']
        x.b.dispatch(request(root, 1322, 0, actor=x.b.e.actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-12:])
        state = x.b.state()
        self.assertNotIn('knockup', state['entry']['status'].get('player_control_layers', {}))
        self.assertEqual(state['entry']['career_semantics']['0']['statuses'][FIELD]['source'], root)
        for pool in ((3,) if root == QISHA else (3, 9, 10)):
            self.assertEqual(state['powers'][pool][0], state['powers'][pool][1])
        if root == QISHA:
            for pool in (9, 10):
                self.assertEqual(state['powers'][pool], source_powers[pool])
            x.advance(.31)
            for pool in (9, 10):
                self.assertEqual(x.b.state()['powers'][pool][0], state['powers'][pool][1])
        return x, before

    def test_paid_lightness_interrupt_ends_active_fusion(self):
        from native_buff_protocol import build_buff_remove
        from native_first_jump import FIRST
        from native_player_combat_control import superarmor
        from native_zhenwu_fusion import SECOND_BUFF
        from static.movement.test_jump_self_selection_candidate import selected_frame

        for serial, root, action in ((1, QISHA, 1107005), (14, POJUN, 1107008), (14, POJUN, FIRST)):
            with self.subTest(root=root, action=action):
                x = self.merge(serial)
                a, b = x.a, x.b
                hp = a.state()['hp']
                b.dispatch(request(root, 1314, 0, actor=b.e.actor, direction=0.))
                x.advance(.41)
                x.flush(3)
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']))
                before = b.state()
                generation = b.call(lambda: b.e.generation)
                field = before['entry']['career_semantics']['0']['statuses'][FIELD]
                bid = 181540 if root == QISHA else 181544
                armor = before['entry']['buffs'][str(b.e.actor)][str(bid)]
                removal = build_buff_remove(b.e.actor, bid, armor['serial'])
                settled_hp = a.state()['hp']
                self.assertEqual(settled_hp == hp, root == QISHA)

                raw = (selected_frame(action, b.e.actor, 1315) if action == FIRST else
                       request(action, 1315, 0, actor=b.e.actor, direction=0.))
                stopped_at = x.now
                result = b.dispatch(raw)
                self.assertEqual(result.count(removal), 1)
                self.assertNotIn(str(bid), b.state()['entry']['buffs'].get(str(b.e.actor), {}))
                self.assertTrue(b.call(lambda: b.c.world_mobs.casts[(action, 1315)]['charged']),
                    b.events[-10:])
                self.assertEqual(b.call(lambda: b.e.generation), generation + 1)
                self.assertFalse(b.call(lambda: superarmor(b.e, b.e.state, b.e.scope, x.now)))
                self.assertLess(b.state()['powers'][1][0], before['powers'][1][0])
                x.advance(.31)
                x.flush(3)
                after = b.state()['entry']
                statuses = after['career_semantics']['0']['statuses']
                self.assertNotIn(FIELD, statuses)
                self.assertEqual(statuses[SECOND]['cast_key'], field['cast_key'])
                self.assertAlmostEqual(statuses[SECOND]['until'], stopped_at + 5)
                self.assertIn(str(SECOND_BUFF[root]), after['buffs'][str(b.e.actor)])
                if root == POJUN:
                    knockup = a.state()['entry']['status']['player_control_layers']['knockup']
                    self.assertEqual(knockup['source'], POJUN)
                    self.assertIsNotNone(knockup['buff_serial'])

                self.assertNotIn(removal, b.dispatch(raw))
                x.advance(field['until'] - x.now + .31)
                x.flush(3)
                self.assertEqual(b.call(lambda: b.e.generation), generation + 1)
                self.assertEqual(a.state()['hp'], settled_hp)
                self.assertAlmostEqual(b.state()['entry']['career_semantics']['0']['statuses'][SECOND]['until'],
                    stopped_at + 5)

    def test_failed_roll_store_keeps_field_until_same_request_commits(self):
        x = self.merge(14)
        b = x.b
        b.dispatch(request(POJUN, 1314, 0, actor=b.e.actor, direction=0.))
        x.advance(.41)
        x.flush(3)
        before = b.state()
        generation = b.call(lambda: b.e.generation)
        raw = request(1107006, 1315, 0, actor=b.e.actor, direction=0.)
        with patch.object(b.store, '_commit', side_effect=OSError('roll Store failure')):
            b.dispatch(raw)
        self.assertEqual(b.call(lambda: b.e.last_result['reason']), 'roll Store failure')
        self.assertEqual(b.call(lambda: b.e.generation), generation)
        after = b.state()
        for key in ('entry', 'powers', 'cooldowns', 'file'):
            self.assertEqual(after[key], before[key], key)
        b.dispatch(raw)
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-10:])
        x.advance(.31)
        x.flush(3)
        statuses = b.state()['entry']['career_semantics']['0']['statuses']
        self.assertNotIn(FIELD, statuses)
        self.assertEqual(statuses[SECOND]['root'], POJUN)

    def test_fusion_armor_does_not_lift_enemy_liyuan_lightness_seal(self):
        from native_player_combat_control import cast_request, superarmor
        from native_player_combat_wuji import airborne

        for serial, root in ((1, QISHA), (14, POJUN)):
            with self.subTest(root=root):
                x = self.merge(serial)
                a, b = x.a, x.b
                a.dispatch(request(18106001, 1313, 0, actor=a.e.actor, direction=0.))
                x.flush(3)
                ward = a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
                x.advance(2.1)
                b.dispatch(request(root, 1314, 0, actor=b.e.actor, direction=0.))
                x.flush(3)
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-8:])
                field = b.state()['entry']['career_semantics']['0']['statuses'][FIELD]
                self.assertGreater(field['until'], ward['until'])
                self.assertTrue(b.call(lambda: superarmor(b.e, b.e.state, b.e.scope, x.now)))

                roll = 1107005
                before = b.state()
                b.dispatch(request(roll, 1315, 0, actor=b.e.actor, direction=0.))
                x.flush(3)
                self.assertFalse(b.call(lambda: b.c.world_mobs.casts.get((roll, 1315), {}).get('charged') is True))
                after = b.state()
                self.assertEqual(after['powers'][1], before['powers'][1])
                self.assertEqual(after['cooldowns'], before['cooldowns'])
                x.advance(ward['until'] - x.now + .05)
                x.flush(3)
                self.assertIn('liyuan_finished', a.state()['entry']['career_semantics']['0']['statuses'])
                self.assertIn(FIELD, b.state()['entry']['career_semantics']['0']['statuses'])
                self.assertTrue(b.call(lambda: superarmor(b.e, b.e.state, b.e.scope, x.now)))
                self.assertIsNone(b.call(lambda: airborne(b.e, b.e.state, b.e.scope, x.now)))
                raw = request(roll, 1316, 0, actor=b.e.actor, direction=0.)
                self.assertIsNone(b.call(lambda: cast_request(b.c, 0x172, raw)))
                b.dispatch(raw)
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-10:])
                x.advance(.31)
                x.flush(3)
                statuses = b.state()['entry']['career_semantics']['0']['statuses']
                self.assertNotIn(FIELD, statuses)
                self.assertEqual(statuses[SECOND]['root'], root)

    def test_qisha_escapes_real_player_knockup_and_does_not_damage_players(self):
        x, before = self.escape(1, QISHA)
        x.advance(4.21)
        x.flush(3)
        self.assertEqual(x.a.state()['hp'], before)
        self.assertEqual(len(x.service.transfers.jobs), 2)

    def test_shouzhong_qisha_original_pulse_targets_npc_and_excludes_duel_opponent(self):
        from native_dungeon_packets import _cast_layout
        from native_zhenwu_array_damage import PULSE_SKILL
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x=fixture.PlayerCombatSessionTests();x.setUp(role_level=200)
        self.addCleanup(x.doCleanups);x.duel()
        select_knack(x,45003,18109601,owner=x.b)
        x.a.x=x.b.x+700;x.advance(.1)
        npc=self.npc(x.b,800);x.flush(2)
        damage_numbers=self.capture_npc_numbers(x.b)
        before=x.a.state()['hp']
        x.b.dispatch(request(18109501,1337,0,actor=x.b.e.actor,direction=0.))
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-10:])
        x.advance(1.05);x.flush(3)
        hp=x.b.state()['mobs']['mobs'][npc]['hp'][0]
        self.assertLess(hp,1000000)
        self.assertEqual(x.a.state()['hp'],before)
        self.assertFalse(x.service.transfers.jobs)
        packet,=[p for p in x.sent[x.b.e.actor] if self.cast_packet(p,0x15f,PULSE_SKILL)]
        targets,count_at,_,tags=_cast_layout(packet)
        self.assertEqual((targets,tags),([npc],[37]))
        self.assertEqual(struct.unpack_from('>i9xi',packet,count_at+5),(1000000-hp,hp))
        self.assert_npc_pulse_numbers(x,x.b,npc,PULSE_SKILL,damage_numbers)

    def test_qisha_second_rejects_real_player_as_selected_target(self):
        x = self.merge(1)
        x.a.x = x.b.x + 750
        x.advance(.1)
        x.b.dispatch(request(QISHA, 1390, 0, actor=x.b.e.actor, direction=0.))
        x.advance(4.25)
        before = x.b.state()
        self.assertIn(SECOND, before['entry']['career_semantics']['0']['statuses'])
        target = x.a.state()
        out = x.b.dispatch(request(QISHA_SECOND_SKILL, 1391, x.a.e.actor, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        self.assertTrue(any(self.cast_packet(p,0x17d,QISHA_SECOND_SKILL) for p in out))
        self.assertIn(SECOND, x.b.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.a.state()['hp'], target['hp'])
        self.assertFalse(x.service.transfers.jobs)

    @staticmethod
    def cast_packet(packet,opcode,skill):
        return int.from_bytes(packet[4:8],'big')==opcode and int.from_bytes(packet[12:16],'big')==skill

    def pojun_pulse_rows(self,x,source,flow):
        from native_dungeon_packets import _cast_layout
        from static.mall.emulate_empty_actor import CPU,OUTPUT
        rows=[]
        for packet in x.sent[source.e.actor]:
            if not self.cast_packet(packet,0x15f,18150011):continue
            targets,count_at,_,tags=_cast_layout(packet)
            self.assertEqual(struct.unpack_from('>HH',packet,count_at-4),(flow,0x101))
            self.assertEqual(packet[count_at+1:count_at+4],bytes((57,1,4)))
            self.assertEqual(tags,[57]+[37]*len(targets))
            cpu=CPU(packet[12:])
            self.assertEqual(cpu.run(0x3BEFEF0),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT,4),18150011)
            amounts={}
            for off in range(count_at+4,count_at+4+21*len(targets),21):
                tag,index,count,power,damage,hp=struct.unpack_from('>BBBBi9xi',packet,off)
                self.assertEqual((tag,count,power),(37,1,0))
                amounts[targets[index-2]]=(damage,hp)
            rows.append(amounts)
        return rows

    def test_qisha_original_second_input_uses_only_its_window_and_cannot_replay(self):
        from native_buff_protocol import build_buff_remove
        x=self.merge(1)
        npc=self.npc(x.b,850)
        x.flush(2)
        raw=request(QISHA_SECOND_SKILL,1391,npc,actor=x.b.e.actor,direction=0.)
        def rejected(packet,skill):
            before=x.b.state()
            out=x.b.dispatch(packet)
            self.assertTrue(any(self.cast_packet(p,0x17d,skill) for p in out))
            after=x.b.state()
            for key in ('file','entry','cooldowns','powers'):
                self.assertEqual(before[key],after[key])
            return out

        rejected(raw,QISHA_SECOND_SKILL)
        x.b.dispatch(request(QISHA,1390,0,actor=x.b.e.actor,direction=0.))
        rejected(raw,QISHA_SECOND_SKILL)
        x.advance(4.25)
        rejected(request(POJUN_SECOND_SKILL,1391,npc,actor=x.b.e.actor,direction=0.),POJUN_SECOND_SKILL)
        before=x.b.state()
        self.assertIn(SECOND,before['entry']['career_semantics']['0']['statuses'])
        marker=before['entry']['buffs'][str(x.b.e.actor)]['181541']
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==181541
                            for p in x.sent[x.b.e.actor]))
        removed=build_buff_remove(x.b.e.actor,181541,marker['serial'])
        with patch.object(x.b.store,'_commit',side_effect=OSError('test recast Store temporarily unavailable')):
            self.assertNotIn(removed,rejected(raw,QISHA_SECOND_SKILL))
        out=x.b.dispatch(raw)
        self.assertTrue(any(self.cast_packet(p,0x15f,QISHA_SECOND_SKILL) for p in out))
        self.assertIn(removed,out)
        self.assertEqual(x.b.call(lambda:x.b.e.last_result['spell']),QISHA)
        for _ in range(12):
            self.ground(x.b)
            x.advance(.1)
        x.flush(3)
        after=x.b.state()
        self.assertLess(after['mobs']['mobs'][npc]['hp'][0],before['mobs']['mobs'][npc]['hp'][0])
        for buff in (1002,1065):
            self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x161
                and int.from_bytes(p[12:20],'big')==x.b.e.actor and int.from_bytes(p[24:28],'big')==buff
                for p in x.sent[x.b.e.actor]),1)
        suppression=after['entry']['buffs'][str(npc)]['1005']
        self.assertEqual(suppression['career_effect_source'],QISHA)
        self.assertEqual(suppression['original_lifetime_literal'],1600)
        self.assertTrue(x.b.call(lambda:x.b.e.controlled(npc)))
        self.assertEqual(after['cooldowns'],before['cooldowns'])
        self.assertNotIn(SECOND,after['entry']['career_semantics']['0']['statuses'])
        for skill in (QISHA_SECOND_SKILL,QISHA):
            out=x.b.dispatch(request(skill,1391,npc,actor=x.b.e.actor,direction=0.))
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in out))
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],after['mobs']['mobs'][npc]['hp'])
        self.assertFalse(x.b.call(lambda:x.b.e.handles(QISHA_SECOND_SKILL)))

    def test_pojun_original_second_input_after_expiry_cannot_start_a_new_field(self):
        x=self.merge(14)
        x.a.x=x.b.x+850
        x.advance(.1)
        x.b.dispatch(request(POJUN,1390,0,actor=x.b.e.actor,direction=0.))
        x.advance(4.25)
        self.assertIn(SECOND,x.b.state()['entry']['career_semantics']['0']['statuses'])
        x.now+=41
        x.advance(.01)
        x.flush(2)
        before=x.b.state()
        raw=request(POJUN_SECOND_SKILL,1391,0,actor=x.b.e.actor,direction=0.)
        out=x.b.dispatch(raw)
        self.assertTrue(any(self.cast_packet(p,0x17d,POJUN_SECOND_SKILL) for p in out))
        after=x.b.state()
        for key in ('file','entry','cooldowns','powers'):
            self.assertEqual(before[key],after[key])
        x.b.dispatch(request(POJUN,1391,0,actor=x.b.e.actor,direction=0.))
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        self.assertIn(FIELD,x.b.state()['entry']['career_semantics']['0']['statuses'])

    def test_pojun_escapes_real_player_knockup_after_successful_fusion_merge(self):
        self.escape(14, POJUN)

    def test_pojun_commits_each_due_pulse_to_player_hp_without_dingli_loss(self):
        x, before = self.escape(14, POJUN, distance=500)
        dingli = x.a.state()['powers'][3]
        for _ in range(44):
            x.advance(.1)
        x.flush(3)
        pulses = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        self.assertEqual(len(pulses), 4)
        self.assertEqual(len({job.request.key for job in pulses}), 4)
        self.assertTrue(all(job.target_committed and job.status == 'settled' for job in pulses),
                        [(job.status, job.ack.error if job.ack else None) for job in pulses])
        amounts = [job.ack.value['plan']['damage'] for job in pulses]
        self.assertGreater(sum(amounts), 0)
        self.assertEqual(x.a.state()['hp'][0], before[0] - sum(amounts))
        self.assertEqual(x.a.state()['powers'][3], dingli)
        self.assertTrue(all(job.request.payload['source']['career']['damage_factor'] == 1. for job in pulses))
        self.assertTrue(all(job.ack.value['plan']['hits'][0]['original_fields']['m_nLifeDamageValue']==27
                            for job in pulses))
        self.assertEqual(self.pojun_pulse_rows(x,x.b,1322),[
            {x.a.e.actor:(job.ack.value['plan']['damage'],job.ack.value['plan']['new_hp'][0])}
            for job in pulses])

    def test_pojun_player_damage_uses_1000_cm_and_keeps_shorter_gather_radius(self):
        for distance in (1000,1001):
            with self.subTest(distance=distance):
                x,before=self.escape(14,POJUN,distance=distance)
                for _ in range(44):x.advance(.1)
                x.flush(3)
                self.assertEqual(x.a.state()['hp'][0]<before[0],distance==1000)
                pulses=[job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
                self.assertEqual(len(pulses),4 if distance==1000 else 0)
                self.assertFalse(any(name=='player_pojun_gather_issued' for name,_ in x.a.events))

    def test_xiaoye_pojun_pulses_share_target_count_and_control_only_near_enemy(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x = self.x = self.merge(14, source='a')
        enemy, ally = extra = DafaTests.xiaoye_enemies(self)
        enemy.x = x.a.x + 500
        x.advance(.01, extra=extra)
        before = {owner.e.actor: owner.state() for owner in (x.b, enemy, ally)}
        x.a.dispatch(request(POJUN, 1360, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.41, extra=extra)
        x.flush(4, extra=extra)
        self.assertIn('suppression', x.b.state()['entry']['status'].get('player_control_layers', {}))
        self.assertNotIn('suppression', enemy.state()['entry']['status'].get('player_control_layers', {}))
        for index in range(40):
            if index == 5:
                self.assertTrue(any(name == 'player_pojun_gather_issued' for name, _ in enemy.events))
                enemy.x = x.a.x + 400
            self.ground(enemy)
            x.advance(.1, extra=extra)
        x.flush(4, extra=extra)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        self.assertEqual(len(jobs), 8, [(job.status, job.ack) for job in jobs])
        self.assertEqual(len({job.request.key for job in jobs}), 8)
        for owner in (x.b, enemy):
            hits = [job for job in jobs if job.request.target.actor == owner.e.actor]
            self.assertEqual(len(hits), 4)
            self.assertTrue(all(job.target_committed and job.ack.accepted for job in hits))
            self.assertTrue(all(job.request.payload['source']['facts']['target_count'] == 2 for job in hits))
            self.assertTrue(all(job.request.payload['source']['facts']['target_player_count'] == 2 for job in hits))
            self.assertTrue(all(job.request.payload['source']['career']['damage_factor'] == 1.1 for job in hits))
            self.assertEqual(before[owner.e.actor]['hp'][0] - owner.state()['hp'][0],
                             sum(job.ack.value['plan']['damage'] for job in hits))
            self.assertEqual(owner.state()['powers'][3], before[owner.e.actor]['powers'][3])
        self.assertEqual(ally.state()['hp'], before[ally.e.actor]['hp'])
        self.assertIn('knockup', x.b.state()['entry']['status'].get('player_control_layers', {}))
        self.assertIn('knockup', enemy.state()['entry']['status'].get('player_control_layers', {}))

    def test_xiaoye_pojun_pulse_counts_enemy_at_raised_round_edge(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x = self.x = self.merge(14, source='a')
        enemy, ally = extra = DafaTests.xiaoye_enemies(self)
        enemy.x = x.a.x + 1000
        enemy_sample = enemy.sample
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, enemy, ally)}
        with patch.object(enemy, 'sample', side_effect=lambda: enemy_sample(height=1200)):
            x.advance(.01, extra=extra)
            x.a.dispatch(request(POJUN, 1362, 0, actor=x.a.e.actor, direction=0.))
            x.advance(.41, extra=extra)
            x.flush(4, extra=extra)
        pulses = [job for job in x.service.transfers.jobs.values()
                  if job.request.key.startswith('pojun-field:')]
        self.assertEqual({job.request.target.actor for job in pulses}, {x.b.e.actor, enemy.e.actor})
        self.assertEqual(len(pulses), 2)
        for job in pulses:
            self.assertTrue(job.target_committed, job.ack)
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 2)
            self.assertEqual(job.request.payload['source']['career']['damage_factor'], 1.1)
        self.assertLess(enemy.state()['hp'][0], before[enemy.e.actor])
        self.assertEqual(ally.state()['hp'][0], before[ally.e.actor])
        self.assertFalse(any(name == 'player_pojun_gather_issued' for name, _ in enemy.events))

    def test_league_pojun_field_hits_two_opponents_and_records_actual_damage(self):
        import family_league as league

        x = self.merge(14, source='a')
        enemy, week, wall, instance, _, _ = x.prepare_league(third_is_opponent=True)
        extra = (enemy,)
        enemy.x = x.a.x + 500
        wall[0] = week + league.FIRST_START
        x.advance(.05, extra=extra)
        before = {owner.e.actor: owner.state() for owner in (x.b, enemy)}
        x.a.dispatch(request(POJUN, 1360, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.41, extra=extra)
        x.flush(4, extra=extra)
        self.assertIn('suppression', x.b.state()['entry']['status'].get('player_control_layers', {}))
        self.assertNotIn('suppression', enemy.state()['entry']['status'].get('player_control_layers', {}))
        for index in range(40):
            if index == 5:
                self.assertTrue(any(name == 'player_pojun_gather_issued' for name, _ in enemy.events), enemy.events[-12:])
                enemy.x = x.a.x + 400
            self.ground(enemy)
            x.advance(.1, extra=extra)
        x.flush(4, extra=extra)

        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        self.assertEqual(len(jobs), 8, [(job.status, job.ack) for job in jobs])
        for owner in (x.b, enemy):
            hits = [job for job in jobs if job.request.target.actor == owner.e.actor]
            self.assertEqual(len(hits), 4)
            self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit'] for job in hits))
            self.assertTrue(all(job.request.payload['source']['facts']['target_count'] == 2 for job in hits))
            self.assertTrue(all(job.request.payload['source']['facts']['target_player_count'] == 2 for job in hits))
            self.assertTrue(all(job.request.payload['source']['career']['damage_factor'] == 1.1 for job in hits))
            damage = sum(job.ack.value['plan']['damage'] for job in hits)
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor]['hp'][0] - damage)
            self.assertEqual(owner.state()['powers'][3], before[owner.e.actor]['powers'][3])
            ledger = owner.call(lambda: owner.store.state.social['league_hits'][str(instance)]['sources'])
            self.assertEqual(ledger[f'{x.a.e.actor:016x}'][0], damage)
            self.assertIn('knockup', owner.state()['entry']['status'].get('player_control_layers', {}))
        waves={}
        for job in jobs:
            at=job.request.payload['source']['facts']['pulse_at']
            plan=job.ack.value['plan']
            waves.setdefault(at,{})[plan['target']]=(plan['damage'],plan['new_hp'][0])
        self.assertEqual(self.pojun_pulse_rows(x,x.a,1360),list(waves.values()))

    def test_public_war_pojun_field_commits_pulses_and_gathers_the_original_enemy(self):
        x = self.merge(14, source='a', duel=False)
        x.declare_public_war()
        x.b.x = x.a.x + 500
        x.advance(.05)
        before = x.b.state()['hp'][0]
        x.a.dispatch(request(POJUN, 1360, 0, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        for _ in range(44):
            self.ground(x.b)
            x.advance(.1)
        x.flush(4)
        pulses = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        self.assertEqual(len(pulses), 4)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in pulses))
        self.assertEqual(before - x.b.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in pulses))
        gathers = [data for name, data in x.b.events if name == 'player_pojun_gather_issued']
        self.assertTrue(gathers)
        self.assertTrue(all(data['endpoint'][:2] == (x.a.x, x.a.y) for data in gathers))

    def test_public_war_pojun_second_commits_one_hit_on_the_confirmed_path(self):
        x = self.merge(14, duel=False)
        x.declare_public_war()
        x.a.x = x.b.x + 750
        x.advance(.1)
        x.b.dispatch(request(POJUN, 1350, 0, actor=x.b.e.actor, direction=0.))
        x.advance(4.25)
        before = x.a.state()['hp'][0]
        raw = request(POJUN_SECOND_SKILL, 1351, x.a.e.actor, actor=x.b.e.actor, direction=0.)
        x.b.dispatch(raw)
        for _ in range(16):
            self.ground(x.b)
            x.advance(.1)
        x.flush(4)
        hits = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-second:')
                and job.target_committed]
        hit, = hits
        self.assertTrue(hit.ack.value['hit'])
        self.assertEqual(hit.request.payload['source']['facts']['target_player_count'], 1)
        self.assertEqual(before - x.a.state()['hp'][0], hit.ack.value['plan']['damage'])
        x.b.dispatch(raw)
        x.flush(3)
        self.assertEqual(before - x.a.state()['hp'][0], hit.ack.value['plan']['damage'])

    def test_pojun_pulse_player_damage_uses_selected_zhixiang_wuqu(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x = self.merge(14)
        select_knack(x, 44302, 18102100, owner=x.b)
        x.a.x = x.b.x + 500
        x.advance(.1)
        x.b.dispatch(request(POJUN, 1341, 0, actor=x.b.e.actor, direction=0.))
        visited=set()
        for yang,factor in ((3,1.08),(0,1.),(1,1.08)):
            x.b.call(lambda:x.b.effect.powers.update({10:(yang,3)}))
            hp=x.a.state()['hp'][0]
            x.advance(1.01)
            x.flush(3)
            pulse,=[job for job in x.service.transfers.jobs.values()
                    if job.request.key.startswith('pojun-field:') and job.request.key not in visited]
            visited.add(pulse.request.key)
            self.assertTrue(pulse.target_committed and pulse.ack.accepted,pulse.ack)
            source=pulse.request.payload['source']
            self.assertEqual(source['facts']['powers'][10][0],yang)
            self.assertEqual(source['career']['internal_attack_factor'],factor)
            damage=pulse.ack.value['plan']['damage']
            self.assertGreater(damage,0)
            self.assertEqual(x.a.state()['hp'][0],hp-damage)

    def ground(self, owner):
        def answer():
            terrain = owner.terrain
            for key, (_, query) in list(terrain.waiting.items()):
                if key in terrain.results:
                    continue
                self.assertTrue(terrain.receive(dict(query, kind='npc_height_result', points=[
                    dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']])))
        owner.call(answer)

    def npc(self, owner, offset):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        adapter = SimpleNamespace(x=SimpleNamespace(a=owner), assertTrue=self.assertTrue, assertEqual=self.assertEqual)
        return WujiAreaTests.spawn(adapter, ((owner.x + offset, 3000),), hp=1000000)['1']

    def capture_npc_numbers(self, owner):
        messages = []
        owner.call(lambda: owner.terrain.bind(messages.append))
        owner.call(owner.sample)
        return messages

    def assert_npc_pulse_numbers(self, x, owner, npc, skill, messages):
        from native_dungeon_packets import npc_damage_feedback
        actor, target = owner.e.actor, str(npc)
        expected = [hit for packet in x.sent[actor] if self.cast_packet(packet, 0x15f, skill)
                    for hit in npc_damage_feedback(packet, actor) if hit['target'] == target]
        self.assertEqual(len(expected), 1)
        observed = [(message['payload'].get('when_native_record_missing'), hit)
                    for message in messages if message['type'] == 'npc_damage_numbers'
                    for hit in message['payload']['hits'] if hit['target'] == target]
        self.assertEqual(observed, [(True, expected[0])])

    def test_pojun_pulse_counts_same_npc_and_player_in_original_range(self):
        x = self.merge(14)
        npc = self.npc(x.b, 200)
        damage_numbers = self.capture_npc_numbers(x.b)
        x.flush(2)
        x.b.dispatch(request(POJUN, 1340, 0, actor=x.b.e.actor, direction=0.))
        for _ in range(18):
            self.ground(x.b)
            x.advance(.1)
            if any(job.request.key.startswith('pojun-field:') for job in x.service.transfers.jobs.values()):
                break
        x.flush(3)
        pulses = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-field:')]
        self.assertEqual(len(pulses), 1, x.b.events[-15:])
        job, = pulses
        self.assertTrue(job.target_committed, job.ack)
        self.assertEqual(job.request.payload['source']['facts']['target_count'], 2)
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 1)
        self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'], 1.)
        npc_hp=x.b.state()['mobs']['mobs'][npc]['hp'][0]
        self.assertLess(npc_hp,1000000)
        player=job.ack.value['plan']
        self.assertEqual(self.pojun_pulse_rows(x,x.b,1340),[
            {npc:(1000000-npc_hp,npc_hp),x.a.e.actor:(player['damage'],player['new_hp'][0])}])
        self.assert_npc_pulse_numbers(x,x.b,npc,18150011,damage_numbers)

    def test_pojun_mixed_pulse_preserves_npc_feedback_when_peer_is_rejected(self):
        from native_player_combat_relation import Rejected
        x=self.merge(14)
        npc=self.npc(x.b,200)
        damage_numbers=self.capture_npc_numbers(x.b)
        x.flush(2)
        hp=x.a.state()['hp']
        x.b.dispatch(request(POJUN,1343,0,actor=x.b.e.actor,direction=0.))
        with patch.object(x.service.relations,'authorize',side_effect=Rejected('fixture peer changed relation')):
            for _ in range(18):
                self.ground(x.b)
                x.advance(.1)
                if any(self.cast_packet(p,0x15f,18150011) for p in x.sent[x.b.e.actor]):break
        npc_hp=x.b.state()['mobs']['mobs'][npc]['hp'][0]
        self.assertLess(npc_hp,1000000)
        self.assertEqual(x.a.state()['hp'],hp)
        self.assertFalse(x.service.transfers.jobs)
        self.assertEqual(self.pojun_pulse_rows(x,x.b,1343),[{npc:(1000000-npc_hp,npc_hp)}])
        self.assert_npc_pulse_numbers(x,x.b,npc,18150011,damage_numbers)

    def second_targets(self, evade=False, fail_once=False, *, original_input=False):
        x = self.merge(14)
        x.a.x = x.b.x + 750
        x.advance(.1)
        npc = self.npc(x.b, 850)
        x.flush(2)
        x.b.dispatch(request(POJUN, 1350, 0, actor=x.b.e.actor, direction=0.))
        x.advance(4.25)
        if evade:
            def evasive():
                entry=x.a.e;scope=x.a.c.player_combat.tx.binding.scope
                entry.state=entry.fresh_state(scope);entry.scope=scope
                entry.state['status'].setdefault('career_effect_leases',{})['fixture-evasion']=dict(
                    target=entry.actor,scope=scope,source=POJUN,kind='stats',until=x.now+10,
                    modifiers={'evasion_add':1000},generation=None)
            x.a.call(evasive)
            x.flush(2)
        before = x.a.state()['hp'][0]
        skill=POJUN_SECOND_SKILL if original_input else POJUN
        out=x.b.dispatch(request(skill,1351,x.a.e.actor,actor=x.b.e.actor,direction=0.))
        if original_input:self.assertTrue(any(self.cast_packet(p,0x15f,skill) for p in out))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-15:])
        before_npc=x.b.state()['mobs']['mobs'][npc]['hp']
        errors=[]
        commit=x.b.store._commit

        def source_commit(proposed):
            wave=x.b.c.player_combat.zhenwu_area
            if fail_once and not errors and wave is not None and wave.phase['flow']==1351 and wave.result is not None:
                errors.append(x.b.c.world_mobs.state['mobs'][npc]['hp'])
                raise OSError('test PoJun second source Store unavailable once')
            return commit(proposed)

        staged=None
        with patch.object(x.b.store,'_commit',source_commit):
            for _ in range(14):
                self.ground(x.b)
                x.advance(.1)
                wave=x.b.call(lambda:x.b.c.player_combat.zhenwu_area)
                if wave is not None and wave.phase['flow']==1351 and staged is None:
                    base,with_player=wave.batch,wave.with_hit
                    self.assertEqual(base.phase.math.damage_factor,1.)
                    self.assertEqual(with_player.phase.math.damage_factor,1.)
                    staged=base.quotes[0]['damage_plan']['new_hp'],with_player.quotes[0]['damage_plan']['new_hp']
        if fail_once:
            self.assertEqual(errors,[before_npc])
        x.flush(3)
        hits = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-second:')]
        self.assertEqual(len(hits), 1, x.b.events[-18:])
        job, = hits
        self.assertTrue(job.target_committed, job.ack)
        self.assertEqual(job.request.payload['source']['facts']['target_count'], 2)
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 1)
        self.assertEqual(job.request.payload['source']['career']['damage_factor'], 1.)
        original=job.request.payload['source']['caster']['skill_catalog']['nodes'][str(POJUN)]['fields']
        self.assertEqual(original,dict(m_eLifeDamageType=8,m_nLifeDamageValue=149,
            m_fLifeDamageFactor=.648589015007019,m_fLifeDamageParam=.8107362389564514,m_fGongLiDamageFactor=0.))
        self.assertIsNotNone(staged)
        return x,npc,before,job,staged

    def test_pojun_second_uses_one_player_for_damage_when_it_also_hits_an_npc(self):
        x,npc,before,job,(base,with_player)=self.second_targets(original_input=True)
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(x.a.state()['hp'][0], before)
        self.assertEqual(base,with_player)
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],base)

    def xiaoye_second_targets(self, *, evade=False, clipped=False, include_npc=False, fail_once=False, terminal=None,
                              original_input=False):
        from contextlib import nullcontext
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x=self.x=self.merge(14,source='a')
        enemy,ally=extra=DafaTests.xiaoye_enemies(self)
        x.b.x=x.a.x+700
        enemy.x=x.a.x+(1500 if original_input else 850)
        x.advance(.1,extra=extra)
        x.a.dispatch(request(POJUN,1370,0,actor=x.a.e.actor,direction=0.))
        x.advance(4.25,extra=extra)
        for _ in range(4):
            self.ground(x.a)
            x.advance(.1,extra=extra)
        self.assertIn(SECOND,x.a.state()['entry']['career_semantics']['0']['statuses'])
        if clipped:
            x.b.x=x.a.x+450
            x.advance(.01,extra=extra)
        if include_npc:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            npcs=WujiAreaTests.spawn(self,((x.a.x+760,3000),(x.a.x-1500,3000)))
            npc=npcs['1']
        if evade:
            def evasive():
                entry=enemy.e;scope=(*enemy.c.player_combat.tx.binding.scope[:3],0)
                entry.state=entry.fresh_state(scope);entry.scope=scope
                entry.state['status'].setdefault('career_effect_leases',{})['fixture-evasion']=dict(
                    target=entry.actor,scope=scope,source=POJUN,kind='stats',until=x.now+10,
                    modifiers={'evasion_add':1000},generation=None)
            enemy.call(evasive)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(42))
        x.flush(3,extra=extra)
        before={owner.e.actor:owner.state()['hp'][0] for owner in (x.b,enemy,ally)}
        rank_before=x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total)
        skill=POJUN_SECOND_SKILL if original_input else POJUN
        raw=request(skill,1371,enemy.e.actor if clipped else x.b.e.actor,actor=x.a.e.actor,direction=0.)
        out=x.a.dispatch(raw)
        if original_input:self.assertTrue(any(self.cast_packet(p,0x15f,skill) for p in out),x.a.events[-12:])
        x.flush(2,extra=extra)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-9:])
        failures=[]
        commit=enemy.store._commit
        def fail_first_damage(draft):
            if not failures and draft.powers[0][0]<enemy.store.state.powers[0][0]:
                failures.append(enemy.store.state.powers[0][0])
                raise OSError('破军二段第二受方首次写盘失败')
            commit(draft)
        import native_dungeon_tangxuanling_motion as terrain_limit
        def clip(owner,physical,wire):
            return tuple(physical[:2]),tuple(wire[:2])
        with (patch.object(terrain_limit,'constrain',side_effect=clip) if clipped else nullcontext(),
              patch.object(enemy.store,'_commit',side_effect=fail_first_damage) if fail_once else nullcontext()):
            for _ in range(18):
                self.ground(x.a)
                x.advance(.1,extra=extra)
                if terminal is not None:
                    pending=[job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-second:')]
                    if len(pending)==2 and all(job.contact_verified and job.ack.value['hit'] for job in pending):
                        self.assertTrue(all(owner.call(lambda:owner.c.player_combat.tx.pojun_contact is not None)
                                            for owner in (x.b,enemy)))
                        if terminal=='disconnect':
                            x.a.close()
                        else:
                            wave=x.a.call(lambda:x.a.c.player_combat.zhenwu_area)
                            base,=wave.batch.quotes
                            x.now=max(job.request.deadline for job in pending)+.01
                            for owner in (x.a,x.b,*extra):owner.call(owner.sample)
                            x.flush(6,extra=extra)
                            hits=[d for name,d in x.a.events if name=='world_mob_hit' and d['spell']==POJUN]
                            self.assertEqual([(d['actor'],d['damage']) for d in hits],
                                             [(npc,base['damage_plan']['damage'])])
                        for owner in (x.b,enemy,ally):
                            owner.pump()
                            self.assertEqual(owner.state()['hp'][0],before[owner.e.actor])
                            self.assertIsNone(owner.call(lambda:owner.c.player_combat.tx.pojun_contact))
                        return
        self.assertIsNone(terminal,'原接触未到达测试设定的结束点')
        x.flush(4,extra=extra)
        jobs=[job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-second:')]
        contacts=[job for job in jobs if job.request.key.endswith(':contact')]
        applied=[job for job in jobs if not job.request.key.endswith(':contact')]
        expected_contacts={x.b.e.actor} if clipped else {x.b.e.actor,enemy.e.actor}
        self.assertEqual({j.request.target.actor for j in contacts},expected_contacts,x.a.events[-12:])
        self.assertTrue(all(j.contact_verified and not j.target_committed and j.ack.accepted for j in contacts))
        expected={x.b.e.actor} if evade or clipped else {x.b.e.actor,enemy.e.actor}
        self.assertEqual({j.request.target.actor for j in contacts if j.ack.value['hit']},expected)
        self.assertEqual({j.request.target.actor for j in applied},expected,x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in applied))
        count=len(expected)+int(include_npc)
        for job in applied:
            self.assertEqual(job.request.payload['source']['facts']['target_count'],count)
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'],len(expected))
            self.assertEqual(job.request.payload['source']['career']['damage_factor'],1.1 if len(expected)==2 else 1.)
        for owner in (x.b,enemy,ally):
            loss=sum(j.ack.value['plan']['damage'] for j in applied if j.request.target.actor==owner.e.actor)
            self.assertEqual(owner.state()['hp'][0],before[owner.e.actor]-loss)
        npc_damage=0
        if include_npc:
            hits=[data for name,data in x.a.events if name=='world_mob_hit' and data['spell']==POJUN]
            hit,=hits
            self.assertEqual(hit['actor'],npc)
            self.assertGreater(hit['damage'],0)
            npc_damage=hit['damage']
        self.assertEqual(x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total)-rank_before,
                         sum(j.ack.value['plan']['damage'] for j in applied)+npc_damage)
        if fail_once:self.assertEqual(failures,[before[enemy.e.actor]])
        x.a.dispatch(raw);x.flush(3,extra=extra)
        self.assertEqual(len([j for j in x.service.transfers.jobs.values() if j.request.key.startswith('pojun-second:')]),len(jobs))
        self.assertTrue(all(owner.call(lambda:owner.c.player_combat.tx.pojun_contact is None) for owner in (x.b,enemy,ally)))

    def test_xiaoye_pojun_second_uses_one_shared_count_for_two_hits(self):
        self.xiaoye_second_targets(fail_once=True)

    def test_xiaoye_pojun_second_does_not_boost_the_other_enemy_if_one_misses(self):
        self.xiaoye_second_targets(evade=True)

    def test_xiaoye_pojun_second_counts_two_players_when_it_also_hits_an_npc(self):
        from native_career_phase_bridge import quote_player
        from native_dungeon_packets import _cast_layout
        npc_quotes=[]

        def capture(*args,**kwargs):
            plan=quote_player(*args,**kwargs)
            facts=kwargs['context']
            if kwargs['root']==POJUN and facts['flow']==1371:
                npc_quotes.append((facts['target_player_count'],kwargs['career_modifiers'].damage_factor,plan['damage']))
            return plan

        with patch('native_career_phase_bridge.quote_player',side_effect=capture):
            self.xiaoye_second_targets(include_npc=True,original_input=True)
        self.assertEqual({(n,factor) for n,factor,_ in npc_quotes},{(0,1.),(2,1.1)})
        final,=[d['damage'] for event,d in self.x.a.events if event=='world_mob_hit' and d['spell']==POJUN]
        self.assertEqual(npc_quotes[-1],(2,1.1,final))
        actor=self.x.a.e.actor
        casts=[]
        for p in self.x.sent[actor]:
            if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[16:24],'big')==actor:
                flow,routine=struct.unpack_from('>HH',p,33+8*p[32])
                if flow==1371:casts.append((p,routine,_cast_layout(p)[3]))
        default,=[p for p,routine,tags in casts if routine==0x101 and tags.count(31)==1]
        self.assertEqual(int.from_bytes(default[12:16],'big'),POJUN_SECOND_SKILL)
        self.assertEqual(sum(tags.count(31) for p,routine,tags in casts),1)

    def test_league_pojun_second_excludes_guarded_tower_from_player_bonus(self):
        x = self.merge(14, source='a')
        ally, _, tower, actor = x.prepare_league_tower(covered=True)
        for owner, dx, dy in ((x.a, -760, 0), (x.b, -60, 0), (ally, -40, 100)):
            owner.x, owner.y = tower.x + dx, tower.y + dy
        x.advance(.1, extra=(ally,))
        x.a.dispatch(request(POJUN, 1370, 0, actor=x.a.e.actor, direction=0.))
        x.advance(4.25, extra=(ally,))
        self.assertIn(SECOND, x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.a.call(lambda: x.a.c.world_mobs.rng.seed(42))
        before = x.a.state()['mobs']['mobs'][actor]
        player_hp, ally_hp = x.b.state()['hp'][0], ally.state()['hp'][0]
        events_before_second = len(x.a.events)
        out=x.a.dispatch(request(POJUN_SECOND_SKILL,1371,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        self.assertTrue(any(self.cast_packet(p,0x15f,POJUN_SECOND_SKILL) for p in out),x.a.events[-12:])
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
        for _ in range(18):
            self.ground(x.a)
            x.advance(.1, extra=(ally,))
        x.flush(4, extra=(ally,))

        hit, = [data for name, data in x.a.events[events_before_second:]
                if name == 'world_mob_hit' and data['spell'] == POJUN and data['actor'] == actor]
        self.assertEqual(hit['damage'], 0)
        after = x.a.state()['mobs']['mobs'][actor]
        self.assertEqual(after['hp'], (tower.hp, tower.hp))
        self.assertEqual(after['dingli'], before['dingli'])
        applied, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('pojun-second:')
                    and not job.request.key.endswith(':contact')]
        self.assertTrue(applied.target_committed and applied.ack.accepted and applied.ack.value['hit'])
        self.assertEqual(applied.request.target.actor, x.b.e.actor)
        self.assertEqual(x.b.state()['hp'][0], player_hp - applied.ack.value['plan']['damage'])
        self.assertEqual(ally.state()['hp'][0], ally_hp)
        self.assertEqual(applied.request.payload['source']['facts']['target_count'], 2)
        self.assertEqual(applied.request.payload['source']['facts']['target_player_count'], 1)
        self.assertEqual(applied.request.payload['source']['career']['damage_factor'], 1.)

    def test_xiaoye_pojun_second_excludes_aimed_enemy_outside_clipped_path(self):
        self.xiaoye_second_targets(clipped=True)

    def test_xiaoye_pojun_second_disconnect_releases_quoted_receivers(self):
        self.xiaoye_second_targets(terminal='disconnect')

    def test_xiaoye_pojun_second_expired_contacts_preserve_base_npc_hit(self):
        self.xiaoye_second_targets(include_npc=True,terminal='expiry')

    def test_pojun_second_counts_player_only_inside_clipped_path(self):
        import native_dungeon_tangxuanling_motion as terrain_limit

        def clip(owner, physical, wire):
            return tuple(physical[:2]), tuple(wire[:2])

        for offset in (450, 750):
            with self.subTest(offset=offset):
                x = self.merge(14)
                x.a.x = x.b.x + 750
                x.advance(.1)
                x.b.dispatch(request(POJUN, 1392, 0, actor=x.b.e.actor, direction=0.))
                x.advance(4.25)
                x.a.x = x.b.x + offset
                npc = self.npc(x.b, 250)
                x.advance(.1)
                hp = x.a.state()['hp']
                x.b.dispatch(request(POJUN, 1393, x.a.e.actor, actor=x.b.e.actor, direction=0.))
                with patch.object(terrain_limit, 'constrain', side_effect=clip):
                    for _ in range(10):
                        self.ground(x.b)
                        x.advance(.1)
                    x.flush(3)
                second = [j for j in x.service.transfers.jobs.values() if j.request.key.startswith('pojun-second:')]
                self.assertLess(x.b.state()['mobs']['mobs'][npc]['hp'][0], 1000000)
                if offset == 450:
                    job, = second
                    self.assertTrue(job.target_committed and job.ack.value['hit'])
                    self.assertEqual(job.request.payload['source']['facts']['target_count'], 2)
                    self.assertLess(x.a.state()['hp'][0], hp[0])
                else:
                    self.assertFalse(second)
                    self.assertEqual(x.a.state()['hp'], hp)

    def test_pojun_second_does_not_boost_npc_damage_when_player_misses(self):
        x,npc,before,job,(base,with_player)=self.second_targets(evade=True)
        self.assertFalse(job.ack.value['hit'])
        self.assertEqual(x.a.state()['hp'][0],before)
        self.assertEqual(base,with_player)
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],base)

    def test_pojun_second_retries_local_store_without_repeating_player_damage(self):
        x,npc,before,job,(base,_)=self.second_targets(fail_once=True)
        self.assertTrue(job.ack.value['hit'])
        self.assertEqual(x.a.state()['hp'][0],before-job.ack.value['plan']['damage'])
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],base)

    def pending_second(self):
        x=self.merge(14)
        x.a.x=x.b.x+750
        x.advance(.1)
        npc=self.npc(x.b,850)
        x.flush(2)
        x.b.dispatch(request(POJUN,1350,0,actor=x.b.e.actor,direction=0.))
        x.advance(4.25)
        raw=request(POJUN,1351,x.a.e.actor,actor=x.b.e.actor,direction=0.)
        x.b.dispatch(raw)
        for _ in range(24):
            self.ground(x.b)
            x.now+=.1
            for owner in (x.a,x.b):owner.call(owner.sample)
            x.a.call(lambda:x.a.c.fashion_youyu.publish_current())
            x.b.pump()
            jobs=[j for j in x.service.transfers.jobs.values()if j.request.key.startswith('pojun-second:')]
            if jobs:break
        self.assertEqual(len(jobs),1,x.b.events[-12:])
        job,=jobs
        self.assertEqual(job.status,'pending')
        wave=x.b.call(lambda:x.b.c.player_combat.zhenwu_area)
        motion=x.b.call(lambda:next(row['prepared'] for row in x.b.e._career_motion_bridge.rows.values()
                                     if row['pending'].phase is wave.phase))
        return x,npc,raw,wave,motion,job

    def test_pojun_second_finishes_original_npc_hit_after_late_player_commit(self):
        x,npc,raw,wave,motion,job=self.pending_second()
        before_npc=x.b.state()['mobs']['mobs'][npc]['hp']
        before_player=x.a.state()['hp'][0]
        entered=threading.Event()
        release=threading.Event()
        commit_target=x.a.store._commit

        def slow_target(draft):
            entered.set()
            if not release.wait(25):raise TimeoutError('测试没有释放真人受方写盘')
            return commit_target(draft)

        with patch.object(x.a.store,'_commit',slow_target),ThreadPoolExecutor(1) as pool:
            future=pool.submit(x.a.pump)
            try:
                self.assertTrue(entered.wait(15),(job.status,job.ack))
                x.now=max(wave.phase['expires'],motion.proposal.job.commit_deadline)+.01
                x.b.call(x.b.sample)
                x.b.call(lambda:x.b.c.fashion_youyu.publish_current())
                self.assertEqual(x.b.call(lambda:x.b.e.authorize(motion.raw)),None)
                self.assertEqual(job.status,'target_committing')
                self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],before_npc)
            finally:release.set()
            future.result(timeout=25)

        errors=[]
        commit_source=x.b.store._commit

        def retry_source(draft):
            pending=x.b.c.player_combat.zhenwu_area
            if not errors and pending is not None and pending.phase is wave.phase and pending.result is not None:
                errors.append(x.b.c.world_mobs.state['mobs'][npc]['hp'])
                raise OSError('测试破军迟到回执后源方首次写盘失败')
            return commit_source(draft)

        for owner in (x.a,x.b):owner.call(owner.sample)
        with patch.object(x.b.store,'_commit',retry_source):
            x.flush(3)
            self.assertEqual(errors,[before_npc])
            self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],before_npc)
            self.assertIsNone(x.b.call(lambda:x.b.e.authorize(motion.raw)))
            x.advance(.31)
            x.flush(3)
        self.assertTrue(job.target_committed and job.ack.value['hit'],job.ack)
        self.assertEqual(x.a.state()['hp'][0],before_player-job.ack.value['plan']['damage'])
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],wave.with_hit.quotes[0]['damage_plan']['new_hp'])
        self.assertTrue(wave.phase.get('done'))
        self.assertIsNone(x.b.call(lambda:x.b.e.authorize(motion.raw)))
        after=(x.a.state()['hp'],x.b.state()['mobs']['mobs'][npc]['hp'])
        x.b.dispatch(raw)
        x.flush(3)
        self.assertEqual((x.a.state()['hp'],x.b.state()['mobs']['mobs'][npc]['hp']),after)

    def test_pojun_second_keeps_base_npc_hit_when_player_expires_before_store(self):
        x,npc,_,wave,motion,job=self.pending_second()
        before=x.a.state()['hp']
        x.now=max(wave.phase['expires'],motion.proposal.job.commit_deadline)+.01
        for owner in (x.a,x.b):owner.call(owner.sample)
        x.flush(4)
        self.assertEqual(job.status,'settled')
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertEqual(x.a.state()['hp'],before)
        self.assertTrue(wave.phase.get('done'))
        self.assertEqual(x.b.state()['mobs']['mobs'][npc]['hp'],wave.batch.quotes[0]['damage_plan']['new_hp'])
        self.assertIsNone(x.b.call(lambda:x.b.e.authorize(motion.raw)))

    def test_ruoshui_blocks_original_pojun_field_end_knockup(self):
        x = self.merge(14)
        a, b = x.a, x.b
        a.call(lambda: setattr(a, 'x', b.x - 1100))
        x.advance(.03)
        b.dispatch(request(POJUN, 1331, 0, actor=b.e.actor, direction=0.))
        x.flush(3)
        field = b.state()['entry']['career_semantics']['0']['statuses'][FIELD]
        x.advance(field['until'] - x.now - .3)
        a.dispatch(request(18110001, 1332, 0, actor=a.e.actor, direction=0.))
        self.assertTrue(a.call(lambda: a.e.last_result['accepted']))
        guard = a.state()['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        a.call(lambda: setattr(a, 'x', b.x - 300))
        x.advance(.05)
        x.advance(field['until'] - x.now + .03)
        x.flush(4)
        statuses = b.state()['entry']['career_semantics']['0']['statuses']
        self.assertNotIn(FIELD, statuses)
        self.assertIn(SECOND, statuses)
        self.assertLess(x.now, guard['until'])
        self.assertNotIn('1004', a.state()['entry']['buffs'].get(str(a.e.actor), {}))
        self.assertNotIn('knockup', a.state()['entry']['status'].get('player_control_layers', {}))

    def test_pojun_suppresses_nearby_peer_then_knocks_up_on_field_end(self):
        x, _ = self.escape(14, POJUN)
        x.advance(.41)
        x.flush(3)
        lock = x.a.state()['entry']['status']['player_control_layers']['suppression']
        self.assertEqual(lock['source'], POJUN)
        x.advance(3.8)
        x.flush(3)
        lock = x.a.state()['entry']['status']['player_control_layers']['knockup']
        self.assertEqual((lock['source'], lock['buff_serial'] is not None), (POJUN, True))

    def test_shouzhong_second_is_allowed_without_interrupting_pojun(self):
        from native_career_daquying_request import SHOUZHONG, SHOUZHONG_SECOND

        for spell in (SHOUZHONG_SECOND, SHOUZHONG):
            with self.subTest(spell=spell):
                x = self.merge(14)
                a, b = x.a, x.b
                b.dispatch(request(SHOUZHONG, 1321, 0, actor=b.e.actor, direction=0.))
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-12:])
                x.advance(2.6)
                b.dispatch(request(POJUN, 1322, 0, actor=b.e.actor, direction=0.))
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-12:])
                x.advance(.41)
                x.flush(3)
                before = b.state()['entry']['career_semantics']['0']['statuses']
                field = before[FIELD]
                self.assertGreater(before['shouzhong_array']['ready_at'], x.now)
                generation = b.call(lambda: b.e.generation)
                hp = a.state()['hp'][0]
                b.dispatch(request(spell, 1323, 0, actor=b.e.actor, direction=0.))
                self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-12:])
                self.assertEqual(b.call(lambda: b.e.generation), generation + 1)
                statuses = b.state()['entry']['career_semantics']['0']['statuses']
                self.assertEqual(statuses[FIELD], field)
                self.assertNotIn(SECOND, statuses)
                self.assertAlmostEqual(statuses['shouzhong_array']['ready_at'], x.now)
                self.assertTrue(statuses['shouzhong_array']['visual_ready'])
                x.advance(1.2)
                x.flush(3)
                self.assertLess(a.state()['hp'][0], hp)
                self.assertIn(FIELD, b.state()['entry']['career_semantics']['0']['statuses'])
                self.assertNotIn('knockup', a.state()['entry']['status']['player_control_layers'])
                x.advance(field['until'] - x.now + .31)
                x.flush(3)
                self.assertIn(SECOND, b.state()['entry']['career_semantics']['0']['statuses'])
                self.assertEqual(a.state()['entry']['status']['player_control_layers']['knockup']['source'],
                    POJUN)

    def test_pojun_control_excludes_player_401_cm_from_center(self):
        x, _ = self.escape(14, POJUN, distance=401)
        x.advance(.41)
        x.flush(3)
        self.assertFalse(x.a.state()['entry']['status'].get('player_control_layers', {}))
        x.advance(3.8)
        x.flush(3)
        self.assertFalse(x.a.state()['entry']['status'].get('player_control_layers', {}))

    def test_pojun_pulls_real_peer_from_outside_the_near_control_radius(self):
        x, _ = self.escape(14, POJUN, distance=500)
        x.advance(.41)
        x.flush(3)
        def answer():
            job = x.a.c.player_combat.zhenwu_gather
            self.assertIsNotNone(job)
            self.assertEqual(job.root, POJUN)
            self.assertIsNotNone(job.ticket)
            query = x.a.terrain.waiting[job.ticket][1]
            self.assertEqual((job.points[-1]['x'], job.points[-1]['y']), (x.b.x, x.b.y))
            self.assertTrue(x.a.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']])))
        x.a.call(answer)
        x.flush(2)
        self.assertTrue(any(name == 'player_pojun_gather_issued' and data['endpoint'][:2] == (x.b.x, x.b.y)
                            for name, data in x.a.events))
        self.assertFalse(x.a.state()['entry']['status'].get('player_control_layers', {}))
        x.advance(3.8)
        x.flush(3)
        self.assertFalse(x.a.state()['entry']['status'].get('player_control_layers', {}))

    def test_both_variants_escape_actual_wuqu_suppression(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        for serial, root in ((1, QISHA), (14, POJUN)):
            with self.subTest(root=root):
                x = self.merge(serial)
                select_knack(x, 44102, 18112100)
                x.a.dispatch(request(18112101, 1330, 0, actor=x.a.e.actor, direction=0.))
                x.advance(2.0)
                x.flush(3)
                self.assertIn('suppression', x.b.state()['entry']['status'].get('player_control_layers', {}))
                x.b.dispatch(request(root, 1331, 0, actor=x.b.e.actor, direction=0.))
                self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-12:])
                self.assertNotIn('suppression', x.b.state()['entry']['status'].get('player_control_layers', {}))

class ZhenwuFieldIncomingTests(unittest.TestCase):
    def hit_at_field_end(self, root, serial, field, *, moved=False):
        from native_player_combat_skills import HEGUANG

        if serial is None:
            x = fixture.PlayerCombatSessionTests()
            x.setUp()
            self.addCleanup(x.doCleanups)
            x.duel()
        else:
            x = ZhenwuFusionPlayerTests.merge(self, serial)
        x.a.call(lambda: setattr(x.a, 'x', x.b.x - 750))
        x.advance(.03)
        x.b.dispatch(request(root, 9410, 0, actor=x.b.e.actor))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        area = x.b.state()['entry']['career_semantics']['0']['statuses'][field]
        end = area['until']
        if root == 18109501:
            x.b.call(lambda: setattr(x.b, 'x', x.b.x + 450))
        x.advance(end - x.now - .28)
        x.b.call(lambda: x.b.effect.powers.update({3: (1, x.b.effect.powers[3][1])}))
        hp = x.b.state()['hp'][0]
        x.a.dispatch(request(HEGUANG, 9411, x.b.e.actor, actor=x.a.e.actor))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        x.a.pump()
        job, = (j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow'] == 9411)
        self.assertFalse(job.target_committed)
        self.assertLess(x.now, end)
        self.assertIn(field, x.b.state()['entry']['career_semantics']['0']['statuses'])

        if moved:
            x.b.call(lambda: setattr(x.b, 'x', x.b.x + 11))
            end = x.now = x.now + .005
        else:
            x.now = end + .005
        # Deliver the paid hit before the receiver has polled the field tick.
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.b.pump()
        x.a.pump()
        x.flush(5)
        self.assertTrue(job.ack and job.ack.accepted, job.ack)
        self.assertTrue(job.target_committed)
        plan = job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertEqual(plan['expected_dingli'][0], 1)
        self.assertEqual(plan['new_dingli'][0], 0)

        if moved:
            # Returning to the center cannot restore a field already left.
            x.b.call(lambda: setattr(x.b, 'x', x.b.x - 11))
        x.advance(.32)
        state = x.b.state()['entry']
        statuses = state['career_semantics']['0']['statuses']
        self.assertNotIn(field, statuses)
        if serial is not None:
            self.assertEqual(statuses[SECOND]['cast_key'], area['cast_key'])
            self.assertAlmostEqual(statuses[SECOND]['until'], end + 5.)
            self.assertNotIn(f'daquying:{root}', state['status']['career_effect_leases'])
        elif root == 18106001:
            self.assertEqual(statuses['liyuan_finished']['cast_key'], area['cast_key'])

    def test_same_incoming_hit_succeeds_as_fields_expire(self):
        for root, serial, field in ((18106001, None, 'liyuan_area'), (18109501, None, 'shouzhong_array'),
                                    (QISHA, 1, FIELD), (POJUN, 14, FIELD)):
            with self.subTest(root=root):
                self.hit_at_field_end(root, serial, field)
                self.doCleanups()

    def test_same_incoming_hit_succeeds_as_caster_leaves_fusion_field(self):
        for root, serial in ((QISHA, 1), (POJUN, 14)):
            with self.subTest(root=root):
                self.hit_at_field_end(root, serial, FIELD, moved=True)
                self.doCleanups()
