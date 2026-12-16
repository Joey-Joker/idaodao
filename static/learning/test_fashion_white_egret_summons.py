"""真实动作书到原入口/菜单/位面加载事务，全部使用临时角色存档。"""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static/combat'),str(CORE/'static')]
import test_fashion_panda_summons as panda
import test_skill_books as books
from career_session import create_career_handlers
from achievement_entities import ExplorationEntities
from native_achievements import Achievements
from native_entry_skills import EntrySkills
from native_ranking_snapshots import snapshots_for
from native_social import NativeSocial
from npc_terrain import TerrainBridge
from native_travel import Travel
from fashion_white_egret_resources import ROOT,NPC,BUFF,FUNCTION,PLANE,MAP,CD_MS,LEASE_MS,material
import fashion_fangcun_resources as fangcun
import fashion_white_egret_resources as egret
from npc_protocol import build_npc_talk_response,build_npc_function_response,build_npc_leave
from native_buff_protocol import build_buff_add,build_buff_remove
from cooldown_protocol import decode_cooldown,CooldownRow


def request(mid=0x172,*,flow=1,npc=0,function=FUNCTION,params=(),actor=books.ACTOR,spell=ROOT):
    if mid==0x172:body=struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,0,0)
    elif mid==0x151a:body=struct.pack('>QiI',npc,function,len(params))+struct.pack('>'+str(len(params))+'i',*params)
    elif mid in(0xcdc,0xcf0):body=struct.pack('>Q',npc)
    elif mid==0x4e2f:body=bytes(4)
    return struct.pack('>IIIIQI',28+len(body),mid,0,flow,actor,mid)+body


class WhiteEgretTests(unittest.TestCase):
    case=panda.PandaSummonTests.case
    error=panda.PandaSummonTests.error
    sample=panda.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        panda.PandaSummonTests.setUpClass()
        cls.catalog=panda.PandaSummonTests.catalog;cls.profiles=panda.PandaSummonTests.profiles

    def start(self,gender=1,book=2460110):
        self.now=100.;self.sent=[];self.events=[]
        learned=self.case(book,count=1,gender=gender)
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use())),0)
        self.terrain=TerrainBridge(clock=lambda:self.now);self.terrain.bind(self.sent.append)
        self.c=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**k:self.events.append((a,k)),terrain=self.terrain)[0]
        self.c.role=learned.handler.role;self.c.profile=learned.current[0];self.c.scene_ready=True
        self.c.npcs=SimpleNamespace(map_id=10001,scene=panda.SCENE,clock=lambda:self.now)
        self.e=EntrySkills(books.ACTOR,self.c.profile,clock=lambda:self.now)
        self.c.active=[SimpleNamespace(entry_skills=self.e),object(),learned.mall]
        self.c.social=NativeSocial(learned.mall,self.c.role,lambda *args,**kwargs:None)
        self.c.ranking=snapshots_for(learned.mall.store.path.parent)
        self.c.achievements=Achievements(self.c,lambda *args,**kwargs:None)
        self.c.achievements.entities=ExplorationEntities(self.c,lambda *args,**kwargs:None)
        self.s=self.c.white_egret_summons;self.s.clock=lambda:self.now
        self.c.fashion_summons.clock=lambda:self.now
        self.store=learned.mall.store;self.terrain.activate(panda.SCENE,books.ACTOR,10001);self.sample()
        self.calls=[]
        def begin(location,prepare,instance_id=0):
            self.calls.append((copy.deepcopy(location),prepare,instance_id))
            if prepare:return [b'scene']
            self.c.scene_cleanup.extend(self.s.clear());self.c.scene_ready=False
            return []
        origin=dict(map_id=10001,x=9000,y=19000,z=0,layer=0,direction=0.)
        self.c.travel=Travel(learned.mall,self.c.role,self.c.session_nonce,lambda *a,**k:self.events.append((a,k)),
            begin,origin,terrain=self.terrain,clock=lambda:self.now)
        self.c.travel.scene=panda.SCENE
        return learned

    def spawn(self,flow=1):
        out=self.c.handle_request(0x172,request(flow=flow));self.assertIsNotNone(self.s.group,self.events)
        return out

    def talk(self):
        actor=self.s.group['actors'][0]
        out=self.c.handle_request(0xcdc,request(0xcdc,npc=actor))
        self.assertIn(build_npc_talk_response(actor),out)
        return actor

    def test_three_sexes_original_default_born_lord_and_cd_with_no_hidden_grants(self):
        for gender in range(3):
            with self.subTest(gender=gender):
                self.start(gender);before=copy.deepcopy(self.store.state);profile=copy.deepcopy(self.c.profile)
                with patch.object(self.store,'_commit',wraps=self.store._commit)as writer:out=self.spawn()
                self.assertEqual(writer.call_count,1);self.assertEqual(self.store.state,before);self.assertEqual(self.c.profile,profile)
                spawn=next(p for p in out if p[4:8]==b'\0\0\x05\x8d');b=spawn[12:];delta=struct.unpack_from('>I',b,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',b,0x41+delta)[0],NPC)
                self.assertEqual(struct.unpack_from('>Q',b,0xd5+delta+8)[0],books.ACTOR)
                self.assertEqual(struct.unpack_from('>iiiB',b,0x19),(10000,20000,1500,0))
                actor=self.s.group['actors'][0];self.assertIn(build_buff_add(actor,BUFF,actor,1,0,run_forever=True),out)
                visual=next(p for p in out if p[4:8]==b'\0\0\x01\x5f');self.assertEqual(struct.unpack_from('>H',visual,35)[0],0x101)
                self.assertEqual(decode_cooldown(next(p for p in out if p[4:8]==b'\0\0\x42\x69'))[1],[CooldownRow(1,ROOT,CD_MS,CD_MS)])
                self.assertEqual(self.c.handle_request(0x172,request()),[]);self.assertEqual(self.s.poll(),[])

    def test_actual_menu_enters_original_plane_with_current_return_point_and_load_confirmation(self):
        self.start();self.spawn();actor=self.talk();packet=request(0x151a,npc=actor)
        out=self.c.handle_request(0x151a,packet);pending=self.store.state.travel['pending'];ctx=self.store.state.travel['instance']
        self.assertEqual((ctx['plane_id'],ctx['map_id'],ctx['phase']),(PLANE,MAP,'loading'))
        self.assertEqual((ctx['origin']['x'],ctx['origin']['y'],ctx['origin']['z']),(10000,20000,1500))
        self.assertEqual(self.calls[0][0],material()['arrival']);self.assertTrue(self.calls[0][1]);self.assertFalse(self.calls[1][1])
        self.assertIn(build_npc_function_response(actor,FUNCTION,error=0),out);self.assertIn(b'scene',out)
        self.assertEqual(out[:2],[build_buff_remove(actor,BUFF,1),build_npc_leave(actor)])
        self.assertIsNotNone(pending);self.assertIsNone(self.s.group);self.assertIsNone(self.s.talking)
        self.assertEqual(self.c.handle_request(0x151a,packet),[])
        self.assertFalse(self.c.travel.loaded(10001,'stale'));self.assertIsNotNone(self.store.state.travel['pending'])
        self.assertTrue(self.c.travel.loaded(MAP,'realm'));self.assertIsNone(self.store.state.travel['pending'])
        self.assertEqual(self.store.state.travel['instance']['phase'],'active')
        out=self.c.handle_request(0x4e2f,request(0x4e2f,flow=3));self.assertIn(b'scene',out)
        self.assertIsNone(self.store.state.travel['instance']);self.assertIsNotNone(self.store.state.travel['pending'])
        self.c.travel.loaded(10001,'returned');self.assertEqual(self.c.travel.location['x'],10000)

    def test_root_failure_never_publishes_or_cancels_old_state_and_entry_failure_keeps_portal(self):
        self.start();before=copy.deepcopy(self.e.state);cancel=self.e.cancellation_serial;disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('disk')):out=self.c.handle_request(0x172,request())
        self.assertIsNone(self.s.group);self.assertEqual(self.s.cooldowns,{});self.assertEqual(self.e.state,before)
        self.assertEqual(self.e.cancellation_serial,cancel);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(any(p[4:8]in(b'\0\0\x05\x8d',b'\0\0\x01\x5f')for p in out))
        self.spawn(2);actor=self.talk();group=copy.copy(self.s.group);disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('disk')):out=self.c.handle_request(0x151a,request(0x151a,npc=actor))
        self.assertEqual(out,[build_npc_function_response(actor,FUNCTION,error=-1)]);self.assertEqual(self.s.group,group)
        self.assertTrue(all(p for _,p,_ in self.calls));self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertIsNone(self.store.state.travel['instance'])

    def test_original_map_battle_known_learning_and_death_gates(self):
        for mode in('map','battle','unknown','unlearned','death'):
            with self.subTest(mode=mode):
                self.start()
                if mode=='map':self.c.npcs.map_id=10352;self.terrain.activate(panda.SCENE,books.ACTOR,10352);self.sample(map_id=10352)
                elif mode=='battle':self.sample(battle=2)
                elif mode=='unknown':self.sample(known=False)
                elif mode=='unlearned':self.c.profile['_literal_book_skills']=[]
                else:self.store.state.powers[0]=(0,280)
                out=self.c.handle_request(0x172,request());self.assertIsNone(self.s.group);self.assertFalse(self.s.cooldowns)
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))

    def test_exact_owner_current_portal_menu_params_and_physical_distance(self):
        for mode in('foreign','function','params','distance','entry','sender','expired'):
            with self.subTest(mode=mode):
                self.start();self.spawn();actor=self.s.group['actors'][0]
                self.talk()
                kw={}
                if mode=='foreign':actor+=1
                elif mode=='function':kw['function']=FUNCTION+1
                elif mode=='params':kw['params']=(1,)
                elif mode=='distance':self.sample(x=10300)
                elif mode=='entry':self.c.active[0].entry_skills=object()
                elif mode=='sender':self.terrain.bind([].append)
                elif mode=='expired':self.now+=LEASE_MS/1000
                out=self.c.handle_request(0x151a,request(0x151a,npc=actor,**kw))
                self.assertEqual(out,[build_npc_function_response(actor,kw.get('function',FUNCTION),error=-1)])
                self.assertIsNone(self.store.state.travel['instance']);self.assertEqual(self.calls,[])

    def test_same_actor_profile_refresh_keeps_existing_owned_portal_usable(self):
        self.start();self.spawn();self.c.profile=dict(self.c.profile);self.e.update_profile(self.c.profile)
        self.assertEqual(self.s.poll(),[]);actor=self.talk()
        out=self.c.handle_request(0x151a,request(0x151a,npc=actor))
        self.assertIn(build_npc_function_response(actor,FUNCTION,error=0),out)

    def test_original_function_executor_needs_no_extra_server_conversation_flag(self):
        self.start();self.spawn();actor=self.s.group['actors'][0]
        out=self.c.handle_request(0x151a,request(0x151a,npc=actor))
        self.assertIn(build_npc_function_response(actor,FUNCTION,error=0),out)

    def test_expiry_scene_death_cleanup_and_timeout_disconnect_recovery(self):
        self.start();self.spawn();actor=self.talk();self.now+=LEASE_MS/1000
        self.assertEqual(self.s.poll(),[build_buff_remove(actor,BUFF,1),build_npc_leave(actor)])
        self.assertIsNone(self.s.talking)
        self.sample();self.spawn(2);actor=self.talk();self.c.handle_request(0x151a,request(0x151a,npc=actor))
        self.now+=61;self.c.travel.poll_replies();self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending']);self.assertEqual(self.c.travel.location['map_id'],10001)
        self.c.scene_ready=True;self.sample();self.now+=301;self.sample();self.spawn(3);actor=self.talk()
        self.c.handle_request(0x151a,request(0x151a,npc=actor));self.c.travel.loaded(MAP,'realm')
        recovered=Travel(self.c.active[2],self.c.role,'new-session',lambda *a,**k:None,lambda *a,**k:[],self.c.travel.location)
        self.assertEqual(recovered.location['map_id'],10001);self.assertIsNone(self.store.state.travel['instance'])

    def test_full_coordinator_real_book_scene_packets_load_and_return(self):
        self.check_full_route(2460110,egret,(14768,17604))

    def test_fangcun_real_book_scene_packets_load_and_return(self):
        self.check_full_route(2490830,fangcun,(5284,20204))

    def check_full_route(self,book,route,arrival):
        import test_career_session_integration as fixtures
        from native_items import NormalItem
        from build_scene_probe import decode_scene
        fixture=fixtures.CareerSessionTests();fixture.setUp()
        try:
            terrain=TerrainBridge();terrain.bind([].append)
            c=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**k:None,terrain=terrain)[0]
            fixture.login(c);role=c.roles.roles[0];fixture.select(c,role);owner=role['actor_id']
            def loaded(map_id,flow):
                return c.handle_request(0xd47,struct.pack('>IIIIQIIII',40,0xd47,0,flow,owner,0xd47,map_id,0,0))
            first=c.travel.location['map_id'];loaded(first,90);mall=c.active[2]
            state=copy.deepcopy(mall.store.state);used={i.position for i in state.items}
            pos=next(p for p in range(state.bag_slots)if p not in used)
            state.items.append(NormalItem(book,state.next_guid,1,pos,flags=1));state.next_guid+=1
            mall.store._commit(state);mall._restore()
            out=c.handle_request(0x3e80,books.use(position=pos,actor=owner));self.assertEqual(self.error(out),0)
            inventory=copy.deepcopy(mall.store.state.items);wallet=copy.deepcopy(mall.store.state.wallets)
            self.assertTrue(terrain.receive(dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(owner),map_id=first,
                position=[10000,20000,1500,0],physical_position=[10000,20000,3000],z_factor=2,
                native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='test',nodes=0,bytes=10),
                    battle=dict(known=True,value=False,actor_state=0,reason='test',bytes=298)))))
            out=c.handle_request(0x172,request(actor=owner,spell=route.ROOT))
            actor=c.white_egret_summons.groups[route.ROOT]['actors'][0]
            spawn=next(p for p in out if fixtures.op(p)==0x58d)[12:]
            delta=struct.unpack_from('>I',spawn,0x36)[0]-7
            self.assertEqual(struct.unpack_from('>i',spawn,0x41+delta)[0],route.NPC)
            self.assertEqual(struct.unpack_from('>Q',spawn,0xd5+delta+8)[0],owner)
            self.assertIn(build_buff_add(actor,route.BUFF,actor,1,0,run_forever=True),out)
            out=c.handle_request(0xcdc,request(0xcdc,npc=actor,actor=owner))
            self.assertIn(build_npc_talk_response(actor),out)
            packet=request(0x151a,npc=actor,actor=owner,function=route.FUNCTION)
            out=c.handle_request(0x151a,packet)
            self.assertIn(build_npc_function_response(actor,route.FUNCTION,error=0),out)
            self.assertEqual(out[:2],[build_buff_remove(actor,route.BUFF,1),build_npc_leave(actor)])
            scene=decode_scene(next(p for p in out if fixtures.op(p)==0x3fd))
            self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['actor']),(route.MAP,*arrival,owner))
            self.assertFalse(c.scene_ready);self.assertIsNotNone(mall.store.state.travel['pending'])
            self.assertEqual(mall.store.state.travel['instance']['plane_id'],route.PLANE)
            self.assertEqual(c.handle_request(0x151a,packet),[])
            loaded(route.MAP,91);self.assertTrue(c.scene_ready)
            self.assertEqual(mall.store.state.travel['instance']['phase'],'active')
            out=c.handle_request(0x4e2f,request(0x4e2f,actor=owner,flow=92))
            scene=decode_scene(next(p for p in out if fixtures.op(p)==0x3fd))
            self.assertEqual((scene['map_id'],scene['x'],scene['y']),(first,10000,20000))
            loaded(first,93);self.assertIsNone(mall.store.state.travel['instance']);self.assertIsNone(mall.store.state.travel['pending'])
            self.assertEqual(mall.store.state.items,inventory);self.assertEqual(mall.store.state.wallets,wallet)
        finally:fixture.tearDown()

    def test_portals_keep_independent_owner_menu_cooldown_and_expiry(self):
        from native_items import NormalItem
        from native_skill_cooldowns import binding
        learned=self.start()
        state=copy.deepcopy(self.store.state)
        state.items.append(NormalItem(2490830,state.next_guid,1,0,flags=1));state.next_guid+=1
        self.store._commit(state);learned.mall._restore()
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use(flow=2))),0)
        self.c.profile=learned.current[0];self.e.update_profile(self.c.profile)
        self.spawn(flow=3);egret_actor=self.s.group['actors'][0]
        egret_gcd_ms=int(binding(ROOT)['groups'][0]['duration_ms'])
        self.now+=egret_gcd_ms/1000;self.sample()
        cast=request(flow=3,spell=fangcun.ROOT)
        with patch.object(self.store,'_commit',side_effect=OSError('disk')):
            out=self.c.handle_request(0x172,cast)
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in out))
        self.assertEqual(set(self.s.groups),{ROOT})
        out=self.c.handle_request(0x172,cast)
        actor=self.s.groups[fangcun.ROOT]['actors'][0]
        self.assertNotEqual(actor,egret_actor)
        self.assertIn(build_buff_add(actor,fangcun.BUFF,actor,1,0,run_forever=True),out)
        self.assertEqual(self.c.handle_request(0x172,cast),[])
        rows=[row for packet in self.s.sync_cooldown() for row in decode_cooldown(packet)[1]]
        self.assertEqual(rows,[CooldownRow(1,ROOT,CD_MS-egret_gcd_ms,CD_MS),
                               CooldownRow(1,fangcun.ROOT,300000,fangcun.CD_MS)])
        for wrong_actor,function in ((actor,FUNCTION),(egret_actor,fangcun.FUNCTION)):
            packet=request(0x151a,npc=wrong_actor,function=function)
            self.assertEqual(self.c.handle_request(0x151a,packet),
                             [build_npc_function_response(wrong_actor,function,error=-1)])
        self.assertIsNone(self.store.state.travel['instance'])
        self.now+=(LEASE_MS-egret_gcd_ms)/1000
        self.assertEqual(self.s.poll(),[build_buff_remove(egret_actor,BUFF,1),build_npc_leave(egret_actor)])
        self.assertEqual(set(self.s.groups),{fangcun.ROOT})
        self.now+=egret_gcd_ms/1000
        self.assertEqual(self.s.poll(),[build_buff_remove(actor,fangcun.BUFF,1),build_npc_leave(actor)])
        self.assertEqual(self.s.poll(),[])

    def test_public_group_zero_rejects_without_committing_or_registering_own_cooldown(self):
        from native_skill_cooldowns import binding
        for book,route in((2460110,egret),(2490830,fangcun)):
            with self.subTest(spell=route.ROOT):
                self.start(book=book);group0=binding(route.ROOT)['groups'][0]
                duration=int(group0['duration_ms']);until=self.now+duration/1000
                generic=self.c.fashion_summons
                generic.cooldowns[(books.ACTOR,0)]=until
                generic.performance_gcd=(books.ACTOR,until,duration)
                before=copy.deepcopy(self.store.state);disk=self.store.path.read_bytes()
                with patch.object(self.store,'_commit',wraps=self.store._commit)as writer:
                    out=self.c.handle_request(0x172,request(spell=route.ROOT))
                self.assertEqual(writer.call_count,0);self.assertEqual(self.store.state,before)
                self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertNotIn(route.ROOT,self.s.groups)
                self.assertEqual(generic.cooldowns,{(books.ACTOR,0):until})
                self.assertEqual(generic.performance_gcd,(books.ACTOR,until,duration))
                self.assertFalse(self.s.cooldowns)
                self.assertIsNone(self.s.performance_gcd)
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))
                self.assertFalse(any(p[4:8]in(b'\0\0\x05\x8d',b'\0\0\x01\x5f')for p in out))

    def test_success_returns_bound_group_zero_and_registers_both_cooldowns_after_commit(self):
        from native_skill_cooldowns import binding
        for book,route in((2460110,egret),(2490830,fangcun)):
            with self.subTest(spell=route.ROOT):
                self.start(book=book);row=binding(route.ROOT);group0=row['groups'][0]
                duration=int(group0['duration_ms']);until=self.now+duration/1000
                generic=self.c.fashion_summons
                commit=self.store._commit
                def commit_without_early_gcd(state):
                    self.assertNotIn((books.ACTOR,0),generic.cooldowns)
                    self.assertIsNone(generic.performance_gcd)
                    self.assertNotIn((books.ACTOR,0),self.s.cooldowns)
                    commit(state)
                    self.assertNotIn((books.ACTOR,0),generic.cooldowns)
                    self.assertIsNone(generic.performance_gcd)
                    self.assertNotIn((books.ACTOR,0),self.s.cooldowns)
                with patch.object(self.store,'_commit',side_effect=commit_without_early_gcd)as writer:
                    out=self.c.handle_request(0x172,request(spell=route.ROOT))
                self.assertEqual(writer.call_count,1)
                self.assertIn(route.ROOT,self.s.groups)
                rows=[r for p in out if p[4:8]==b'\0\0\x42\x69'for r in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(0,group0['id'],duration,duration),rows)
                self.assertIn(CooldownRow(1,row['cd_id'],route.CD_MS,route.CD_MS),rows)
                self.assertEqual(generic.cooldowns[(books.ACTOR,0)],until)
                self.assertEqual(generic.performance_gcd,(books.ACTOR,until,duration))
                self.assertNotIn((books.ACTOR,0),self.s.cooldowns)
                self.assertEqual(self.s.cooldowns[(books.ACTOR,route.ROOT)],self.now+route.CD_MS/1000)
                self.assertIsNone(self.s.performance_gcd)
                generic_sync=[r for p in generic.sync_cooldown()for r in decode_cooldown(p)[1]]
                white_egret_sync=[r for p in self.s.sync_cooldown()for r in decode_cooldown(p)[1]]
                self.assertEqual([r for r in generic_sync if r.type==0],
                                 [CooldownRow(0,group0['id'],duration,duration)])
                self.assertFalse(any(r.type==0 for r in white_egret_sync))


if __name__=='__main__':unittest.main()
