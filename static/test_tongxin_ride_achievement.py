import os
import sys
from copy import deepcopy
import unittest
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory

XVERSION_ACCESS_ATTEMPTS = []


def _deny_xversion_access(event, args):
    if event not in {'open', 'os.listdir', 'os.scandir', 'os.stat'}:
        return
    for value in args:
        if isinstance(value, (str, bytes, os.PathLike)):
            if 'xversion' in os.fsdecode(os.fspath(value)).lower():
                XVERSION_ACCESS_ATTEMPTS.append((event, os.fsdecode(os.fspath(value))))
                raise PermissionError('XVersion access is prohibited')


sys.addaudithook(_deny_xversion_access)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fashion_lotus_guests import AircraftView, Invitation, LotusGuests
from skill_support import SKILL_RESTRICTED
from role_appearance_store import store_path
from native_purchase_store import PurchaseStore
from achievement_catalog import catalog
from achievement_progress import Conditions


class TongxinRideAchievementTests(unittest.TestCase):
    def test_lotus_boarding_save_failure_rolls_back_and_retry_counts_both_roles(self):
        owner = SimpleNamespace(actor=1, token='owner')
        guest = SimpleNamespace(actor=2, token='guest')
        group = {'aircraft': 7, 'scope': (1, 2, 'scene', 0), 'vehicle': 1,
                 'boarded': False, 'position': (0, 0, 0, 0), 'carousel_seats': {},
                 'glider': SimpleNamespace(guest_capacity=1, guest_seat=5)}
        invite_scope = (2, 2, 'scene', 0)
        invite = Invitation(owner, guest, group, invite_scope, 100, delivered=True)
        entry = SimpleNamespace(scope=('old',), state={'old': True}, serial=4)

        with TemporaryDirectory() as directory:
            root = Path(directory)
            stores = {actor: PurchaseStore(store_path(root, actor), actor, {}) for actor in (1, 2)}
            for actor, partner in ((1, 2), (2, 1)):
                proposed = deepcopy(stores[actor].state)
                proposed.social['tongxin'] = {'partner': partner, 'id': 91, 'created_at': 1}
                stores[actor]._commit(proposed)

            class Registry:
                lock = RLock()
                clock = staticmethod(lambda: 1)

                @staticmethod
                def _peer(lease):
                    return SimpleNamespace(social_store=stores[lease.actor])

            guests = LotusGuests(Registry())
            guests._valid = lambda current: True
            guests._free_guest_place = lambda current_guest, current_group: True

            def show_aircraft(lease, scope, aircraft_owner, aircraft_group):
                guests.views.setdefault(lease.token, {})[aircraft_group['aircraft']] = AircraftView(
                    scope, aircraft_owner, 1)
                return [b'enter']

            def add_carousel_guest(current_entry, scope, owner_actor):
                current_entry.scope = scope
                current_entry.state = {'owner': owner_actor}
                current_entry.serial += 1
                return [b'carousel']

            guests._show_aircraft = show_aircraft
            guests.offers[(guest.token, owner.actor)] = invite

            from native_purchase_store import _replace_purchase_bytes

            fail_journal = True

            def fail_first_save(path, data):
                nonlocal fail_journal
                if fail_journal:
                    fail_journal = False
                    raise OSError('fixture journal failure')
                return _replace_purchase_bytes(path, data)

            with (patch('fashion_shangwan.add_carousel_guest', side_effect=add_carousel_guest),
                  patch('fashion_lotus_guests.lotus.near', return_value=True),
                  patch('fashion_lotus_guests.lotus.invite_answer_result',
                        side_effect=lambda actor, agreed, result: ('answer', agreed, result)),
                  patch('fashion_lotus_guests._board', return_value=b'board')):
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_first_save):
                    failed = guests.answer(guest, invite_scope, owner.actor, True, (0, 0, 0, 0), entry=entry)
                self.assertEqual(failed, [])
                self.assertNotIn(guest.token, guests.riders)
                self.assertNotIn(guest.token, guests.views)
                self.assertEqual(invite.board_slot, -1)
                self.assertEqual((entry.scope, entry.state, entry.serial), (('old',), {'old': True}, 4))
                self.assertIsNone(invite.carousel_guest_buff)
                self.assertNotIn('counters', stores[1].state.achievements)
                self.assertNotIn('counters', stores[2].state.achievements)
                for store in stores.values():
                    reloaded = PurchaseStore(store.path, store.actor, {})
                    self.assertNotIn('counters', reloaded.state.achievements)
                self.assertEqual(guests.notices[owner.token][-1][2],
                                 ('answer', True, SKILL_RESTRICTED))

                retry = Invitation(owner, guest, group, invite_scope, 100, delivered=True)
                guests.offers[(guest.token, owner.actor)] = retry
                boarded = guests.answer(guest, invite_scope, owner.actor, True, (0, 0, 0, 0), entry=entry)
                self.assertEqual(boarded, [b'enter', b'carousel', b'board'])
                self.assertIs(guests.riders[guest.token], retry)
                self.assertEqual(retry.board_slot, 5)
                self.assertEqual(retry.carousel_guest_buff, (entry, entry.serial))
                for store in stores.values():
                    self.assertEqual(store.state.achievements['counters']['6634'], 1)
                    reloaded = PurchaseStore(store.path, store.actor, {})
                    self.assertEqual(reloaded.state.achievements['counters']['6634'], 1)
                    self.assertEqual(Conditions(reloaded.state, {}).value(
                        catalog()['requirements']['6634']), 1)
                self.assertEqual(guests.notices[owner.token][-1][2], ('answer', True, 0))

                from fashion_ground_passenger import record_tongxin_ride
                stores[2].state.social['tongxin']['id'] = 92
                record_tongxin_ride(Registry(), owner, guest)
                self.assertEqual((stores[1].state.achievements['counters']['6634'],
                                  stores[2].state.achievements['counters']['6634']), (1, 1))
                stores[2].state.social['tongxin']['id'] = 91
                stores[2].state.social['tongxin']['partner'] = 3
                record_tongxin_ride(Registry(), owner, guest)
                self.assertEqual((stores[1].state.achievements['counters']['6634'],
                                  stores[2].state.achievements['counters']['6634']), (1, 1))
                self.assertEqual(XVERSION_ACCESS_ATTEMPTS, [])


if __name__ == '__main__':
    unittest.main()
