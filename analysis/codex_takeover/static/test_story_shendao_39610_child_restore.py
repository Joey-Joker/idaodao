"""39610原三子隔离阶段验证；不代表fresh长链或客户端Lua执行。"""
import ast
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
OUT = ROOT/'tmp/story_shendao_39610_child_restore'
BASELINE = OUT/'round5_baseline'
CHILDREN = (39708,39709,39728)
SAVED_STATES = ((39708,0),(39708,1),(39709,0),(39709,1),
                (39728,0),(39728,1),(39610,0),(39710,0))

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid,bits=bits,since=1700000000,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)


class Shendao39610SourceMigrationTests(unittest.TestCase):
    def test_original_bytes_child_order_requests_scripts_and_parent_skill_reward(self):
        audit = json.loads((ROOT/'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))['source']
        parent = audit['quests']['39610']
        nodes = []
        with Path(audit['table']).open('rb') as stream:
            for row in (parent,*parent['children']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw,(OUT/f"source_{row['quest']}.bin").read_bytes())
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        self.assertEqual([(int(n.attrib['nID']),[int(i.attrib['v']) for i in n.iter()
            if i.tag=='vecRequestIndex' and 'v' in i.attrib]) for n in nodes[1:]],
            [(39708,[0]),(39709,[2]),(39728,[1])])
        scripts = [('', '', 'AddNpcTalkTime(10123004,"快来快来，我教你一招打坐行功！",3,3,"voice_shendaorenwu-a-01")','local a = 1'),
                   ('','','','local a = 1'),('ActorAddBuff(18009,5)','local a = 1','','local a = 1')]
        requests = {int(n.attrib['requestIndex']):n.attrib for n in nodes[0].iter() if 'requestIndex' in n.attrib}
        for node,child,index,events in zip(nodes[1:],CHILDREN,(0,2,1),scripts):
            self.assertEqual(tuple(node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')),events)
            target, = main.SCHOOL_TARGETS[child]
            original = requests[index]
            self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901361,10013))
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.PAID)
        self.assertEqual(main.STAGES[39610],CHILDREN)
        self.assertEqual(main.TALKS[39728],{1:(10123004,2265)})
        self.assertEqual(main.SCHOOL_TARGETS[39610],[])
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39609):path.index(39611)],(39609,*CHILDREN,39610,39710,39711))
        self.assertEqual(main.acceptance_presentations(39728),[q.build_result(q.ACCEPT_RSP,39728,0)])
        for child in (39708,39709,39610):self.assertEqual(main.acceptance_presentations(child),[])
        self.assertEqual(main.REWARDS[39610],dict(silver=500,experience=50,exp_max_level=30,goods=[
            dict(career=None,kind='skill',id=1101700,count=0,bound=True)]))
        reward = next(n.attrib for n in nodes[0].iter() if 'nMoneyReward' in n.attrib)
        self.assertEqual((reward['nMoneyReward'],reward['nExpReward'],reward['nExpMaxLevel']),('500','50','30'))
        self.assertEqual([reward[k] for k in ('acceptEvent','finishEvent','commitEvent',
            'q_acceptEvent','q_finishEvent','q_commitEvent')],['']*6)
        goods = [n.attrib for n in nodes[0].iter() if n.tag=='regularItemReward'
                 and 'dwItemReward' in n.attrib and n.attrib['enumItemType']!='QUEST_REWARD_ITEM_NONE']
        self.assertEqual(goods,[dict(dwItemReward='1101700',dwItemRewardName='None',
            enumItemType='QUEST_REWARD_ITEM_SKILL',nItemRewardCount='0',nCareer='ANY_MARTIALART',bBinding='true')])

    def test_all_eight_reachable_saved_states_preserve_counts_receipts_since_without_rewind(self):
        for qid,bits in SAVED_STATES:
            with self.subTest(qid=qid,bits=bits):
                old = progress(qid,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,old)
                self.assertEqual(old,before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)

    def test_invalid_parent_child_bits_and_invented_carry_rejected_without_rewriting(self):
        for qid in (*CHILDREN,39610):
            invalid = (-1,2,3,4,5,6,7,8,True,False,1.0,'1',None) if qid in CHILDREN else (-1,1,2,3,4,5,6,7,8,True,False,1.0,'1',None)
            for bits in invalid:
                row = progress(qid,bits)
                self.assertEqual(main.restore_saved_story(row),row)
                with self.assertRaises(ValueError):main.validate(row)
            for field in ('shendao_39610_carry','shendao_39610_reported'):
                for value in (*range(-1,9),True,False,1.0,'1',None):
                    row = progress(qid,**{field:value})
                    before = copy.deepcopy(row)
                    self.assertEqual(main.restore_saved_story(row),row)
                    self.assertEqual(row,before)
                    with self.assertRaises(ValueError):main.validate(row)
        for qid in (39710,39711,39611,39612):
            row = progress(qid)
            self.assertEqual(main.restore_saved_story(row),row)
            self.assertTrue({*CHILDREN,39610}<=main.rows(row,1,row['since'])[1])

    def test_parent_child_vector_and_local_ordinal_zero_retain_existing_contract(self):
        # 父向量按原子列表顺序；原请求index仍留在每子目标，事件使用本地ordinal0。
        for qid,counts in ((39708,(0,0,0)),(39709,(1,0,0)),(39728,(1,1,0)),(39610,(1,1,1))):
            for bits in ((0,1) if qid!=39610 else (0,)):
                row = progress(qid,bits)
                held,_ = main.rows(row,1,row['since'])
                byid = {r.quest_id:r for r in held}
                self.assertEqual(byid[39610].counters,(*counts,0,0,0,0,0))
                self.assertEqual(byid[39610].group_id,1361)
                if qid!=39610:self.assertEqual(byid[qid].counters,(bits,0,0,0,0,0,0,0))

    def test_narrow_candidate_retains_json_rewards_39619_39616_and_original_protocol(self):
        for name in ('static/story_school_openings.json','static/story_quest_rewards.json'):
            self.assertEqual((BASELINE/name).read_bytes(),(OUT/'candidate'/name).read_bytes())
        trees = [ast.parse((side/'story_opening.py').read_text('utf8')) for side in (BASELINE,OUT/'candidate')]
        for name in ('rows','school_poll','bridge_effect_packets','_poll_main','acceptance_presentations'):
            nodes = [next(n for n in ast.walk(t) if isinstance(n,ast.FunctionDef) and n.name==name) for t in trees]
            self.assertEqual(ast.dump(nodes[0]),ast.dump(nodes[1]),name)
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39619],'shendao_39619_reported')
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39616],'shendao_39616_reported')
        text = (OUT/'candidate/story_opening.py').read_text('utf8')
        self.assertIn("since = row['since'] if qid in (39716,39717,39718)",text)
        evidence = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        protocol = ROOT/evidence['protocol_evidence']
        self.assertEqual(hashlib.sha256(protocol.read_bytes()).hexdigest(),evidence['protocol_evidence_sha256'])
        from static import current_listen_static as native
        for window in evidence['native_windows']:
            start,end = int(window['start'],16),int(window['end'],16)
            self.assertEqual(hashlib.sha256(native.rd(start,end-start)).hexdigest(),window['sha256'])


class Shendao39610StoreTests(unittest.TestCase):
    def test_all_eight_reachable_states_read_only_decode_write_failure_cold_retry_and_full_assets(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore,PurchaseError
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            path = Path(tmp)/'purchase.json'
            def open_store(**kwargs):
                return PurchaseStore(path,123,{100:ItemPolicy('normal',10)},
                    wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)
            store = open_store(initial_wallets={'bound_silver':73},initial_items=[NormalItem(100,1,3,0)])
            state = copy.deepcopy(store.state)
            state.travel['location'] = dict(main.SCHOOLS[8]['destination'])
            state.travel['history']['b'*64] = 'complete'
            state.story_opening = progress(39708)
            store._commit(state)
            store = open_store()
            store._commit(copy.deepcopy(store.state))
            state = copy.deepcopy(store.state)
            baseline = json.loads(path.read_bytes())
            self.assertIn('achievements',baseline)
            for qid,bits in SAVED_STATES:
                with self.subTest(qid=qid,bits=bits):
                    # 每个既有阶段先真实提交完成事实，再冻结该阶段完整资产。
                    fixture = open_store()
                    proposed = copy.deepcopy(fixture.state)
                    proposed.story_opening = progress(qid,bits)
                    fixture._commit(proposed)
                    fixture = open_store()
                    fixture._commit(copy.deepcopy(fixture.state))
                    expected = copy.deepcopy(fixture.state)
                    document = json.loads(path.read_bytes())
                    path.write_text(json.dumps(document),encoding='utf8')
                    raw = path.read_bytes()
                    loaded = open_store()
                    self.assertEqual(loaded.state,expected)
                    self.assertEqual(path.read_bytes(),raw)
                    live = loaded.state
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('39610 atomic replace failed')) as write:
                        with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                        write.assert_called_once()
                    self.assertFalse(list(path.parent.glob('purchase.json.*.tmp')))
                    self.assertIs(loaded.state,live)
                    self.assertEqual(loaded.state,expected)
                    self.assertEqual(path.read_bytes(),raw)
                    self.assertEqual(open_store().state,expected)
                    loaded._commit(copy.deepcopy(live))
                    self.assertEqual(open_store().state,expected)
                    saved = json.loads(path.read_bytes())
                    self.assertEqual(saved,document)
            for bits in (-1,1,2,3,4,5,6,7,8,True,False,1.0,'1',None):
                path.write_text(json.dumps(dict(baseline,story_opening=progress(39610,bits))),encoding='utf8')
                raw = path.read_bytes()
                with self.assertRaises(PurchaseError):open_store()
                self.assertEqual(path.read_bytes(),raw)
            for qid in (*CHILDREN,39610):
                for field in ('shendao_39610_carry','shendao_39610_reported'):
                    for value in (*range(-1,9),True,False,1.0,'1',None):
                        document = dict(baseline,story_opening=progress(qid,**{field:value}))
                        path.write_text(json.dumps(document),encoding='utf8')
                        raw = path.read_bytes()
                        with self.assertRaises(PurchaseError):open_store()
                        self.assertEqual(path.read_bytes(),raw)


class Shendao39610SessionTests(unittest.TestCase):
    def checkpoint(self,qid=39708,bits=0):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(OUT))
        self.flow.start(8)
        self.addCleanup(lambda:self.flow.session.close())
        return self.install_checkpoint(qid,bits)

    def install_checkpoint(self,qid,bits):
        flow = self.flow
        flow.session.close()
        document = json.loads(flow.store.path.read_bytes())
        document['story_opening'] = progress(qid,bits)
        document['travel']['location'] = dict(main.SCHOOLS[8]['destination'])
        flow.store.path.write_text(json.dumps(document),encoding='utf8')
        packets = self.reload()
        flow.store._commit(copy.deepcopy(flow.store.state))
        return packets

    def reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        scene = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        return [*selected,*flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))]

    def unchanged(self,action):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        packets = action()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        for qid in (*CHILDREN,39610):
            self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
            self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)
        return packets

    def failed_write(self,action,raises=False):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39610 Store write failed')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets = []
            else:packets = self.unchanged(action)
            write.assert_called_once()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return packets

    def area(self,area,dx=0,layer=0):
        from identity_fishing_waters import catalog
        region, = catalog().regions(10013,area)
        with self.flow.area_sample(region['x']+dx,region['y'],region['z'],layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def pay_parent(self):
        import actor_experience_state
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        skills = flow.session.active[0]
        self.assertTrue(1101700 in flow.session.profile['skills'] or 1101700 in skills.groups)
        self.assertNotIn(skills.learn_packet,self.failed_write(lambda:flow.submit(39610,-1)))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        learn = flow.session.active[0].learn_packet
        packets = flow.submit(39610)
        self.assertEqual(packets.count(learn),1)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual((paid.story_opening['quest'],paid.story_opening['bits']),(39710,0))
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        for name in ('items','equipped','travel','social'):
            self.assertEqual(getattr(paid,name),getattr(before,name))
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.assertNotIn(learn,self.unchanged(lambda:flow.submit(39610,-1)))
        self.reload()
        self.assertEqual(flow.store.state,paid)
        self.assertNotIn(flow.session.active[0].learn_packet,self.unchanged(lambda:flow.submit(39610,-1)))

    def test_formal_original_two_areas_npc_finish_accept_atomic_submits_and_parent_reward_once(self):
        frames = []
        def record(label,packets):
            frames.append(dict(label=label,packets=[dict(opcode=hex(int.from_bytes(p[4:8],'big')),hex=p.hex()) for p in packets]))
            return packets
        record('cold_first_child',self.checkpoint())
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.unchanged(lambda:flow.submit(39610,-1))
        self.unchanged(lambda:flow.submit(39708,-1))
        self.unchanged(lambda:self.area(80243))
        self.unchanged(lambda:self.area(80204,layer=1))
        self.unchanged(lambda:self.area(80204,dx=2000))
        with patch.object(flow.session.npcs,'_refresh_native_position',return_value=None):
            self.unchanged(lambda:flow.session.calendar.force_quick.story.poll())
        record('first_area_failed_write',self.failed_write(lambda:self.area(80204),raises=True))
        record('first_area_failure_cold',self.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        packets = record('first_area_80204',self.area(80204))
        self.assertIn(q.build_events([(1,(39708,0,1,None))]),packets)
        self.assertNotIn(q.build_result(q.COMMIT_RSP,39708,0),packets)
        self.unchanged(lambda:self.area(80204))
        record('first_submit_failed_write',self.failed_write(lambda:flow.submit(39708,-1)))
        record('first_submit_failure_cold',self.reload())
        first = record('first_submit_original_finish',flow.submit(39708))
        finish = q.build_result(q.COMMIT_RSP,39708,0)
        self.assertEqual(first.count(finish),1)
        self.assertLess(first.index(finish),next(i for i,p in enumerate(first) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT))
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39709,0))
        self.unchanged(lambda:flow.submit(39708,-1))
        record('after_first_finish_cold',self.reload())
        self.unchanged(lambda:flow.submit(39610,-1))
        self.unchanged(lambda:self.area(80204))
        self.unchanged(lambda:self.area(80243,layer=1))
        self.unchanged(lambda:self.area(80243,dx=500))
        record('second_area_failed_write',self.failed_write(lambda:self.area(80243),raises=True))
        record('second_area_failure_cold',self.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        packets = record('second_area_80243',self.area(80243))
        self.assertIn(q.build_events([(1,(39709,0,1,None))]),packets)
        record('second_submit_failed_write',self.failed_write(lambda:flow.submit(39709,-1)))
        record('second_submit_failure_cold',self.reload())
        second = record('second_submit_third_original_accept',flow.submit(39709))
        accept = q.build_result(q.ACCEPT_RSP,39728,0)
        self.assertEqual(second.count(accept),1)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39728,0))
        self.unchanged(lambda:flow.submit(39709,-1))
        record('after_third_accept_cold',self.reload())
        self.unchanged(lambda:flow.submit(39610,-1))
        self.unchanged(lambda:flow.talk(39728,0,2265))
        self.failed_write(lambda:flow.talk(39728,1,2265))
        self.reload()
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        packets = record('third_npc_original_index1',flow.talk(39728,1,2265))
        self.assertIn(q.build_events([(1,(39728,0,1,None))]),packets)
        self.unchanged(lambda:flow.talk(39728,1,2265))
        record('third_submit_failed_write',self.failed_write(lambda:flow.submit(39728,-1)))
        record('third_submit_failure_cold',self.reload())
        with patch.object(flow.session.calendar.force_quick,'clock',return_value=1700000123):
            record('third_submit_parent_unpaid',flow.submit(39728))
        self.assertEqual(flow.store.state.story_opening,dict(progress(39610),since=1700000123))
        self.unchanged(lambda:flow.submit(39728,-1))
        record('parent_unpaid_cold',self.reload())
        for name in ('wallets','actor_experience','items','equipped','travel','social'):
            self.assertEqual(getattr(flow.store.state,name),getattr(before,name))
        all_packets = [bytes.fromhex(p['hex']) for frame in frames for p in frame['packets']]
        self.assertEqual(all_packets.count(finish),1)
        self.assertEqual(all_packets.count(accept),1)
        for script in (b'AddNpcTalkTime',b'ActorAddBuff',b'local a = 1'):
            self.assertFalse(any(script in p for p in all_packets))
        (OUT/'formal_packets.json').write_text(json.dumps(dict(
            scope='正式Session/临时Store阶段夹具；原脚本标准回包合同，非客户端Lua效果验收',
            frames=frames),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        self.pay_parent()

    def test_completed_child_checkpoints_keep_counts_and_parent_pending_without_script_replay(self):
        self.checkpoint(39708,1)
        flow = self.flow
        for qid,following in ((39708,39709),(39709,39728),(39728,39610)):
            with self.subTest(qid=qid):
                cold = self.install_checkpoint(qid,1)
                self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(qid,1))
                for child in CHILDREN:
                    self.assertNotIn(q.build_result(q.ACCEPT_RSP,child,0),cold)
                    self.assertNotIn(q.build_result(q.COMMIT_RSP,child,0),cold)
                before = copy.deepcopy(flow.store.state)
                self.failed_write(lambda:flow.submit(qid,-1))
                self.reload()
                self.assertEqual(flow.store.state.story_opening,before.story_opening)
                flow.submit(qid)
                self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(following,0))
                for name in ('wallets','actor_experience','items','equipped','travel','social'):
                    self.assertEqual(getattr(flow.store.state,name),getattr(before,name))
        self.reload()
        self.assertEqual(flow.store.state.story_opening['quest'],39610)
        self.pay_parent()

    def test_previous_parent_checkpoint_handoff_enters_existing_first_child_without_new_scripts(self):
        self.checkpoint(39609,0)
        flow = self.flow
        self.failed_write(lambda:flow.submit(39609,-1))
        self.reload()
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39609,0))
        packets = flow.submit(39609)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39708,0))
        for qid in CHILDREN:
            self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)
            self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
