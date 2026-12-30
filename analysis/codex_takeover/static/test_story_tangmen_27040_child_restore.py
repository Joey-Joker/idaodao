"""27040的两个原子桥段、旧位迁移与临时Store事务。无战斗回放。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import quest_protocol as q
import story_opening as main

ROOT = Path(main.__file__).resolve().parent
CARRY = 'tangni_legacy_done'
REPORT = 'tangmen_reported'


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Tangmen27040SourceMigrationTests(unittest.TestCase):
    def test_exact_original_bytes_and_only_two_child_targets(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        ranges = [entry for entry in source['source_evidence']['verified_exact_byte_ranges'] if entry['parent']==27040]
        self.assertEqual(len(ranges), 5)
        raw = {}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for entry in ranges:
                stream.seek(entry['offset'])
                value = stream.read(entry['end_offset']-entry['offset'])
                self.assertEqual(hashlib.sha256(value).hexdigest(), entry['sha256'])
                raw[entry['kind'],entry['identity']] = value.decode('utf8')
        self.assertIn('<vecRequestIndex v="1"/>', raw['child',27041])
        self.assertIn('<vecRequestIndex v="0"/>', raw['child',27042])
        self.assertIn('AddNpcTalkTime(10116100,', raw['child',27042])
        for child, index, npc, instance in ((27041,1,10116082,264),(27042,0,10116100,352)):
            with self.subTest(child=child):
                stage = main.SCHOOLS[4]['stages'][str(child)]
                self.assertEqual(stage, source['candidate_school_stages_patch'][str(child)])
                self.assertEqual(stage['targets'][0]['index'], index)
                self.assertNotIn('after', stage['targets'][0])
                self.assertIn(f'requestIndex="{index}"', raw['request',index])
                self.assertIn(f'dwGoalParam1="{npc}"', raw['request',index])
                self.assertIn(f',10005,{instance}]', raw['request',index])
                self.assertEqual(main.TALKS[child], {index:(npc,instance)})
        self.assertEqual(main.STAGES[27040], (27041,27042))
        self.assertEqual(main.SCHOOL_TARGETS[27040], [])
        restored = {27041,27042,27056,27057,27058,27059,27063,27061,27062,27066,27071,27072,27076,27077,27078,27086,27101,27102,27103,27127,27141,27142,27143,27144}
        self.assertTrue(restored.issubset(main.SCHOOL_PATHS[4]))
        remaining = set(map(int,source['candidate_school_stages_patch'])) - set(source['parent_order']) - restored
        self.assertEqual(len(remaining), 0)
        self.assertTrue(remaining.isdisjoint(main.SCHOOL_PATHS[4]))
        self.assertIn(27042, main.PRESENTATION_ON_ACCEPT)

    def test_four_legacy_bit_values_validate_without_mutating_and_are_idempotent(self):
        for old_bits, qid, fields in ((0,27041,{}),(1,27041,{CARRY:True}),
                                      (2,27042,{}),(3,27040,{REPORT:True})):
            with self.subTest(old_bits=old_bits):
                old = progress(27040,old_bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored, dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old, before)
                self.assertEqual(restored['since'], before['since'])
                self.assertEqual(restored['receipt'], before['receipt'])
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored), restored)
        for qid in (27041,27042):
            for bits in (0,1):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row), row)

    def test_invalid_old_bits_are_rejected_instead_of_normalized(self):
        for bits in (-1,4,5,True,False,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                old = progress(27040,bits)
                self.assertEqual(main.restore_saved_story(old), old)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(old))
        invalid = progress(27040,0)
        invalid['quest'] = 27040.0
        self.assertEqual(main.restore_saved_story(invalid), invalid)
        with self.assertRaises(ValueError):
            main.validate(main.restore_saved_story(invalid))

    def test_legacy_bool_and_parent_report_have_exact_owner_and_true_value(self):
        for qid in (27040,27041,27042,27055):
            for field in (CARRY,REPORT):
                for value in (True,False,1,0,'true',None):
                    with self.subTest(qid=qid,field=field,value=repr(value)):
                        row = progress(qid, **{field:value})
                        if (qid,field,value) in ((27041,CARRY,True),(27040,REPORT,True)) and value is True:
                            main.validate(row)
                        else:
                            with self.assertRaises(ValueError):
                                main.validate(row)
        malformed = progress(27040,1,**{CARRY:True})
        self.assertEqual(main.restore_saved_story(malformed), malformed)
        with self.assertRaises(ValueError):
            main.validate(main.restore_saved_story(malformed))

    def test_parent_already_passed_never_rewinds_or_adds_reward_receipts(self):
        for qid in (27056,27061,27101,27155):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row), row)
            held, done = main.rows(row,1,row['since'])
            self.assertTrue({27041,27042,27040} <= done)
            self.assertTrue({27041,27042,27040}.isdisjoint(r.quest_id for r in held))

    def test_child_snapshot_local_counter_route_order_and_parent_only_reward(self):
        for row, accepted, parent_counts in (
                (progress(27041),{27040,27041},(0,0)),
                (progress(27041,1),{27040,27041},(0,0)),
                (progress(27042),{27040,27042},(1,0)),
                (progress(27040,**{REPORT:True}),{27040},(1,1))):
            held, _ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id), accepted)
            self.assertEqual(by_id[27040].group_id, 901)
            self.assertEqual(by_id[27040].counters[:2], parent_counts)
            for child in accepted-{27040}:
                self.assertEqual(by_id[child].group_id, 900901)
                self.assertEqual(by_id[child].counters, (row['bits'],0,0,0,0,0,0,0))
        path = main.SCHOOL_PATHS[4]
        pos = path.index(27041)
        self.assertEqual(path[pos:pos+3], (27041,27042,27040))
        self.assertNotIn(27041, main.REWARDS)
        self.assertNotIn(27042, main.REWARDS)
        reward = main.REWARDS[27040]
        self.assertEqual((reward['silver'],reward['experience'],reward['exp_max_level']), (30,30,30))
        self.assertEqual([g['id'] for g in reward['goods'] if g['kind']=='equip'], [6403002])


class Tangmen27040StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy, PurchaseStore
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json'
        self.actor = 0x10000034fa031
        self.policies = {100:ItemPolicy('normal',10)}
        self.store_type = PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[4]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self, **kwargs):
        return self.store_type(self.path,self.actor,self.policies,
                               initial_wallets={'coin':123,'bound_silver':25},
                               wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self, bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27040,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_four_legacy_bits_full_store_cold_reload_and_persisted_idempotence(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(27040,bits))
                loaded = self.open_store()
                self.assertEqual(loaded.state, replace(self.assets,story_opening=expected))
                self.assertEqual(self.path.read_bytes(), old)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'], expected)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                saved = self.path.read_bytes()
                cold = self.open_store()
                self.assertEqual(cold.state, loaded.state)
                self.assertEqual(cold.state.story_opening['since'],1700000000)
                self.assertEqual(self.path.read_bytes(),saved)

    def test_migration_save_failure_is_atomic_and_retry_keeps_assets_and_travel(self):
        for bits in range(4):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                loaded = self.open_store()
                live = loaded.state
                before = copy.deepcopy(live)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27040 migration write failed')):
                    with self.assertRaises(OSError):
                        loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),old)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_illegal_legacy_bits_fail_store_decode_without_touching_file(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,4,True,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                raw = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27040SessionTests(unittest.TestCase):
    def setUp(self):
        # 组合fixture，避免导入TestCase类后被unittest重复收集。
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.flow.start(4)
        self.seed(27041)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))

    def seed(self,qid,bits=0,**fields):
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening = progress(qid,bits,**fields)
        self.flow.store._commit(state)

    def unchanged(self, action):
        store = self.flow.store
        live, before, raw = store.state, copy.deepcopy(store.state), store.path.read_bytes()
        packets = action()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def snapshot(self,packets,parent_counts,child=None,child_count=0,committed=()):
        snapshots = [p for p in packets if int.from_bytes(p[4:8],'big')==q.SNAPSHOT]
        self.assertTrue(snapshots)
        packet = snapshots[-1]
        count = struct.unpack_from('>i',packet,24)[0]
        offset, rows = 28, {}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            self.assertEqual(packet[offset+50],0)
            self.assertEqual(struct.unpack_from('>i',packet,offset+55)[0],0)
            rows[header[0]] = (header[1],header[6:])
            offset += 75
        self.assertEqual(rows[27040],(901,(*parent_counts,0,0,0,0,0,0)))
        children = set(rows) & {27041,27042}
        self.assertEqual(children,set() if child is None else {child})
        if child is not None:
            self.assertEqual(rows[child],(900901,(child_count,0,0,0,0,0,0,0)))
        for identity in committed:
            self.assertTrue(packet[offset+identity//8] & (1 << (identity%8)))

    def test_formal_child_ids_original_indices_snapshots_and_parent_reward_once_after_reload(self):
        flow = self.flow
        self.unchanged(lambda:flow.submit(27040,-1))
        self.unchanged(lambda:flow.submit(27042,-1))
        # 27041仍用原index1；本子数组位置0只用于快照/事件计数。
        self.unchanged(lambda:flow.talk(27041,0,264))
        # 另一子段的NPC当前不可交互；直接发送错NPC请求，勿让meet强行打开其面板。
        wrong_actor = flow.session.npcs.points['352']['actor']
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',27041,wrong_actor,1)))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('talk write failed')):
            packets = self.unchanged(lambda:flow.talk(27041,1,264))
        self.snapshot(packets,(0,0),27041)
        before = copy.deepcopy(flow.store.state)
        packets = flow.talk(27041,1,264)
        self.assertIn(q.build_events([(1,(27041,0,1,None))]),packets)
        self.snapshot(packets,(0,0),27041,1)
        self.unchanged(lambda:flow.talk(27041,1,264))
        packets = flow.submit(27041)
        self.assertIn(q.build_result(q.ACCEPT_RSP,27042,0),packets)
        self.snapshot(packets,(1,0),27042,committed=(27041,))
        self.unchanged(lambda:flow.submit(27040,-1))
        self.unchanged(lambda:flow.submit(27042,-1))
        packets = flow.talk(27042,0,352)
        self.assertIn(q.build_events([(1,(27042,0,1,None))]),packets)
        self.snapshot(packets,(1,0),27042,1,committed=(27041,))
        packets = flow.submit(27042)
        self.snapshot(packets,(1,1),committed=(27041,27042))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        count = sum(i.template_id==6403002 for i in flow.store.state.items)
        silver = flow.store.state.wallets.get('bound_silver',0)
        receipts = len(main.reward_tokens(flow.store.state.story_opening))
        flow.submit(27040)
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.assertEqual(sum(i.template_id==6403002 for i in flow.store.state.items),count+1)
        self.assertEqual(flow.store.state.wallets['bound_silver'],silver+30)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),receipts+1)
        self.unchanged(lambda:flow.submit(27040,-1))
        expected = copy.deepcopy(flow.store.state.story_opening)
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        target = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.send(0xd47,struct.pack('>III',target['map_id'],0,0))
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state.story_opening,expected)
        self.unchanged(lambda:flow.submit(27040,-1))
        self.assertEqual(sum(i.template_id==6403002 for i in flow.store.state.items),count+1)

    def test_legacy_tangni_bool_consumed_only_on_success_and_parent_reward_write_retry(self):
        flow = self.flow
        self.seed(27041,**{CARRY:True})
        flow.talk(27041,1,264)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('child commit write failed')):
            packets = self.unchanged(lambda:flow.submit(27041,-1))
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,27042,0),packets)
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        flow.submit(27041)
        self.assertEqual(flow.store.state.story_opening['quest'],27042)
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        # 唐倪事实由迁移保留，无需再次交谈；仍需提交27042才可交父。
        self.unchanged(lambda:flow.submit(27040,-1))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('last child write failed')):
            self.unchanged(lambda:flow.submit(27042,-1))
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        flow.submit(27042)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('parent reward write failed')):
            self.unchanged(lambda:flow.submit(27040,-1))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        before = copy.deepcopy(flow.store.state)
        flow.submit(27040)
        self.assertEqual(sum(i.template_id==6403002 for i in flow.store.state.items),
                         sum(i.template_id==6403002 for i in before.items)+1)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+30)
        self.unchanged(lambda:flow.submit(27040,-1))

    def test_empty_parent_without_report_cannot_commit_or_pay(self):
        self.seed(27040)
        self.unchanged(lambda:self.flow.submit(27040,-1))


if __name__=='__main__':
    unittest.main()
