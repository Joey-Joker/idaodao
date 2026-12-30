from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import initial
import family_farm as farm
from native_purchase_store import ItemPolicy, PurchaseStore, State
from native_role_store import save_roles
from native_social import NativeSocial, SocialError
from role_appearance_store import store_path
from static.social import test_social_state as social_fixture


class FarmAchievementProgressTests(unittest.TestCase):
    def test_successful_farm_receipts_restore_care_and_harvest_progress(self):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.achievements['counters'] = {'1671': 1, '1646': 4}
        actions = ['crop_care', 'crop_help_care', 'crop_harvest',
                   'crop_help_harvest', 'crop_steal']
        state.social['operations'] = {
            f'{index:064x}': dict(action=action, family_id=7, at=1000)
            for index, action in enumerate(actions, 1)
        }
        role = dict(career=5, level=150)
        care = catalog()['requirements']['1671']
        harvest = catalog()['requirements']['1646']

        conditions = Conditions(state, role)
        self.assertEqual(conditions.value(care), 2)
        self.assertEqual(conditions.value(harvest), 4)

        for index in range(6, 17):
            action = 'crop_care' if index < 14 else 'crop_harvest'
            state.social['operations'][f'{index:064x}'] = dict(
                action=action, family_id=7, at=1000)

        conditions = Conditions(state, role)
        self.assertEqual(conditions.value(care), 10)
        self.assertEqual(conditions.value(harvest), 5)
        self.assertEqual(conditions.values()[1671], 10)
        self.assertEqual(conditions.values()[1646], 5)
        self.assertTrue(conditions.term(1671, 10))
        self.assertTrue(conditions.term(1646, 5))
        self.assertTrue(conditions.eligible(catalog()['definitions']['2375'], 0))
        self.assertTrue(conditions.eligible(catalog()['definitions']['2378'], 0))


class FarmAchievementTransactionTests(unittest.TestCase):
    def setUp(self):
        fixture = social_fixture.SocialStateTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.now = [1800000000]
        self.chief, self.helper = fixture.services
        self.policies = fixture.policies
        self.seed = 40101301
        for color in range(3):
            for helper in (False, True):
                for stolen in (False, True):
                    for tid, _ in farm.harvest_reward(self.seed, color, helper=helper, stolen=stolen)[1]:
                        self.policies[tid] = ItemPolicy('normal', 99)
        for store in fixture.stores:
            store.policies.update(self.policies)
            store.wall_clock = lambda: self.now[0]
        self.chief.join_alliance(self.chief.actor, 5)
        family = self.chief.create_family(
            self.chief.actor, fixture.request, request_key='a' * 64)['family']
        self.guild = family['id']
        self.plot = next(plot for plot in farm.open_plots(family)
                         if farm.plots()[plot][0] == farm.seed_kind(self.seed))
        self.position = dict(zip(('x', 'y'), farm.plots()[self.plot][4:6]))
        role = dict(fixture.roles[0], actor_id=self.chief.actor + 2, name='农场作物主人')
        save_roles(self.root / 'offline_roles.json', [*fixture.roles, role])
        owner_store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'],
                                    self.policies, wall_clock=lambda: self.now[0])
        self.owner = NativeSocial(SimpleNamespace(store=owner_store), role, self.chief.emit)
        for social in (self.helper, self.owner):
            draft = deepcopy(social.mall.store.state)
            draft.social.update(alliance_id=5, alliance_joined_at=self.now[0],
                                family_id=self.guild, joined_at=self.now[0])
            social.mall.store._commit(draft)
        self.services = (self.chief, self.helper, self.owner)
        for social in self.services:
            social.mall._restore = lambda: None
            social.mall.snapshot_packets = lambda state=None: []
            social.mall.money = lambda: b''
        self.rid = f'{farm.crop_rid("c" * 64):016x}'

    def crop(self, owner, *, ripe=False):
        planted = self.now[0] - (farm.TODDLER_SECONDS + farm.GROW_SECONDS if ripe else 0)
        crop = dict(seed=self.seed, owner=owner.actor, plot=self.plot, slot=0,
                    planted=planted, gathered=0)
        events = farm.care_events(self.rid, planted)
        if ripe:
            crop['care'] = [start for start, _, _ in events]
        else:
            self.now[0] = events[0][0]
        store = self.chief.mall.store
        draft = deepcopy(store.state)
        draft.social['owned_family'][farm.LEDGER] = {self.rid: crop}
        store._commit(draft)
        return crop

    def legacy(self, social, kind, count, saved=0):
        store = social.mall.store
        draft = deepcopy(store.state)
        actions = (farm.CARE_ACTION, farm.HELP_CARE_ACTION) if kind == 208 else (
            farm.HARVEST_ACTION, farm.HELP_HARVEST_ACTION)
        for index in range(count):
            draft.social['operations'][f'{index + 100:064x}'] = dict(
                action=actions[index % 2], family_id=self.guild, at=self.now[0] - 86400)
        draft.social['operations']['f' * 64] = dict(
            action=farm.STEAL_ACTION, family_id=self.guild, at=self.now[0] - 86400)
        draft.achievements = initial()
        draft.achievements['login_days'] = 3
        draft.achievements['counters'] = dict.fromkeys(
            ('1645', '1671', '1691') if kind == 208 else ('1646',), saved)
        store._commit(draft)

    def values(self, social):
        conditions = Conditions(social.mall.store.state, social.role)
        return tuple(conditions.value(catalog()['requirements'][rid])
                     for rid in ('1645', '1671', '1691', '1646'))

    def cold(self, social):
        store = PurchaseStore(social.mall.store.path, social.actor, self.policies,
                              wall_clock=lambda: self.now[0])
        mall = SimpleNamespace(store=store, _restore=lambda: None,
                               snapshot_packets=lambda state=None: [], money=lambda: b'')
        return NativeSocial(mall, social.role, social.emit)

    def operate(self, social, mid, *, helper=False, token='b' * 64):
        args = (int(helper), int(self.rid, 16), self.seed, farm.FAMILY)
        return social.manage_family_crop(
            self.guild, self.guild, mid, args, self.position, 1000, token)

    def test_owner_care_retains_legacy_receipts_and_higher_saved_counts(self):
        crop = self.crop(self.chief)
        self.legacy(self.chief, 208, 9, saved=14)
        active = farm.care_state(self.rid, crop, self.now[0])[1]
        mid = next(mid for mid, event in farm.CARE_REQUESTS.items() if event == active[1])
        self.operate(self.chief, mid)
        self.assertEqual(self.values(self.chief), (15, 15, 15, 0))
        self.assertEqual(self.values(self.cold(self.chief)), (15, 15, 15, 0))
        store = self.chief.mall.store
        saved = store.path.read_bytes()
        self.operate(self.chief, mid)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(self.values(self.chief), (15, 15, 15, 0))

    def test_help_care_is_atomic_for_three_roles_and_restores_old_count(self):
        from family_donation import MIN_DONATION

        crop = self.crop(self.owner)
        self.legacy(self.helper, 208, 9, saved=3)
        active = farm.care_state(self.rid, crop, self.now[0])[1]
        mid = next(mid for mid, event in farm.CARE_REQUESTS.items() if event == active[1])
        before = [(social.mall.store.path.read_bytes(), deepcopy(social.mall.store.state))
                  for social in self.services]
        observer = self.cold(self.helper)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('farm journal failed')):
            with self.assertRaisesRegex(OSError, 'farm journal failed'):
                self.operate(self.helper, mid, helper=True)
        for social, (raw, state) in zip(self.services, before):
            self.assertEqual(social.mall.store.path.read_bytes(), raw)
            self.assertEqual(social.mall.store.state, state)
        self.assertEqual(self.values(observer), (9, 9, 9, 0))

        self.operate(self.helper, mid, helper=True)
        for social in (self.helper, observer, self.cold(self.helper)):
            self.assertEqual(self.values(social), (10, 10, 10, 0))
            self.assertTrue(Conditions(social.mall.store.state, social.role).eligible(
                catalog()['definitions']['2375'], self.now[0]))
        for social in (self.chief, self.owner):
            self.assertEqual(self.values(self.cold(social)), (0, 0, 0, 0))
        self.assertEqual(self.helper.mall.store.state.wallets['bound_silver'],
                         before[1][1].wallets['bound_silver'] + farm.CARE_REWARD)
        self.assertEqual(len(self.owner.mall.store.state.social[farm.MAIL]), 1)
        for social in self.services:
            store = social.mall.store
            saved = store.path.read_bytes()
            self.operate(self.helper, mid, helper=True)
            self.assertEqual(store.path.read_bytes(), saved)
        self.helper.donate(MIN_DONATION, 'd' * 64)
        self.helper.mall.nonce = 'farm-next-session'
        self.helper.donate(MIN_DONATION, 'e' * 64)
        self.assertNotIn('d' * 64, self.helper.mall.store.state.social['operations'])
        self.helper.leave_family(self.helper.actor, request_key='9' * 64)
        self.assertEqual(self.values(self.cold(self.helper)), (10, 10, 10, 0))

    def test_help_harvest_preserves_receipts_and_counts_only_helper(self):
        self.crop(self.owner, ripe=True)
        self.legacy(self.helper, 209, 4)
        before = [(social.mall.store.path.read_bytes(), deepcopy(social.mall.store.state))
                  for social in self.services]
        observer = self.cold(self.helper)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('farm journal failed')):
            with self.assertRaisesRegex(OSError, 'farm journal failed'):
                self.operate(self.helper, farm.HARVEST_REQ, helper=True)
        for social, (raw, state) in zip(self.services, before):
            self.assertEqual(social.mall.store.path.read_bytes(), raw)
            self.assertEqual(social.mall.store.state, state)

        self.operate(self.helper, farm.HARVEST_REQ, helper=True)
        for social in (self.helper, observer, self.cold(self.helper)):
            self.assertEqual(self.values(social), (0, 0, 0, 5))
            self.assertTrue(Conditions(social.mall.store.state, social.role).eligible(
                catalog()['definitions']['2378'], self.now[0]))
        for social in (self.chief, self.owner):
            self.assertEqual(self.values(self.cold(social)), (0, 0, 0, 0))
        for tid, count in farm.harvest_reward(self.seed, 2, helper=True)[1]:
            self.assertEqual(sum(item.count for item in self.helper.mall.store.state.items
                                 if item.template_id == tid), count)
        owner = self.cold(self.owner).mall.store.state
        self.assertEqual(len(owner.social[farm.MAIL]), 1)
        ledger = self.cold(self.chief).mall.store.state.social['owned_family'][farm.LEDGER]
        self.assertEqual(ledger[self.rid]['gathered'], 1)
        saved = [social.mall.store.path.read_bytes() for social in self.services]
        self.operate(self.cold(self.helper), farm.HARVEST_REQ, helper=True)
        self.assertEqual([social.mall.store.path.read_bytes() for social in self.services], saved)

    def test_owner_harvest_preserves_higher_count_after_replay_and_cold_load(self):
        self.crop(self.chief, ripe=True)
        self.legacy(self.chief, 209, 4, saved=35)
        self.operate(self.chief, farm.HARVEST_REQ)
        self.assertEqual(self.values(self.chief), (0, 0, 0, 36))
        saved = self.chief.mall.store.path.read_bytes()
        cold = self.cold(self.chief)
        self.operate(cold, farm.HARVEST_REQ)
        self.assertEqual(self.values(cold), (0, 0, 0, 36))
        self.assertEqual(cold.mall.store.path.read_bytes(), saved)

    def test_interrupted_three_role_harvest_recovers_committed_progress_once(self):
        from native_purchase_store import _FAMILY_JOURNAL, _replace_purchase_bytes

        self.crop(self.owner, ripe=True)
        self.legacy(self.helper, 209, 4)
        helper_path = self.helper.mall.store.path
        owner_path = self.owner.mall.store.path
        before_helper, before_owner = helper_path.read_bytes(), owner_path.read_bytes()

        def interrupted(path, data):
            if path == helper_path:
                raise OSError('farm helper file interrupted')
            _replace_purchase_bytes(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=interrupted):
            self.operate(self.helper, farm.HARVEST_REQ, helper=True)
        self.assertTrue((self.root / _FAMILY_JOURNAL).is_file())
        self.assertEqual(helper_path.read_bytes(), before_helper)
        self.assertEqual(owner_path.read_bytes(), before_owner)
        cold = self.cold(self.helper)
        self.assertFalse((self.root / _FAMILY_JOURNAL).exists())
        self.assertEqual(self.values(cold), (0, 0, 0, 5))
        self.assertEqual(len(self.cold(self.owner).mall.store.state.social[farm.MAIL]), 1)
        ledger = self.cold(self.chief).mall.store.state.social['owned_family'][farm.LEDGER]
        self.assertEqual(ledger[self.rid]['gathered'], 1)
        saved = [social.mall.store.path.read_bytes() for social in self.services]
        self.operate(cold, farm.HARVEST_REQ, helper=True)
        self.assertEqual([social.mall.store.path.read_bytes() for social in self.services], saved)

    def test_actual_steal_does_not_count_as_harvest_for_either_role(self):
        self.crop(self.owner, ripe=True)
        self.legacy(self.helper, 209, 4)
        self.helper.leave_family(self.helper.actor, request_key='d' * 64)
        home = self.helper.create_family(self.helper.actor, dict(
            name='农场另一帮', word='田', logo=1, npc=0), request_key='e' * 64)['family']['id']
        args = (int(self.rid, 16), self.seed, farm.FAMILY)
        self.helper.manage_family_crop(self.guild, home, farm.STEAL_REQ, args,
                                       self.position, 1000, 'b' * 64)
        self.assertEqual(self.values(self.cold(self.helper)), (0, 0, 0, 4))
        self.assertEqual(self.values(self.cold(self.owner)), (0, 0, 0, 0))
        self.assertEqual(len(self.cold(self.owner).mall.store.state.social[farm.MAIL]), 1)
        saved = [social.mall.store.path.read_bytes() for social in self.services]
        self.helper.manage_family_crop(self.guild, home, farm.STEAL_REQ, args,
                                       self.position, 1000, 'b' * 64)
        with self.assertRaises(SocialError):
            self.helper.manage_family_crop(self.guild, home, farm.STEAL_REQ, args,
                                           self.position, 1000, '8' * 64)
        self.assertEqual([social.mall.store.path.read_bytes() for social in self.services], saved)

    def test_invalid_care_and_unripe_harvest_do_not_record_success(self):
        crop = self.crop(self.chief)
        self.legacy(self.chief, 208, 9)
        active = farm.care_state(self.rid, crop, self.now[0])[1]
        mid = next(mid for mid, event in farm.CARE_REQUESTS.items() if event != active[1])
        store = self.chief.mall.store
        saved = store.path.read_bytes()
        for request in (mid, farm.HARVEST_REQ):
            with self.subTest(mid=request), self.assertRaises(SocialError):
                self.operate(self.chief, request)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual(self.values(self.cold(self.chief)), (9, 9, 9, 0))


if __name__ == '__main__':
    unittest.main()
