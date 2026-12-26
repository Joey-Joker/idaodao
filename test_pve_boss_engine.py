"""Comprehensive verification tests for Phase B catalog + Phase A PvE Boss/Elite Engine."""
import os
import random
import unittest
from types import SimpleNamespace

import native_pve_boss_engine as eng
from native_dungeon_damage import CombatStats, Combatant, POLICY


class _DummyRuntime:
    def __init__(self, context, boss=None, document_mechanics=None, now=100.0):
        self.context = context
        self.boss = boss
        self.document_mechanics = document_mechanics
        self.attack_provider = None
        self.flow = 0
        self.player_last_roll_at = -1e9
        self._now = now
        self.events = []
        self.notices = []
        self.interrupted = 0

    def clock(self):
        return self._now

    def emit(self, name, **kw):
        self.events.append((name, kw))

    def _notice(self, text):
        self.notices.append(text)
        return [b'NOTICE:' + text.encode('utf-8')]

    def _interrupt_boss_stage(self, b, now):
        job = b.pop('battle_sequence', None)
        if job is None:
            return []
        self.interrupted += 1
        b['next_attack'] = max(now + 0.35, b.get('bianfu_control_until', 0.0))
        return [b'INTERRUPT']


def _make_combatants():
    npc_stats = CombatStats(external_attack=(2500, 3200), internal_attack=(1200, 1600),
                            external_defense=1000, internal_defense=800, hit_rate=1.0, crit_rate=0.15)
    player_stats = CombatStats(external_attack=(5000, 6000), internal_attack=(3000, 4000),
                               external_defense=2500, internal_defense=2000, hit_rate=1.0,
                               block_rate=0.2, crit_rate=0.35, crit_damage=1.8)
    npc = Combatant(0x0002000000000001, 'npc', 1000000, 1000000, 5000, 5000, 170, (0.0, 0.0, 0.0, 0), npc_stats)
    player = Combatant(0x0001000000000001, 'player', 300000, 300000, 2000, 2000, 170, (250.0, 0.0, 0.0, 0), player_stats)
    return npc, player


class TestPveBossEngine(unittest.TestCase):
    def setUp(self):
        self._old_env = os.environ.get('TD_PVE_BOSS_AI')
        os.environ['TD_PVE_BOSS_AI'] = '1'

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop('TD_PVE_BOSS_AI', None)
        else:
            os.environ['TD_PVE_BOSS_AI'] = self._old_env

    def test_01_unified_catalog_complete_across_all_modes(self):
        cat = eng.unified_catalog()
        self.assertIsNotNone(cat)
        self.assertEqual(len(cat['modes']['dungeons']), 235)
        self.assertEqual(len(cat['modes']['tianbofu']['bosses']), 95)
        self.assertEqual(len(cat['modes']['shensi']), 1277)
        self.assertEqual(len(cat['modes']['yulingong']), 231)
        self.assertEqual(len(cat['modes']['world_mobs']), 81)
        # Every single referenced skill must exist in catalog & build a clean damage node
        for sid_s, meta in cat['skills'].items():
            self.assertGreater(meta['behavior_id'], 0, f'skill {sid_s} missing behavior_id')
            node = eng.damage_node_for_skill(int(sid_s))
            self.assertIsNotNone(node)
            self.assertFalse(node['has_logic'])
            self.assertGreater(node['fields']['m_fLifeDamageFactor'], 0.0)

    def test_02_boss_super_armor_dingli_break_and_recovery(self):
        boss = {
            'actor': 0x0002000000000001,
            'row': {'boss_id': 1, 'template_id': 20257201, 'name': '云中君',
                    'original_definition': {'attributes': {'enumNpcType': 'ET_BOSS', 'nMAX_DINGLI': '5000'}}},
            'hp': (1000000, 1000000),
            'dingli': (5000, 5000),
            'physical': (0.0, 0.0, 0.0, 0),
            'aggro': True,
            'next_attack': 0.0,
            'skill_ready': {},
            'skill_index': 0,
        }
        rt = _DummyRuntime({'map_id': 202572}, boss=boss, now=100.0)
        # Spawn grants 2122 super-armor
        spawn_pkts = eng.init_unit(rt, boss, 100.0)
        self.assertTrue(spawn_pkts)
        self.assertTrue(boss['control_immune'])
        self.assertTrue(boss['super_armor'])
        self.assertTrue(boss['pve_bati_active'])

        # Start a telegraphed cast (299004 rectangle)
        meta = eng.skill_meta(299004)
        tel_pkts = eng.begin_telegraph(rt, boss, meta, (400.0, 0.0, 0.0, 0), 101.0)
        self.assertTrue(tel_pkts)
        self.assertIsNotNone(boss.get('battle_sequence'))
        self.assertGreater(boss['super_armor_until'], 102.0)

        # Player breaks Boss Dingli -> drops 2122, interrupts telegraph, opens 7s weak window!
        boss['dingli'] = (0, 5000)
        break_pkts = eng.tick_unit(rt, boss, 101.5)
        self.assertTrue(break_pkts)
        self.assertFalse(boss['control_immune'])
        self.assertFalse(boss['super_armor'])
        self.assertFalse(boss['pve_bati_active'])
        self.assertTrue(eng.is_weak(boss, 102.0))
        self.assertEqual(rt.interrupted, 1)
        self.assertIsNone(boss.get('battle_sequence'))
        self.assertTrue(any('破定破招' in n for n in rt.notices))

        # After 7s -> restores Dingli + re-applies 2122 super-armor + 15s weak CD
        rec_pkts = eng.tick_unit(rt, boss, 109.0)
        self.assertTrue(rec_pkts)
        self.assertFalse(eng.is_weak(boss, 109.0))
        self.assertEqual(boss['dingli'], (5000, 5000))
        self.assertTrue(boss['control_immune'])
        self.assertTrue(boss['super_armor'])
        self.assertTrue(boss['pve_bati_active'])

        # Breaking Dingli again during 15s CD must NOT stun-lock boss
        boss['dingli'] = (0, 5000)
        eng.tick_unit(rt, boss, 112.0)
        self.assertFalse(eng.is_weak(boss, 112.0))
        self.assertTrue(boss['control_immune'])

    def test_03_elite_dingli_linked_super_armor_and_windup_armor(self):
        elite = {
            'actor': 0x0002000000000099,
            'row': {'boss_id': 1, 'template_id': 2600001, 'name': '天波府精英',
                    'original_definition': {'attributes': {'enumNpcType': 'ET_ELITE', 'nMAX_DINGLI': '1200'}}},
            'hp': (50000, 50000),
            'dingli': (1200, 1200),
            'physical': (0.0, 0.0, 0.0, 0),
            'aggro': True,
            'next_attack': 0.0,
            'skill_ready': {},
            'skill_index': 0,
        }
        rt = _DummyRuntime({'map_id': 750000}, boss=elite, now=50.0)
        pkts = eng.init_unit(rt, elite, 50.0)
        self.assertTrue(pkts)
        self.assertTrue(elite['super_armor'])

        # Dingli broken -> immediately loses super-armor
        elite['dingli'] = (0, 1200)
        pkts = eng.tick_unit(rt, elite, 51.0)
        self.assertTrue(pkts)
        self.assertFalse(elite['super_armor'])
        self.assertFalse(elite['control_immune'])

        # After 10s -> recovers 60% dingli & re-engages super-armor
        pkts = eng.tick_unit(rt, elite, 62.0)
        self.assertTrue(pkts)
        self.assertEqual(elite['dingli'], (720, 1200))
        self.assertTrue(elite['super_armor'])

    def test_04_three_phase_active_skill_escalation(self):
        boss = {
            'actor': 0x0002000000000002,
            'row': {'boss_id': 1, 'template_id': 20257201, 'name': '云中君',
                    'original_definition': {'attributes': {'enumNpcType': 'ET_BOSS', 'nMAX_DINGLI': '5000'}}},
            'hp': (1000000, 1000000),
            'dingli': (5000, 5000),
            'physical': (0.0, 0.0, 0.0, 0),
            'aggro': True,
            'next_attack': 0.0,
            'skill_ready': {},
            'skill_index': 0,
        }
        rt = _DummyRuntime({'map_id': 202572}, boss=boss, now=10.0)
        eng.init_unit(rt, boss, 10.0)

        # P1 first cast -> basic; second cast (after 5s) -> P1 directional special (299004)!
        s1 = eng.select_next_skill(rt, boss, 250.0, 10.0)
        self.assertEqual(s1['role'], 'basic')
        eng.finish_unified_attack(boss, s1, 10.0)
        s2 = eng.select_next_skill(rt, boss, 250.0, 16.0)
        self.assertEqual(s2['skill_id'], 299004)
        self.assertEqual(s2['role'], 'directional')
        eng.finish_unified_attack(boss, s2, 16.0)

        # Drop HP to 65% -> enters P2 and forces immediate signature skill!
        boss['hp'] = (650000, 1000000)
        eng.tick_unit(rt, boss, 20.0)
        self.assertEqual(boss['pve_phase'], 2)
        self.assertTrue(boss['pve_force_special'])
        s3 = eng.select_next_skill(rt, boss, 250.0, 20.0)
        self.assertIn(s3['role'], ('ultimate', 'ring', 'directional'))

        # Drop HP to 30% -> enters P3!
        boss['hp'] = (300000, 1000000)
        eng.tick_unit(rt, boss, 30.0)
        self.assertEqual(boss['pve_phase'], 3)
        self.assertTrue(boss['pve_force_special'])

    def test_05_counterplay_geometry_jump_and_roll_dodges(self):
        boss = {
            'actor': 0x0002000000000003,
            'row': {'boss_id': 1, 'template_id': 20257201, 'name': '云中君'},
            'hp': (1000000, 1000000),
            'dingli': (5000, 5000),
            'physical': (0.0, 0.0, 0.0, 0),
        }
        rt = _DummyRuntime({'map_id': 202572}, boss=boss, now=100.0)

        # 1. Directional rectangle (299004 aimed along +X): standing in front -> hit; rolling to +Y side -> dodged!
        eng.begin_telegraph(rt, boss, eng.skill_meta(299004), (500.0, 0.0, 0.0, 0), 100.0)
        dodged_hit, _ = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (600.0, 0.0, 0.0, 0), 102.0)
        self.assertFalse(dodged_hit)
        dodged_side, reason = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (500.0, 900.0, 0.0, 0), 102.0)
        self.assertTrue(dodged_side)
        self.assertEqual(reason, 'outside_directional')

        # 2. Ring wave (299035): in ring band (1500cm) -> hit; inner safe circle (200cm) -> dodged!
        eng.begin_telegraph(rt, boss, eng.skill_meta(299035), (1500.0, 0.0, 0.0, 0), 110.0)
        dodged_band, _ = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (1500.0, 0.0, 0.0, 0), 112.0)
        self.assertFalse(dodged_band)
        dodged_inner, reason = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (200.0, 0.0, 0.0, 0), 112.0)
        self.assertTrue(dodged_inner)
        self.assertEqual(reason, 'ring_safe_zone')

        # 3. Circle AoE (298532): inside (400cm) -> hit; outside (1300cm) -> dodged!
        eng.begin_telegraph(rt, boss, eng.skill_meta(298532), (400.0, 0.0, 0.0, 0), 120.0)
        dodged_in, _ = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (400.0, 0.0, 0.0, 0), 122.0)
        self.assertFalse(dodged_in)
        dodged_out, reason = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (1300.0, 0.0, 0.0, 0), 122.0)
        self.assertTrue(dodged_out)
        self.assertEqual(reason, 'outside_circle')

        # 4. Large Ultimate (299005): on ground -> hit; jumped (+250cm Z) -> jump_evade; rolled 0.3s ago -> roll_iframe!
        eng.begin_telegraph(rt, boss, eng.skill_meta(299005), (500.0, 0.0, 0.0, 0), 130.0)
        dodged_g, _ = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (500.0, 0.0, 0.0, 0), 132.8)
        self.assertFalse(dodged_g)
        dodged_j, reason = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (500.0, 0.0, 250.0, 0), 132.8)
        self.assertTrue(dodged_j)
        self.assertEqual(reason, 'jump_evade')
        rt.player_last_roll_at = 132.5
        dodged_r, reason = eng.check_counterplay_dodged(rt, boss['battle_sequence'], (500.0, 0.0, 0.0, 0), 132.8)
        self.assertTrue(dodged_r)
        self.assertEqual(reason, 'roll_iframe')

    def test_06_damage_quoting_across_all_five_modes(self):
        npc, player = _make_combatants()
        rng = random.Random(42)
        test_skills = (
            299004,     # Dungeon 云中君 rectangle (orig logic/16x -> balanced 2.2x)
            299035,     # Dungeon 云中君 ring
            299005,     # Dungeon 云中君 ultimate (orig 0-dmg logic -> balanced 2.4x)
            330011013,  # Tianbofu Boss 谢晋 original basic
            330011022,  # Tianbofu Elite original basic
            330011024,  # Tianbofu Elite directional
            26420001,   # Shensi original skill
            26420004,   # Shensi sector skill
            116247,     # Yulingong 贺楼明月 directional
        )
        for sid in test_skills:
            plan = eng.quote_unified_npc_attack(sid, npc, player, policy=POLICY, rng=rng, now=100.0)
            self.assertFalse(plan['non_damaging'], f'skill {sid} quoted as non_damaging')
            self.assertGreater(plan['hits'][0]['raw_damage'], 0, f'skill {sid} had 0 raw_damage')
            self.assertLess(plan['damage'], player.max_hp, f'skill {sid} caused unexpected 1-shot')

    def test_07_world_mob_elite_super_armor(self):
        mob = {
            'actor': 0x0002000000000123,
            'template_id': 20101015,
            'alive': True,
            'dingli': (800, 800),
            'original_definition': {'attributes': {'enumNpcType': 'ET_ELITE', 'nMAX_DINGLI': '800'}},
        }
        pkts = eng.init_world_mob(mob)
        self.assertTrue(pkts)
        self.assertTrue(mob['super_armor'])
        mob['dingli'] = (0, 800)
        pkts = eng.sync_world_mob_super_armor(mob, 10.0)
        self.assertTrue(pkts)
        self.assertFalse(mob['super_armor'])
        pkts = eng.sync_world_mob_super_armor(mob, 21.0)
        self.assertTrue(pkts)
        self.assertTrue(mob['super_armor'])
        self.assertEqual(mob['dingli'], (480, 800))

    def test_08_tianbofu_all_exact_ai_and_no_shenwei_yunlong_misassignment(self):
        cat = eng.unified_catalog()
        tbf = cat['modes']['tianbofu']['bosses']
        self.assertEqual(len(tbf), 95)
        self.assertTrue(all(b['source'] == 'exact_ai_xml' for b in tbf.values()))
        # 武莫风 & 狂·武莫风 share exact AI_TBF_Boss_WMF kit (never Shenwei Yunlong Wuxian 330010502/330010504)
        self.assertEqual(tbf['2680019']['kit'], tbf['2680039']['kit'])
        self.assertIn(330011203, tbf['2680039']['kit']['all_selected'])
        self.assertFalse(any(str(sid).startswith('3300105') for sid in cat['skills']))


if __name__ == '__main__':
    unittest.main()
