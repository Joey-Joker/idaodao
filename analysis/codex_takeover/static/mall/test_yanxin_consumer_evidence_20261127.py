"""原行与消费边界复核；完整前置为显式离线夹具，不是生产授权。"""
import copy
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from static.mall.yanxin_determinism_evidence_20261127 import collect_evidence


class YanxinConsumerEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = collect_evidence()

    def test_original_items_distinguish_gift_delivery_from_scroll_settlement(self):
        source = self.evidence
        for tid in (151102, 151202):
            with self.subTest(scroll=tid):
                row = source['original_item_rows'][str(tid)]['fields']
                self.assertEqual(row['nUseNum'], 0)
                for field in ('UseCondition', 'OtherEffect', 'OtherBatchEffect', 'OtherClientEffect'):
                    self.assertEqual(row[field], '')
                self.assertEqual((row['nGiftDropCtrlID'], row['nRewardID'], row['nUseRewardArray']), (0, 0, []))
        for tid, levels, count in ((151102, [1, 2, 3], 45), (151202, [1, 2, 3, 4], 76)):
            pool = source['candidates'][str(tid)]
            self.assertEqual([int(r['m_nEfficiencyLevel']) for r in pool['efficiencies']], levels)
            self.assertEqual(pool['ningxin_row_count'], count)
            self.assertEqual(pool['ningxin_select_group_counts'], [5])
        full = [int(r['m_nEfficiencyLevel']) for r in source['candidates']['151202']['efficiencies']
                if r.get('m_bHasFullEpiphany') == 'TRUE']
        self.assertEqual(full, [4])
        for gift, scroll in ((2491891, 151202), (2491892, 151102)):
            runtime = source['current_gift_rules'][str(gift)]
            self.assertEqual(runtime['script'], source['original_item_rows'][str(gift)]['fields']['OtherEffect'])
            self.assertIn((scroll, 1, True), [(r['template_id'], r['count'], r['bound']) for r in runtime['grants']])
        draw, = source['current_gift_rules']['2491891']['weighted_draws']
        self.assertEqual((draw['control_id'], draw['total_weight']), (1167, 10000))
        self.assertEqual([r['weight'] for r in draw['choices']], [9000, 1000])
        self.assertEqual({p['id']: p['items'][0]['template_id'] for p in source['products']},
                         {11608: 2491891, 11609: 2491892})

    def test_saved_original_decoder_and_real_adapter_have_only_three_request_fields(self):
        from cultivation_adapters import xinfa_decode
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        actor = 123
        for tid in (151102, 151202):
            for count in (1, 5):
                with self.subTest(scroll=tid, count=count):
                    body = struct.pack('>Hii', 2, tid, count)
                    packet = struct.pack('>IIQQI', 28 + len(body), 0x456c, 7, actor, 0x456c) + body
                    cpu = CPU(body)
                    self.assertEqual(cpu.run(0x3985c50), (0, 10))
                    self.assertEqual((cpu.read(OUTPUT, 2), cpu.read(OUTPUT + 2, 4), cpu.read(OUTPUT + 6, 4)),
                                     (2, tid, count))
                    self.assertEqual(xinfa_decode(packet, actor),
                                     dict(mid=0x456c, position=2, item_id=tid, count=count))
                    with self.assertRaisesRegex(ValueError, 'actor mismatch'):
                        xinfa_decode(packet, actor + 1)
                    for extra in (b'\0', struct.pack('>i', 4)):
                        extended = struct.pack('>IIQQI', 28 + len(body) + len(extra), 0x456c, 7, actor, 0x456c) + body + extra
                        with self.assertRaisesRegex(ValueError, 'request size'):
                            xinfa_decode(extended, actor)

    def test_complete_offline_prerequisites_do_not_authorize_pending_native_consumer(self):
        from cultivation_adapters import xinfa_decode, xinfa_quote
        import native_xinfa
        import xinfa_catalog as catalog
        from xinfa_nodes import full_current_topology, selected_topology, topology
        from xinfa_tengxin import check_gates
        from jingmai_catalog import node_tables
        from static.mall.emulate_empty_actor import CPU

        role = dict(actor_id=123, level=150, quest_states={'61951': 4})
        self.assertEqual(check_gates(role), dict(min_level=150, quest_id=61951, quest_finished_state=4))
        node_levels = node_tables()[0]
        observed = []
        for tid, sid, scroll_type in ((151102, 501, 1), (151202, 516, 2)):
            with self.subTest(scroll=tid, source=sid):
                definition, = [r for r in catalog.rows('XinFa2UpgradeTable') if catalog.integer(r, 'm_nXinfaID') == sid]
                self.assertEqual(catalog.integer(definition, 'm_nAllowedHuajuanType'), scroll_type)
                cycle = max(catalog.integer(r, 'm_nCycle') for r in catalog.rows('XinFaTuPoTable') if catalog.integer(r, 'm_nID') == sid)
                row = dict(id=sid, cycle=cycle, level=0, exp=0)
                group = selected_topology(row)
                row['node_levels'] = {
                    f'{group}:{node}': max(level for table, level in node_levels
                                          if table == catalog.integer(part, 'm_nAcupointGroup'))
                    for (table, node), part in topology().items() if table == group
                }
                self.assertTrue(full_current_topology(row))
                state = {'bag': {'2': row}}
                before = copy.deepcopy(state)
                body = struct.pack('>Hii', 2, tid, 1)
                packet = struct.pack('>IIQQI', 38, 0x456c, 8, role['actor_id'], 0x456c) + body
                result = xinfa_quote(role, state, xinfa_decode(packet, role['actor_id']), 0)
                self.assertEqual(state, before)
                self.assertEqual(result['progress'], before)
                self.assertEqual((result.get('materials', []), result.get('grants', []), result.get('costs', {})), ([], [], {}))
                self.assertEqual(struct.unpack_from('>i', result['response'], 12)[0], -120008)
                self.assertEqual(CPU(result['response'][12:]).run(0x3985f80), (0, len(result['response']) - 12))
                observed.append(dict(scroll_id=tid, source_id=sid, original_max_cycle=cycle,
                                     full_current_topology=True, returned_error=-120008, consumed=0))
        milestone = dict(group_id=1, total_count=1, claimed=0, cw_pity=[], nx_pity=[])
        with self.assertRaisesRegex(ValueError, 'milestone fields not implemented'):
            native_xinfa.initial(role['actor_id'], {'milestones': {'1': milestone}})
        self.evidence['observations'] = dict(offline_prerequisite_native_quotes=observed,
                                             nonempty_milestone_initial='ValueError: Xinfa2 milestone fields not implemented')


if __name__ == '__main__':
    unittest.main()
