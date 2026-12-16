"""36015原三子、93600态迁移与隔离Store/Session；不回放前序长链。"""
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
WORK = ROOT / 'tmp/story_wudu_36015_child_restore'
CARRY = 'wudu_36015_carry'
REPORT = 'wudu_36015_reported'
CHILDREN = (36514, 36515, 36516)
RADICES = (5, 9, 5, 2, 13, 16)
LIMITS = (4, 8, 4, 1, 12, 15)
SAMPLES = (0, 1, 223, 224, 225, 448, 449, 450, 674, 93148, 93374, 93598, 93599)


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


class Wudu36015SourceMigrationTests(unittest.TestCase):
    def test_exact_original_bytes_order_counts_finish_accept_and_parent_reward(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        source = evidence['source']
        with Path(source['table']).open('rb') as stream:
            for row in (source, *source['exact_ranges']):
                stream.seek(row['offset'])
                self.assertEqual(hashlib.sha256(stream.read(row['end_offset']-row['offset'])).hexdigest(), row['sha256'])
        raw = (WORK / 'source_36015.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        parent = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([(int(n.attrib['nID']), [int(i.attrib['v']) for i in n.findall('./vecRequestIndex/vecRequestIndex')])
                          for n in children], [(36514, [0, 1, 2]), (36515, [3]), (36516, [4, 5])])
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [36014])
        for key in ('acceptEvent', 'q_acceptEvent', 'finishEvent', 'q_finishEvent', 'commitEvent'):
            self.assertEqual(parent.attrib[key], '')
        self.assertEqual([n.attrib['finishEvent'] for n in children], [
            'AddSelfTalkTime("红料长老就在前面，快去找她。",3,3,"voice_WJwudurenwu-a-05")',
            'AddSelfTalkTime("先把前面的蜃月楼弟子驱赶出去，再去六圣居看看吧。",3,5,"voice_WJwudurenwu-a-06")', ''])
        self.assertTrue(all(n.attrib[k] == '' for n in children for k in ('acceptEvent', 'q_acceptEvent', 'q_finishEvent')))
        self.assertTrue(all(n.attrib[k] == '' for n in parent.findall('./request/request') for k in ('finishEvent', 'q_finishEvent')))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward', 'nExpReward', 'nExpMaxLevel', 'nPlaneID', 'transmissionID')], [90, 130, 30, 0, 0])
        self.assertEqual(main.STAGES[36015], CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[36015], [])
        self.assertEqual(main.SCHOOL_RADICES[36514], (5, 9, 5))
        self.assertEqual(main.SCHOOL_RADICES[36515], (2,))
        self.assertEqual(main.SCHOOL_RADICES[36516], (13, 16))
        self.assertEqual(main.TALKS[36515], {3: (10121034, 1192)})
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(path[path.index(36014):path.index(36016)+1], (36014, *CHILDREN, 36015, 36016))
        for child in CHILDREN:
            self.assertEqual(main.SCHOOL_MAPS[child], 10006)
            self.assertEqual(main.GROUPS[child], 901242)
            self.assertNotIn(child, main.REWARDS)
            self.assertNotIn(child, main.EVENT_END)
            self.assertNotIn(child, main.BY_QUEST)
            self.assertEqual(main.acceptance_presentations(child), [])
        self.assertEqual(main.acceptance_presentations(36015), [])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[36015], REPORT)
        self.assertEqual(main.REWARDS[36015], dict(silver=90, experience=130, exp_max_level=30,
            goods=[dict(career=None, kind='equip', id=6708002, count=1, bound=True)]))

    def test_scope_is_only_four_wudu_nodes_frozen_hashes_and_entire_rewards_unchanged(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        baseline = json.loads((WORK / 'baseline/static/story_school_openings.json').read_bytes())
        candidate = json.loads((WORK / 'candidate/static/story_school_openings.json').read_bytes())
        expected = copy.deepcopy(baseline)
        expected['5']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(candidate, expected)
        self.assertEqual(len(candidate['5']['stages']), len(baseline['5']['stages'])+3)
        groups = ((36514, (0, 1, 2)), (36515, (3,)), (36516, (4, 5)))
        for child, indices in groups:
            targets = [copy.deepcopy(baseline['5']['stages']['36015']['targets'][i]) for i in indices]
            for target in targets:
                target.pop('after', None)  # 仅原跨子依赖；组内不存在after。
            self.assertEqual(main.SCHOOL_TARGETS[child], targets)
        for relative, row in evidence['baseline'].items():
            self.assertEqual(hashlib.sha256((WORK / 'baseline' / relative).read_bytes()).hexdigest(), row['baseline_sha256'])
        rewards = json.loads((WORK / 'baseline/static/story_quest_rewards.json').read_bytes())
        self.assertEqual(main.REWARDS, {int(k): v for k, v in rewards.items()})

    def test_exhaustive_93600_old_states_keep_every_digit_validate_rows_and_idempotence(self):
        counts, digest, samples = Counter(), hashlib.sha256(), []
        old_template = progress(36015)
        for bits in range(93600):
            old = dict(old_template, bits=bits)
            original = copy.deepcopy(old)
            digits = decode(bits)
            expected_child = (36514 if digits[:3] != LIMITS[:3] else 36515 if not digits[3]
                              else 36516 if digits[4:] != LIMITS[4:] else 36015)
            row = main.restore_saved_story(old)
            self.assertEqual(row['quest'], expected_child, bits)
            self.assertEqual(old, original)
            self.assertEqual(row['receipt'], old['receipt'])
            self.assertEqual(row['since'], old['since'])
            self.assertEqual(main.restore_saved_story(row), row)
            main.validate(row)
            carry = row.get(CARRY, 0)
            if expected_child == 36514:
                rebuilt = (*main.school_counts(36514, row['bits']), carry % 2, *decode(carry // 2, (13, 16)))
                prefix = 0
            elif expected_child == 36515:
                rebuilt = (4, 8, 4, row['bits'], *decode(carry, (13, 16)))
                prefix = 1
            elif expected_child == 36516:
                rebuilt = (4, 8, 4, 1, *main.school_counts(36516, row['bits']))
                prefix = 2
                self.assertNotIn(CARRY, row)
            else:
                rebuilt, prefix = LIMITS, 3
                self.assertEqual(row['bits'], 0)
                self.assertIs(row[REPORT], True)
                self.assertNotIn(CARRY, row)
            self.assertEqual(tuple(rebuilt), digits, bits)
            held, done = main.rows(row, 18, row['since'])
            by_id = {r.quest_id: r for r in held}
            parent_counts = tuple(int(i < prefix) for i in range(3)) + (0,)*5
            self.assertEqual(by_id[36015].group_id, 1242)
            self.assertEqual(by_id[36015].counters, parent_counts)
            self.assertEqual(done & set(CHILDREN), set(CHILDREN[:prefix]))
            self.assertEqual(set(by_id), {36015} if prefix == 3 else {36015, expected_child})
            if prefix < 3:
                local = tuple(main.school_counts(expected_child, row['bits']))
                self.assertEqual(by_id[expected_child].counters, local + (0,)*(8-len(local)))
            counts[str(expected_child)] += 1
            digest.update(json.dumps([bits, row['quest'], row['bits'], carry, parent_counts], separators=(',', ':')).encode('ascii'))
            if bits in SAMPLES:
                samples.append(dict(old_bits=bits, old_counts=digits, restored=row,
                                    held=[dict(quest=r.quest_id, group=r.group_id, counters=r.counters) for r in held],
                                    done_children=sorted(done & set(CHILDREN))))
        self.assertEqual(counts, {'36514': 93184, '36515': 208, '36516': 207, '36015': 1})
        (WORK / 'migration_matrix_summary.json').write_text(json.dumps(dict(
            legal_states=93600, old_radices=RADICES, limits=LIMITS, destination_counts=counts,
            all_digits_preserved=True, input_immutable=True, validate_rows_and_idempotence=True,
            canonical_matrix_sha256=digest.hexdigest(), samples=samples), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_all_local_states_and_carry_report_ownership_bounds_and_invalid_legacy(self):
        for qid, radices in ((36514, (5, 9, 5)), (36515, (2,)), (36516, (13, 16))):
            from math import prod
            for bits in range(prod(radices)):
                row = progress(qid, bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row), row)
                held, _ = main.rows(row, 18, row['since'])
                local = decode(bits, radices)
                self.assertEqual(next(r.counters for r in held if r.quest_id == qid), local+(0,)*(8-len(local)))
        for qid, upper in ((36514, 416), (36515, 208)):
            for value in range(1, upper):
                main.validate(progress(qid, **{CARRY: value}))
        for qid in (36014, *CHILDREN, 36015, 36016):
            for value in (True, False, 0, -1, 1.0, '1', None, 208, 416):
                row = progress(qid, **{CARRY: value})
                if type(value) is int and qid == 36514 and value == 208:
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):
                        main.validate(row)
            for value in (True, False, 1, 0, None, 'true'):
                row = progress(qid, **{REPORT: value})
                if qid == 36015 and value is True:
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):
                        main.validate(row)
        for bits in (-1, 93600, True, False, '1', None, 1.0):
            row = progress(36015, bits)
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(main.restore_saved_story(row))
        for bits in SAMPLES:
            row = progress(36015, bits, **{CARRY: 1})
            self.assertEqual(main.restore_saved_story(row), row)
            with self.assertRaises(ValueError):
                main.validate(row)

    def test_kill_groups_and_original_indices_use_only_current_child_local_digits(self):
        templates = ({20121020, 20121019, 20121018}, set(), {20121021, 20121022})
        for qid, allowed in zip(CHILDREN, templates, strict=True):
            row = progress(qid)
            active = main.active_story_groups(row, 10006)
            self.assertEqual({main.STORY_MOBS[10006][p][0] for p in active}, allowed)
            self.assertEqual(main.active_story_groups(row, 10005), set())
            for template in (20121020, 20121019, 20121018, 20121021, 20121022):
                point = next(p for p, value in main.STORY_MOBS[10006].items() if value[0] == template)
                draft = copy.deepcopy(row)
                main.credit_school_kill(draft, 10006, point, template)
                digits = list(main.school_counts(qid, draft['bits']))
                expected = [int(t['target'] == template and template in allowed) for t in main.SCHOOL_TARGETS[qid]]
                self.assertEqual(digits, expected)
                main.credit_school_kill(row, 10005, point, template)
                self.assertEqual(row['bits'], 0)
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[36516]], [4, 5])
        self.assertEqual(main.school_counts(36516, 13), [0, 1])
        self.assertTrue(all(main.objective_ready(child, 0, t) for child in CHILDREN for t in main.SCHOOL_TARGETS[child]))

    def test_later_task_does_not_rewind_or_backpay(self):
        row = progress(36016)
        main.validate(row)
        self.assertEqual(main.restore_saved_story(row), row)
        held, done = main.rows(row, 18, row['since'])
        self.assertTrue({*CHILDREN, 36015} <= done)
        self.assertTrue({*CHILDREN, 36015}.isdisjoint(r.quest_id for r in held))


class Wudu36015StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'purchase.json'
        self.actor, self.policies, self.store_type = 0x10000034fa031, {100: ItemPolicy('normal', 10)}, PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100, 1, 3, 0)])
        state = copy.deepcopy(store.state)
        state.story_opening = progress(36514)
        state.travel['location'] = dict(main.SCHOOLS[5]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        store = self.open_store()
        store._commit(copy.deepcopy(store.state))
        self.template, self.assets = json.loads(self.path.read_bytes()), copy.deepcopy(store.state)

    def open_store(self, **kwargs):
        return self.store_type(self.path, self.actor, self.policies,
            initial_wallets={'coin': 123, 'bound_silver': 25}, wall_clock=lambda: 1700000000., mono_clock=lambda: 100., **kwargs)

    def legacy_file(self, bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(36015, bits)
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        return self.path.read_bytes()

    def test_boundary_and_out_of_order_decode_persist_reload_keeps_all_other_fields(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(36015, bits))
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
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36015 migration failed')) as failed:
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
        for bits in (-1, 93600, True, False, '1', None, 1.0):
            old = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):
                self.open_store()
            self.assertEqual(self.path.read_bytes(), old)


class Wudu36015SessionTests(unittest.TestCase):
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
        self.assert_empty_accept(packets)
        return packets

    def resume_legacy(self, bits, qid=36015, *, no_history=False, **fields):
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
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36015 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], self.flow.store.path)
        return packets

    def talk(self, qid=36515, index=3, instance=1192):
        flow, world = self.flow, self.flow.session.npcs
        point = world.points[str(instance)]
        z = {1192: 8713, 1195: 8167}[instance]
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
        self.assertEqual(rows[36015], (1242, tuple(int(i < prefix) for i in range(3))+(0,)*5))
        self.assertEqual(set(rows) & set(CHILDREN), set() if child is None else {child})
        if child:
            self.assertEqual(rows[child], (901242, (*local, *((0,)*(8-len(local))))))
        for qid in CHILDREN[:prefix]:
            self.assertTrue(packet[offset + qid//8] & (1 << (qid%8)))

    def assert_empty_accept(self, packets):
        for qid in (*CHILDREN, 36015):
            self.assertNotIn(q.build_result(q.ACCEPT_RSP, qid, 0), packets)

    def child_commit(self, qid):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.fail_save(lambda: flow.submit(qid, -1))
        packets = flow.submit(qid)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, qid, 0)), 1)
        self.assert_empty_accept(packets)
        for attr in ('items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(before, attr))
        self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])
        self.unchanged(lambda: flow.submit(qid, -1))
        return packets

    def pay_parent_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected, flow.role, 130)
        self.fail_save(lambda: flow.submit(36015, -1))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = flow.submit(36015)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, 36015, 0)), 1)
        self.assert_empty_accept(packets)
        state = flow.store.state
        self.assertEqual(state.story_opening['quest'], 36016)
        self.assertNotIn(REPORT, state.story_opening)
        self.assertNotIn(CARRY, state.story_opening)
        self.assertEqual(state.wallets['bound_silver'], before.wallets.get('bound_silver', 0)+90)
        self.assertEqual(state.actor_experience, expected.actor_experience)
        self.assertEqual(sum(i.template_id == 6708002 and bool(i.flags & 1) for i in state.items),
                         sum(i.template_id == 6708002 and bool(i.flags & 1) for i in before.items)+1)
        self.assertEqual([i for i in state.items if i.template_id != 6708002], [i for i in before.items if i.template_id != 6708002])
        for attr in ('equipped', 'travel'):
            self.assertEqual(getattr(state, attr), getattr(before, attr))
        self.assertEqual(len(main.reward_tokens(state.story_opening)), len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda: flow.submit(36015, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        for attr in ('story_opening', 'items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(saved, attr))
        for qid in (*CHILDREN, 36015):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_predecessor_real_43_kills_talk_order_commit_finish_path_and_reward_once(self):
        flow = self.flow
        self.resume_legacy(3, qid=36014)  # 合法完成的前父检查点；不伪称回放36014。
        for qid in (*CHILDREN, 36015):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        packets = flow.submit(36014)
        self.assert_empty_accept(packets)
        self.snapshot(packets, 0, 36514, (0, 0, 0))
        for qid in (*CHILDREN, 36015):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
            packets = self.unchanged(lambda qid=qid: flow.send(q.ACCEPT_REQ, struct.pack('>IBI', qid, 0, 0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP, qid, -1), packets)
        self.unchanged(self.talk)
        for target in main.SCHOOL_TARGETS[36514]:
            flow.defeat_school_group(36514, target)
        self.assertEqual(main.school_counts(36514, flow.store.state.story_opening['bits']), [4, 8, 4])
        self.unchanged(lambda: flow.submit(36015, -1))
        packets = self.child_commit(36514)
        self.snapshot(packets, 1, 36515, (0,))
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening, 10006), set())
        self.unchanged(lambda: self.talk(index=0))
        self.unchanged(lambda: self.talk(instance=1195))
        self.unchanged(lambda: self.talk(qid=36015))
        self.fail_save(self.talk)
        packets = self.talk()
        self.assertIn(q.build_events([(1, (36515, 0, 1, None))]), packets)
        self.snapshot(packets, 1, 36515, (1,))
        self.unchanged(self.talk)
        self.snapshot(self.reload_session(), 1, 36515, (1,))
        self.snapshot(self.child_commit(36515), 2, 36516, (0, 0))
        self.unchanged(lambda: flow.submit(36015, -1))
        for target in main.SCHOOL_TARGETS[36516]:
            flow.defeat_school_group(36516, target)
        self.assertEqual(main.school_counts(36516, flow.store.state.story_opening['bits']), [12, 15])
        self.snapshot(self.child_commit(36516), 3)
        self.snapshot(self.reload_session(), 3)
        self.pay_parent_once()
        (WORK / 'session_combat_summary.json').write_text(json.dumps(dict(
            original_target_counts=[[4, 8, 4], [12, 15]], required_kill_credit_total=43,
            actual_session_world_combat=True, original_basic_attack=True, original_stats_counts_and_hp=True,
            temporary_level_checkpoint=18, no_prior_chain_replay=True,
            finish='每子成功COMMIT_RSP一次；重复失败；不添加服务端finish脚本播放'), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_partial_first_old_carry_actual_remaining_kills_failure_reload_and_consumption(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(93148), 0, 36514, (3, 8, 4))
        self.assertEqual(flow.store.state.story_opening[CARRY], 413)
        self.unchanged(lambda: flow.submit(36514, -1))
        # 对真实world击杀计数持久化选择性失败；不更改血量、伤害或死亡门槛。
        import native_purchase_store
        original_replace = native_purchase_store._replace_purchase_bytes
        captured, observed = {}, []
        import random
        from static.world_mobs.test_world_mob_runtime import Terrain, Clock
        mobs = flow.session.world_mobs
        mobs.terrain, mobs.clock, mobs.rng = Terrain(), Clock(), random.Random(0)
        mobs.test_events = []

        def observe(event, **details):
            mobs.test_events.append((event, details))
            if event == 'career_description_phase_exception' and details['error'] == '36015 actual kill credit save failed':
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
                raise OSError('36015 actual kill credit save failed')
            return original_replace(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=failed_credit):
            flow.defeat_school_group(36514, main.SCHOOL_TARGETS[36514][0])
        self.assertTrue(captured)
        self.assertEqual(len(observed), 1)
        (WORK / 'session_kill_failed_save_summary.json').write_text(json.dumps(dict(
            failed_write_count=1, captured_old_bits=captured['state'].story_opening['bits'],
            in_memory_and_disk_and_world_unchanged_at_failure=True, cold_read_at_failure=True,
            phase_exception=observed, normal_original_phase_retry_succeeded=True), ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        self.assertEqual(flow.store.state.story_opening['bits'], 224)
        self.assertEqual(flow.store.state.story_opening[CARRY], 413)
        self.reload_session()
        self.snapshot(self.child_commit(36514), 1, 36515, (1,))
        self.assertEqual(flow.store.state.story_opening[CARRY], 206)
        self.unchanged(self.talk)
        self.reload_session()
        self.snapshot(self.child_commit(36515), 2, 36516, (11, 15))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        flow.defeat_school_group(36516, main.SCHOOL_TARGETS[36516][0])
        self.snapshot(self.child_commit(36516), 3)
        self.pay_parent_once()

    def test_old_first_done_talk_missing_and_later_full_carry_does_not_skip_talk(self):
        flow = self.flow
        self.snapshot(self.resume_legacy(93374), 1, 36515, (0,))
        self.assertEqual(flow.store.state.story_opening[CARRY], 207)
        for qid in (36514, 36515, 36516, 36015):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))
        self.fail_save(self.talk)
        self.talk()
        self.reload_session()
        self.snapshot(self.child_commit(36515), 2, 36516, (12, 15))
        self.assertNotIn(CARRY, flow.store.state.story_opening)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening, 10006), set())
        self.snapshot(self.child_commit(36516), 3)
        self.pay_parent_once()

    def test_cold_completed_children_without_history_need_explicit_single_commits(self):
        flow = self.flow
        cases = ((36514, 224, {CARRY: 415}), (36515, 1, {CARRY: 207}), (36516, 207, {}))
        for qid, bits, fields in cases:
            with self.subTest(qid=qid):
                self.resume_legacy(bits, qid, no_history=True, **fields)
                before_travel = copy.deepcopy(flow.store.state.travel)
                store = flow.store
                live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
                packets = flow.session.calendar.force_quick.story.poll()
                self.assertIs(store.state, live)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), raw)
                expected = [(1, (qid, i, count, None)) for i, (target, count) in enumerate(zip(
                    main.SCHOOL_TARGETS[qid], main.school_counts(qid, bits), strict=True)) if target['kind'] in main.KILL_TARGETS]
                self.assertEqual(packets, [q.build_events(expected)] if expected else [])
                self.assert_empty_accept(packets)
                self.assertEqual(self.unchanged(flow.session.calendar.force_quick.story.poll), [])
                cursor = CHILDREN.index(qid)
                while cursor < 3:
                    child = CHILDREN[cursor]
                    self.unchanged(lambda: flow.submit(36015, -1))
                    packets = self.child_commit(child)
                    cursor += 1
                    self.assertEqual(flow.store.state.travel, before_travel)
                    self.assert_empty_accept(self.reload_session())
                self.assertIs(flow.store.state.story_opening[REPORT], True)
                self.assertNotIn(CARRY, flow.store.state.story_opening)
                self.pay_parent_once()

    def test_empty_parent_lock_wrong_entry_and_all_old_done_do_not_autopay(self):
        flow = self.flow
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(36015)
        flow.store._commit(state)
        self.unchanged(lambda: flow.submit(36015, -1))
        self.snapshot(self.resume_legacy(93599), 3)
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = self.unchanged(lambda: flow.send(q.COMMIT_REQ, struct.pack('>IBI', 36015, 0, 1)))
        self.assertIn(q.build_result(q.COMMIT_RSP, 36015, -1), packets)
        for child in CHILDREN:
            self.unchanged(lambda child=child: flow.submit(child, -1))
        self.pay_parent_once()


class Wudu36015MergedPredecessorTests(unittest.TestCase):
    def test_merged_36014_real_talk_and_parent_commit_enters_locked_36514(self):
        self.assertEqual(main.STAGES[36014], (36512, 36513))
        check = Wudu36015SessionTests()
        check.setUp()
        self.addCleanup(check.doCleanups)
        flow = check.flow
        # 已入原区域并待交首子的临时冷档；实际执行首子提交、柳凤兰交谈与父奖励。
        check.resume_legacy(1, 36512, no_history=True)
        check.child_commit(36512)
        self.assertEqual(flow.store.state.story_opening['quest'], 36513)
        check.unchanged(lambda: flow.submit(36014, -1))
        check.unchanged(lambda: flow.submit(36015, -1))
        world = flow.session.npcs
        point = world.points['1195']
        world.position = point['x'], point['y'], round(8167/2), point['layer']
        world.height_details['1195'] = dict(wire_z=round(8167/2), physical_z=8167, z_factor=2)
        world.visible.add(point['actor'])
        flow.send(0xcdc, struct.pack('>Q', point['actor']))
        packets = flow.send(q.NPC_TALK_REQ, struct.pack('>IQi', 36513, point['actor'], 1))
        self.assertIn(q.build_events([(1, (36513, 0, 1, None))]), packets)
        check.child_commit(36513)
        self.assertIs(flow.store.state.story_opening['wudu_36014_reported'], True)
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected, flow.role, 70)
        check.fail_save(lambda: flow.submit(36014, -1))
        packets = flow.submit(36014)
        check.assert_empty_accept(packets)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP, 36014, 0), packets)
        self.assertEqual(flow.store.state.wallets['bound_silver'], before.wallets.get('bound_silver', 0)+50)
        self.assertEqual(flow.store.state.actor_experience, expected.actor_experience)
        self.assertEqual(flow.store.state.items, before.items)
        self.assertEqual(flow.store.state.travel, before.travel)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)), len(main.reward_tokens(before.story_opening))+1)
        row = flow.store.state.story_opening
        self.assertEqual((row['quest'], row['bits']), (36514, 0))
        self.assertNotIn(REPORT, row)
        self.assertNotIn(CARRY, row)
        self.assertNotIn('wudu_36014_reported', row)
        check.snapshot(packets, 0, 36514, (0, 0, 0))
        for qid in (*CHILDREN, 36015, 36014):
            check.unchanged(lambda qid=qid: flow.submit(qid, -1))
        check.snapshot(check.reload_session(), 0, 36514, (0, 0, 0))
        # 当前已恢复前父的四种旧bits都先迁成36014子/父状态，再服从各自的交付锁。
        for bits, expected_qid in ((0, 36512), (1, 36513), (2, 36512), (3, 36014)):
            normalized = main.restore_saved_story(progress(36014, bits))
            main.validate(normalized)
            self.assertEqual(normalized['quest'], expected_qid)
        (WORK / 'parent_integration_summary.json').write_text(json.dumps(dict(
            predecessor=[36512, 36513, 36014], following=[36514, 36515, 36516, 36015, 36016],
            actual_36512_submit_and_36513_talk_and_submit=True, parent_36014_failed_save_then_retry=True,
            correct_parent_reward_only=True, no_36015_reward_on_entry=True,
            empty_accept_no_transfer_and_36514_cold_lock=True, original_36014_four_bits_validate=True,
            boundary='首子区域事实为明确临时检查点；未重跑36014原区域或前序长链'), ensure_ascii=False, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    unittest.main()
