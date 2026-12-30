"""1871刺杀尾句：真实临时Store/Session；只由父级顺序执行。"""
import copy
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('SHENWEI_1871_ASSASSINATION_SESSION_OUT',
    str(ROOT / 'tmp/story_shenwei_1871_assassination_session_run_parent_20261126')))
SPEECH = [(115162, 107, 5), (115196, 391, 2.5), (115185, 112, 2)]


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class Shenwei1871AssassinationSessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.assertEqual(os.environ.get('SHENWEI_1871_ASSASSINATION_SESSION_RUNNER'), '1',
                         'Use the exclusive run_tests.py; output must be a new parent directory')
        self.assertTrue(OUT.is_dir())
        self.flow = OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.delivered = []

    def join_scene(self, step):
        from story_jiangfeng import JiangfengTrial
        flow = self.flow
        npc = flow.meet(191, [1010201500])
        packets = flow.send(0x151a, struct.pack('>QiI', npc, 1010201500, 0))
        self.assertIn(0x3fd, list(map(opcode, packets)))
        self.delivered.extend(packets)
        self.delivered.extend(flow.send(0xd47, struct.pack('>III', 10302, 0, 0)))
        event = flow.session.dungeon.school_event
        self.assertIs(type(event), JiangfengTrial)
        self.assertEqual(event.step, step)
        self.assertEqual(flow.store.state.story_opening['quest'], 1871)
        self.assertEqual(flow.store.state.travel['instance']['phase'], 'active')
        self.assertLess(step, event.spec.done)
        self.assertEqual((event.lines, event.next_line, event.after_stab), ([], 0, 0))
        return event

    def show_tracks(self, event):
        world = self.flow.session.npcs
        # 沿用公共Session夹具的客户端可见/地面采样，不替换路线或对白控制器。
        for track in event.tracks.values():
            for slot in track.routes:
                world.visible.add(world.points[slot]['actor'])
                world.height_details.setdefault(slot, dict(z_factor=2))

    def poll(self, event):
        self.show_tracks(event)
        packets = event.d.poll_replies()
        self.delivered.extend(packets)
        return packets

    def cue(self, event, number, slot):
        return event.cue(number, self.flow.session.npcs.points[str(slot)]['actor'])

    def poll_until_cue(self, event, number, slot):
        expected = self.cue(event, number, slot)
        # 原跨层leave可能移除本次可见者；重新采样，同一时刻最多轮询4次。
        for _ in range(4):
            packets = self.poll(event)
            if expected in packets:
                self.assertEqual(packets.count(expected), 1)
                return packets
        self.fail(f'original cue {number} not returned after visibility sampling')

    def assert_stab_counts(self, event, counts):
        for (number, slot, _), count in zip(SPEECH, counts, strict=True):
            self.assertEqual(self.delivered.count(self.cue(event, number, slot)), count,
                             f'cue {number} returned an unexpected number of times')
        deaths = [p for p in self.delivered if opcode(p) == 0x533]
        self.assertEqual(len(deaths), counts[2])
        victim = self.flow.session.npcs.points['112']['actor']
        for packet in deaths:
            self.assertEqual(len(packet), 24)
            self.assertEqual(struct.unpack_from('>Q', packet, 16)[0], victim)

    def play_prefix(self, event):
        self.assertEqual([tuple(row) for row in event.speeches[1]], SPEECH)
        self.assert_stab_counts(event, (0, 0, 0))
        for index, (number, slot, delay) in enumerate(SPEECH[:2]):
            self.poll_until_cue(event, number, slot)
            self.assertEqual(event.step, 2)
            self.assertEqual(len(event.lines), 2-index)
            self.assertEqual(event.next_line, event.d.clock.now+delay)
            self.assertEqual(event.after_stab, 0)
            if index == 0:
                # 只推进测试时钟；不写lines、next_line、after_stab或进度位。
                event.d.clock.now = event.next_line
        self.assert_stab_counts(event, (1, 1, 0))
        self.assertEqual(len(event.lines), 1)
        duration, tail = event.lines[0]
        self.assertEqual(duration, 2)
        self.assertEqual(len(tail), 2)
        self.assertEqual(tail[0], self.cue(event, 115185, 112))
        self.assertEqual(opcode(tail[1]), 0x533)
        return event.next_line

    def prepare_tail(self):
        from story_opening import restore_saved_story
        self.flow.prepare_shenwei_camp(2, 1871)
        event = self.join_scene(2)
        self.assertEqual(restore_saved_story(self.flow.store.state.story_opening),
                         self.flow.store.state.story_opening)
        self.delivered.extend(self.flow.submit(1871, -1))
        self.delivered.extend(self.flow.submit(1922, -1))
        deadline = self.play_prefix(event)
        return event, deadline

    def fail_tail_save(self, event, deadline):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        store = self.flow.store
        event.d.clock.now = deadline
        live = store.state
        before = copy.deepcopy(live)
        raw = store.path.read_bytes()
        digest = store.persisted_sha256
        lines = event.lines
        queued = copy.deepcopy(lines)
        message = '1871 assassination atomic replace failure'
        with patch.object(purchase, '_replace_purchase_bytes', side_effect=OSError(message)) as failed:
            with self.assertRaisesRegex(OSError, message):
                self.poll(event)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], store.path)
            proposed = json.loads(failed.call_args.args[1])
            self.assertEqual(proposed['story_opening']['bits'], 3)
            self.assertEqual(proposed['travel']['instance']['phase'], 'active')
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(store.persisted_sha256, digest)
        self.assertIs(event.lines, lines)
        self.assertEqual(event.lines, queued)
        self.assertEqual((event.step, event.next_line, event.after_stab), (2, deadline, 0))
        # 完整PurchaseStore走真实schema加载；不是夹具JSON控制器重建。
        loaded = PurchaseStore(store.path, store.actor, store.policies)
        self.assertEqual(loaded.state.story_opening, before.story_opening)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assert_stab_counts(event, (1, 1, 0))
        return before

    def commit_tail(self, event):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        store = self.flow.store
        before = copy.deepcopy(store.state)
        queued = list(event.lines[0][1])
        played_at = event.d.clock.now
        with patch.object(purchase, '_replace_purchase_bytes', wraps=purchase._replace_purchase_bytes) as saved:
            packets = self.poll(event)
        saved.assert_called_once()
        self.assertEqual(saved.call_args.args[0], store.path)
        for packet in queued:
            self.assertEqual(packets.count(packet), 1)
        self.assertEqual([p for p in packets if opcode(p) == 0x533], [queued[1]])
        expected = copy.deepcopy(before)
        expected.story_opening['bits'] += 1
        self.assertEqual(store.state, expected)
        self.assertEqual((event.step, event.lines, event.next_line), (3, [], 0))
        self.assertEqual(event.after_stab, played_at+2)
        self.assertEqual(store.state.travel['instance']['phase'], 'active')
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state.story_opening,
                         expected.story_opening)
        self.assert_stab_counts(event, (1, 1, 1))
        return played_at

    def check_two_second_delay(self, event, played_at):
        import native_purchase_store as purchase
        before = copy.deepcopy(self.flow.store.state)
        raw = self.flow.store.path.read_bytes()
        next_number, next_slot, next_delay = event.speeches[2][0]
        next_cue = self.cue(event, next_number, next_slot)
        with patch.object(purchase, '_replace_purchase_bytes', wraps=purchase._replace_purchase_bytes) as saved:
            for instant in (played_at, played_at+1.999):
                event.d.clock.now = instant
                packets = self.poll(event)
                self.assertNotIn(next_cue, packets)
                self.assertFalse(any(opcode(p) == 0x533 for p in packets))
                self.assertEqual((event.lines, event.next_line), ([], 0))
            event.d.clock.now = played_at+2
            self.poll_until_cue(event, next_number, next_slot)
            self.assertEqual(event.next_line, event.d.clock.now+next_delay)
            self.poll(event)
            saved.assert_not_called()
        self.assertEqual(self.delivered.count(next_cue), 1)
        self.assert_stab_counts(event, (1, 1, 1))
        self.assertEqual(self.flow.store.state, before)
        self.assertEqual(self.flow.store.path.read_bytes(), raw)
        self.assertEqual(event.step, 3)

    def assets_progress(self):
        state = self.flow.store.state
        return copy.deepcopy(dict(story_opening=state.story_opening, wallets=state.wallets,
                                  items=state.items, equipped=state.equipped))

    def cold_reenter(self, step):
        from build_scene_probe import decode_scene
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain
        flow = self.flow
        before = self.assets_progress()
        old_session, old_store = flow.session, flow.store
        flow.session = flow.fixture.session = flow.fixture.fresh()
        self.assertIsNot(flow.session, old_session)
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        location = decode_scene(next(p for p in packets if opcode(p) == 0x3fd))
        self.assertEqual(location['map_id'], 10004)
        flow.store = flow.session.active[2].store
        self.assertIsNot(flow.store, old_store)
        self.delivered = list(packets)
        self.delivered.extend(flow.send(0xd47, struct.pack('>III', 10004, 0, 0)))
        self.assertEqual(self.assets_progress(), before)
        self.assertEqual(flow.store.state.story_opening['bits'], step)
        flow.session.dungeon.clock = Clock()
        flow.session.dungeon.terrain = Terrain()
        resumed = self.join_scene(step)
        self.assertEqual(self.assets_progress(), before)
        self.assert_stab_counts(resumed, (0, 0, 0))
        return resumed

    def record(self, **details):
        report = dict(test=self.id(), real_store=True, real_session=True,
            legal_unfinished_checkpoint=2, quest=1871, parent=1922, event=15004,
            original_speech=SPEECH, natural_prefix=True, fixture_root=str(self.flow.fixture.root),
            final_step=self.flow.store.state.story_opening['bits'],
            final_phase=self.flow.store.state.travel['instance']['phase'], **details)
        (OUT / (self._testMethodName+'.json')).write_text(
            json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')

    def test_failed_save_retry_once_and_two_seconds_from_actual_tail_playback(self):
        import native_purchase_store as purchase
        event, deadline = self.prepare_tail()
        event.d.clock.now = deadline-0.001
        with patch.object(purchase, '_replace_purchase_bytes', wraps=purchase._replace_purchase_bytes) as early:
            self.poll(event)
            early.assert_not_called()
        self.assert_stab_counts(event, (1, 1, 0))
        self.assertEqual((event.step, event.next_line, event.after_stab), (2, deadline, 0))
        self.fail_tail_save(event, deadline)
        event.d.clock.now = deadline+0.75
        played_at = self.commit_tail(event)
        self.check_two_second_delay(event, played_at)
        self.record(save_failure_disk_and_full_state_unchanged=True, successful_retry_saves=1,
            returned_cue_counts=[1, 1, 1], returned_death_0x533=1,
            tail_deadline=deadline, actual_tail_playback=played_at,
            after_stab=event.after_stab, early_step3_cue=False, at_two_seconds_step3_cue_once=True)

    def test_failed_tail_save_cold_session_replays_unfinished_step2_then_commits(self):
        event, deadline = self.prepare_tail()
        self.fail_tail_save(event, deadline)
        warm_counts = [self.delivered.count(self.cue(event, n, s)) for n, s, _ in SPEECH]
        self.assertEqual(warm_counts, [1, 1, 0])
        resumed = self.cold_reenter(2)
        self.assertIsNot(resumed, event)
        new_deadline = self.play_prefix(resumed)
        resumed.d.clock.now = new_deadline
        played_at = self.commit_tail(resumed)
        self.check_two_second_delay(resumed, played_at)
        self.record(failure_cold_checkpoint=2, new_session=True, warm_returned_cue_counts=warm_counts,
            cold_returned_cue_counts=[1, 1, 1], total_returned_tail=1, total_returned_death_0x533=1,
            receipts_assets_progress_preserved_on_reentry=True)

    def test_saved_tail_cold_session_resumes_step3_without_stab_replay(self):
        event, deadline = self.prepare_tail()
        event.d.clock.now = deadline
        played_at = self.commit_tail(event)
        self.check_two_second_delay(event, played_at)
        resumed = self.cold_reenter(3)
        self.assertIsNot(resumed, event)
        next_number, next_slot, _ = resumed.speeches[2][0]
        self.poll_until_cue(resumed, next_number, next_slot)
        self.poll(resumed)
        self.assert_stab_counts(resumed, (0, 0, 0))
        self.assertEqual(self.delivered.count(self.cue(resumed, next_number, next_slot)), 1)
        self.assertEqual(resumed.step, 3)
        self.record(success_cold_checkpoint=3, new_session=True, warm_returned_cue_counts=[1, 1, 1],
            cold_returned_cue_counts=[0, 0, 0], cold_returned_death_0x533=0,
            receipts_assets_progress_preserved_on_reentry=True,
            cold_timer_policy='rebuild from committed step3; no persisted after_stab timer')


if __name__ == '__main__':
    unittest.main()
