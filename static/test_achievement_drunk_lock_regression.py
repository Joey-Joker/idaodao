"""Capture the real drunk challenge request's SOC/transaction-to-Registry wait."""
from concurrent.futures import Future
from pathlib import Path
from threading import Event, get_ident
from traceback import extract_stack
import json
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/mall'),
                str(CORE / 'static/identity')]

import family_drunk_protocol as drunk_wire
import native_family_drunk
from native_drunk_party import PartyVisit
import native_purchase_store as purchases
from native_raid_team import Registry
from static.skill_semantics import test_player_combat_session as fixture


class _ObservedRegistryLock:
    def __init__(self, lock, owner_thread, social_lock, transaction_lock):
        self.lock = lock
        self.owner_thread = owner_thread
        self.social_lock = social_lock
        self.transaction_lock = transaction_lock
        self.waiting = Event()
        self.evidence = None

    def acquire(self, blocking=True, timeout=-1):
        if get_ident() == self.owner_thread and blocking and not self.lock.acquire(False):
            self.evidence = dict(
                owns_social=self.social_lock._is_owned(),
                owns_transaction=self.transaction_lock._is_owned(),
                stack=[dict(file=Path(frame.filename).name, line=frame.lineno,
                             function=frame.name)
                       for frame in extract_stack(limit=16)],
            )
            self.waiting.set()
            return self.lock.acquire(True, 7 if timeout == -1 else timeout)
        return self.lock.acquire(blocking, timeout)

    def release(self):
        return self.lock.release()

    def __enter__(self):
        if not self.acquire():
            raise TimeoutError('bounded Registry-lock observation expired')
        return self

    def __exit__(self, *exc):
        self.release()

    def _is_owned(self):
        return self.lock._is_owned()


class AchievementDrunkLockRegressionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.PlayerCombatSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.owner = self.fixture.a
        self.assertIsInstance(self.owner.c.team.registry, Registry)
        self.registry = self.owner.c.team.registry

    def test_challenge_waits_for_registry_without_holding_social_or_transaction(self):
        owner = self.owner
        actor = owner.role['actor_id']
        request = owner.raw(drunk_wire.CHALLENGE_REQ, struct.pack('>Q', 0x1000000000000202),
                            flow=0x8e71)
        registry_lock = self.registry.lock
        transaction = purchases.transaction_lock(owner.store)
        probe = _ObservedRegistryLock(registry_lock, owner.thread.ident,
                                      owner.c.social.lock, transaction)
        result = Future()
        registry_lock.acquire()
        try:
            with patch.object(self.registry, 'lock', probe), patch.object(
                    native_family_drunk, 'formal_home_member', return_value=0x1000000000000101):
                owner.inbox.put((lambda: owner.c.family_drunk.handle_request(
                    drunk_wire.CHALLENGE_REQ, request), result))
                self.assertTrue(probe.waiting.wait(5),
                                '真实醉侠挑战请求未到达 Registry 获取点')
        finally:
            registry_lock.release()

        packets = result.result(timeout=8)
        self.assertTrue(packets)
        owner.close()
        self.assertFalse(owner.thread.is_alive(), 'socket owner thread did not stop')
        evidence = dict(
            event='eighth_drunk_challenge_registry_wait',
            actor=actor,
            owner_thread=owner.thread.ident,
            worker_returned=result.done(),
            registry_wait=probe.evidence,
        )
        print('EIGHTH_DRUNK_LOCK_EVIDENCE=' + json.dumps(evidence, ensure_ascii=False), flush=True)
        self.assertTrue(any(frame['file'] == 'native_family_drunk.py'
                            and frame['function'] == 'handle_request'
                            for frame in probe.evidence['stack']), evidence)
        self.assertFalse(probe.evidence['owns_social'], evidence)
        self.assertFalse(probe.evidence['owns_transaction'], evidence)

    def test_party_poll_holds_social_while_waiting_for_registry(self):
        owner = self.owner
        actor = owner.role['actor_id']
        lease = owner.c.team.lease
        key = 'eighth-' + str(actor)
        visit = PartyVisit(0, 1, (lease,), b'eighth-party-lock', 0,
                           {'family': 0x1000000000000202}, 0, 0,
                           self.registry.clock() + 30,
                           dict(leader=actor, key=key, members=[actor]))
        self.registry.drunk_visits.visits[key] = visit

        registry_lock = self.registry.lock
        social_lock = owner.c.social.lock
        transaction = purchases.transaction_lock(owner.store)
        probe = _ObservedRegistryLock(registry_lock, owner.thread.ident,
                                      social_lock, transaction)
        result = Future()
        registry_lock.acquire()
        try:
            with patch.object(self.registry, 'lock', probe):
                owner.inbox.put((lambda: self.registry.drunk_visits.poll(
                    owner.c.family_drunk), result))
                self.assertTrue(probe.waiting.wait(5),
                                '真实 PartyVisits.poll 未到达 Registry 获取点')
                registry_owner_acquired_social = social_lock.acquire(False)
                if registry_owner_acquired_social:
                    social_lock.release()
        finally:
            registry_lock.release()

        packets = result.result(timeout=8)
        owner.close()
        self.assertFalse(owner.thread.is_alive(), 'socket owner thread did not stop')
        evidence = dict(
            event='eighth_party_poll_registry_social_contention',
            actor=actor,
            owner_thread=owner.thread.ident,
            worker_returned=result.done(),
            owner_thread_stopped=not owner.thread.is_alive(),
            registry_owner_acquired_social=registry_owner_acquired_social,
            poll_wait=probe.evidence,
            returned_packets=len(packets),
        )
        print('EIGHTH_DRUNK_LOCK_EVIDENCE=' + json.dumps(evidence, ensure_ascii=False), flush=True)
        self.assertTrue(any(frame['file'] == 'native_drunk_party.py'
                            and frame['function'] == 'poll'
                            for frame in probe.evidence['stack']), evidence)
        self.assertFalse(probe.evidence['owns_social'], evidence)
        self.assertFalse(probe.evidence['owns_transaction'], evidence)
        self.assertTrue(registry_owner_acquired_social, evidence)


if __name__ == '__main__':
    unittest.main(verbosity=2)
