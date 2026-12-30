"""36020原两子、450态迁移与隔离Store/Session；不回放前序长链。"""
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
WORK = ROOT / 'tmp/story_wudu_36020_child_restore'
CARRY = 'wudu_36020_carry'
REPORT = 'wudu_36020_reported'
CHILDREN = (36520, 36521)
RADICES = (5, 9, 5, 2)
LIMITS = (4, 8, 4, 1)
SAMPLES = (0, 1, 4, 5, 44, 45, 222, 223, 224, 225, 226, 269, 270, 447, 448, 449)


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


class Wudu36020SourceMigrationTests(unittest.TestCase):
    def test_original_bytes_area_first_kills_second_empty_accept_finish_and_bound_reward(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        src = evidence['source']
        with Path(src['table']).open('rb') as stream:
            for row in (src, *src['exact_ranges']):
                stream.seek(row['offset'])
                self.assertEqual(hashlib.sha256(stream.read(row['end_offset']-row['offset'])).hexdigest(), row['sha256'])
        raw = (WORK / 'source_36020.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), src['sha256'])
        parent = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([(int(n.attrib['nID']), [int(i.attrib['v']) for i in n.findall('./vecRequestIndex/vecRequestIndex')])
            for n in children], [(36520, [3]), (36521, [0, 1, 2])])
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [36019])
        self.assertTrue(all(parent.attrib[k] == '' for k in ('acceptEvent', 'q_acceptEvent', 'finishEvent', 'q_finishEvent', 'commitEvent')))
        self.assertTrue(all(n.attrib[k] == '' for n in children for k in ('acceptEvent', 'q_acceptEvent', 'q_finishEvent')))
        self.assertEqual([n.attrib['finishEvent'] for n in children], [
            'AddSelfTalkTime("没想到蜃月楼弟子竟深入至此……九黎长老有危险，快去救援。",3,6,"voice_WJwudurenwu-a-09")', ''])
        self.assertTrue(all(n.attrib[k] == '' for n in parent.findall('./request/request') for k in ('finishEvent', 'q_finishEvent')))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward', 'nExpReward', 'nExpMaxLevel', 'nPlaneID', 'transmissionID')], [95, 140, 30, 0, 0])
        self.assertEqual([n.attrib for n in parent.findall('./regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])], [dict(
            dwItemReward='6015023', dwItemRewardName='None', enumItemType='QUEST_REWARD_ITEM_EQUIP', nItemRewardCount='1', nCareer='ANY_MARTIALART', bBinding='true')])
        self.assertEqual(main.STAGES[36020], CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[36020], [])
        self.assertEqual([main.SCHOOL_RADICES[c] for c in CHILDREN], [(2,), (5, 9, 5)])
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[36520]], [3])
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[36521]], [0, 1, 2])
        path = main.SCHOOL_PATHS[5]
        self.assertEqual(path[path.index(36019):path.index(36021)+1], (36019, *CHILDREN, 36020, 36021))
        for child in CHILDREN:
            self.assertEqual((main.SCHOOL_MAPS[child], main.GROUPS[child]), (10006, 901243))
            self.assertNotIn(child, main.REWARDS)
            self.assertNotIn(child, main.BY_QUEST)
            self.assertNotIn(child, main.EVENT_END)
            self.assertEqual(main.acceptance_presentations(child), [])
        self.assertEqual(main.acceptance_presentations(36020), [])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[36020], REPORT)
        self.assertEqual(main.REWARDS[36020], dict(silver=95, experience=140, exp_max_level=30,
            goods=[dict(career=None, kind='equip', id=6015023, count=1, bound=True)]))
        area = evidence['area_source']
        area_file = Path(area['source_file']).read_bytes()
        self.assertEqual(hashlib.sha256(area_file).hexdigest(), area['provenance']['sha256'])
        chunk = area_file[area['offset']:area['end_offset']]
        self.assertEqual(chunk, (WORK / 'source_area_80052.bin').read_bytes())
        self.assertEqual(hashlib.sha256(chunk).hexdigest(), area['sha256'])
        self.assertEqual(ET.fromstring(chunk).attrib, area['row']['raw'])
        self.assertEqual(main.SCHOOL_TARGETS[36520][0], dict(index=3, kind='QRT_ENTER_AREA', target=10006,
            second=80052, layer=0, region=dict(shape='AREA_SHAPE_CIRCLE', x=278574, y=24193, radius=1000)))

    def test_only_three_nodes_change_frozen_parent_changes_and_reward_table_stay_intact(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        baseline = json.loads((WORK / 'baseline/static/story_school_openings.json').read_bytes())
        candidate = json.loads((WORK / 'candidate/static/story_school_openings.json').read_bytes())
        expected = copy.deepcopy(baseline)
        expected['5']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(candidate, expected)
        for child, indices in ((36520, [3]), (36521, [0, 1, 2])):
            targets = [copy.deepcopy(baseline['5']['stages']['36020']['targets'][i]) for i in indices]
            for target in targets:
                target.pop('after', None)
            self.assertEqual(main.SCHOOL_TARGETS[child], targets)
        for career, qid, children in (('5', '36011', [36526,36527]), ('3','28815',[28874,28875]), ('4','27075',[27076,27077,27078])):
            self.assertEqual(candidate[career]['stages'][qid], baseline[career]['stages'][qid])
            self.assertEqual(candidate[career]['stages'][qid]['children'], children)
        for relative, record in evidence['baseline'].items():
            self.assertEqual(hashlib.sha256((WORK / 'baseline' / relative).read_bytes()).hexdigest(), record['baseline_sha256'])
            if relative != 'static/story_quest_rewards.json':
                proposed = (WORK / 'candidate' / relative).read_bytes()
                self.assertEqual(proposed.count(b'\n'), proposed.count(b'\r\n'))
        rewards = json.loads((WORK / 'baseline/static/story_quest_rewards.json').read_bytes())
        self.assertEqual(main.REWARDS, {int(k): v for k, v in rewards.items()})

    def test_all_450_old_states_preserve_reordered_digits_receipts_since_rows_idempotence(self):
        destinations, samples = Counter(), []
        for bits in range(450):
            old = progress(36020, bits)
            before = copy.deepcopy(old)
            digits = decode(bits)
            child = 36520 if not digits[3] else 36521 if digits[:3] != (4,8,4) else 36020
            row = main.restore_saved_story(old)
            self.assertEqual(row['quest'], child)
            self.assertEqual(old, before)
            self.assertEqual(row['since'], old['since'])
            self.assertEqual(row['receipt'], old['receipt'])
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row), row)
            if child == 36520:
                rebuilt, prefix = (*decode(row.get(CARRY,0), (5,9,5)), row['bits']), 0
            elif child == 36521:
                rebuilt, prefix = (*main.school_counts(child, row['bits']),1), 1
                self.assertNotIn(CARRY, row)
            else:
                rebuilt, prefix = LIMITS, 2
                self.assertIs(row[REPORT], True)
                self.assertEqual(row['bits'], 0)
                self.assertNotIn(CARRY, row)
            self.assertEqual(tuple(rebuilt), digits)
            held, done = main.rows(row, 18, row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(by_id[36020].group_id, 1243)
            self.assertEqual(by_id[36020].counters, tuple(int(i<prefix) for i in range(2))+(0,)*6)
            self.assertEqual(done & set(CHILDREN), set(CHILDREN[:prefix]))
            self.assertEqual(set(by_id), {36020} if prefix==2 else {36020,child})
            if prefix<2:
                counts = tuple(main.school_counts(child,row['bits']))
                self.assertEqual(by_id[child].counters, counts+(0,)*(8-len(counts)))
            destinations[str(child)] += 1
            if bits in SAMPLES:
                samples.append(dict(old_bits=bits, old_counts=digits, restored=row))
        self.assertEqual(destinations, {'36520':225, '36521':224, '36020':1})
        (WORK / 'migration_matrix_summary.json').write_text(json.dumps(dict(legal_states=450,
            original_radices=RADICES, original_limits=LIMITS, destinations=destinations,
            all_digits_preserved=True, rows_and_idempotence=True, samples=samples), ensure_ascii=False, indent=2)+'\n', encoding='utf8')

    def test_local_counters_carry_bounds_report_owner_and_invalid_legacy_rows(self):
        for qid,radix in ((36520,2),(36521,225)):
            for bits in range(radix):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
        for carry in range(1,225):
            main.validate(progress(36520,**{CARRY:carry}))
        for qid in (36019,*CHILDREN,36020,36021):
            for field, values in ((CARRY,(0,-1,True,False,'1',1.0,None,225)),(REPORT,(True,False,1,0,None))):
                for value in values:
                    row=progress(qid,**{field:value})
                    if qid==36020 and field==REPORT and value is True:
                        main.validate(row)
                    else:
                        with self.assertRaises(ValueError):
                            main.validate(row)
        for bits in (-1,450,True,False,'1',None,1.0):
            row=progress(36020,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):
                main.validate(main.restore_saved_story(row))
        for bits in SAMPLES:
            row=progress(36020,bits,**{CARRY:1})
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):
                main.validate(row)

    def test_only_kill_child_credits_original_local_indices_and_successor_does_not_rewind(self):
        for qid in CHILDREN:
            row=progress(qid)
            active=main.active_story_groups(row,10006)
            self.assertEqual({main.STORY_MOBS[10006][p][0] for p in active}, {20121027,20121026,20121025} if qid==36521 else set())
            for template in (20121027,20121026,20121025):
                point=next(p for p,v in main.STORY_MOBS[10006].items() if v[0]==template)
                draft=copy.deepcopy(row)
                main.credit_school_kill(draft,10006,point,template)
                self.assertEqual(main.school_counts(qid,draft['bits']), [int(t['kind'] in main.KILL_TARGETS and t['target']==template) for t in main.SCHOOL_TARGETS[qid]])
                main.credit_school_kill(row,10005,point,template)
                self.assertEqual(row['bits'],0)
        row=progress(36021)
        self.assertEqual(main.restore_saved_story(row),row)
        main.validate(row)
        held,done=main.rows(row,18,row['since'])
        self.assertTrue({*CHILDREN,36020}<=done)
        self.assertTrue({*CHILDREN,36020}.isdisjoint(r.quest_id for r in held))


class Wudu36020StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'purchase.json'
        self.actor, self.policies, self.store_type = 0x10000034fa031, {100: ItemPolicy('normal', 10)}, PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100, 1, 3, 0)])
        state = copy.deepcopy(store.state)
        state.story_opening = progress(36520)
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
        doc['story_opening'] = progress(36020, bits)
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf8')
        return self.path.read_bytes()

    def test_boundary_and_out_of_order_decode_persist_reload_keeps_all_other_fields(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(36020, bits))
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
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36020 migration failed')) as failed:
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
        for bits in (-1, 450, True, False, '1', None, 1.0):
            old = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):
                self.open_store()
            self.assertEqual(self.path.read_bytes(), old)


class Wudu36020SessionTests(unittest.TestCase):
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

    def resume_legacy(self, bits, qid=36020, *, no_history=False, **fields):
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
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('36020 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
            self.assertEqual(failed.call_args.args[0], self.flow.store.path)
        return packets

    def poll_area(self, x=278574, y=24193, layer=0):
        with self.flow.area_sample(x,y,17412,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def fail_area_save(self):
        store=self.flow.store
        live,before,raw=store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('36020 area save failed')) as failed:
            with self.assertRaises(OSError):
                self.poll_area()
            failed.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)

    def snapshot(self, packets, prefix, child=None, local=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8], 'big') == q.SNAPSHOT)
        count = struct.unpack_from('>i', packet, 24)[0]
        offset, rows = 28, {}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i', packet, offset)
            rows[header[0]] = (header[1], header[6:])
            offset += 75
        self.assertEqual(rows[36020], (1243, tuple(int(i < prefix) for i in range(2))+(0,)*6))
        self.assertEqual(set(rows) & set(CHILDREN), set() if child is None else {child})
        if child:
            self.assertEqual(rows[child], (901243, (*local, *((0,)*(8-len(local))))))
        for qid in CHILDREN[:prefix]:
            self.assertTrue(packet[offset + qid//8] & (1 << (qid%8)))

    def assert_empty_accept(self, packets):
        for qid in (*CHILDREN, 36020):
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
        actor_experience_state.credit(expected, flow.role, 140)
        self.fail_save(lambda: flow.submit(36020, -1))
        self.assertIs(flow.store.state.story_opening[REPORT], True)
        packets = flow.submit(36020)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP, 36020, 0)), 1)
        self.assert_empty_accept(packets)
        state = flow.store.state
        self.assertEqual(state.story_opening['quest'], 36021)
        self.assertNotIn(REPORT, state.story_opening)
        self.assertNotIn(CARRY, state.story_opening)
        self.assertEqual(state.wallets['bound_silver'], before.wallets.get('bound_silver', 0)+95)
        self.assertEqual(state.actor_experience, expected.actor_experience)
        self.assertEqual(sum(i.template_id==6015023 and bool(i.flags&1) for i in state.items),
                         sum(i.template_id==6015023 and bool(i.flags&1) for i in before.items)+1)
        self.assertEqual([i for i in state.items if i.template_id!=6015023], [i for i in before.items if i.template_id!=6015023])
        for attr in ('equipped', 'travel'):
            self.assertEqual(getattr(state, attr), getattr(before, attr))
        self.assertEqual(len(main.reward_tokens(state.story_opening)), len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda: flow.submit(36020, -1))
        saved = copy.deepcopy(flow.store.state)
        self.reload_session()
        for attr in ('story_opening', 'items', 'equipped', 'wallets', 'actor_experience', 'travel'):
            self.assertEqual(getattr(flow.store.state, attr), getattr(saved, attr))
        for qid in (*CHILDREN, 36020):
            self.unchanged(lambda qid=qid: flow.submit(qid, -1))

    def test_predecessor_entry_original_circle_actual_16_kills_finish_and_reward_once(self):
        flow=self.flow
        self.resume_legacy(207,qid=36019)  # 前父全部目标为明确检查点，不声称回放其战斗。
        for qid in (*CHILDREN,36020):
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        packets=flow.submit(36019)
        self.snapshot(packets,0,36520,(0,))
        for qid in (*CHILDREN,36020):
            packets=self.unchanged(lambda qid=qid:flow.send(q.ACCEPT_REQ,struct.pack('>IBI',qid,0,0)))
            self.assertIn(q.build_result(q.ACCEPT_RSP,qid,-1),packets)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10006),set())
        for x,y,layer in ((278574,24193,1),(279575,24193,0),(279574,24193,0),(278574,25193,0)):
            self.unchanged(lambda x=x,y=y,layer=layer:self.poll_area(x,y,layer))
        self.fail_area_save()
        packets=self.poll_area(279573,24193)
        self.assertIn(q.build_events([(1,(36520,0,1,None))]),packets)
        self.snapshot(self.reload_session(),0,36520,(1,))
        self.snapshot(self.child_commit(36520),1,36521,(0,0,0))
        self.unchanged(lambda:flow.submit(36020,-1))
        for target in main.SCHOOL_TARGETS[36521]:
            flow.defeat_school_group(36521,target)
        self.assertEqual(main.school_counts(36521,flow.store.state.story_opening['bits']),[4,8,4])
        self.snapshot(self.child_commit(36521),2)
        self.snapshot(self.reload_session(),2)
        self.pay_parent_once()
        (WORK/'session_combat_summary.json').write_text(json.dumps(dict(original_counts=[4,8,4],
            required_kill_credit_total=16, actual_world_runtime_and_basic_skill=True,
            temporary_level_checkpoint=18, checkpoint_36019_done=True, no_prior_fresh_chain=True,
            area_layer=0, original_radius_i32=1000, strict_boundary_tested=True,
            parent_bound_silver=95,parent_experience=140,bound_equipment=[6015023,1],
            finish='36520标准成功COMMIT_RSP一次；未加入额外服务端finish播放'),ensure_ascii=False,indent=2)+'\n',encoding='utf8')

    def test_old_area_missing_partial_kills_carry_failure_reload_and_real_remaining_kill(self):
        flow=self.flow
        self.snapshot(self.resume_legacy(223),0,36520,(0,))  # 原四计数(3,8,4,0)。
        self.assertEqual(flow.store.state.story_opening[CARRY],223)
        self.unchanged(lambda:flow.submit(36520,-1))
        self.fail_area_save()
        self.poll_area()
        self.snapshot(self.reload_session(),0,36520,(1,))
        self.assertEqual(flow.store.state.story_opening[CARRY],223)
        self.snapshot(self.child_commit(36520),1,36521,(3,8,4))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.snapshot(self.reload_session(),1,36521,(3,8,4))
        flow.defeat_school_group(36521,main.SCHOOL_TARGETS[36521][0])
        self.snapshot(self.child_commit(36521),2)
        self.pay_parent_once()

    def test_old_full_kills_cannot_skip_missing_area_or_autopay(self):
        flow=self.flow
        self.snapshot(self.resume_legacy(224),0,36520,(0,))
        self.assertEqual(flow.store.state.story_opening[CARRY],224)
        for qid in (*CHILDREN,36020):
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        self.unchanged(lambda:self.poll_area(layer=1))
        self.fail_area_save()
        self.poll_area()
        self.reload_session()
        self.snapshot(self.child_commit(36520),1,36521,(4,8,4))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10006),set())
        self.snapshot(self.child_commit(36521),2)
        self.pay_parent_once()

    def test_completed_children_no_history_need_single_explicit_commits(self):
        flow=self.flow
        for qid,bits,fields in ((36520,1,{CARRY:224}),(36521,224,{})):
            with self.subTest(qid=qid):
                self.resume_legacy(bits,qid,no_history=True,**fields)
                saved=copy.deepcopy(flow.store.state.story_opening)
                flow.session.calendar.force_quick.story.poll()
                self.assertEqual(flow.store.state.story_opening,saved)
                self.assertEqual(self.unchanged(flow.session.calendar.force_quick.story.poll),[])
                cursor=CHILDREN.index(qid)
                while cursor<2:
                    self.unchanged(lambda:flow.submit(36020,-1))
                    self.child_commit(CHILDREN[cursor])
                    cursor+=1
                    self.assert_empty_accept(self.reload_session())
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.pay_parent_once()

    def test_empty_parent_lock_old_all_done_wrong_entry_and_single_bound_equipment(self):
        flow=self.flow
        state=copy.deepcopy(flow.store.state)
        state.story_opening=progress(36020)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(36020,-1))
        self.snapshot(self.resume_legacy(449),2)
        packets=self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',36020,0,1)))
        self.assertIn(q.build_result(q.COMMIT_RSP,36020,-1),packets)
        for child in CHILDREN:
            self.unchanged(lambda child=child:flow.submit(child,-1))
        self.pay_parent_once()


if __name__=='__main__':
    unittest.main()
