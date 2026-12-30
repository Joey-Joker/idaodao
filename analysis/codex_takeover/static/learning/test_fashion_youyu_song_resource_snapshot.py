"""真实 SONG 连接的资源快照窗口；必须由主方安排单项串行执行。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import traceback
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]
import test_fashion_youyu_auto_session as auto
import fashion_youyu_effects as effects
from fashion_youyu_protocol import DUET_CHILDREN, SONG
from native_power4 import Power4Ticker, original_spec
from test_fashion_youyu_cast import request as cast

REPORT = CORE.parent / 'fashion_continue_20261126/continuation_song_diagnosis.txt'
REASON = 'Youyu owner changed before effects commit'


class SongResourceSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.observed_files = [CORE / name for name in (
            'fashion_youyu_effects.py', 'fashion_youyu_cast.py', 'fashion_youyu_transaction.py',
            'fashion_youyu_peers.py', 'native_fashion_summons.py', 'native_power4.py',
            'career_session.py', 'native_gameplay.py',
            'static/learning/test_fashion_youyu_auto_session.py',
            'static/learning/test_fashion_youyu_song_resource_snapshot.py',
        )]
        self.loaded_cast = Path(sys.modules['fashion_youyu_cast'].__file__).resolve()
        self.observed_files.append(self.loaded_cast)
        self.before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.observed_files}
        self.addCleanup(self.record_evidence)
        self.path = auto.YouyuAutoSessionTests('test_song_commits_original_child_once_for_both_connections')
        self.addCleanup(self.path.doCleanups)
        self.path.setUp()

    def record_evidence(self):
        after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.observed_files}
        with REPORT.open('a', encoding='utf-8') as stream:
            stream.write('\n真实 SONG 资源快照专项执行事件（最终通过/失败以本次 unittest 原输出为准）：\n')
            json.dump(dict(test=self.id(), historical_root_cause_confirmed=False, events=self.events,
                           loaded_cast_file=str(self.loaded_cast),
                           loaded_cast_sha256=self.before[str(self.loaded_cast)],
                           source_sha256_before=self.before, source_sha256_after=after),
                      stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        self.assertEqual(after, self.before, 'Sources changed while the diagnostic was executing')

    def test_target_power4_tick_is_published_before_next_song_request(self):
        path = self.path
        a, b, actor, target = path.duet_pair(2020058, SONG)
        entry = a.c.active[0].entry_skills
        owner = b.c.fashion_youyu
        token = owner.tx.lease.token
        ticker = b.c.active[1].power4
        self.assertIs(type(ticker), Power4Ticker)
        maximum, restore = original_spec(b.c.profile)
        self.assertGreater(restore, 0, 'Actual profile must have a positive Power4 restore literal')
        store = ticker.store
        proposed = copy.deepcopy(store.state)
        proposed.powers[4] = (0, maximum)
        store._commit(proposed)
        ticker.effect.powers[4] = proposed.powers[4]
        tick_time = [1000.]
        tick_snapshots = []
        failures = []
        validations = []
        real_tick = ticker.poll
        real_validate = effects.validate_owner

        def observed_tick():
            published = path.casts.snapshots[token]
            before = store.state.powers[4]
            packets = real_tick()
            after = store.state.powers[4]
            if after != before:
                tick_snapshots.append(published)
                receipt = store._resource_tick_receipts[-1]
                callers = traceback.extract_stack(limit=7)[:-1]
                self.events.append(dict(event='ordinary_power4_tick_after_target_publish', actor=target,
                    before=before, after=after, published_power4=published.context['powers'][4],
                    observed_at=published.observed_at, registry_now=path.now, ticker_now=tick_time[0],
                    snapshot_sequence=published.context['native_position_sequence'], sample_sequence=b.sequence,
                    receipt=dict(index=receipt.index, producer=type(receipt.producer).__name__,
                                 before=receipt.before.powers[4], after=receipt.after.powers[4]),
                    caller=[dict(file=f.filename, line=f.lineno, function=f.name) for f in callers]))
                self.assertEqual(published.context['powers'][4], before)
                self.assertEqual(published.context['native_position_sequence'], b.sequence)
                self.assertEqual((before, after), ((0, maximum), (min(maximum, restore), maximum)))
                self.assertEqual(receipt.index, 4)
                self.assertIs(receipt.producer, ticker)
                self.assertEqual((receipt.before.powers[4], receipt.after.powers[4]), (before, after))
                self.assertEqual((Path(callers[-1].filename).name, callers[-1].name),
                                 ('native_gameplay.py', 'poll_replies'))
            return packets

        def observed_validate(snapshot, current, context, *, allow_motion=False, life_only=False):
            try:
                result = real_validate(snapshot, current, context, allow_motion=allow_motion, life_only=life_only)
            except ValueError as error:
                if str(error) == REASON:
                    pairs = dict(
                        entry_id=(snapshot.entry_id, id(current)), actor=(snapshot.lease.actor, current.actor),
                        entry_scope=(snapshot.entry_scope, current.scope),
                        generation=(snapshot.generation, current.generation),
                        cancellation=(snapshot.cancellation, current.cancellation_serial),
                        serial=(snapshot.serial, current.serial), state=(snapshot.before, current.state),
                        profile_sha=(snapshot.profile_sha, effects._profile_hash(current.profile)),
                        context_scope=(tuple(snapshot.context['scope']), tuple(context['scope'])),
                        follow=(effects.follow_selection(snapshot.context), effects.follow_selection(context)))
                    if not allow_motion:
                        pairs.update(position=(tuple(snapshot.context['position']), tuple(context['position'])),
                                     wire_position=(tuple(snapshot.context['wire_position']), tuple(context['wire_position'])))
                    before, after = snapshot.context['powers'], context['powers']
                    pairs['powers'] = (before[0], after[0]) if life_only else (before, after)
                    differences = {key: dict(before=repr(old), after=repr(new))
                                   for key, (old, new) in pairs.items() if old != new}
                    power_indices = [key for key in before.keys() | after.keys()
                                     if key not in before or key not in after or before[key] != after[key]]
                    tx = (a if current.actor == actor else b).c.fashion_youyu.tx
                    job = tx.active
                    detail = dict(event='original_validate_owner_rejected', reason=str(error), actor=current.actor,
                        source_actor=actor, target_actor=target, differences=differences, power_indices=power_indices,
                        allow_motion=allow_motion, life_only=life_only,
                        job_phase=job.phase if job is not None else None,
                        job_skill=job.effects.skill if job is not None else None,
                        uses_tick_snapshot=bool(tick_snapshots) and snapshot is tick_snapshots[0],
                        effects_target_is_tick_snapshot=job is not None and bool(tick_snapshots)
                            and job.effects.target is tick_snapshots[0],
                        caller=[dict(file=f.filename, line=f.lineno, function=f.name)
                                for f in traceback.extract_stack(limit=7)[:-1]],
                        exception_trace=[dict(file=f.filename, line=f.lineno, function=f.name)
                                         for f in traceback.extract_tb(error.__traceback__)])
                    failures.append(detail)
                    self.events.append(detail)
                raise
            if current.actor == target:
                detail = dict(event='original_validate_owner_accepted', actor=current.actor,
                    snapshot_power4=snapshot.context['powers'][4], current_power4=context['powers'][4],
                    powers_equal=snapshot.context['powers'] == context['powers'],
                    allow_motion=allow_motion, life_only=life_only,
                    uses_pre_tick_snapshot=bool(tick_snapshots) and snapshot is tick_snapshots[0],
                    caller=[dict(file=f.filename, line=f.lineno, function=f.name)
                            for f in traceback.extract_stack(limit=7)[:-1]])
                validations.append(detail)
                self.events.append(detail)
            return result

        def place(flow, target_x, *, advance_tick=False):
            path.sample(b, x=target_x)
            if advance_tick:
                tick_time[0] += 1.05
            path.pump(b)
            if advance_tick:
                self.assertEqual(len(tick_snapshots), 1)
                published = path.casts.snapshots[token]
                current_powers = owner.tx.context()['powers']
                previous_powers = tick_snapshots[0].context['powers']
                self.assertEqual(previous_powers.keys(), current_powers.keys())
                changed_indices = [key for key in previous_powers if previous_powers[key] != current_powers[key]]
                self.events.append(dict(event='target_snapshot_after_completed_pump', flow=flow,
                    published_power4=published.context['powers'][4], current_power4=store.state.powers[4],
                    published_powers=published.context['powers'], owner_context_powers=current_powers,
                    changed_power_indices=changed_indices,
                    powers_equal=published.context['powers'] == current_powers,
                    is_pre_tick_snapshot=published is tick_snapshots[0],
                    reply_iterator_exhausted=owner._reply_iterator is None))
                self.assertEqual(changed_indices, [4])
                self.assertEqual(published.context['powers'], current_powers,
                                 'Completed target pump must publish its current resources before the source request')
                self.assertIsNot(published, tick_snapshots[0])
                self.assertIsNone(owner._reply_iterator)
                self.assertEqual(tick_snapshots[0].context['powers'][4], (0, maximum))
                self.assertEqual(store.state.powers[4], (min(maximum, restore), maximum))
            request = cast(actor, target, sid=SONG, flow=flow)
            self.assertEqual(a.c.handle_request(0x172, request), [])
            query = a.sent[-1]
            self.assertEqual(query['type'], 'fashion_placement_query')
            self.assertEqual(query['payload']['position'], [target_x, 20000, 3000])
            self.assertEqual(query['payload']['target_actor'], str(target))
            path.sample(a)
            self.assertTrue(a.terrain.receive(dict(query['payload'], kind='fashion_placement_result', known=True,
                                                  cylinder_ok=True, summon_ok=None, sample_sequence=a.sequence)))
            return request

        with patch.object(ticker, 'clock', lambda: tick_time[0]):
            b.c.active[1].reset_power4()
            self.assertEqual(real_tick(), [])
            with patch.object(ticker, 'poll', observed_tick), patch.object(effects, 'validate_owner', observed_validate):
                for child in DUET_CHILDREN[SONG]:
                    self.assertNotIn(child, a.c.profile['skills'])
                    denied = a.c.handle_request(0x172, cast(actor, target, sid=child))
                    self.assertEqual([int.from_bytes(p[4:8], 'big') for p in denied], [0x17d])
                place(70, 10002)
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in path.pump(a)))
                self.assertEqual(entry.last_result['reason'], 'target_out_of_range')
                self.assertNotIn(SONG, a.c.world_mobs.cooldowns)
                self.assertEqual(failures, [])
                request = place(71, 10001, advance_tick=True)
                received = path.duet_packets(a, b, target_x=10001)
                self.assertTrue(entry.last_result['accepted'], entry.last_result)
                self.assertEqual(failures, [])
                prepared = [v for v in validations if v['caller'][-1]['function'] == 'prepare_side']
                self.assertTrue(prepared, validations)
                for validation in prepared:
                    self.assertEqual((validation['snapshot_power4'], validation['current_power4']),
                                     ((min(maximum, restore), maximum), (min(maximum, restore), maximum)))
                    self.assertTrue(validation['powers_equal'])
                    self.assertFalse(validation['uses_pre_tick_snapshot'])
                    self.assertEqual((validation['allow_motion'], validation['life_only']), (False, False))
                for player, packets, other in zip((a, b), received, (target, actor)):
                    phases = [struct.unpack_from('>IQQBQHH', p, 12) for p in packets
                              if int.from_bytes(p[4:8], 'big') == 0x15f
                              and int.from_bytes(p[12:16], 'big') in DUET_CHILDREN[SONG] | {SONG}]
                    self.assertEqual(phases, [(SONG, actor, 0, 1, target, 71, 1),
                                              (20201219, actor, 0, 1, target, 71, 0x101)])
                    own = player.c.role['actor_id']
                    buffs = player.c.active[0].entry_skills.state['buffs'][str(own)]
                    for bid, source in (('400256', actor), ('1080', other), ('400951', own)):
                        self.assertEqual((buffs[bid]['source'], buffs[bid]['literal_book_anchor'], buffs[bid]['until']),
                                         (source, SONG, path.now + 80))
                self.assertEqual(a.c.world_mobs.cooldowns[SONG], path.now + 50)
                self.assertNotIn(SONG, b.c.world_mobs.cooldowns)
                self.assertEqual(a.c.handle_request(0x172, request), [])
                self.events.append(dict(event='flow71_direct_success_verified', flow=71,
                                        last_result=copy.deepcopy(entry.last_result)))
                path.now += 80
                for player, x in ((a, 10000), (b, 10001)):
                    path.sample(player, x=x)
                    packets = path.pump(player)
                    own = player.c.role['actor_id']
                    removed = {int.from_bytes(p[28:32], 'big') for p in packets
                               if int.from_bytes(p[4:8], 'big') == 0x162 and int.from_bytes(p[12:20], 'big') == own}
                    self.assertTrue({400256, 1080, 400951} <= removed)
                    self.assertTrue(all(str(bid) not in player.c.active[0].entry_skills.state['buffs'].get(str(own), {})
                                        for bid in (400256, 1080, 400951)))
                self.assertEqual(len(tick_snapshots), 1)
                self.assertEqual(failures, [])
                self.events.append(dict(event='flow71_success_and_expiry_verified', flow=71))


if __name__ == '__main__':
    unittest.main()
