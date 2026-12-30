"""27085/27086原表、内存迁移及临时Store/正式Session定点事务。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch

import quest_protocol as q
import story_opening as main

ROOT = Path(main.__file__).resolve().parent
REPORT = 'tangmen_27085_reported'


def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid,since=1700000000,bits=bits,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Tangmen27085SourceMigrationTests(unittest.TestCase):
    def test_fixed_source_bytes_parent_accept_and_empty_child_accept(self):
        path = ROOT/'static/story_tangmen_child_route_candidate.json'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         '6f149cdcc5f432f9adeb6892754e589972652a40ecb605a8ba481e65f5ddc4a2')
        data = json.loads(path.read_text('utf8'))
        evidence = [entry for entry in data['source_evidence']['verified_exact_byte_ranges'] if entry['parent']==27085]
        self.assertEqual(len(evidence),3)
        raw = {}
        with Path(data['source_evidence']['table']).open('rb') as stream:
            for entry in evidence:
                stream.seek(entry['offset'])
                value = stream.read(entry['end_offset']-entry['offset'])
                self.assertEqual(hashlib.sha256(value).hexdigest(),entry['sha256'])
                raw[entry['kind']] = value.decode('utf8')
        accept = lambda value: re.search(r'\bacceptEvent=([\x22\x27])(.*?)\1',value,re.S).group(2)
        self.assertEqual(accept(raw['parent']),
                         'AddSelfTalkTime("重要人物基本都通知到了，这就赶紧赶回傀儡房吧。",3,3)\r\nSetPlotStatus(848,1)')
        self.assertEqual(accept(raw['child']),'')
        self.assertIn('<vecRequestIndex v="0"/>',raw['child'])
        self.assertIn('dwGoalParam1="10116027"',raw['request'])
        self.assertIn('[PathNpc,唐端,10005,24]',raw['request'])
        for stage in ('27085','27086'):
            self.assertEqual(main.SCHOOLS[4]['stages'][stage],data['candidate_school_stages_patch'][stage])
        self.assertEqual(main.TALKS[27086],{0:(10116027,24)})
        self.assertEqual(main.SCHOOL_RADICES[27086],(2,))

    def test_parent_accept_uses_existing_first_child_mechanism_once(self):
        self.assertIn(27085,main.PRESENTATION_ON_ACCEPT)
        self.assertNotIn(27086,main.PRESENTATION_ON_ACCEPT)
        self.assertEqual(main.STAGES[27085],(27086,))
        self.assertEqual(main.acceptance_presentations(27086),[q.build_result(q.ACCEPT_RSP,27085,0)])
        self.assertEqual(main.acceptance_presentations(27085),[])
        path = main.SCHOOL_PATHS[4]
        index = path.index(27086)
        self.assertEqual(path[index-1:index+3],(27075,27086,27085,27090))
        self.assertNotIn(27086,main.REWARDS)
        self.assertNotIn(27086,main.PAID)
        reward = main.REWARDS[27085]
        self.assertEqual((reward['silver'],reward['experience'],reward['exp_max_level']),(40,30,30))
        self.assertEqual(reward['goods'],[dict(career=None,kind='equip',id=6408002,count=1,bound=True)])

    def test_two_old_bits_preserve_fields_validate_and_are_idempotent(self):
        for bits,expected in ((0,progress(27086)),(1,progress(27085,**{REPORT:True}))):
            with self.subTest(bits=bits):
                old = progress(27085,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,expected)
                self.assertEqual(old,before)
                self.assertEqual(restored['since'],old['since'])
                self.assertEqual(restored['receipt'],old['receipt'])
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)
        for bits in (0,1):
            row = progress(27086,bits)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)

    def test_illegal_bits_and_report_owner_are_never_normalized(self):
        for bits in (-1,2,3,True,False,'1',None,0.0,1.0):
            with self.subTest(bits=repr(bits)):
                row = progress(27085,bits)
                self.assertEqual(main.restore_saved_story(row),row)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(row))
        row = progress(27085)
        row['quest'] = 27085.0
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):
            main.validate(main.restore_saved_story(row))
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[27085],REPORT)
        for qid in (27085,27086,27090,27040):
            for value in (True,False,1,0,None,'true'):
                with self.subTest(qid=qid,value=repr(value)):
                    row = progress(qid,**{REPORT:value})
                    if qid==27085 and value is True:
                        main.validate(row)
                        self.assertEqual(main.restore_saved_story(row),row)
                    else:
                        with self.assertRaises(ValueError):
                            main.validate(main.restore_saved_story(row))

    def test_passed_parent_does_not_rewind_and_27040_migration_stays_intact(self):
        for qid in (27090,27095,27120):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({27086,27085} <= done)
            self.assertTrue({27086,27085}.isdisjoint(r.quest_id for r in held))
        old = progress(27040,1)
        restored = main.restore_saved_story(old)
        self.assertEqual(restored,dict(old,quest=27041,bits=0,tangni_legacy_done=True))
        main.validate(restored)

    def test_child_and_report_parent_snapshot_use_original_groups_and_local_counter(self):
        for row,child_count,parent_count in ((progress(27086),0,0),(progress(27086,1),1,0),
                                             (progress(27085,**{REPORT:True}),None,1)):
            held,done = main.rows(row,1,row['since'])
            rows = {r.quest_id:r for r in held}
            self.assertEqual(rows[27085].group_id,902)
            self.assertEqual(rows[27085].counters,(parent_count,0,0,0,0,0,0,0))
            self.assertNotIn(27085,done)
            if child_count is None:
                self.assertEqual(set(rows),{27085})
                self.assertIn(27086,done)
            else:
                self.assertEqual(set(rows),{27085,27086})
                self.assertEqual(rows[27086].group_id,900902)
                self.assertEqual(rows[27086].counters,(child_count,0,0,0,0,0,0,0))


class Tangmen27085StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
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

    def open_store(self,**kwargs):
        return self.store_type(self.path,self.actor,self.policies,initial_wallets={'coin':123,'bound_silver':25},
                               wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27085,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_both_old_bits_full_store_cold_reload_and_persisted_idempotence(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=main.restore_saved_story(progress(27085,bits)))
                loaded = self.open_store()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                raw = self.path.read_bytes()
                self.assertEqual(self.open_store().state,expected)
                self.assertEqual(self.path.read_bytes(),raw)

    def test_migration_save_failure_keeps_live_state_file_assets_and_travel(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27085 migration write failed')):
                    with self.assertRaises(OSError):
                        loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_old_bits_fail_store_decode_without_touching_file(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,2,3,True,False,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                raw = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27085SessionTests(unittest.TestCase):
    def setUp(self):
        # 组合fixture；只在临时角色中准备27075末项，不重复回放前段战斗。
        from math import prod
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.flow.start(4)
        self.seed(progress(27075,prod(main.SCHOOL_RADICES[27075])-1))
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))

    def seed(self,row):
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening = row
        self.flow.store._commit(state)

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets = action()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def snapshot(self,packets,parent_count,child_count):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            self.assertEqual(packet[offset+50],0)
            self.assertEqual(struct.unpack_from('>i',packet,offset+55)[0],0)
            rows[header[0]] = (header[1],header[6:])
            offset += 75
        self.assertEqual(rows[27085],(902,(parent_count,0,0,0,0,0,0,0)))
        if child_count is None:
            self.assertNotIn(27086,rows)
            self.assertTrue(packet[offset+27086//8] & (1 << (27086%8)))
        else:
            self.assertEqual(rows[27086],(900902,(child_count,0,0,0,0,0,0,0)))

    def test_parent_accept_once_real_child_talk_commit_and_parent_reward_once_after_reload(self):
        flow = self.flow
        parent_accept = q.build_result(q.ACCEPT_RSP,27085,0)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27075 advance write failed')):
            packets = self.unchanged(lambda:flow.submit(27075,-1))
        self.assertNotIn(parent_accept,packets)
        packets = flow.submit(27075)
        self.assertEqual(packets.count(parent_accept),1)
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,27086,0),packets)
        self.assertEqual(flow.store.state.story_opening['quest'],27086)
        self.snapshot(packets,0,0)
        self.assertNotIn(parent_accept,self.unchanged(lambda:flow.submit(27075,-1)))
        self.unchanged(lambda:flow.submit(27085,-1))
        self.unchanged(lambda:flow.submit(27086,-1))
        self.unchanged(lambda:flow.talk(27086,1,24))
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27086 talk write failed')):
            self.unchanged(lambda:flow.talk(27086,0,24))
        packets = flow.talk(27086,0,24)
        self.assertIn(q.build_events([(1,(27086,0,1,None))]),packets)
        self.snapshot(packets,0,1)
        self.unchanged(lambda:flow.talk(27086,0,24))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27086 commit write failed')):
            self.unchanged(lambda:flow.submit(27086,-1))
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        packets = flow.submit(27086)
        self.assertNotIn(parent_accept,packets)
        self.snapshot(packets,1,None)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for attr in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27085 reward write failed')):
            self.unchanged(lambda:flow.submit(27085,-1))
        before = copy.deepcopy(flow.store.state)
        packets = flow.submit(27085)
        self.assertNotIn(parent_accept,packets)
        self.assertEqual(flow.store.state.story_opening['quest'],27090)
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.assertEqual(sum(i.template_id==6408002 and i.flags & 1 for i in flow.store.state.items),
                         sum(i.template_id==6408002 and i.flags & 1 for i in before.items)+1)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+40)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27085,-1))
        expected = copy.deepcopy(flow.store.state)
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        target = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        packets = flow.send(0xd47,struct.pack('>III',target['map_id'],0,0))
        flow.store = flow.session.active[2].store
        self.assertEqual(flow.store.state.story_opening,expected.story_opening)
        self.assertEqual(flow.store.state.items,expected.items)
        self.assertEqual(flow.store.state.wallets,expected.wallets)
        self.assertNotIn(parent_accept,packets)
        self.unchanged(lambda:flow.submit(27085,-1))

    def test_reportless_empty_parent_cannot_commit_or_pay(self):
        self.seed(progress(27085))
        self.unchanged(lambda:self.flow.submit(27085,-1))

    def test_legacy_done_parent_can_retry_reward_without_repeating_child(self):
        self.seed(main.restore_saved_story(progress(27085,1)))
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('legacy parent reward failed')):
            self.unchanged(lambda:flow.submit(27085,-1))
        flow.submit(27085)
        self.assertEqual(flow.store.state.story_opening['quest'],27090)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+40)
        self.assertEqual(sum(i.template_id==6408002 for i in flow.store.state.items),
                         sum(i.template_id==6408002 for i in before.items)+1)
        self.unchanged(lambda:flow.submit(27085,-1))


if __name__=='__main__':
    unittest.main()
