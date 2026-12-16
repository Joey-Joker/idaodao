"""原歌曲→兔书最小组合；保留原方法，仅记录实际失败与发送完成。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import socket
import sys
import time
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]
import test_fashion_youyu_auto_session as original
import fashion_youyu_effects as effects
from native_power4 import Power4Ticker

METHODS = (
    'test_song_commits_original_child_once_for_both_connections',
    'test_rabbit_books_join_relink_and_restore_speed_through_actual_sockets',
)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(original.YouyuAutoSessionTests(name) for name in METHODS)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence-stem', default='next5_historical_reverse_pair_after_import')
    args = parser.parse_args()
    evidence = CORE.parent / 'fashion_continue_20261126'
    destination = evidence / (args.evidence_stem + '.result.json')
    if destination.exists():
        raise FileExistsError(destination)
    watched = [Path(__file__).resolve(), CORE / 'mall_purchase_conditions.py',
               CORE / 'native_mall_catalog.py', CORE / 'native_mall.py',
               CORE / 'static/learning/test_fashion_youyu_auto_session.py',
               CORE / 'static/test_career_session_integration.py',
               *[CORE / name for name in ('fashion_youyu_cast.py', 'fashion_youyu_effects.py',
                   'fashion_youyu_transaction.py', 'fashion_youyu_groups.py',
                   'fashion_follow_motion.py', 'native_power4.py', 'career_session.py')]]
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    events = []
    active = {'test': None}
    counts = Counter()
    started = time.monotonic()

    def record(kind, **fields):
        events.append(dict(kind=kind, test=active['test'], elapsed=time.monotonic() - started, **fields))

    validate = effects.validate_owner
    send = socket.socket.sendall
    poll = Power4Ticker.poll

    def observed_validate(snapshot, entry, context, *, allow_motion=False, life_only=False):
        counts['validate_owner_calls'] += 1
        try:
            return validate(snapshot, entry, context, allow_motion=allow_motion, life_only=life_only)
        except ValueError as error:
            pairs = dict(entry=(snapshot.entry_id, id(entry)), actor=(snapshot.lease.actor, entry.actor),
                scope=(snapshot.entry_scope, entry.scope), generation=(snapshot.generation, entry.generation),
                cancellation=(snapshot.cancellation, entry.cancellation_serial),
                serial=(snapshot.serial, entry.serial), state=(snapshot.before, entry.state),
                profile=(snapshot.profile_sha, effects._profile_hash(entry.profile)),
                context_scope=(snapshot.context['scope'], context['scope']),
                position=(snapshot.context['position'], context['position']),
                wire_position=(snapshot.context['wire_position'], context['wire_position']),
                follow=(effects.follow_selection(snapshot.context), effects.follow_selection(context)),
                powers=(snapshot.context['powers'], context['powers']))
            record('original_validate_owner_rejected', reason=str(error), actor=entry.actor,
                   allow_motion=allow_motion, life_only=life_only, observed_at=snapshot.observed_at,
                   differences={k:dict(before=repr(a), after=repr(b)) for k, (a,b) in pairs.items() if a != b})
            raise

    def observed_send(sock, data, *args, **kwargs):
        result = send(sock, data, *args, **kwargs)
        raw = bytes(data)
        if len(raw) >= 16:
            packet = raw[4:]
            opcode = int.from_bytes(packet[4:8], 'big')
            counts['socket_send_complete'] += 1
            if opcode in (0xd41, 0xd42, 0x15f):
                record('socket_send_complete', fd=sock.fileno(), opcode=hex(opcode),
                       packet_sha256=hashlib.sha256(packet).hexdigest(), raw_hex=packet.hex())
        return result

    def observed_poll(ticker):
        previous = ticker.store.state.powers.get(4)
        result = poll(ticker)
        current = ticker.store.state.powers.get(4)
        if previous != current:
            record('actual_power4_tick', actor=ticker.store.actor, before=previous, after=current,
                   ticker_last=ticker.last, ticker_credit=ticker.credit)
        return result

    class Result(unittest.TextTestResult):
        def startTest(self, test):
            active['test'] = test.id()
            record('test_start')
            super().startTest(test)

        def capture(self, test, error):
            tb = error[2]
            frames = []
            while tb is not None:
                frame = tb.tb_frame
                row = dict(file=frame.f_code.co_filename, line=tb.tb_lineno, function=frame.f_code.co_name)
                if frame.f_code.co_name in METHODS:
                    local = frame.f_locals
                    players = local['players'] if 'players' in local else [local[k] for k in ('a','b') if k in local]
                    row['players'] = []
                    for player in players:
                        owner = player.c.fashion_youyu
                        entry = player.c.active[0].entry_skills
                        group = owner.tx.manager.groups.active.get(owner.tx.manager.groups.members.get(owner.tx.lease.token))
                        row['players'].append(dict(actor=entry.actor, last_result=entry.last_result,
                            group=None if group is None else dict(token=group.token, version=group.version,
                                actors=[m.lease.actor for m in group.members]),
                            follow=repr(owner.follow_state),
                            transaction=repr(owner.tx.active),
                            snapshot_present=owner.tx.lease.token in owner.manager.snapshots))
                    for key in ('joined','received'):
                        if key in local:
                            row[key+'_opcodes'] = [[hex(int.from_bytes(p[4:8], 'big')) for p in batch]
                                                   for batch in local[key]]
                frames.append(row)
                tb = tb.tb_next
            record('original_test_failure', error=str(error[1]), frames=frames)

        def addFailure(self, test, error):
            self.capture(test, error)
            super().addFailure(test, error)

        def addError(self, test, error):
            self.capture(test, error)
            super().addError(test, error)

        def stopTest(self, test):
            record('test_stop', logical_now=vars(test).get('now'))
            super().stopTest(test)

    with patch.object(effects, 'validate_owner', observed_validate), \
         patch.object(socket.socket, 'sendall', observed_send), \
         patch.object(Power4Ticker, 'poll', observed_poll):
        result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(load_tests(None, None, None))
    after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}
    data = dict(schema='next5-historical-original-reverse-pair-v1',
        tests_run=result.testsRun, successful=result.wasSuccessful(), duration_seconds=time.monotonic()-started,
        failures=[dict(test=str(t), traceback=tb) for t,tb in result.failures],
        errors=[dict(test=str(t), traceback=tb) for t,tb in result.errors],
        original_method_order=list(METHODS), original_methods_unchanged=True,
        clocks_modified=False, extra_socket_receives=0, extra_poll_rounds=0,
        observations=events, counters=dict(counts),
        source_sha256_before=before, source_sha256_after=after, source_stable=before==after,
        product_edits=[], historical_root_cause_confirmed=False,
        observation_boundary='Every original call is forwarded once; only failures and completed sends/ticks are recorded. Observation adds wall time; this is a current run, not a historical replay.')
    with destination.open('x', encoding='utf-8') as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    print(json.dumps(dict(result=str(destination), tests_run=result.testsRun, successful=result.wasSuccessful(),
                          source_stable=before==after, duration_seconds=data['duration_seconds']), ensure_ascii=False))
    return 0 if result.wasSuccessful() and before==after else 1


if __name__ == '__main__':
    sys.exit(main())
