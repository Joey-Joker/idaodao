from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'), str(CORE / 'static/combat')]

import test_fashion_shangwan as original
import test_fashion_panda_summons as panda
import fashion_multi_interact as multi
import fashion_shangwan as shangwan
from cooldown_protocol import CooldownRow, decode_cooldown


class TeeterboardSharedGroupTests(unittest.TestCase):
    wear = original.ShangwanTests.wear
    sample = original.ShangwanTests.sample
    cast = original.ShangwanTests.cast

    def start(self):
        original.ShangwanTests.setUp(self)
        self.wear(4049)
        self.assertIn(0x161, map(original.opcode, self.cast(shangwan.ROOT, 1)))
        self.now += 1
        self.sample()

    def request(self, spell, flow=2):
        return self.c.handle_request(0x172, panda.request(flow, actor=self.owner, spell=spell))

    def begin(self, spell):
        self.assertEqual(self.request(spell), [])
        self.assertIsNotNone(self.m.pending)

    def ready(self):
        panda.PandaSummonTests.height(self)
        self.assertEqual(self.m.poll(), [])
        panda.PandaSummonTests.space(self, summon=None)

    def rows(self, packets):
        return [row for packet in packets if original.opcode(packet) == 0x4269
                for row in decode_cooldown(packet)[1]]

    def test_each_mode_checks_group0_and_group53_before_query(self):
        for spell in sorted(multi.TEETERBOARD_MODES):
            for group in (0, 53):
                with self.subTest(spell=spell, group=group):
                    self.start()
                    self.m.cooldowns[self.owner, group] = self.now + 1
                    disk, sent = self.store.path.read_bytes(), len(self.sent)
                    out = self.request(spell)
                    self.assertIn(0x17D, map(original.opcode, out))
                    self.assertIsNone(self.m.pending)
                    self.assertEqual(len(self.sent), sent)
                    self.assertEqual(self.store.path.read_bytes(), disk)

    def test_queue_rechecks_each_group_and_cancels_only_owned_query(self):
        for spell in sorted(multi.TEETERBOARD_MODES):
            for group in (0, 53):
                for phase in ('height', 'space'):
                    with self.subTest(spell=spell, group=group, phase=phase):
                        self.start()
                        self.begin(spell)
                        if phase == 'space':
                            panda.PandaSummonTests.height(self)
                            self.assertEqual(self.m.poll(), [])
                        job = self.m.pending
                        owner = self.terrain if phase == 'height' else self.m.placement
                        ticket = job['ticket' if phase == 'height' else 'space']
                        disk = self.store.path.read_bytes()
                        self.m.cooldowns[self.owner, group] = self.now + 1
                        out = self.m.poll()
                        self.assertIn(0x17D, map(original.opcode, out))
                        self.assertIsNone(self.m.pending)
                        self.assertNotIn(ticket, owner.waiting)
                        self.assertNotIn(ticket, owner.results)
                        self.assertEqual(self.store.path.read_bytes(), disk)
                        self.assertNotIn(spell, self.m.groups)

    def test_ready_result_rechecks_shared_group_before_store_commit(self):
        for spell in sorted(multi.TEETERBOARD_MODES):
            with self.subTest(spell=spell):
                self.start()
                self.begin(spell)
                self.ready()
                take = self.m.placement.take

                def install_other_mode(request_id):
                    result = take(request_id)
                    self.m.cooldowns[self.owner, 53] = self.now + 1
                    return result

                disk = self.store.path.read_bytes()
                with patch.object(self.m.placement, 'take', side_effect=install_other_mode):
                    out = self.m.poll()
                self.assertIn(0x17D, map(original.opcode, out))
                self.assertEqual(self.store.path.read_bytes(), disk)
                self.assertIsNone(self.m.pending)
                self.assertNotIn(spell, self.m.groups)

    def test_success_at_exact_deadline_installs_original_three_cooldowns(self):
        for spell in sorted(multi.TEETERBOARD_MODES):
            with self.subTest(spell=spell):
                self.start()
                self.m.cooldowns[self.owner, 0] = self.now
                self.m.cooldowns[self.owner, 53] = self.now
                self.begin(spell)
                self.ready()
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    out = self.m.poll()
                writer.assert_called_once()
                self.assertEqual(self.rows(out), [CooldownRow(1, spell, 300000, 300000),
                    CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 53, 300000, 300000)])
                self.assertEqual(self.m.cooldowns[self.owner, spell], self.now + 300)
                self.assertEqual(self.m.cooldowns[self.owner, 0], self.now + 1)
                self.assertEqual(self.m.cooldowns[self.owner, 53], self.now + 300)
                self.assertEqual(self.m.groups[spell]['templates'], (20185001, 20185002))

    def test_store_failure_preserves_menu_and_same_flow_can_retry(self):
        self.start()
        spell = multi.TEETERBOARD_COMPETITIVE
        self.begin(spell)
        self.ready()
        disk, state, cooldowns = self.store.path.read_bytes(), copy.deepcopy(self.e.state), dict(self.m.cooldowns)
        with patch.object(self.store, '_commit', side_effect=OSError('next6 teeterboard refused')) as writer:
            failed = self.m.poll()
        writer.assert_called_once()
        self.assertIn(0x17D, map(original.opcode, failed))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.e.state, state)
        self.assertEqual(self.m.cooldowns, cooldowns)
        self.assertEqual(self.rows(failed), [])
        self.assertNotIn((self.owner, 53), self.m.shared_group_records)
        self.begin(spell)
        self.ready()
        self.assertIn(CooldownRow(0, 53, 300000, 300000), self.rows(self.m.poll()))

    def test_group53_is_shared_between_modes_until_exact_deadline(self):
        self.start()
        first, second = sorted(multi.TEETERBOARD_MODES)
        self.begin(first)
        self.ready()
        self.m.poll()
        deadline = self.now + 300
        self.now += 2
        self.sample()
        self.assertIn(0x161, map(original.opcode, self.cast(shangwan.ROOT, 3)))
        self.now += 1
        self.sample()
        disk, sent = self.store.path.read_bytes(), len(self.sent)
        rejected = self.request(second, flow=4)
        self.assertIn(0x17D, map(original.opcode, rejected))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(len(self.sent), sent)
        self.now = deadline - 1
        self.sample()
        self.assertIn(0x161, map(original.opcode, self.cast(shangwan.ROOT, 5)))
        self.now = deadline
        self.sample()
        retired = self.m.poll()
        self.assertIn(multi.CLOSE_SYNC, map(original.opcode, retired))
        self.assertNotIn(first, self.m.groups)
        self.assertEqual(self.request(second, flow=6), [])
        self.ready()
        self.assertIn(CooldownRow(0, 53, 300000, 300000), self.rows(self.m.poll()))

    def test_sync_uses_original_own_group0_and_group53_without_replaying(self):
        for spell in sorted(multi.TEETERBOARD_MODES):
            with self.subTest(spell=spell):
                self.start()
                self.begin(spell)
                self.ready()
                self.m.poll()
                cooldowns = dict(self.m.cooldowns)
                self.assertEqual(self.request(spell), [])
                self.assertEqual(self.m.cooldowns, cooldowns)
                self.now += .125
                rows = self.rows(self.m.sync_cooldown())
                self.assertIn(CooldownRow(1, spell, 299875, 300000), rows)
                self.assertEqual([r for r in rows if r.type == 0], [
                    CooldownRow(0, 0, 875, 1000), CooldownRow(0, 53, 299875, 300000)])
                self.m.clear()
                self.assertEqual(self.m.cooldowns, cooldowns)
                self.assertIn(CooldownRow(0, 53, 299875, 300000), self.rows(self.m.sync_cooldown()))


if __name__ == '__main__':
    unittest.main()
