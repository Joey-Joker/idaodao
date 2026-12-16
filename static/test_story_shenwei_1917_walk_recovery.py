"""神威1917走位提交失败回放；只使用本路临时检查点，不代表fresh全链。"""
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
WORK = ROOT / 'tmp/story_shenwei_1917_walk_recovery'
MODE = os.environ.get('SHENWEI_1917_TEST_MODE', 'production')


class Shenwei1917SourceTests(unittest.TestCase):
    def test_original_bytes_full_child_order_and_request_mapping(self):
        import story_opening as main
        from static import audit_story_tangmen_shenwei_routes as audit
        source = json.loads((ROOT / 'static/story_tangmen_shenwei_route_source_audit.json').read_text('utf8'))['source']
        parents = audit.source_parent_order(source, 2)
        records = []
        groups = []
        with Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin').open('rb') as stream:
            for gid in (71, 72, 73):
                group = source['groups'][str(gid)]
                stream.seek(group['offset'])
                raw = stream.read(group['end_offset']-group['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), group['sha256'])
                groups.append(dict(group=gid, **group))
            for qid in parents:
                row = source['quests'][str(qid)]
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                digest = hashlib.sha256(raw).hexdigest()
                self.assertEqual(digest, row['sha256'])
                if qid == 1917:
                    (WORK / 'original_1917.xml').write_bytes(raw)
                element = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                children = [int(c.attrib['nID']) for c in element.findall('./vecQiaoduan/vecQiaoduan')]
                self.assertEqual(children, [c['quest'] for c in row['children']])
                self.assertEqual(tuple(children), main.STAGES.get(qid, ()))
                for part in [*row['children'], *row['requests']]:
                    stream.seek(part['offset'])
                    payload = stream.read(part['end_offset']-part['offset'])
                    self.assertEqual(hashlib.sha256(payload).hexdigest(), part['sha256'])
                records.append(dict(quest=qid, offset=row['offset'], end_offset=row['end_offset'], sha256=digest, children=children))
        comparison = audit.compare_route(source, 2, main)
        self.assertEqual(comparison['source_expanded_order'], comparison['runtime_order'])
        self.assertEqual(comparison['child_differences'], [])
        self.assertEqual(comparison['objective_differences'], [])
        self.assertTrue(all(r['exact'] for r in comparison['mappings']))
        self.assertEqual(comparison['counts'], dict(parents=37, source_stages=67, runtime_stages=67, source_children=30))
        row = source['quests']['1917']
        self.assertEqual(row['children'], [])
        self.assertEqual(row['sha256'], '0e6e1ffdd17f7a6bc5734a2896bcfa9ba12925ad39da9aa56dc16686e4855d97')
        self.assertEqual([(r['attributes']['enumGoal'], r['attributes']['dwGoalParam1']) for r in row['requests']], [('QRT_COMPLETE_EVENT', '15003')])
        (WORK / ('source_verification_' + MODE + '.json')).write_text(json.dumps(dict(
            source_path='D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin', groups=groups, parents=records,
            comparison=comparison, selected_parent=row), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_candidate_is_one_unique_anchor_and_preserves_eol(self):
        manifest = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        before = (WORK / 'baseline/story_shenwei.py').read_bytes()
        after = (WORK / 'candidate/story_shenwei.py').read_bytes()
        old, new = manifest['old'].encode(), manifest['new'].encode()
        self.assertEqual(before.count(old), 1)
        self.assertEqual(after, before.replace(old, new, 1))
        self.assertEqual(after.replace(new, old, 1), before)
        self.assertEqual((after.count(b'\r\n'), after.count(b'\n')), (before.count(b'\r\n'), before.count(b'\n')))

    def test_loaded_controller_is_selected_candidate_or_integrated_production(self):
        import story_shenwei
        selected = ROOT / 'story_shenwei.py' if MODE == 'production' else WORK / MODE / 'story_shenwei.py'
        self.assertEqual(Path(story_shenwei.__file__).resolve(), selected.resolve())
        self.assertEqual(Path(story_shenwei.FlyingBlade.scene.__code__.co_filename).resolve(), selected.resolve())
        manifest = json.loads((WORK / 'exact_edits.json').read_text('utf8'))
        raw = selected.read_bytes()
        expected, absent = (('old', 'new') if MODE == 'baseline' else ('new', 'old'))
        self.assertEqual(raw.count(manifest[expected].encode()), 1)
        self.assertEqual(raw.count(manifest[absent].encode()), 0)


class Shenwei1917SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.flow = OpeningTests()
        with patch.object(tempfile, 'tempdir', str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))

    def enter(self, step):
        self.flow.prepare_shenwei_camp(step, 1917)
        return self.join_scene(step)

    def join_scene(self, step):
        from story_shenwei import FlyingBlade
        flow = self.flow
        npc = flow.meet(150, [1010203100])
        packets = flow.send(0x151a, struct.pack('>QiI', npc, 1010203100, 0))
        self.assertIn(0x3fd, [int.from_bytes(p[4:8], 'big') for p in packets])
        flow.send(0xd47, struct.pack('>III', 10301, 0, 0))
        event = flow.session.dungeon.school_event
        self.assertIs(type(event), FlyingBlade)
        self.assertEqual(event.step, step)
        self.assertEqual(len(event.d.rows), 15)
        return event

    def show_routes(self, event):
        world = self.flow.session.npcs
        for slot in event.routes:
            world.visible.add(world.points[slot]['actor'])
            world.height_details.setdefault(slot, dict(z_factor=2))

    def fail_walk_commit(self, step):
        import native_purchase_store as purchase
        event = self.enter(step)
        store = self.flow.store
        original_replace = purchase._replace_purchase_bytes
        original_advance = event.advance
        captured = {}
        walked = {}
        packets = []
        count = 0

        def observe_advance():
            captured.update(live=store.state, state=copy.deepcopy(store.state), raw=store.path.read_bytes())
            return original_advance()

        def fail_replace(path, data):
            nonlocal count
            doc = json.loads(data)
            if doc['story_opening']['quest'] == 1917 and doc['story_opening']['bits'] == step+1:
                self.assertEqual(path, store.path)
                count += 1
                raise OSError('shenwei1917 checkpoint atomic replace failure')
            return original_replace(path, data)

        with patch.object(event, 'advance', observe_advance), patch.object(purchase, '_replace_purchase_bytes', fail_replace):
            for polls in range(500):
                self.show_routes(event)
                walked.update(event.walks)
                try:
                    packets += event.d.poll_replies()
                except OSError as exc:
                    self.assertEqual(str(exc), 'shenwei1917 checkpoint atomic replace failure')
                    break
                self.assertEqual(event.step, step)
                event.d.clock.now += 1
            else:
                self.fail('original ScenePath did not reach checkpoint commit')
        self.assertEqual(count, 1)
        self.assertTrue(walked)
        self.assertTrue(all(w.finished for w in walked.values()))
        self.assertIs(store.state, captured['live'])
        self.assertEqual(store.state, captured['state'])
        self.assertEqual(store.path.read_bytes(), captured['raw'])
        report = dict(mode=MODE, checkpoint=step, polls=polls+1, walked_slots=list(walked),
            finished_slots=[k for k,w in walked.items() if w.finished],
            cached_slots_after_failure=list(event.walks), raw_unchanged=True, state_identity_unchanged=True,
            receipt_count=len(store.state.story_opening['receipt']),
            receipt_sha256=hashlib.sha256(json.dumps(store.state.story_opening['receipt']).encode()).hexdigest(),
            packets_before_failure=len(packets), virtual_elapsed=event.d.clock.now)
        (WORK / (f'{MODE}_checkpoint_{step}_failure.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        retained = dict(event.walks)
        from native_purchase_store import PurchaseStore
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, captured['state'])
        before = copy.deepcopy(store.state)
        with patch.object(purchase, '_replace_purchase_bytes', wraps=original_replace) as committed:
            retry_packets = event.d.poll_replies()
        report.update(retry_step=event.step, retry_packets=len(retry_packets), retry_replace_calls=committed.call_count,
                      cache_preserved=retained == walked)
        (WORK / (f'{MODE}_checkpoint_{step}_retry.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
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
        self.assertEqual(event.d.index, 15)
        report.update(no_repeat_cue_or_move=True, assets_unchanged=True)
        (WORK / (f'{MODE}_checkpoint_{step}_retry.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        return event

    def reload_session(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session, flow.role)
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3fd))
        flow.store = flow.session.active[2].store
        flow.send(0xd47, struct.pack('>III', location['map_id'], 0, 0))
        return location

    def test_step16_real_route_write_failure_retry_and_cold_login(self):
        event = self.fail_walk_commit(16)
        before = copy.deepcopy(self.flow.store.state)
        location = self.reload_session()
        self.assertEqual(location['map_id'], 10004)
        self.assertEqual(self.flow.store.state.story_opening, before.story_opening)
        self.assertEqual(self.flow.store.state.wallets, before.wallets)
        self.assertEqual(self.flow.store.state.items, before.items)
        self.assertEqual(self.flow.store.state.equipped, before.equipped)
        # 正式冷登返回所属大世界，再经原孙望功能重新进入1917，不能假设副本对象跨Session存在。
        resumed = self.join_scene(17)
        self.assertEqual(resumed.step, 17)
        self.assertEqual(resumed.walks, {})
        self.assertEqual(self.flow.store.state.story_opening['receipt'], before.story_opening['receipt'])
        (WORK / (MODE + '_cold_login.json')).write_text(json.dumps(dict(
            map_after_cold_select=location['map_id'], reentry_map=10301, saved_step=17,
            original_npc=150, original_function=1010203100, checkpoint_only=True,
            story_progress_and_receipt_unchanged=True, wallets_items_equipped_unchanged=True
        ), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_step18_ambush_real_routes_write_failure_retry(self):
        self.fail_walk_commit(18)

    def test_step20_real_route_write_failure_retry(self):
        self.fail_walk_commit(20)

    def test_step22_real_route_write_failure_retry(self):
        self.fail_walk_commit(22)

    def test_all_25_legal_saved_steps_restore_and_persist_losslessly(self):
        from native_purchase_store import PurchaseStore
        import story_opening as main
        self.enter(16)
        store = self.flow.store
        # 先冷读一次，让正式Store完成既有成就初始化，再比较逐检查点全状态。
        wall, mono = store.wall_clock(), store.mono_clock()
        clocks = dict(wall_clock=lambda:wall, mono_clock=lambda:mono)
        cold = PurchaseStore(store.path, store.actor, store.policies, **clocks)
        cold._commit(copy.deepcopy(cold.state))
        template = json.loads(cold.path.read_bytes())
        records = []
        for step in range(25):
            with self.subTest(step=step):
                doc = copy.deepcopy(template)
                doc['story_opening']['bits'] = step
                doc['travel']['instance']['phase'] = 'complete' if step == 24 else 'active'
                raw = (json.dumps(doc, ensure_ascii=False, indent=2)+'\n').encode()
                store.path.write_bytes(raw)
                loaded = PurchaseStore(store.path, store.actor, store.policies, **clocks)
                self.assertEqual(loaded.state.story_opening, doc['story_opening'])
                self.assertEqual(main.restore_saved_story(doc['story_opening']), doc['story_opening'])
                self.assertEqual(store.path.read_bytes(), raw)
                before = copy.deepcopy(loaded.state)
                loaded._commit(copy.deepcopy(before))
                persisted = json.loads(store.path.read_bytes())
                self.assertEqual(persisted, doc)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies, **clocks).state, before)
                records.append(dict(step=step, phase=doc['travel']['instance']['phase'],
                    restore_identity=True, read_only_open=True, whole_document_json_equal=True, whole_state_reload_equal=True))
        (WORK / (MODE + '_legal_saved_states.json')).write_text(json.dumps(records, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    unittest.main()
