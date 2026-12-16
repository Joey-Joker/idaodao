"""36013原字节、四态迁移及隔离Store/Session接交；不回放前置战斗。"""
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
WORK = ROOT / 'tmp/story_wudu_36013_child_restore'
CARRY = 'bailiyanyang_legacy_done'
REPORT = 'wudu_36013_reported'
EXPECTED = ((36510, {}), (36511, {}), (36510, {CARRY: True}), (36013, {REPORT: True}))


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[5]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Wudu36013SourceMigrationTests(unittest.TestCase):
    def test_exact_original_bytes_partition_empty_accept_and_reward(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        source = evidence['source']
        with Path(source['table']).open('rb') as stream:
            for row in (source, *source['exact_ranges']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset'] - row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        raw = (WORK / 'source_36013.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        parent = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([(int(n.attrib['nID']), [int(i.attrib['v']) for i in n.findall('./vecRequestIndex/vecRequestIndex')])
                          for n in children], [(36510, [0]), (36511, [1])])
        for node in (parent, *children):
            self.assertEqual((node.attrib['acceptEvent'], node.attrib['q_acceptEvent'], node.attrib['finishEvent']), ('', '', ''))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [36012])
        self.assertEqual(main.STAGES[36013], (36510, 36511))
        self.assertEqual(main.SCHOOL_TARGETS[36013], [])
        self.assertEqual(main.TALKS[36510], {0: (10121037, 1160)})
        self.assertEqual(main.TALKS[36511], {1: (10121007, 1435)})
        self.assertEqual(main.SCHOOL_RADICES[36511], (2,))  # 原索引1在独立子段中占本地位0。
        for child in (36510, 36511):
            self.assertEqual(main.SCHOOL_MAPS[child], 10006)
            self.assertEqual(main.GROUPS[child], 901242)
            self.assertNotIn(child, main.REWARDS)
            self.assertNotIn(child, main.EVENT_END)
            self.assertNotIn(child, main.BY_QUEST)
            self.assertEqual(main.acceptance_presentations(child), [])
            self.assertEqual(main.SCHOOLS[5]['stages'][str(child)], evidence['candidate_stages'][str(child)])
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(path[path.index(36012):path.index(36014)+1], (36012, 36510, 36511, 36013, 36512, 36513, 36014))
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[36013], REPORT)
        self.assertEqual(main.REWARDS[36013], dict(silver=40, experience=50, exp_max_level=30,
                         goods=[dict(career=None, kind='equip', id=6704002, count=1, bound=True)]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward', 'nExpReward', 'nExpMaxLevel')], [40, 50, 30])
        goods = [n.attrib for n in parent.findall('./regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual([(int(n['dwItemReward']), int(n['nItemRewardCount']), n['bBinding']) for n in goods], [(6704002, 1, 'true')])

    def test_candidate_changes_only_three_wudu_stages_and_keeps_all_rewards(self):
        baseline = json.loads((WORK / 'baseline/static/story_school_openings.json').read_bytes())
        candidate = json.loads((WORK / 'candidate/static/story_school_openings.json').read_bytes())
        expected = copy.deepcopy(baseline)
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        expected['5']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(candidate, expected)
        self.assertEqual(len(candidate['5']['stages']), len(baseline['5']['stages']) + 2)
        first, second = copy.deepcopy(baseline['5']['stages']['36013']['targets'])
        del second['after']
        self.assertEqual(candidate['5']['stages']['36510']['targets'], [first])
        self.assertEqual(candidate['5']['stages']['36511']['targets'], [second])
        self.assertTrue(main.objective_ready(36511, 0, second))
        for relative, record in evidence['baseline'].items():
            self.assertEqual(hashlib.sha256((WORK / 'baseline' / relative).read_bytes()).hexdigest(), record['baseline_sha256'])
        self.assertEqual((ROOT / 'static/story_quest_rewards.json').read_bytes(),
                         (WORK / 'baseline/static/story_quest_rewards.json').read_bytes())
        for parent, children in ((27070, (27071, 27072)), (39622, (39724,)), (28820, (10198,))):
            self.assertEqual(main.STAGES[parent], children)

    def test_all_four_old_bits_validate_rows_and_idempotence_without_mutating_input(self):
        for bits, (qid, fields) in enumerate(EXPECTED):
            with self.subTest(bits=bits):
                old = progress(36013, bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored, dict(old, quest=qid, bits=0, **fields))
                self.assertEqual(old, before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored), restored)
                held, done = main.rows(restored, 1, old['since'])
                by_id = {r.quest_id: r for r in held}
                counts = (1, 1) if bits == 3 else (1, 0) if bits == 1 else (0, 0)
                self.assertEqual(by_id[36013].group_id, 1242)
                self.assertEqual(by_id[36013].counters, (*counts, 0, 0, 0, 0, 0, 0))
                self.assertEqual(set(by_id), {36013} if bits == 3 else {36013, qid})
                self.assertEqual({36510, 36511} & done, {36510, 36511} if bits == 3 else {36510} if bits == 1 else set())
                if qid != 36013:
                    self.assertEqual(by_id[qid].counters, (0,) * 8)
        for child in (36510, 36511):
            for bits in (0, 1):
                row = progress(child, bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row), row)
                held, _ = main.rows(row, 1, row['since'])
                self.assertEqual(next(r for r in held if r.quest_id == child).counters, (bits, 0, 0, 0, 0, 0, 0, 0))

    def test_invalid_legacy_values_cannot_be_normalized(self):
        for bits in (-1, 4, 5, True, False, '1', None, 1.0):
            with self.subTest(bits=repr(bits)):
                row = progress(36013, bits)
                self.assertEqual(main.restore_saved_story(row), row)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(row))
        row = progress(36013)
        row['quest'] = 36013.0
        self.assertEqual(main.restore_saved_story(row), row)
        with self.assertRaises(ValueError):
            main.validate(row)

    def test_flags_require_exact_owner_and_true_without_legacy_laundering(self):
        for qid in (36012, 36510, 36511, 36013, 36014):
            for field in (CARRY, REPORT):
                for value in (True, False, 1, 0, 'true', None):
                    row = progress(qid, **{field: value})
                    with self.subTest(qid=qid, field=field, value=repr(value)):
                        if (qid, field) in ((36510, CARRY), (36013, REPORT)) and value is True:
                            main.validate(row)
                        else:
                            with self.assertRaises(ValueError):
                                main.validate(row)
        for bits in range(4):
            row = progress(36013, bits, **{CARRY: True})
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(main.restore_saved_story(row))

    def test_later_stages_do_not_rewind_or_backpay(self):
        for qid in (36512, 36513, 36514, 36515, 36516, 36017, 36517, 36025):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row), row)
            held, done = main.rows(row, 1, row['since'])
            self.assertTrue({36510, 36511, 36013} <= done)
            self.assertTrue({36510, 36511, 36013}.isdisjoint(r.quest_id for r in held))


class Wudu36013StoreTests(unittest.TestCase):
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
        doc['story_opening'] = progress(36013, bits)
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        return self.path.read_bytes()

    def test_four_state_decode_persist_reload_preserves_all_other_fields(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(36013, bits))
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
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36013 migration failed')) as failed:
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


class Wudu36013SessionTests(unittest.TestCase):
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
        return flow.send(0xd47, struct.pack('>III', location['map_id'], 0, 0))

    def resume_legacy(self, bits, qid=36013):
        # 临时旧存档导入检查点，绝不作为前序战斗实际完成的证据。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid, bits)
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
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36013 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], self.flow.store.path)
        return packets

    def talk(self, qid, index, instance):
        flow = self.flow
        world = flow.session.npcs
        point = world.points[str(instance)]
        z = {1160: 16471, 1435: 16470}[instance]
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
        self.assertEqual(rows[36013], (1242, (*counts, 0, 0, 0, 0, 0, 0)))
        self.assertEqual(set(rows) & {36510, 36511}, set() if child is None else {child})
        if child:
            self.assertEqual(rows[child], (901242, (child_count, 0, 0, 0, 0, 0, 0, 0)))
        for qid in done:
            self.assertTrue(packet[offset + qid // 8] & (1 << (qid % 8)))

    def assert_empty_accept(self, packets):
        for qid in (36013, 36510, 36511):
            self.assertNotIn(q.build_result(q.ACCEPT_RSP, qid, 0), packets)

    def pay_parent_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected, flow.role, 50)
        self.fail_save(lambda: flow.submit(36013, -1))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        flow.submit(36013)
        state = flow.store.state
        self.assertEqual(state.story_opening['quest'], 36512)
        self.assertNotIn(REPORT, state.story_opening)
        self.assertNotIn(CARRY, state.story_opening)
        self.assertEqual(state.wallets['bound_silver'], before.wallets.get('bound_silver', 0) + 40)
        self.assertEqual(state.actor_experience, expected.actor_experience)
        added = [item for item in state.items if item not in before.items]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0].template_id, 6704002)
        self.assertTrue(added[0].flags & 1)
        self.assertEqual(sum(i.template_id == 6704002 for i in state.items),
                         sum(i.template_id == 6704002 for i in before.items) + 1)
        self.assertEqual(len(main.reward_tokens(state.story_opening)), len(main.reward_tokens(before.story_opening)) + 1)
        self.unchanged(lambda: flow.submit(36013, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        self.assertEqual(flow.store.state.story_opening, saved.story_opening)
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(saved, attr))
        for qid in (36510, 36511, 36013):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_predecessor_entry_two_native_talks_parent_reward_once_with_failed_saves(self):
        flow = self.flow
        self.resume_legacy(0, qid=36012)
        for qid in (36510, 36511, 36013):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
            packets = self.unchanged(lambda qid=qid: flow.send(q.ACCEPT_REQ, struct.pack('>IBI', qid, 0, 0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP, qid, -1), packets)
        self.unchanged(lambda: self.talk(36510, 0, 1160))
        self.unchanged(lambda: self.talk(36511, 1, 1435))
        self.unchanged(lambda: flow.submit(36012, -1))
        # 仅导入明确标注的已完成36012临时检查点，随后使用真实接交协议。
        self.resume_legacy(main.EVENT_END[36012], qid=36012)
        self.fail_save(lambda: flow.submit(36012, -1))
        packets = flow.submit(36012)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (0, 0), 36510, done=(36012,))
        self.unchanged(lambda: flow.submit(36013, -1))
        self.unchanged(lambda: flow.submit(36511, -1))
        self.unchanged(lambda: flow.submit(36510, -1))
        self.unchanged(lambda: self.talk(36511, 1, 1435))
        self.unchanged(lambda: self.talk(36510, 1, 1160))
        self.unchanged(lambda: self.talk(36510, 0, 1435))
        self.unchanged(lambda: self.talk(36013, 0, 1160))
        before = copy.deepcopy(flow.store.state)
        self.fail_save(lambda: self.talk(36510, 0, 1160))
        packets = self.talk(36510, 0, 1160)
        self.assertIn(q.build_events([(1, (36510, 0, 1, None))]), packets)
        self.snapshot(packets, (0, 0), 36510, 1)
        self.unchanged(lambda: self.talk(36510, 0, 1160))
        self.unchanged(lambda: flow.submit(36013, -1))
        self.fail_save(lambda: flow.submit(36510, -1))
        packets = flow.submit(36510)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 0), 36511, done=(36510,))
        self.unchanged(lambda: flow.submit(36013, -1))
        self.unchanged(lambda: flow.submit(36511, -1))
        self.unchanged(lambda: self.talk(36511, 0, 1435))
        self.unchanged(lambda: self.talk(36511, 1, 1160))
        self.fail_save(lambda: self.talk(36511, 1, 1435))
        packets = self.talk(36511, 1, 1435)
        self.assertIn(q.build_events([(1, (36511, 0, 1, None))]), packets)  # 请求索引1，通知使用子段本地槽0。
        self.snapshot(packets, (1, 0), 36511, 1, done=(36510,))
        self.unchanged(lambda: self.talk(36511, 1, 1435))
        self.fail_save(lambda: flow.submit(36511, -1))
        packets = flow.submit(36511)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 1), done=(36510, 36511))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(before, attr))
        self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])
        self.snapshot(self.reload_session(), (1, 1), done=(36510, 36511))
        self.pay_parent_once()

    def test_legacy_later_talk_carry_survives_reload_failed_commit_and_consumes_once(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(2), (0, 0), 36510)
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.unchanged(lambda: flow.submit(36510, -1))
        self.unchanged(lambda: flow.submit(36511, -1))
        self.talk(36510, 0, 1160)
        self.fail_save(lambda: flow.submit(36510, -1))
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.reload_session()
        self.assertIs(flow.store.state.story_opening[CARRY], True)
        self.assertEqual(flow.store.state.story_opening['bits'], 1)
        packets = flow.submit(36510)
        self.assert_empty_accept(packets)
        self.snapshot(packets, (1, 0), 36511, 1, done=(36510,))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.unchanged(lambda: flow.submit(36013, -1))
        self.unchanged(lambda: self.talk(36511, 1, 1435))
        self.snapshot(self.reload_session(), (1, 0), 36511, 1, done=(36510,))
        self.fail_save(lambda: flow.submit(36511, -1))
        flow.submit(36511)
        self.pay_parent_once()

    def test_old_first_done_and_both_done_resume_without_repeating_facts(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(1), (1, 0), 36511, done=(36510,))
        self.unchanged(lambda: flow.submit(36510, -1))
        self.unchanged(lambda: flow.submit(36013, -1))
        self.unchanged(lambda: flow.submit(36511, -1))
        self.talk(36511, 1, 1435)
        flow.submit(36511)
        self.pay_parent_once()
        self.snapshot(self.resume_legacy(3), (1, 1), done=(36510, 36511))
        self.unchanged(lambda: flow.submit(36510, -1))
        self.unchanged(lambda: flow.submit(36511, -1))
        self.pay_parent_once()

    def test_empty_parent_without_report_and_wrong_commit_entry_cannot_pay(self):
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36013)
        flow.store._commit(state)
        self.unchanged(lambda: flow.submit(36013, -1))
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36013, **{REPORT: True})
        flow.store._commit(state)
        packets = self.unchanged(lambda: flow.send(q.COMMIT_REQ, struct.pack('>IBI', 36013, 0, 1)))
        self.assertIn(q.build_result(q.COMMIT_RSP, 36013, -1), packets)
        self.assertIs(flow.store.state.story_opening[REPORT], True)


if __name__ == '__main__':
    unittest.main()
