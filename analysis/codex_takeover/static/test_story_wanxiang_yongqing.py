"""山门永清原资源、死亡提案和无生产路由替换的完整实战验收。"""
import copy
import hashlib
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

import story_wanxiang_yongqing as yongqing


ROOT = Path(__file__).resolve().parents[1]


class YongqingSourceTests(unittest.TestCase):
    def test_extracted_rows_match_actual_table_sfc_and_common(self):
        from compression import zstd
        data = yongqing.DATA
        table_rows = [v for v in data['resources'].values() if 'offset' in v]
        table_rows += list(data['npcs'].values()) + data['menus']
        with Path(data['source']['table']).open('rb') as handle:
            for row in table_rows:
                with self.subTest(offset=row['offset']):
                    expected = row['xml'].encode('utf8')
                    handle.seek(row['offset'])
                    raw = handle.read(len(expected))
                    self.assertEqual(raw, expected)
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        with Path(data['source']['cache']).open('rb') as handle:
            for row in data['resources'].values():
                if 'frame' not in row:
                    continue
                handle.seek(row['frame']-4)
                size, = struct.unpack('<I', handle.read(4))
                raw = zstd.decompress(handle.read(size))
                self.assertEqual(raw.decode('utf8'), row['xml'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        common = (ROOT/data['source']['common']).read_bytes()
        self.assertEqual(hashlib.sha256(common).hexdigest(), data['source']['common_sha256'])

    def test_original_plane_entry_event_and_eleven_liao_units(self):
        data, stage = yongqing.DATA, yongqing.STAGE
        self.assertEqual((data['parent'], data['quest'], data['event'], data['map']),
                         (9202, 17207, 18757, 521729))
        self.assertFalse(data['resources']['local_quest_alias']['original_table_quest_found'])
        self.assertEqual(data['resources']['quest']['attributes']['dwGroupID'],'989')
        self.assertEqual(stage['chapter'],900989)
        plane = data['resources']['plane']['attributes']
        self.assertEqual([plane[k] for k in ('dwPlaneId','dwMapId','dwNormalMapId','dwRegionId')],
                         ['521729','521729','10097','80037'])
        self.assertEqual(stage['entry_region'], dict(x=161304,y=244099,z=46630,layer=0,
                                                    shape='AREA_SHAPE_CIRCLE',radius=300))
        self.assertEqual(stage['targets'], [dict(index=0,kind='QRT_COMPLETE_EVENT',
                                                 target=18757,second=0,instance=300042)])
        points = {int(p.get('InstanceID')):p.attrib for p in
                  ET.fromstring(data['resources']['MonsterPointConfig.xml']['xml'].replace('[XlsProp]','XlsProp')).iter('PointCfg')
                  if p.get('TypeId')}
        self.assertEqual([p['slot'] for p in data['combat']], list(range(8,19)))
        for enemy in data['combat']:
            point = points[enemy['slot']]
            self.assertEqual(enemy['template'], int(point['TypeId']))
            self.assertEqual([enemy[k] for k in ('x','y','z','layer','direction')],
                             [int(point[k]) for k in ('PosX','PosY','PosZ','AlignedLayer','Direction')])
            attrs = data['npcs'][str(enemy['template'])]['attributes']
            self.assertEqual([attrs[k] for k in ('nMAX_HP','nLevel','dwGang','dwAttitude')],
                             ['25000','93','9','2'])
            self.assertNotIn('dwFightingAI', attrs)
        self.assertEqual((yongqing.QUESTION,yongqing.DONE), (2047,2048))

    def test_original_menu_chain_and_no_invented_timed_dialogue(self):
        nodes = {int(m['attributes']['iId']):m for m in yongqing.DATA['menus']}
        self.assertEqual(set(nodes), {1014045400,1014045401,1014045402})
        for parent, child in ((1014045400,1014045401),(1014045401,1014045402)):
            row = nodes[parent]
            self.assertEqual(row['attributes']['iEntryID'], '10140454')
            self.assertEqual(row['attributes']['iFunc_type'], '0')
            self.assertIn(str(child), [c['attributes'].get('v') for c in row['children']
                                      if c['tag']=='child_idx'])
        leaf = nodes[yongqing.CONTINUE]['attributes']
        self.assertEqual((leaf['iFunc_type'],leaf['iEvent_group']), ('50','11'))
        self.assertEqual([nodes[i]['attributes']['szTitle'] for i in sorted(nodes)],
                         ['眷主言重了，这是我等之责。','眷主有何建议？','眷主所言甚是。'])
        common = (ROOT/yongqing.DATA['source']['common']).read_text('utf8')
        self.assertNotIn('AddNpcTalkTime', common)
        self.assertIn('"山海难逾", "询问孔清瑟情势如何"', common)
        self.assertIn('"击退来犯的辽军", 1, 1, "", 11', common)


class YongqingTransactionTests(unittest.TestCase):
    def setUp(self):
        context = dict(id=91,map_id=yongqing.MAP,plane_id=yongqing.MAP,phase='active',
                       hp={},dead=[],casts=[])
        self.state = SimpleNamespace(story_opening=dict(wanxiang=dict(quest=yongqing.QUEST,bits=0)),
                                     travel=dict(instance=context,pending=None),powers={0:(100,100)})
        points = {str(p['instance_id']):{} for p in yongqing.STAGE['scene_npcs']['npcs']}
        self.d = SimpleNamespace(store=SimpleNamespace(state=self.state),context=context,
                                 active=lambda:True,c=SimpleNamespace(npcs=SimpleNamespace(points=points)),
                                 dungeon_units={})
        spec = SimpleNamespace(quest=yongqing.QUEST,event=yongqing.EVENT,done=yongqing.DONE)
        self.event = yongqing.WanxiangYongqing(self.d,spec)
        for number, row in enumerate(self.event.waves[0], 101):
            self.d.dungeon_units[number] = dict(actor=number,row=row,hp=(25000,25000))
            context['hp'][str(number)] = [25000,25000]

    def test_multi_target_deaths_accumulate_in_one_uncommitted_proposal(self):
        proposed = copy.deepcopy(self.state)
        for node in self.d.dungeon_units.values():
            proposed.travel['instance']['hp'][str(node['actor'])][0] = 0
        for index,node in enumerate(self.d.dungeon_units.values()):
            proposed.travel['instance']['dead'].append(node['actor'])
            self.event.prepare_death(proposed,node)
            self.assertEqual(proposed.story_opening['wanxiang']['bits'], (1 << (index+1))-1)
            self.assertEqual(self.event.step, 0)
            with self.assertRaisesRegex(ValueError,'致命技能伤害事务'):
                self.event.prepare_death(proposed,node)
        self.assertEqual(proposed.travel['instance']['phase'], 'active')

    def test_death_requires_active_original_target_and_pending_damage_transaction(self):
        node = next(iter(self.d.dungeon_units.values()))
        with self.assertRaisesRegex(ValueError,'实际致命'):
            self.event.defeated(self.state.story_opening['wanxiang'],8)
        for mode in ('live','missing_death','wrong_instance','wrong_plane','wrong_quest','replacement','pending'):
            with self.subTest(mode=mode):
                proposed = copy.deepcopy(self.state)
                target = proposed.travel['instance']
                target['hp'][str(node['actor'])][0] = 0
                target['dead'].append(node['actor'])
                candidate = node
                if mode == 'live': target['hp'][str(node['actor'])][0] = 1
                if mode == 'missing_death': target['dead'].clear()
                if mode == 'wrong_instance': target['id'] += 1
                if mode == 'wrong_plane': target['plane_id'] += 1
                if mode == 'wrong_quest': proposed.story_opening['wanxiang']['quest'] -= 1
                if mode == 'replacement': candidate = copy.deepcopy(node)
                if mode == 'pending': self.state.travel['pending'] = dict(token='pending')
                with self.assertRaisesRegex(ValueError,'致命技能伤害事务'):
                    self.event.prepare_death(proposed,candidate)
                self.state.travel['pending'] = None
                self.assertEqual(self.event.step, 0)

    def test_done_reload_emits_no_start_cues_and_menu_visibility_matches_checkpoint(self):
        points = self.d.c.npcs.points
        for step in (0,1,1024,yongqing.QUESTION,yongqing.DONE):
            self.state.story_opening['wanxiang']['bits'] = step
            self.assertEqual(step in points['19']['wanxiang_steps'], step==yongqing.QUESTION)
            self.assertEqual(step in points['4']['wanxiang_steps'], step<yongqing.QUESTION)
        self.assertEqual(self.event.start(), [])


class YongqingIntegrationTests(unittest.TestCase):
    CAREER = 6
    EXPANDED = False

    def setUp(self):
        from static import test_story_opening as opening
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        if self.EXPANDED:
            self.game.use_expanded_dungeon_rules()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,self.CAREER,1152)
        skills = self.game.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.game.session.profile['fight'] = list(self.game.session.profile['fight'])
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=yongqing.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        self.wallets = state.wallets.copy()
        self.story = self.game.session.calendar.force_quick.story
        self.flow = 62000

    @property
    def event(self):
        return self.dungeon.school_event

    def saved(self):
        from native_purchase_store import PurchaseStore
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        return state

    def test_shared_stage_registration_matches_original_bridge_contract(self):
        import story_wanxiang_main as main
        from story_places import SCENES
        self.assertEqual(main.TASKS[yongqing.QUEST],yongqing.STAGE)
        self.assertEqual(main.TASKS[9202]['children'],[yongqing.QUEST])
        self.assertEqual((SCENES[yongqing.MAP].quest,SCENES[yongqing.MAP].event,
                          SCENES[yongqing.MAP].world,SCENES[yongqing.MAP].area,
                          SCENES[yongqing.MAP].done),(17207,18757,10097,80037,2048))

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def stand(self,point,layer_bias=0,offset=0):
        self.terrain.pos = point['x']+offset,point['y'],point['z'],point['layer']+layer_bias
        return self.poll()

    def enter(self,expected=0):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.stand(yongqing.STAGE['entry_region'])
        packets = self.story.poll()
        self.assertIn(0x3fd,map(op,packets))
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['layer']),
                         (521729,160867,244781,0))
        loaded = self.game.late_story_load(yongqing.MAP)
        self.assertIsInstance(self.event,yongqing.WanxiangYongqing)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],46687,scene['layer']
        self.saved()
        return loaded

    def reload(self,expected):
        old,instance = self.event,self.dungeon.context['id']
        self.game.late_story_load(yongqing.MAP)
        self.assertIs(self.event,old)
        self.dungeon.reset()
        packets = self.game.late_story_load(yongqing.MAP)
        self.assertIsNot(self.event,old)
        self.assertEqual(self.event.step,expected)
        self.assertEqual(self.dungeon.context['id'],instance)
        self.assertEqual((self.event.next_line,self.event.lines),(0,[]))
        self.saved()
        return packets

    def resume(self,expected):
        from static.test_career_session_integration import op
        self.reload(expected)
        old = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(old.cue(789308),packets)
        self.assertIn(old.cue(799443),packets)
        self.assertIn(0x3fd,map(op,packets))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],expected)
        self.enter(expected)

    def enemies(self):
        for _ in range(4):
            self.poll()
            self.terrain.complete()
            if self.dungeon.dungeon_units:
                return self.dungeon.dungeon_units
        self.fail('原辽军实战目标未生成')

    def attack(self,node):
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        skills = self.game.session.active[0]
        spell = (ROOTS|DIRECT_ONLY)[self.CAREER]
        self.clock.now += 5
        self.flow += 1
        self.game.session.handle_request(0x172,request(spell,self.flow,node['actor'],actor=self.game.role['actor_id']))
        for _ in range(18):
            self.clock.now += .1
            self.dungeon.accepted(skills.poll_replies())

    def win(self,node):
        before = self.event.step
        index = node['row']['boss_id']-8
        self.game.session.profile['fight'][2:4] = [1000000,1000000]
        self.game.session.profile['fight'][7:9] = [1000000,1000000]
        self.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        self.dungeon.rng.seed(yongqing.EVENT+index)
        for _ in range(12):
            if node['hp'][0] == 0:
                break
            self.attack(node)
        self.assertEqual(node['hp'][0],0)
        expected = before
        for defeated in self.dungeon.dungeon_units.values():
            if defeated['hp'][0] == 0:
                expected |= 1 << (defeated['row']['boss_id']-8)
                self.assertEqual(self.dungeon.context['hp'][str(defeated['actor'])],[0,25000])
                self.assertIn(defeated['actor'],self.dungeon.context['dead'])
        self.assertEqual(self.event.step,expected)
        self.assertTrue(self.event.step & (1 << index))
        self.assertNotEqual(self.event.step,before)
        self.assertEqual(self.dungeon.context['hp'][str(node['actor'])],[0,25000])
        self.assertIn(node['actor'],self.dungeon.context['dead'])
        self.assertTrue(self.dungeon.context['casts'])
        self.saved()

    def talk(self,slot):
        from npc_protocol import build_npc_talk_response
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'],layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,npc_type=1),packets)
        return actor,packets

    def choose(self,actor,function=yongqing.CONTINUE,expected=-1,params=0):
        from npc_protocol import build_npc_function_response
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,function,params)+bytes(4*params))
        self.assertIn(build_npc_function_response(actor,function,error=expected),packets)
        return packets

    def test_real_eleven_deaths_all_checkpoints_original_menu_and_delivery_once(self):
        from static.test_career_session_integration import op
        loaded = self.enter()
        for cue in (789235,789240,797697):
            self.assertIn(self.event.cue(cue),loaded)
        self.resume(0)
        for slot in range(8,19):
            if self.event.step & (1 << (slot-8)):
                continue
            nodes = self.enemies()
            before = self.event.step
            self.assertEqual({n['row']['boss_id'] for n in nodes.values()},
                             {i+8 for i in range(11) if not before & (1 << i)})
            node = next(n for n in nodes.values() if n['row']['boss_id']==slot)
            self.win(node)
            self.assertEqual(self.dungeon.context['phase'],'active')
            self.resume(self.event.step)
        self.assertEqual(self.event.step,yongqing.QUESTION)
        actor,_ = self.talk(19)
        self.choose(actor,expected=0)
        self.choose(actor)
        self.assertEqual(self.event.step,yongqing.DONE)
        self.assertEqual(self.dungeon.context['phase'],'complete')
        reloaded = self.reload(yongqing.DONE)
        self.assertEqual(self.event.start(),[])
        for cue in (789235,789240,797697):
            self.assertNotIn(self.event.cue(cue),reloaded)
        self.game.submit(yongqing.QUEST,-1)
        self.game.submit(9202,-1)
        self.assertIn(0x3fd,map(op,self.poll()))
        self.game.late_story_load(10097)
        self.game.submit(yongqing.QUEST)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'],9202)
        self.game.submit(yongqing.QUEST,-1)
        self.game.submit(9202)
        import story_wanxiang_main as main
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],main.PATH[main.PATH.index(9202)+1])
        self.wallets.update(bound_silver=self.wallets.get('bound_silver',0)+2000000,
                            xiuwei=self.wallets.get('xiuwei',0)+200000)
        self.saved()
        for qid in (yongqing.QUEST,9202):
            self.game.submit(qid,-1)
        self.saved()

    def test_partial_damage_bounds_death_recovery_and_original_menu_guards(self):
        from static.test_career_session_integration import op
        area = yongqing.STAGE['entry_region']
        self.stand(area,layer_bias=1)
        self.assertNotIn(0x3fd,map(op,self.story.poll()))
        self.stand(area,offset=301)
        self.assertNotIn(0x3fd,map(op,self.story.poll()))
        self.enter()
        node = next(iter(self.enemies().values()))
        self.game.session.profile['fight'][2:4] = [1000,1000]
        self.game.session.profile['fight'][7:9] = [1000,1000]
        x,y,z,layer = node['physical']
        for position in ((x+5000,y,z,layer),(x-35,y,z,layer+1)):
            self.terrain.pos = position
            self.attack(node)
            self.assertEqual(node['hp'],(25000,25000))
        self.terrain.pos = x-35,y,z,layer
        self.dungeon.rng.seed(18757)
        self.attack(node)
        self.assertGreater(node['hp'][0],0)
        self.assertLess(node['hp'][0],25000)
        wounded,slot = node['hp'][0],node['row']['boss_id']
        self.reload(0)
        node = next(n for n in self.enemies().values() if n['row']['boss_id']==slot)
        self.assertEqual(node['hp'][0],wounded)
        self.resume(0)
        node = next(n for n in self.enemies().values() if n['row']['boss_id']==slot)
        self.assertEqual(node['hp'][0],25000)
        actor,_ = self.talk(4)
        self.choose(actor)
        with self.assertRaisesRegex(ValueError,'实际致命'):
            self.event.defeated(copy.deepcopy(self.game.store.state.story_opening['wanxiang']),slot)
        proposed = copy.deepcopy(self.game.store.state)
        proposed.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害事务'):
            self.event.prepare_death(proposed,node)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        self.game.store._commit(state)
        self.poll()
        self.clock.now += 5.001
        self.poll()
        self.assertGreater(self.game.store.state.powers[0][0],0)
        self.assertEqual(self.event.step,0)
        for node in tuple(self.enemies().values()):
            if node['hp'][0] > 0:
                self.win(node)
        actor,_ = self.talk(19)
        self.choose(actor,params=1)
        # 原type0菜单在客户端展开，没有服务器功能响应，也不推进阶段。
        self.assertIsNone(self.game.send(0x151a,struct.pack('>QiI',actor,1014045401,0)))
        self.assertEqual(self.event.step,yongqing.QUESTION)
        point = self.world.points['19']
        for position in (dict(point['position'],layer=point['layer']+1),
                         dict(point['position'],x=point['x']+1000,layer=point['layer'])):
            self.stand(position)
            self.choose(actor)
            actor,_ = self.talk(19)
        for axis in ('x','y','z'):
            position = dict(point['position'],layer=point['layer'])
            position[axis] += 300
            self.stand(position)
            self.choose(actor)
            position[axis] -= 1
            self.stand(position)
            self.assertIs(self.world.interaction_point(actor),point)
            actor,_ = self.talk(19)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        self.game.store._commit(state)
        self.choose(actor)
        self.assertEqual(self.event.step,yongqing.QUESTION)
        self.saved()


class YongqingCareerTests(unittest.TestCase):
    def replay(self,career,expanded):
        from static.test_career_session_integration import op
        case = YongqingIntegrationTests()
        case.CAREER,case.EXPANDED = career,expanded
        try:
            case.setUp()
            self.assertEqual(case.game.session.expanded,expanded)
            case.enter()
            for node in tuple(case.enemies().values()):
                if node['hp'][0] > 0:
                    case.win(node)
            self.assertEqual(case.event.step,yongqing.QUESTION)
            case.resume(yongqing.QUESTION)
            actor,_ = case.talk(19)
            case.choose(actor,expected=0)
            case.reload(yongqing.DONE)
            self.assertIn(0x3fd,map(op,case.poll()))
            case.game.late_story_load(10097)
            case.game.submit(yongqing.QUEST)
            self.assertEqual(case.saved().story_opening['wanxiang']['quest'],9202)
        finally:
            case.doCleanups()

    def test_tangmen_normal(self):
        self.replay(10,False)

    def test_tangmen_expanded(self):
        self.replay(10,True)

    def test_zhenwu_normal(self):
        self.replay(12,False)

    def test_zhenwu_expanded(self):
        self.replay(12,True)


if __name__ == '__main__':
    unittest.main()
