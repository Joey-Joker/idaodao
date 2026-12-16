"""临时许可、永久187恢复与旧cast生命周期的真实Entry定向回归。"""
from pathlib import Path
import copy
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'), str(CORE / 'static/combat')]
import test_literal_skill_books as books
import test_fashion_speed_skills as speed
from fashion_skill_protocol import build_skill_change
from fashion_temporary_skills import anchor, changes, grants
from native_entry_skills import EntrySkills
from native_growth_profile import compose_profile
from native_purchase_store import PurchaseStore
from skill_protocol import SkillEntry, build_learn_all, decode_learn_all


class TemporaryLifetimeTests(unittest.TestCase):
    case = books.LiteralBookTests.case
    error = books.LiteralBookTests.error
    temporary_case = books.LiteralBookTests.temporary_case
    start = speed.FashionSpeedTests.start

    @classmethod
    def setUpClass(cls):
        speed.FashionSpeedTests.setUpClass()
        cls.catalog = speed.FashionSpeedTests.catalog
        cls.profiles = speed.FashionSpeedTests.profiles

    def test_last_source_forget_follows_surviving_shared_buff_grant(self):
        _, route = self.temporary_case(fashions=(4590, 4591))
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        before = copy.deepcopy(entry.state)
        self.assertIn(20200858, grants(entry, before))
        remaining = copy.deepcopy(before)
        del remaining['buffs'][str(entry.actor)]['400959']
        self.assertIn(20200858, grants(entry, remaining))
        self.assertNotIn(build_skill_change(20200858, forget=True, source_type=1),
                         changes(entry, before, remaining))
        retired = copy.deepcopy(remaining)
        del retired['buffs'][str(entry.actor)]['400960']
        self.assertNotIn(20200858, grants(entry, retired))
        self.assertIn(build_skill_change(20200858, forget=True, source_type=1),
                      changes(entry, remaining, retired))
        self.assertEqual(entry.state, before)

    def test_expired_source_is_denied_before_poll_and_is_forgotten_on_poll(self):
        _, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        row = entry.state['buffs'][str(entry.actor)]['400966']
        row['until'] = route.clock() + 1
        route.clock.advance(1)
        self.assertFalse(entry.handles(20200937))
        with self.assertRaisesRegex(ValueError, 'original_cosmetic_temporary_skill_not_active'):
            anchor(entry, 20200937, entry.state)
        forget = build_skill_change(20200937, forget=True, source_type=1)
        self.assertIn(forget, entry.poll())
        self.assertNotIn(forget, entry.poll())

    def test_foreign_actor_and_unlearned_anchor_do_not_grant_self_action(self):
        _, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        self.assertIn(20200937, grants(entry, entry.state))
        foreign = copy.deepcopy(entry.state)
        foreign['buffs'][str(entry.actor + 1)] = foreign['buffs'].pop(str(entry.actor))
        self.assertNotIn(20200937, grants(entry, foreign))
        unlearned = copy.copy(entry)
        unlearned.profile = dict(entry.profile, _literal_book_skills=[])
        self.assertNotIn(20200937, grants(unlearned, entry.state))

    def test_clear_restores_actual_permanent_record_after_forget(self):
        route, entry, _ = self.start(2020305)
        route.route(20201655, 1)
        route.drain()
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        self.assertIn(20201656, grants(entry, entry.state))
        saved = next(SkillEntry(**row) for row in entry.profile['skill_entries']
                     if row['skill_id'] == 20201656)
        profile = copy.deepcopy(entry.profile)
        packets = entry.clear()
        forget = build_skill_change(20201656, forget=True, source_type=1)
        restore = build_learn_all(entry.actor, [saved])
        self.assertIn(forget, packets)
        self.assertIn(restore, packets)
        self.assertLess(packets.index(forget), packets.index(restore))
        self.assertEqual(decode_learn_all(restore), (entry.actor, [saved]))
        self.assertEqual(entry.profile, profile)
        self.assertTrue(entry.handles(20201656))
        self.assertEqual(grants(entry, entry.state), {})

    def test_expiry_restores_permanent_record_once_without_touching_other_groups(self):
        route, entry, _ = self.start(2020305)
        route.route(20201655, 1)
        route.drain()
        saved = next(SkillEntry(**row) for row in entry.profile['skill_entries']
                     if row['skill_id'] == 20201656)
        entry.state['buffs'][str(entry.actor)]['402043']['until'] = route.clock() + 1
        route.clock.advance(1)
        restore = build_learn_all(entry.actor, [saved])
        packets = entry.poll()
        self.assertIn(restore, packets)
        actual = [record for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x187
                  for record in decode_learn_all(packet)[1]]
        self.assertEqual(actual, [saved])
        self.assertNotIn(restore, entry.poll())
        self.assertTrue(entry.handles(saved.skill_id))

    def test_changes_is_a_draft_and_does_not_revoke_current_cast_before_commit(self):
        _, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        route.route(20200937, 2)
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        self.assertIsNotNone(entry.pending)
        state = copy.deepcopy(entry.state)
        pending = copy.deepcopy(entry.pending)
        issued = copy.deepcopy(entry.issued)
        packets = changes(entry, entry.state, None)
        self.assertIn(build_skill_change(20200937, forget=True, source_type=1), packets)
        self.assertEqual(entry.state, state)
        self.assertEqual(entry.pending, pending)
        self.assertEqual(entry.issued, issued)
        self.assertTrue(all(entry.authorize(packet) is not None for packet in issued))

    def test_clear_revokes_pending_old_cast_and_late_phase_without_store_write(self):
        _, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        route.route(20200937, 2)
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        self.assertIsNotNone(entry.pending)
        old = tuple(entry.issued)
        self.assertTrue(old)
        disk = route.store.path.read_bytes()
        packets = entry.clear()
        self.assertIn(build_skill_change(20200937, forget=True, source_type=1), packets)
        self.assertIsNone(entry.pending)
        self.assertTrue(all(entry.authorize(packet) is None for packet in old))
        self.assertEqual(route.r.accepted(list(old)), [])
        route.clock.advance(60)
        late = route.r.accepted(route.skills.poll_replies())
        self.assertNotIn(build_skill_change(20200937, forget=False, source_type=1), late)
        self.assertFalse(any(int.from_bytes(packet[4:8], 'big') == 0x15f for packet in late))
        self.assertEqual(route.store.path.read_bytes(), disk)
        self.assertFalse(entry.handles(20200937))

    def test_scene_mismatch_rejects_old_default_phase_at_real_owner(self):
        _, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        route.route(20200937, 2)
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        route.clock.advance(0.01)
        phases = entry.poll()
        route.clock.advance(entry.pending['next_at'] - route.clock() + 0.00001)
        phases.extend(entry.poll())
        old = [packet for packet in phases if (row := entry.authorize(packet)) is not None
               and row['kind'] == 'default']
        self.assertTrue(old, [(row['kind'], row['skill']) for row in entry.issued.values()])
        disk = route.store.path.read_bytes()
        state = copy.deepcopy(entry.state)
        route.c.npcs.scene = 'b' * 32
        self.assertEqual(route.r.accepted(old), [])
        self.assertTrue(all(entry.authorize(packet) is None for packet in old))
        self.assertTrue(all(entry.issued[packet]['cancel_reason'] in ('scope_unavailable', 'scope_changed')
                            for packet in old))
        self.assertEqual(entry.state, state)
        self.assertEqual(route.store.path.read_bytes(), disk)

    def test_reload_persists_root_but_not_scene_grants_or_old_cast_tokens(self):
        book, route = self.temporary_case()
        entry = route.skills.entry_skills
        route.route(20200841, 1)
        route.drain()
        route.route(20200937, 2)
        self.assertTrue(entry.last_result['accepted'], route.events[-12:])
        old = tuple(entry.issued)
        disk = book.mall.store.path.read_bytes()
        loaded = PurchaseStore(book.mall.store.path, entry.actor, self.catalog.policies)
        profile = compose_profile(book.base, loaded.state)
        fresh = EntrySkills(entry.actor, profile, clock=route.clock)
        self.assertTrue(fresh.handles(20200841))
        self.assertNotIn(20200937, profile['skills'])
        self.assertFalse(fresh.handles(20200937))
        with self.assertRaisesRegex(ValueError, 'original_cosmetic_temporary_skill_not_active'):
            anchor(fresh, 20200937, fresh.state)
        self.assertTrue(all(fresh.authorize(packet) is None for packet in old))
        self.assertEqual(fresh.issued, {})
        self.assertIsNone(fresh.pending)
        route.skills.entry_skills = fresh
        runtime_disk = route.store.path.read_bytes()
        self.assertEqual(route.r.accepted(list(old)), [])
        self.assertEqual(route.store.path.read_bytes(), runtime_disk)
        self.assertIsNone(fresh.state)
        self.assertEqual(book.mall.store.path.read_bytes(), disk)


if __name__ == '__main__':
    unittest.main()
