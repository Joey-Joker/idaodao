"""伤害反馈交互回归：纯报价与原客户端解码器，不启动客户端或读写存档。"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]

from emulate_empty_actor import CPU, OUTPUT
from native_items import response
from native_dungeon_packets import (append_damage_feedback, build_npc_attack,
                                    build_unit_dead, build_unit_powers)
from native_combat_effect_pipeline import quote, validate, committed
from native_dungeon_damage import Combatant, CombatStats, POLICY, quote_player_attack
from native_wudu_bianfu import BianfuShield, ENTRY
from skill_protocol import build_cast_visual_probe

PLAYER = 0x10000034FA033
NPC = 0x2000000000123
NPC2 = NPC + 1
SCOPE = (PLAYER, 10001, 'feedback-regression', 0)


class FeedbackInteractionRegressionTests(unittest.TestCase):
    def visual(self, **kwargs):
        return build_cast_visual_probe(70001, PLAYER, 9, routine=257, **kwargs)

    def decoded_feedback(self, packet):
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), 0x15f, 0x15f))
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3befef0), (0, len(packet) - 12))
        actors = [cpu.read(OUTPUT + 4, 8), cpu.read(OUTPUT + 12, 8)]
        actors += [cpu.read(OUTPUT + 0x15 + i * 8, 8)
                   for i in range(cpu.read(OUTPUT + 0x14, 1))]
        rows, kills, tags = [], [], []
        for i in range(cpu.read(OUTPUT + 0x219, 1)):
            off = OUTPUT + 0x21a + i * 0x111
            tag = cpu.read(off, 1)
            tags.append(tag)
            if tag == 37:
                self.assertEqual((cpu.read(off + 2, 1), cpu.read(off + 3, 1)), (1, 0))
                self.assertEqual((cpu.read(off + 8, 4), cpu.read(off + 12, 4)), (0, 0))
                rows.append((actors[cpu.read(off + 1, 1)], cpu.read(off + 4, 4),
                             cpu.read(off + 17, 4), cpu.read(off + 16, 1)))
            elif tag == 13:
                kills.append(actors[cpu.read(off + 1, 1)])
        return rows, kills, tags, actors

    def death_decorated_visual(self):
        packet = self.visual(target=NPC)
        # 已验证的原 union13：目标索引2；一个事件，装饰尾保持原样。
        return response(0x15f, packet[12:45] + bytes((1, 13, 2)) + packet[-8:])

    def test_existing_death_cannot_precede_surviving_hp_feedback(self):
        packet = self.death_decorated_visual()
        self.assertEqual(self.decoded_feedback(packet)[1:3], ([NPC], [13]))
        with self.assertRaisesRegex(ValueError, 'already carries.*death'):
            append_damage_feedback(packet, [(NPC, 25, 75, 0)])

    def test_existing_death_cannot_be_emitted_twice_for_same_target(self):
        with self.assertRaisesRegex(ValueError, 'already carries.*death'):
            append_damage_feedback(self.death_decorated_visual(), [(NPC, 25, 0, 0)])

    def test_applied_player_damage_and_critical_match_original_wire(self):
        for flat, hp, critical in ((25, 100, 0), (125, 100, 0), (25, 100, 1)):
            with self.subTest(flat=flat, hp=hp, critical=critical):
                catalog = dict(nodes={'70001': dict(
                    fields=dict(m_eLifeDamageType=6, m_nLifeDamageValue=flat,
                                m_fLifeDamageFactor=0, m_fGongLiDamageFactor=0),
                    selection=dict(distanceMin=0, distanceMax=500, range=500),
                    declared_subskills=[], has_logic=False, functions={})})
                source = Combatant(PLAYER, 'player', 100, 100, level=10,
                                   stats=CombatStats(crit_rate=critical, crit_damage=2))
                target = Combatant(NPC, 'npc', hp, hp, dingli=100, max_dingli=100,
                                   level=10, position=(100, 0, 0, 0))
                plan = quote_player_attack(70001, source, target, policy=POLICY,
                                           catalog_data=catalog, rng=lambda: .5)
                amount = min(hp, flat * (2 if critical else 1))
                self.assertEqual(plan['damage'], amount)
                self.assertEqual(plan['new_hp'], (hp - amount, hp))
                packet = append_damage_feedback(self.visual(),
                    [(NPC, plan['damage'], plan['new_hp'][0], critical)],
                    caster=PLAYER, skill_id=70001, request_flow=9)
                rows, kills, tags, _ = self.decoded_feedback(packet)
                self.assertEqual(rows, [(NPC, amount, hp - amount, critical)])
                self.assertEqual(kills, [NPC] if amount == hp else [])
                self.assertEqual(tags, [37, 13] if amount == hp else [37])

    def test_multiple_targets_keep_original_rids_and_row_order(self):
        packet = self.visual(targets=(NPC2, NPC), caster_direction=1.25)
        result = append_damage_feedback(packet, [(NPC, 40, 60, 1), (NPC2, 50, 0, 0)])
        rows, kills, tags, actors = self.decoded_feedback(result)
        self.assertEqual(actors, [PLAYER, 0, NPC2, NPC])
        self.assertEqual(rows, [(NPC, 40, 60, 1), (NPC2, 50, 0, 0)])
        self.assertEqual(kills, [NPC2])
        self.assertEqual(tags, [36, 37, 37, 13])
        self.assertEqual(result[12:32], packet[12:32])
        self.assertEqual(result[49:53], packet[49:53])
        self.assertEqual(result[54:61], packet[54:61])
        self.assertEqual(result[-8:], packet[-8:])

    def test_caster_and_cooperator_slots_do_not_shift_existing_target(self):
        packet = bytearray(self.visual(target=NPC))
        struct.pack_into('>Q', packet, 24, NPC2)
        rows = [(NPC2, 5, 95, 0), (NPC, 10, 90, 1), (PLAYER, 3, 97, 0)]
        decoded, kills, tags, actors = self.decoded_feedback(
            append_damage_feedback(bytes(packet), rows))
        self.assertEqual(decoded, rows)
        self.assertEqual(actors, [PLAYER, NPC2, NPC])
        self.assertEqual((kills, tags), ([], [37, 37, 37]))

    def test_npc_visual_power_and_death_use_same_target_and_absolute_hp(self):
        visual, power = build_npc_attack(70001, NPC, 9, routine=257, direction=.5,
            target=PLAYER, damage=25, current_hp=0, maximum_hp=100, critical=1)
        rows, kills, tags, _ = self.decoded_feedback(visual)
        self.assertEqual(rows, [(PLAYER, 25, 0, 1)])
        self.assertEqual((kills, tags), ([PLAYER], [36, 37, 13]))
        cpu = CPU(power[12:])
        self.assertEqual(cpu.run(0x3ade570), (0, len(power) - 12))
        self.assertEqual((cpu.read(OUTPUT, 8), cpu.read(OUTPUT + 16, 4),
                          cpu.read(OUTPUT + 20, 4)), (PLAYER, 0, 100))
        dead = build_unit_dead(PLAYER, timestamp=123)
        cpu = CPU(dead[12:])
        self.assertEqual(cpu.run(0x38f5fd0), (0, len(dead) - 12))
        self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT + 4, 8)), (123, PLAYER))

    def test_zero_damage_cannot_fabricate_hit_or_kill(self):
        packet = self.visual(target=NPC)
        for hp in (0, 100):
            with self.subTest(hp=hp), self.assertRaises(ValueError):
                append_damage_feedback(packet, [(NPC, 0, hp, 0)])
        self.assertEqual(self.decoded_feedback(packet)[:3], ([], [], []))

    def test_shield_absorption_keeps_hp_and_has_no_damage_or_death_feedback(self):
        powers = {0: (80, 100), 9: (100, 100)}
        shield = BianfuShield(PLAYER, clock=lambda: 100.)
        shield.commit(shield.quote_open(SCOPE, 1, dict(id=5, skills=[ENTRY]), powers), powers)
        before = shield.state
        plan = quote(SCOPE, 'feedback:shield', 30, powers, (shield,))
        self.assertEqual((plan.feedback_damage, plan.damage_remaining, plan.hp_after),
                         (0, 0, (80, 100)))
        self.assertFalse(plan.killed)
        self.assertEqual(shield.state, before)
        validate(plan, SCOPE, powers)
        committed(plan)
        self.assertEqual(powers, {0: (80, 100), 9: (100, 100)})
        power = build_unit_powers(PLAYER, powers={**powers, **plan.power_changes()})
        cpu = CPU(power[12:])
        self.assertEqual(cpu.run(0x3ade570), (0, len(power) - 12))
        self.assertEqual(cpu.read(OUTPUT + 16, 4), 80)
        self.assertEqual(self.decoded_feedback(self.visual())[:3], ([], [], []))

    def test_rebirth_feedback_keeps_positive_hp_without_false_death(self):
        from native_shenbing_advanced_qls import QlsController, PROPOSED_LOCAL_POLICY
        from shenbing_state import default_progress
        progress = default_progress()
        progress['rows'][15] = dict(level=8, zhiliao={}, zhuhun=0)
        progress['qls_enabled'] = 1
        god = QlsController(PLAYER, lambda: progress, policy=PROPOSED_LOCAL_POLICY,
                            clock=lambda: 100.)
        powers = {0: (20, 100), 1: (40, 100)}
        plan = quote(SCOPE, 'feedback:rebirth', 60, powers, (god,))
        self.assertEqual((plan.feedback_damage, plan.hp_after, plan.killed),
                         (60, (25, 100), False))
        visual, _ = build_npc_attack(70001, NPC, 9, routine=257, direction=.5,
            target=PLAYER, damage=plan.feedback_damage, current_hp=plan.hp_after[0],
            maximum_hp=plan.hp_after[1])
        self.assertEqual(self.decoded_feedback(visual)[:3],
                         ([(PLAYER, 60, 25, 0)], [], [36, 37]))

    def test_existing_hp_feedback_cannot_be_appended_again(self):
        packet = append_damage_feedback(self.visual(), [(NPC, 25, 75, 0)])
        with self.assertRaisesRegex(ValueError, 'already carries HP feedback'):
            append_damage_feedback(packet, [(NPC, 25, 50, 0)])


if __name__ == '__main__':
    unittest.main()
