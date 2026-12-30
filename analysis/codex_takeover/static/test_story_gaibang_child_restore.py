"""28820/10198原件、全部合法旧态及隔离Store/Session接交事务。"""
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
WORK = ROOT / 'tmp/story_gaibang_child_restore'
REPORT = 'gaibang_28820_reported'


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid, since=1700000000, bits=bits,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class GaibangSourceMigrationTests(unittest.TestCase):
    def test_original_bytes_child_request_route_and_reward(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_text('utf8'))
        source = evidence['source']
        with Path(source['table']).open('rb') as stream:
            for row in [source, *source['exact_ranges']]:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset'] - row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        raw = (WORK / 'source_28820.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        self.assertEqual([int(c.attrib['nID']) for c in node.findall('./vecQiaoduan/vecQiaoduan')], [10198])
        self.assertEqual(node.find('./vecQiaoduan/vecQiaoduan/vecRequestIndex/vecRequestIndex').attrib['v'], '0')
        self.assertEqual(main.STAGES[28820], (10198,))
        stages = main.SCHOOLS[3]['stages']
        self.assertEqual({k:stages[k] for k in ('28820','10198')}, evidence['candidate_stages'])
        self.assertEqual(stages['28820']['targets'], [])
        self.assertEqual(stages['10198']['targets'], evidence['before_stage']['targets'])
        self.assertEqual(main.TALKS[10198], {0:(10117024,33)})
        self.assertEqual(main.SCHOOL_RADICES[10198], (2,))
        path = main.SCHOOL_PATHS[3]
        i = path.index(10198)
        self.assertEqual(path[i-1:i+3], (28819,10198,28820,28891))
        self.assertNotIn(10198, main.REWARDS)
        self.assertNotIn(10198, main.PAID)
        self.assertEqual(main.REWARDS[28820], dict(silver=80,experience=95,exp_max_level=30,goods=[]))
        self.assertEqual(main.acceptance_presentations(10198), [])
        self.assertEqual(main.acceptance_presentations(28820), [])

    def test_every_legal_legacy_bits_and_new_child_state_are_idempotent(self):
        for bits, expected in ((0,progress(10198)), (1,progress(28820,**{REPORT:True}))):
            with self.subTest(bits=bits):
                old = progress(28820,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(old,before)
                self.assertEqual(restored,expected)
                self.assertEqual(restored['since'],old['since'])
                self.assertEqual(restored['receipt'],old['receipt'])
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)
        for bits in (0,1):
            child = progress(10198,bits)
            main.validate(child)
            self.assertEqual(main.restore_saved_story(child),child)

    def test_invalid_bits_and_report_owner_fail_without_normalizing(self):
        for bits in (-1,2,3,True,False,None,'1',0.0,1.0):
            with self.subTest(bits=repr(bits)):
                row = progress(28820,bits)
                self.assertEqual(main.restore_saved_story(row),row)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(row))
        for qid in (10198,28820,28821):
            for value in (False,1,0,None,'true',True):
                row = progress(qid,**{REPORT:value})
                if qid==28820 and value is True:
                    main.validate(row)
                else:
                    with self.assertRaises(ValueError):
                        main.validate(main.restore_saved_story(row))

    def test_original_groups_counters_and_passed_parent_never_rewind(self):
        for row, pc, cc in ((progress(10198),0,0), (progress(10198,1),0,1),
                            (progress(28820,**{REPORT:True}),1,None)):
            held, done = main.rows(row,1,row['since'])
            rows = {r.quest_id:r for r in held}
            self.assertEqual(rows[28820].group_id,1002)
            self.assertEqual(rows[28820].counters,(pc,0,0,0,0,0,0,0))
            self.assertNotIn(28820,done)
            if cc is None:
                self.assertEqual(set(rows),{28820})
                self.assertIn(10198,done)
            else:
                self.assertEqual(set(rows),{10198,28820})
                self.assertEqual(rows[10198].group_id,901002)
                self.assertEqual(rows[10198].counters,(cc,0,0,0,0,0,0,0))
        for qid, active in ((28821,28891),(28822,28822),(28830,28840)):
            row = progress(qid)
            main.validate(row)
            restored = main.restore_saved_story(row)
            self.assertEqual(restored,dict(row,quest=active))
            main.validate(restored)
            self.assertEqual(main.restore_saved_story(restored),restored)
            self.assertTrue({28820,10198} <= main.rows(restored,1,row['since'])[1])


class GaibangStoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json'
        self.store_type = PurchaseStore
        self.policies = {100:ItemPolicy('normal',10)}
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[3]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,
                               initial_wallets={'coin':123,'bound_silver':25},
                               wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(28820,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_all_legacy_states_cold_decode_persist_reload_preserve_all_assets(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=main.restore_saved_story(progress(28820,bits)))
                loaded = self.open_store()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                self.assertEqual(self.open_store().state,expected)

    def test_migration_save_failure_is_atomic_and_retryable(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('migration write failed')):
                    with self.assertRaises(OSError):
                        loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_legacy_bits_rejected_by_store_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,2,True,False,None,'1',1.0):
            with self.subTest(bits=repr(bits)):
                raw = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(),raw)


class GaibangSessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(WORK)):
            self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))
        self.flow.start(3)
        # 只准备已通过前一段事件的临时检查点；本测试不回放或宣称验证该事件。
        self.seed(progress(28819,main.EVENT_END[28819]))
        school = main.SCHOOLS[3]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10003,0,0))

    def seed(self,row):
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening = row
        self.flow.store._commit(state)

    def talk(self,qid,index,instance):
        flow = self.flow
        world = flow.session.npcs
        point = world.points[str(instance)]
        world.position = point['x'],point['y'],3252,point['layer']
        world.height_details[str(instance)] = dict(wire_z=3252,physical_z=6504,z_factor=2)
        world.visible.add(point['actor'])
        flow.send(0xcdc,struct.pack('>Q',point['actor']))
        return flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',qid,point['actor'],index))

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets = action()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def snapshot(self,packets,pc,cc):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = (header[1],header[6:])
            offset += 75
        self.assertEqual(rows[28820],(1002,(pc,0,0,0,0,0,0,0)))
        if cc is None:
            self.assertNotIn(10198,rows)
            self.assertTrue(packet[offset+10198//8] & (1 << (10198%8)))
        else:
            self.assertEqual(rows[10198],(901002,(cc,0,0,0,0,0,0,0)))

    def reload(self):
        flow = self.flow
        expected = copy.deepcopy(flow.store.state)
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        packets = flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state.story_opening,expected.story_opening)
        for attr in ('items','wallets','actor_experience'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(expected,attr))
        return packets

    def test_real_protocol_order_talk_child_parent_reward_once_and_reload(self):
        flow = self.flow
        self.unchanged(lambda:flow.submit(28820,-1))
        self.unchanged(lambda:self.talk(10198,0,33))
        packets = self.unchanged(lambda:flow.send(q.ACCEPT_REQ,struct.pack('>IBI',10198,0,0)))
        self.assertIn(q.build_result(q.ACCEPT_RSP,10198,-1),packets)
        flow.submit(28819)
        self.assertEqual(flow.store.state.story_opening['quest'],10198)
        self.snapshot(self.reload(),0,0)
        packets = self.unchanged(lambda:flow.send(q.ACCEPT_REQ,struct.pack('>IBI',10198,0,0)))
        self.assertIn(q.build_result(q.ACCEPT_RSP,10198,-1),packets)
        self.unchanged(lambda:flow.submit(28819,-1))
        self.unchanged(lambda:flow.submit(28820,-1))
        self.unchanged(lambda:flow.submit(10198,-1))
        self.unchanged(lambda:flow.submit(28821,-1))
        self.unchanged(lambda:self.talk(10198,1,33))
        self.unchanged(lambda:self.talk(28820,0,33))
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('talk write failed')):
            self.unchanged(lambda:self.talk(10198,0,33))
        packets = self.talk(10198,0,33)
        self.assertIn(q.build_events([(1,(10198,0,1,None))]),packets)
        self.snapshot(packets,0,1)
        self.unchanged(lambda:self.talk(10198,0,33))
        self.unchanged(lambda:flow.submit(28820,-1))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('child write failed')):
            self.unchanged(lambda:flow.submit(10198,-1))
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.snapshot(flow.submit(10198),1,None)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.snapshot(self.reload(),1,None)
        self.unchanged(lambda:flow.submit(10198,-1))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('reward write failed')):
            self.unchanged(lambda:flow.submit(28820,-1))
        before = copy.deepcopy(flow.store.state)
        expected_reward = copy.deepcopy(before)
        actor_experience_state.credit(expected_reward,flow.role,95)
        flow.submit(28820)
        self.assertEqual(flow.store.state.story_opening['quest'],28891)
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.items,before.items)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+80)
        self.assertEqual(flow.store.state.actor_experience,expected_reward.actor_experience)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28820,-1))
        self.reload()
        self.unchanged(lambda:flow.submit(28820,-1))

    def test_reportless_empty_parent_and_wrong_entry_cannot_pay(self):
        self.seed(progress(28820))
        self.unchanged(lambda:self.flow.submit(28820,-1))
        self.seed(progress(28820,**{REPORT:True}))
        packets = self.unchanged(lambda:self.flow.send(q.COMMIT_REQ,struct.pack('>IBI',28820,0,1)))
        self.assertIn(q.build_result(q.COMMIT_RSP,28820,-1),packets)

    def test_legacy_done_parent_retains_goal_and_pays_once_after_failed_save(self):
        self.seed(main.restore_saved_story(progress(28820,1)))
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('legacy reward write failed')):
            self.unchanged(lambda:flow.submit(28820,-1))
        expected_reward = copy.deepcopy(before)
        actor_experience_state.credit(expected_reward,flow.role,95)
        flow.submit(28820)
        self.assertEqual(flow.store.state.story_opening['quest'],28891)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets['bound_silver']+80)
        self.assertEqual(flow.store.state.actor_experience,expected_reward.actor_experience)
        self.reload()
        self.unchanged(lambda:flow.submit(28820,-1))


if __name__ == '__main__':
    unittest.main()
