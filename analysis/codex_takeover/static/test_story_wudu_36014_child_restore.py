"""36014原区域/交谈两子、四态迁移及隔离Store/Session；不回放前置战斗。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import actor_experience_state
import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_wudu_36014_child_restore'
CARRY = 'liufenglan_36014_legacy_done'
REPORT = 'wudu_36014_reported'
EXPECTED = ((36512, {}), (36513, {}), (36512, {CARRY: True}), (36014, {REPORT: True}))


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[5]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Wudu36014SourceMigrationTests(unittest.TestCase):
    def test_exact_original_bytes_area_talk_partition_empty_events_and_parent_rewards(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        source = evidence['source']
        with Path(source['table']).open('rb') as stream:
            for row in (source, *source['exact_ranges']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset'] - row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        raw = (WORK / 'source_36014.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        parent = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([(int(n.attrib['nID']), [int(i.attrib['v']) for i in n.findall('./vecRequestIndex/vecRequestIndex')])
                          for n in children], [(36512, [0]), (36513, [1])])
        self.assertEqual((parent.attrib['acceptEvent'], parent.attrib['q_acceptEvent'], parent.attrib['commitEvent']), ('', '', ''))
        self.assertTrue(all(n.attrib[k] == '' for n in children for k in ('acceptEvent', 'q_acceptEvent')))
        for node in (parent, *children, *parent.findall('./request/request')):
            self.assertEqual((node.attrib['finishEvent'], node.attrib['q_finishEvent']), ('', ''))
        self.assertEqual((parent.attrib['transmissionID'], parent.attrib['nPlaneID']), ('0', '0'))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [36013])
        self.assertEqual(main.STAGES[36014], (36512, 36513))
        self.assertEqual(main.SCHOOL_TARGETS[36014], [])
        self.assertNotIn(36512, main.TALKS)
        self.assertEqual(main.SCHOOL_TARGETS[36512][0]['second'], 80048)
        self.assertEqual(main.TALKS[36513], {1: (10121032, 1195)})
        self.assertEqual(main.SCHOOL_RADICES[36513], (2,))  # 原索引1在独立子段中占本地位0。
        for child in (36512, 36513):
            self.assertEqual(main.SCHOOL_MAPS[child], 10006)
            self.assertEqual(main.GROUPS[child], 901242)
            self.assertNotIn(child, main.REWARDS)
            self.assertNotIn(child, main.EVENT_END)
            self.assertNotIn(child, main.BY_QUEST)
            self.assertEqual(main.SCHOOLS[5]['stages'][str(child)], evidence['candidate_stages'][str(child)])
        self.assertEqual(main.acceptance_presentations(36512), [])
        self.assertEqual(main.acceptance_presentations(36513), [])
        self.assertEqual(main.acceptance_presentations(36014), [])
        self.assertNotIn(36014, main.PRESENTATION_ON_ACCEPT)
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(path[path.index(36013):path.index(36514)+1], (36013, 36512, 36513, 36014, 36514))
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[36014], REPORT)
        self.assertEqual(main.REWARDS[36014], dict(silver=50, experience=70, exp_max_level=30, goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward', 'nExpReward', 'nExpMaxLevel')], [50, 70, 30])
        self.assertFalse([n for n in parent.findall('./regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])])
        area = evidence['area_source']
        area_file = Path(area['source_file']).read_bytes()
        self.assertEqual(hashlib.sha256(area_file).hexdigest(), area['provenance']['sha256'])
        area_raw = area_file[area['offset']:area['end_offset']]
        self.assertEqual(area_raw, (WORK / 'source_area_80048.bin').read_bytes())
        self.assertEqual(hashlib.sha256(area_raw).hexdigest(), area['sha256'])
        self.assertEqual(ET.fromstring(area_raw).attrib, area['row']['raw'])
        target, = main.SCHOOL_TARGETS[36512]
        self.assertEqual(target, dict(index=0, kind='QRT_ENTER_AREA', target=10006, second=80048,
                                     layer=0, region=dict(shape='AREA_SHAPE_CIRCLE', x=327369, y=87742, radius=1000)))

    def test_candidate_changes_only_three_wudu_stages_and_keeps_all_rewards(self):
        baseline = json.loads((WORK / 'baseline/static/story_school_openings.json').read_bytes())
        candidate = json.loads((WORK / 'candidate/static/story_school_openings.json').read_bytes())
        expected = copy.deepcopy(baseline)
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        expected['5']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(candidate, expected)
        self.assertEqual(len(candidate['5']['stages']), len(baseline['5']['stages']) + 2)
        first, second = copy.deepcopy(baseline['5']['stages']['36014']['targets'])
        del second['after']
        self.assertEqual(candidate['5']['stages']['36512']['targets'], [first])
        self.assertEqual(candidate['5']['stages']['36513']['targets'], [second])
        self.assertTrue(main.objective_ready(36513, 0, second))
        for relative, record in evidence['baseline'].items():
            self.assertEqual(hashlib.sha256((WORK / 'baseline' / relative).read_bytes()).hexdigest(), record['baseline_sha256'])
        rewards = json.loads((WORK / 'baseline/static/story_quest_rewards.json').read_bytes())
        self.assertEqual(main.REWARDS, {int(k):v for k,v in rewards.items()})
        for parent, children in ((27070, (27071, 27072)), (39622, (39724,)), (28820, (10198,)),
                                 (36013, (36510, 36511)), (36022, (36522, 36523)), (36024, (36524, 36525))):
            self.assertEqual(main.STAGES[parent], children)

    def test_all_four_old_bits_validate_rows_and_idempotence_without_mutating_input(self):
        for bits, (qid, fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(36014, bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored, dict(old, quest=qid, bits=0, **fields))
                self.assertEqual(old, before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored), restored)
                held, done = main.rows(restored, 1, old['since'])
                by_id = {r.quest_id: r for r in held}
                counts = (1, 1) if bits == 3 else (1, 0) if bits == 1 else (0, 0)
                self.assertEqual(by_id[36014].group_id, 1242)
                self.assertEqual(by_id[36014].counters, (*counts, 0, 0, 0, 0, 0, 0))
                self.assertEqual(set(by_id), {36014} if bits == 3 else {36014, qid})
                self.assertEqual({36512, 36513} & done, {36512, 36513} if bits == 3 else {36512} if bits == 1 else set())
                if qid != 36014:
                    self.assertEqual(by_id[qid].counters, (0,) * 8)
        for child in (36512, 36513):
            for bits in (0, 1):
                row = progress(child, bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row), row)
                held, _ = main.rows(row, 1, row['since'])
                self.assertEqual(next(r for r in held if r.quest_id == child).counters, (bits, 0, 0, 0, 0, 0, 0, 0))

    def test_invalid_legacy_values_cannot_be_normalized(self):
        for bits in (-1, 4, 5, True, False, '1', None, 1.0):
            with self.subTest(bits=repr(bits)):
                row = progress(36014, bits)
                self.assertEqual(main.restore_saved_story(row), row)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(row))
        row = progress(36014)
        row['quest'] = 36014.0
        self.assertEqual(main.restore_saved_story(row), row)
        with self.assertRaises(ValueError):
            main.validate(row)

    def test_flags_require_exact_owner_and_true_without_legacy_laundering(self):
        for qid in (36013, 36512, 36513, 36014, 36015):
            for field in (CARRY, REPORT):
                for value in (True, False, 1, 0, 'true', None):
                    row = progress(qid, **{field: value})
                    with self.subTest(qid=qid, field=field, value=repr(value)):
                        if (qid, field) in ((36512, CARRY), (36014, REPORT)) and value is True:
                            main.validate(row)
                        else:
                            with self.assertRaises(ValueError):
                                main.validate(row)
        for bits in range(4):
            row = progress(36014, bits, **{CARRY: True})
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(main.restore_saved_story(row))

    def test_later_stages_do_not_rewind_or_backpay(self):
        for qid in (36514, 36515, 36516, 36016):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row), row)
            held, done = main.rows(row, 1, row['since'])
            self.assertTrue({36512, 36513, 36014} <= done)
            self.assertTrue({36512, 36513, 36014}.isdisjoint(r.quest_id for r in held))


class Wudu36014StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'purchase.json'
        self.actor = 0x10000034fa031
        self.policies = {100: ItemPolicy('normal', 10)}
        self.store_type = PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100, 1, 3, 0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[5]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self, **kwargs):
        return self.store_type(self.path, self.actor, self.policies,
                               initial_wallets={'coin': 123, 'bound_silver': 25},
                               wall_clock=lambda: 1700000000., mono_clock=lambda: 100., **kwargs)

    def legacy_file(self, bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(36014, bits)
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        return self.path.read_bytes()

    def test_four_state_decode_persist_reload_preserves_all_other_fields(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(36014, bits))
                loaded = self.open_store()
                self.assertEqual(loaded.state, replace(self.assets, story_opening=expected))
                self.assertEqual(self.path.read_bytes(), old)
                loaded._commit(copy.deepcopy(loaded.state))
                doc = json.loads(self.path.read_bytes())
                self.assertEqual(doc['story_opening'], expected)
                self.assertEqual({k: v for k, v in doc.items() if k != 'story_opening'},
                                 {k: v for k, v in self.template.items() if k != 'story_opening'})
                saved = self.path.read_bytes()
                self.assertEqual(self.open_store().state, loaded.state)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_every_state_replace_failure_preserves_live_identity_disk_and_retry(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                loaded = self.open_store()
                live, before = loaded.state, copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36014 migration failed')) as failed:
                    with self.assertRaises(OSError):
                        loaded._commit(copy.deepcopy(live))
                    failed.assert_called_once()
                    self.assertEqual(failed.call_args.args[0], self.path)
                self.assertIs(loaded.state, live)
                self.assertEqual(loaded.state, before)
                self.assertEqual(self.path.read_bytes(), old)
                self.assertEqual(self.open_store().state, before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state, before)

    def test_illegal_legacy_decode_rejects_without_touching_disk(self):
        from native_purchase_store import PurchaseError
        for bits in (-1, 4, True, False, '1', None, 1.0):
            with self.subTest(bits=repr(bits)):
                old = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(), old)


class Wudu36014SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))
        self.flow.start(5)
        school = main.SCHOOLS[5]
        self.flow.session.travel.story_transfer(school['transfer'], school['destination'])
        self.flow.send(0xd47, struct.pack('>III', 10006, 0, 0))
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.resume_legacy(0)

    def reload_session(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session, flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in selected if int.from_bytes(p[4:8], 'big') == 0x3fd))
        flow.store = flow.session.active[2].store
        packets = flow.send(0xd47, struct.pack('>III', location['map_id'], 0, 0))
        self.assert_empty_accept(packets)
        return packets

    def resume_legacy(self, bits, qid=36014, **fields):
        # 临时旧存档导入检查点，绝不作为前序战斗实际完成的证据。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid, bits, **fields)
        self.flow.store.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        packets = self.reload_session()
        self.assertEqual(self.flow.store.state.story_opening, main.restore_saved_story(doc['story_opening']))
        return packets

    def unchanged(self, action):
        store = self.flow.store
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        packets = action()
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)
        self.assertNotIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in packets])
        return packets

    def fail_save(self, action):
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36014 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], self.flow.store.path)
        return packets

    def talk(self, qid, index=1, instance=1195):
        flow = self.flow
        world = flow.session.npcs
        point = world.points[str(instance)]
        z = {1195: 8167, 1435: 16470}[instance]
        world.position = point['x'], point['y'], round(z / 2), point['layer']
        world.height_details[str(instance)] = dict(wire_z=round(z / 2), physical_z=z, z_factor=2)
        world.visible.add(point['actor'])
        self.assertIn(0xce5, [int.from_bytes(p[4:8], 'big') for p in flow.send(0xcdc, struct.pack('>Q', point['actor']))])
        return flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, point['actor'], index))

    def snapshot(self, packets, counts, child=None, child_count=0, done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8], 'big') == q.SNAPSHOT)
        count = struct.unpack_from('>i', packet, 24)[0]
        offset, rows = 28, {}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i', packet, offset)
            rows[header[0]] = (header[1], header[6:])
            offset += 75
        self.assertEqual(rows[36014], (1242, (*counts, 0, 0, 0, 0, 0, 0)))
        self.assertEqual(set(rows) & {36512, 36513}, set() if child is None else {child})
        if child:
            self.assertEqual(rows[child], (901242, (child_count, 0, 0, 0, 0, 0, 0, 0)))
        for qid in done:
            self.assertTrue(packet[offset + qid // 8] & (1 << (qid % 8)))

    def assert_empty_accept(self, packets):
        for qid in (36014, 36512, 36513):
            self.assertNotIn(q.build_result(q.ACCEPT_RSP, qid, 0), packets)

    def poll_area(self, x=327369, y=87742, layer=0):
        # 使用既有权威位置采样fixture，实际执行Session内Story.poll及真实Store写入。
        with self.flow.area_sample(x, y, 8113, layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def fail_area_save(self):
        store = self.flow.store
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36014 area save failed')) as failed:
            with self.assertRaises(OSError):
                self.poll_area()
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], store.path)
        self.assertIs(store.state, live)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), raw)

    def pay_parent_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected, flow.role, 70)
        self.fail_save(lambda: flow.submit(36014, -1))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = flow.submit(36014)
        self.assert_empty_accept(packets)
        state = flow.store.state
        self.assertEqual(state.story_opening['quest'], 36514)
        self.assertNotIn(REPORT, state.story_opening)
        self.assertNotIn(CARRY, state.story_opening)
        self.assertEqual(state.wallets['bound_silver'], before.wallets.get('bound_silver', 0) + 50)
        self.assertEqual(state.actor_experience, expected.actor_experience)
        for attr in ('items', 'equipped', 'travel'):
            self.assertEqual(getattr(state, attr), getattr(before, attr))
        self.assertEqual(len(main.reward_tokens(state.story_opening)), len(main.reward_tokens(before.story_opening)) + 1)
        self.unchanged(lambda: flow.submit(36014, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        self.assertEqual(flow.store.state.story_opening, saved.story_opening)
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(saved, attr))
        for qid in (36512, 36513, 36014):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_predecessor_entry_original_area_then_talk_parent_reward_once_and_failed_saves(self):
        flow = self.flow
        self.resume_legacy(0, qid=36013)
        for qid in (36512, 36513, 36014):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
            packets = self.unchanged(lambda qid=qid: flow.send(q.ACCEPT_REQ, struct.pack('>IBI', qid, 0, 0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP, qid, -1), packets)
        self.unchanged(lambda: flow.submit(36013, -1))
        # 仅导入已合法汇报的36013临时检查点，不伪称回放其战斗或两次NPC对话。
        self.resume_legacy(0, qid=36013, wudu_36013_reported=True)
        self.fail_save(lambda: flow.submit(36013, -1))
        packets = flow.submit(36013)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (0, 0), 36512, done=(36013,))
        before = copy.deepcopy(flow.store.state)
        for qid in (36512, 36513, 36014):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.unchanged(lambda: self.talk(36513))
        self.unchanged(lambda: self.talk(36014))
        self.unchanged(lambda: self.talk(36512, 0))
        # 原圆半径严格小于1000、原层级0；错误地图、未落地及空权威采样均不可完成。
        self.unchanged(lambda: self.poll_area(layer=1))
        self.unchanged(lambda: self.poll_area(x=328370))
        self.unchanged(lambda: self.poll_area(x=328369))
        world = flow.session.npcs
        with patch.object(world, '_refresh_native_position', return_value=None):
            self.unchanged(flow.session.calendar.force_quick.story.poll)
        with patch.object(world, 'map_id', 10005):
            self.unchanged(lambda: self.poll_area())
        with patch.object(flow.session, 'scene_ready', False):
            self.unchanged(lambda: self.poll_area())
        self.fail_area_save()
        packets = self.poll_area(x=328368)
        self.assertIn(q.build_events([(1, (36512, 0, 1, None))]), packets)
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        self.unchanged(lambda: self.poll_area())
        self.unchanged(lambda: flow.submit(36014, -1))
        self.fail_save(lambda: flow.submit(36512, -1))
        packets = flow.submit(36512)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 0), 36513, done=(36512,))
        self.unchanged(lambda: self.poll_area())
        self.unchanged(lambda: flow.submit(36014, -1))
        self.unchanged(lambda: flow.submit(36513, -1))
        self.unchanged(lambda: self.talk(36513, 0))
        self.unchanged(lambda: self.talk(36513, 1, 1435))
        self.fail_save(lambda: self.talk(36513))
        packets = self.talk(36513)
        self.assertIn(q.build_events([(1, (36513, 0, 1, None))]), packets)
        self.snapshot(packets, (1, 0), 36513, 1, done=(36512,))
        self.unchanged(lambda: self.talk(36513))
        self.fail_save(lambda: flow.submit(36513, -1))
        packets = flow.submit(36513)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 1), done=(36512, 36513))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(before, attr))
        self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])
        self.snapshot(self.reload_session(), (1, 1), done=(36512, 36513))
        self.pay_parent_once()

    def test_legacy_later_talk_carry_survives_reload_failed_commit_and_consumes_once(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(2), (0, 0), 36512)
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.unchanged(lambda: flow.submit(36512, -1))
        self.unchanged(lambda: flow.submit(36513, -1))
        self.fail_area_save()
        self.poll_area()
        self.fail_save(lambda: flow.submit(36512, -1))
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.reload_session()
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        packets = flow.submit(36512)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 0), 36513, 1, done=(36512,))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.unchanged(lambda: flow.submit(36014, -1))
        self.unchanged(lambda: self.talk(36513))
        self.snapshot(self.reload_session(), (1, 0), 36513, 1, done=(36512,))
        self.fail_save(lambda: flow.submit(36513, -1))
        flow.submit(36513)
        self.pay_parent_once()

    def test_old_first_done_and_both_done_resume_without_repeating_facts(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(1), (1, 0), 36513, done=(36512,))
        self.unchanged(lambda: flow.submit(36512, -1))
        self.unchanged(lambda: flow.submit(36014, -1))
        self.unchanged(lambda: flow.submit(36513, -1))
        self.unchanged(lambda: self.poll_area(x=328370))
        self.talk(36513)
        flow.submit(36513)
        self.pay_parent_once()
        self.snapshot(self.resume_legacy(3), (1, 1), done=(36512, 36513))
        self.unchanged(lambda: flow.submit(36512, -1))
        self.unchanged(lambda: flow.submit(36513, -1))
        self.pay_parent_once()

    def test_empty_parent_without_report_and_wrong_commit_entry_cannot_pay(self):
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36014)
        flow.store._commit(state)
        self.unchanged(lambda: flow.submit(36014, -1))
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36014, **{REPORT: True})
        flow.store._commit(state)
        packets = self.unchanged(lambda: flow.send(q.COMMIT_REQ, struct.pack('>IBI', 36014, 0, 1)))
        self.assertIn(q.build_result(q.COMMIT_RSP, 36014, -1), packets)
        self.assertIs(flow.store.state.story_opening[REPORT], True)

    def test_child_completed_cold_bits_need_no_history_or_accept_transfer_replay(self):
        flow = self.flow
        for qid, following in ((36512, 36513), (36513, 36014)):
            with self.subTest(qid=qid):
                # 独立子段临时完成检查点，只验证冷读接交，不伪称回放区域或NPC对话。
                doc = copy.deepcopy(self.template)
                doc['story_opening'] = progress(qid, 1)
                doc['travel']['history'] = {}
                flow.store.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
                packets = self.reload_session()
                self.assertEqual(flow.store.state.story_opening, doc['story_opening'])
                self.assert_empty_accept(packets)
                story = flow.session.calendar.force_quick.story
                self.assertEqual(self.unchanged(story.poll), [])
                before = copy.deepcopy(flow.store.state)
                packets = flow.submit(qid)
                self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, qid, 0)), 1)
                self.assert_empty_accept(packets)
                self.assertEqual(flow.store.state.story_opening['quest'], following)
                for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
                    self.assertEqual(getattr(flow.store.state, attr), getattr(before, attr))
                self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])


if __name__ == '__main__':
    unittest.main()
