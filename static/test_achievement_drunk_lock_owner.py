"""Drunk-team polling must follow Registry-before-social lock order."""
from pathlib import Path
from threading import Event, Lock, RLock, Thread
from types import SimpleNamespace as NS
import json
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from native_raid_team import Registry


class _ObservedRegistryLock:
    def __init__(self, lock):
        self.lock = lock
        self.waiting = Event()

    def acquire(self, blocking=True, timeout=-1):
        if self.lock.acquire(False):
            return True
        if not blocking:
            return False
        self.waiting.set()
        return self.lock.acquire(True, timeout)

    def release(self):
        self.lock.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


class AchievementDrunkLockOwnerTests(unittest.TestCase):
    def test_eighth_party_poll_does_not_hold_social_while_waiting_for_registry(self):
        registry = Registry()
        observed = _ObservedRegistryLock(registry.lock)
        registry.lock = observed
        social_lock = RLock()
        service = NS(c=NS(team=NS(actor=1, lease=object()),
                          social=NS(lock=social_lock)))
        poll_done = Event()
        owner_result = {}
        poll_errors = []

        def hold_registry_then_social():
            with observed:
                owner_result['poll_waited_for_registry'] = observed.waiting.wait(3)
                owner_result['social_acquired_while_holding_registry'] = social_lock.acquire(timeout=.25)
                if owner_result['social_acquired_while_holding_registry']:
                    social_lock.release()

        def poll_party():
            try:
                registry.drunk_visits.poll(service)
            except BaseException as error:
                poll_errors.append(repr(error))
            finally:
                poll_done.set()

        holder = Thread(target=hold_registry_then_social, name='eighth-drunk-registry-owner')
        poller = Thread(target=poll_party, name='eighth-drunk-party-poll')
        try:
            holder.start()
            poller.start()
            holder.join(5)
            poller.join(5)
        finally:
            if holder.is_alive() or poller.is_alive():
                # The holder's bounded lock probe releases Registry before cleanup joins.
                holder.join(3)
                poller.join(3)

        result = dict(event='eighth_drunk_lock_owner', owner=owner_result,
                      poll_completed=poll_done.is_set(), holder_alive=holder.is_alive(),
                      poller_alive=poller.is_alive(), errors=poll_errors)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        self.assertFalse(holder.is_alive(), result)
        self.assertFalse(poller.is_alive(), result)
        self.assertTrue(poll_done.is_set(), result)
        self.assertTrue(owner_result.get('poll_waited_for_registry'), result)
        self.assertTrue(owner_result.get('social_acquired_while_holding_registry'), result)
        self.assertEqual(poll_errors, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
