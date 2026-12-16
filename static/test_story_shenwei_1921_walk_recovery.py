"""神威1921原走位保存失败恢复；临时角色检查点，不代表fresh全链。"""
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
WORK = ROOT / 'tmp/story_shenwei_1921_walk_recovery'
MODE = os.environ.get('SHENWEI_1921_TEST_MODE', 'production')
OUT = Path(os.environ.get('SHENWEI_1921_TEST_OUT', str(ROOT / 'tmp/story_shenwei_1921_parent_review_20261126')))


class Shenwei1921SourceTests(unittest.TestCase):
    def test_original_parent_bytes_child_order_and_unchanged_event_mapping(self):
        import story_opening as main
        from story_places import CAPTURE_JIANGFENG, JIANGFENG_TRIAL
        from static import audit_story_tangmen_shenwei_routes as audit
        evidence = json.loads((WORK / 'original_evidence.json').read_text('utf8'))
        source = json.loads((ROOT / 'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))['source']
        with Path(evidence['source']).open('rb') as stream:
            for row in evidence['parents']:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                element = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                children = [int(c.attrib['nID']) for c in element.findall('./vecQiaoduan/vecQiaoduan')]
                self.assertEqual(children, [c['quest'] for c in row['children']])
                self.assertEqual(tuple(children), main.STAGES.get(row['quest'], ()))
                for part in [*row['children'], *row['requests']]:
                    stream.seek(part['offset'])
                    payload = stream.read(part['end_offset']-part['offset'])
                    self.assertEqual(hashlib.sha256(payload).hexdigest(), part['sha256'])
                if row['quest'] == 1921:
                    self.assertEqual(raw, (WORK / 'original_1921.xml').read_bytes())
        row = source['quests']['1921']
        self.assertEqual(row['name'], '祸起萧墙')
        self.assertEqual(row['children'], [])
        self.assertEqual([(r['attributes']['requestIndex'], r['attributes']['enumGoal'], r['attributes']['dwGoalParam1'])
            for r in row['requests']], [('0', 'QRT_COMPLETE_EVENT', '15005')])
        self.assertEqual(main.SCHOOL_TARGETS[1921], [dict(index=0, kind='QRT_COMPLETE_EVENT', target=15005, second=0)])
        self.assertEqual((CAPTURE_JIANGFENG.quest, CAPTURE_JIANGFENG.event, CAPTURE_JIANGFENG.entrance, CAPTURE_JIANGFENG.done),
                         (1921, 15005, 15004, 7))
        self.assertEqual((JIANGFENG_TRIAL.quest, JIANGFENG_TRIAL.event, JIANGFENG_TRIAL.entrance), (1871, 15004, 15005))
        comparison = audit.compare_route(source, 2, main)
        self.assertEqual(comparison['child_differences'], [])
        self.assertEqual(comparison['objective_differences'], [])
        self.assertEqual(comparison['source_expanded_order'], comparison['runtime_order'])
        self.assertTrue(all(r['exact'] for r in comparison['mappings']))
        self.assertEqual(comparison['counts'], dict(parents=37, source_stages=67, runtime_stages=67, source_children=30))
        stage = main.SCHOOLS[2]['stages']['1921']
        (OUT / ('source_verification_' + MODE + '.json')).write_text(json.dumps(dict(
            evidence=evidence, comparison=comparison, selected_stage=stage,
            actor_paths_sha256=hashlib.sha256(json.dumps(stage['actor_paths'], sort_keys=True).encode()).hexdigest(),
            no_child_restoration_needed=True), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_exact_single_anchor_preserves_other_class_and_eol(self):
        m = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        before = (WORK / 'baseline/story_jiangfeng.py').read_bytes()
        after = (WORK / 'candidate/story_jiangfeng.py').read_bytes()
        old, new = m['old'].encode(), m['new'].encode()
        self.assertEqual(before.count(old), 1)
        self.assertEqual(after, before.replace(old, new, 1))
        self.assertEqual(after.replace(new, old, 1), before)
        self.assertEqual(after[after.index(b'class JiangfengTrial'):], before[before.index(b'class JiangfengTrial'):])
        self.assertEqual((len(after), after.count(b'\n'), after.count(b'\r\n')),
                         (len(before), before.count(b'\n'), before.count(b'\r\n')))

    def test_selected_controller_identity(self):
        import story_jiangfeng
        selected = ROOT / 'story_jiangfeng.py' if MODE == 'production' else WORK / MODE / 'story_jiangfeng.py'
        self.assertEqual(Path(story_jiangfeng.__file__).resolve(), selected.resolve())
        self.assertEqual(Path(story_jiangfeng.CaptureJiangfeng.scene.__code__.co_filename).resolve(), selected.resolve())
        m = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        expected, absent = ('old', 'new') if MODE == 'baseline' else ('new', 'old')
        self.assertEqual(selected.read_bytes().count(m[expected].encode()), 1)
        self.assertEqual(selected.read_bytes().count(m[absent].encode()), 0)


class Shenwei1921SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.flow = OpeningTests()
        with patch.object(tempfile, 'tempdir', str(OUT)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))

    def enter(self, step):
        self.flow.prepare_shenwei_camp(step, 1921)
        return self.join_scene(step)

    def join_scene(self, step):
        from story_jiangfeng import CaptureJiangfeng
        flow = self.flow
        flow.meet(401)
        packets = flow.session.calendar.force_quick.story.poll()
        self.assertIn(0x3fd, [int.from_bytes(p[4:8], 'big') for p in packets])
        flow.send(0xd47, struct.pack('>III', 10303, 0, 0))
        event = flow.session.dungeon.school_event
        self.assertIs(type(event), CaptureJiangfeng)
        self.assertEqual(event.step, step)
        self.assertEqual(len(event.d.rows), 1)
        return event

    def show_routes(self, event):
        world = self.flow.session.npcs
        for slot in event.routes:
            world.visible.add(world.points[slot]['actor'])
            world.height_details.setdefault(slot, dict(z_factor=2))

    def fail_walk_commit(self, step):
        import native_purchase_store as purchase
        from native_purchase_store import PurchaseStore
        event = self.enter(step)
        flow, store = self.flow, self.flow.store
        flow.submit(1921, -1)
        original_replace, original_advance = purchase._replace_purchase_bytes, event.advance
        captured, walked = {}, {}
        packets = []
        calls = 0

        def observe_advance():
            captured.update(live=store.state, state=copy.deepcopy(store.state), raw=store.path.read_bytes())
            self.assertTrue(walked and all(w.finished for w in walked.values()))
            return original_advance()

        def fail_replace(path, data):
            nonlocal calls
            doc = json.loads(data)
            if doc['story_opening']['quest'] == 1921 and doc['story_opening']['bits'] == step+1:
                self.assertEqual(path, store.path)
                calls += 1
                raise OSError('shenwei1921 checkpoint atomic replace failure')
            return original_replace(path, data)

        with patch.object(event, 'advance', observe_advance), patch.object(purchase, '_replace_purchase_bytes', fail_replace):
            for polls in range(500):
                self.show_routes(event)
                walked.update(event.walks)
                try:
                    packets += event.d.poll_replies()
                except OSError as exc:
                    self.assertEqual(str(exc), 'shenwei1921 checkpoint atomic replace failure')
                    break
                self.assertEqual(event.step, step)
                event.d.clock.now += 1
            else:
                self.fail('original ScenePath did not reach checkpoint commit')
        self.assertEqual(calls, 1)
        self.assertIs(store.state, captured['live'])
        self.assertEqual(store.state, captured['state'])
        self.assertEqual(store.path.read_bytes(), captured['raw'])
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, captured['state'])
        retained = dict(event.walks)
        report = dict(mode=MODE, checkpoint=step, checkpoint_only=True, fixture_root=str(flow.fixture.root),
            polls=polls+1, virtual_clock=event.d.clock.now, naturally_finished_slots=list(walked),
            cached_slots_after_failure=list(retained), raw_and_full_state_unchanged=True,
            packets_before_failure=len(packets), combat_played=False)
        (OUT / f'{MODE}_checkpoint_{step}_failure.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        before = copy.deepcopy(store.state)
        with patch.object(purchase, '_replace_purchase_bytes', wraps=original_replace) as committed:
            retry_packets = event.d.poll_replies()
        report.update(retry_step=event.step, retry_packets=len(retry_packets), retry_replace_calls=committed.call_count,
                      cache_preserved=retained == walked, retry_walk_slots=list(event.walks))
        (OUT / f'{MODE}_checkpoint_{step}_retry.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        self.assertEqual(retained, walked, 'failed atomic commit discarded naturally completed ScenePath cache')
        for slot, walk in walked.items():
            self.assertIs(retained[slot], walk)
        committed.assert_called_once()
        self.assertEqual(retry_packets, [])
        self.assertEqual(event.step, step+1)
        self.assertEqual(event.walks, {})
        expected = copy.deepcopy(before)
        expected.story_opening['bits'] += 1
        self.assertEqual(store.state, expected)
        self.assertEqual(event.d.index, int(step > 4))
        report.update(no_repeat_movement_or_cue=True, full_state_only_bits_changed=True)
        (OUT / f'{MODE}_checkpoint_{step}_retry.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        return event

    def test_step1_original_routes_failed_commit_retry_and_cold_reentry(self):
        self.fail_walk_commit(1)
        from build_scene_probe import decode_scene
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3fd))
        flow.store = flow.session.active[2].store
        self.assertEqual(location['map_id'], 10004)
        flow.send(0xd47, struct.pack('>III', 10004, 0, 0))
        self.assertEqual(flow.store.state.story_opening, before.story_opening)
        self.assertEqual(flow.store.state.wallets, before.wallets)
        self.assertEqual(flow.store.state.items, before.items)
        self.assertEqual(flow.store.state.equipped, before.equipped)
        resumed = self.join_scene(2)
        self.assertEqual(resumed.walks, {})
        self.assertEqual(resumed.d.index, 0)
        self.assertEqual(flow.store.state.story_opening, before.story_opening)
        (OUT / (MODE + '_cold_reentry.json')).write_text(json.dumps(dict(
            checkpoint_only=True, cold_map=10004, original_guide=401, reentry_map=10303,
            saved_step=2, receipts_and_progress_unchanged=True, wallets_items_equipped_unchanged=True
        ), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_step3_original_two_routes_failed_commit_retry(self):
        self.fail_walk_commit(3)

    def test_step5_post_combat_checkpoint_original_routes_failed_commit_retry(self):
        # 仅seed战后合法检查点，不击杀或调用事件成功回调。
        self.fail_walk_commit(5)

    def test_all_eight_legal_saved_steps_restore_and_persist_losslessly(self):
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
                records.append(dict(step=step, phase=doc['travel']['instance']['phase'],
                    restore_identity=True, read_only_open=True, full_json_equal=True, full_state_reload_equal=True))
        (OUT / (MODE + '_legal_saved_states.json')).write_text(json.dumps(records, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    unittest.main()
