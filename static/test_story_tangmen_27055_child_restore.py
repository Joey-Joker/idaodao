"""27055五原子：原字节、8320态和真实Session/隔离Store；不回放前章。"""
import ast
import copy
from dataclasses import replace
import hashlib
import html
from itertools import product
import json
from math import prod
from pathlib import Path
import re
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as main

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_tangmen_27055_child_restore'
CARRY = 'tangmen_27055_carry'
REPORT = 'tangmen_27055_reported'
CHILDREN = (27056,27057,27058,27059,27063)
RADICES = (2,2,520,2,2)
SAMPLES = (0,1,2,3,4,7,2075,2079,2080,2083,4159,4160,4163,6235,6239,8313,8315,8317,8318,8319)


def progress(qid,bits=0,**fields):
    path = main.story_path(qid,4)
    return dict(quest=qid,since=1700000000,bits=bits,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


def expected_legacy(old):
    counts = [(old['bits']//w)%r for w,r in zip((1,2,4,52,520,2080,4160),(2,2,13,10,4,2,2))]
    groups = (counts[1],counts[0],counts[2]+13*counts[3]+130*counts[4],counts[6],counts[5])
    index = next((i for i,(c,r) in enumerate(zip(groups,RADICES)) if c<r-1),5)
    if index==5:return dict(old,bits=0,**{REPORT:True})
    row = dict(old,quest=CHILDREN[index],bits=groups[index])
    tail = sum(c*prod(RADICES[index+1:j]) for j,c in enumerate(groups[index+1:],index+1))
    if tail:row[CARRY]=tail
    return row


class Tangmen27055SourceTests(unittest.TestCase):
    def test_thirteen_exact_ranges_order_indices_events_accept_and_only_parent_reward(self):
        source = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        spans = [r for r in source['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27055]
        self.assertEqual(len(spans),13)
        nodes,raw_nodes = {},{}
        with Path(source['source_evidence']['table']).open('rb') as stream:
            for span in spans:
                stream.seek(span['offset'])
                raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                raw_nodes[span['kind'],span['identity']] = raw
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_27055.bin').read_bytes())
        parent = nodes['parent',27055]
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(v.attrib['v']) for v in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[27040])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        for child,indices in zip(CHILDREN,([1],[0],[2,3,4],[6],[5])):
            node = nodes['child',child]
            self.assertEqual([int(v.attrib['v']) for v in node.findall('vecRequestIndex/vecRequestIndex')],indices)
            attributes = source['children'][str(child)]['source_child']['attributes']
            self.assertEqual(node.attrib,{k:v.replace('\r\n',' ').replace('\n',' ').replace('\t',' ') for k,v in attributes.items()})
            opening = raw_nodes['child',child].decode('utf8').split('>',1)[0]
            for key in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent'):
                self.assertEqual(html.unescape(re.search(r'\b'+key+r'''=(["'])(.*?)\1''',opening,re.S)[2]),attributes[key])
            self.assertEqual(main.SCHOOLS[4]['stages'][str(child)],source['candidate_school_stages_patch'][str(child)])
            self.assertNotIn(child,main.PAID)
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.BY_QUEST)
            self.assertNotIn(child,main.EVENT_END)
            expected = [q.build_result(q.ACCEPT_RSP,child,0)] if child in (27058,27059) else []
            self.assertEqual(main.acceptance_presentations(child),expected)
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                                 (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
                self.assertEqual((original['finishEvent'],original['q_finishEvent']),('',''))
                self.assertNotIn('after',target)
        self.assertTrue(nodes['child',27056].attrib['finishEvent'].startswith('AddNpcTalkTime(10116017,'))
        self.assertEqual(nodes['child',27057].attrib['finishEvent'],'ShowNoviceGuideTip(5004)')
        self.assertIn('AddNpcTalkTime(10116083,',nodes['child',27059].attrib['finishEvent'])
        self.assertEqual((parent.attrib['nMoneyReward'],parent.attrib['nExpReward'],parent.attrib['nExpMaxLevel']),('70','120','30'))
        self.assertEqual(main.REWARDS[27055],dict(silver=70,experience=120,exp_max_level=30,goods=[]))
        self.assertEqual(main.STAGES[27055],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[27055],[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[27055],REPORT)
        self.assertEqual([main.SCHOOL_RADICES[c] for c in CHILDREN],[(2,),(2,),(13,10,4),(2,),(2,)])
        self.assertEqual(main.TALKS[27057],{0:(10116017,13)})
        self.assertEqual(main.TALKS[27063],{5:(10116018,14)})
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27040):path.index(27061)+1],(27040,*CHILDREN,27055,27061))
        self.assertEqual(main.acceptance_presentations(27055),[])

    def test_all_8320_legacy_combinations_preserve_every_future_fact_and_receipt(self):
        seen = set()
        for counts in product(range(2),range(2),range(13),range(10),range(4),range(2),range(2)):
            bits = sum(c*w for c,w in zip(counts,(1,2,4,52,520,2080,4160)))
            old = progress(27055,bits)
            before = copy.deepcopy(old)
            restored = main.restore_saved_story(old)
            self.assertEqual(old,before)
            self.assertEqual(restored,expected_legacy(old),(bits,counts))
            main.validate(restored)
            self.assertEqual(main.restore_saved_story(restored),restored)
            self.assertEqual(main.restore_saved_story(json.loads(json.dumps(restored))),restored)
            self.assertEqual((restored['since'],restored['receipt']),(old['since'],old['receipt']))
            index = CHILDREN.index(restored['quest']) if restored['quest'] in CHILDREN else 5
            recovered = [r-1 for r in RADICES[:index]]
            if index<5:
                recovered.append(restored['bits'])
                tail = restored.get(CARRY,0)
                self.assertEqual(CARRY in restored,tail!=0)
                for radix in RADICES[index+1:]:
                    tail,count = divmod(tail,radix)
                    recovered.append(count)
                self.assertEqual(tail,0)
            a,t,k,b,u = recovered
            self.assertEqual((t,a,k%13,k//13%10,k//130,u,b),counts)
            seen.add(bits)
        self.assertEqual(seen,set(range(8320)))

    def test_invalid_old_bits_carry_owner_type_report_and_all_child_bits_boundaries(self):
        for bits in (-1,8320,8321,True,False,None,'1',1.0):
            row = progress(27055,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        limits = {27056:4160,27057:2080,27058:4,27059:2}
        for child in (27040,*CHILDREN,27055,27061,27141):
            for carry in (-1,0,1,2,3,4,2079,2080,4159,4160,True,False,None,'1',1.0):
                row = progress(child,**{CARRY:carry})
                if child in limits and type(carry) is int and 0<carry<limits[child]:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
            for flag in (False,0,1,None,'true',True):
                row = progress(child,**{REPORT:flag})
                if child==27055 and flag is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(main.restore_saved_story(row))
        for child,radix in zip(CHILDREN,RADICES):
            for bits in range(radix):
                row = progress(child,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(progress(child,radix))
        row = progress(27055,8319,**{CARRY:1})
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):main.validate(row)

    def test_three_kill_targets_are_unordered_and_not_credited_in_other_children(self):
        for order in ((0,1,2),(2,1,0),(1,0,2)):
            row = progress(27058)
            for index in order:
                target = main.SCHOOL_TARGETS[27058][index]
                point = next(p for p,v in main.STORY_MOBS[10005].items() if v[0]==target['target'])
                for _ in range(target['second']):main.credit_school_kill(row,10005,point,target['target'])
            self.assertEqual(main.school_counts(27058,row['bits']),[12,9,3])
            self.assertEqual(main.active_story_groups(row,10005),set())
            before = copy.deepcopy(row)
            main.credit_school_kill(row,10005,point,target['target'])
            self.assertEqual(row,before)
        for child in (27056,27057,27059,27063,27055):
            row = progress(child,**({REPORT:True} if child==27055 else {}))
            before = copy.deepcopy(row)
            main.credit_school_kill(row,10005,point,target['target'])
            self.assertEqual(row,before)
        row = progress(27058,518,**{CARRY:3})
        point = next(p for p,v in main.STORY_MOBS[10005].items() if v[0]==20116006)
        before = copy.deepcopy(row)
        main.credit_school_kill(row,10004,point,20116006)
        main.credit_school_kill(row,10005,point,20116008)
        self.assertEqual(row,before)

    def test_original_area_bytes_supply_1300_and_2000_radii_without_new_height_gate(self):
        geometry = json.loads((ROOT/'static/identity/fishing_geometry_catalog.json').read_text('utf8'))
        source, = (s for s in geometry['sources'] if s['map_id']==10005)
        raw = (ROOT/'static/identity'/source['file']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),source['sha256'])
        tree = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        for child,area,instance,radius in ((27056,80003,300003,1300),(27059,80002,300002,2000)):
            node, = (n for n in tree.iter('m_vecArea') if n.attrib.get('AreaID')==str(area))
            target, = main.SCHOOL_TARGETS[child]
            self.assertEqual((node.attrib['LRange'],node.attrib['InstanceID'],node.attrib['AlignedLayer'],node.attrib['EnableRH']),
                             (str(radius),str(instance),'0','false'))
            self.assertEqual((target['x'],target['y']),(int(node.attrib['PosX']),int(node.attrib['PosY'])))
            self.assertNotIn('height_bounds',target)
            self.assertFalse(main.area_catalog().contains(10005,area,(target['x']+radius,target['y'],1)))
            self.assertTrue(main.area_catalog().contains(10005,area,(target['x']+radius-1,target['y'],1)))

    def test_all_6246_carry_values_wait_for_successful_preceding_delivery(self):
        actor = 0x10000034fa031
        for child,limit,full,radix in ((27056,4160,1,2),(27057,2080,1,520),(27058,4,519,2),(27059,2,1,2)):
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
                store._commit.side_effect = OSError('27055 carry commit failure')
                with patch('achievement_events.record'):packets = service.handle(q.COMMIT_REQ,wire)
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertNotIn(q.build_result(q.ACCEPT_RSP,following,0),packets)
                store._commit.side_effect = commit
                with patch('achievement_events.record'):packets = service.handle(q.COMMIT_REQ,wire)
                tail,count = divmod(carry,radix)
                self.assertEqual((store.state.story_opening['quest'],store.state.story_opening['bits'],store.state.story_opening.get(CARRY,0)),
                                 (following,count,tail))
                self.assertEqual(CARRY in store.state.story_opening,tail!=0)
                expected = [q.build_result(q.ACCEPT_RSP,following,0)] if following in (27058,27059) else []
                self.assertEqual([p for p in packets if len(p)>=8 and int.from_bytes(p[4:8],'big')==q.ACCEPT_RSP],expected)
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])

    def test_patch_scope_preserves_all_parallel_routes_and_untouched_source(self):
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        candidate = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        for key in ('27055',*map(str,CHILDREN)):
            if key in old['4']['stages']:candidate['4']['stages'][key]=old['4']['stages'][key]
            else:candidate['4']['stages'].pop(key)
        self.assertEqual(candidate,old)
        for parent,children in ((27140,(27141,27142,27143,27144)),(27060,(27061,27062,27066)),
                                (27100,(27101,27102,27103)),(39625,(39725,39726)),(39622,(39724,))):
            self.assertEqual(main.STAGES[parent],children)
        baseline = ast.parse((OUT/'baseline/story_opening.py').read_text('utf8'))
        changed = ast.parse((OUT/'candidate/story_opening.py').read_text('utf8'))
        class Remove27055(ast.NodeTransformer):
            def visit_Assign(self,node):
                if any(isinstance(t,ast.Name) and t.id=='CHAPTER_REPORT_FIELDS' for t in node.targets):
                    pairs = [(k,v) for k,v in zip(node.value.keys,node.value.values) if k.value!=27055]
                    node.value.keys,node.value.values = map(list,zip(*pairs))
                if any(isinstance(t,ast.Name) and t.id=='PRESENTATION_ON_ACCEPT' for t in node.targets):
                    node.value.elts = [e for e in node.value.elts if e.value not in (27058,27059)]
                return self.generic_visit(node)
            def visit_If(self,node):
                text = ast.unparse(node.test)
                if CARRY in text or text=='qid in (27056, 27057, 27058, 27059)':return None
                if "row['quest'] == 27055" in text and REPORT in text:return None
                return self.generic_visit(node)
        self.assertEqual(ast.dump(Remove27055().visit(changed)),ast.dump(baseline))
        for child in (27061,27065,27141,27155):
            row = progress(child)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({*CHILDREN,27055}<=main.rows(row,10,row['since'])[1])


class Tangmen27055StoreTests(unittest.TestCase):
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
        state.story_opening = progress(27056)
        state.travel['location'] = dict(main.SCHOOLS[4]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        store = self.open_store()
        store._commit(copy.deepcopy(store.state))
        self.template = json.loads(self.path.read_bytes())
        self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,
            initial_wallets=dict(coin=123,bound_silver=25),wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(27055,bits)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_projection_boundaries_cold_decode_persist_reload_without_extra_write(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=expected_legacy(progress(27055,bits)))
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

    def test_migration_save_failure_keeps_live_state_disk_and_assets_then_retries(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                loaded = self.open_store()
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27055 migration failure')):
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_legacy_states_reject_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,8320,True,False,None,'1',1.0):
            raw = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27055SessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests
        from native_dungeon_runtime import MAPS,POLICY
        from gm_online_level import OnlineLevel
        self.flow = OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        root = self.flow.fixture.root
        self.assertTrue(root.is_relative_to(OUT))
        (root/'offline_dungeon_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))))
        (root/'offline_world_mob_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')))
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.start(4)
        OnlineLevel(self.flow.session)(self.flow.session.active[2],self.flow.session.role,dict(action='set_level',level=10),'d'*32)
        self.flow.role = self.flow.session.role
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

    def resume(self,bits,qid=27055,**fields):
        # 导入明确标记的隔离旧检查点，不声称本轮实玩前章/这些旧计数。
        doc = copy.deepcopy(self.template)
        doc['story_opening'] = progress(qid,bits,**fields)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(self.flow.store.state.story_opening,main.restore_saved_story(doc['story_opening']))
        self.no_accept(packets)
        return packets

    def no_accept(self,packets):
        for child in (*CHILDREN,27055):self.assertNotIn(q.build_result(q.ACCEPT_RSP,child,0),packets)

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:packets = action()
        write.assert_not_called()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.no_accept(packets)
        return packets

    def atomic_failure(self,action,error=None):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27055 atomic failure')) as write:
            if error:
                with self.assertRaises(error):action()
                packets = []
            else:packets = action()
        write.assert_called_once()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        self.no_accept(packets)
        return packets

    def area(self,child,dx=0,layer=0,z=1):
        target, = main.SCHOOL_TARGETS[child]
        with self.flow.area_sample(target['x']+dx,target['y'],z,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def goal(self,child):
        if child in (27056,27059):return self.area(child)
        if child==27057:return self.flow.talk(child,0,13)
        if child==27063:return self.flow.talk(child,5,14)
        raise AssertionError('击杀必须走正式战斗')

    def snapshot(self,packets,child=None,counts=(),done=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = header[1],header[6:]
            offset += 75
        self.assertEqual(rows[27055],(902,tuple(int(c in done) for c in CHILDREN)+(0,)*3))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(900902,(*counts,*([0]*(8-len(counts))))))
        for child in done:self.assertTrue(packet[offset+child//8] & (1 << (child%8)))

    def submit_child(self,child,counts=()):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.atomic_failure(lambda:flow.submit(child,-1))
        packets = flow.submit(child)
        index = CHILDREN.index(child)
        following = CHILDREN[index+1] if index<4 else None
        self.snapshot(packets,following,counts,CHILDREN[:index+1])
        expected = [q.build_result(q.ACCEPT_RSP,following,0)] if following in (27058,27059) else []
        self.assertEqual([p for p in packets if int.from_bytes(p[4:8],'big')==q.ACCEPT_RSP],expected)
        for attr in ('wallets','actor_experience','items','equipped'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        return packets

    def parent_reward_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        main.actor_experience_state.credit(expected,flow.session.role,120)
        self.atomic_failure(lambda:flow.submit(27055,-1))
        packets = flow.submit(27055)
        self.assertIn(q.build_result(q.ACCEPT_RSP,27061,0),packets)
        after = flow.store.state
        self.assertEqual(after.story_opening['quest'],27061)
        for field in (CARRY,REPORT):self.assertNotIn(field,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+70)
        self.assertEqual(after.actor_experience,expected.actor_experience)
        self.assertEqual(after.items,before.items)
        self.assertEqual(after.equipped,before.equipped)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(27055,-1))
        saved = copy.deepcopy(after)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,saved.story_opening)
        self.assertEqual(flow.store.state.wallets,saved.wallets)
        self.assertEqual(flow.store.state.actor_experience,saved.actor_experience)
        self.unchanged(lambda:flow.submit(27055,-1))

    def test_formal_regions_dialogues_all_three_kills_accept_delivery_and_reward(self):
        flow = self.flow
        self.resume(0,27040,tangmen_reported=True)
        packets = flow.submit(27040)
        self.no_accept(packets)
        self.snapshot(packets,27056,(0,))
        for child in CHILDREN:
            self.unchanged(lambda:flow.submit(27055,-1))
            self.unchanged(lambda child=child:flow.submit(child,-1))
            if child==27058:
                from collections import Counter
                self.assertEqual(Counter(main.STORY_MOBS[10005][p][0] for p in main.active_story_groups(flow.store.state.story_opening,10005)),
                                 {20116006:64,20116007:48,20116008:16})
                for target in reversed(main.SCHOOL_TARGETS[child]):
                    flow.defeat_school_group(child,target,attempts=160)
                self.assertEqual(main.school_counts(child,flow.store.state.story_opening['bits']),[12,9,3])
                self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10005),set())
                self.flow.session.calendar.force_quick.story.poll()
            elif child in (27056,27059):
                radius = 1300 if child==27056 else 2000
                self.unchanged(lambda:self.area(child,dx=radius))
                self.unchanged(lambda:self.area(child,layer=1))
                with patch.object(flow.session.npcs,'map_id',10004):self.unchanged(lambda:self.area(child))
                self.atomic_failure(lambda:self.area(child),OSError)
                packets = self.area(child,dx=radius-1)
                self.assertIn(q.build_events([(1,(child,0,1,None))]),packets)
                self.unchanged(lambda:self.area(child))
            else:
                index,slot = (0,13) if child==27057 else (5,14)
                self.unchanged(lambda:flow.talk(child,1-index,slot))
                self.atomic_failure(lambda:self.goal(child))
                packets = self.goal(child)
                self.assertIn(q.build_events([(1,(child,0,1,None))]),packets)
                self.unchanged(lambda:self.goal(child))
            following = CHILDREN[CHILDREN.index(child)+1] if child!=27063 else None
            next_counts = (0,0,0) if following==27058 else (0,) if following else ()
            self.submit_child(child,next_counts)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.parent_reward_once()

    def test_partial_future_counts_survive_failure_reload_then_completed_tails_need_no_redo(self):
        flow = self.flow
        self.resume(8313)  # 区域1未做；唐青影已谈，击杀11/9/3，后区域和唐翔已完成。
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening[CARRY]),(27056,4157))
        self.goal(27056)
        self.atomic_failure(lambda:flow.submit(27056,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening[CARRY],4157)
        self.submit_child(27056,(1,))
        self.assertEqual(flow.store.state.story_opening[CARRY],2078)
        flow.session.npcs.talking = None
        flow.session.npcs.visible.clear()
        self.unchanged(lambda:flow.submit(27055,-1))
        self.submit_child(27057,(11,9,3))
        self.assertEqual(flow.store.state.story_opening[CARRY],3)
        self.reload()
        self.assertEqual(main.school_counts(27058,flow.store.state.story_opening['bits']),[11,9,3])
        self.unchanged(lambda:flow.submit(27058,-1))
        flow.defeat_school_group(27058,main.SCHOOL_TARGETS[27058][0],attempts=160)
        self.submit_child(27058,(1,))
        self.assertEqual(flow.store.state.story_opening[CARRY],1)
        flow.session.npcs.talking = None
        flow.session.npcs.visible.clear()
        # 两个目标已在旧档完成；不重入区域，也不重触NPC，直接交付。
        self.submit_child(27059,(1,))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.submit_child(27063)
        self.parent_reward_once()

    def test_predecessor_empty_parent_report_all_done_and_replay_locks(self):
        flow = self.flow
        self.resume(0,27040,tangmen_reported=True)
        for child in (*CHILDREN,27055):
            self.unchanged(lambda child=child:flow.submit(child,-1))
            self.unchanged(lambda child=child:flow.send(q.ACCEPT_REQ,struct.pack('>IB',child,0)))
        self.resume(0)
        for child in CHILDREN[1:]:self.unchanged(lambda child=child:flow.submit(child,-1))
        state = copy.deepcopy(flow.store.state)
        state.story_opening = progress(27055)
        flow.store._commit(state)
        self.unchanged(lambda:flow.submit(27055,-1))
        self.resume(8319)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',27055,0,1)))
        self.parent_reward_once()

    def test_real_skill_lethal_save_failure_rolls_back_each_kill_kind_and_retries(self):
        import native_purchase_store
        import random
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        from static.world_mobs.test_world_mob_runtime import Terrain,Clock,request
        flow = self.flow
        spell = (ROOTS|DIRECT_ONLY)[4]
        for target in reversed(main.SCHOOL_TARGETS[27058]):
            local = main.SCHOOL_TARGETS[27058].index(target)
            # 每类单独导入合法旧边界，只差本类一次，避免原范围技能附带另一类死亡。
            self.resume(8319-(4,52,520)[local])
            expected = [12,9,3]
            expected[local] -= 1
            self.assertEqual(main.school_counts(27058,flow.store.state.story_opening['bits']),expected)
            mobs,skills = flow.session.world_mobs,flow.session.active[0]
            mobs.terrain,mobs.clock,mobs.rng = Terrain(),Clock(),random.Random(0)
            mobs.test_events = []
            mobs.emit = lambda event,**details:mobs.test_events.append((event,details))
            terrain,clock = mobs.terrain,mobs.clock
            observed = []
            original = native_purchase_store._replace_purchase_bytes
            def fail_lethal(path,data):
                if Path(path)==flow.store.path:
                    proposed = json.loads(data)
                    if (proposed['story_opening']['quest']==27058
                            and main.school_counts(27058,proposed['story_opening']['bits'])[local]
                            >main.school_counts(27058,flow.store.state.story_opening['bits'])[local]):
                        mobs = flow.session.world_mobs
                        observed.append(dict(live=flow.store.state,before=copy.deepcopy(flow.store.state),
                            raw=flow.store.path.read_bytes(),world=copy.deepcopy(mobs.state),
                            entries={k:(e['hp'],e['alive']) for k,e in mobs.entries.items()},
                            proposed=proposed['story_opening']))
                        raise OSError('27055 lethal save failure')
                return original(path,data)
            active = main.active_story_groups(flow.store.state.story_opening,10005)
            point = next(p for p in mobs.points.values() if p['point_id'] in active and p['template_id']==target['target'])
            clock.now += 3
            terrain.pos = point['x']-40,point['y'],1000,point['layer']
            mobs.poll_replies()
            if mobs.pending:
                terrain.complete()
                mobs.poll_replies()
            actor = mobs.entries[str(point['point_id'])]['actor']
            self.assertIn(actor,mobs.visible)
            with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_lethal):
                with patch.object(skills,'clock',clock),patch.object(skills.entry_skills,'clock',clock):
                    for attempt in range(160):
                        clock.now += 3
                        wire = request(spell,40000+target['index']*1000+attempt,actor,actor=flow.role['actor_id'])
                        flow.session.handle_request(0x172,wire)
                        if observed:break
                        for _ in range(12):
                            clock.now += .1
                            mobs.accepted(skills.poll_replies())
                            if observed:break
                        if observed:break
            self.assertTrue(observed,'未到达真实技能致死持久化边界')
            before = observed[0]
            self.assertIs(flow.store.state,before['live'])
            self.assertEqual(flow.store.state,before['before'])
            self.assertEqual(flow.store.path.read_bytes(),before['raw'])
            self.assertEqual(flow.session.world_mobs.state,before['world'])
            self.assertEqual({k:(e['hp'],e['alive']) for k,e in flow.session.world_mobs.entries.items()},before['entries'])
            self.assertEqual(main.school_counts(27058,before['proposed']['bits'])[local],target['second'])
            self.assertTrue(any(event=='career_description_phase_exception' and details.get('retry')
                                and details.get('store_unchanged') for event,details in mobs.test_events))
            flow.defeat_school_group(27058,target,attempts=160)
            self.assertEqual(flow.store.state.story_opening[CARRY],3)
        self.assertEqual(main.school_counts(27058,flow.store.state.story_opening['bits']),[12,9,3])
        self.submit_child(27058,(1,))


if __name__=='__main__':unittest.main()
