"""39615原两个纯对话子、旧四种进度、隔离Store与正式Session候选检查。

候选执行：python -B tmp/story_shendao_39615_child_restore/verify_candidate.py
直接unittest用于父级合入后的正式配置复验；不是新角色连续剧情证明。
"""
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

import quest_protocol as q
import story_opening as main

ROOT = Path(main.__file__).resolve().parent
CARRY = 'shendao_39715_legacy_done'
REPORT = 'shendao_39615_reported'


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid,bits=bits,since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Shendao39615SourceMigrationTests(unittest.TestCase):
    def test_exact_original_parent_children_requests_empty_accepts_and_reward(self):
        audit = json.loads((ROOT/'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
        parent = audit['source']['quests']['39615']
        with Path(audit['source']['table']).open('rb') as stream:
            nodes = []
            for row in (parent,*parent['children']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        self.assertEqual([r['quest'] for r in parent['children']],[39714,39715])
        for node, child, index, template, slot in zip(nodes[1:],(39714,39715),(0,1),
                                                    (10123013,10123024),(2281,2282)):
            self.assertEqual(node.attrib['nID'],str(child))
            self.assertEqual(node.attrib['acceptEvent'],'')
            self.assertEqual(node.attrib['q_acceptEvent'],'')
            self.assertEqual([int(n.attrib['v']) for n in node.iter()
                              if n.tag=='vecRequestIndex' and 'v' in n.attrib],[index])
            request, = [n.attrib for n in nodes[0].iter() if n.attrib.get('requestIndex')==str(index)]
            self.assertEqual((request['enumGoal'],request['dwGoalParam1']),('QRT_NPC_TALK',str(template)))
            self.assertIn(f',10013,{slot}]',request['szTraceText'])
            self.assertEqual(main.TALKS[child],{index:(template,slot)})
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual(main.SCHOOL_MAPS[child],10013)
            self.assertEqual(main.GROUPS[child],901362)
            self.assertNotIn('after',main.SCHOOL_TARGETS[child][0])
            self.assertNotIn(child,main.PRESENTATION_ON_ACCEPT)
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.PAID)
        self.assertEqual(main.STAGES[39615],(39714,39715))
        self.assertEqual(main.SCHOOL_TARGETS[39615],[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39615],REPORT)
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39614):path.index(39616)+1],(39614,39714,39715,39615,39716,39717,39718,39616))
        header = next(n.attrib for n in nodes[0].iter() if 'nMoneyReward' in n.attrib)
        self.assertEqual((header['nMoneyReward'],header['nExpReward'],header['nExpMaxLevel']),('500','50','30'))
        self.assertEqual(main.REWARDS[39615],dict(silver=500,experience=50,exp_max_level=30,goods=[]))

    def test_all_four_legacy_bits_preserve_carry_receipts_since_and_are_idempotent(self):
        for bits,qid,fields in ((0,39714,{}),(1,39715,{}),(2,39714,{CARRY:True}),
                                (3,39615,{REPORT:True})):
            with self.subTest(bits=bits):
                old = progress(39615,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)
        for qid in (39714,39715):
            for bits in (0,1):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)

    def test_invalid_bits_flags_owners_and_no_rewind_after_parent(self):
        for bits in (-1,4,True,False,1.0,'1',None):
            row = progress(39615,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):
                main.validate(main.restore_saved_story(row))
        for qid in (39614,39714,39715,39615,39616):
            for field in (CARRY,REPORT):
                for value in (True,False,1,0,'true',None):
                    row = progress(qid,**{field:value})
                    if value is True and ((qid,field)==(39714,CARRY) or (qid,field)==(39615,REPORT)):
                        main.validate(row)
                    else:
                        with self.assertRaises(ValueError):
                            main.validate(row)
        malformed = progress(39615,2,**{CARRY:True})
        self.assertEqual(main.restore_saved_story(malformed),malformed)
        with self.assertRaises(ValueError):
            main.validate(malformed)
        for qid in (39716,39717,39718,39621,39623):
            row = progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            _,done = main.rows(row,1,row['since'])
            self.assertTrue({39714,39715,39615} <= done)

    def test_parent_child_snapshots_use_local_counter_and_original_group(self):
        for row,child,parent_counts in ((progress(39714),39714,(0,0)),
                (progress(39714,1),39714,(0,0)),(progress(39715),39715,(1,0)),
                (progress(39715,1),39715,(1,0)),(progress(39615,**{REPORT:True}),None,(1,1))):
            held,_ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id),{39615} if child is None else {39615,child})
            self.assertEqual((by_id[39615].group_id,by_id[39615].counters),(1362,(*parent_counts,0,0,0,0,0,0)))
            if child is not None:
                self.assertEqual(by_id[child].counters,(row['bits'],0,0,0,0,0,0,0))


class Shendao39615StoreTests(unittest.TestCase):
    def test_four_old_states_atomic_failure_read_only_decode_and_cold_retry(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore,PurchaseError
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'purchase.json'
            def open_store(**kwargs):
                return PurchaseStore(path,123,{100:ItemPolicy('normal',10)},
                    wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)
            store = open_store(initial_wallets={'bound_silver':73},initial_items=[NormalItem(100,1,3,0)])
            state = copy.deepcopy(store.state)
            state.travel['location'] = dict(main.SCHOOLS[8]['destination'])
            state.travel['history']['b'*64] = 'complete'
            store._commit(state)
            baseline = json.loads(path.read_bytes())
            for bits in range(4):
                with self.subTest(bits=bits):
                    document = dict(baseline,story_opening=progress(39615,bits))
                    path.write_text(json.dumps(document),encoding='utf8')
                    raw = path.read_bytes()
                    loaded = open_store()
                    expected = replace(state,story_opening=main.restore_saved_story(document['story_opening']))
                    self.assertEqual(loaded.state,expected)
                    self.assertEqual(path.read_bytes(),raw)
                    live = loaded.state
                    with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 migration failed')):
                        with self.assertRaises(OSError):
                            loaded._commit(copy.deepcopy(live))
                    self.assertIs(loaded.state,live)
                    self.assertEqual(path.read_bytes(),raw)
                    self.assertEqual(open_store().state,expected)
                    loaded._commit(copy.deepcopy(live))
                    self.assertEqual(open_store().state,expected)
                    saved = json.loads(path.read_bytes())
                    self.assertEqual({k:v for k,v in saved.items() if k!='story_opening'},
                                     {k:v for k,v in baseline.items() if k!='story_opening'})
            for bits in (-1,4,True,1.0,'1',None):
                path.write_text(json.dumps(dict(baseline,story_opening=progress(39615,bits))),encoding='utf8')
                raw = path.read_bytes()
                with self.assertRaises(PurchaseError):
                    open_store()
                self.assertEqual(path.read_bytes(),raw)


class Shendao39615SessionTests(unittest.TestCase):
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
        document['story_opening'] = progress(39615,bits)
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
        selected = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        scene = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        return flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))

    def unchanged(self,action):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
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
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 reward failed')):
            self.unchanged(lambda:flow.submit(39615,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        flow.submit(39615)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(paid.story_opening['quest'],39716)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        self.assertEqual(paid.items,before.items)
        self.assertEqual(paid.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(39615,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,paid.story_opening)
        self.assertEqual(flow.store.state.wallets,paid.wallets)
        self.assertEqual(flow.store.state.actor_experience,paid.actor_experience)
        self.unchanged(lambda:flow.submit(39615,-1))

    def test_formal_each_child_original_indices_cold_reload_and_parent_pay_once(self):
        self.legacy(0)
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening['quest'],39714)
        before = copy.deepcopy(flow.store.state)
        for child,index,slot,following in ((39714,0,2281,39715),(39715,1,2282,39615)):
            self.unchanged(lambda:flow.submit(39615,-1))
            self.unchanged(lambda:flow.submit(child,-1))
            self.unchanged(lambda:flow.talk(child,1-index,slot))
            wrong_actor = flow.session.npcs.points[str(2282 if slot==2281 else 2281)]['actor']
            self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',child,wrong_actor,index)))
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 talk failed')):
                self.unchanged(lambda:flow.talk(child,index,slot))
            self.reload()
            self.assertEqual(flow.store.state.story_opening['bits'],0)
            packets = flow.talk(child,index,slot)
            self.assertIn(q.build_events([(1,(child,0,1,None))]),packets)
            self.unchanged(lambda:flow.talk(child,index,slot))
            self.reload()
            self.assertEqual(flow.store.state.story_opening['bits'],1)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 child failed')):
                self.unchanged(lambda:flow.submit(child,-1))
            self.reload()
            flow.submit(child)
            self.assertEqual(flow.store.state.story_opening['quest'],following)
            self.assertEqual(flow.store.state.story_opening['bits'],0)
            self.unchanged(lambda:flow.submit(child,-1))
        for attr in ('wallets','actor_experience','items','equipped','travel'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.pay_parent()

    def test_later_talk_carry_survives_failed_child_and_cold_login_without_repeating_talk(self):
        self.legacy(2)
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening['quest'],39714)
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        flow.talk(39714,0,2281)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 carry failed')):
            self.unchanged(lambda:flow.submit(39714,-1))
        self.reload()
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        flow.submit(39714)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39715,1))
        self.reload()
        self.unchanged(lambda:flow.submit(39615,-1))
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39615 last child failed')):
            self.unchanged(lambda:flow.submit(39715,-1))
        self.reload()
        flow.submit(39715)
        self.pay_parent()

    def test_old_first_done_starts_second_and_old_both_done_keep_parent_unpaid(self):
        for bits in (1,3):
            with self.subTest(bits=bits):
                self.legacy(bits)
                flow = self.flow
                if bits==1:
                    self.assertEqual(flow.store.state.story_opening['quest'],39715)
                    self.unchanged(lambda:flow.submit(39714,-1))
                    flow.talk(39715,1,2282)
                    flow.submit(39715)
                self.assertEqual(flow.store.state.story_opening['quest'],39615)
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.pay_parent()

    def test_empty_parent_without_report_cannot_commit_or_reward(self):
        self.legacy(0)
        state = copy.deepcopy(self.flow.store.state)
        state.story_opening = progress(39615)
        self.flow.store._commit(state)
        self.unchanged(lambda:self.flow.submit(39615,-1))


if __name__=='__main__':
    unittest.main()
