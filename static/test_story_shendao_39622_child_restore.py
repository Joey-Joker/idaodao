"""神刀39724原子桥段、八种旧进度与隔离Store正式接交。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(main.__file__).resolve().parent
REPORT = 'shendao_39622_reported'


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Shendao39622SourceMigrationTests(unittest.TestCase):
    def test_original_parent_child_bytes_route_targets_and_reward(self):
        source = json.loads((ROOT/'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
        parent = source['source']['quests']['39622']
        child, = parent['children']
        with Path(source['source']['table']).open('rb') as stream:
            nodes = []
            for row in (parent,child):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        self.assertEqual(child['quest'],39724)
        self.assertEqual(child['request_indices'],[0,1,2])
        self.assertEqual(child['attributes']['acceptEvent'],'')
        self.assertEqual(main.STAGES.get(39622),(39724,))
        self.assertEqual(main.SCHOOL_TARGETS[39622],[])
        self.assertEqual(main.SCHOOL_RADICES[39724],(2,2,2))
        self.assertEqual(main.TALKS[39724],{0:(10123074,2306),1:(10123002,2302),2:(10123041,2303)})
        self.assertEqual(main.SCHOOL_MAPS[39724],10013)
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39621):path.index(39623)+1],(39621,39724,39622,39623))
        self.assertEqual(main.GROUPS[39724],901363)
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39622],REPORT)
        self.assertNotIn(39724,main.PAID)
        self.assertNotIn(39724,main.REWARDS)
        self.assertEqual(main.REWARDS[39622],dict(silver=500,experience=50,exp_max_level=30,goods=[]))
        header = next(node for node in nodes[0].iter() if 'nMoneyReward' in node.attrib)
        self.assertEqual((header.attrib['nMoneyReward'],header.attrib['nExpReward']),('500','50'))

    def test_eight_old_bit_states_preserve_progress_and_decode_idempotently(self):
        for bits in range(8):
            with self.subTest(bits=bits):
                old = progress(39622,bits)
                before = copy.deepcopy(old)
                actual = main.restore_saved_story(old)
                expected = dict(old,quest=39724) if bits<7 else dict(old,bits=0,**{REPORT:True})
                self.assertEqual(actual,expected)
                self.assertEqual(old,before)
                main.validate(actual)
                self.assertEqual(main.restore_saved_story(actual),actual)
                if bits<7:
                    self.assertEqual(main.school_counts(39724,bits),[(bits>>i)&1 for i in range(3)])

    def test_bad_bits_report_owner_and_snapshots(self):
        for bits in (-1,8,True,False,1.,'1',None):
            with self.subTest(bits=repr(bits)):
                old = progress(39622,bits)
                self.assertEqual(main.restore_saved_story(old),old)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(old))
        for qid in (39621,39724,39622,39623):
            for value in (True,False,1,None):
                row = progress(qid,**{REPORT:value})
                if qid==39622 and value is True:
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):
                        main.validate(row)
        for bits in range(8):
            row = progress(39724,bits)
            held,_ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id),{39622,39724})
            self.assertEqual(by_id[39622].counters,(0,0,0,0,0,0,0,0))
            self.assertEqual(by_id[39724].counters,(*(int(bool(bits&(1<<i))) for i in range(3)),0,0,0,0,0))
        row = progress(39622,**{REPORT:True})
        held,_ = main.rows(row,1,row['since'])
        self.assertEqual([(r.quest_id,r.counters[0]) for r in held],[(39622,1)])
        after = progress(39623)
        self.assertEqual(main.restore_saved_story(after),after)
        _,done = main.rows(after,1,after['since'])
        self.assertTrue({39622,39724} <= done)


class Shendao39622StoreTests(unittest.TestCase):
    def test_all_old_states_keep_assets_and_save_failures_are_atomic(self):
        from native_purchase_store import PurchaseStore
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'purchase.json'
            clocks = dict(wall_clock=lambda:1700000000.,mono_clock=lambda:100.)
            store = PurchaseStore(path,123,{},initial_wallets={'bound_silver':73},**clocks)
            store._commit(copy.deepcopy(store.state))
            baseline = json.loads(path.read_bytes())
            for bits in range(8):
                with self.subTest(bits=bits):
                    document = copy.deepcopy(baseline)
                    document['story_opening'] = progress(39622,bits)
                    path.write_text(json.dumps(document),encoding='utf8')
                    raw = path.read_bytes()
                    loaded = PurchaseStore(path,123,{},**clocks)
                    self.assertEqual(path.read_bytes(),raw)
                    before = copy.deepcopy(loaded.state)
                    self.assertEqual(before.story_opening,main.restore_saved_story(document['story_opening']))
                    self.assertEqual(before.wallets,store.state.wallets)
                    with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('migration write failed')):
                        with self.assertRaises(OSError):
                            loaded._commit(copy.deepcopy(before))
                    self.assertEqual(loaded.state,before)
                    self.assertEqual(path.read_bytes(),raw)
                    loaded._commit(copy.deepcopy(before))
                    self.assertEqual(PurchaseStore(path,123,{},**clocks).state,before)
                    saved = json.loads(path.read_bytes())
                    self.assertEqual({k:v for k,v in saved.items() if k!='story_opening'},
                                     {k:v for k,v in document.items() if k!='story_opening'})


class Shendao39622SessionTests(unittest.TestCase):
    def legacy(self,bits):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow = self.flow
        flow.start(8)
        path = flow.store.path
        flow.session.close()
        document = json.loads(path.read_bytes())
        document['story_opening'] = progress(39622,bits)
        document['travel']['location'] = dict(main.SCHOOLS[8]['destination'])
        path.write_text(json.dumps(document),encoding='utf8')
        self.reload()
        self.addCleanup(lambda:flow.session.close())

    def reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))

    def unchanged(self,action):
        flow = self.flow
        live = flow.store.state
        before,raw = copy.deepcopy(live),flow.store.path.read_bytes()
        packets = action()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def pay_parent(self):
        import actor_experience_state
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('parent reward failed')):
            self.unchanged(lambda:flow.submit(39622,-1))
        flow.submit(39622)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(paid.story_opening['quest'],39623)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        self.assertEqual(paid.items,before.items)
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(39622,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,paid.story_opening)
        self.assertEqual(flow.store.state.wallets,paid.wallets)
        self.assertEqual(flow.store.state.actor_experience,paid.actor_experience)
        self.unchanged(lambda:flow.submit(39622,-1))

    def test_partial_old_progress_then_original_talks_child_commit_and_parent_reward(self):
        self.legacy(2)
        flow = self.flow
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39724,2))
        self.unchanged(lambda:flow.submit(39622,-1))
        self.unchanged(lambda:flow.submit(39724,-1))
        self.unchanged(lambda:flow.talk(39724,0,2302))
        self.unchanged(lambda:flow.talk(39622,0,2306))
        for index,slot in ((2,2303),(0,2306)):
            packets = flow.talk(39724,index,slot)
            self.assertIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
            self.unchanged(lambda:flow.talk(39724,index,slot))
        self.assertEqual(flow.store.state.story_opening['bits'],7)
        before = copy.deepcopy(flow.store.state)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('child commit failed')):
            self.unchanged(lambda:flow.submit(39724,-1))
        flow.submit(39724)
        self.assertEqual(flow.store.state.story_opening['quest'],39622)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.assertEqual(flow.store.state.wallets,before.wallets)
        self.assertEqual(flow.store.state.actor_experience,before.actor_experience)
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(39724,-1))
        self.reload()
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.pay_parent()

    def test_completed_old_target_cold_load_keeps_parent_reward_unpaid(self):
        self.legacy(7)
        self.assertEqual(self.flow.store.state.story_opening['quest'],39622)
        self.assertIs(self.flow.store.state.story_opening[REPORT],True)
        self.unchanged(lambda:self.flow.submit(39724,-1))
        self.pay_parent()


if __name__=='__main__':
    unittest.main()
