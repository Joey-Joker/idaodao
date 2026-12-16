"""27125唯一原子27127：源、旧档迁移、隔离Store及正式Session协议。

Session从临时磁盘旧27125检查点冷加载；之后仅真实菜单、技能、提交推进。
不宣称从fresh可达，不在运行中写剧情、等级、装备、HP或死亡状态。
"""
import ast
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
REPORT = 'qinglong_head_reported'


def progress(qid, bits=0, **fields):
    path = main.SCHOOL_PATHS[4]
    return dict(quest=qid, bits=bits, since=1700000000,
                receipt=[f"{'a'*32}.{stage:064x}" for stage in path[:path.index(qid)] if stage in main.PAID],
                **fields)


class Tangmen27125SourceMigrationTests(unittest.TestCase):
    def test_exact_three_source_spans_child_accept_event_and_parent_reward(self):
        document = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        ranges = [r for r in document['source_evidence']['verified_exact_byte_ranges'] if r['parent']==27125]
        self.assertEqual([(r['offset'],r['end_offset']) for r in ranges],
                         [(1421169392,1421182391),(1421181846,1421182352),(1421172381,1421172704)])
        nodes = {}
        with Path(document['source_evidence']['table']).open('rb') as stream:
            for row in ranges:
                stream.seek(row['offset'])
                raw = stream.read(row['end_offset']-row['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                nodes[row['kind']] = ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
        self.assertEqual(nodes['child'].attrib['acceptEvent'],
                         'AddNpcTalkTime(10116011,"擒贼擒王，先把他们的头目打倒！",3,3)')
        self.assertEqual([int(n.attrib['v']) for n in nodes['child'].findall('vecRequestIndex/vecRequestIndex')],[0])
        request = nodes['request'].attrib
        self.assertEqual([request[k] for k in ('enumGoal','dwGoalParam1','nGoalParam2','szTraceText')],
                         ['QRT_KILL_MONSTER_ASSOCIATION','20116016','1','[PathMon,青龙头目,10005,401]'])
        parent = nodes['parent']
        self.assertEqual((parent.attrib['nMoneyReward'],parent.attrib['nExpReward']),('50','50'))
        rewards = [r.attrib for r in parent.findall('regularItemReward/regularItemReward') if int(r.attrib['dwItemReward'])]
        self.assertEqual([(r['dwItemReward'],r['nItemRewardCount'],r['bBinding']) for r in rewards],
                         [('6015023','1','true')])

    def test_runtime_has_only_one_original_child_and_parent_report(self):
        document = json.loads((ROOT/'static/story_tangmen_child_route_candidate.json').read_text('utf8'))
        self.assertEqual(main.STAGES.get(27125),(27127,))
        for stage in (27125,27127):
            self.assertEqual(main.SCHOOLS[4]['stages'][str(stage)],document['candidate_school_stages_patch'][str(stage)])
        self.assertEqual(main.SCHOOL_TARGETS[27125],[])
        self.assertEqual(main.SCHOOL_TARGETS[27127],
                         [dict(index=0,kind='QRT_KILL_MONSTER_ASSOCIATION',target=20116016,second=1,instance=401)])
        self.assertEqual(main.SCHOOL_RADICES[27127],(2,))
        path = main.SCHOOL_PATHS[4]
        self.assertEqual(path[path.index(27120):path.index(27130)+1],(27120,27127,27125,27130))
        self.assertEqual(main.CHAPTER_REPORT_FIELDS[27125],REPORT)
        self.assertEqual([qid for qid,field in main.CHAPTER_REPORT_FIELDS.items() if field==REPORT],[27125])
        self.assertIn(27127,main.PRESENTATION_ON_ACCEPT)
        self.assertIn(q.build_result(q.ACCEPT_RSP,27127,0),main.acceptance_presentations(27127))
        self.assertNotIn(27127,main.REWARDS)
        self.assertNotIn(27127,main.PAID)
        self.assertEqual(main.REWARDS[27125],dict(silver=50,experience=50,exp_max_level=30,
                         goods=[dict(career=None,kind='equip',id=6015023,count=1,bound=True)]))

    def test_legacy_zero_one_maps_losslessly_and_is_idempotent(self):
        for bits,qid,fields in ((0,27127,{}),(1,27125,{REPORT:True})):
            with self.subTest(bits=bits):
                old = progress(27125,bits)
                before = copy.deepcopy(old)
                restored = main.restore_saved_story(old)
                self.assertEqual(restored,dict(old,quest=qid,bits=0,**fields))
                self.assertEqual(old,before)
                self.assertEqual(restored['since'],before['since'])
                self.assertEqual(restored['receipt'],before['receipt'])
                main.validate(restored)
                self.assertEqual(main.restore_saved_story(restored),restored)

    def test_invalid_bits_and_report_are_not_normalized_or_reassigned(self):
        for bits in (-1,2,3,True,False,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                old = progress(27125,bits)
                self.assertEqual(main.restore_saved_story(old),old)
                with self.assertRaises(ValueError):
                    main.validate(main.restore_saved_story(old))
        old = progress(27125)
        old['quest'] = 27125.0
        self.assertEqual(main.restore_saved_story(old),old)
        with self.assertRaises(ValueError):
            main.validate(old)
        for qid in (27120,27127,27125,27130):
            for value in (True,False,1,0,'true',None):
                with self.subTest(qid=qid,report=repr(value)):
                    row = progress(qid,**{REPORT:value})
                    if qid==27125 and value is True:
                        main.validate(row)
                        self.assertEqual(main.restore_saved_story(row),row)
                    else:
                        with self.assertRaises(ValueError):
                            main.validate(row)
        row = progress(27125,1,**{REPORT:True})
        self.assertEqual(main.restore_saved_story(row),row)
        with self.assertRaises(ValueError):
            main.validate(row)

    def test_snapshots_counts_and_past_parent_never_rewinds(self):
        for row,held_ids,parent_count in ((progress(27127),{27125,27127},0),
                                         (progress(27127,1),{27125,27127},0),
                                         (progress(27125,**{REPORT:True}),{27125},1)):
            held,_ = main.rows(row,1,row['since'])
            by_id = {r.quest_id:r for r in held}
            self.assertEqual(set(by_id),held_ids)
            self.assertEqual((by_id[27125].group_id,by_id[27125].counters),(903,(parent_count,0,0,0,0,0,0,0)))
            if 27127 in by_id:
                self.assertEqual((by_id[27127].group_id,by_id[27127].counters),(900903,(row['bits'],0,0,0,0,0,0,0)))
        for qid in (27130,27135,27141,27155):
            row = progress(qid)
            main.validate(row)
            self.assertEqual(main.restore_saved_story(row),row)
            held,done = main.rows(row,1,row['since'])
            self.assertTrue({27127,27125} <= done)
            self.assertTrue({27127,27125}.isdisjoint(r.quest_id for r in held))

    def test_transport_set_and_both_consumers_use_current_child_stage(self):
        from story_places import QUEST_TRANSPORTS
        stages,mid,identity,root,transfer = QUEST_TRANSPORTS[1011610500]
        self.assertEqual(stages,(27095,27120,27125,27127,27130,27135,27140,27141,27142,27143,27144))
        self.assertEqual((mid,identity,root,transfer),(10005,(403,10116105),1011610500,1040))
        parent = main.SCHOOLS[4]['stages']['27125']
        child = main.SCHOOLS[4]['stages']['27127']
        self.assertEqual(child['transport_npcs'],parent['transport_npcs'])
        for name,condition in (
                ('native_world_npcs.py','stage in stages'),
                ('native_instances.py',"self.mall.store.state.story_opening.get('quest') in passage[0]")):
            tree = ast.parse((ROOT/name).read_text('utf8'))
            self.assertTrue(any(isinstance(n,ast.Compare) and ast.unparse(n)==condition for n in ast.walk(tree)),name)
        self.assertEqual(main.active_story_groups(progress(27127),10005),{401})
        self.assertEqual(main.active_story_groups(progress(27127,1),10005),set())

    def test_kill_credit_requires_original_map_instance_template_and_never_counts_twice(self):
        for mid,instance,template in ((10001,401,20116016),(10005,402,20116016),(10005,401,20116015)):
            row = progress(27127)
            before = copy.deepcopy(row)
            main.credit_school_kill(row,mid,instance,template)
            self.assertEqual(row,before)
        row = progress(27127)
        main.credit_school_kill(row,10005,401,20116016)
        self.assertEqual(main.school_counts(27127,row['bits']),[1])
        main.credit_school_kill(row,10005,401,20116016)
        self.assertEqual(main.school_counts(27127,row['bits']),[1])


class Tangmen27125StoreTests(unittest.TestCase):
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
        return self.store_type(self.path,self.actor,self.policies,
                               initial_wallets={'coin':123,'bound_silver':25},
                               wall_clock=lambda:1700000000.,mono_clock=lambda:100.,**kwargs)

    def legacy_file(self,bits):
        document = copy.deepcopy(self.template)
        document['story_opening'] = progress(27125,bits)
        self.path.write_text(json.dumps(document,ensure_ascii=False),encoding='utf8')
        return self.path.read_bytes()

    def test_both_legacy_states_preserve_all_assets_travel_receipts_and_cold_reload(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                expected = main.restore_saved_story(progress(27125,bits))
                loaded = self.open_store()
                self.assertEqual(loaded.state,replace(self.assets,story_opening=expected))
                self.assertEqual(self.path.read_bytes(),old)
                loaded._commit(copy.deepcopy(loaded.state))
                disk = json.loads(self.path.read_bytes())
                self.assertEqual(disk['story_opening'],expected)
                self.assertEqual({k:v for k,v in disk.items() if k!='story_opening'},
                                 {k:v for k,v in self.template.items() if k!='story_opening'})
                saved = self.path.read_bytes()
                self.assertEqual(self.open_store().state,loaded.state)
                self.assertEqual(self.path.read_bytes(),saved)

    def test_migration_save_failure_is_atomic_and_retry_does_not_pay(self):
        for bits in (0,1):
            with self.subTest(bits=bits):
                old = self.legacy_file(bits)
                store = self.open_store()
                live = store.state
                before = copy.deepcopy(live)
                with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('27125 migration write failed')):
                    with self.assertRaises(OSError):
                        store._commit(copy.deepcopy(live))
                self.assertIs(store.state,live)
                self.assertEqual(store.state,before)
                self.assertEqual(self.path.read_bytes(),old)
                self.assertEqual(self.open_store().state,before)
                store._commit(copy.deepcopy(live))
                self.assertEqual(self.open_store().state,before)

    def test_invalid_old_bits_fail_store_decode_without_writing(self):
        from native_purchase_store import PurchaseError
        for bits in (-1,2,True,False,'1',None,1.0):
            with self.subTest(bits=repr(bits)):
                raw = self.legacy_file(bits)
                with self.assertRaises(PurchaseError):
                    self.open_store()
                self.assertEqual(self.path.read_bytes(),raw)


class Tangmen27125SessionTests(unittest.TestCase):
    def legacy_session(self,bits):
        # 仅构造待迁移磁盘旧档；冷选角后不再写游标、等级、装备、HP或死亡。
        from static import test_story_opening as opening
        from native_dungeon_runtime import MAPS,POLICY
        from static.world_mobs.test_world_mob_runtime import Clock,Terrain
        self.flow = opening.OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.addCleanup(lambda:self.flow.session.close())
        flow = self.flow
        (flow.fixture.root/'offline_dungeon_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))),encoding='utf8')
        (flow.fixture.root/'offline_world_mob_rules.json').write_text(
            json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')),encoding='utf8')
        flow.start(4)
        self.assertEqual(flow.session.role['level'],1)
        self.assertTrue(flow.store.path.is_relative_to(flow.fixture.root))
        path = flow.store.path
        flow.session.close()
        document = json.loads(path.read_bytes())
        document['story_opening'] = progress(27125,bits)
        document['travel']['location'] = dict(main.SCHOOLS[4]['destination'])
        path.write_text(json.dumps(document,ensure_ascii=False),encoding='utf8')
        self.clock,self.terrain = Clock(),Terrain()
        self.cold_reload()

    def bind(self):
        session = self.flow.session
        self.enterContext(patch.object(session.npcs,'terrain',self.terrain))
        self.enterContext(patch.object(session.npcs,'clock',self.clock))
        self.enterContext(patch.object(session.world_mobs,'terrain',self.terrain))
        self.enterContext(patch.object(session.world_mobs,'clock',self.clock))
        self.enterContext(patch.object(session.active[0],'clock',self.clock))
        self.enterContext(patch.object(session.active[0].entry_skills,'clock',self.clock))

    def cold_reload(self):
        from build_scene_probe import decode_scene
        flow = self.flow
        flow.session = flow.fixture.session = flow.fixture.fresh()
        flow.fixture.login(flow.session)
        packets = flow.fixture.select(flow.session,flow.role)
        self.bind()
        flow.store = flow.session.active[2].store
        location = decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        return flow.send(0xd47,struct.pack('>III',location['map_id'],0,0))

    def unchanged_submit(self,qid):
        flow = self.flow
        live,before,raw = flow.store.state,copy.deepcopy(flow.store.state),flow.store.path.read_bytes()
        packets = flow.submit(qid,-1)
        self.assertIs(flow.store.state,live)
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertNotIn(q.EVENT_NOTIFY,[int.from_bytes(p[4:8],'big') for p in packets])
        return packets

    def meet_transport(self):
        from npc_protocol import build_npc_talk_response
        flow = self.flow
        world = flow.session.npcs
        point = world.points['403']
        self.terrain.pos = point['x'],point['y'],1000,point['layer']
        self.clock.now = max(self.clock.now+1,world.retry_at)
        world.poll_replies()
        if world.pending:
            self.terrain.complete()
            world.poll_replies()
        self.assertIn(point['actor'],world.visible)
        packets = flow.send(0xcdc,struct.pack('>Q',point['actor']))
        self.assertIn(build_npc_talk_response(point['actor'],[1011610500],npc_type=1),packets)
        return point['actor']

    def assert_parent_reward(self,before):
        import actor_experience_state
        flow = self.flow
        expected = copy.deepcopy(before)
        actor_experience_state.credit(expected,dict(flow.session.role),50)
        count = sum(1 for i in before.items if i.template_id==6015023 and i.flags&1)
        packets = flow.submit(27125)
        self.assertEqual(flow.store.state.story_opening['quest'],27130)
        self.assertNotIn(REPORT,flow.store.state.story_opening)
        self.assertEqual(flow.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+50)
        self.assertEqual(flow.store.state.actor_experience,expected.actor_experience)
        self.assertEqual(sum(1 for i in flow.store.state.items if i.template_id==6015023 and i.flags&1),count+1)
        self.assertEqual(len(main.reward_tokens(flow.store.state.story_opening)),len(main.reward_tokens(before.story_opening))+1)
        self.assertIn(q.build_result(q.ACCEPT_RSP,27130,0),packets)
        self.unchanged_submit(27125)
        paid = copy.deepcopy(flow.store.state)
        self.cold_reload()
        self.assertEqual(flow.store.state.story_opening,paid.story_opening)
        self.assertEqual(flow.store.state.items,paid.items)
        self.assertEqual(flow.store.state.actor_experience,paid.actor_experience)
        self.assertEqual(flow.store.state.wallets,paid.wallets)
        self.unchanged_submit(27125)

    def test_original_menu_retains_child_real_skill_kill_child_commit_parent_reward_and_reload(self):
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        from native_travel_catalog import tables,transfer_location
        from npc_protocol import build_npc_function_response
        from static.world_mobs.test_world_mob_runtime import request
        self.legacy_session(0)
        flow = self.flow
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(27127,0))
        self.unchanged_submit(27125)
        self.unchanged_submit(27127)
        guide = self.meet_transport()
        row = copy.deepcopy(flow.store.state.story_opening)
        select = lambda:flow.send(0x151a,struct.pack('>QiI',guide,1011610500,0))
        packets = select()
        self.assertIn(build_npc_function_response(guide,1011610500,error=0),packets)
        self.assertIn(0x3fd,map(lambda p:int.from_bytes(p[4:8],'big'),packets))
        self.assertEqual(flow.store.state.story_opening,row)
        pending = copy.deepcopy(flow.store.state.travel['pending'])
        self.assertEqual(pending['teleport_id'],1040)
        self.assertEqual(pending['target'],transfer_location(tables()[1][1040]))
        select()
        self.assertEqual(flow.store.state.travel['pending'],pending)
        flow.send(0xd47,struct.pack('>III',10005,0,0))
        self.bind()
        self.assertEqual(flow.store.state.travel['location'],pending['target'])
        self.assertEqual(flow.store.state.story_opening,row)
        self.cold_reload()
        self.assertEqual(flow.store.state.story_opening,row)
        mobs = flow.session.world_mobs
        self.assertEqual(main.active_story_groups(row,10005),{401})
        point = mobs.points['401']
        self.assertEqual(point['template_id'],20116016)
        self.terrain.pos = point['x']-40,point['y'],1000,point['layer']
        self.clock.now += 3
        mobs.poll_replies()
        if mobs.pending:
            self.terrain.complete()
            mobs.poll_replies()
        entry = mobs.entries['401']
        self.assertTrue(entry['alive'])
        self.assertIn(entry['actor'],mobs.visible)
        skills = flow.session.active[0]
        spell = (ROOTS | DIRECT_ONLY)[4]
        for attempt in range(96):
            self.assertGreater(flow.store.state.powers[0][0],0,'自然死亡须报告，不写HP或跳过')
            raw = request(spell,2000+attempt,entry['actor'],actor=flow.role['actor_id'])
            flow.session.handle_request(0x172,raw)
            for _ in range(12):
                self.clock.now += .1
                mobs.accepted(skills.poll_replies())
            if not entry['alive']:
                break
        self.assertFalse(entry['alive'],(entry,skills.entry_skills.last_result))
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        dead_before = copy.deepcopy(flow.store.state.story_opening)
        flow.session.handle_request(0x172,raw)
        self.assertEqual(flow.store.state.story_opening,dead_before)
        self.cold_reload()
        self.assertEqual(flow.store.state.story_opening,dead_before)
        self.assertEqual(main.active_story_groups(dead_before,10005),set())
        before = copy.deepcopy(flow.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('child commit failed')):
            self.unchanged_submit(27127)
        flow.submit(27127)
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(27125,0))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        for field in ('items','equipped','wallets','actor_experience','travel'):
            self.assertEqual(getattr(flow.store.state,field),getattr(before,field))
        self.assertEqual(flow.store.state.story_opening['receipt'],before.story_opening['receipt'])
        self.unchanged_submit(27127)
        self.cold_reload()
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('parent reward failed')):
            self.unchanged_submit(27125)
        self.assert_parent_reward(copy.deepcopy(flow.store.state))

    def test_legacy_completed_target_cold_reload_keeps_parent_reward_pending_once(self):
        self.legacy_session(1)
        flow = self.flow
        self.assertEqual((flow.store.state.story_opening['quest'],flow.store.state.story_opening['bits']),(27125,0))
        self.assertIs(flow.store.state.story_opening[REPORT],True)
        before = copy.deepcopy(flow.store.state)
        self.unchanged_submit(27127)
        self.cold_reload()
        self.assertEqual(flow.store.state.story_opening,before.story_opening)
        self.assertEqual(flow.store.state.items,before.items)
        self.assertEqual(flow.store.state.actor_experience,before.actor_experience)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('legacy parent reward failed')):
            self.unchanged_submit(27125)
        self.assert_parent_reward(copy.deepcopy(flow.store.state))


if __name__=='__main__':
    unittest.main()
