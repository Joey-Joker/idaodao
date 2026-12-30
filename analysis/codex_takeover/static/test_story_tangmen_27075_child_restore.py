"""27075原三子：精确原字节、32旧态和真实Session/隔离Store。"""
import ast
import copy
from dataclasses import replace
import hashlib
from itertools import permutations
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_27075_child_restore'
CARRY = 'tangmen_27075_carry'
REPORT = 'tangmen_27075_reported'
CHILDREN = (27076,27077,27078)
INDICES = ((0,1,2),(3,),(4,))
INSTANCES = (418,414,415,417,416)


def progress(qid,bits=0,**fields):
    path = main.story_path(qid,4)
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)


def expected_legacy(old):
    bits = old['bits']
    if bits&7!=7:
        row = dict(old,quest=27076,bits=bits&7)
        tail = bits>>3
    elif not bits&8:
        row = dict(old,quest=27077,bits=0)
        tail = bits>>4
    elif not bits&16:
        row = dict(old,quest=27078,bits=0)
        tail = 0
    else:return dict(old,bits=0,**{REPORT:True})
    if tail:row[CARRY]=tail
    return row


class Tangmen27075SourceTests(unittest.TestCase):
    def test_nine_exact_ranges_original_order_indices_empty_events_and_parent_reward(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        spans = [r for r in source['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27075]
        self.assertEqual(len(spans),9)
        nodes = {}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for span in spans:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_27075.bin').read_bytes())
        parent = nodes['parent',27075]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(v.attrib['v']) for v in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27070])
        for node in nodes.values():
            self.assertTrue(all(not value for key,value in node.attrib.items() if 'event' in key.lower()))
        for child,indices in zip(CHILDREN,INDICES):
            node = nodes['child',child]
            self.assertEqual(node.attrib,source['children'][str(child)]['source_child']['attributes'])
            self.assertEqual([int(v.attrib['v']) for v in node.findall('vecRequestIndex/vecRequestIndex')],list(indices))
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],source['candidate_school_stages_patch'][str(child)])
            self.assertEqual(main.GROUPS[child],900902)
            self.assertEqual(main.SCHOOL_MAPS[child],10005)
            for registry in (main.PAID,main.REWARDS,main.EVENT_END,main.BY_QUEST,main.PRESENTATION_ON_ACCEPT):self.assertNotIn(child,registry)
            self.assertEqual(main.acceptance_presentations(child),[])
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                    (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
                self.assertIn(f",10005,{target['instance']}]",original['szTraceText'])
                self.assertNotIn('after',target)
        self.assertEqual(main.TALKS[27076],{0:(10116113,418),1:(10116109,414),2:(10116110,415)})
        self.assertEqual(main.TALKS[27077],{3:(10116112,417)})
        self.assertEqual(main.TALKS[27078],{4:(10116111,416)})
        self.assertEqual([main.SCHOOL_RADICES[c] for c in CHILDREN],[(2,2,2),(2,),(2,)])
        self.assertEqual(main.STAGES[27075],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[27075],[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[27075],REPORT)
        self.assertEqual(main.acceptance_presentations(27075),[])
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27070):path.index(27086)+1],(27070,*CHILDREN,27075,27086))
        self.assertEqual(main.REWARDS[27075],dict(silver=50,experience=60,exp_max_level=30,goods=[]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[50,60,30])
        self.assertEqual([n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])],[])

    def test_all_32_legacy_states_preserve_every_fact_timestamps_receipts_and_local_snapshot(self):
        for bits in range(32):
            with self.subTest(bits=bits):
                old = progress(27075,bits)
                before = copy.deepcopy(old)
                row = main.restore_saved_story(old)
                self.assertEqual(old,before)
                self.assertEqual(row,expected_legacy(old))
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
                self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
                self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
                prior = 3 if row['quest']==27075 else CHILDREN.index(row['quest'])
                groups = [7,1,1][:prior]
                if prior<3:
                    groups.append(row['bits'])
                    tail = row.get(CARRY,0)
                    for _ in range(2-prior):
                        tail,count = divmod(tail,2)
                        groups.append(count)
                    self.assertEqual(tail,0)
                    self.assertEqual(CARRY in row,bool(row.get(CARRY,0)))
                self.assertEqual(groups[0]+8*groups[1]+16*groups[2],bits)
                held,done = main.rows(row,1,row['since'])
                accepted = {r.quest_id:r for r in held}
                self.assertEqual(set(accepted),{27075} if prior==3 else {27075,row['quest']})
                self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
                self.assertEqual(accepted[27075].group_id,902)
                self.assertEqual(accepted[27075].counters,(1,)*prior+(0,)*(8-prior))
                if prior<3:
                    counts = tuple(main.school_counts(row['quest'],row['bits']))
                    self.assertEqual(accepted[row['quest']].counters,counts+(0,)*(8-len(counts)))

    def test_invalid_bits_carry_report_types_and_owners_are_rejected(self):
        for bits in (-1,32,33,True,False,None,'1',1.0):
            row = progress(27075,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child in (27070,*CHILDREN,27075,27086,39724):
            for carry in (-1,0,1,2,3,4,True,False,None,'1',1.0):
                row = progress(child,**{CARRY:carry})
                if type(carry) is int and child in CHILDREN[:2] and 0<carry<(4 if child==27076 else 2):main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for flag in (True,False,1,0,'true',None):
                row = progress(child,**{REPORT:flag})
                if child==27075 and flag is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child,radix in zip(CHILDREN,(8,2,2)):
            for bits in range(radix):
                row = progress(child,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
            for bits in (-1,radix,True,False,'1',1.0):
                with self.assertRaises(ValueError):main.validate(progress(child,bits))
        row = dict(progress(27075),quest=27075.0)
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):main.validate(row)

    def test_first_three_dialogues_allow_all_six_orders(self):
        for order in permutations(range(3)):
            bits = 0
            for index in order:
                self.assertTrue(main.objective_ready(27076,bits,main.SCHOOL_TARGETS[27076][index]))
                bits += 1<<index
            self.assertEqual(bits,7)

    def test_all_six_carry_values_wait_for_successful_delivery_and_keep_receipts(self):
        actor = 0x10000034fa031
        for child,limit,full in ((27076,4,7),(27077,2,1)):
            following = CHILDREN[CHILDREN.index(child)+1]
            for carry in range(limit):
                fields = {CARRY:carry} if carry else {}
                store = SimpleNamespace(state=SimpleNamespace(story_opening=progress(child,full-1,**fields),travel=dict(instance=None,pending=None)))
                def commit(state):
                    main.validate(state.story_opening)
                    store.state = state
                store._commit = Mock(side_effect=commit)
                service = object.__new__(main.StoryOpening)
                service.cloud_glass = SimpleNamespace(handle=lambda *args:None)
                service.quick = SimpleNamespace(mall=SimpleNamespace(store=store,actor=actor),role=dict(career=4,level=10),
                    c=SimpleNamespace(scene_ready=True,travel=SimpleNamespace(location=dict(map_id=10005))),
                    clock=lambda:1700000000.,snapshot=lambda state:b'memory-snapshot')
                body = struct.pack('>IBI',child,0,0)
                wire = struct.pack('>IIQQI',28+len(body),q.COMMIT_REQ,1,actor,q.COMMIT_REQ)+body
                before = copy.deepcopy(store.state)
                service.handle(q.COMMIT_REQ,wire)
                self.assertEqual(store.state,before)
                store._commit.assert_not_called()
                store.state.story_opening['bits'] = full
                live,before = store.state,copy.deepcopy(store.state)
                store._commit.side_effect = OSError('27075 carry commit failure')
                with patch('achievement_events.record'):packets = service.handle(q.COMMIT_REQ,wire)
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertNotIn(q.build_result(q.COMMIT_RSP,child,0),packets)
                store._commit.side_effect = commit
                with patch('achievement_events.record'):packets = service.handle(q.COMMIT_REQ,wire)
                tail,count = divmod(carry,2)
                self.assertEqual((store.state.story_opening['quest'],store.state.story_opening['bits'],store.state.story_opening.get(CARRY,0)),
                    (following,count,tail))
                self.assertEqual(CARRY in store.state.story_opening,tail!=0)
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
                for qid in CHILDREN:self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)

    def test_compact_patch_scope_preserves_all_other_routes_and_past_parent(self):
        old = json.loads((OUT/'baseline_round5/static/story_school_openings.json').read_text('utf8'))
        changed = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        for key in ('27075',*map(str,CHILDREN)):
            if key in old['4']['stages']:changed['4']['stages'][key]=old['4']['stages'][key]
            else:changed['4']['stages'].pop(key)
        self.assertEqual(changed,old)
        baseline = ast.parse((OUT/'baseline_round5/story_opening.py').read_text('utf8'))
        candidate = ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        class Remove27075(ast.NodeTransformer):
            def visit_Assign(self,node):
                if any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                    pairs = [(k,v) for k,v in zip(node.value.keys,node.value.values) if k.value!=27075]
                    node.value.keys,node.value.values = map(list,zip(*pairs))
                return self.generic_visit(node)
            def visit_If(self,node):
                text = ast.unparse(node.test)
                if CARRY in text or text=='qid in (27076, 27077)':return None
                if "row['quest'] == 27075" in text and REPORT in text:return None
                return self.generic_visit(node)
        self.assertEqual(ast.dump(Remove27075().visit(candidate)),ast.dump(baseline))
        for parent,children in ((27055,(27056,27057,27058,27059,27063)),(39622,(39724,)),
                (28811,(28871,28872,28873)),(36015,(36514,36515,36516)),(39616,(39716,39717,39718))):
            self.assertEqual(main.STAGES[parent],children)
        for qid in (27086,27141,27155):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({27075,*CHILDREN}<=main.rows(row,1,row['since'])[1])


class Tangmen27075StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json'
        self.store_type = PurchaseStore
        self.policies = {100:ItemPolicy('normal',10)}
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.travel['location'] = dict(main.SCHOOLS[4]['destination'])
        state.travel['history']['b'*64] = 'complete'
        state.story_opening = progress(27076)
        store._commit(state)
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,
            initial_wallets=dict(coin=123,bound_silver=25),wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits,**fields):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27075,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_all_32_cold_decodes_persist_reload_without_rewrite(self):
        for bits in range(32):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=expected_legacy(progress(27075,bits)))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded = self.open_store()
                write.assert_not_called()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                    {k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    reloaded = self.open_store()
                    reloaded._commit(copy.deepcopy(reloaded.state))
                write.assert_not_called()
                self.assertEqual(reloaded.state,expected)

    def test_all_32_save_failures_keep_memory_disk_assets_and_retry(self):
        for bits in range(32):
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27075 migration failed')):
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_legacy_states_reject_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,32,True,False,None,'1',1.0):
            raw = self.legacy_file(bits)
            with patch('native_purchase_store._replace_purchase_bytes') as write:
                with self.assertRaises(PurchaseError):self.open_store()
            write.assert_not_called()
            self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27075SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        self.flow = OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.start(4)
        school = main.SCHOOLS[4]
        self.flow.session.travel.story_transfer(school['transfer'],school['destination'])
        self.flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.now = float(int(self.flow.session.calendar.force_quick.clock())+1)
        self.resume(0)

    def reload(self):
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        from build_scene_probe import decode_scene
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        flow.session.calendar.force_quick.clock = lambda:self.now
        return packets+flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))

    def resume(self,bits,qid=27075,**fields):
        # 明确标记的隔离旧检查点，不声称本轮实玩前章或旧计数。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(self.flow.store.state.story_opening,expected_legacy(doc['story_opening']) if qid==27075 else doc['story_opening'])
        self.no_accept(packets)
        return packets

    def no_accept(self,packets):
        for child in (*CHILDREN,27075):self.assertNotIn(q.build_result(q.ACCEPT_RSP,child,0),packets)

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:packets = action()
        write.assert_not_called()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def fail(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27075 atomic failure')) as write:packets = action()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def talk(self,child,index):
        return self.flow.talk(child,index,INSTANCES[index])

    def raw_talk(self,child,index,instance):
        point = self.flow.session.npcs.points[str(instance)]
        return self.flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',child,point['actor'],index))

    def snapshot(self,packets,child=None,bits=0,done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = header[1],header[6:]
            offset += 75
        self.assertEqual(rows[27075],(902,tuple(int(c in done) for c in CHILDREN)+(0,)*5))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:
            counts = tuple(main.school_counts(child,bits))
            self.assertEqual(rows[child],(900902,counts+(0,)*(8-len(counts))))
        for qid in done:self.assertTrue(packet[offset+qid//8] & (1 << (qid%8)))

    def parent_reward_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,60)
        self.fail(lambda:flow.submit(27075,-1))
        packets = flow.submit(27075)
        self.no_accept(packets)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],27086)
        self.assertNotIn(REPORT,after.story_opening)
        self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(after.items,before.items)
        self.assertEqual(after.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27075,-1))
        saved = copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.assertEqual(flow.store.state.actor_experience,saved.actor_experience)
        self.unchanged(lambda:flow.submit(27075,-1))

    def test_formal_original_dialogues_reverse_first_group_atomic_goals_deliveries_and_reward(self):
        flow = self.flow
        for qid in CHILDREN:
            self.unchanged(lambda qid=qid:flow.submit(qid,-1))
            self.unchanged(lambda qid=qid:flow.send(q.ACCEPT_REQ,struct.pack('>IB',qid,0)))
        self.unchanged(lambda:flow.submit(27075,-1))
        self.unchanged(lambda:self.raw_talk(27077,3,417))
        self.unchanged(lambda:self.raw_talk(27078,4,416))
        before = copy.deepcopy(flow.store.state)
        for child,indices in zip(CHILDREN,((2,1,0),(3,),(4,))):
            for index in indices:
                self.unchanged(lambda child=child,index=index:flow.talk(child,-1,INSTANCES[index]))
                self.unchanged(lambda child=child,index=index:self.raw_talk(child,index,416 if index!=4 else 418))
                self.fail(lambda child=child,index=index:self.talk(child,index))
                packets = self.talk(child,index)
                local = INDICES[CHILDREN.index(child)].index(index)
                self.assertIn(q.build_events([(1,(child,local,1,None))]),packets)
                self.unchanged(lambda child=child,index=index:self.talk(child,index))
            self.fail(lambda child=child:flow.submit(child,-1))
            packets = flow.submit(child)
            self.no_accept(packets)
            prior = CHILDREN.index(child)+1
            self.snapshot(packets,CHILDREN[prior] if prior<3 else None,done=CHILDREN[:prior])
            self.unchanged(lambda child=child:flow.submit(child,-1))
            for attr in ('items','equipped','wallets','actor_experience','travel'):
                self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
            self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_reward_once()

    def test_all_32_old_states_keep_future_facts_without_redo_and_consume_after_success(self):
        flow = self.flow
        for bits in range(32):
            with self.subTest(bits=bits):
                self.resume(bits)
                assets = copy.deepcopy(flow.store.state)
                while flow.store.state.story_opening['quest'] in CHILDREN:
                    row = flow.store.state.story_opening
                    child = row['quest']
                    old_carry = row.get(CARRY,0)
                    self.unchanged(lambda:flow.submit(27075,-1))
                    for local,index in enumerate(INDICES[CHILDREN.index(child)]):
                        if row['bits']&(1<<local):self.unchanged(lambda child=child,index=index:self.talk(child,index))
                        else:
                            self.unchanged(lambda child=child:flow.submit(child,-1))
                            self.talk(child,index)
                    self.fail(lambda child=child:flow.submit(child,-1))
                    self.assertEqual(flow.store.state.story_opening.get(CARRY,0),old_carry)
                    packets = flow.submit(child)
                    self.no_accept(packets)
                    after = flow.store.state.story_opening
                    if child!=27078:
                        self.assertEqual((after['quest'],after['bits'],after.get(CARRY,0)),
                            (CHILDREN[CHILDREN.index(child)+1],old_carry&1,old_carry>>1))
                        self.assertEqual(CARRY in after,bool(old_carry>>1))
                    else:self.assertIs(after[REPORT],True)
                    for attr in ('items','equipped','wallets','actor_experience','travel'):
                        self.assertEqual(getattr(flow.store.state,attr),getattr(assets,attr))
                    self.assertEqual(after['receipt'],assets.story_opening['receipt'])
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.parent_reward_once()

    def test_predecessor_empty_parent_and_bad_entry_lock_without_write(self):
        flow = self.flow
        self.resume(0,27070,tangmen_27070_reported=True)
        for child in (*CHILDREN,27075):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
        self.unchanged(lambda:self.raw_talk(27076,0,418))
        packets = flow.submit(27070)
        self.no_accept(packets)
        self.snapshot(packets,27076)
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(27075)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(27075,-1))
        self.resume(31)
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',27075,0,1)))
        # entry=1包含完整Q参数和mask；只测业务入口拒绝，不破坏原codec。
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBQI',27075,1,0,0)))
        self.parent_reward_once()


if __name__=='__main__':
    unittest.main()
