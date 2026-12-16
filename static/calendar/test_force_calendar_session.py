"""真实Coordinator的D47初始化与在线分配刷新，只写临时角色。"""
import copy
import json
import struct
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall'), str(HERE.parent / 'world_mobs')]
from emulate_empty_actor import CPU, OUTPUT
from static.world_mobs import test_world_mob_session as fixture
from native_purchase_store import PurchaseStore
from native_purchase_store import Offer
import force_calendar_state
import force_completion_state
import actor_activity_state
import weekly_calendar_state
import renown_state
import force_ordinary_state


class ForceCalendarSession(unittest.TestCase):
    def test_real_coordinator_263_goods_notices_and_two_merchants_before_reward(self):
        self.entity_chain('263',1794621700,45505,(78499,259647),'native_force_1','tiankui',100,
                          map_id=10011,npc_template=31120200,npc_position=(77183,259627),
                          entity_identity='263.40752',more_entities=('263.40759','263.40753','263.40760'),
                          duration=1,return_dialogs=((31120204,(78215,260656),2),(31120202,(78204,261008),3)),
                          decorations=('263.40681','263.40689','263.40707','263.40708'))

    def test_real_coordinator_256_public_luqing_then_three_teas_and_zhu_return(self):
        self.entity_chain('256',1794967300,45907,(132033,219012),'native_force_2','native_money_11',5000,
                          map_id=10011,npc_template=31120221,npc_position=(137676,216229),
                          entity_identity='256.40656',more_entities=('256.40657','256.40658'),
                          duration=1,force_amount=220,return_dialog=True,
                          intro_dialogs=((45909,10105911,(129631,217162),1),))

    def test_real_coordinator_265_both_npcs_wood_and_water_then_jar_and_return(self):
        self.entity_chain('265',1794967300,45516,(115727,211542),'native_force_1','tiankui',100,
                          map_id=10011,npc_template=31120193,npc_position=(118108,210800),
                          entity_identity='265.40776',more_entities=('265.40798','265.40777','265.40778','265.40801'),
                          duration=1,return_dialog=True,
                          intro_dialogs=((45518,31120194,(118695,212248),1),),
                          return_npc=(31120194,(118695,212248)))

    def test_real_coordinator_222_starts_with_bamboo_collection_then_original_talks(self):
        self.entity_chain('222',1794535300,45206,(209914,212263),'native_force_3','tiankui',100,
                          map_id=10002,npc_template=31120123,npc_position=(207427,212015),
                          entity_identity='222.40788',more_entities=('222.40789','222.40790','222.40809','222.40810','222.40811'),
                          duration=1,return_dialog=True,
                          middle_dialogs=((45209,45208,31120123,(207427,212015),1),))

    def test_real_coordinator_227_conditional_npc_hides_after_flowers_before_incense(self):
        self.entity_chain('227',1794535300,45229,(287084,99546),'native_force_3','tiankui',100,
                          map_id=10002,npc_template=31120133,npc_position=(314741,116989),
                          entity_identity='227.40940',more_entities=('227.40937','227.40941','227.40938','227.40942','227.40939','227.40953'),
                          duration=1,force_amount=220,
                          middle_dialogs=((45233,45232,31120134,(318066,107187),3),),
                          decorations=('227.40952',),hidden_npcs=((45231,31120133),))

    def test_real_coordinator_258_three_collection_children_then_final_mochou_return(self):
        self.entity_chain('258',1794967300,45918,(251376,355985),'native_force_2','native_money_11',5000,
                          map_id=10011,npc_template=31120166,npc_position=(250801,348741),
                          entity_identity='258.40523',more_entities=('258.40524','258.40525','258.40522','258.40803'),
                          duration=1,return_dialog=True,
                          decorations=tuple(f'258.{i}' for i in (40521,40537,40838,40840,40535,40539,40816,40818,40820,40822)))

    def test_real_coordinator_231_original_source4_intro_then_second_npc_and_collects(self):
        self.entity_chain('231',1794535300,46018,(66677,343729),'native_force_2','native_money_11',5000,
                          map_id=10002,npc_template=31120220,npc_position=(65365,333488),
                          entity_identity='231.41170',more_entities=('231.41155','231.41171','231.41156','231.41172','231.41157'),
                          duration=1,return_dialog=True,
                          intro_dialogs=((46020,31120164,(57388,342771),0),),
                          return_npc=(31120164,(57388,342771)))

    def test_real_coordinator_232_oilstone_return_then_two_logs_and_decorations(self):
        self.entity_chain('232',1794535300,46024,(84859,316525),'native_force_2','native_money_11',5000,
                          map_id=10002,npc_template=31120158,npc_position=(84972,320964),
                          entity_identity='232.41184',more_entities=('232.41185','232.41186','232.41197','232.41201'),
                          duration=1,middle_dialogs=((46029,46028,31120158,(84972,320964),2),),
                          decorations=tuple(f'232.{i}' for i in (41198,41199,41200,41278,41279,41280,41285,41286)))

    def test_real_coordinator_117_native_npc_entity_collection_and_primary_reward(self):
        self.entity_chain('117', 1794448900, 45485, (292166, 259182), 'native_force_1', 'tiankui', 100)

    def test_real_coordinator_120_native_clue_and_four_seas_song_money_reward(self):
        self.entity_chain('120', 1794189700, 45885, (288459, 281259), 'native_force_2', 'native_money_11', 5000)

    def test_real_coordinator_241_original_npc_one_second_papers_and_return_dialog(self):
        self.entity_chain('241', 1794276100, 45627, (293549, 213599), 'native_force_1', 'tiankui', 100,
                          map_id=10002, npc_template=31120199, npc_position=(294361, 210163),
                          entity_identity='241.41230', duration=1, force_amount=220, return_dialog=True)

    def test_real_coordinator_236_two_actual_entities_and_persistent_partial_count(self):
        self.entity_chain('236',1794276100,45603,(308665,131839),'native_force_1','tiankui',100,
                          map_id=10002,npc_template=31120178,npc_position=(308141,127598),
                          entity_identity='236.40955',more_entities=('236.40956',),duration=1,return_dialog=True)

    def test_real_coordinator_224_both_original_categories_three_each_before_reward(self):
        self.entity_chain('224',1794276100,45216,(185714,83870),'native_force_3','tiankui',150,
                          map_id=10002,npc_template=31120129,npc_position=(177437,90718),
                          entity_identity='224.40819',more_entities=('224.40820','224.40821','224.40853','224.40861','224.40862'),
                          duration=1,force_amount=500,return_dialog=True)

    def test_real_coordinator_225_water_and_three_herbs_original_reward(self):
        self.entity_chain('225',1794276100,45221,(302778,198142),'native_force_3','tiankui',100,
                          map_id=10002,npc_template=31120130,npc_position=(298014,203560),
                          entity_identity='225.40932',more_entities=('225.40912','225.40913','225.40914'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_250_jiangnan_two_original_categories_and_primary_reward(self):
        self.entity_chain('250',1794362500,45106,(305245,261178),'native_force_3','tiankui',100,
                          map_id=10011,npc_template=31120138,npc_position=(313352,255939),
                          entity_identity='250.40468',more_entities=('250.40490','250.40469','250.40492','250.40470','250.40493'),
                          duration=1,force_amount=220,return_dialog=True)

    def test_real_coordinator_257_jiangnan_six_collects_and_song_money_reward(self):
        self.entity_chain('257',1794621700,45913,(194180,99186),'native_force_2','native_money_11',5000,
                          map_id=10011,npc_template=31120168,npc_position=(197356,98816),
                          entity_identity='257.40615',more_entities=('257.40635','257.40616','257.40636','257.40617','257.40637'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_239_medicine_stages_require_commit_before_next_collect(self):
        self.entity_chain('239',1794276100,45618,(248849,149961),'native_force_1','tiankui',100,
                          map_id=10002,npc_template=31120187,npc_position=(262208,152972),
                          entity_identity='239.40995',more_entities=('239.40996','239.40997','239.41018','239.41019','239.41020'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_218_both_ledger_halves_then_nonconsecutive_roster_stage(self):
        self.entity_chain('218',1794448900,45418,(221686,270879),'native_force_1','tiankui',100,
                          map_id=10001,npc_template=31120064,npc_position=(221823,270405),
                          entity_identity='218.40925',more_entities=('218.40926','218.40927'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_115_original_clue_return_and_juezhixuan_reward(self):
        self.entity_chain('115',1794621700,45185,(139085,274204),'native_force_3','tiankui',100,
                          map_id=10011,npc_template=2430019,npc_position=(147217,267113),
                          duration=3,return_dialog=True)

    def test_real_coordinator_118_original_clue_return_and_haizheng_reward(self):
        self.entity_chain('118',1794967300,45585,(158224,277290),'native_force_1','tiankui',100,
                          map_id=10011,npc_template=2430021,npc_position=(147214,267127),
                          duration=3,return_dialog=True)

    def test_real_coordinator_116_dongyue_two_sequential_clues_and_original_reward(self):
        self.entity_chain('116',1794880900,45285,(307833,140396),'native_force_3','tiankui',100,
                          map_id=10002,npc_template=2430018,npc_position=(308873,132648),
                          entity_identity='116.40780',more_entities=('116.40781',),duration=3)

    def test_real_coordinator_119_dongyue_two_sequential_clues_and_original_reward(self):
        self.entity_chain('119',1794880900,45685,(223032,140214),'native_force_1','tiankui',100,
                          map_id=10002,npc_template=2430020,npc_position=(225899,134313),
                          entity_identity='119.40782',more_entities=('119.40783',),duration=3)

    def test_real_coordinator_122_layer_one_second_clue_and_commerce_reward(self):
        self.entity_chain('122',1794880900,46085,(257647,249942),'native_force_2','native_money_11',5000,
                          map_id=10002,npc_template=2430022,npc_position=(264198,242115),
                          entity_identity='122.40784',more_entities=('122.40785',),duration=3)

    def test_real_coordinator_121_layer_zero_clue_and_return_reward(self):
        self.entity_chain('121',1794621700,45987,(87471,288395),'native_force_2','native_money_11',5000,
                          map_id=10011,npc_template=2430023,npc_position=(82308,283897),
                          entity_identity='121.40467',duration=3,return_dialog=True)

    def test_real_coordinator_121_layer_one_clue_and_return_reward(self):
        self.entity_chain('121',1794621700,45987,(87250,288671),'native_force_2','native_money_11',5000,
                          map_id=10011,npc_template=2430023,npc_position=(82308,283897),
                          entity_identity='121.40466',duration=3,return_dialog=True)

    def test_real_coordinator_209_original_herb_chain_and_reward(self):
        self.entity_chain('209',1794448900,45009,(62000,306468),'native_force_3','tiankui',100,
                          map_id=10001,npc_template=31120020,npc_position=(84258,298341),
                          entity_identity='209.40843',more_entities=('209.40840','209.40845','209.40858','209.40847','209.40859'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_229_original_npc_flow_and_commerce_reward(self):
        self.entity_chain('229',1794276100,46008,(80450,82268),'native_force_2','native_money_11',5000,
                          map_id=10002,npc_template=31120159,npc_position=(83485,86699),
                          entity_identity='229.41071',more_entities=('229.41091','229.41072','229.41094','229.41073','229.41095'),
                          duration=1,force_amount=300,return_dialog=True)

    def test_real_coordinator_230_original_npc_flow_and_commerce_reward(self):
        self.entity_chain('230',1794535300,46013,(99670,41997),'native_force_2','native_money_11',5000,
                          map_id=10002,npc_template=31120160,npc_position=(95088,34537),
                          entity_identity='230.41129',more_entities=('230.41113','230.41130','230.41114','230.41131','230.41115'),
                          duration=1,force_amount=300,return_dialog=True)

    def entity_chain(self, key, first_day, parent, position, reputation, money, amount, *, map_id=10001,
                     npc_template=10101037, npc_position=(295077, 259794), entity_identity=None,
                     duration=3, force_amount=300, return_dialog=False, more_entities=(),
                     intro_dialogs=(),middle_dialogs=(),return_npc=None,decorations=(),hidden_npcs=(),return_dialogs=()):
        from native_role_store import save_roles
        base = fixture.WorldSessionTests(); base.setUp(); self.addCleanup(base.tearDown)
        role = dict(base.session.roles.roles[0], career=5, level=130, map_id=map_id,
                    map_x=npc_position[0], map_y=npc_position[1])
        save_roles(base.root / 'offline_roles.json', [role])
        base.terrain.pos = (*npc_position,1000,0)
        base.session = base.fresh(); base.login(base.session); base.select(base.session, role)
        c = base.session
        c.handle_request(0xd47, struct.pack('>IIQQIIII',40,0xd47,1,role['actor_id'],0xd47,map_id,0,0))
        mall, normal = c.active[2], c.calendar.force_ordinary
        for week in range(52):
            now = first_day + week * 7 * 86400
            proposed = copy.deepcopy(mall.store.state); proposed.force_calendar = force_calendar_state.initial()
            force_calendar_state.prepare(proposed, role['actor_id'], role['level'], now)
            if key in proposed.force_calendar['tasks']: break
        else: self.fail(f'No real assignment of Task{key}')
        proposed.force_completion = force_completion_state.initial()
        proposed.force_ordinary = force_ordinary_state.initial()
        proposed.actor_activity = actor_activity_state.initial()
        mall.store._commit(proposed)
        for service in (c.calendar.force, c.calendar.activity, c.calendar.force_quick, c.calendar.weekly, normal, c.npcs):
            service.clock = lambda: now
        c.calendar.force_quick.initial()
        mono = 100.0
        entity_service = normal.entities[key if entity_identity is None else entity_identity]
        entity_service.mono = lambda: mono

        def send(mid, body):
            return c.handle_request(mid, struct.pack('>IIIIQI',28+len(body),mid,0,201,role['actor_id'],mid)+body)

        def ground_query(token):
            request_id,scene,points=next(row for row in base.terrain.calls if row[0]==token)
            base.terrain.results[request_id]=dict(scene=scene,points=[
                dict(p,ok=True,wire_z=500,physical_z=1000,z_factor=2) for p in points])

        def talk_stage(child,template,place,arg,*,accept=True,commit=True):
            nonlocal now
            base.terrain.pos=(*place,1000,0)
            c.npcs.poll_replies()
            if c.npcs.pending:ground_query(c.npcs.pending);c.npcs.poll_replies()
            point=next(p for p in c.npcs.points.values() if p['template_id']==template)
            if point['actor'] not in c.npcs.visible:
                now=max(now,c.npcs.retry_at);c.npcs.poll_replies()
                if c.npcs.pending:ground_query(c.npcs.pending);c.npcs.poll_replies()
            self.assertIn(point['actor'],c.npcs.visible)
            send(0xcdc,struct.pack('>Q',point['actor']))
            if accept:send(0x1b64,struct.pack('>IB',child,0))
            packets=send(0x1bef,struct.pack('>IQi',child,point['actor'],arg))
            event=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x1be5)
            local=next(step for step in normal.tasks[key]['steps'] if step['quest_id']==child)['source_indices'].index(arg)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,child,local,1,0))
            result=next(p for p in send(0x1b78,struct.pack('>IBI',child,0,0)) if int.from_bytes(p[4:8],'big')==0x1b81)
            self.assertEqual(struct.unpack_from('>Ii',result,12),(child,0 if commit else -1))

        for identity in decorations:
            decoration=normal.entities[identity]
            self.assertFalse(decoration.collectable)
            self.assertNotIn(key,mall.store.state.force_ordinary['accepted'])
            base.terrain.pos=(decoration.place['x'],decoration.place['y'],1000,decoration.place['plane'])
            packets=decoration.poll_replies()
            if decoration.ground_request is not None:ground_query(decoration.ground_request)
            packets+=decoration.poll_replies()
            packet=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x821)
            cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3954bf0),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT,4),decoration.data['entity_id'])
            saved=mall.store.path.read_bytes()
            denied=send(0xbce,struct.pack('>iQQ',1,decoration.point['rid'],role['actor_id']))
            notice=next(p for p in denied if int.from_bytes(p[4:8],'big')==0xbd7)
            self.assertEqual(struct.unpack_from('>i',notice,28)[0],-1)
            self.assertNotIn(0x15f,[int.from_bytes(p[4:8],'big') for p in denied])
            self.assertEqual(mall.store.path.read_bytes(),saved)
        base.terrain.pos=(*npc_position,1000,0)
        c.npcs.poll_replies()
        if c.npcs.pending: ground_query(c.npcs.pending); c.npcs.poll_replies()
        npc = next(p for p in c.npcs.points.values() if p['template_id'] == npc_template)
        task=normal.tasks[key]
        self.assertEqual(task['quest_id'],parent)
        first=task['steps'][0]['quest_id']
        if npc['actor'] not in c.npcs.visible:
            # D47旧批次收到后，原NPC桥等待两秒才查询新分配的缺失点。
            now=max(now,c.npcs.retry_at)
            c.npcs.poll_replies()
            if c.npcs.pending:ground_query(c.npcs.pending);c.npcs.poll_replies()
        self.assertIn(npc['actor'], c.npcs.visible)
        send(0xcdc, struct.pack('>Q', npc['actor']))
        send(0x1b64, struct.pack('>IB',parent,0)); send(0x1b64, struct.pack('>IB',first,0))
        saved=mall.store.path.read_bytes()
        duplicate=send(0x1b64,struct.pack('>IB',first,0))
        result=next(p for p in duplicate if int.from_bytes(p[4:8],'big')==0x1b6d)
        self.assertEqual(struct.unpack_from('>Ii',result,12),(first,-1))
        self.assertIn(0x6c3,[int.from_bytes(p[4:8],'big') for p in duplicate])
        self.assertEqual(mall.store.path.read_bytes(),saved)
        first_arg=task['steps'][0]['source_indices'][0]
        first_is_collect=task['goals'][first_arg]['kind']=='QRT_TRIG_ENTITY'
        if not first_is_collect:
            send(0x1bef, struct.pack('>IQi',first,npc['actor'],first_arg)); send(0x1b78,struct.pack('>IBI',first,0,0))
        for dialog in intro_dialogs:talk_stage(*dialog)
        self.assertEqual((entity_service.place['x'],entity_service.place['y']),position)
        collection = [entity_service, *(normal.entities[identity] for identity in more_entities)]
        self.assertEqual(len(collection),sum(g['count'] for g in normal.tasks[key]['goals'] if g['kind']=='QRT_TRIG_ENTITY'))
        counts={entity.source_index:0 for entity in collection}
        current_child=None;visited=[]
        for index, entity_service in enumerate(collection):
            if current_child!=entity_service.child:
                if current_child is not None:
                    hide_points=[next(p for p in c.npcs.points.values() if p['template_id']==template)
                                 for child,template in hidden_npcs if child==current_child]
                    for point in hide_points:
                        base.terrain.pos=(point['x'],point['y'],1000,point['layer'])
                        c.npcs.poll_replies()
                        if c.npcs.pending:ground_query(c.npcs.pending);c.npcs.poll_replies()
                        self.assertIsNotNone(c.npcs.interaction_point(point['actor']))
                    replies=send(0x1b78,struct.pack('>IBI',current_child,0,0))
                    result=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x1b81)
                    self.assertEqual(struct.unpack_from('>Ii',result,12),(current_child,0))
                    for point in hide_points:
                        self.assertIsNone(c.npcs.interaction_point(point['actor']))
                        c.npcs.poll_replies()
                        self.assertNotIn(point['actor'],c.npcs.visible)
                for before_child,*dialog in middle_dialogs:
                    if before_child==entity_service.child:talk_stage(*dialog)
                current_child=entity_service.child;visited.append(current_child)
                if current_child!=first or not first_is_collect:
                    accepted=send(0x1b64,struct.pack('>IB',current_child,0))
                    result=next(p for p in accepted if int.from_bytes(p[4:8],'big')==0x1b6d)
                    self.assertEqual(struct.unpack_from('>Ii',result,12),(current_child,0))
            step=next(s for s in task['steps'] if s['quest_id']==current_child)
            entity_service.mono = lambda: mono
            base.terrain.pos = (entity_service.place['x'],entity_service.place['y'],1000,entity_service.place['plane'])
            packets = entity_service.poll_replies()
            if entity_service.ground_request is not None:
                ground_query(entity_service.ground_request)
            packets += entity_service.poll_replies()
            self.assertIn(0x821, [int.from_bytes(p[4:8],'big') for p in packets])
            entity = entity_service.point['rid']
            packets = send(0xbce, struct.pack('>iQQ',1,entity,role['actor_id']))
            self.assertIn(0x15f, [int.from_bytes(p[4:8],'big') for p in packets])
            source=entity_service.source_index
            self.assertEqual(mall.store.state.force_ordinary['accepted'][key]['counters'][source],counts[source])
            mono += duration; now += duration
            packets = normal.poll_replies()
            event = next(p for p in packets if int.from_bytes(p[4:8],'big')==0x1be5)
            counts[source]+=1
            local=step['source_indices'].index(source)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,current_child,local,counts[source],0))
            mall.store.state = PurchaseStore(mall.store.path,role['actor_id'],mall.store.policies).state
            self.assertEqual(mall.store.state.force_ordinary['accepted'][key]['counters'][source],counts[source])
            if any(counts[i]<task['goals'][i]['count'] for i in step['source_indices']):
                premature=send(0x1b78,struct.pack('>IBI',current_child,0,0))
                result=next(p for p in premature if int.from_bytes(p[4:8],'big')==0x1b81)
                self.assertEqual(struct.unpack_from('>Ii',result,12),(current_child,-1))
        expected=[s['quest_id'] for s in task['steps'] if any(task['goals'][i]['kind']=='QRT_TRIG_ENTITY' for i in s['source_indices'])]
        self.assertEqual(visited,expected)
        self.assertEqual(mall.store.state.actor_activity['active'],0)
        send(0x1b78,struct.pack('>IBI',current_child,0,0))
        if return_dialog or return_dialogs:
            incomplete = send(0x1b78,struct.pack('>IBI',parent,0,0))
            result = next(p for p in incomplete if int.from_bytes(p[4:8],'big') == 0x1b81)
            self.assertEqual(struct.unpack_from('>Ii',result,12),(parent,-1))
            last=task['steps'][-1]['quest_id']
            if return_dialogs:
                for index,(template,place,arg) in enumerate(return_dialogs):
                    talk_stage(last,template,place,arg,accept=index==0,commit=index==len(return_dialogs)-1)
            else:
                return_arg=normal.tasks[key]['steps'][-1]['source_indices'][0]
                target_template,target_position=(npc_template,npc_position) if return_npc is None else return_npc
                talk_stage(last,target_template,target_position,return_arg)
        before = mall.store.state.wallets.get(reputation,0)
        money_before = mall.store.state.wallets.get(money,0)
        replies = send(0x1b78,struct.pack('>IBI',parent,0,0))
        result = next(p for p in replies if int.from_bytes(p[4:8],'big')==0x1b81)
        self.assertEqual(struct.unpack_from('>Ii',result,12),(parent,0))
        self.assertEqual(mall.store.state.wallets[reputation],before+force_amount)
        self.assertEqual(mall.store.state.wallets[money],money_before+amount)
        wallet = next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x6cd)
        money_index={'native_money_11':11,'tiankui':9}[money]
        self.assertEqual(struct.unpack_from('>Q', wallet, 20 + money_index*8)[0],money_before+amount)
        self.assertEqual(mall.store.state.actor_activity['active'],50)
        self.assertNotIn(key,mall.store.state.force_calendar['tasks'])
        saved = mall.store.path.read_bytes(); send(0x1b78,struct.pack('>IBI',parent,0,0))
        self.assertEqual(mall.store.path.read_bytes(),saved)
        if decorations:
            normal.poll_replies()
            self.assertTrue(all(not normal.entities[identity].visible for identity in decorations))

    def test_real_coordinator_ordinary_quest_uses_spawned_original_npcs_and_atomic_reward(self):
        base = fixture.WorldSessionTests(); base.setUp(); self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c, mall = base.session, base.session.active[2]
        quick, normal = c.calendar.force_quick, c.calendar.force_ordinary
        self.assertIs(normal.c, c)
        for week in range(52):
            now = 1794621700 + week * 7 * 86400
            proposed = copy.deepcopy(mall.store.state)
            proposed.force_calendar = force_calendar_state.initial()
            force_calendar_state.prepare(proposed, role['actor_id'], role['level'], now)
            if '252' in proposed.force_calendar['tasks']:
                break
        else:
            self.fail('No real Saturday allocation of Task252')
        proposed.force_completion = force_completion_state.initial()
        proposed.force_ordinary = force_ordinary_state.initial()
        proposed.actor_activity = actor_activity_state.initial()
        mall.store._commit(proposed)
        for service in (c.calendar.force, c.calendar.activity, quick, normal, c.npcs):
            service.clock = lambda: now
        quick.initial()
        sequence = 0

        def send(mid, body):
            nonlocal sequence
            sequence += 1
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, sequence, role['actor_id'], mid) + body
            return c.handle_request(mid, raw)

        def approach(template):
            nonlocal now
            now += 3  # Advance the existing NPC terrain-request retry clock.
            point = next(point for point in c.npcs.points.values() if point['template_id'] == template
                         and c.npcs.force_assignment_visible(point))
            base.terrain.pos = (point['x'], point['y'], 1000, 0)
            c.npcs.poll_replies()
            if c.npcs.pending:
                base.terrain.complete()
                c.npcs.poll_replies()
            self.assertIn(point['actor'], c.npcs.visible)
            replies = send(0xcdc, struct.pack('>Q', point['actor']))
            self.assertIn(0xce5, [int.from_bytes(p[4:8], 'big') for p in replies])
            self.assertEqual(c.npcs.talking, point['actor'])
            return point['actor']

        approach(31120139)
        replies = send(0x1b64, struct.pack('>IB', 45115, 0))
        self.assertEqual(struct.unpack_from('>Ii', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x1b6d), 12), (45115, 0))
        task = normal.tasks['252']
        for step in task['steps']:
            qid = step['quest_id']
            replies = send(0x1b64, struct.pack('>IB', qid, 0))
            self.assertEqual(struct.unpack_from('>Ii', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x1b6d), 12), (qid, 0))
            for index in step['source_indices']:
                npc = approach(task['goals'][index]['target'])
                replies = send(0x1bef, struct.pack('>IQi', qid, npc, index))
                self.assertIn(0x1be5, [int.from_bytes(p[4:8], 'big') for p in replies])
            replies = send(0x1b78, struct.pack('>IBI', qid, 0, 0))
            self.assertEqual(struct.unpack_from('>Ii', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x1b81), 12), (qid, 0))
        self.assertEqual(mall.store.state.actor_activity['active'], 0)  # Children have no copied parent rewards.
        self.assertEqual(mall.store.state.force_ordinary['accepted']['252']['counters'][:3], [1, 1, 1])
        before = mall.store.state.wallets.get('native_force_3', 0)
        replies = send(0x1b78, struct.pack('>IBI', 45115, 0, 0))
        self.assertEqual(struct.unpack_from('>Ii', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x1b81), 12), (45115, 0))
        self.assertEqual(mall.store.state.wallets['native_force_3'], before + 300)
        self.assertEqual(mall.store.state.actor_activity['active'], 50)
        self.assertNotIn('252', mall.store.state.force_calendar['tasks'])
        saved = mall.store.path.read_bytes()
        send(0x1b78, struct.pack('>IBI', 45115, 0, 0))
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_real_coordinator_weekly_haizheng_receives_renown_cash_and_counters(self):
        base = fixture.WorldSessionTests(); base.setUp(); self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c, now = base.session, 1794189700
        mall, service = c.active[2], c.calendar.force_quick
        proposed = copy.deepcopy(mall.store.state)
        proposed.force_calendar = force_calendar_state.initial()
        proposed.force_completion = force_completion_state.initial()
        proposed.actor_activity = actor_activity_state.initial()
        proposed.weekly_calendar = weekly_calendar_state.initial()
        proposed.renown = renown_state.initial()
        proposed.renown.update(dwPrestige_cur_value=123, dwFame_level=3)
        mall.store._deliver(proposed, Offer('test.force.renown', 9554049, 2, 'points', 0, 1), 1)
        mall.store._commit(proposed); mall._restore()
        for component in (c.calendar.force, c.calendar.activity, c.calendar.weekly, service): component.clock = lambda: now
        c.calendar.force.initial(); c.calendar.activity.initial(); service.initial()
        weekly = next(key for key in mall.store.state.force_calendar['tasks'] if key in ('7', '8'))
        item = next(item for item in mall.store.state.items if item.template_id == 9554049)
        import hashlib
        for sequence in range(1, 100):
            body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 89)
            raw = struct.pack('>IIIIQI', 28+len(body), 0x3e80, 0, sequence, role['actor_id'], 0x3e80) + body
            token = c.session_nonce + '.' + hashlib.sha256(raw).hexdigest()
            eligible = service.eligible(mall.store.state)
            eligible.sort(key=lambda key: hashlib.sha256((token + ':' + key + ':' +
                str(mall.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if weekly in eligible[:2]: break
        else: self.fail('Missing actual Haizheng selection')
        money_before = mall.store.state.wallets.get('bound_silver', 0)
        packets = c.handle_request(0x3e80, raw)
        result = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, 9554049, 89))
        self.assertEqual(mall.store.state.renown['dwFame_cur_value'], 400)
        self.assertEqual(mall.store.state.renown['dwPrestige_cur_value'], 123)
        self.assertEqual(mall.store.state.renown['dwFame_level'], 3)
        self.assertEqual(mall.store.state.wallets['bound_silver'], money_before+1000000)
        self.assertEqual(mall.store.state.weekly_calendar['statistics'], {'4294': 1000000, '4158': 1, '4180': 1})
        self.assertEqual(mall.store.state.weekly_calendar['experience'], 0)
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48a9)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3c47620), (0, 49))
        self.assertEqual(cpu.read(OUTPUT+16, 4), 400)
        saved = mall.store.path.read_bytes(); c.handle_request(0x3e80, raw)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        activity = copy.deepcopy(mall.store.state.actor_activity)
        pills = sum(i.count for i in mall.store.state.items if i.template_id == 18020005 and i.flags & 1)
        claim = struct.pack('>IIIIQIi', 32, 0x2012, 0, 900, role['actor_id'], 0x2012, 20831)
        packets = c.handle_request(0x2012, claim)
        result = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x2013)
        self.assertEqual(struct.unpack_from('>ii', result, 12), (20831, 0))
        self.assertEqual(mall.store.state.weekly_calendar['experience'], 80)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 18020005 and i.flags & 1), pills + 100)
        self.assertEqual(mall.store.state.actor_activity, activity)
        saved = mall.store.path.read_bytes(); c.handle_request(0x2012, claim)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_real_coordinator_consumes_force_item_and_commits_full_round_once(self):
        base = fixture.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c = base.session
        service = c.calendar.force_quick
        self.assertIs(service.c, c)
        mall = c.active[2]
        proposed = copy.deepcopy(mall.store.state)
        proposed.force_calendar = force_calendar_state.initial()
        proposed.force_completion = force_completion_state.initial()
        proposed.actor_activity = actor_activity_state.initial()
        mall.store._deliver(proposed, Offer('test.force.quick', 9554049, 2, 'points', 0, 1), 1)
        mall.store._commit(proposed)
        mall._restore()
        now = 1794448900
        for component in (c.calendar.force, c.calendar.activity, service):
            component.clock = lambda: now
        c.calendar.force.initial(); c.calendar.activity.initial(); service.initial()
        item = next(item for item in mall.store.state.items if item.template_id == 9554049)
        body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 88)
        raw = struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, 500, role['actor_id'], 0x3e80) + body
        old_weekly = copy.deepcopy(mall.store.state.weekly_calendar)
        packets = c.handle_request(0x3e80, raw)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x3e84 for p in packets))
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 9554049), 1)
        self.assertEqual(mall.store.state.force_completion['rounds'], 1)
        self.assertEqual(mall.store.state.actor_activity['active'], 150)
        self.assertEqual(mall.store.state.weekly_calendar, old_weekly)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 18020010), 200)
        money = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6cd)
        for key, index in (('silver', 0), ('bound_silver', 1), ('native_money_6', 6), ('tiankui', 9), ('native_money_11', 11)):
            if key in mall.store.state.wallets:
                self.assertEqual(struct.unpack_from('>Q', money, 20 + index*8)[0], mall.store.state.wallets[key])
        saved = mall.store.path.read_bytes()
        c.handle_request(0x3e80, raw)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        cold = PurchaseStore(mall.store.path, role['actor_id'], mall.store.policies)
        self.assertEqual(cold.state.force_completion, mall.store.state.force_completion)

    def test_real_d47_and_online_refresh_publish_only_saved_assignments(self):
        base = fixture.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, initial, _ = base.enter_world()
        coordinator = base.session
        service = coordinator.calendar.force
        self.assertIs(service.mall, coordinator.active[2])
        self.assertIs(service.role, coordinator.role)
        store = service.mall.store
        progress = copy.deepcopy(store.state.force_calendar)
        packets = [p for p in initial if int.from_bytes(p[4:8], 'big') == 0x189c]
        self.assertEqual(len(packets), 1)
        cpu = CPU(packets[0][12:])
        self.assertEqual(cpu.run(0x3ab5310), (0, len(packets[0]) - 12))
        self.assertEqual(cpu.read(OUTPUT + 4, 4), len(progress['tasks']))
        info = [p for p in initial if int.from_bytes(p[4:8], 'big') == 0x189d]
        self.assertEqual(len(info), 1)
        cpu = CPU(info[0][12:])
        self.assertEqual(cpu.run(0x3ab4cd0), (0, len(info[0]) - 12))
        self.assertEqual(cpu.read(OUTPUT, 1), 3)
        active = [p for p in initial if int.from_bytes(p[4:8], 'big') == 0xf3d]
        self.assertEqual(len(active), 1)
        self.assertIs(coordinator.calendar.activity.mall, coordinator.active[2])
        cpu = CPU(active[0][12:])
        self.assertEqual(cpu.run(0x3adfe70), (0, len(active[0]) - 12))
        renown = [p for p in initial if int.from_bytes(p[4:8], 'big') == 0x48a9]
        self.assertEqual(len(renown), 1)
        cpu = CPU(renown[0][12:])
        self.assertEqual(cpu.run(0x3c47620), (0, 49))
        doc = json.loads(store.path.read_bytes())
        self.assertEqual(doc['force_calendar'], progress)
        old_wallets = copy.deepcopy(store.state.wallets)
        old_xp = copy.deepcopy(store.state.actor_experience)
        service.clock = lambda: progress['day'] + 86400
        packets = coordinator.calendar.poll_replies()
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x189c for p in packets), 1)
        self.assertEqual(store.state.force_calendar['day'], progress['day'] + 86400)
        self.assertEqual(store.state.wallets, old_wallets)
        self.assertEqual(store.state.actor_experience, old_xp)
        loaded = PurchaseStore(store.path, role['actor_id'], store.policies)
        self.assertEqual(loaded.state.force_calendar, store.state.force_calendar)
        self.assertFalse(any(name == ('force_calendar_assignment_failed',) for name, fields in base.events))


if __name__ == '__main__':
    unittest.main()
