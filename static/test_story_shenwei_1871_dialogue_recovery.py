"""1871普通对白结束检查点的真实Store/Session恢复；不含step2刺杀尾句。"""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_shenwei_1871_dialogue_recovery'
MODE = os.environ.get('SHENWEI_1871_TEST_MODE', 'production')
OUT = Path(os.environ.get('SHENWEI_1871_TEST_OUT', str(ROOT / 'tmp/story_shenwei_1871_parent_review_20261126')))


class Shenwei1871SourceTests(unittest.TestCase):
    def test_original_parent_children_request_and_event_mapping(self):
        import story_opening as main
        from story_places import JIANGFENG_TRIAL
        evidence = json.loads((WORK / 'original_evidence.json').read_text('utf8'))
        with Path(evidence['source']).open('rb') as stream:
            for row in evidence['parents']:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                element = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                children = [int(c.attrib['nID']) for c in element.findall('./vecQiaoduan/vecQiaoduan')]
                self.assertEqual(tuple(children), main.STAGES.get(row['quest'], ()))
                for part in [*row['children'], *row['requests']]:
                    stream.seek(part['offset'])
                    part_raw = stream.read(part['end_offset']-part['offset'])
                    self.assertEqual(hashlib.sha256(part_raw).hexdigest(), part['sha256'])
                    if part.get('quest') == 1871:
                        self.assertEqual(part_raw, (WORK / 'original_child_1871.xml').read_bytes())
                if row['quest'] == 1922:
                    self.assertEqual(raw, (WORK / 'original_1922.xml').read_bytes())
                    self.assertEqual(children, [1870, 1871, 1880])
                    self.assertEqual([c['request_indices'] for c in row['children']], [[1], [0], [2]])
        self.assertEqual(main.SCHOOL_TARGETS[1871], [dict(index=0, kind='QRT_COMPLETE_EVENT', target=15004, second=0)])
        self.assertEqual(main.SCHOOL_TARGETS[1922], [])
        self.assertEqual((JIANGFENG_TRIAL.quest, JIANGFENG_TRIAL.event, JIANGFENG_TRIAL.entrance, JIANGFENG_TRIAL.done),
                         (1871, 15004, 15005, 7))
        stage = main.SCHOOLS[2]['stages']['1871']
        self.assertEqual(stage['name'], '奇峰迭起')
        (OUT / ('source_verification_' + MODE + '.json')).write_text(json.dumps(dict(
            evidence=evidence, selected_stage=stage, child_restoration_needed=False,
            speeches_sha256=hashlib.sha256(json.dumps(stage['speeches']).encode()).hexdigest(),
            actor_paths_sha256=hashlib.sha256(json.dumps(stage['actor_paths'], sort_keys=True).encode()).hexdigest()
        ), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_one_unique_anchor_preserves_capture_stab_branch_and_eol(self):
        m = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        before = (WORK / 'baseline/story_jiangfeng.py').read_bytes()
        after = (WORK / 'candidate/story_jiangfeng.py').read_bytes()
        old, new = m['old'].encode(), m['new'].encode()
        self.assertEqual(before.count(old), 1)
        self.assertEqual(after, before.replace(old, new, 1))
        self.assertEqual(after.replace(new, old, 1), before)
        split = before.index(b'class JiangfengTrial')
        self.assertEqual(before[:split], after[:split])
        marker = b'                if step==2 and due and not self.lines:'
        self.assertEqual(before[before.index(marker):before.index(old)], after[after.index(marker):after.index(new)])
        self.assertEqual((len(before), before.count(b'\n'), before.count(b'\r\n')),
                         (len(after), after.count(b'\n'), after.count(b'\r\n')))

    def test_loaded_controller_is_selected_module(self):
        import story_jiangfeng
        selected = ROOT / 'story_jiangfeng.py' if MODE == 'production' else WORK / MODE / 'story_jiangfeng.py'
        self.assertEqual(Path(story_jiangfeng.__file__).resolve(), selected.resolve())
        self.assertEqual(Path(story_jiangfeng.JiangfengTrial.poll.__code__.co_filename).resolve(), selected.resolve())
        m = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        expected, absent = ('old', 'new') if MODE == 'baseline' else ('new', 'old')
        self.assertEqual(selected.read_bytes().count(m[expected].encode()), 1)
        self.assertEqual(selected.read_bytes().count(m[absent].encode()), 0)


class Shenwei1871SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.flow = OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))

    def enter(self, step):
        self.flow.prepare_shenwei_camp(step, 1871)
        return self.join_scene(step)

    def join_scene(self, step):
        from story_jiangfeng import JiangfengTrial
        flow = self.flow
        npc = flow.meet(191, [1010201500])
        packets = flow.send(0x151a, struct.pack('>QiI', npc, 1010201500, 0))
        self.assertIn(0x3fd, [int.from_bytes(p[4:8], 'big') for p in packets])
        flow.send(0xd47, struct.pack('>III', 10302, 0, 0))
        event = flow.session.dungeon.school_event
        self.assertIs(type(event), JiangfengTrial)
        self.assertEqual(event.step, step)
        return event

    def show_tracks(self, event):
        world = self.flow.session.npcs
        for track in event.tracks.values():
            for slot in track.routes:
                world.visible.add(world.points[slot]['actor'])
                world.height_details.setdefault(slot, dict(z_factor=2))

    def fail_dialogue_commit(self, step):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        event = self.enter(step)
        store = self.flow.store
        self.flow.submit(1871, -1)
        self.flow.submit(1922, -1)
        world = self.flow.session.npcs
        speech = event.speeches[step-1] if step < 6 else [(115422, 0, 5)]
        played = []
        for index, (cue, slot, delay) in enumerate(speech):
            expected = event.cue(cue, world.points[str(slot)]['actor'] if slot else 0)
            # 原定时路线的跨层leave可能在这一poll移除可见者；下一次可见采样按正式逻辑继续。
            for _ in range(4):
                self.show_tracks(event)
                packets = event.d.poll_replies()
                if expected in packets:
                    break
            else:
                self.fail(f'original dialogue cue {cue} not emitted')
            self.assertEqual(event.step, step)
            self.assertEqual(len(event.lines), len(speech)-index-1)
            self.assertEqual(event.next_line, event.d.clock.now+delay)
            played.append(cue)
            event.d.clock.now = event.next_line
        self.assertEqual(event.lines, [])
        deadline = event.next_line
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        self.show_tracks(event)
        with patch.object(purchase, '_replace_purchase_bytes', side_effect=OSError('1871 dialogue atomic replace failure')) as failed:
            with self.assertRaisesRegex(OSError, '1871 dialogue atomic replace failure'):
                event.d.poll_replies()
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], store.path)
            self.assertEqual(json.loads(failed.call_args.args[1])['story_opening']['bits'], step+1)
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
        after_failure = event.next_line
        self.show_tracks(event)
        with patch.object(purchase, '_replace_purchase_bytes', wraps=purchase._replace_purchase_bytes) as saved:
            retry_packets = event.d.poll_replies()
        first_cue, first_slot, _ = speech[0]
        repeated = event.cue(first_cue, world.points[str(first_slot)]['actor'] if first_slot else 0) in retry_packets
        report = dict(mode=MODE, checkpoint_only=True, checkpoint=step, played_original_cues=played,
            deadline=deadline, deadline_after_failure=after_failure, retry_step=event.step,
            retry_packets=len(retry_packets), retry_replace_calls=saved.call_count, repeated_first_cue=repeated,
            failure_disk_and_full_state_unchanged=True, fixture_root=str(self.flow.fixture.root))
        (OUT / f'{MODE}_checkpoint_{step}_retry.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        self.assertEqual(after_failure, deadline, 'failed commit discarded completed dialogue deadline')
        saved.assert_called_once()
        self.assertEqual(event.step, step+1)
        self.assertEqual(event.next_line, 0)
        self.assertEqual(retry_packets, [])
        expected = copy.deepcopy(before)
        expected.story_opening['bits'] += 1
        if step == 6:
            expected.travel['instance']['phase'] = 'complete'
        self.assertEqual(store.state, expected)
        report.update(full_state_only_checkpoint_and_phase_changed=True, repeated_first_cue=False)
        (OUT / f'{MODE}_checkpoint_{step}_retry.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        return event

    def test_step1_original_nine_lines_failure_retry_and_cold_reentry(self):
        self.fail_dialogue_commit(1)
        from build_scene_probe import decode_scene
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual(location['map_id'], 10004)
        flow.store = flow.session.active[2].store
        flow.send(0xd47, struct.pack('>III', 10004, 0, 0))
        for name in ('story_opening', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(flow.store.state, name), getattr(before, name))
        resumed = self.join_scene(2)
        self.assertEqual(resumed.next_line, 0)
        self.assertEqual(flow.store.state.story_opening, before.story_opening)
        (OUT / (MODE + '_cold_reentry.json')).write_text(json.dumps(dict(checkpoint_only=True,
            cold_map=10004, reentry_map=10302, original_npc=191, original_function=1010201500,
            step=2, receipts_assets_progress_unchanged=True), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_step3_original_three_lines_failure_retry(self):
        self.fail_dialogue_commit(3)

    def test_step4_original_four_lines_failure_retry(self):
        self.fail_dialogue_commit(4)

    def test_step5_original_seven_lines_failure_retry(self):
        self.fail_dialogue_commit(5)

    def test_step6_original_last_line_failure_retry_before_leave(self):
        self.fail_dialogue_commit(6)

    def test_eight_legal_saved_steps_restore_and_persist_losslessly(self):
        from native_purchase_store import PurchaseStore
        import story_opening as main
        self.enter(1)
        store = self.flow.store
        wall, mono = store.wall_clock(), store.mono_clock()
        clocks = dict(wall_clock=lambda: wall, mono_clock=lambda: mono)
        cold = PurchaseStore(store.path, store.actor, store.policies, **clocks)
        cold._commit(copy.deepcopy(cold.state))
        template = json.loads(cold.path.read_bytes())
        records = []
        for step in range(8):
            with self.subTest(step=step):
                doc = copy.deepcopy(template)
                doc['story_opening']['bits'] = step
                doc['travel']['instance']['phase'] = 'complete' if step == 7 else 'active'
                raw = (json.dumps(doc, ensure_ascii=False, indent=2)+'\n').encode()
                store.path.write_bytes(raw)
                loaded = PurchaseStore(store.path, store.actor, store.policies, **clocks)
                self.assertEqual(loaded.state.story_opening, doc['story_opening'])
                self.assertEqual(main.restore_saved_story(doc['story_opening']), doc['story_opening'])
                self.assertEqual(store.path.read_bytes(), raw)
                before = copy.deepcopy(loaded.state)
                loaded._commit(copy.deepcopy(before))
                self.assertEqual(json.loads(store.path.read_bytes()), doc)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies, **clocks).state, before)
                records.append(dict(step=step, phase=doc['travel']['instance']['phase'], restore_identity=True,
                    read_only_open=True, full_json_equal=True, full_state_reload_equal=True))
        (OUT / (MODE + '_legal_saved_states.json')).write_text(json.dumps(records, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    unittest.main()
