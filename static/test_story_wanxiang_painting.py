"""丹青隐弈原数据、生产路由双段技能战斗与中断续接。"""
import copy
import json
from pathlib import Path
import struct
import unittest

from build_scene_probe import decode_scene
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_function_response, build_npc_talk_response
from static import test_story_opening as opening
from static.test_career_session_integration import op
from story_opening import SCHOOLS
import story_wanxiang_painting as painting

ROOT = Path(__file__).resolve().parents[1]


class PaintingSourceTests(unittest.TestCase):
    def test_original_plane_menus_two_enemies_and_eight_panels(self):
        data = painting.DATA
        self.assertEqual((data['parent'],data['quest'],data['event'],data['map']),(9200,17205,18755,521727))
        self.assertIn('dwNormalMapId="10097"',data['resources']['plane']['xml'])
        self.assertIn('PosX="150522" PosY="297970" PosZ="78937"',data['resources']['transfer']['xml'])
        self.assertEqual(data['resources']['71030669']['frame'],71030669)
        self.assertEqual(painting.STAGE['scene_done'],painting.DONE)
        self.assertEqual([x['template'] for x in data['combat']],[10140437,10140442])
        for enemy,hp in zip(data['combat'],(1200000,3200000),strict=True):
            attrs = data['npcs'][str(enemy['template'])]['attributes']
            self.assertEqual((attrs['enumNpcType'],attrs['nLevel'],int(attrs['nMAX_HP']),attrs['dwAttitude']),('ET_BOSS','155',hp,'2'))
            ai = data['fight_ai'][attrs['dwFightingAI']][0]['xml']
            for spell in enemy['skills']:
                self.assertIn(f'v="{spell}"',ai)
        for function in (painting.ENTRY_FUNCTION,*painting.BOOK_FUNCTIONS,painting.CONTINUE):
            menu = next(x['attributes'] for x in data['menus'] if x['attributes']['iId']==str(function) and 'iEntryID' in x['attributes'])
            self.assertEqual(menu['iFunc_type'],'50')
        common = (ROOT/data['source']['common']).read_text('utf8')
        for panel in range(1,9):
            self.assertIn(f'RegTaskPanel({panel}, "丹青隐弈"',common)
        for _,cue,_ in (*painting.BETRAYAL_LINES,*painting.VISION_LINES,*painting.ESCAPE_LINES,*painting.MO_LINES,*painting.REUNION_LINES):
            self.assertIn(str(cue),common)
        self.assertTrue(all(p[4]>0 for points in painting.STAGE['tracks'].values() for p in points))
        self.assertEqual(painting.STAGE['guide']['instance'],48)

    def test_original_static_menu_roots_reach_entry_books_and_farewell(self):
        entries = {row['id']:row for row in json.loads(
            (ROOT/'static/npc/npc_function_entries.json').read_text('utf8'))['rows']}
        for template,roots,leaves in ((10140433,(1014043300,),(painting.ENTRY_FUNCTION,)),
                                      (10140435,painting.BOOK_FUNCTIONS,painting.BOOK_FUNCTIONS),
                                      (10140441,(1014044100,),(painting.CONTINUE,))):
            with self.subTest(template=template):
                self.assertEqual(tuple(f for f in entries[template]['functions'] if f),roots)
                nodes = {int(menu['attributes']['iId']):menu for menu in painting.DATA['menus']
                         if menu['attributes'].get('iEntryID')==str(template)}
                self.assertEqual({identity for identity,node in nodes.items()
                                  if node['attributes']['bFirstLevel']=='True'},set(roots))
                reachable,remaining = set(),list(roots)
                while remaining:
                    identity = remaining.pop()
                    if identity in reachable:
                        continue
                    reachable.add(identity)
                    remaining.extend(int(child['attributes']['v']) for child in nodes[identity]['children']
                                     if child['tag']=='child_idx' and int(child['attributes'].get('v',0)))
                for leaf in leaves:
                    self.assertIn(leaf,reachable)
                    self.assertEqual(nodes[leaf]['attributes']['iFunc_type'],'50')
                for identity in reachable:
                    for child in nodes[identity]['children']:
                        if child['tag']=='cond_idx_lst' and 'v' in child['attributes']:
                            self.assertEqual(child['attributes']['v'],'0')
                        if child['tag']=='questCond_lst' and 'iId' in child['attributes']:
                            self.assertEqual(child['attributes']['iId'],'0')


    def test_terminal_menu_branches_and_original_player_routes(self):
        import xml.etree.ElementTree as ET
        menus = {int(m['attributes']['iId']):m for m in painting.DATA['menus'] if 'iEntryID' in m['attributes']}
        for branch in (1014044102,1014044106):
            path = (1014044100,1014044101,branch,1014044107,1014044108,painting.CONTINUE)
            for parent,child in zip(path,path[1:]):
                children = [int(c['attributes']['v']) for c in menus[parent]['children'] if c['tag']=='child_idx' and 'v' in c['attributes']]
                self.assertIn(child,children)
                self.assertEqual(menus[parent]['attributes']['iFunc_type'],'0')
        xml = painting.DATA['resources']['DragonJumpPoint']['xml'].replace('[XlsProp]','XlsProp')
        points = ET.fromstring(xml)
        for flock,total in (('94004',11),('94005',6)):
            source = [p.attrib for p in points.iter('m_vecDragonJumpPoint') if p.get('FlockID')==flock]
            self.assertEqual(painting.STAGE['player_tracks'][flock],source)
            self.assertEqual([int(p['Number']) for p in source],list(range(1,total+1)))
            self.assertTrue(all(int(p['JumpSpeed'] if p['MoveType']=='PATHPOINT_JUMP' else p['WalkSpeed'])>0 for p in source))


class WanxiangPaintingTests(unittest.TestCase):
    CAREER = 6
    EXPANDED = False

    def setUp(self):
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        if self.EXPANDED:
            self.game.use_expanded_dungeon_rules()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,self.CAREER,1152)
        skills = self.game.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.game.session.profile['fight'] = list(self.game.session.profile['fight'])
        self.game.session.profile['fight'][2:4] = [50000,50000]
        self.game.session.profile['fight'][7:9] = [50000,50000]
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=painting.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        self.wallets = state.wallets.copy()

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def stand(self,point,layer_bias=0,offset=0):
        self.terrain.pos = point['x']+offset,point['y'],point['z'],point['layer']+layer_bias
        return self.poll()

    def saved(self):
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        return state

    def talk(self,slot):
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'],layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,npc_type=point['definition']['type']),packets)
        return actor,packets

    def choose(self,actor,function,expected=-1,params=0):
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,function,params)+bytes(4*params))
        self.assertIn(build_npc_function_response(actor,function,error=expected),packets)
        return packets

    def enter(self,expected=0):
        actor,_ = self.talk(48)
        packets = self.choose(actor,painting.ENTRY_FUNCTION,0)
        self.assertIn(0x3fd,map(op,packets))
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],painting.MAP)
        area = painting.STAGE['areas']['300007' if expected>=painting.REUNION else
                                       '300006' if expected>=painting.CHASE else '300004']
        self.assertEqual((scene['x'],scene['y'],scene['layer']),tuple(area[k] for k in ('x','y','layer')))
        self.game.late_story_load(painting.MAP)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],area['z'],scene['layer']
        return packets

    def resume(self,expected):
        self.reload(expected)
        old = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(old.cue(789308),packets)
        self.assertIn(0x3fd,map(op,packets))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],expected)
        self.enter(expected)
        self.assertEqual(self.event.next_line,0)
        self.assertEqual(self.event.walks,{})

    def reload(self,expected):
        old,instance = self.event,self.dungeon.context['id']
        self.game.late_story_load(painting.MAP)
        self.assertIs(self.event,old)
        self.dungeon.reset()
        self.game.late_story_load(painting.MAP)
        self.assertIsNot(self.event,old)
        self.assertEqual(self.event.step,expected)
        self.assertEqual(self.dungeon.context['id'],instance)
        self.assertEqual(self.event.next_line,0)
        self.assertEqual(self.event.walks,{})
        self.saved()

    def advance_to(self,step):
        packets=[]
        for _ in range(240):
            packets += self.poll()
            if self.event.step==step:
                self.saved()
                return packets
            self.clock.now += 2
        self.fail((self.event.step,step,self.event.lines))

    def enemy(self):
        for _ in range(4):
            self.poll()
            self.terrain.complete()
            if self.dungeon.dungeon_units:
                node, = self.dungeon.dungeon_units.values()
                return node
        self.fail('白凝霜战斗目标未生成')

    def attack(self,node,flow):
        from native_basic_attacks import DIRECT_ONLY,ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        skills = self.game.session.active[0]
        spell = (ROOTS|DIRECT_ONLY)[self.game.role['career']]
        self.clock.now += 5
        self.game.session.handle_request(0x172,request(spell,flow,node['actor'],actor=self.game.role['actor_id']))
        for _ in range(18):
            self.clock.now += .1
            self.dungeon.accepted(skills.poll_replies())

    def win(self,phase):
        self.game.session.profile['fight'][2:4] = [1000000,1000000]
        self.game.session.profile['fight'][7:9] = [1000000,1000000]
        node = self.enemy()
        expected = (7,10140437,1200000) if phase==painting.FIRST_FIGHT else (9,10140442,3200000)
        self.assertEqual((node['row']['boss_id'],node['row']['template_id'],node['hp'][1]),expected)
        self.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        self.dungeon.rng.seed(painting.EVENT)
        for flow in range(10000+phase*1000,10400+phase*1000):
            if node['hp'][0]==0:
                break
            self.attack(node,flow)
        self.assertEqual(node['hp'][0],0)
        self.assertEqual(self.event.step,phase+1)
        self.assertTrue(self.dungeon.context['casts'])
        self.assertIn(node['actor'],self.dungeon.context['dead'])
        self.saved()
        return node

    def flow(self,function):
        self.enter()
        self.resume(painting.BOOK)
        actor,_ = self.talk(5)
        self.choose(actor,function,0)
        self.choose(actor,function)
        self.poll()
        self.clock.now += .25
        self.poll()
        self.assertEqual(self.event.step,painting.BETRAYAL)
        self.assertTrue(self.event.next_line)
        self.resume(painting.BETRAYAL)
        self.stand(dict(x=150510,y=296191,z=78951,layer=0))
        self.advance_to(painting.FIRST_FIGHT)
        self.resume(painting.FIRST_FIGHT)
        self.clock.now += 600
        self.poll()
        self.assertEqual(self.event.step,painting.FIRST_FIGHT)
        self.win(painting.FIRST_FIGHT)
        self.resume(painting.VISION)
        vision = self.advance_to(painting.SECOND_FIGHT)
        self.assertIn(self.event.cue(799506),vision)
        self.resume(painting.SECOND_FIGHT)
        self.win(painting.SECOND_FIGHT)
        self.resume(painting.ESCAPE)
        self.stand(dict(x=150525,y=295033,z=78946,layer=0))
        self.advance_to(painting.CHASE)
        self.resume(painting.CHASE)
        area = painting.STAGE['areas']['300006']
        self.stand(area,layer_bias=1)
        self.clock.now += 30
        self.poll()
        self.assertEqual(self.event.step,painting.CHASE)
        self.stand(area,offset=area['radius']+1)
        self.assertEqual(self.event.step,painting.CHASE)
        self.stand(area)
        self.advance_to(painting.MO_DAO)
        self.resume(painting.MO_DAO)
        self.advance_to(painting.SEEK_QU)
        self.resume(painting.SEEK_QU)
        area = painting.STAGE['areas']['300007']
        self.stand(area,layer_bias=1)
        self.assertEqual(self.event.step,painting.SEEK_QU)
        self.stand(area)
        self.advance_to(painting.REUNION)
        self.resume(painting.REUNION)
        self.stand(area)
        self.advance_to(painting.QUESTION)
        self.resume(painting.QUESTION)
        actor,_ = self.talk(13)
        self.choose(actor,painting.CONTINUE,0)
        self.choose(actor,painting.CONTINUE)
        self.resume(painting.FAREWELL)
        self.poll()
        self.clock.now += 8.499
        self.poll()
        self.assertEqual(self.event.step,painting.FAREWELL)
        self.resume(painting.FAREWELL)
        self.advance_to(painting.DONE)
        self.assertEqual(self.dungeon.context['phase'],'complete')
        self.reload(painting.DONE)
        self.assertEqual(self.event.start(),[])
        self.game.submit(painting.QUEST,-1)
        self.game.submit(9200,-1)
        self.assertIn(0x3fd,map(op,self.poll()))
        self.game.late_story_load(10097)
        self.saved()
        self.game.submit(painting.QUEST)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],9200)
        self.saved()
        self.game.submit(painting.QUEST,-1)
        self.game.submit(9200)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],17206)
        self.wallets.update(bound_silver=self.wallets.get('bound_silver',0)+2000000,
                            xiuwei=self.wallets.get('xiuwei',0)+200000)
        delivered = self.saved()
        import story_wanxiang_main as main
        held,finished = main.snapshot(delivered.story_opening['wanxiang'],100)
        self.assertIn(9200,finished)
        self.assertNotIn(9200,{row.quest_id for row in held})
        self.game.submit(9200,-1)
        self.game.submit(painting.QUEST,-1)
        self.saved()
        self.game.late_story_load(10097)
        self.game.submit(9200,-1)
        self.saved()

    def test_wanxiang_danqing_full_two_battles_and_all_checkpoints(self):
        self.flow(painting.BOOK_FUNCTIONS[0])

    def test_wuku_yilu_full_two_battles_and_all_checkpoints(self):
        self.flow(painting.BOOK_FUNCTIONS[1])

    def test_completed_parent_delivery_rewards_exactly_once(self):
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=9200,bits=0)
        self.game.store._commit(state)
        self.game.submit(9200)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],17206)
        self.wallets.update(bound_silver=self.wallets.get('bound_silver',0)+2000000,
                            xiuwei=self.wallets.get('xiuwei',0)+200000)
        self.saved()
        self.game.submit(9200,-1)
        self.saved()

    def test_forged_death_live_target_and_partial_damage_resume(self):
        self.enter()
        actor,_ = self.talk(5)
        self.choose(actor,painting.BOOK_FUNCTIONS[0],0)
        self.advance_to(painting.FIRST_FIGHT)
        node = self.enemy()
        before = copy.deepcopy(self.game.store.state)
        with self.assertRaisesRegex(ValueError,'实际致命'):
            self.event.defeated(copy.deepcopy(before.story_opening['wanxiang']),7)
        proposal = copy.deepcopy(before)
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,node)
        proposal.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,node)
        x,y,z,layer = node['physical']
        self.terrain.pos = x+5000,y,z,layer
        self.attack(node,40001)
        self.assertEqual(node['hp'][0],node['hp'][1])
        self.terrain.pos = x-35,y,z,layer+1
        self.attack(node,40002)
        self.assertEqual(node['hp'][0],node['hp'][1])
        self.terrain.pos = x-35,y,z,layer
        self.dungeon.rng.seed(31)
        self.attack(node,40003)
        self.assertLess(node['hp'][0],node['hp'][1])
        self.assertGreater(node['hp'][0],0)
        self.assertEqual(self.event.step,painting.FIRST_FIGHT)
        self.saved()
        wounded = node['hp'][0]
        self.reload(painting.FIRST_FIGHT)
        self.assertEqual(self.enemy()['hp'][0],wounded)
        self.resume(painting.FIRST_FIGHT)
        self.assertEqual(self.enemy()['hp'][0],1200000)

    def test_entry_and_menus_reject_wrong_actor_layer_distance_params_and_death(self):
        actor,_ = self.talk(48)
        self.choose(actor,painting.ENTRY_FUNCTION,params=1)
        guide = painting.STAGE['guide']
        self.stand(guide,layer_bias=1)
        self.choose(actor,painting.ENTRY_FUNCTION)
        actor,_ = self.talk(48)
        self.stand(guide,offset=1000)
        self.choose(actor,painting.ENTRY_FUNCTION)
        self.enter()
        actor,_ = self.talk(5)
        self.choose(actor,painting.CONTINUE)
        self.choose(actor,painting.BOOK_FUNCTIONS[0],params=1)
        self.stand(dict(x=150510,y=296191,z=78951,layer=1))
        self.choose(actor,painting.BOOK_FUNCTIONS[0])
        actor,_ = self.talk(5)
        self.stand(dict(x=160510,y=296191,z=78951,layer=0))
        self.choose(actor,painting.BOOK_FUNCTIONS[0])
        actor,_ = self.talk(5)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        self.game.store._commit(state)
        self.choose(actor,painting.BOOK_FUNCTIONS[0])
        self.assertEqual(self.event.step,painting.BOOK)
        self.saved()


    def test_original_counterattack_and_player_death_recovery_keep_trial_pending(self):
        self.enter()
        actor,_ = self.talk(5)
        self.choose(actor,painting.BOOK_FUNCTIONS[0],0)
        self.advance_to(painting.FIRST_FIGHT)
        node = self.enemy()
        self.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        self.attack(node,45000)
        self.assertTrue(node['aggro'])
        hp = self.game.store.state.powers[0][0]
        self.poll()
        self.clock.now += 2.501
        packets = self.poll()
        damage = int(painting.DATA['npcs']['10140437']['attributes']['nWAIGONG_ATK_MIN'])
        self.assertEqual(self.game.store.state.powers[0][0],hp-damage)
        self.assertIn(0x15f,map(op,packets))
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 1,state.powers[0][1]
        self.game.store._commit(state)
        self.clock.now += 2.501
        self.poll()
        self.assertEqual(self.game.store.state.powers[0][0],0)
        self.assertEqual(self.event.step,painting.FIRST_FIGHT)
        self.clock.now += 5.001
        self.poll()
        self.assertGreater(self.game.store.state.powers[0][0],0)
        self.assertEqual(self.event.step,painting.FIRST_FIGHT)
        self.assertNotIn(node['actor'],self.dungeon.context['dead'])
        self.saved()
        self.resume(painting.FIRST_FIGHT)
        self.assertEqual(self.enemy()['hp'],(1200000,1200000))
        self.win(painting.FIRST_FIGHT)


class PaintingCareerIsolationTests(unittest.TestCase):
    def test_three_distinct_school_openings_survive_normal_and_expanded_event(self):
        import story_opening
        starts = set()
        for career in (6,10,12):
            for expanded in (False,True):
                with self.subTest(career=career,expanded=expanded):
                    case = WanxiangPaintingTests()
                    case.CAREER,case.EXPANDED = career,expanded
                    try:
                        case.setUp()
                        self.assertEqual(case.game.session.expanded,expanded)
                        first = SCHOOLS[career]['first']
                        starts.add(first)
                        path = story_opening.story_path(case.primary['quest'],career)
                        self.assertIn(first,path)
                        for other in {6,10,12}-{career}:
                            self.assertNotIn(SCHOOLS[other]['first'],path)
                        case.enter()
                        actor,_ = case.talk(5)
                        case.choose(actor,painting.BOOK_FUNCTIONS[0],0)
                        case.resume(painting.BETRAYAL)
                        self.assertEqual(case.saved().story_opening['quest'],case.primary['quest'])
                    finally:
                        case.doCleanups()
        self.assertEqual(len(starts),3)


if __name__=='__main__':
    unittest.main()
