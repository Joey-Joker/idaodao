"""39620原两子恢复、22500态与隔离角色checkpoint；不是fresh chain。"""
import ast
import copy
from collections import Counter
from dataclasses import replace
import hashlib
import json
from math import prod
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import actor_experience_state
import quest_protocol as q
import story_opening as main

ROOT = Path(main.__file__).resolve().parent
WORK = ROOT/'tmp/story_shendao_39620_child_restore'
CHILDREN = (39721,39722)
CARRY = 'shendao_39620_carry'
REPORT = 'shendao_39620_reported'
RADICES = (10,10,5,9,5)
SAMPLES = (0,1,9,10,98,99,100,199,22398,22399,22400,22498,22499)


def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid,bits=bits,since=1700000000,receipt=[
        f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],**fields)


def digits(bits,radices=RADICES):
    values = []
    for radix in radices:
        bits,value = divmod(bits,radix)
        values.append(value)
    assert bits==0
    return tuple(values)


class Shendao39620Reproduction(unittest.TestCase):
    def test_original_two_children_registered(self):
        self.assertEqual(main.STAGES.get(39620),CHILDREN)

    def test_old_later_complete_preserves_partial_first_and_carry(self):
        row = main.restore_saved_story(progress(39620,22498))
        self.assertEqual((row['quest'],row['bits'],row.get(CARRY)),(39721,98,224))


class Shendao39620SourceMigrationTests(unittest.TestCase):
    def test_original_bytes_order_targets_scripts_and_parent_reward(self):
        evidence = json.loads((WORK/'source_evidence.json').read_text('utf8'))
        nodes = []
        with Path(evidence['source_table']).open('rb') as stream:
            for row in evidence['source']:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw,(WORK/f"source_{row['quest']}.bin").read_bytes())
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        parent = nodes[0]
        self.assertEqual([(int(n.attrib['nID']),[int(x.attrib['v']) for x in n.findall('./vecRequestIndex/vecRequestIndex')])
                          for n in nodes[1:]],[(39721,[0,1]),(39722,[2,3,4])])
        self.assertEqual(nodes[1].attrib['acceptEvent'],'ShowNoviceGuideTip(5004)')
        self.assertEqual(nodes[1].attrib['q_acceptEvent'],'')
        self.assertIn('AddNpcTalkTime(20123031,',nodes[1].attrib['finishEvent'])
        self.assertIn('voice_WJshendaorenwu-a-03',nodes[1].attrib['finishEvent'])
        self.assertEqual(nodes[1].attrib['q_finishEvent'],'')
        self.assertEqual([nodes[2].attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],['']*4)
        self.assertEqual([parent.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        self.assertEqual(main.STAGES[39620],CHILDREN)
        self.assertEqual(main.SCHOOL_TARGETS[39620],[])
        self.assertEqual(main.SCHOOL_RADICES[39721],(10,10))
        self.assertEqual(main.SCHOOL_RADICES[39722],(5,9,5))
        requests = {int(n.attrib['requestIndex']):n.attrib for n in parent.findall('./request/request')}
        for child,indices in ((39721,(0,1)),(39722,(2,3,4))):
            self.assertEqual((main.GROUPS[child],main.SCHOOL_MAPS[child]),(901362,10013))
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.PAID)
            self.assertNotIn(child,main.EVENT_END)
            for target,index in zip(main.SCHOOL_TARGETS[child],indices):
                original = requests[index]
                self.assertEqual((target['index'],target['kind'],target['target'],target['second']),
                    (index,original['enumGoal'],int(original['dwGoalParam1']),int(original['nGoalParam2'])))
                self.assertNotIn('after',target)
        self.assertEqual(main.acceptance_presentations(39721),[q.build_result(q.ACCEPT_RSP,39721,0)])
        self.assertEqual(main.acceptance_presentations(39722),[])
        self.assertEqual(main.acceptance_presentations(39620),[])
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39620],REPORT)
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39619):path.index(39621)+1],(39619,39721,39722,39620,39621))
        self.assertEqual([int(parent.attrib[k]) for k in ('nMoneyReward','nExpReward','nExpMaxLevel')],[1050,105,30])
        self.assertEqual(main.REWARDS[39620],dict(silver=1050,experience=105,exp_max_level=30,goods=[
            dict(career=8,kind='equip',id=6015023,count=1,bound=True)]))
        goods = [n.attrib for n in parent.findall('./regularItemReward/regularItemReward') if int(n.attrib['dwItemReward'])]
        self.assertEqual(goods,[dict(dwItemReward='6015023',dwItemRewardName='None',enumItemType='QUEST_REWARD_ITEM_EQUIP',
            nItemRewardCount='1',nCareer='SHENDAO',bBinding='true')])

    def test_exhaustive_22500_old_states_keep_all_digits_receipts_since_and_rows(self):
        template = progress(39620)
        totals,digest,samples = Counter(),hashlib.sha256(),[]
        for bits in range(22500):
            old = dict(template,bits=bits)
            before = copy.deepcopy(old)
            row = main.restore_saved_story(old)
            first,last = bits%100,bits//100
            expected = 39721 if first<99 else 39722 if last<224 else 39620
            self.assertEqual(row['quest'],expected,bits)
            self.assertEqual(old,before)
            self.assertEqual(row['since'],old['since'])
            self.assertEqual(row['receipt'],old['receipt'])
            self.assertEqual(main.restore_saved_story(row),row)
            main.validate(row)
            if expected==39721:
                rebuilt = (*main.school_counts(39721,row['bits']),*digits(row.get(CARRY,0),(5,9,5)))
                prefix = 0
            elif expected==39722:
                rebuilt = (9,9,*main.school_counts(39722,row['bits']))
                prefix = 1
                self.assertNotIn(CARRY,row)
            else:
                rebuilt,prefix = (9,9,4,8,4),2
                self.assertEqual(row['bits'],0)
                self.assertIs(row[REPORT],True)
                self.assertNotIn(CARRY,row)
            self.assertEqual(rebuilt,digits(bits))
            held,done = main.rows(row,1,row['since'])
            byid = {r.quest_id:r for r in held}
            counts = tuple(int(i<prefix) for i in range(2))+(0,)*6
            self.assertEqual(byid[39620].counters,counts)
            self.assertEqual(byid[39620].group_id,1362)
            self.assertEqual(done & set(CHILDREN),set(CHILDREN[:prefix]))
            self.assertEqual(set(byid),{39620} if prefix==2 else {39620,expected})
            if prefix<2:
                local = tuple(main.school_counts(expected,row['bits']))
                self.assertEqual(byid[expected].counters,local+(0,)*(8-len(local)))
            totals[str(expected)] += 1
            digest.update(json.dumps([bits,row['quest'],row['bits'],row.get(CARRY,0),counts],separators=(',',':')).encode())
            if bits in SAMPLES:
                samples.append(dict(old_bits=bits,old_digits=digits(bits),restored=row))
        self.assertEqual(totals,{'39721':22275,'39722':224,'39620':1})
        (WORK/'migration_matrix_summary.json').write_text(json.dumps(dict(legal_states=22500,radices=RADICES,
            destination_counts=totals,canonical_matrix_sha256=digest.hexdigest(),samples=samples),ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_local_carry_report_ownership_and_invalid_values(self):
        for qid,limit in ((39721,100),(39722,225)):
            for bits in range(limit):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
        for carry in range(1,225):
            main.validate(progress(39721,**{CARRY:carry}))
        for qid in (39619,39721,39722,39620,39621):
            for value in (0,-1,225,True,False,1.0,'1',None):
                with self.assertRaises(ValueError):main.validate(progress(qid,**{CARRY:value}))
            for value in (True,False,1,0,None,'true'):
                row = progress(qid,**{REPORT:value})
                if qid==39620 and value is True:main.validate(row)
                else:
                    with self.assertRaises(ValueError):main.validate(row)
        for bits in (-1,22500,True,False,1.0,'1',None):
            old = progress(39620,bits)
            self.assertEqual(main.restore_saved_story(old),old)
            with self.assertRaises(ValueError):main.validate(old)
        for bits in SAMPLES:
            old = progress(39620,bits,**{CARRY:1})
            self.assertEqual(main.restore_saved_story(old),old)
            with self.assertRaises(ValueError):main.validate(old)
        for qid,limit in ((39721,100),(39722,225)):
            for bits in (-1,limit,True,False,1.0,'1',None):
                with self.assertRaises(ValueError):main.validate(progress(qid,bits))
        later = progress(39621)
        self.assertEqual(main.restore_saved_story(later),later)
        self.assertTrue({39620,*CHILDREN}<=main.rows(later,1,later['since'])[1])

    def test_kill_caps_points_and_local_ordinals_are_scoped_to_current_child(self):
        all_templates = (20123026,20123027,20123029,20123030,20123031)
        for child,allowed in ((39721,set(all_templates[:2])),(39722,set(all_templates[2:]))):
            row = progress(child)
            active = main.active_story_groups(row,10013)
            self.assertEqual({main.STORY_MOBS[10013][p][0] for p in active},allowed)
            self.assertEqual(main.active_story_groups(row,10001),set())
            for template in all_templates:
                point = next(p for p,r in main.STORY_MOBS[10013].items() if r[0]==template)
                state = copy.deepcopy(row)
                main.credit_school_kill(state,10001,point,template)
                main.credit_school_kill(state,10013,point,template+1000)
                main.credit_school_kill(state,10013,-1,template)
                self.assertEqual(state,row)
                for _ in range(12):main.credit_school_kill(state,10013,point,template)
                self.assertEqual(main.school_counts(child,state['bits']),[
                    t['second'] if t['target']==template and template in allowed else 0 for t in main.SCHOOL_TARGETS[child]])
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[39722]],[2,3,4])

    def test_only_local_two_file_diff_eol_rewards_and_adjacent_routes_preserved(self):
        old = json.loads((WORK/'baseline/static/story_school_openings.json').read_bytes())
        new = json.loads((WORK/'candidate/static/story_school_openings.json').read_bytes())
        evidence = json.loads((WORK/'source_evidence.json').read_text('utf8'))
        expected = copy.deepcopy(old)
        expected['8']['stages'].update(evidence['candidate_stages'])
        self.assertEqual(new,expected)
        manifest = json.loads((WORK/'candidate_manifest.json').read_text('utf8'))
        self.assertEqual(set(manifest['changed']),{'story_opening.py','static/story_school_openings.json'})
        for name in manifest['baseline_sha256']:
            a,b = (WORK/'baseline'/name).read_bytes(),(WORK/'candidate'/name).read_bytes()
            self.assertEqual(hashlib.sha256(a).hexdigest(),manifest['baseline_sha256'][name])
            self.assertEqual(hashlib.sha256(b).hexdigest(),manifest['candidate_sha256'][name])
            if name not in manifest['changed']:self.assertEqual(a,b)
            self.assertEqual(b.count(bytes([13,10]))==b.count(bytes([10])),a.count(bytes([13,10]))==a.count(bytes([10])))
        trees = [ast.parse((WORK/side/'story_opening.py').read_text('utf8')) for side in ('baseline','candidate')]
        for name in ('rows','school_poll','credit_school_kill','active_story_groups','bridge_effect_packets','_poll_main'):
            nodes = [next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name) for tree in trees]
            self.assertEqual(ast.dump(nodes[0]),ast.dump(nodes[1]),name)
        for parent in (39610,39615,39616,39619,39622,39625):
            self.assertEqual(new['8']['stages'][str(parent)],old['8']['stages'][str(parent)])


class Shendao39620StoreTests(unittest.TestCase):
    def setUp(self):
        from native_items import NormalItem
        from native_purchase_store import ItemPolicy,PurchaseStore
        tmp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'purchase.json'
        self.policies,self.store_type = {100:ItemPolicy('normal',10)},PurchaseStore
        store = self.open_store(initial_items=[NormalItem(100,1,3,0)])
        state = copy.deepcopy(store.state)
        state.story_opening = progress(39721)
        state.travel['location'] = dict(main.SCHOOLS[8]['destination'])
        state.travel['history']['b'*64] = 'complete'
        store._commit(state)
        store = self.open_store()
        store._commit(copy.deepcopy(store.state))
        self.template,self.assets = json.loads(self.path.read_bytes()),copy.deepcopy(store.state)

    def open_store(self,**kwargs):
        return self.store_type(self.path,123,self.policies,initial_wallets={'coin':123,'bound_silver':25},
            wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits,**fields):
        document = copy.deepcopy(self.template)
        document['story_opening'] = progress(39620,bits,**fields)
        self.path.write_text(json.dumps(document,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_boundaries_read_only_cold_decode_atomic_rollback_retry_and_full_assets(self):
        for bits in SAMPLES:
            with self.subTest(bits=bits):
                raw = self.legacy_file(bits)
                expected = replace(self.assets,story_opening=main.restore_saved_story(progress(39620,bits)))
                loaded = self.open_store()
                self.assertEqual(loaded.state,expected)
                self.assertEqual(self.path.read_bytes(),raw)
                live,before = loaded.state,copy.deepcopy(loaded.state)
                with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('39620 atomic replace failed')) as failed:
                    with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                    failed.assert_called_once()
                self.assertIs(loaded.state,live)
                self.assertEqual(loaded.state,before)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertFalse(list(self.path.parent.glob('purchase.json.*.tmp')))
                self.assertEqual(self.open_store().state,expected)
                loaded._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,expected)
                saved = json.loads(self.path.read_bytes())
                self.assertEqual(saved['story_opening'],expected.story_opening)
                self.assertEqual({k:v for k,v in saved.items() if k!='story_opening'},
                    {k:v for k,v in self.template.items() if k!='story_opening'})

    def test_invalid_bits_and_carry_rejected_without_disk_write(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,22500,True,False,1.0,'1',None):
            raw = self.legacy_file(bits)
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)
        for value in (0,1,224,225,True,False,1.0,'1',None):
            raw = self.legacy_file(0,**{CARRY:value})
            with self.assertRaises(PurchaseError):self.open_store()
            self.assertEqual(self.path.read_bytes(),raw)


class Shendao39620SessionTests(unittest.TestCase):
    def setUp(self):
        from native_dungeon_runtime import POLICY
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(WORK)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.assertTrue(self.flow.fixture.root.is_relative_to(WORK))
        (self.flow.fixture.root/'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')),encoding='utf8')
        self.flow.session = self.flow.fixture.session = self.flow.fixture.fresh()
        self.flow.fixture.login(self.flow.session)
        self.flow.start(8)
        self.addCleanup(lambda:self.flow.session.close())
        self.template = json.loads(self.flow.store.path.read_bytes())
        self.install(39620,0)

    def reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        selected = flow.fixture.select(flow.session,flow.role)
        flow.store = flow.session.active[2].store
        flow.role = dict(flow.session.role)
        scene = decode_scene(next(p for p in selected if int.from_bytes(p[4:8],'big')==0x3fd))
        return [*selected,*flow.send(0xd47,struct.pack('>III',scene['map_id'],0,0))]

    def install(self,qid,bits=0,**fields):
        flow = self.flow
        flow.session.close()
        document = copy.deepcopy(self.template)
        document['story_opening'] = progress(qid,bits,**fields)
        document['travel']['location'] = dict(main.SCHOOLS[8]['destination'])
        flow.store.path.write_text(json.dumps(document,ensure_ascii=False),encoding='utf8')
        packets = self.reload()
        self.assertEqual(flow.store.state.story_opening,main.restore_saved_story(document['story_opening']))
        self.assert_no_replayed_results(packets)
        return packets

    def assert_no_replayed_results(self,packets):
        for child in (*CHILDREN,39620):
            self.assertNotIn(q.build_result(q.ACCEPT_RSP,child,0),packets)
            self.assertNotIn(q.build_result(q.COMMIT_RSP,child,0),packets)

    def unchanged(self,action):
        store = self.flow.store
        live,before,raw = store.state,copy.deepcopy(store.state),store.path.read_bytes()
        packets = action()
        self.assertIs(store.state,live)
        self.assertEqual(store.state,before)
        self.assertEqual(store.path.read_bytes(),raw)
        self.assert_no_replayed_results(packets)
        return packets

    def fail_save(self,action):
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39620 Session save failed')) as failed:
            packets = self.unchanged(action)
            failed.assert_called_once()
        return packets

    def snapshot(self,packets,prefix,child=None,counts=()):
        packet = next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        count = struct.unpack_from('>i',packet,24)[0]
        offset,rows = 28,{}
        for _ in range(count):
            header = struct.unpack_from('>IIiIBB8i',packet,offset)
            rows[header[0]] = (header[1],header[6:])
            offset += 75
        self.assertEqual(rows[39620],(1362,tuple(int(i<prefix) for i in range(2))+(0,)*6))
        self.assertEqual(set(rows)&set(CHILDREN),{child} if child else set())
        if child:self.assertEqual(rows[child],(901362,(*counts,*((0,)*(8-len(counts))))))
        for done in CHILDREN[:prefix]:self.assertTrue(packet[offset+done//8] & (1 << (done%8)))

    def child_commit(self,child):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.fail_save(lambda:flow.submit(child,-1))
        self.assert_no_replayed_results(self.reload())
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        packets = flow.submit(child)
        result = q.build_result(q.COMMIT_RSP,child,0)
        self.assertEqual(packets.count(result),1)
        self.assertLess(packets.index(result),next(i for i,p in enumerate(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT))
        for attr in ('items','equipped','wallets','actor_experience','travel','social'):
            self.assertEqual(getattr(flow.store.state,attr),getattr(before,attr))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged(lambda:flow.submit(child,-1))
        return packets

    def pay_parent_once(self):
        flow = self.flow
        before = copy.deepcopy(flow.store.state)
        self.assertIs(before.story_opening[REPORT],True)
        self.assertNotIn(CARRY,before.story_opening)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),105)
        self.fail_save(lambda:flow.submit(39620,-1))
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        wrong = self.unchanged(lambda:flow.send(q.COMMIT_REQ,struct.pack('>IBI',39620,0,1)))
        self.assertIn(q.build_result(q.COMMIT_RSP,39620,-1),wrong)
        packets = flow.submit(39620)
        self.assertEqual(packets.count(q.build_result(q.COMMIT_RSP,39620,0)),1)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual((paid.story_opening['quest'],paid.story_opening['bits']),(39621,0))
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+1050)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        self.assertEqual(sum(i.template_id==6015023 and bool(i.flags&1) for i in paid.items),
                         sum(i.template_id==6015023 and bool(i.flags&1) for i in before.items)+1)
        self.assertEqual([i for i in paid.items if i.template_id!=6015023],[i for i in before.items if i.template_id!=6015023])
        for attr in ('equipped','travel','social'):self.assertEqual(getattr(paid,attr),getattr(before,attr))
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.unchanged(lambda:flow.submit(39620,-1))
        self.reload()
        self.assertEqual(flow.store.state,paid)
        for child in (*CHILDREN,39620):self.unchanged(lambda child=child:flow.submit(child,-1))

    def test_predecessor_accept_real_34_kills_ordered_child_commits_and_parent_once(self):
        self.install(39619,0,shendao_39619_reported=True)
        flow = self.flow
        self.fail_save(lambda:flow.submit(39619,-1))
        packets = flow.submit(39619)
        self.assertEqual(packets.count(q.build_result(q.ACCEPT_RSP,39721,0)),1)
        self.snapshot(packets,0,39721,(0,0))
        self.assert_no_replayed_results(self.reload())
        self.unchanged(lambda:flow.submit(39620,-1))
        self.unchanged(lambda:flow.submit(39722,-1))
        self.unchanged(lambda:flow.submit(39721,-1))
        for child,expected in ((39721,(9,9)),(39722,(4,8,4))):
            story = flow.session.calendar.force_quick.story
            with patch.object(story,'kill_updates',wraps=story.kill_updates) as updates:
                for target in main.SCHOOL_TARGETS[child]:flow.defeat_school_group(child,target)
                self.assertTrue(updates.called)
                self.assertTrue(all(len(call.args[1])==len(expected) for call in updates.call_args_list))
            self.assertEqual(tuple(main.school_counts(child,flow.store.state.story_opening['bits'])),expected)
            self.unchanged(lambda:flow.submit(39620,-1))
            packets = self.child_commit(child)
            if child==39721:self.snapshot(packets,1,39722,(0,0,0))
            else:self.snapshot(packets,2)
        self.assert_no_replayed_results(self.reload())
        self.pay_parent_once()
        (WORK/'session_combat_summary.json').write_text(json.dumps(dict(
            target_counts=[[9,9],[4,8,4]],required_kill_credit_total=34,
            actual_session_basic_attacks=True,stats_hp_damage_unchanged=True,level_adjustment=False,
            scope='临时角色从39619完成checkpoint开始；不代表fresh长链'),ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_partial_first_later_full_carry_actual_kill_save_failure_retry_and_consumption(self):
        self.install(39620,22498)
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening[CARRY],224)
        self.snapshot([flow.session.calendar.force_quick.snapshot(flow.store.state)],0,39721,(8,9))
        self.unchanged(lambda:flow.submit(39722,-1))
        self.unchanged(lambda:flow.submit(39620,-1))
        import native_purchase_store
        import random
        from static.world_mobs.test_world_mob_runtime import Terrain,Clock
        mobs = flow.session.world_mobs
        mobs.terrain,mobs.clock,mobs.rng = Terrain(),Clock(),random.Random(0)
        mobs.test_events = []
        original = native_purchase_store._replace_purchase_bytes
        captured,observed = {},[]
        def observe(event,**details):
            mobs.test_events.append((event,details))
            if event=='career_description_phase_exception' and details['error']=='39620 actual kill save failed':
                self.assertIs(flow.store.state,captured['live'])
                self.assertEqual(flow.store.state,captured['state'])
                self.assertEqual(flow.store.path.read_bytes(),captured['disk'])
                self.assertEqual(mobs.state,captured['world'])
                self.assertTrue(details['store_unchanged'])
                self.assertTrue(details['retry'])
                cold = native_purchase_store.PurchaseStore(flow.store.path,flow.store.actor,flow.store.policies)
                self.assertEqual(cold.state.story_opening,captured['state'].story_opening)
                observed.append(details)
        def failed_credit(path,data):
            document = json.loads(data)
            if (not captured and path==flow.store.path and document['story_opening']['bits']!=flow.store.state.story_opening['bits']):
                captured.update(live=flow.store.state,state=copy.deepcopy(flow.store.state),disk=path.read_bytes(),world=copy.deepcopy(mobs.state))
                raise OSError('39620 actual kill save failed')
            return original(path,data)
        mobs.emit = observe
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=failed_credit):
            flow.defeat_school_group(39721,main.SCHOOL_TARGETS[39721][0])
        self.assertTrue(captured)
        self.assertEqual(len(observed),1)
        self.assertEqual(flow.store.state.story_opening['bits'],99)
        self.assertEqual(flow.store.state.story_opening[CARRY],224)
        self.snapshot(self.child_commit(39721),1,39722,(4,8,4))
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual(main.active_story_groups(flow.store.state.story_opening,10013),set())
        self.assert_no_replayed_results(self.reload())
        self.snapshot(self.child_commit(39722),2)
        self.pay_parent_once()
        (WORK/'session_kill_failure_summary.json').write_text(json.dumps(dict(
            failed_writes=1,observed=observed,memory_disk_world_unchanged_at_failure=True,
            cold_read_at_failure=True,actual_basic_attack_retry=True,carry_consumed_after_first_commit=True),
            ensure_ascii=False,indent=2)+chr(10),encoding='utf8')

    def test_completed_child_cold_checkpoints_no_script_replay_and_parent_not_autopaid(self):
        flow = self.flow
        for child,bits,fields in ((39721,99,{CARRY:224}),(39722,224,{}),(39620,0,{REPORT:True})):
            with self.subTest(child=child):
                self.install(child,bits,**fields)
                before = copy.deepcopy(flow.store.state)
                self.assert_no_replayed_results(self.reload())
                self.assertEqual(flow.store.state.story_opening,before.story_opening)
                for pending in CHILDREN[CHILDREN.index(child):] if child in CHILDREN else ():
                    self.unchanged(lambda:flow.submit(39620,-1))
                    self.child_commit(pending)
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.pay_parent_once()


if __name__=='__main__':
    unittest.main()
