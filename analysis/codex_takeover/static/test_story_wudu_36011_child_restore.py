"""36011原交谈/击杀两子、170态与隔离Store/Session；不回放36010副本。"""
import copy
from collections import Counter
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
WORK = ROOT / 'tmp/story_wudu_36011_child_restore'
CARRY = 'wudu_36011_carry'
REPORT = 'wudu_36011_reported'
CHILDREN = (36526, 36527)
RADICES = (5, 17, 2)
LIMITS = (4, 16, 1)
SAMPLES = (0, 1, 4, 5, 6, 83, 84, 85, 86, 90, 168, 169)


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[5]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


def decode(bits, radices=RADICES):
    counts = []
    for radix in radices:
        bits, digit = divmod(bits, radix)
        counts.append(digit)
    assert bits == 0
    return tuple(counts)


class Wudu36011SourceMigrationTests(unittest.TestCase):
    def test_exact_original_bytes_order_events_counts_transfer_and_rewards(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        source = evidence['source']
        with Path(source['table']).open('rb') as stream:
            for row in (source, *source['exact_ranges'], evidence['transfer']):
                stream.seek(row['offset'])
                self.assertEqual(hashlib.sha256(stream.read(row['end_offset']-row['offset'])).hexdigest(), row['sha256'])
        raw = (WORK / 'source_36011.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        parent = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([(int(n.attrib['nID']), [int(i.attrib['v']) for i in n.findall('./vecRequestIndex/vecRequestIndex')])
                          for n in children], [(36526, [2]), (36527, [0, 1])])
        self.assertEqual([n.attrib['acceptEvent'] for n in children], ['ShowNoviceGuideTip(5004)',
            'SetPlotStatus(755,1)AddNpcTalkTime(10105442,"此地附近有灵犀点，前往打坐可获得修为，M键打开地图可查看位置。",3,10)'])
        self.assertEqual([n.attrib['finishEvent'] for n in children], ['TranferActor(18107)', ''])
        self.assertEqual([n.attrib['q_finishEvent'] for n in children], ['local a = 1', ''])
        self.assertTrue(all(n.attrib['q_acceptEvent'] == '' for n in children))
        for key in ('acceptEvent', 'q_acceptEvent', 'finishEvent', 'q_finishEvent', 'q_commitEvent'):
            self.assertEqual(parent.attrib[key], '')
        self.assertEqual(parent.attrib['commitEvent'], 'AddSelfTalkTime("前面就是羲和谷，研阳师兄和奉月姐姐应该已经到了，快过去吧。",3,5,"voice_WJwudurenwu-a-04")')
        self.assertTrue(all(n.attrib[k] == '' for n in parent.findall('./request/request') for k in ('finishEvent', 'q_finishEvent')))
        self.assertEqual(main.STAGES[36011], CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[36011], [])
        self.assertEqual(main.SCHOOL_RADICES[36526], (2,))
        self.assertEqual(main.SCHOOL_RADICES[36527], (5, 17))
        self.assertEqual(main.TALKS[36526], {2: (10121006, 1167)})
        self.assertEqual([(t['index'], t['target'], t['second']) for t in main.SCHOOL_TARGETS[36527]], [(0, 20121017, 4), (1, 20121016, 16)])
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(path[path.index(36010):path.index(36012)+1], (36010, *CHILDREN, 36011, 36012))
        for child in CHILDREN:
            self.assertEqual(main.GROUPS[child], 901242)
            self.assertEqual(main.SCHOOL_MAPS[child], 10006)
            self.assertNotIn(child, main.REWARDS)
            self.assertNotIn(child, main.EVENT_END)
            self.assertNotIn(child, main.BY_QUEST)
            self.assertEqual(main.acceptance_presentations(child), [q.build_result(q.ACCEPT_RSP, child, 0)])
        self.assertEqual(main.acceptance_presentations(36011), [])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[36011], REPORT)
        self.assertEqual(main.REWARDS[36011], dict(silver=55, experience=80, exp_max_level=30,
            goods=[dict(career=None, kind='item', id=2002009, count=5, bound=True)]))
        transfer = ET.fromstring((WORK / 'source_transfer_18107.bin').read_bytes())
        self.assertEqual(transfer.attrib, evidence['transfer']['attributes'])
        self.assertEqual({k: transfer.attrib[k] for k in ('MapId', 'PosX', 'PosY', 'Layer', 'Direction')},
                         dict(MapId='10006', PosX='355193', PosY='97071', Layer='1', Direction='300'))

    def test_scope_only_three_nodes_frozen_work_baseline_and_entire_reward_table(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        baseline = json.loads((WORK / 'baseline/static/story_school_openings.json').read_bytes())
        candidate = json.loads((WORK / 'candidate/static/story_school_openings.json').read_bytes())
        expected = copy.deepcopy(baseline)
        expected['5']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(candidate, expected)
        self.assertEqual(len(candidate['5']['stages']), len(baseline['5']['stages'])+2)
        for child, indices in ((36526, (2,)), (36527, (0, 1))):
            targets = [copy.deepcopy(baseline['5']['stages']['36011']['targets'][i]) for i in indices]
            for target in targets:
                target.pop('after', None)
            self.assertEqual(main.SCHOOL_TARGETS[child], targets)
        for relative, row in evidence['baseline'].items():
            self.assertEqual(hashlib.sha256((WORK / 'baseline' / relative).read_bytes()).hexdigest(), row['baseline_sha256'])
        rewards = json.loads((WORK / 'baseline/static/story_quest_rewards.json').read_bytes())
        self.assertEqual(main.REWARDS, {int(k): v for k, v in rewards.items()})

    def test_all_170_old_states_preserve_digits_validate_rows_and_idempotence(self):
        counts, matrix = Counter(), []
        for bits in range(170):
            old = progress(36011, bits)
            original = copy.deepcopy(old)
            digits = decode(bits)
            expected = 36526 if not digits[2] else 36527 if digits[:2] != LIMITS[:2] else 36011
            row = main.restore_saved_story(old)
            self.assertEqual(old, original)
            self.assertEqual(row['quest'], expected)
            self.assertEqual(row['receipt'], old['receipt'])
            self.assertEqual(row['since'], old['since'])
            self.assertEqual(main.restore_saved_story(row), row)
            main.validate(row)
            if expected == 36526:
                rebuilt, prefix = (*decode(row.get(CARRY, 0), (5, 17)), row['bits']), 0
            elif expected == 36527:
                rebuilt, prefix = (*main.school_counts(36527, row['bits']), 1), 1
                self.assertNotIn(CARRY, row)
            else:
                rebuilt, prefix = LIMITS, 2
                self.assertEqual(row['bits'], 0)
                self.assertIs(row[REPORT], True)
                self.assertNotIn(CARRY, row)
            self.assertEqual(tuple(rebuilt), digits)
            held, done = main.rows(row, 18, row['since'])
            by_id = {r.quest_id: r for r in held}
            parent_counts = tuple(int(i < prefix) for i in range(2))+(0,)*6
            self.assertEqual(by_id[36011].counters, parent_counts)
            self.assertEqual(by_id[36011].group_id, 1242)
            self.assertEqual(done & set(CHILDREN), set(CHILDREN[:prefix]))
            self.assertEqual(set(by_id), {36011} if prefix == 2 else {36011, expected})
            if prefix < 2:
                local = tuple(main.school_counts(expected, row['bits']))
                self.assertEqual(by_id[expected].counters, local+(0,)*(8-len(local)))
            counts[str(expected)] += 1
            matrix.append(dict(old_bits=bits, old_counts=digits, restored=row,
                held=[dict(quest=r.quest_id, group=r.group_id, counters=r.counters) for r in held],
                done_children=sorted(done & set(CHILDREN))))
        self.assertEqual(counts, {'36526': 85, '36527': 84, '36011': 1})
        (WORK / 'migration_matrix_summary.json').write_text(json.dumps(dict(
            legal_states=170, old_radices=RADICES, destination_counts=counts,
            all_digits_preserved=True, validate_rows_and_idempotence=True, matrix=matrix), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_all_local_bits_carry_and_report_ownership_invalid_old_states(self):
        for qid, upper in ((36526, 2), (36527, 85)):
            for bits in range(upper):
                row = progress(qid, bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row), row)
                held, _ = main.rows(row, 18, row['since'])
                local = tuple(main.school_counts(qid, bits))
                self.assertEqual(next(r.counters for r in held if r.quest_id == qid), local+(0,)*(8-len(local)))
        for bits in (0, 1):
            for carry in range(1, 85):
                main.validate(progress(36526, bits, **{CARRY: carry}))
        for qid in (36010, *CHILDREN, 36011, 36012):
            for value in (True, False, 0, -1, 1.0, '1', None, 85):
                with self.assertRaises(ValueError):
                    main.validate(progress(qid, **{CARRY: value}))
            for value in (True, False, 1, 0, None, 'true'):
                row = progress(qid, **{REPORT: value})
                if qid == 36011 and value is True:
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):
                        main.validate(row)
        with self.assertRaises(ValueError):
            main.validate(progress(36527, **{CARRY: 1}))
        for bits in (-1, 170, True, False, '1', None, 1.0):
            row = progress(36011, bits)
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(row)
        for bits in SAMPLES:
            row = progress(36011, bits, **{CARRY: 1})
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(row)

    def test_kills_cannot_spawn_or_credit_before_commit_and_use_local_counters(self):
        for qid in CHILDREN:
            row = progress(qid)
            active = main.active_story_groups(row, 10006)
            self.assertEqual({main.STORY_MOBS[10006][p][0] for p in active},
                             set() if qid == 36526 else {20121017, 20121016})
            for template, local in ((20121017, 0), (20121016, 1)):
                point = next(p for p, value in main.STORY_MOBS[10006].items() if value[0] == template)
                draft = copy.deepcopy(row)
                for _ in range(30):
                    main.credit_school_kill(draft, 10006, point, template)
                self.assertEqual(main.school_counts(qid, draft['bits']), [0] if qid == 36526 else
                    [4 if local == 0 else 0, 16 if local == 1 else 0])
                main.credit_school_kill(row, 10005, point, template)
                self.assertEqual(row['bits'], 0)
        self.assertEqual(main.active_story_groups(progress(36526, 1, **{CARRY: 84}), 10006), set())
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[36526]], [2])
        self.assertEqual(main.school_counts(36526, 1), [1])
        self.assertEqual(main.school_counts(36527, 5), [0, 1])
        self.assertTrue(all(main.objective_ready(c, 0, t) for c in CHILDREN for t in main.SCHOOL_TARGETS[c]))

    def test_later_task_does_not_rewind_or_backpay(self):
        row = progress(36012)
        main.validate(row)
        self.assertEqual(main.restore_saved_story(row), row)
        held, done = main.rows(row, 18, row['since'])
        self.assertTrue({*CHILDREN, 36011} <= done)
        self.assertTrue({*CHILDREN, 36011}.isdisjoint(r.quest_id for r in held))


class Wudu36011StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'purchase.json'
        self.actor, self.policies, self.store_type = 0x10000034fa031, {100: ItemPolicy('normal', 10)}, PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100, 1, 3, 0)])
        state = copy.deepcopy(store.state)
        state.story_opening = progress(36526)
        state.travel['location'] = dict(main.SCHOOLS[5]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template, self.assets = json.loads(self.path.read_bytes()), copy.deepcopy(store.state)

    def open_store(self, **kwargs):
        return self.store_type(self.path, self.actor, self.policies,
            initial_wallets={'coin': 123, 'bound_silver': 25}, wall_clock=lambda: 1700000000., mono_clock=lambda: 100., **kwargs)

    def legacy_file(self, bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(36011, bits)
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        return self.path.read_bytes()

    def test_boundary_and_out_of_order_decode_persist_reload_keeps_all_other_fields(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(36011, bits))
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

    def test_each_boundary_replace_failure_keeps_live_identity_disk_assets_and_retry(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                loaded = self.open_store()
                live, before = loaded.state, copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36011 migration failed')) as failed:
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

    def test_illegal_legacy_values_reject_without_disk_change(self):
        from native_purchase_store import PurchaseError
        for bits in (-1, 170, True, False, '1', None, 1.0):
            old = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):
                self.open_store()
            self.assertEqual(self.path.read_bytes(), old)



class Wudu36011SessionTests(unittest.TestCase):
    def setUp(self):
        from gm_online_level import OnlineLevel
        from native_dungeon_runtime import POLICY
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile, 'tempdir', str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))
        (self.flow.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf8')
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.start(5)
        # 沿用既有五毒长链的临时18级检查点，不声明回放前序链，也不改战斗参数。
        OnlineLevel(self.flow.session)(self.flow.session.active[2], self.flow.session.role,
            dict(action='set_level', level=18), 'e'*32)
        self.flow.role = self.flow.session.role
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
        self.assert_no_accept_replay(packets)
        return packets


    def resume_legacy(self, bits, qid=36011, *, no_history=False, **fields):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid, bits, **fields)
        if no_history:
            doc['travel']['history'] = {}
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
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36011 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], self.flow.store.path)
        return packets


    def talk(self, qid=36526, index=2, instance=1167):
        flow, world = self.flow, self.flow.session.npcs
        point = world.points[str(instance)]
        z = {1167: 17359, 1195: 8167}[instance]
        world.position = point['x'], point['y'], round(z/2), point['layer']
        world.height_details[str(instance)] = dict(wire_z=round(z/2), physical_z=z, z_factor=2)
        world.visible.add(point['actor'])
        self.assertIn(0xce5, [int.from_bytes(p[4:8], 'big') for p in flow.send(0xcdc, struct.pack('>Q', point['actor']))])
        return flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, point['actor'], index))


    def snapshot(self, packets, prefix, child=None, local=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8], 'big') == q.SNAPSHOT)
        count = struct.unpack_from('>i', packet, 24)[0]
        offset, rows = 28, {}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i', packet, offset)
            rows[header[0]] = (header[1], header[6:])
            offset += 75
        self.assertEqual(rows[36011], (1242, tuple(int(i < prefix) for i in range(2))+(0,)*6))
        self.assertEqual(set(rows) & set(CHILDREN), set() if child is None else {child})
        if child:
            self.assertEqual(rows[child], (901242, (*local, *((0,)*(8-len(local))))))
        for qid in CHILDREN[:prefix]:
            self.assertTrue(packet[offset + qid//8] & (1 << (qid%8)))

    def assert_presentations(self, packets, expected=()):
        actual = [packet for packet in packets if packet in
                  [q.build_result(q.ACCEPT_RSP, qid, 0) for qid in (*CHILDREN, 36011)]]
        self.assertEqual(actual, [q.build_result(q.ACCEPT_RSP, qid, 0) for qid in expected])

    def assert_no_accept_replay(self, packets):
        self.assert_presentations(packets)

    def child_commit(self, qid):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.fail_save(lambda: flow.submit(qid, -1))
        packets = flow.submit(qid)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, qid, 0)), 1)
        self.assert_presentations(packets, (36527,) if qid == 36526 else ())
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(before, attr))
        self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])
        self.unchanged(lambda: flow.submit(qid, -1))
        if qid == 36526:
            from native_travel_catalog import tables, transfer_location
            story = flow.session.calendar.force_quick.story
            token = story.transfer_token(dict(flow.store.state.story_opening, quest=36526))
            self.assertIs(flow.store.state.story_opening['wudu_36526_finish_transfer'], True)
            self.unchanged(lambda: flow.submit(36527, -1))
            transfer = story.poll()
            self.assertIn(0x3fd, [int.from_bytes(p[4:8], 'big') for p in transfer])
            pending = flow.store.state.travel['pending']
            target = transfer_location(tables()[1][18107])
            self.assertEqual((pending['token'], pending['teleport_id'], pending['target']), (token, 18107, target))
            flow.send(0xd47, struct.pack('>III', 10006, 0, 0))
            self.assertIsNone(flow.store.state.travel['pending'])
            self.assertEqual(flow.store.state.travel['location'], target)
            self.assertEqual(flow.store.state.travel['history'][token], 'complete')
            self.assertIs(flow.store.state.story_opening['wudu_36526_finish_transfer'], True)
        return packets

    def pay_parent_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected, flow.role, 80)
        self.fail_save(lambda: flow.submit(36011, -1))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = flow.submit(36011)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, 36011, 0)), 1)
        self.assert_no_accept_replay(packets)
        self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP, 36012, 0)), 1)
        state = flow.store.state
        self.assertEqual(state.story_opening['quest'], 36012)
        self.assertNotIn(REPORT, state.story_opening)
        self.assertNotIn(CARRY, state.story_opening)
        self.assertEqual(state.wallets['bound_silver'], before.wallets.get('bound_silver', 0)+55)
        self.assertEqual(state.actor_experience, expected.actor_experience)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == 2002009 and bool(i.flags & 1)),
                         sum(i.count for i in before.items if i.template_id == 2002009 and bool(i.flags & 1))+5)
        self.assertEqual([i for i in state.items if i.template_id != 2002009], [i for i in before.items if i.template_id != 2002009])
        for attr in ('equipped', 'travel'):
            self.assertEqual(getattr(state, attr), getattr(before, attr))
        self.assertEqual(len(main.reward_tokens(state.story_opening)), len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda: flow.submit(36011, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        for attr in ('story_opening', 'items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(saved, attr))
        for qid in (*CHILDREN, 36011):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_real_talk_then_20_original_kills_local_events_child_commits_reward_once(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(0, no_history=True), 0, 36526, (0,))
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening, 10006), set())
        for qid in (*CHILDREN, 36011):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
            packets = self.unchanged(lambda qid=qid: flow.send(q.ACCEPT_REQ, struct.pack('>IBI', qid, 0, 0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP, qid, -1), packets)
        self.unchanged(lambda: self.talk(index=0))
        self.unchanged(lambda: self.talk(instance=1195))
        self.unchanged(lambda: self.talk(qid=36011))
        self.fail_save(self.talk)
        packets = self.talk()
        self.assertIn(q.build_events([(1, (36526, 0, 1, None))]), packets)
        self.snapshot(packets, 0, 36526, (1,))
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening, 10006), set())
        self.unchanged(self.talk)
        self.snapshot(self.reload_session(), 0, 36526, (1,))
        self.assertEqual(flow.store.state.travel['history'], {})
        self.snapshot(self.child_commit(36526), 1, 36527, (0, 0))
        self.unchanged(lambda: flow.submit(36011, -1))
        for target in main.SCHOOL_TARGETS[36527]:
            flow.defeat_school_group(36527, target)
        self.assertEqual(main.school_counts(36527, flow.store.state.story_opening['bits']), [4, 16])
        self.snapshot(self.child_commit(36527), 2)
        self.snapshot(self.reload_session(), 2)
        self.pay_parent_once()
        (WORK / 'session_combat_summary.json').write_text(json.dumps(dict(
            original_counts=[4, 16], required_kill_credit_total=20, actual_session_world_combat=True,
            original_basic_attack=True, original_stats_counts_and_hp=True, temporary_level_checkpoint=18,
            seeded_entry='36011旧bits0临时档；不声称回放36010副本',
            finish='标准成功COMMIT_RSP一次；36526完成后加载18107才可交36527；历史无意图不补播'), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_partial_later_kill_carry_real_failed_write_cold_read_retry_and_consumption(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(83), 0, 36526, (0,))
        self.assertEqual(flow.store.state.story_opening[CARRY], 83)
        self.talk()
        self.reload_session()
        self.snapshot(self.child_commit(36526), 1, 36527, (3, 16))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.reload_session()
        import native_purchase_store
        import random
        from static.world_mobs.test_world_mob_runtime import Terrain, Clock
        original_replace = native_purchase_store._replace_purchase_bytes
        captured, observed = {}, []
        mobs = flow.session.world_mobs
        mobs.terrain, mobs.clock, mobs.rng = Terrain(), Clock(), random.Random(0)
        mobs.test_events = []

        def observe(event, **details):
            mobs.test_events.append((event, details))
            if event == 'career_description_phase_exception' and details['error'] == '36011 actual kill credit save failed':
                self.assertIs(flow.store.state, captured['live'])
                self.assertEqual(flow.store.state, captured['state'])
                self.assertEqual(flow.store.path.read_bytes(), captured['disk'])
                self.assertEqual(mobs.state, captured['world'])
                from native_purchase_store import PurchaseStore
                cold = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies)
                self.assertEqual(cold.state.story_opening, captured['state'].story_opening)
                self.assertIs(details['store_unchanged'], True)
                self.assertIs(details['retry'], True)
                observed.append(details)

        mobs.emit = observe

        def failed_credit(path, data):
            doc = json.loads(data)
            if (not captured and path == flow.store.path
                    and doc['story_opening']['bits'] != flow.store.state.story_opening['bits']):
                captured.update(live=flow.store.state, state=copy.deepcopy(flow.store.state),
                                disk=path.read_bytes(), world=copy.deepcopy(flow.session.world_mobs.state))
                raise OSError('36011 actual kill credit save failed')
            return original_replace(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=failed_credit):
            flow.defeat_school_group(36527, main.SCHOOL_TARGETS[36527][0])
        self.assertTrue(captured)
        self.assertEqual(len(observed), 1)
        self.assertEqual(flow.store.state.story_opening['bits'], 84)
        (WORK / 'session_kill_failed_save_summary.json').write_text(json.dumps(dict(
            failed_write_count=1, captured_old_bits=captured['state'].story_opening['bits'],
            in_memory_and_disk_and_world_unchanged_at_failure=True, cold_read_at_failure=True,
            phase_exception=observed, normal_original_phase_retry_succeeded=True), ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        self.snapshot(self.reload_session(), 1, 36527, (4, 16))
        self.snapshot(self.child_commit(36527), 2)
        self.pay_parent_once()

    def test_old_later_kills_full_do_not_skip_original_talk_or_child_commit(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(84, no_history=True), 0, 36526, (0,))
        self.assertEqual(flow.store.state.story_opening[CARRY], 84)
        for qid in (*CHILDREN, 36011):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.fail_save(self.talk)
        self.talk()
        self.unchanged(lambda: flow.submit(36011, -1))
        self.snapshot(self.child_commit(36526), 1, 36527, (4, 16))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening, 10006), set())
        self.snapshot(self.child_commit(36527), 2)
        self.pay_parent_once()

    def test_cold_completed_children_no_history_poll_and_same_scene_do_not_replay(self):
        flow = self.flow
        for qid, bits, fields in ((36526, 1, {CARRY: 84}), (36527, 84, {})):
            with self.subTest(qid=qid):
                self.resume_legacy(bits, qid=qid, no_history=True, **fields)
                before_travel = copy.deepcopy(flow.store.state.travel)
                store = flow.store
                live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                packets = flow.session.calendar.force_quick.story.poll()
                expected = [(1, (qid, i, count, None)) for i, (target, count) in enumerate(zip(
                    main.SCHOOL_TARGETS[qid], main.school_counts(qid, bits), strict=True)) if target['kind'] in main.KILL_TARGETS]
                self.assertEqual(packets, [q.build_events(expected)] if expected else [])
                self.assertIs(store.state, live)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), raw)
                self.assertEqual(self.unchanged(flow.session.calendar.force_quick.story.poll), [])
                cursor = CHILDREN.index(qid)
                while cursor < 2:
                    self.unchanged(lambda: flow.submit(36011, -1))
                    self.child_commit(CHILDREN[cursor])
                    if CHILDREN[cursor] == 36526:
                        token = flow.session.calendar.force_quick.story.transfer_token(
                            dict(flow.store.state.story_opening, quest=36526))
                        self.assertEqual(flow.store.state.travel['history'][token], 'complete')
                        before_travel = copy.deepcopy(flow.store.state.travel)
                    cursor += 1
                    self.assertEqual(flow.store.state.travel, before_travel)
                    self.assert_no_accept_replay(self.reload_session())
                    packets = flow.send(0xd47, struct.pack('>III', 10006, 0, 0))
                    self.assert_no_accept_replay(packets)
                    self.assertEqual(flow.store.state.travel, before_travel)
                self.assertIs(flow.store.state.story_opening[REPORT], True)
                self.pay_parent_once()

    def test_empty_parent_lock_wrong_entry_and_old_full_no_automatic_reward(self):
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36011)
        flow.store._commit(state)
        self.unchanged(lambda: flow.submit(36011, -1))
        self.snapshot(self.resume_legacy(169), 2)
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = self.unchanged(lambda: flow.send(q.COMMIT_REQ, struct.pack('>IBI', 36011, 0, 1)))
        self.assertIn(q.build_result(q.COMMIT_RSP, 36011, -1), packets)
        for child in CHILDREN:
            self.unchanged(lambda child=child: flow.submit(child, -1))
        self.pay_parent_once()

