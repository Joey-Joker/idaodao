"""临时存档/socket 的真实 CareerSession 合击流水生命周期回归。"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from functools import cache

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path[:0] = [str(CORE), str(HERE), str(HERE.parent)]
import test_child_combined_runtime_20261125 as existing
from static.world_mobs import test_world_mob_runtime as world
from skill_protocol import decode_cast_request
import child_combined_flow_cycle_20261126_native as original


@cache
def advance(value, count):
    return original.increment_flow(value, count)


class FlowCycleSessionTests(unittest.TestCase):
    setUp = existing.ChildCombinedRuntimeTests.setUp
    fresh = existing.ChildCombinedRuntimeTests.fresh
    login = existing.ChildCombinedRuntimeTests.login
    select = existing.ChildCombinedRuntimeTests.select
    enter_world = existing.ChildCombinedRuntimeTests.enter_world
    combat_clock = existing.ChildCombinedRuntimeTests.combat_clock
    open_combined = existing.ChildCombinedRuntimeTests.open_combined
    call = existing.ChildCombinedRuntimeTests.call
    cast = existing.ChildCombinedRuntimeTests.cast
    observations = []

    def tearDown(self):
        if hasattr(self, 'trace_rows'):
            self.observations.append(dict(test=self._testMethodName, requests=self.trace_rows,
                                          final=self.state_summary()))
        existing.ChildCombinedRuntimeTests.tearDown(self)

    def prepare(self):
        self.open_combined()
        self.trace_rows = []

    def state_summary(self):
        child = self.session.children
        return dict(clock=self.clock.now, hp=list(self.runtime.state['mobs'][self.target]['hp']),
                    serial=self.runtime.serial, ready_at=child.combined_combat_ready_at,
                    stage=copy.deepcopy(child.combined_combat_stage),
                    replay_keys=[list(key) for key in child.combined_combat_requests],
                    save_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest(),
                    receipt_count=len(self.runtime.state['receipts']))

    def submit(self, spell, flow, *, sequence_id=0):
        raw = bytearray(world.request(spell, flow, self.target, actor=self.actor))
        struct.pack_into('>I', raw, 28, sequence_id)
        raw = bytes(raw)
        before = self.state_summary()
        packets = self.session.handle_request(0x172, raw)
        row = dict(request=decode_cast_request(raw), raw_hex=raw.hex(),
                   reply_opcodes=[hex(world.op(packet)) for packet in packets],
                   replies_hex=[bytes(packet).hex() for packet in packets],
                   before=before, after=self.state_summary())
        self.trace_rows.append(row)
        return packets

    def finish_first_round(self):
        self.assertIn(0x15f, map(world.op, self.submit(17141001, 100)))
        for stage in range(1, 8):
            packets = self.submit(17141001 + stage * 100, 100 + stage)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.assertIsNone(self.session.children.combined_combat_stage)

    def test_new_flows_recast_at_exact_120_seconds_and_reuse_all_stages(self):
        self.prepare()
        self.finish_first_round()
        self.clock.now = 219.999
        self.assertIn(0x17d, map(world.op, self.submit(17141001, 108)))
        self.clock.now = 220.0
        packets = self.submit(17141001, 109)
        self.assertIn(0x15f, map(world.op, packets))
        self.assertEqual(sum(world.op(p) == 0x4269 for p in packets), 1)
        before = self.state_summary()
        for stage in range(1, 8):
            packets = self.submit(17141001 + stage * 100, 109 + stage)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.assertEqual(self.runtime.serial, before['serial'])
        self.assertEqual(list(self.runtime.state['mobs'][self.target]['hp']), before['hp'])
        self.assertIsNone(self.session.children.combined_combat_stage)

    def test_65535_to_zero_is_accepted_without_an_old_matching_key(self):
        self.prepare()
        self.assertEqual(advance(65535, 1)['packet_value'], 0)
        self.assertIn(0x15f, map(world.op, self.submit(17141001, 65535)))
        for stage in range(1, 8):
            packets = self.submit(17141001 + stage * 100, stage - 1)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.assertIsNone(self.session.children.combined_combat_stage)

    def test_exact_root_and_stage_replays_do_not_repeat_hit_or_progress(self):
        self.prepare()
        self.assertIn(0x15f, map(world.op, self.submit(17141001, 100)))
        before = self.state_summary()
        self.assertEqual(self.submit(17141001, 100), [])
        self.assertEqual(self.state_summary(), before)
        self.assertEqual(list(map(world.op, self.submit(17141101, 101))), [0x15f])
        before = self.state_summary()
        self.assertEqual(self.submit(17141101, 101), [])
        self.assertEqual(self.state_summary(), before)

    def test_unrelated_request_does_not_evict_combined_replay_keys(self):
        self.prepare()
        self.finish_first_round()
        before = copy.deepcopy(self.session.children.combined_combat_requests)
        self.submit(17121901, 108)
        self.assertEqual(self.session.children.combined_combat_requests, before)

    def test_new_root_keeps_entrance_receipts_and_fresh_stage_replay_is_ignored(self):
        self.prepare()
        self.finish_first_round()
        self.clock.now = 220.0
        self.assertIn(0x15f, map(world.op, self.submit(17141001, 99)))
        before = self.state_summary()
        self.assertIn([17141001, 100], before['replay_keys'])
        self.assertIn([17141001, 99], before['replay_keys'])
        self.assertEqual(list(map(world.op, self.submit(17141101, 108))), [0x15f])
        self.assertEqual(self.session.children.combined_combat_stage['stage'], 2)
        self.assertEqual(self.runtime.serial, before['serial'])
        after = self.state_summary()
        self.assertEqual(self.submit(17141101, 108), [])
        self.assertEqual(self.state_summary(), after)

    def test_unobserved_flow_cycle_does_not_disambiguate_identical_root_after_cooldown(self):
        self.prepare()
        self.finish_first_round()
        self.clock.now = 220.0
        self.assertEqual(advance(100, 65536)['packet_value'], 100)
        # The CPU loop sends no intervening requests to this CareerSession.
        before = self.state_summary()
        self.assertEqual(self.submit(17141001, 100), [])
        self.assertEqual(self.trace_rows[-1]['raw_hex'], self.trace_rows[0]['raw_hex'])
        self.assertEqual(self.state_summary(), before)
        self.assertIn((17141001, 100), self.session.children.combined_combat_requests)

    def test_regression_stage_key_is_scoped_to_accepted_new_entrance(self):
        self.prepare()
        self.finish_first_round()
        self.clock.now = 220.0
        self.assertIn(0x15f, map(world.op, self.submit(17141001, 99)))
        self.submit(17121901, 100)
        before = self.state_summary()
        for stage in range(1, 8):
            packets = self.submit(17141001 + stage * 100, 100 + stage)
            self.assertEqual(list(map(world.op, packets)), [0x15f],
                             'accepted new root must permit this round to reuse an old stage key')
            self.assertEqual(self.trace_rows[-1]['raw_hex'], self.trace_rows[stage]['raw_hex'])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.runtime.serial, before['serial'])
        self.assertEqual(list(self.runtime.state['mobs'][self.target]['hp']), before['hp'])
        after = self.state_summary()
        self.assertEqual(self.submit(17141701, 107), [])
        self.assertEqual(self.state_summary(), after)

    def test_regression_512_entrance_receipts_must_not_be_evicted_by_stages(self):
        self.prepare()
        mob = self.runtime.state['mobs'][self.target]
        mob['hp'] = (1_000_000, 1_000_000)
        self.runtime.entries[mob['point_id']]['hp'] = mob['hp']
        for cycle in range(65):
            self.clock.now = 100.0 + cycle * 120
            flow = 100 + cycle * 8
            self.assertIn(0x15f, map(world.op, self.submit(17141001, flow)))
            for stage in range(1, 8):
                packets = self.submit(17141001 + stage * 100, flow + stage)
                self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.clock.now += 120
        before = self.state_summary()
        packets = self.submit(17141001, 100)
        self.assertEqual(packets, [],
                         'only65 successful entrances, but520 mixed keys evict entrance1 and replay damages again')
        self.assertEqual(self.state_summary(), before)
        self.assertEqual(len(self.session.children.combined_combat_requests), 65)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--controls', action='store_true')
    parser.add_argument('--output-label', default='session')
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FlowCycleSessionTests)
    if args.controls:
        suite = unittest.TestSuite(case for case in suite if 'test_regression_' not in case.id())
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    suffix = 'controls' if args.controls else args.output_label
    target = HERE / f'child_combined_flow_cycle_20261126_{suffix}.json'
    target.write_text(json.dumps(dict(tests_run=result.testsRun,
                                     failures=[case.id() for case, _ in result.failures],
                                     errors=[case.id() for case, _ in result.errors],
                                     observations=FlowCycleSessionTests.observations),
                                 ensure_ascii=False, indent=2), encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
