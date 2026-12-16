"""醉翁之意原证据、真实技能事务及逐检查点退出重入。直接使用已集成的共享路由。"""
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
import story_wanxiang_drunken as drunken


ROOT = Path(__file__).resolve().parents[1]


class DrunkenSourceTests(unittest.TestCase):
    def test_original_scene_combat_menus_and_no_collection_shortcut(self):
        data = drunken.DATA
        self.assertEqual((data['quest'], data['event'], data['map']), (17202, 18753, 521725))
        self.assertIn('dwNormalMapId="10097"', data['resources']['plane']['xml'])
        self.assertIn('PosX="202831" PosY="176377" PosZ="20792"', data['resources']['transfer']['xml'])
        self.assertEqual(drunken.STAGE['entry_region'], dict(x=204022,y=179828,z=20780,
                         layer=0,shape='AREA_SHAPE_CIRCLE',radius=600))
        self.assertEqual(data['entry_source']['attributes']['InstanceID'], '300018')
        self.assertEqual(data['resources']['MonsterPointConfig.xml']['frame'], 13899689)
        self.assertEqual((data['combat']['slot'],data['combat']['template']), (6,10140410))
        attrs = data['npcs']['10140410']['attributes']
        self.assertEqual((attrs['enumNpcType'],attrs['dwAttitude'],attrs['nMAX_HP']),
                         ('ET_BOSS','2','300000'))
        self.assertIn('iId="10130195"', data['fight_ai']['xml'])
        for spell in data['combat']['skills']:
            self.assertIn(f'v="{spell}"', data['fight_ai']['xml'])
        self.assertEqual(data['collection_contract']['entities'], [])
        self.assertNotIn('EntityPoint', data['resources']['DesignerStats.xml']['xml'])
        common = (ROOT / data['source']['common']).read_text('utf8')
        for panel in range(1,5):
            self.assertIn(f'RegTaskPanel({panel}, "醉翁之意"', common)
        for function, (_, slot, template) in drunken.ANSWERS.items():
            menu = next(row for row in data['menus'] if row['attributes'].get('iEntryID') == str(template)
                        and row['attributes']['iId'] == str(function))
            self.assertEqual(menu['attributes']['iFunc_type'], '50')
            point = next(p for p in drunken.STAGE['scene_npcs']['npcs'] if p['instance_id']==slot)
            self.assertEqual(point['template_id'],template)
        for template in (10140412,10140413,10140414):
            entry = next(row for row in data['menus']
                         if row['attributes']['iId']==str(template)
                         and 'iDefaultDialog' in row['attributes'])
            self.assertIn(f'<func v="{template*100}"/>',entry['xml'])
            root = next(row['attributes'] for row in data['menus']
                        if row['attributes']['iId']==str(template*100))
            self.assertEqual((root['bFirstLevel'],root['iFunc_type']),('True','0'))
        for _, cue, _ in (*drunken.INTRO_LINES,*drunken.CONFRONT_LINES):
            self.assertIn(str(cue), common)
        self.assertEqual(set(drunken.STAGE['tracks']), {'90004','90005','90006'})
        self.assertEqual(len(data['dialogues']),10)


class WanxiangDrunkenTests(unittest.TestCase):
    career = 6

    def setUp(self):
        from story_wanxiang_main import TASKS

        for key, value in drunken.STAGE.items():
            self.assertEqual(TASKS[drunken.QUEST][key], value, key)
        self.game = opening.OpeningTests()
        self.game.setUp()
        self.addCleanup(self.game.doCleanups)
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,self.career,1152)
        skills = self.game.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.game.session.profile['fight'] = list(self.game.session.profile['fight'])
        self.game.session.profile['fight'][2:4] = [50000,50000]
        self.game.session.profile['fight'][7:9] = [50000,50000]
        self.game.late_story_load(10097)
        self.story = self.game.session.calendar.force_quick.story
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=17202,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def stand(self, point, layer_bias=0, offset=0):
        self.terrain.pos = point['x']+offset,point['y'],point['z'],point['layer']+layer_bias
        return self.poll()

    def saved(self):
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        return state

    def enter(self, expected=0):
        self.terrain.pos = tuple(drunken.STAGE['entry_region'][k] for k in ('x','y','z','layer'))
        self.world._refresh_native_position()
        packets = self.story.poll()
        self.assertIn(0x3fd,map(op,packets))
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['layer']),
                         (drunken.MAP,202831,176377,0))
        self.game.late_story_load(drunken.MAP)
        self.assertIsInstance(self.event,drunken.WanxiangDrunken)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = 203600,175300,20787,0
        return packets

    def resume(self, expected):
        old = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(old.cue(789308),packets)
        self.assertIn(0x3fd,map(op,packets))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],expected)
        before = copy.deepcopy(self.game.store.state)
        self.assertEqual(old.poll(), [])
        self.assertEqual(self.game.store.state, before)
        self.enter(expected)
        self.game.late_story_load(drunken.MAP)
        self.assertEqual(self.event.step, expected)
        self.assertEqual(self.event.next_line,0)
        self.assertEqual(self.event.walks,{})

    def advance_to(self, step):
        packets=[]
        for _ in range(160):
            packets.extend(self.poll())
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
        self.fail('姜醉侯实战目标未生成')

    def talk(self, slot):
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'],layer=point['layer']))
        actor = point['actor']
        return actor,self.game.send(0xcdc,struct.pack('>Q',actor))

    def choose(self, actor, function, expected=-1, params=0):
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,function,params) + bytes(4*params))
        self.assertIn(build_npc_function_response(actor,function,error=expected),packets)
        return packets

    def win(self):
        node = self.enemy()
        self.assertEqual((node['row']['boss_id'],node['row']['template_id'],node['hp'][1]),
                         (6,10140410,300000))
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        skills = self.game.session.active[0]
        spell = (ROOTS | DIRECT_ONLY)[self.game.role['career']]
        self.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        self.dungeon.rng.seed(18753)
        for flow in range(1000,1120):
            if node['hp'][0] == 0:
                break
            self.clock.now += 5
            self.game.session.handle_request(0x172,request(spell,flow,node['actor'],actor=self.game.role['actor_id']))
            for _ in range(18):
                self.clock.now += .1
                self.dungeon.accepted(skills.poll_replies())
        self.assertEqual(node['hp'][0],0,(node['hp'],skills.entry_skills.last_result))
        self.assertEqual(self.event.step,drunken.SOBER)
        self.assertTrue(self.dungeon.context['casts'])
        self.assertIn(node['actor'],self.dungeon.context['dead'])
        self.saved()
        return node

    def test_real_skill_combat_three_menus_and_every_checkpoint_resume(self):
        self.enter()
        self.resume(drunken.INTRO)
        self.poll()
        self.assertTrue(self.event.next_line)
        self.resume(drunken.INTRO)
        heard = self.advance_to(drunken.DUEL)
        for _,cue,slot in drunken.INTRO_LINES:
            actor = self.world.points[str(slot)]['actor'] if slot else 0
            self.assertIn(self.event.cue(cue,actor),heard)
        self.resume(drunken.DUEL)
        node = self.enemy()
        self.assertEqual(node['hp'][0],300000)
        for point in (drunken.STAGE['entry_region'],drunken.DATA['combat']):
            self.stand(point)
            self.clock.now += 100
            self.poll()
        self.assertEqual(self.event.step,drunken.DUEL)
        self.game.submit(17202,-1)
        self.win()
        self.resume(drunken.SOBER)
        self.advance_to(drunken.CONFRONT)
        self.resume(drunken.CONFRONT)
        self.poll()
        self.clock.now += 5
        self.poll()
        self.assertEqual(self.event.step,drunken.CONFRONT)
        self.resume(drunken.CONFRONT)
        heard = self.advance_to(drunken.YUN)
        for _,cue,slot in drunken.CONFRONT_LINES:
            actor = self.world.points[str(slot)]['actor'] if slot else 0
            self.assertIn(self.event.cue(cue,actor),heard)
        self.assertEqual((self.world.points['8']['x'],self.world.points['8']['y']), (203494,175187))
        self.resume(drunken.YUN)
        for function,(step,slot,template) in drunken.ANSWERS.items():
            self.assertEqual(self.event.step,step)
            actor,packets = self.talk(slot)
            # 原客户端合并静态根和CE5附加项；此处不重复发送静态根。
            self.assertIn(build_npc_talk_response(actor,npc_type=1),packets)
            self.choose(actor,function,0)
            if self.event.step==drunken.DEPART:
                self.resume(drunken.DEPART)
                self.poll()
                self.assertTrue(self.event.walks)
                self.clock.now += 10
                self.poll()
                self.resume(drunken.DEPART)
                self.advance_to(drunken.QU)
                self.assertEqual((self.world.points['11']['x'],self.world.points['11']['y']),
                                 (207312,168457))
                self.assertEqual((self.world.points['10']['x'],self.world.points['10']['y']),
                                 (203657,175432))
                self.resume(drunken.QU)
            else:
                self.resume(self.event.step)
        self.assertEqual(self.event.step,drunken.EPILOGUE)
        self.poll()
        self.clock.now += 6.999
        self.poll()
        self.assertEqual(self.event.step,drunken.EPILOGUE)
        self.resume(drunken.EPILOGUE)
        heard = self.advance_to(drunken.DONE)
        self.assertIn(self.event.cue(799213),heard)
        self.assertIn(self.event.cue(799224,self.world.points['12']['actor']),heard)
        self.assertEqual(self.dungeon.context['phase'],'complete')
        self.game.submit(17202,-1)
        self.dungeon.reset()
        self.game.late_story_load(drunken.MAP)
        self.assertEqual(self.event.step,drunken.DONE)
        self.assertEqual(self.event.start(),[])
        finished = self.event
        self.assertIn(0x3fd,map(op,self.poll()))
        self.assertEqual(finished.poll(),[])
        self.game.late_story_load(10097)
        self.saved()
        wallets = copy.deepcopy(self.game.store.state.wallets)
        self.game.submit(17202)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],3497)
        self.game.submit(3497)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],17203)
        rewarded = self.saved().wallets
        self.assertEqual(rewarded['bound_silver'], wallets['bound_silver'] + 2000000)
        self.assertEqual(rewarded['xiuwei'], wallets.get('xiuwei', 0) + 200000)
        self.game.submit(17202,-1)
        self.game.submit(3497,-1)
        self.assertEqual(self.saved().wallets, rewarded)
        import story_wanxiang_trial as trial
        self.stand(trial.STAGE['entry_region'])
        self.assertIn(0x3fd,map(op,self.story.poll()))
        self.game.late_story_load(trial.MAP)
        self.assertIsInstance(self.event,trial.WanxiangTrial)
        self.assertEqual(self.event.step,trial.APPROACH)

    def test_alive_target_and_forged_death_do_not_advance(self):
        self.enter()
        self.advance_to(drunken.DUEL)
        node = self.enemy()
        before = copy.deepcopy(self.game.store.state)
        with self.assertRaisesRegex(ValueError,'实际致命'):
            self.event.defeated(copy.deepcopy(before.story_opening['wanxiang']),6)
        proposal = copy.deepcopy(before)
        proposal.travel['instance']['dead'].append(node['actor'])
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,node)
        proposal.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            self.event.prepare_death(proposal,node)
        self.assertEqual(self.saved().story_opening,before.story_opening)
        self.assertEqual(self.event.step,drunken.DUEL)
        self.assertEqual(node['hp'][0],300000)
        self.resume(drunken.DUEL)
        self.assertEqual(self.enemy()['hp'][0],300000)

    def test_partial_real_combat_restarts_at_duel_without_false_victory(self):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        self.stand(drunken.STAGE['entry_region'],layer_bias=1)
        self.assertNotIn(0x3fd,map(op,self.story.poll()))
        self.stand(drunken.STAGE['entry_region'],offset=601)
        self.assertNotIn(0x3fd,map(op,self.story.poll()))
        self.enter()
        self.advance_to(drunken.DUEL)
        node = self.enemy()
        skills = self.game.session.active[0]
        spell = (ROOTS | DIRECT_ONLY)[self.game.role['career']]
        x,y,z,layer = node['physical']
        self.dungeon.rng.seed(18753)
        for flow,(dx,dl) in enumerate(((5000,0),(-35,1),(-35,0)),2000):
            self.terrain.pos = x+dx,y,z,layer+dl
            self.clock.now += 5
            self.game.session.handle_request(0x172,request(spell,flow,node['actor'],actor=self.game.role['actor_id']))
            for _ in range(18):
                self.clock.now += .1
                self.dungeon.accepted(skills.poll_replies())
            if dx==5000 or dl:
                self.assertEqual(node['hp'][0],300000)
        self.assertLess(node['hp'][0],300000)
        self.assertGreater(node['hp'][0],0)
        self.assertEqual(self.event.step,drunken.DUEL)
        self.assertEqual(self.dungeon.context['dead'],[])
        self.saved()
        self.resume(drunken.DUEL)
        self.assertEqual(self.enemy()['hp'][0],300000)
        self.assertEqual(self.dungeon.context['dead'],[])

    def test_menu_rejects_wrong_stage_actor_layer_distance_params_and_death(self):
        self.enter()
        actor = self.world.points['17']['actor']
        self.choose(actor,1014041203)
        self.advance_to(drunken.DUEL)
        self.win()
        self.advance_to(drunken.YUN)
        actor = self.world.points['17']['actor']
        self.choose(actor,1014041203)
        actor,_ = self.talk(17)
        self.choose(actor,1014041301)
        self.choose(actor,1014041203,params=1)
        p = self.world.points['17']
        self.stand(dict(p['position'],layer=p['layer']),layer_bias=1)
        self.choose(actor,1014041203)
        actor,_ = self.talk(17)
        self.stand(dict(p['position'],layer=p['layer']),offset=1000)
        self.choose(actor,1014041203)
        actor,_ = self.talk(17)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = 0,state.powers[0][1]
        self.game.store._commit(state)
        self.choose(actor,1014041203)
        self.assertEqual(self.event.step,drunken.YUN)
        self.saved()


class DrunkenCareerTests(unittest.TestCase):
    def replay(self, career):
        flow = WanxiangDrunkenTests()
        flow.career = career
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        flow.test_real_skill_combat_three_menus_and_every_checkpoint_resume()

    def test_conglong(self):
        self.replay(10)

    def test_changsheng(self):
        self.replay(12)


if __name__ == '__main__':
    unittest.main()
