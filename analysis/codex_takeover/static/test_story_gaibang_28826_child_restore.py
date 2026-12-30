"""28826原子序、512旧状态与隔离Session检查点续链；不冒充fresh chain。"""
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

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'tmp/story_gaibang_28826_child_restore'
CHILDREN = (28895,28896)
CARRY = 'gaibang_28826_carry'
REPORT = 'gaibang_28826_reported'

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[3]
    return dict(quest=qid,bits=bits,since=1700000000,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)

def expected(old):
    area,elite,novice = old['bits']%2,old['bits']//2%16,old['bits']//32
    if (area,elite,novice)==(1,15,15):return dict(old,bits=0,**{REPORT:True})
    if area:return dict(old,quest=28896,bits=elite+16*novice)
    row = dict(old,quest=28895,bits=0)
    if elite or novice:row[CARRY] = elite+16*novice
    return row

class Gaibang28826SourceTests(unittest.TestCase):
    def test_six_exact_original_ranges_child_order_dialogue_and_parent_reward(self):
        evidence = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        self.assertEqual(len(evidence['verified_exact_byte_ranges']),6)
        nodes = {}
        with Path(evidence['table']).open('rb') as stream:
            for span in evidence['verified_exact_byte_ranges']:
                stream.seek(span['offset']);raw = stream.read(span['end_offset']-span['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),span['sha256'])
                nodes[span['kind'],span['identity']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
                if span['kind']=='parent':self.assertEqual(raw,(OUT/'source_28826.bin').read_bytes())
        parent = nodes['parent',28826]
        self.assertEqual(main.STAGES.get(28826),CHILDREN)
        self.assertEqual([int(c.attrib['nID']) for c in parent.findall('vecQiaoduan/vecQiaoduan')],list(CHILDREN))
        self.assertEqual([int(n.attrib['v']) for n in parent.findall('dwForwardQuestsIdArray/dwForwardQuestsIdArray')],[28825])
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        for child,indices in ((28895,[0]),(28896,[1,2])):
            node = nodes['child',child]
            self.assertEqual([int(n.attrib['v']) for n in node.findall('vecRequestIndex/vecRequestIndex')],indices)
            self.assertEqual([node.attrib[k] for k in ('q_acceptEvent','finishEvent','q_finishEvent')],['']*3)
            self.assertEqual(main.SCHOOLS[3]['stages'][str(child)],evidence['candidate_stages'][str(child)])
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901003,10003))
            for target in main.SCHOOL_TARGETS[child]:
                original = nodes['request',target['index']].attrib
                self.assertEqual((target['kind'],target['target'],target['second']),
                    (original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
                self.assertEqual((original['finishEvent'],original['q_finishEvent']),('',''))
                self.assertNotIn('after',target)
            for registry in (main.PAID,main.REWARDS,main.BY_QUEST,main.EVENT_END):self.assertNotIn(child,registry)
        self.assertEqual(nodes['child',28895].attrib['acceptEvent'],'')
        self.assertEqual(nodes['child',28896].attrib['acceptEvent'],
            'AddSelfTalkTime("青竹帮守卫重重，看来只能硬闯了！",3,4,"voice_WJgaibangrenwu_a-16")')
        self.assertEqual(main.acceptance_presentations(28896),[q.build_result(q.ACCEPT_RSP,28896,0)])
        for stage in (28895,28826):self.assertEqual(main.acceptance_presentations(stage),[])
        self.assertEqual(main.SCHOOL_RADICES[28895],(2,));self.assertEqual(main.SCHOOL_RADICES[28896],(16,16))
        self.assertEqual(main.SCHOOL_TARGETS[28826],[])
        self.assertEqual(main.REWARDS[28826],dict(silver=70,experience=100,exp_max_level=30,goods=[
            dict(career=3,kind='skill',id=13115001,count=0,bound=False),
            dict(career=None,kind='equip',id=6015023,count=1,bound=True)]))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[70,100,30])
        goods = [n.attrib for n in parent.findall('regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual([(r['dwItemReward'],r['nItemRewardCount'],r['bBinding']) for r in goods],
            [('13115001','0','false'),('6015023','1','true')])

    def test_all_512_old_states_lossless_pure_idempotent_and_snapshot_masks(self):
        for bits in range(512):
            old = progress(28826,bits);before = copy.deepcopy(old)
            row = main.restore_saved_story(old)
            self.assertEqual(row,expected(old),bits);self.assertEqual(old,before)
            main.validate(row);self.assertEqual(main.restore_saved_story(json.loads(json.dumps(row))),row)
            self.assertEqual((row['since'],row['receipt']),(old['since'],old['receipt']))
            recovered = 2*row.get(CARRY,0) if row['quest']==28895 else 1+2*row['bits'] if row['quest']==28896 else 511
            self.assertEqual(recovered,bits)
            held,done = main.rows(row,1,row['since']);prior = (*CHILDREN,28826).index(row['quest'])
            self.assertEqual(next(r for r in held if r.quest_id==28826).counters,(1,)*prior+(0,)*(8-prior))
            self.assertEqual(set(CHILDREN)&done,set(CHILDREN[:prior]))
            for entry in held:self.assertEqual((entry.accept_time,entry.accept_stamp),(old['since'],old['since']))

    def test_invalid_old_states_reserved_fields_and_child_counts_rejected(self):
        for bits in (-1,512,True,False,1.0,'1',None):
            old = progress(28826,bits);self.assertEqual(main.restore_saved_story(old),old)
            with self.assertRaises(ValueError):main.validate(old)
        for owner in (28825,28895,28896,28826,28827):
            for carry in (-1,0,1,15,16,254,255,256,True,False,1.0,'1',None):
                row = progress(owner,**{CARRY:carry})
                if owner==28895 and type(carry) is int and 0<carry<256:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for qid,limit in ((28895,2),(28896,256)):
            for bits in (-1,limit,True,False,1.0):
                with self.assertRaises(ValueError):main.validate(progress(qid,bits))
        for row in (progress(28826,**{REPORT:False}),progress(28826,1,**{REPORT:True}),
                    progress(28895,**{REPORT:True}),progress(28896,**{REPORT:True}),progress(28826,2,**{CARRY:1})):
            with self.assertRaises(ValueError):main.validate(row)

    def test_original_area_native_float32_edges_kill_order_and_frozen_delta(self):
        from identity_fishing_regions import contains_row
        evidence = json.loads((OUT/'source_evidence.json').read_text('utf8'));area = evidence['area_source']
        self.assertEqual(hashlib.sha256(Path(area['path']).read_bytes()).hexdigest(),area['sha256'])
        target, = main.SCHOOL_TARGETS[28895];raw = area['attributes']
        self.assertEqual(target['region'],dict(shape=raw['AreaType'],x=int(raw['PosX']),y=int(raw['PosY']),radius=int(float(raw['LRange']))))
        self.assertEqual(target['layer'],int(raw['AlignedLayer']))
        for dx,inside in ((12490.75,True),(12491,False),(12491.1,False),(-12491,False)):
            self.assertIs(contains_row(target['region'],(87720+dx,69658,-99999)),inside)
        for order in ((0,1),(1,0)):
            row = progress(28896);counts = [0,0]
            for index in order:
                target = main.SCHOOL_TARGETS[28896][index]
                point = next(k for k,v in main.STORY_MOBS[10003].items() if v[0]==target['target'])
                main.credit_school_kill(row,10003,point,target['target']);counts[index]+=1
                self.assertEqual(main.school_counts(28896,row['bits']),counts)
            before = copy.deepcopy(row)
            for map_id,point,template in ((10010,point,target['target']),(10003,point,20117001)):
                main.credit_school_kill(row,map_id,point,template);self.assertEqual(row,before)
        text = (OUT/'candidate/story_opening.py').read_text('utf8')
        for edit in reversed(json.loads((OUT/'code_edits.json').read_text('utf8'))):
            self.assertEqual(text.count(edit['new_text']),1)
            text = text.replace(edit['new_text'],edit['old_text'],1)
        self.assertEqual(text,(OUT/'baseline/story_opening.py').read_text('utf8'))
        a = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        b = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        b['3']['stages']['28826'] = a['3']['stages']['28826']
        for child in CHILDREN:b['3']['stages'].pop(str(child))
        self.assertEqual(a,b)
        for name in ('story_opening.py','static/story_school_openings.json'):
            baseline = (OUT/'baseline'/name).read_bytes();candidate = (OUT/'candidate'/name).read_bytes()
            self.assertEqual(candidate.count(b'\r\n'),candidate.count(b'\n') if b'\r\n' in baseline else 0)
        for path,digest in evidence['frozen_prior_sha256'].items():
            if '/candidate/' in Path(path).as_posix() or Path(path).name=='precise_patch.json':
                self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),digest)
        for qid in (28827,28830):
            row = progress(qid);self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({28826,*CHILDREN}<=main.rows(row,1,row['since'])[1])

class Gaibang28826StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        self.tmp = tempfile.TemporaryDirectory(dir=OUT);self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'purchase.json';self.store_type = PurchaseStore
        self.policies = {100:ItemPolicy('normal',10)}
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)]);state = copy.deepcopy(store.state)
        state.story_opening = main.restore_saved_story(progress(28826))
        state.travel['location'] = dict(main.SCHOOLS[3]['destination']);state.travel['history']['b'*64] = 'complete'
        store._commit(state);store = self.open_store();store._commit(copy.deepcopy(store.state))
        self.template = json.loads(self.path.read_bytes());self.assets = copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,0x10000034fa031,self.policies,initial_wallets=dict(coin=123,bound_silver=25),
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy(self,bits,**fields):
        doc = copy.deepcopy(self.template);doc['story_opening'] = progress(28826,bits,**fields)
        self.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes(),doc['story_opening']

    def test_all_512_cold_states_read_without_write_persist_idempotently_and_preserve_full_assets(self):
        for bits in range(512):
            with self.subTest(bits=bits):
                raw,old = self.legacy(bits);wanted = replace(self.assets,story_opening=expected(old))
                with patch('native_purchase_store._replace_purchase_bytes') as write:loaded = self.open_store()
                write.assert_not_called();self.assertEqual(loaded.state,wanted);self.assertEqual(self.path.read_bytes(),raw)
                loaded._commit(copy.deepcopy(loaded.state));disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],wanted.story_opening)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                    {k:v for k,v in self.template.items() if k!='story_opening'})
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    cold = self.open_store();cold._commit(copy.deepcopy(cold.state))
                write.assert_not_called();self.assertEqual(cold.state,wanted)

    def test_16_actual_replace_failures_preserve_memory_disk_assets_then_retry(self):
        for bits in (area+2*tail for tail in (0,1,15,16,127,240,254,255) for area in (0,1)):
            with self.subTest(bits=bits):
                raw,_ = self.legacy(bits);loaded = self.open_store();live = loaded.state;before = copy.deepcopy(live)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28826 migration failure')) as write:
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                write.assert_called_once();self.assertIs(loaded.state,live);self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.open_store().state,before)
                loaded._commit(copy.deepcopy(live));self.assertEqual(self.open_store().state,before)

    def test_invalid_old_count_or_reserved_field_never_rewrites_disk(self):
        from native_purchase_store import PurchaseError
        for bits,fields in [(-1,{}),(512,{}),(True,{}),(1.0,{}),(None,{}),(2,{CARRY:1}),(0,{REPORT:False})]:
            raw,_ = self.legacy(bits,**fields)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)

class Gaibang28826SessionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        from native_dungeon_runtime import POLICY
        from gm_online_level import OnlineLevel
        self.flow = opening.OpeningTests();self.flow.setUp();self.addCleanup(self.flow.doCleanups)
        flow = self.flow;self.assertTrue(flow.fixture.root.is_relative_to(OUT))
        (flow.fixture.root/'offline_world_mob_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')),encoding='utf8')
        flow.start(3)
        OnlineLevel(flow.session)(flow.session.active[2],flow.session.role,dict(action='set_level',level=20),'e'*32)
        school = main.SCHOOLS[3];flow.session.travel.story_transfer(school['transfer'],school['destination'])
        flow.send(0xd47,struct.pack('>III',10003,0,0));self.template = json.loads(flow.store.path.read_bytes())
        self.addCleanup(lambda:flow.session.close())

    def reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow;flow.session.close();flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session);packets = flow.fixture.select(flow.session,flow.role)
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        flow.store = flow.session.active[2].store
        packets+=flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))
        self.story = flow.session.calendar.force_quick.story;self.accepts(packets)
        return packets

    def resume(self,bits,qid=28826):
        self.flow.session.close();doc = copy.deepcopy(self.template);doc['story_opening'] = progress(qid,bits)
        self.flow.store.path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        return self.reload()

    def accepts(self,packets,expected=()):
        for qid in (*CHILDREN,28826):
            self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,qid,0)),expected.count(qid))

    def unchanged(self,action):
        store = self.flow.store;live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',wraps=__import__('native_purchase_store')._replace_purchase_bytes) as write:
            packets = action()
        self.assertIsNotNone(packets);write.assert_not_called();self.assertIs(store.state,live)
        self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),raw);self.accepts(packets)
        row = before.story_opening
        kills = [(1,(row['quest'],i,count,None)) for i,(target,count) in enumerate(zip(
            main.SCHOOL_TARGETS[row['quest']],main.school_counts(row['quest'],row['bits']))) if target['kind'] in main.KILL_TARGETS]
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==q.EVENT_NOTIFY:
                self.assertTrue(kills);self.assertEqual(packet,q.build_events(kills))
        for qid in (*CHILDREN,28826):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def fail_save(self,action,*,raises=False):
        store = self.flow.store;live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('28826 atomic failure')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets = []
            else:packets = action()
        write.assert_called_once();self.assertIs(store.state,live);self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw);self.accepts(packets)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,28826):self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
        return packets

    def area(self,dx=0,layer=0):
        with self.flow.area_sample(87720+dx,69658,9978,layer):return self.story.poll()

    def snapshot(self,packets,child=None,counts=(),prior=0):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        total = struct.unpack_from('>i',packet,24)[0];offset,rows = 28,{}
        for _ in range(total):
            header = struct.unpack_from('>IIiIBB8i',packet,offset);rows[header[0]] = header[1],header[6:];offset+=75
        self.assertEqual(rows[28826],(1003,(1,)*prior+(0,)*(8-prior)))
        self.assertEqual(set(rows)&set(CHILDREN),set() if child is None else {child})
        if child:self.assertEqual(rows[child],(901003,(*counts,*(0,)*(8-len(counts)))))
        for qid in CHILDREN[:prior]:self.assertTrue(packet[offset+qid//8]&(1<<(qid%8)))

    def child_commit(self,qid):
        flow = self.flow;before = copy.deepcopy(flow.store.state);self.fail_save(lambda:flow.submit(qid,-1))
        packets = flow.submit(qid);self.accepts(packets,(28896,) if qid==28895 else ())
        self.assertEqual(flow.store.state,replace(before,story_opening=flow.store.state.story_opening))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(qid,-1));return packets

    def parent_reward_once(self):
        flow = self.flow;before = copy.deepcopy(flow.store.state);wanted = copy.deepcopy(before)
        main.actor_experience_state.credit(wanted,flow.role,100)
        self.assertTrue(13115001 in flow.session.profile['skills'] or 13115001 in flow.session.active[0].groups)
        self.fail_save(lambda:flow.submit(28826,-1));packets = flow.submit(28826);self.accepts(packets)
        after = flow.store.state;self.assertEqual(after.story_opening['quest'],28827)
        self.assertNotIn(REPORT,after.story_opening);self.assertNotIn(CARRY,after.story_opening)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+70)
        self.assertEqual(after.actor_experience,wanted.actor_experience);self.assertEqual(after.equipped,before.equipped)
        old_items = {i.guid:i for i in before.items};new_items = [i for i in after.items if i.guid not in old_items]
        self.assertEqual([(i.template_id,i.flags) for i in new_items],[(6015023,1)])
        self.assertEqual([i for i in after.items if i.guid in old_items],before.items)
        self.assertEqual(packets.count(flow.session.active[0].learn_packet),1)
        self.assertEqual(len(main.reward_tokens(after.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(28826,-1));saved = copy.deepcopy(after);self.reload()
        self.assertEqual(flow.store.state,saved);self.unchanged(lambda:flow.submit(28826,-1))

    def test_formal_predecessor_area_native_boundaries_reverse_kills_and_parent_reward_once(self):
        flow = self.flow
        self.resume(1,28825)  # 临时合法前置完成检查点，未回放前章，不是fresh chain。
        entered = flow.submit(28825);self.accepts(entered);self.snapshot(entered,28895,(0,))
        for qid in (*CHILDREN,28826):self.unchanged(lambda qid=qid:flow.submit(qid,-1))
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10003),set())
        for dx,layer in ((12491,0),(12491.1,0),(-12491,0),(0,1)):
            self.unchanged(lambda dx=dx,layer=layer:self.area(dx,layer))
        with patch.object(flow.session.npcs,'map_id',10010):self.unchanged(self.area)
        with patch.object(flow.session.npcs,'_refresh_native_position',return_value=None):self.unchanged(self.story.poll)
        self.fail_save(self.area,raises=True)
        self.assertIn(q.build_events([(1,(28895,0,1,None))]),self.area(12490.75));self.unchanged(self.area)
        self.snapshot(self.reload(),28895,(1,));self.snapshot(self.child_commit(28895),28896,(0,0),1)
        self.unchanged(lambda:flow.submit(28826,-1));self.unchanged(self.area)
        # 真实离线伤害/死亡事务，先弟子后高手，不改伤害，不串联两个原同子目标。
        targets = main.SCHOOL_TARGETS[28896]
        flow.defeat_school_group(28896,targets[1])
        self.assertEqual(main.school_counts(28896,flow.store.state.story_opening['bits'])[1],15)
        self.unchanged(lambda:flow.submit(28896,-1));self.snapshot(self.reload(),28896,
            tuple(main.school_counts(28896,flow.store.state.story_opening['bits'])),1)
        flow.defeat_school_group(28896,targets[0]);self.assertEqual(main.school_counts(28896,flow.store.state.story_opening['bits']),[15,15])
        self.unchanged(lambda:flow.submit(28826,-1));self.snapshot(self.child_commit(28896),prior=2)
        self.assertIs(flow.store.state.story_opening[REPORT],True);self.parent_reward_once()

    def test_legacy_future_kill_carry_survives_failed_child_commit_cold_rebuild_and_no_rekills(self):
        flow = self.flow;self.snapshot(self.resume(510),28895,(0,))
        self.assertEqual(flow.store.state.story_opening[CARRY],255);self.area()
        self.fail_save(lambda:flow.submit(28895,-1));saved = copy.deepcopy(flow.store.state)
        self.snapshot(self.reload(),28895,(1,));self.assertEqual(flow.store.state,saved)
        self.snapshot(self.child_commit(28895),28896,(15,15),1);self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10003),set())
        self.snapshot(self.reload(),28896,(15,15),1);self.snapshot(self.child_commit(28896),prior=2)
        self.parent_reward_once()

    def test_legacy_partial_kills_and_fully_complete_parent_cold_load_do_not_replay_accept(self):
        flow = self.flow;self.snapshot(self.resume(1+2*(14+16*15)),28896,(14,15),1)
        self.unchanged(self.area);self.unchanged(lambda:flow.submit(28895,-1));self.unchanged(lambda:flow.submit(28826,-1))
        flow.defeat_school_group(28896,main.SCHOOL_TARGETS[28896][0])
        self.assertEqual(main.school_counts(28896,flow.store.state.story_opening['bits']),[15,15])
        self.snapshot(self.child_commit(28896),prior=2)
        before = copy.deepcopy(flow.store.state);self.snapshot(self.reload(),prior=2)
        self.assertEqual(flow.store.state,before)
        # 新旧检查点各用自己的完整资产基线，不能混入上次真实战斗产生的成就。
        self.snapshot(self.resume(511),prior=2);before = copy.deepcopy(flow.store.state)
        for child in CHILDREN:self.unchanged(lambda child=child:flow.submit(child,-1))
        self.snapshot(self.reload(),prior=2);self.assertEqual(flow.store.state,before);self.parent_reward_once()

if __name__=='__main__':unittest.main()
