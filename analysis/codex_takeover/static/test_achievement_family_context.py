"""临时存档中的帮派等级、联盟职务及地盘成就上下文回归。"""
from copy import deepcopy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import achievement_protocol as wire
import family_manor
import family_union
from native_achievements import Achievements, initial_packets
from native_purchase_store import ItemPolicy, PurchaseStore, _replace_purchase_bytes
from native_role_store import save_roles
from native_social import NativeSocial
from role_appearance_store import store_path
from static.social import test_social_state as social_fixture


class FamilyAchievementContextTests(unittest.TestCase):
    def setUp(self):
        self.fixture = social_fixture.SocialStateTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.chief, self.vice = self.fixture.services
        self.fixture.policies[4017204] = ItemPolicy('normal', 99, allowed_flags=(1,))
        for store in self.fixture.stores:
            store.policies[4017204] = self.fixture.policies[4017204]
        self.guilds = []
        for index, social in enumerate(self.fixture.services):
            social.join_alliance(social.actor, 5)
            request = dict(self.fixture.request, name=('成就主帮', '成就副帮')[index], word='主副'[index])
            self.guilds.append(social.create_family(social.actor, request, request_key=str(index)*64)['family']['id'])
        self.union_key = '00000000000000c9'
        draft = deepcopy(self.chief.mall.store.state)
        draft.social['family_union']['owned'][self.union_key] = dict(
            name='成就联盟', word='', created_at=1800000000, members=self.guilds.copy())
        self.chief.mall.store._commit(draft)

        role = dict(self.fixture.roles[0], actor_id=self.chief.actor+2, name='成就成员')
        save_roles(self.root/'offline_roles.json', [*self.fixture.roles, role])
        store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'], self.fixture.policies,
                              wall_clock=self.chief.mall.store.wall_clock)
        draft = deepcopy(store.state)
        draft.social.update(alliance_id=5, alliance_joined_at=1800000000,
                            family_id=self.guilds[0], joined_at=1800000000)
        store._commit(draft)
        self.member = NativeSocial(SimpleNamespace(store=store, actor=role['actor_id']), role, self.chief.emit)
        self.path = self.root/family_manor.DISTRIBUTION_FILE
        self.site = next(site for site, row in family_manor.sites().items() if row['camp'] == 5)

    def achievements(self, social):
        mall = social.mall
        mall._restore = lambda: None
        mall.snapshot_packets = lambda: []
        mall.money = lambda: b''
        context = SimpleNamespace(
            active=[None, None, mall], social=social, role=social.role, scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})),
            profile={'_ratings': dict(gongli=0, zhanli=0), 'fight': [0]*169},
            prepare_identity_profile=None, sync_shenbing_profile=None, experience=None)
        return Achievements(context, social.emit)

    def claim(self, achievements, aid=580):
        actor = achievements.c.social.actor
        request = struct.pack('>IIQQII', 32, wire.COMPLETE_REQ, 1, actor, wire.COMPLETE_REQ, aid)
        packets = achievements.handle(wire.COMPLETE_REQ, request)
        return struct.unpack_from('>i', packets[0], 16)[0]

    def assign(self, guild):
        world = family_manor.blank_world(1800000000, {self.site: guild})
        _replace_purchase_bytes(self.path, family_manor.encode_world(world))

    def cold(self, social):
        store = PurchaseStore(social.mall.store.path, social.actor, self.fixture.policies,
                              wall_clock=social.mall.store.wall_clock)
        return NativeSocial(SimpleNamespace(store=store, actor=social.actor), social.role, social.emit)

    def test_first_distribution_initialization_sync_and_claim_agree(self):
        self.assertFalse(self.path.exists())
        achievements = self.achievements(self.chief)
        level, status = achievements.initial_family_context()
        self.assertEqual((level, status), (1, (True, True)))
        persisted = self.path.read_bytes()
        initial = initial_packets(self.chief.mall.store.state, self.chief.role,
                                  family_level=level, family_union_status=status)[0]
        for rid in (365, 1443, 1444):
            self.assertIn(wire.build_requirement_value(rid, 1)[12:], initial)
        achievements.sync(force=True)
        self.assertEqual([achievements.values[rid] for rid in (365, 1443, 1444)], [1, 1, 1])
        self.assertEqual(self.path.read_bytes(), persisted)
        self.assertEqual(self.claim(achievements), 0)
        self.assertEqual(self.chief.mall.store.state.achievements['mail']['580']['items'], [[4017204, 1, 1]])

    def test_first_distribution_claim_does_not_require_opening_manor_panel(self):
        self.assertFalse(self.path.exists())
        self.assertEqual(self.claim(self.achievements(self.chief)), 0)
        self.assertTrue(self.path.exists())
        self.assertIn('580', self.cold(self.chief).mall.store.state.achievements['completed'])

    def test_before_first_distribution_does_not_grant_territory(self):
        self.chief.mall.store.wall_clock = lambda: family_manor.FIRST_DISTRIBUTION-1
        self.assertEqual(self.chief.achievement_family_context(), (1, (False, True)))
        self.assertNotEqual(self.claim(self.achievements(self.chief)), 0)
        self.assertFalse(self.path.exists())

    def test_failed_first_distribution_is_visible_and_can_be_retried(self):
        saved = self.chief.mall.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('distribution save failed')):
            with self.assertRaisesRegex(OSError, 'distribution save failed'):
                self.chief.achievement_family_context()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.chief.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.chief.achievement_family_context(), (1, (True, True)))

    def test_union_transfer_revokes_old_leader_before_next_sync(self):
        self.assign(self.guilds[1])
        chief = self.achievements(self.chief)
        vice = self.achievements(self.vice)
        chief.sync(force=True)
        vice.sync(force=True)
        self.chief.manage_family_union_governance(
            family_union.TRANSFER_REQ, {'target': self.vice.actor}, 'a'*64, online=(self.vice.actor,))
        self.assertEqual(self.chief.achievement_family_context(), (1, (True, False)))
        self.assertEqual(self.vice.achievement_family_context(), (1, (True, True)))
        self.assertNotEqual(self.claim(chief), 0)
        self.assertEqual(self.claim(vice), 0)
        self.assertIn(wire.build_requirement_value(1443, 0), chief.sync(force=True))
        self.assertEqual(self.cold(self.chief).achievement_family_context(), (1, (True, False)))

    def test_territory_guild_exit_dissolves_union_and_clears_unclaimed_qualification(self):
        self.assign(self.guilds[1])
        achievements = self.achievements(self.chief)
        achievements.sync(force=True)
        self.vice.manage_family_union_membership(family_union.EXIT_REQ, {}, 'b'*64)
        self.assertEqual(self.chief.achievement_family_context(), (1, (False, False)))
        self.assertNotEqual(self.claim(achievements), 0)
        packets = achievements.sync(force=True)
        for rid in (1443, 1444):
            self.assertIn(wire.build_requirement_value(rid, 0), packets)
        self.assertEqual(self.cold(self.chief).achievement_family_context(), (1, (False, False)))

    def test_family_leader_transfer_and_leave_use_current_membership(self):
        self.assign(self.guilds[1])
        former = self.achievements(self.chief)
        former.sync(force=True)
        self.chief.transfer_family_leadership(self.member.actor, 'c'*64)
        self.assertEqual(self.chief.achievement_family_context(), (1, (True, False)))
        self.assertEqual(self.member.achievement_family_context(), (1, (True, True)))
        self.assertNotEqual(self.claim(former), 0)
        self.assertEqual(self.claim(self.achievements(self.member)), 0)
        self.chief.leave_family(self.chief.actor, request_key='d'*64)
        self.assertEqual(self.chief.achievement_family_context(), (0, (False, False)))
        packets = former.sync(force=True)
        for rid in (365, 1443, 1444):
            self.assertIn(wire.build_requirement_value(rid, 0), packets)
        self.assertNotEqual(self.claim(former), 0)
        self.assertEqual(self.cold(self.chief).achievement_family_context(), (0, (False, False)))

    def test_departed_territory_guild_does_not_qualify_remaining_union(self):
        role = dict(self.fixture.roles[0], actor_id=self.chief.actor+3, name='成就第三帮主')
        save_roles(self.root/'offline_roles.json', [*self.fixture.roles, self.member.role, role])
        store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'], self.fixture.policies,
                              wall_clock=self.chief.mall.store.wall_clock)
        draft = deepcopy(store.state)
        family = dict(self.vice.mall.store.state.social['owned_family'],
                      id=103, leader=role['actor_id'], name='成就第三帮', word='三')
        draft.social.update(alliance_id=5, alliance_joined_at=1800000000, family_id=103,
                            joined_at=1800000000, owned_family=family)
        store._commit(draft)
        draft = deepcopy(self.chief.mall.store.state)
        draft.social['family_union']['owned'][self.union_key]['members'].append(103)
        self.chief.mall.store._commit(draft)
        self.assign(self.guilds[1])
        achievements = self.achievements(self.chief)
        achievements.sync(force=True)
        self.vice.manage_family_union_membership(family_union.EXIT_REQ, {}, '5'*64)
        self.assertEqual(self.chief.achievement_family_context(), (1, (False, True)))
        self.assertNotEqual(self.claim(achievements), 0)
        self.assertIn(wire.build_requirement_value(1444, 0), achievements.sync(force=True))
        self.assertEqual(achievements.values[1443], 1)
        self.assertEqual(self.cold(self.chief).achievement_family_context(), (1, (False, True)))

    def test_former_leader_rejoin_does_not_restore_old_duty(self):
        self.assign(self.guilds[1])
        self.chief.transfer_family_leadership(self.member.actor, 'e'*64)
        self.chief.leave_family(self.chief.actor, request_key='f'*64)
        self.chief.join_family(self.chief.actor, self.guilds[0], '成就重入')
        self.member.join_list(self.member.actor, applicant_ids=[self.chief.actor], agree=True, request_key='2'*64)
        self.assertEqual(self.chief.achievement_family_context(), (1, (True, False)))
        self.chief.receive_reviews()
        self.assertEqual(self.cold(self.chief).achievement_family_context(), (1, (True, False)))
        self.assertNotEqual(self.claim(self.achievements(self.chief)), 0)

    def test_family_level_updates_from_leader_save_and_clears_after_member_leaves(self):
        self.assign(self.guilds[1])
        achievements = self.achievements(self.member)
        achievements.sync(force=True)
        self.assertEqual(self.claim(achievements, 505), 0)
        self.assertNotEqual(self.claim(achievements, 506), 0)
        previous = self.member.mall.store.state
        draft = deepcopy(self.chief.mall.store.state)
        draft.social['owned_family']['level'] = 2
        self.chief.mall.store._commit(draft)
        self.assertIn(wire.build_requirement_value(365, 2), achievements.sync(force=True))
        self.assertIs(self.member.mall.store.state, previous)
        self.assertEqual(self.claim(achievements, 506), 0)
        self.member.leave_family(self.member.actor, request_key='3'*64)
        self.assertEqual(self.member.achievement_family_context(), (0, (False, False)))
        self.assertNotEqual(self.claim(achievements, 507), 0)
        self.assertEqual(self.claim(achievements, 505), 0)

    def test_member_leaves_before_first_sync_clears_initial_family_levels(self):
        achievements = self.achievements(self.member)
        level, status = achievements.initial_family_context()
        initial = initial_packets(self.member.mall.store.state, self.member.role,
                                  family_level=level, family_union_status=status)[0]
        self.assertEqual(level, 1)
        for rid in (252, 365):
            self.assertIn(wire.build_requirement_value(rid, 1)[12:], initial)
        self.member.leave_family(self.member.actor, request_key='6'*64)
        self.assertEqual(self.cold(self.member).achievement_family_context(), (0, (False, False)))
        packets = achievements.sync(force=True)
        for rid in (252, 365):
            self.assertIn(wire.build_requirement_value(rid, 0), packets)
        repeated = achievements.sync(force=True)
        for rid in (252, 365):
            self.assertNotIn(wire.build_requirement_value(rid, 0), repeated)

    def test_completed_union_achievement_survives_dissolution_without_duplicate_reward(self):
        self.assign(self.guilds[1])
        self.assertEqual(self.claim(self.achievements(self.chief)), 0)
        self.vice.manage_family_union_membership(family_union.EXIT_REQ, {}, '4'*64)
        cold = self.cold(self.chief)
        self.assertEqual(cold.achievement_family_context(), (1, (False, False)))
        self.assertIn('580', cold.mall.store.state.achievements['completed'])
        saved = cold.mall.store.path.read_bytes()
        self.assertEqual(self.claim(self.achievements(cold)), 0)
        self.assertEqual(cold.mall.store.path.read_bytes(), saved)
        self.assertEqual(cold.mall.store.state.achievements['mail']['580']['items'], [[4017204, 1, 1]])


if __name__ == '__main__':
    unittest.main()
