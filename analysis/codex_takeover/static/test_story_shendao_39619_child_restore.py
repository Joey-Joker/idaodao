"""39619原两子恢复；隔离阶段夹具，不是fresh连续剧情证明。"""
import copy
import ast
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
OUT = ROOT/'tmp/story_shendao_39619_child_restore'
CARRY = 'shendao_39720_legacy_done'
REPORT = 'shendao_39619_reported'

def progress(qid,bits=0,**fields):
    path = main.SCHOOL_PATHS[8]
    return dict(quest=qid,bits=bits,since=1700000000,
        receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
        **fields)

class Shendao39619MigrationTests(unittest.TestCase):
    def test_exact_original_children_npc_area_scripts_and_parent_rewards(self):
        audit = json.loads((ROOT/'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
        parent = audit['source']['quests']['39619']
        nodes = []
        with Path(audit['source']['table']).open('rb') as stream:
            for row in (parent,*parent['children']):
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(raw,(OUT/f"source_{row['quest']}.bin").read_bytes())
                nodes.append(ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')))
        self.assertEqual([r['quest'] for r in parent['children']],[39719,39720])
        for node,child,index,scripts in zip(nodes[1:],(39719,39720),(0,1),
                (['','','',''],['ShowNoviceGuideTip(5006)','','TranferActor(18007)','local a = 1'])):
            self.assertEqual(node.attrib['nID'],str(child))
            self.assertEqual([node.attrib[k] for k in ('acceptEvent','q_acceptEvent','finishEvent','q_finishEvent')],scripts)
            self.assertEqual([int(n.attrib['v']) for n in node.iter()
                              if n.tag=='vecRequestIndex' and 'v' in n.attrib],[index])
            self.assertEqual(main.SCHOOL_RADICES[child],(2,))
            self.assertEqual(main.SCHOOL_MAPS[child],10013)
            self.assertEqual(main.GROUPS[child],901362)
            self.assertNotIn('after',main.SCHOOL_TARGETS[child][0])
            self.assertNotIn(child,main.REWARDS)
            self.assertNotIn(child,main.PAID)
        requests = {int(n.attrib['requestIndex']):n.attrib for n in nodes[0].iter() if 'requestIndex' in n.attrib}
        self.assertEqual((requests[0]['enumGoal'],requests[0]['dwGoalParam1']),('QRT_NPC_TALK','10123006'))
        self.assertIn(',10013,2297]',requests[0]['szTraceText'])
        self.assertEqual((requests[1]['enumGoal'],requests[1]['dwGoalParam1'],requests[1]['nGoalParam2']),
                         ('QRT_ENTER_AREA','10013','80209'))
        self.assertEqual(main.TALKS[39719],{0:(10123006,2297)})
        self.assertEqual(main.STAGES[39619],(39719,39720))
        self.assertEqual(main.SCHOOL_TARGETS[39619],[])
        path = main.SCHOOL_PATHS[8]
        self.assertEqual(path[path.index(39618):path.index(39620)+1],(39618,39719,39720,39619,39721,39722,39620))
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[39619],REPORT)
        self.assertNotIn(39719,main.PRESENTATION_ON_ACCEPT)
        self.assertIn(39720,main.PRESENTATION_ON_ACCEPT)
        self.assertEqual(main.acceptance_presentations(39720),[q.build_result(q.ACCEPT_RSP,39720,0)])
        self.assertEqual(main.acceptance_presentations(39719),[])
        self.assertEqual(main.acceptance_presentations(39619),[])
        header = next(n.attrib for n in nodes[0].iter() if 'nMoneyReward' in n.attrib)
        self.assertEqual([header[k] for k in ('acceptEvent','q_acceptEvent','finishEvent',
            'q_finishEvent','commitEvent','q_commitEvent')],['']*6)
        self.assertEqual((header['nMoneyReward'],header['nExpReward'],header['nExpMaxLevel']),('500','50','30'))
        goods = [n.attrib for n in nodes[0].iter() if n.tag=='regularItemReward'
                 and 'dwItemReward' in n.attrib and n.attrib['enumItemType']!='QUEST_REWARD_ITEM_NONE']
        self.assertEqual(goods,[dict(dwItemReward='6009023',dwItemRewardName='None',
            enumItemType='QUEST_REWARD_ITEM_EQUIP',nItemRewardCount='1',nCareer='SHENDAO',bBinding='true'),
            dict(dwItemReward='2101001',dwItemRewardName='None',enumItemType='QUEST_REWARD_ITEM_SKILL',
                 nItemRewardCount='0',nCareer='ANY_MARTIALART',bBinding='true')])
        self.assertEqual(main.REWARDS[39619],dict(silver=500,experience=50,exp_max_level=30,goods=[
            dict(career=8,kind='equip',id=6009023,count=1,bound=True),
            dict(career=None,kind='skill',id=2101001,count=0,bound=True)]))

    def test_all_four_legacy_bits_preserve_carry_receipts_since_and_are_idempotent(self):
        for bits,qid,fields in ((0,39719,{}),(1,39720,{}),
                               (2,39719,{CARRY:True}),(3,39619,{REPORT:True})):
            with self.subTest(bits=bits):
                old = progress(39619,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)

    def test_children_local_progress_invalid_flags_and_no_rewind(self):
        for qid in (39719,39720):
            for bits in (0,1):
                row = progress(qid,bits)
                main.validate(row)
                self.assertEqual(main.restore_saved_story(row),row)
        for bits in (-1,4,True,False,1.0,'1',None):
            row = progress(39619,bits)
            self.assertEqual(main.restore_saved_story(row),row)
            with self.assertRaises(ValueError):main.validate(row)
        for qid in (39618,39719,39720,39619,39620):
            for field in (CARRY,REPORT):
                for value in (True,False,1,0,'true',None):
                    row = progress(qid,**{field:value})
                    if value is True and (qid,field) in ((39719,CARRY),(39619,REPORT)):
                        main.validate(row)
                    else:
                        with self.assertRaises(ValueError):main.validate(row)
        malformed = progress(39619,2,**{CARRY:True})
        self.assertEqual(main.restore_saved_story(malformed),malformed)
        with self.assertRaises(ValueError):main.validate(malformed)
        for qid in (39620,39621,39623):
            row = progress(qid,**({'shendao_39620_reported':True} if qid==39620 else {}))
            self.assertEqual(main.restore_saved_story(row),row)
            _,done = main.rows(row,1,row['since'])
            self.assertTrue({39719,39720,39619}<=done)

    def test_snapshot_parent_original_indices_children_local_ordinals(self):
        for row,child,parent_counts in ((progress(39719),39719,(0,0)),
                (progress(39719,1),39719,(0,0)),(progress(39720),39720,(1,0)),
                (progress(39720,1),39720,(1,0)),(progress(39619,**{REPORT:True}),None,(1,1))):
            held,_ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id),{39619} if child is None else {39619,child})
            self.assertEqual((by_id[39619].group_id,by_id[39619].counters),
                             (1362,(*parent_counts,0,0,0,0,0,0)))
            if child is not None:self.assertEqual(by_id[child].counters,(row['bits'],0,0,0,0,0,0,0))

    def test_narrow_scope_retains_39616_buff_since_adjacent_event_and_reward_tables(self):
        old = json.loads((OUT/'baseline/static/story_school_openings.json').read_text('utf8'))
        new = json.loads((OUT/'candidate/static/story_school_openings.json').read_text('utf8'))
        self.assertEqual(set(new['8']['stages'])-set(old['8']['stages']),{'39719','39720'})
        for key in ('39619','39719','39720'):new['8']['stages'].pop(key,None)
        old['8']['stages'].pop('39619')
        self.assertEqual(new,old)
        self.assertEqual((OUT/'candidate/static/story_quest_rewards.json').read_bytes(),
                         (OUT/'baseline/static/story_quest_rewards.json').read_bytes())
        trees = [ast.parse((OUT/side/'story_opening.py').read_text('utf8')) for side in ('baseline','candidate')]
        for name in ('bridge_effect_packets','_poll_main','school_poll','transfer_token'):
            methods = [next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name) for tree in trees]
            self.assertEqual(ast.dump(methods[0]),ast.dump(methods[1]),name)
        new_text = (OUT/'candidate/story_opening.py').read_text('utf8')
        self.assertIn("since = row['since'] if qid in (39716,39717,39718)",new_text)
        self.assertIn('(10013,39616):(18007,25)',new_text)
        self.assertNotIn('story_transfer(18007',new_text)
        from identity_fishing_waters import catalog
        from native_travel_catalog import tables
        region, = catalog().regions(10013,80209)
        target, = main.SCHOOL_TARGETS[39720]
        self.assertEqual((target['target'],target['second'],target['layer']),(10013,80209,0))
        self.assertEqual(target['region'],dict(shape=region['shape'],x=region['x'],y=region['y'],radius=region['radius']))
        self.assertEqual((region['instance_id'],region['z']),(301214,11047))
        evidence = json.loads((OUT/'source_evidence.json').read_text('utf8'))
        row = evidence['transfer']
        with Path(evidence['source_table']).open('rb') as stream:
            stream.seek(row['offset'])
            raw = stream.read(row['end_offset']-row['offset'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
        self.assertEqual(ET.fromstring(raw).attrib,tables()[1][18007])

    def test_original_native_accept_finish_fields_and_success_commit_dispatch(self):
        from static.calendar import protocol_quest_event_verify as native
        emu = native.emu
        cpu = emu.CPU(b'')
        bridge,accept,finish,qfinish,empty = (emu.OUTPUT+n for n in (0x10000,0x20000,0x21000,0x22000,0x23000))
        stack = cpu.get('rsp')
        cpu.write(stack+0x28,bridge,8)
        for offset,value in ((0x18,accept),(0x20,finish),(0x28,empty),(0x30,empty),(0x38,qfinish)):
            cpu.write(bridge+offset,value,8)
        for at,text in ((accept,'ShowNoviceGuideTip(5006)'),(finish,'TranferActor(18007)'),(qfinish,'local a = 1')):
            for i,value in enumerate(text.encode()+b'\0'):cpu.write(at+i,value,1)
        native.run_until(cpu,0x4d15110,0x4d15165)
        child = stack+0x1d0
        self.assertEqual(cpu.read(child+0x5b8,8),accept)
        self.assertEqual(cpu.read(child+0x5a8,8),finish)
        self.assertEqual(cpu.read(child+0x5d0,8),qfinish)
        self.assertEqual(cpu.read(child+0x5c8,8),empty)
        for ret in (0,-1):
            cpu = emu.CPU(b'')
            packet = emu.OUTPUT+0x10000
            cpu.reg['r14'] = packet
            cpu.write(packet+8,ret,4)
            native.run_until(cpu,0x1d6ad68,0x1d6ad73 if ret==0 else 0x1d6b15b)
        self.assertEqual(emu.instruction(0x1d6afe7).op_str,'0x24473a0')
        cpu = emu.CPU(b'')
        wrapper,owner,row,script = (emu.OUTPUT+n for n in (0x30000,0x31000,0x32000,0x33000))
        cpu.reg.update(rax=wrapper,rbp=emu.STACK+0x70000)
        cpu.write(wrapper,owner,8)
        cpu.write(owner+0x18,row,8)
        cpu.write(row+0x5a8,script,8)
        raw = b'TranferActor(18007)'
        for i,value in enumerate(raw+b'\0'):cpu.write(script+i,value,1)
        native.run_until(cpu,0x2447645,0x2447674)
        self.assertEqual(cpu.get('rdx'),script)
        self.assertEqual(cpu.get('r8'),script+len(raw))
        self.assertEqual(cpu.bytes(cpu.get('rdx'),len(raw)),raw)


class Shendao39619StoreTests(unittest.TestCase):
    def test_old_four_states_atomic_failure_read_only_load_and_cold_retry(self):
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
            state.story_opening = progress(39719)
            store._commit(state)
            store = open_store()
            store._commit(copy.deepcopy(store.state))
            state = copy.deepcopy(store.state)
            baseline = json.loads(path.read_bytes())
            for bits in range(4):
                with self.subTest(bits=bits):
                    document = dict(baseline,story_opening=progress(39619,bits))
                    path.write_text(json.dumps(document),encoding='utf8')
                    raw = path.read_bytes()
                    loaded = open_store()
                    expected = copy.deepcopy(replace(state,story_opening=main.restore_saved_story(document['story_opening'])))
                    self.assertEqual(loaded.state,expected)
                    self.assertEqual(path.read_bytes(),raw)
                    live = loaded.state
                    with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39619 migration failed')) as write:
                        with self.assertRaises(OSError):loaded._commit(copy.deepcopy(live))
                        write.assert_called_once()
                    self.assertIs(loaded.state,live)
                    self.assertEqual(path.read_bytes(),raw)
                    self.assertEqual(open_store().state,expected)
                    loaded._commit(copy.deepcopy(live))
                    self.assertEqual(open_store().state,expected)
                    saved = json.loads(path.read_bytes())
                    self.assertEqual({k:v for k,v in saved.items() if k!='story_opening'},
                                     {k:v for k,v in baseline.items() if k!='story_opening'})
            for bits in (-1,4,True,False,1.0,'1',None):
                path.write_text(json.dumps(dict(baseline,story_opening=progress(39619,bits))),encoding='utf8')
                raw = path.read_bytes()
                with self.assertRaises(PurchaseError):open_store()
                self.assertEqual(path.read_bytes(),raw)


class Shendao39619SessionTests(unittest.TestCase):
    def checkpoint(self,qid=39619,bits=0,**fields):
        from static import test_story_opening as opening
        self.flow = opening.OpeningTests()
        with patch.object(tempfile,'tempdir',str(OUT)):self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        flow = self.flow
        self.assertTrue(flow.fixture.root.is_relative_to(OUT))
        flow.start(8)
        flow.session.close()
        document = json.loads(flow.store.path.read_bytes())
        document['story_opening'] = progress(qid,bits,**fields)
        document['travel']['location'] = dict(main.SCHOOLS[8]['destination'])
        flow.store.path.write_text(json.dumps(document),encoding='utf8')
        packets = self.reload()
        self.addCleanup(lambda:flow.session.close())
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
        for qid in (39719,39720,39619):
            self.assertNotIn(q.build_result(q.COMMIT_RSP,qid,0),packets)
            self.assertNotIn(q.build_result(q.ACCEPT_RSP,qid,0),packets)
        return packets

    def failed_write(self,action,raises=False):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39619 Store write failed')) as write:
            if raises:
                with self.assertRaises(OSError):action()
                packets = []
            else:packets = self.unchanged(action)
            write.assert_called_once()
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        return packets

    def area(self,x=47889,y=140373,layer=0):
        with self.flow.area_sample(x,y,11047,layer):
            return self.flow.session.calendar.force_quick.story.poll()

    def pay_parent(self):
        import actor_experience_state
        flow = self.flow
        if flow.store.state.story_opening.get('shendao_39720_finish_transfer'):
            self.unchanged(lambda:flow.submit(39619,-1))
            packets = flow.session.calendar.force_quick.story.poll()
            self.assertIn(0x3fd,[int.from_bytes(p[4:8],'big') for p in packets])
            self.assertEqual(flow.store.state.travel['pending']['teleport_id'],18007)
            flow.send(0xd47,struct.pack('>III',10013,0,0))
            self.assertIsNone(flow.store.state.travel['pending'])
        before = copy.deepcopy(flow.store.state)
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        skills = flow.session.active[0]
        self.assertTrue(2101001 in flow.session.profile['skills'] or 2101001 in skills.groups)
        learn = skills.learn_packet
        failed = self.failed_write(lambda:flow.submit(39619,-1))
        self.assertNotIn(learn,failed)
        self.reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        learn = flow.session.active[0].learn_packet
        packets = flow.submit(39619)
        self.assertEqual(packets.count(learn),1)
        paid = copy.deepcopy(flow.store.state)
        self.assertEqual(paid.story_opening['quest'],39721)
        self.assertNotIn(REPORT,paid.story_opening)
        self.assertNotIn(CARRY,paid.story_opening)
        self.assertEqual(paid.wallets['bound_silver'],before.wallets.get('bound_silver',0)+500)
        self.assertEqual(paid.actor_experience,expected.actor_experience)
        count = lambda state:sum(i.template_id==6009023 and bool(i.flags&1) for i in state.items)
        self.assertEqual(count(paid),count(before)+1)
        added = [i for i in paid.items if i not in before.items]
        self.assertEqual(len(added),1)
        from native_items import EquipmentItem
        self.assertIsInstance(added[0],EquipmentItem)
        self.assertEqual((added[0].template_id,added[0].flags&1),(6009023,1))
        self.assertEqual(paid.equipped,before.equipped)
        self.assertEqual(paid.travel,before.travel)
        self.assertEqual(paid.social,before.social)
        self.assertEqual(len(main.reward_tokens(paid.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        duplicate = self.unchanged(lambda:flow.submit(39619,-1))
        self.assertNotIn(learn,duplicate)
        self.reload()
        for name in ('story_opening','wallets','actor_experience','items','equipped','travel'):
            self.assertEqual(getattr(flow.store.state,name),getattr(paid,name))
        duplicate = self.unchanged(lambda:flow.submit(39619,-1))
        self.assertNotIn(flow.session.active[0].learn_packet,duplicate)

    def test_formal_npc_then_area_failures_cold_reload_accept_finish_and_reward_once(self):
        cold = self.checkpoint()
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening['quest'],39719)
        before = copy.deepcopy(flow.store.state)
        frames = []
        def record(label,packets):
            frames.append(dict(label=label,packets=[dict(opcode=hex(int.from_bytes(p[4:8],'big')),hex=p.hex()) for p in packets]))
            return packets
        record('cold_old0',cold)
        self.unchanged(lambda:flow.submit(39619,-1))
        self.unchanged(lambda:flow.submit(39719,-1))
        self.unchanged(lambda:flow.talk(39719,1,2297))
        wrong_actor = flow.session.npcs.points['2290']['actor']
        self.unchanged(lambda:flow.send(q.NPC_TALK_REQ,struct.pack('>IQi',39719,wrong_actor,0)))
        # 位1原区域已进入也不能越过阿暖原子，且不产生generic完成。
        self.unchanged(self.area)
        self.failed_write(lambda:flow.talk(39719,0,2297))
        self.reload()
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        record('npc_arg0',flow.talk(39719,0,2297))
        self.unchanged(lambda:flow.talk(39719,0,2297))
        record('failed_first_submit',self.failed_write(lambda:flow.submit(39719,-1)))
        record('cold_after_first_failure',self.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        accepted = record('successful_first_submit',flow.submit(39719))
        accept = q.build_result(q.ACCEPT_RSP,39720,0)
        self.assertEqual(accepted.count(accept),1)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39720,0))
        record('duplicate_first_submit',self.unchanged(lambda:flow.submit(39719,-1)))
        record('cold_after_accept',self.reload())
        self.unchanged(lambda:flow.submit(39619,-1))
        self.unchanged(lambda:flow.submit(39720,-1))
        self.unchanged(lambda:self.area(layer=1))
        self.unchanged(lambda:self.area(x=48489))
        self.unchanged(lambda:self.area(x=48490))
        with patch.object(flow.session.npcs,'_refresh_native_position',return_value=None):
            self.unchanged(lambda:flow.session.calendar.force_quick.story.poll())
        self.failed_write(self.area,raises=True)
        record('cold_after_area_failure',self.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],0)
        packets = record('area_original80209',self.area())
        self.assertIn(q.build_events([(1,(39720,0,1,None))]),packets)
        self.assertNotIn(q.COMMIT_RSP,[int.from_bytes(p[4:8],'big') for p in packets])
        self.unchanged(self.area)
        record('failed_second_submit',self.failed_write(lambda:flow.submit(39720,-1)))
        record('cold_after_second_failure',self.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        success = record('successful_second_submit',flow.submit(39720))
        finish = q.build_result(q.COMMIT_RSP,39720,0)
        self.assertEqual(success.count(finish),1)
        self.assertLess(success.index(finish),next(i for i,p in enumerate(success) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT))
        self.assertEqual(flow.store.state.story_opening['quest'],39619)
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        record('duplicate_second_submit',self.unchanged(lambda:flow.submit(39720,-1)))
        record('cold_after_finish',self.reload())
        record('cold_duplicate_second_submit',self.unchanged(lambda:flow.submit(39720,-1)))
        all_packets = [bytes.fromhex(p['hex']) for frame in frames for p in frame['packets']]
        self.assertEqual(all_packets.count(accept),1)
        self.assertEqual(all_packets.count(finish),1)
        for script in (b'ShowNoviceGuideTip(5006)',b'TranferActor(18007)'):
            self.assertFalse(any(script in p for p in all_packets))
        for name in ('wallets','actor_experience','items','equipped','travel','social'):
            self.assertEqual(getattr(flow.store.state,name),getattr(before,name))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        (OUT/'formal_packets.json').write_text(json.dumps(dict(
            scope='正式Session/临时Store阶段夹具，标准回包分发合同；没有运行客户端Lua/传送',
            frames=frames),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        self.pay_parent()

    def test_later_area_carry_survives_failed_submit_cold_login_and_needs_no_repeat_area(self):
        self.checkpoint(bits=2)
        flow = self.flow
        self.assertEqual(flow.store.state.story_opening['quest'],39719)
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        flow.talk(39719,0,2297)
        self.failed_write(lambda:flow.submit(39719,-1))
        self.reload()
        self.assertIs(flow.store.state.story_opening[CARRY],True)
        accept = q.build_result(q.ACCEPT_RSP,39720,0)
        self.assertEqual(flow.submit(39719).count(accept),1)
        self.assertNotIn(CARRY,flow.store.state.story_opening)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39720,1))
        self.reload()
        self.unchanged(lambda:flow.submit(39619,-1))
        self.failed_write(lambda:flow.submit(39720,-1))
        self.reload()
        flow.submit(39720)
        self.pay_parent()

    def test_old_first_done_and_both_done_keep_parent_unpaid_without_replaying_accept(self):
        for bits in (1,3):
            with self.subTest(bits=bits):
                packets = self.checkpoint(bits=bits)
                flow = self.flow
                self.assertNotIn(q.build_result(q.ACCEPT_RSP,39720,0),packets)
                self.assertNotIn(q.build_result(q.COMMIT_RSP,39720,0),packets)
                if bits==1:
                    self.assertEqual(flow.store.state.story_opening['quest'],39720)
                    self.unchanged(lambda:flow.submit(39719,-1))
                    self.area()
                    flow.submit(39720)
                self.assertEqual(flow.store.state.story_opening['quest'],39619)
                self.assertIs(flow.store.state.story_opening[REPORT],True)
                self.pay_parent()

    def test_empty_parent_without_report_cannot_submit(self):
        self.checkpoint()
        proposed = copy.deepcopy(self.flow.store.state)
        proposed.story_opening = progress(39619)
        self.flow.store._commit(proposed)
        self.unchanged(lambda:self.flow.submit(39619,-1))

    def test_previous_completed_event_checkpoint_durable_submit_enters_first_child_without_scripts(self):
        # 仅使用已完成18205阶段夹具，未回放凤羽殿、未伪造generic达成。
        done = main.EVENT_END[39618]
        self.checkpoint(39618,done)
        flow = self.flow
        self.failed_write(lambda:flow.submit(39618,-1))
        self.reload()
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39618,done))
        packets = flow.submit(39618)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(39719,0))
        self.assertNotIn(q.build_result(q.ACCEPT_RSP,39720,0),packets)
        self.assertNotIn(q.build_result(q.COMMIT_RSP,39720,0),packets)
        self.assertIsNone(flow.store.state.travel['instance'])
        self.assertIsNone(flow.store.state.travel['pending'])
        story = flow.session.calendar.force_quick.story
        self.assertIsNone(story.bridge_effect)

if __name__=='__main__':unittest.main()
