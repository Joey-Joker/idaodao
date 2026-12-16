"""Actual Coordinator all65 scene lifecycle, using only temporary role stores.

Level200 is a test admission fixture. NPC attributes remain the original data.
The native terrain bridge gets synthetic physical1000/wire500 responses; no
game process, HTTP server, production save, or native invocation is touched.
"""
from pathlib import Path
import copy,json,struct,sys,unittest,uuid
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(CORE/'static'))
import test_career_session_integration as f
from career_session import create_career_handlers
from native_role_store import save_roles
from native_dungeon_content import content as legacy_content
from native_all_dungeon_content import content,playable_maps,supported_maps
from native_dungeon_damage import POLICY
from native_fybattle_portal import Portal
from native_dungeon_entry_npcs import ENTRY_TEMPLATES
from npc_terrain import TerrainBridge
from build_scene_probe import decode_scene
from native_yanwu import MAP as YANWU_MAP

class AllDungeonSessionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.f=f.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        config=dict(enabled=True,version=2,content='all65',policy=POLICY,maps=sorted(supported_maps()))
        (self.f.root/'offline_dungeon_rules.json').write_text(json.dumps(config),encoding='utf8')
        self.role=dict(self.f.session.roles.roles[0],level=200,career=5)
        save_roles(self.f.root/'offline_roles.json',[self.role])
        self.terrain=TerrainBridge();self.messages=[];self.events=[]
        def send(message):
            self.messages.append(copy.deepcopy(message))
            if message['type']=='npc_height_query':
                q=message['payload']
                self.assertTrue(self.terrain.receive(dict(kind='npc_height_result',
                    request_id=q['request_id'],scene=q['scene'],actor=q['actor'],map_id=q['map_id'],
                    points=[dict(p,ok=True,wire_z=500,physical_z=1000,z_factor=2) for p in q['points']])))
        self.terrain.bind(send)
        factory=lambda *a,**kw:Portal(*a,**dict(kw,start_http=False))
        with patch('native_fybattle_portal.Portal',side_effect=factory):
            self.c=create_career_handlers(f.CANDIDATE,lambda *a,**kw:self.events.append((a,kw)),terrain=self.terrain)[0]
            self.f.login(self.c);self.f.select(self.c,self.role)
        self.addCleanup(self.c.close)
        self.tick=1000
    def req(self,mid,body):
        self.tick+=1
        return struct.pack('>IIIIQI',28+len(body),mid,0,self.tick,self.role['actor_id'],mid)+body
    def loaded(self,mid):
        return self.c.handle_request(0xd47,self.req(0xd47,struct.pack('>III',mid,0,0)))
    def sample(self,x,y,mid,*,layer=0):
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample',scene=self.c.npcs.scene,
            actor=str(self.role['actor_id']),map_id=mid,position=[x,y,500,layer],
            physical_position=[x,y,1000],z_factor=2)))
    def enter_check(self,mid,packets):
        from heart_sword_content import MAPS as HEART_MAPS, encounters, plan

        runtime = self.c.dungeon
        scene=decode_scene(next(p for p in packets if f.op(p)==0x3fd))
        self.assertEqual(scene['map_id'],mid);self.assertGreater(scene['instance'],0)
        self.assertEqual(scene['level'],200)
        self.assertIsNone(runtime.boss)
        packets=self.loaded(mid)
        self.assertTrue(any('打开离线话本导航.cmd'.encode('utf-8') in packet for packet in packets))
        self.assertTrue(any('退出当前话本'.encode('utf-8') in packet for packet in packets))
        self.assertEqual(self.c.instances.context['phase'],'active')
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])
        rows = content(mid)['bosses']
        if mid in HEART_MAPS:
            context = self.c.instances.context
            self.assertEqual(context['heart_sword'], plan(scene['instance'], scene['level']))
            rows = encounters(context, rows)
        first = rows[0]
        p = first['position']
        self.assertTrue(any(str(round(p['x']/100)).encode('ascii') in packet and
                            str(round(p['y']/100)).encode('ascii') in packet for packet in packets))
        self.assertEqual(runtime.rows, rows)
        if mid==11611:
            self.assertFalse({0x138b,0x1391}&{f.op(p) for p in packets})
            self.assertIsNone(self.c.instances.designer_instance)
        runtime.poll_replies();self.assertIsNone(runtime.boss)
        self.sample(p['x']+2000,p['y'],mid,layer=p['layer'])
        runtime.poll_replies();runtime.poll_replies()
        boss=runtime.boss;self.assertIsNotNone(boss)
        self.assertEqual(boss['row']['template_id'],first['template_id'])
        self.assertEqual(boss['hp'],(first['max_hp'],)*2)
        self.assertEqual((boss['wire'][2],boss['physical'][2]),(500,1000))
        if mid in HEART_MAPS:
            from native_dungeon_heart_sword_guide import resources

            guide = runtime.heart_guide
            runtime.poll_replies()
            self.assertIsNotNone(guide.unit)
            npc = guide.unit['actor']
            x, y, _, layer = guide.unit['physical']
            self.sample(x + 100, y, mid, layer=layer)
            runtime.poll_replies()
            self.assertFalse(boss['aggro'])
            self.assertIsNone(runtime.barrier.active)
            self.assertFalse(runtime.document_mechanics.started)
            talk = self.c.handle_request(0xcdc, self.req(0xcdc, struct.pack('>Q', npc)))
            self.assertEqual(struct.unpack_from('>i', next(v for v in talk if f.op(v)==0xce5), 20)[0], 0)
            ready = resources()['npcs']['1']['ready']
            replies = self.c.handle_request(0x151a, self.req(0x151a, struct.pack('>QiI', npc, ready, 0)))
            self.assertEqual(struct.unpack_from('>i', next(v for v in replies if f.op(v)==0x1519), 12)[0], 0)
            self.assertTrue(any(f.op(v)==0x4813 for v in runtime.poll_replies()))
            self.assertTrue(runtime.document_mechanics.started)
    def leave_check(self,origin):
        packets=self.c.instances.leave_offline(uuid.uuid4().hex)
        scene=decode_scene(next(p for p in packets if f.op(p)==0x3fd))
        self.assertEqual(scene['map_id'],origin['map_id']);self.assertEqual(scene['instance'],0)
        self.loaded(origin['map_id'])
        self.assertIsNone(self.c.instances.context);self.assertIsNone(self.c.dungeon.boss)
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])
        self.assertEqual((self.c.travel.location['x'],self.c.travel.location['y']),(origin['x'],origin['y']))
    def test_all65_actual_coordinator_navigation_original_hp_and_return(self):
        c=self.c
        self.assertTrue(c.expanded)
        self.assertEqual(c.dungeon.maps, playable_maps() | {YANWU_MAP})
        self.assertIs(c.yulingong_dungeon, c.dungeon)
        fybattle_maps = {row['map_id'] for row in c.fybattle.portal_entries()}
        self.assertEqual(set(c.portal.maps), playable_maps() | fybattle_maps)
        self.assertIsNone(c.portal.http)
        self.assertEqual(c.dungeon.content_provider.__module__,'native_all_dungeon_content')
        self.assertEqual(c.dungeon.attack_provider.__name__,'native_all_dungeon_attacks')
        self.loaded(c.travel.location['map_id'])
        initial=copy.deepcopy(c.active[2].store.state)
        c.instances.catalog.wall_clock=lambda:1796961600
        for mid in sorted(playable_maps()):
            with self.subTest(map_id=mid):
                origin=copy.deepcopy(c.travel.location)
                try:
                    self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                finally:
                    context = c.instances.context
                    if context is not None and context['phase'] in ('active', 'complete'):
                        self.leave_check(origin)
        after=c.active[2].store.state
        self.assertEqual((after.items,after.wallets,after.cultivation),(initial.items,initial.wallets,initial.cultivation))
        self.assertEqual(after.travel.get('entries',{}),{})
        self.assertEqual(len(supported_maps()),65)
        self.assertEqual(playable_maps()-supported_maps(),{10127})
    def test_committed_dungeon_reward_reaches_connection_before_later_poll_fails(self):
        from dungeon_journal import enqueue, journal

        c = self.c
        mid = 202571
        self.enter_check(mid, c.instances.enter_offline(mid, uuid.uuid4().hex))
        store = c.active[2].store
        draft = copy.deepcopy(store.state)
        key, _ = enqueue(draft, 'earlier-dungeon-reward', mid, 1, [])
        store._commit(draft)
        c.dungeon.claim_at = 0

        sent = []
        notice = '本次掉落结算完成，无实物奖励。'.encode('utf-8')
        with patch('native_career_entity_runtime.poll_packets', side_effect=OSError('entity save failed')):
            with self.assertRaisesRegex(OSError, 'entity save failed'):
                sent.extend(c.iter_replies())
        self.assertEqual(sum(notice in packet for packet in sent), 1)
        self.assertIn(key, journal(store.state)['delivered'])
        self.assertNotIn(key, journal(store.state)['pending'])
        c.dungeon.claim_at = 0
        self.assertFalse(any(notice in packet for packet in c.iter_replies()))

    def test_disconnect_cleans_ground_query_for_active_dungeon_subclass(self):
        from native_dungeon_liqinglian import LiQingLian

        c = self.c
        mid = 11628
        self.enter_check(mid, c.instances.enter_offline(mid, uuid.uuid4().hex))
        runtime = c.dungeon
        runtime.index = 1
        runtime._spawn(runtime.rows[1], dict(wire_z=500, physical_z=1000))
        mechanic = runtime.document_mechanics
        self.assertIsInstance(mechanic, LiQingLian)
        mechanic.prepare_ground('jar')
        mechanic.poll_ground()
        ticket = mechanic.ground_query
        self.assertIn(ticket, self.terrain.results)
        before = runtime.store.path.read_bytes()

        c.close(release_connection=False)

        self.assertTrue(mechanic.closed)
        self.assertIsNone(mechanic.ground_query)
        self.assertNotIn(ticket, self.terrain.results)
        self.assertEqual(runtime.store.path.read_bytes(), before)

    def open_liqinglian(self, mid):
        from native_dungeon_liqinglian import rules

        c, runtime = self.c, self.c.dungeon
        self.enter_check(mid, c.instances.enter_offline(mid, uuid.uuid4().hex))
        runtime.index = 1
        runtime._spawn(runtime.rows[1], dict(wire_z=500, physical_z=1000))
        mechanic = runtime.document_mechanics
        now = [mechanic.at_ms()]
        runtime.clock = self.terrain.clock = lambda: now[0] / 1000
        draft = copy.deepcopy(runtime.store.state)
        draft.travel['instance']['liqinglian'].update(started_ms=now[0], deadline_ms=now[0]+rules()['encounter_limit_ms'])
        runtime._commit(draft)
        return mechanic, now

    def liqinglian_jar(self, mechanic):
        mechanic.prepare_ground('jar')
        mechanic.poll_ground()
        mechanic.poll_ground()
        self.assertTrue(mechanic.start_node())
        return next(iter(mechanic.saved['nodes'].values()))

    def mechanic_command(self, operation, *, drain=True):
        portal = self.c.portal
        view = portal._refresh()
        command = {key: view[key] for key in ('owner_lease', 'nonce', 'actor', 'scene', 'revision', 'instance')}
        command.update(action='mechanic', command_id=uuid.uuid4().hex, operation=operation,
            boss_id=view['encounter']['boss_id'], boss_actor=view['encounter']['actor'],
            mechanic_token=view['mechanic']['token'], mechanic_round=view['mechanic']['round'])
        headers = {'Host': '127.0.0.1:'+str(portal.port), 'Origin': portal.origin, 'Content-Type': 'application/json',
            'X-CSRF-Token': portal.csrf, 'Cookie': 'portal_session='+portal.cookie, 'Sec-Fetch-Site': 'same-origin'}
        status, _, body = portal._dispatch('POST', '/api/command', headers, json.dumps(command).encode())
        self.assertEqual(status, 202, body)
        if drain:portal.poll_replies()
        return command['command_id']

    def test_liyutang_reveal_while_bleeding_and_two_real_shared_hits(self):
        c=self.c;r=c.dungeon;self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11602,11603):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                m=r.document_mechanics;r.boss['aggro']=True
                self.sample(*m.rules['geometry']['center_xy'],mid)
                for _ in range(3):
                    if m.ground:break
                    m.poll()
                p=m.ground['center'][0]
                # 直接指定传中到达与流血，命令、扣血与地形确认均走会话入口。
                m.phase=1;m._visibility(True);m.mode='arrival'
                m.teleport_target=p;m.arrival_due=now[0]+10
                m.next_batch=m.next_basic=float('inf')
                m._request('elite',dict(elite=[(p[0]+600,*p[1:])]))
                m.poll();m.poll();self.assertEqual(m.mode,'reveal')
                g=c.portal._refresh()['mechanic']['geometry']
                self.assertEqual(g['kind'],'liyutang');self.assertIsNone(g['boss'])
                self.assertEqual(g['shares'],3);self.assertEqual(len(g['helpers']),2)
                self.mechanic_command('reveal',drain=False)
                m.bleed=dict(started=now[0]-10,next=now[0],ticks=4)
                m.poll();self.assertIsNone(m.bleed);c.portal.poll_replies()
                self.assertEqual(c.portal.last_result['status'],'executed',c.portal.last_result)
                self.assertEqual(m.mode,'exposed');self.assertTrue(m.elite['visible'])
                self.mechanic_command('heal')
                self.assertEqual(c.portal.last_result['status'],'executed',c.portal.last_result)
                self.assertIsNotNone(m.hot)
                if mid==11603:
                    m.combo_eligible=True;m.next_combo=now[0];m.poll()
                    self.assertEqual(m.combo['stage'],'bomb')
                    self.mechanic_command('gather')
                    self.assertEqual(c.portal.last_result['status'],'executed',c.portal.last_result)
                    self.assertEqual(m.pending['kind'],'gather');m.poll()
                    first=[n['hp'][0]for n in m.support.values()]
                    now[0]=m.combo['due'];self.sample(*p[:2],mid);m.poll()
                    second=[n['hp'][0]for n in m.support.values()]
                    self.assertEqual(m.combo['stage'],'flash')
                    self.assertTrue(all(v<w for v,w in zip(second,first)))
                    now[0]=m.combo['due'];self.sample(*p[:2],mid);m.poll()
                    self.assertIsNone(m.combo)
                    self.assertTrue(all(n['hp'][0]<v for n,v in zip(m.support.values(),second)))
                self.leave_check(origin)

    def test_mingyuexin_queued_guard_alignment_and_cloth_geometry(self):
        c=self.c;r=c.dungeon;self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11600,11601):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=3;r._spawn(r.rows[3],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics;r.boss['aggro']=True;a=r.boss['physical']
                self.sample(*a[:2],mid);m.poll();m.poll()
                # 独立核验导航排队和地形往返，完整血线和击杀走机制测试。
                m.mode='swords';m.poll();m.poll()
                m._open('heart',80802,2,a)
                self.sample(*m.swords['wind']['physical'][:2],mid)
                g=c.portal._refresh()['mechanic']['geometry']
                self.assertEqual((g['kind'],len(g['swords'])),('mingyuexin',4))
                self.mechanic_command('guard',drain=False);m.poll()
                self.assertEqual(m.sword_layers,1);c.portal.poll_replies()
                self.assertEqual(c.portal.last_result['status'],'executed')
                self.assertTrue(c.portal._refresh()['mechanic']['geometry']['jobs'][0]['guarded'])
                now[0]+=2;self.sample(*a[:2],mid);m.poll();self.assertEqual(m.vulnerability,0)
                if mid==11601:
                    m._request('pair',[dict(v,owner=k)for k,v in m.spec['puppet_points'].items()])
                    m.poll();first=next(iter(m.puppets.values()))
                    draft=copy.deepcopy(r.store.state);hp=draft.travel['instance']['hp'][str(first['actor'])]
                    hp[0]-=1000;r._commit(draft);first['hp']=tuple(hp)
                    g=c.portal._refresh()['mechanic']['geometry']
                    self.assertEqual(len(g['puppets']),2);self.sample(*g['center'],mid)
                    self.mechanic_command('align');self.assertEqual(c.portal.last_result['status'],'executed',c.portal.last_result)
                    self.assertEqual(m.pending['kind'],'align');self.assertFalse(m.align_used)
                    m.poll();self.assertTrue(m.align_used)
                    self.assertEqual([n['hp'][0]for n in m.puppets.values()],[3999500,3999500])
                m._p2_start()
                for i in range(6):
                    g=c.portal._refresh()['mechanic']['geometry']
                    self.assertEqual((len(g['eyes']),g['next_eye']),(7,i))
                    self.sample(*g['eyes'][i],mid);self.mechanic_command('cloth:'+str(i))
                    self.assertEqual(c.portal.last_result['status'],'executed')
                self.sample(*g['eyes'][6],mid)
                view=c.portal._refresh()['mechanic']
                self.assertEqual(view['geometry']['next_eye'],6)
                self.assertFalse(next(op for op in view['operations']if op['id']=='cloth:6')['enabled'])
                self.leave_check(origin)

    def test_puppet_xiao_silk_and_rescue_with_queued_soul_input(self):
        c=self.c;r=c.dungeon
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11600,11601):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=2;r._spawn(r.rows[2],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics;b=r.boss;b['aggro']=True
                self.sample(*b['physical'][:2],mid)
                m.poll();m.poll()
                for pct,kind in m.events:
                    hp=b['hp'][1]*pct//100;draft=copy.deepcopy(r.store.state)
                    draft.travel['instance']['hp'][str(b['actor'])]=[hp,b['hp'][1]]
                    r._commit(draft);b['hp']=(hp,b['hp'][1])
                    for _ in range(12):
                        m.poll()
                        if (kind=='silk'and m.silk or kind=='adds'and m.adds or
                                m.mode in ('soul','acu-arrival')):break
                    g=c.portal._refresh()['mechanic']['geometry']
                    self.assertEqual(g['kind'],'puppet_xiaosiwu')
                    if kind=='silk':
                        self.assertEqual(len(g['links']),12);self.assertEqual(len(g['nodes']),12)
                    elif kind=='adds':
                        self.assertEqual(sorted(v['number']for v in g['adds']),[1,2,3,4])
                        m.poll();self.assertEqual(len(c.portal._refresh()['mechanic']['geometry']['knives']),1)
                    elif kind=='soul':
                        self.assertEqual(m.mode,'soul');self.assertEqual(len(g['eyes']),5)
                        for i in (1,4,2,3,0):
                            self.sample(*m.eyes[i]['physical'][:2],mid)
                            self.mechanic_command('soul:'+str(i),drain=False)
                            m.poll();c.portal.poll_replies()
                            self.assertEqual(c.portal.last_result['status'],'executed')
                            self.assertIn(i,m.soul_used)
                        self.assertEqual(m.mode,'idle')
                    else:
                        self.assertEqual(m.mode,'acu-arrival')
                        self.sample(*g['anchor'],mid);m.poll()
                        self.assertEqual(m.mode,'acupoint')
                        for key in (('baihui','zusanli')if mid==11600 else('sanyinjiao','shenque')):
                            self.mechanic_command('rescue:'+key)
                            self.assertEqual(c.portal.last_result['status'],'executed')
                        self.assertEqual(m.mode,'idle')
                self.assertEqual(m.phase,len(m.events))
                self.assertEqual(r._npc().hp_floor,0)
                self.leave_check(origin)

    def test_yeer_original_pole_skills_switch_once_and_retire(self):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe
        from skill_support import build_cast_failure
        c=self.c;r=c.dungeon
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11600,11601):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=1;r._spawn(r.rows[1],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics;r.boss['aggro']=True
                a=r.mall.actor;p=r.boss['physical'];self.sample(*p[:2],mid)
                def cast(skill,flow):
                    return struct.pack('>IIIIQIIIHBBffQB',57,0x172,0,0,a,0x172,
                                       0,skill,flow,0,0x31,0.,0.,r.boss['actor'],0)
                self.assertIn(build_cast_failure(74345,1),c.handle_request(0x172,cast(74345,1)))
                packets=m.poll()+m.poll()
                self.assertIn(build_skill_change(74345,forget=False,source_type=1),packets)
                self.assertIn(build_buff_add(a,30204,a,30204,0,run_forever=True),packets)
                for pole,offset in enumerate((100,1300)):
                    now[0]=m.next_magnetic;self.sample(p[0]+offset,p[1],mid)
                    for _ in range(3):
                        m.poll()
                        if m.magnetic_due is not None:break
                    self.assertFalse(m._magnetic_safe(r._sample()[0]))
                    before=m.round;skill=74345+pole;buff=30204+pole;flow=3+pole
                    req=cast(skill,flow)
                    wrong=74346-pole
                    self.assertIn(build_cast_failure(wrong,8),c.handle_request(0x172,cast(wrong,8)))
                    self.mechanic_command('toggle_pole',drain=False)
                    packets=c.handle_request(0x172,req)
                    self.assertIn(build_cast_visual_probe(skill,a,flow,routine=0x101,caster_direction=0.),packets)
                    self.assertIn(build_buff_remove(a,buff,buff),packets)
                    self.assertIn(build_skill_change(skill,forget=True,source_type=1),packets)
                    self.assertIn(build_skill_change(wrong,forget=False,source_type=1),packets)
                    c.portal.poll_replies()
                    self.assertEqual(c.portal.last_result['status'],'rejected')
                    self.assertEqual(c.handle_request(0x172,req),[])
                    self.assertEqual((m.player_pole,m.round),(1-pole,before+1))
                    self.assertTrue(m._magnetic_safe(r._sample()[0]))
                    now[0]=m.magnetic_due;self.sample(p[0]+offset,p[1],mid)
                    self.assertIn(build_cast_failure(wrong,9),c.handle_request(0x172,cast(wrong,9)))
                    m.poll();self.assertIsNone(m.magnetic_due);self.assertFalse(m.failed)
                self.assertEqual(sum(':pole:' in v for v in r.context['casts']),2)
                self.leave_check(origin)
                self.assertFalse(m.pole_granted)

    def test_yeer_portal_queued_switch_tracks_calls_and_lights_matching_eye(self):
        from native_dungeon_yeer import ORDER
        c=self.c;r=c.dungeon
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11600,11601):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=1;r._spawn(r.rows[1],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics;r.boss['aggro']=True
                a=r.boss['physical'];self.sample(*a[:2],mid)
                m.poll();m.poll()
                for inner,outer,offset in ((0,800,800),(1200,3500,1200)):
                    now[0]=m.next_magnetic;self.sample(a[0]+offset,a[1],mid)
                    # 土降攻、土域和下一次玄磁同帧到期，逐次提交。
                    for _ in range(3):
                        m.poll()
                        if m.magnetic_due is not None:break
                    self.assertEqual(m.magnetic_due,now[0]+3)
                    g=c.portal._refresh()['mechanic']['geometry']
                    self.assertEqual(g['kind'],'yeer')
                    zone=g['magnetic']
                    self.assertEqual((zone['inner'],zone['outer'],zone['matched'],zone['safe']),(inner,outer,False,False))
                    self.mechanic_command('toggle_pole',drain=False)
                    if not inner:
                        m._object_request('earth',a,tag='element');m.poll()
                        self.assertEqual(len(m.objects),1)
                    c.portal.poll_replies()
                    self.assertEqual(c.portal.last_result['status'],'executed')
                    self.assertTrue(c.portal._refresh()['mechanic']['geometry']['magnetic']['safe'])
                    now[0]=m.magnetic_due;self.sample(a[0]+offset,a[1],mid)
                    m.poll();self.assertFalse(m.failed);self.assertIsNone(m.magnetic_due)
                m.mode='array_spawn';m.elements=set(ORDER);m.phase=5
                for _ in range(6):
                    m.poll()
                    if m.mode=='array':break
                self.assertEqual(m.mode,'array')
                for key in ORDER:
                    self.sample(*m.eyes[key]['physical'][:2],mid)
                    self.mechanic_command('carry:'+key);self.mechanic_command('light:'+key)
                    self.assertIn(key,m.lit)
                self.assertTrue(m.array_done)
                self.leave_check(origin)

    def test_chunyumodi_navigation_real_terrain_dive_reload_and_exit(self):
        from npc_protocol import build_npc_leave
        c=self.c;r=c.dungeon
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11600,11601):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                m=r.document_mechanics;b=r.boss;b['aggro']=True
                hp=b['hp'][1]*90//100
                draft=copy.deepcopy(r.store.state)
                draft.travel['instance']['hp'][str(b['actor'])]=[hp,b['hp'][1]]
                r._commit(draft);b['hp']=(hp,b['hp'][1])
                self.sample(*b['physical'][:2],mid)
                for _ in range(3):m.poll()
                now[0]=m.return_step['summon_at'];self.sample(*b['physical'][:2],mid);m.poll()
                self.assertEqual(m.phase,1)
                eagle=m.eagle['actor'];ex,ey=m.eagle['physical'][:2]
                now[0]=m.next_dive;self.sample(ex+1200,ey,mid)
                m.poll();m.poll()
                g=c.portal._refresh()['mechanic']['geometry']
                self.assertEqual(g['kind'],'chunyumodi');self.assertEqual(g['dive']['target'],(ex+1200,ey))
                now[0]=m.dive['due'];self.sample(ex+1200,ey+500,mid)
                m.poll();now[0]+=.5;self.sample(ex+1200,ey+500,mid);m.poll()
                g=c.portal._refresh()['mechanic']['geometry']
                self.assertEqual(g['eagle'],(ex+600,ey))
                self.assertEqual(g['player'],(ex+1200,ey+500))
                before=r.store.state.powers[0]
                now[0]+=.5;self.sample(ex+1200,ey+500,mid);m.poll()
                self.assertEqual(r.store.state.powers[0],before);self.assertEqual(m.dive['stage'],'back')
                packets=r._spawn(r.rows[0],dict(wire_z=500,physical_z=1000))
                self.assertEqual(packets.count(build_npc_leave(eagle)),1)
                restored=r.document_mechanics
                for _ in range(4):restored.poll()
                self.assertEqual(restored.eagle['actor'],eagle)
                self.assertEqual(set(r.context['hp']),{str(b['actor']),str(eagle)})
                self.leave_check(origin)

    def test_kaifeng_portal_water_across_growth_and_turn_across_flying_warning(self):
        c=self.c;mid=11562
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location);r=c.dungeon
        now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
        r.index=3;r._spawn(r.rows[3],dict(wire_z=500,physical_z=1000))
        m=r.document_mechanics;r.boss['aggro']=True
        self.sample(*r.boss['physical'][:2],mid)
        m.poll();m.poll()
        view=c.portal._refresh()['mechanic']
        self.assertEqual(view['geometry']['kind'],'luxiaojia')
        places={s['key']:s['position']for s in view['geometry']['sites']}
        for key,op in [('seed','take:seed'),('field','apply'),('water','take:water')]:
            self.sample(*places[key],mid)
            self.mechanic_command(op)
        now[0]=m.tick_at
        self.sample(*places['field'],mid)
        self.mechanic_command('apply',drain=False)
        m.poll();self.assertEqual(m.water,41)
        c.portal.poll_replies()
        self.assertEqual(c.portal.last_result['status'],'executed')
        self.assertEqual((m.water,m.growth),(43,1))
        self.leave_check(origin)

        self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
        r.index=4;r._spawn(r.rows[4],dict(wire_z=500,physical_z=1000))
        m=r.document_mechanics;r.boss['aggro']=True
        self.sample(*r.boss['physical'][:2],mid)
        m.poll();m.poll();m.poll()
        now[0]+=15
        self.sample(*m.ground['north'][0][:2],mid)
        m.poll();m.poll()
        view=c.portal._refresh()['mechanic']
        self.assertEqual(view['geometry']['role'],'north')
        self.mechanic_command(view['operations'][0]['id'])
        now[0]+=2
        self.sample(*view['geometry']['roles']['north'],mid)
        self.mechanic_command('catch')
        now[0]=m.pair['black_due']
        self.sample(*m.ground['north'][0][:2],mid)
        m.poll();m.poll()
        now[0]=m.objects[m.pair['black']]['step']['end_at']
        self.sample(*m.ground['north'][0][:2],mid)
        m.poll()
        g=c.portal._refresh()['mechanic']['geometry']
        self.assertEqual((g['kind'],g['stage'],g['white']),('yekai','turn',g['black']))
        self.mechanic_command('turn',drain=False)
        m.flying_pending=True;m.poll();self.assertIsNotNone(m.flying)
        c.portal.poll_replies()
        self.assertEqual(c.portal.last_result['status'],'executed')
        self.assertEqual(m.pair['stage'],'return-pending')
        self.leave_check(origin)

    def test_hanyingying_queued_form_survives_late_warning_and_aoe_keeps_cadence(self):
        c=self.c
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location)
        mid=11562
        r=c.dungeon
        now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
        m=r.document_mechanics
        x,y,_,layer=r.boss['physical']
        self.sample(x+100,y,mid,layer=layer)
        # 从已清四波、已拾盾且进入挑战第二阶段的状态检查预警与导航队列。
        m.wave=m.wave_done=4
        m.started=now[0]
        m.unlocked.add('shield')
        m._resolved('entry_aoe',())
        r.boss['aggro']=True
        now[0]+=44.75
        self.sample(x+100,y,mid,layer=layer)
        g=c.portal._refresh()['mechanic']['geometry']
        self.assertEqual((g['kind'],g['aoe']),('hanyingying',.25))
        cid=self.mechanic_command('form:shield',drain=False)
        m.poll()
        self.assertEqual(m.aoe_warned,1)
        c.portal.poll_replies()
        self.assertEqual(c.portal.last_result['command_id'],cid)
        self.assertEqual(c.portal.last_result['status'],'executed')
        self.assertTrue(m._form('shield'))
        now[0]+=.25
        self.sample(x+100,y,mid,layer=layer)
        m.poll()
        self.assertEqual(m.aoe_index,2)
        self.assertEqual(c.portal._refresh()['mechanic']['geometry']['aoe'],45)
        self.leave_check(origin)

    def test_anuan_portal_last_second_throw_across_spin(self):
        c=self.c
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location)
        r=c.dungeon
        now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11561,11562):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=2
                r._spawn(r.rows[2],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics
                r.boss['aggro']=True
                x,y,_,layer=r.boss['physical']
                self.sample(x+100,y,mid,layer=layer)
                m.poll();m.poll()
                g=c.portal._refresh()['mechanic']['geometry']
                self.assertEqual(g['kind'],'anuan')
                m._transition('countdown')
                x,y,_,layer=g['goal']
                self.sample(round(x),round(y),mid,layer=layer)
                self.mechanic_command('herd:mouse')
                m.poll()
                now[0]=m.animals[0]['step']['end_at']
                x,y,_,layer=m.traps[0]['physical']
                self.sample(x,y,mid,layer=layer)
                m.poll()
                self.mechanic_command('pickup:mouse')
                x,y,_,layer=m.circles[0]['physical']
                self.sample(x,y,mid,layer=layer)
                self.mechanic_command('ready')
                now[0]+=4.2
                self.sample(x,y,mid,layer=layer)
                self.assertEqual(c.portal._refresh()['mechanic']['geometry']['throw'],'mouse')
                self.mechanic_command('throw:mouse',drain=False)
                m.next_spin=now[0];m.poll()
                self.assertEqual(m.mode,'spin')
                c.portal.poll_replies()
                self.assertTrue(m.dive_success)
                now[0]=m.dive_due
                self.sample(x,y,mid,layer=layer)
                m.poll()
                self.assertEqual(m.dive_done,1)
                self.leave_check(origin)

    def test_lanfengyue_portal_transfer_crosses_tick_and_uses_active_lamp(self):
        c=self.c
        self.loaded(c.travel.location['map_id'])
        origin=copy.deepcopy(c.travel.location)
        r=c.dungeon
        now=[r.clock()]
        r.clock=self.terrain.clock=c.active[0].entry_skills.clock=lambda:now[0]
        for mid in (11561,11562):
            with self.subTest(mid=mid):
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                r.index=1
                r._spawn(r.rows[1],dict(wire_z=500,physical_z=1000))
                m=r.document_mechanics
                r.boss['aggro']=True
                x,y,_,layer=r.boss['physical']
                self.sample(x+100,y,mid,layer=layer)
                m.poll();m.poll()
                view=c.portal._refresh()['mechanic']
                self.assertEqual(view['geometry']['kind'],'lanfengyue')
                lamp=view['geometry']['cue']
                x,y,_,layer=m.lamps[lamp]['physical']
                now[0]+=9.99
                self.sample(x,y,mid,layer=layer)
                m.poll()
                self.assertEqual(m.gu_stacks,5)
                self.mechanic_command(f'pass:{lamp}',drain=False)
                now[0]+=.02
                m.poll()
                self.assertEqual(m.gu_stacks,6)
                c.portal.poll_replies()
                self.assertEqual((m.gu_holder,m.gu_stacks),(lamp,1))
                now[0]+=3
                self.sample(x,y,mid,layer=layer)
                self.mechanic_command(f'take:{lamp}')
                self.mechanic_command(f'light:{lamp}')
                self.assertTrue(m.shadows['mirage']['visible'])
                self.assertIsNone(c.portal._refresh()['mechanic']['geometry']['cue'])
                self.leave_check(origin)

    def test_qinmo_real_portal_repairs_and_continuous_relay(self):
        c = self.c
        self.loaded(c.travel.location['map_id'])
        origin = copy.deepcopy(c.travel.location)
        self.enter_check(16004,c.instances.enter_offline(16004,uuid.uuid4().hex))
        r=c.dungeon
        now=[r.clock()]
        entry=c.active[0].entry_skills
        r.clock=self.terrain.clock=entry.clock=lambda:now[0]
        m=r.document_mechanics
        b=r.boss
        b['aggro']=True
        p=b['physical']
        self.sample(p[0]+200,p[1],16004)
        m.poll()
        now[0]+=.5
        for _ in range(5):r.poll_replies()
        self.assertEqual(m.mode,'listen')
        piano,note=m.repairs[0]
        x,y,_,layer=m.pianos[piano]['physical']
        self.sample(x,y,16004,layer=layer)
        self.assertEqual(c.portal._refresh()['mechanic']['geometry']['cue'],note)
        self.mechanic_command(f'repair:{piano}:{note}')
        self.assertEqual(m.mode,'wait_maze')
        m.phase=2;m.locks=1;m.mode='concert_ready'
        with patch.object(r.rng,'randrange',side_effect=[2,1,4,3,0,4,2,0,1,1]):
            self.mechanic_command(f'sit:{piano}')
        self.assertEqual(m.relay_after,4)
        self.assertEqual(m.mode,'concert')
        for index in range(9):
            self.sample(x,y,16004,layer=layer)
            r.poll_replies()
            view=c.portal._refresh()['mechanic']
            self.assertEqual(len(view['geometry']['notes']),index+1)
            self.assertEqual(view['geometry']['notes'][-1]['seat'],(piano+index)%4+1)
            if index in (4,5,6):
                self.assertEqual(entry.controlled(entry.actor),index<6)
                self.assertEqual(m.substituting,index<6)
            self.mechanic_command(f'note:{m.sequence[index]}')
            self.assertEqual(m.played,index+1)
            if m.played==m.relay_after:
                r.poll_replies()
                self.assertEqual(m.mode,'relay')
                self.assertAlmostEqual(r.document_control.stagger_until,r.clock()+1.2)
                self.mechanic_command(f'relay:{(piano+m.played)%4}')
                self.assertTrue(m.substituting)
            now[0]+=.5
        r.poll_replies()
        self.assertEqual(m.mode,'complete')
        self.assertEqual(r.context['qinmo']['locks'],0)
        self.leave_check(origin)

    def test_kuilei_table_command_in_actual_portal(self):
        self.loaded(self.c.travel.location['map_id'])
        origin = copy.deepcopy(self.c.travel.location)
        self.c.instances.catalog.wall_clock=lambda:1796961599
        def arena():
            return next(m for m in self.c.portal._refresh()['maps'] if m['map_id']==10127)
        self.assertEqual(arena()['minimum_level'],80)
        self.assertFalse(arena()['requestable'])
        with self.assertRaisesRegex(ValueError,'weekly_arena_closed'):
            self.c.instances.enter_offline(10127,uuid.uuid4().hex)
        self.assertIsNone(self.c.instances.context)
        self.c.instances.catalog.wall_clock=lambda:1796961600
        self.assertTrue(arena()['requestable'])
        self.enter_check(10127,self.c.instances.enter_offline(10127,uuid.uuid4().hex))
        r = self.c.dungeon
        b = r.boss
        draft = copy.deepcopy(r.store.state)
        hp = draft.travel['instance']['hp'][str(b['actor'])]
        hp[0] = 2250000
        r._commit(draft)
        b['hp'] = tuple(hp)
        table = r.document_mechanics.meal()[0]
        self.sample(table['x'],table['y'],10127)
        view = self.c.portal._refresh()['mechanic']
        self.assertEqual(view['geometry']['kind'],'kuilei')
        enabled, = [o for o in view['operations'] if o['enabled']]
        self.assertEqual(enabled['label'],'投喂'+table['label'])
        self.mechanic_command(enabled['id'])
        self.assertEqual(r.context['hp'][str(b['actor'])],[2200000,2500000])
        self.leave_check(origin)

    def test_liqinglian_navigation_reports_committed_pickup_and_drink(self):
        from native_dungeon_liqinglian import rules
        from npc_protocol import build_npc_leave

        c, runtime = self.c, self.c.dungeon
        for mid in (11628, 11629):
            with self.subTest(map_id=mid):
                origin = copy.deepcopy(c.travel.location)
                try:
                    mechanic, now = self.open_liqinglian(mid)
                    jar = self.liqinglian_jar(mechanic)
                    for kind, point in (('pickup', jar['position']), ('drink', mechanic.boss['physical'])):
                        if kind == 'drink':
                            draft = copy.deepcopy(runtime.store.state)
                            draft.travel['instance']['liqinglian'].update(phase='drink', drink_round=1,
                                drink_until_ms=now[0]+rules()['drink_window_ms'])
                            runtime._commit(draft)
                        self.sample(point[0], point[1], mid, layer=point[3])
                        command_id = self.mechanic_command('liqinglian_'+kind)
                        c.poll_replies()
                        start = dict(c.portal.last_result)
                        self.assertEqual(start['command_id'], command_id)
                        self.assertIn('开始', start['message'])
                        now[0] = mechanic.saved['interaction']['due_ms']
                        self.sample(point[0], point[1], mid, layer=point[3])
                        before = runtime.store.state
                        with patch.object(runtime.store, '_commit', side_effect=OSError('LiQingLian interaction Store')):
                            with self.assertRaisesRegex(OSError, 'LiQingLian interaction Store'):
                                c.poll_replies()
                        self.assertIs(runtime.store.state, before)
                        self.assertEqual(c.portal.last_result, start)

                        packets = c.poll_replies()
                        result = c.portal._refresh()['last_result']
                        self.assertEqual((result['command_id'], result['status']), (command_id, 'executed'))
                        self.assertIn('完成', result['message'])
                        self.assertIsNone(mechanic.saved['interaction'])
                        if kind == 'pickup':
                            self.assertEqual(mechanic.saved['held_wine'], 1)
                            self.assertEqual(packets.count(build_npc_leave(jar['actor'])), 1)
                        else:
                            self.assertEqual(mechanic.saved['held_wine'], 0)
                            self.assertEqual(mechanic.saved['drank_round'], 1)
                            self.assertEqual(mechanic.saved['player_drunkenness'], rules()['drink_player_gain'])
                        after = runtime.store.state
                        c.poll_replies()
                        self.assertIs(runtime.store.state, after)
                        self.assertEqual(c.portal.last_result, result)
                finally:
                    self.leave_check(origin)

    def test_liqinglian_expires_drink_without_position_after_store_retry(self):
        c, runtime = self.c, self.c.dungeon
        for mid, started in ((11628, False), (11628, True), (11629, False), (11629, True)):
            with self.subTest(map_id=mid, reading_started=started):
                origin = copy.deepcopy(c.travel.location)
                try:
                    mechanic, now = self.open_liqinglian(mid)
                    end = now[0]+1300
                    draft = copy.deepcopy(runtime.store.state)
                    draft.travel['instance']['liqinglian'].update(phase='drink', drink_round=1, held_wine=1,
                        drink_until_ms=end)
                    runtime._commit(draft)
                    x, y, _, layer = mechanic.boss['physical']
                    self.sample(x, y, mid, layer=layer)
                    now[0] += 600
                    command_id = self.mechanic_command('liqinglian_drink')
                    if started:
                        c.poll_replies()
                        self.assertGreater(mechanic.saved['interaction']['due_ms'], end)
                    else:
                        self.assertIsNone(mechanic.saved['interaction'])
                    start = dict(c.portal.last_result)
                    now[0] = end
                    self.assertIsNone(runtime._sample())
                    before = runtime.store.state
                    with patch.object(runtime.store, '_commit', side_effect=OSError('LiQingLian window Store')):
                        with self.assertRaisesRegex(OSError, 'LiQingLian window Store'):
                            c.poll_replies()
                    self.assertIs(runtime.store.state, before)
                    self.assertEqual(c.portal.last_result, start)

                    c.poll_replies()
                    self.assertEqual(mechanic.saved['phase'], 'fight')
                    self.assertIsNone(mechanic.saved['interaction'])
                    self.assertEqual((mechanic.saved['held_wine'], mechanic.saved['drank_round']), (1, 0))
                    result = c.portal._refresh()['last_result']
                    self.assertEqual((result['command_id'], result['status']), (command_id, 'rejected'))
                    self.assertIn('取消', result['message'])
                    after = runtime.store.state
                    c.poll_replies()
                    self.assertIs(runtime.store.state, after)
                    self.assertEqual(c.portal.last_result, result)
                finally:
                    self.leave_check(origin)

    def test_liqinglian_delivers_committed_jar_retirement_before_next_store(self):
        from native_dungeon_liqinglian import rules
        from npc_protocol import build_npc_leave

        c, runtime = self.c, self.c.dungeon
        for mid, started in ((11628, False), (11628, True), (11629, False), (11629, True)):
            with self.subTest(map_id=mid, pickup_started=started):
                origin = copy.deepcopy(c.travel.location)
                try:
                    mechanic, now = self.open_liqinglian(mid)
                    jar = self.liqinglian_jar(mechanic)
                    jx, jy, _, jar_layer = jar['position']
                    now[0] = jar['expires_ms']-1150
                    self.sample(jx, jy, mid, layer=jar_layer)
                    c.poll_replies()
                    now[0] = jar['expires_ms']-400
                    command_id = self.mechanic_command('liqinglian_pickup')
                    if started:
                        c.poll_replies()
                        self.assertGreater(mechanic.saved['interaction']['due_ms'], jar['expires_ms'])
                    now[0] = jar['expires_ms']
                    self.assertIsNone(runtime._sample())
                    before = runtime.store.state
                    start = dict(c.portal.last_result)
                    if started:
                        with patch.object(runtime.store, '_commit', side_effect=OSError('LiQingLian pickup expiry Store')):
                            with self.assertRaisesRegex(OSError, 'LiQingLian pickup expiry Store'):
                                c.poll_replies()
                        self.assertIs(runtime.store.state, before)
                        self.assertEqual(c.portal.last_result, start)
                    c.poll_replies()
                    self.assertIsNone(mechanic.saved['interaction'])
                    self.assertEqual((c.portal.last_result['command_id'], c.portal.last_result['status']),
                        (command_id, 'rejected'))
                    self.assertEqual(mechanic.saved['held_wine'], 0)
                    self.assertFalse(mechanic.saved['nodes'][jar['key']]['claimed'])
                    self.assertFalse(mechanic.history)

                    x, y, _, layer = mechanic.boss['physical']
                    x += -3000 if jar['position'][0] >= x else 3000
                    self.sample(x, y, mid, layer=layer)
                    for _ in range(3):
                        c.poll_replies()
                        if mechanic.saved['nodes'][jar['key']]['claimed']:
                            break
                    self.assertTrue(mechanic.saved['nodes'][jar['key']]['claimed'])
                    self.assertTrue(mechanic.nodes[jar['actor']]['visible'])
                    now[0] = mechanic.saved['started_ms']+(mechanic.saved['decay_ticks']+1)*rules()['decay_period_ms']
                    self.sample(x, y, mid, layer=layer)
                    before = runtime.store.state
                    leave = build_npc_leave(jar['actor'])
                    with patch.object(runtime.store, '_commit', side_effect=OSError('LiQingLian next decay Store')):
                        self.assertEqual(c.poll_replies().count(leave), 1)
                        with self.assertRaisesRegex(OSError, 'LiQingLian next decay Store'):
                            c.poll_replies()
                    self.assertIs(runtime.store.state, before)
                    self.assertNotIn(leave, c.poll_replies())
                    self.assertNotIn(jar['actor'], runtime.dungeon_units)
                finally:
                    self.leave_check(origin)

    def test_zhuque_third_boss_closes_p1_ground_and_cast_after_store(self):
        from native_dungeon_runtime import actor_id
        from native_dungeon_zhuque import ZhuQue, rules
        from skill_protocol import build_cast_visual_probe

        c, runtime = self.c, self.c.dungeon
        for mid, event in ((mid, event) for mid in (11628, 11629) for event in ('ground', 'burn', 'mirror')):
            with self.subTest(map_id=mid, event=event):
                previous = copy.deepcopy(c.travel.location)
                try:
                    c.instances.enter_offline(mid, uuid.uuid4().hex)
                    draft = copy.deepcopy(runtime.store.state)
                    instance = draft.travel['instance']
                    instance['dead'] = [actor_id(instance['id'], index) for index in (1, 2)]
                    runtime._commit(draft)
                    self.loaded(mid)
                    self.assertEqual(runtime.index, 2)
                    spawn = runtime.rows[2]['position']
                    self.sample(spawn['x'] + 100, spawn['y'], mid, layer=spawn['layer'])
                    runtime.poll_replies()
                    runtime.poll_replies()
                    mechanic = runtime.document_mechanics
                    self.assertIsInstance(mechanic, ZhuQue)
                    self.assertEqual(mechanic.boss['hp'], (runtime.rows[2]['max_hp'],)*2)
                    self.assertEqual(c.portal._refresh()['mechanic']['kind'], 'tianyuan_zhuque')
                    self.assertIsNone(mechanic.saved['started_ms'])

                    now = [mechanic.at_ms()]
                    runtime.clock = self.terrain.clock = lambda: now[0] / 1000
                    self.sample(spawn['x'] + 100, spawn['y'], mid, layer=spawn['layer'])
                    point = runtime._sample()[0]
                    actor = mechanic.boss['actor']
                    maximum = mechanic.boss['hp'][1]
                    draft = copy.deepcopy(runtime.store.state)
                    draft.travel['instance']['hp'][str(actor)][0] = maximum - 1
                    draft.travel['instance']['zhuque']['fengyi'] = rules()['fengyi_max'] if event == 'burn' else 0
                    if event == 'mirror':
                        draft.travel['instance']['zhuque']['mirror_next_ms'] = now[0]
                    runtime._commit(draft)

                    if event == 'ground':
                        mechanic.begin_jump(point)
                        held = []
                        with patch.object(self.terrain, 'sender', new=held.append):
                            mechanic.poll_ground()
                        query = held[0]['payload']
                        self.assertEqual(query['request_id'], mechanic.ground_query)
                    else:
                        packets = runtime.poll_replies()
                        cast_key = 'mirror' if event == 'mirror' else 'cast'
                        cast = mechanic.saved[cast_key]
                        angle = cast['direction']
                        flow = runtime.flow
                        skill = rules()['mirror_skill' if event == 'mirror' else 'burn_skill']
                        self.assertIn(build_cast_visual_probe(skill, actor, flow, routine=0x21,
                            caster_direction=angle), packets)
                        cancel = build_cast_visual_probe(skill, actor, flow, routine=0x200,
                            caster_direction=angle)

                    now[0] += 1100
                    self.assertIsNone(runtime._sample())
                    before = runtime.store.state
                    draft = copy.deepcopy(before)
                    draft.travel['instance']['hp'][str(actor)][0] = maximum//2
                    with patch.object(runtime.store, '_commit', side_effect=OSError('Zhuque phase Store')):
                        with self.assertRaisesRegex(OSError, 'Zhuque phase Store'):
                            runtime._commit(draft)
                    self.assertIs(runtime.store.state, before)
                    self.assertEqual(mechanic.saved['phase'], 'p1')
                    if event == 'ground':
                        self.assertIn(query['request_id'], self.terrain.waiting)
                    else:
                        self.assertIs(mechanic.saved[cast_key], cast)

                    runtime._commit(draft)
                    self.assertEqual(mechanic.saved['phase'], 'p2_ready')
                    self.assertIsNone(mechanic.saved['jump'])
                    self.assertIsNone(mechanic.saved['cast'])
                    self.assertIsNone(mechanic.saved['mirror'])
                    if event == 'ground':
                        self.assertIsNone(mechanic.ground_query)
                        answer = dict(query, kind='npc_height_result', points=[dict(p, ok=True,
                            wire_z=500, physical_z=1000, z_factor=2) for p in query['points']])
                        self.assertFalse(self.terrain.receive(answer))
                    else:
                        packets = runtime.poll_replies()
                        self.assertEqual(packets.count(cancel), 1)
                        self.assertNotIn(cancel, runtime.poll_replies())

                    if event == 'mirror':
                        from native_dungeon_units import target
                        self.sample(spawn['x'] + 100, spawn['y'], mid, layer=spawn['layer'])
                        runtime.poll_replies()
                        with patch.object(runtime.store, '_commit', side_effect=OSError('phantom spawn Store')):
                            with self.assertRaisesRegex(OSError, 'phantom spawn Store'):
                                runtime.poll_replies()
                        self.assertIsNone(mechanic.phantom)
                        self.assertEqual(mechanic.saved['phase'], 'p2_ready')
                        spec = mechanic.pending['draft'].travel['instance']['zhuque']['phantom']
                        phantom = spec['actor']
                        now[0] += 2000
                        self.sample(spawn['x'] + 100, spawn['y'], mid, layer=spawn['layer'])
                        runtime.poll_replies()
                        self.assertIs(target(runtime, phantom), mechanic.phantom)
                        self.assertEqual(mechanic.saved['phantom']['start_ms'], now[0])
                        self.assertTrue(mechanic.bound())

                        now[0] = mechanic.saved['phantom']['end_ms']
                        self.assertIsNone(runtime._sample())
                        before_hp = runtime.store.state.powers[0]
                        from npc_protocol import build_npc_leave
                        leave = build_npc_leave(phantom)
                        self.assertEqual(runtime.poll_replies().count(leave), 1)
                        self.assertEqual(mechanic.saved['phase'], 'p2_expired')
                        self.assertEqual(runtime.store.state.powers[0], before_hp)
                        self.assertIsNone(target(runtime, phantom))
                        self.assertNotIn(leave, runtime.poll_replies())
                finally:
                    self.leave_check(previous)

    def test_wudu_first_attack_rebinds_motion_after_entering_dungeon(self):
        from native_career_motion_bridge import _get as motion_bridge
        from native_career_wudu_tracking import ATTR, _token
        from native_entry_world import snapshot
        from native_world_mob_runtime import WorldMobRuntime
        from native_wudu_dungeon import WuduDungeonTracking
        from test_dungeon_runtime import request as cast_request
        c=self.c
        entry=c.active[0].entry_skills
        world=c.world_mobs=WorldMobRuntime(c,self.terrain,entry.emit)
        origin=copy.deepcopy(c.travel.location)
        self.loaded(origin['map_id'])
        self.sample(origin['x'],origin['y'],origin['map_id'])
        context=snapshot(world,dict(spell=0,flow=0,observe_only=True))
        entry.scope=context['scope']
        entry.state=entry.fresh_state(entry.scope)
        # A prior landed Wudu skill creates this scene-owned tracking ledger.
        tracker=WuduDungeonTracking(world)
        tracker.scene=_token(context)
        setattr(world,ATTR,tracker)
        old_bridge=motion_bridge(world,entry)
        self.enter_check(10940,c.instances.enter_offline(10940,uuid.uuid4().hex))
        self.assertIsNone(entry._career_motion_bridge)
        boss=c.dungeon.boss
        x,y,*_=boss['physical']
        self.sample(x+100,y,10940)
        raw=cast_request(17100001,91,boss['actor'],actor=self.role['actor_id'])
        c.handle_request(0x172,raw)
        self.assertTrue(entry.last_result['accepted'],entry.last_result)
        packets=c.poll_replies()
        self.assertTrue(any(f.op(p)==0x15f and int.from_bytes(p[12:16],'big')==17100101 for p in packets))
        self.assertIs(entry._career_motion_bridge.owner,c.dungeon)
        self.assertIsNot(entry._career_motion_bridge,old_bridge)
    def prepare_npc(self,world,template):
        c=self.c;c.npcs.scene_ready(world)
        p=next(p for p in c.npcs.points.values() if p['template_id']==template)
        c.travel.location.update(map_id=world,x=p['x'],y=p['y'],z=500,layer=0)
        self.terrain.activate(c.npcs.scene,self.role['actor_id'],world);self.sample(p['x'],p['y'],world)
        c.npcs.visible={p['actor']};c.npcs.position=(p['x'],p['y'],500,0)
        c.npcs.height_details={str(p['instance_id']):dict(physical_z=1000,z_factor=2)}
        return p
    def test_original151a_single_team_challenge_and507f_raids(self):
        for mid,function in ((10940,1010554305),(10906,1010554308),(10924,1010554311)):
            with self.subTest(native='151a',map_id=mid):
                p=self.prepare_npc(10011,10105543);origin=copy.deepcopy(self.c.travel.location)
                raw=self.req(0x151a,struct.pack('>QiI',p['actor'],function,0))
                packets=self.c.handle_request(0x151a,raw)
                self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
                self.enter_check(mid,packets);self.leave_check(origin)
        self.c.handle_request(0x23bd,self.req(0x23bd,b'\1'))
        self.c.handle_request(0x235f,self.req(0x235f,struct.pack('>i',2)))
        for mid in (10352,10353):
            with self.subTest(native='507f',map_id=mid):
                self.prepare_npc(10004,20110039);origin=copy.deepcopy(self.c.travel.location)
                packets=self.c.handle_request(0x507f,self.req(0x507f,struct.pack('>iiBQ',mid,0,0,0)))
                self.assertEqual(struct.unpack_from('>iii',packets[0],12),(mid,0,0))
                self.enter_check(mid,packets);self.leave_check(origin)
    def test24_entrances_and_existing_services_retained(self):
        c=self.c;found=set()
        for mid in c.npcs.catalog:
            c.npcs._select_resource(mid)
            found.update((mid,p['instance_id'],p['template_id']) for p in c.npcs.points.values() if p['template_id'] in ENTRY_TEMPLATES)
        self.assertEqual(len(found),24)
        for mid,ref in ((10001,'static/npc/jiuhua_world_npcs.json'),
                        (10011,'static/dungeons/jiangnan_entry_world_npcs.json'),
                        (10004,'static/dungeons/yanyun_entry_world_npcs.json')):
            before=json.loads((CORE/ref).read_text(encoding='utf8'))
            rows={p['instance_id']:p for p in c.npcs.catalog[mid][0]['npcs']}
            for p in before['npcs']:
                self.assertEqual(rows[p['instance_id']]['template_id'],p['template_id'])
                original = p['position']
                actual = rows[p['instance_id']]['position']
                self.assertEqual((actual['x'], actual['y']), (original['x'], original['y']))
                if original['z'] is not None:
                    self.assertEqual(actual['z'], original['z'])
        self.assertIsNotNone(c.market);self.assertIsNotNone(c.npc_shops)
        self.assertIsNotNone(c.gifts);self.assertIsNotNone(c.shenbing);self.assertIsNotNone(c.cultivation)

if __name__=='__main__':unittest.main()
