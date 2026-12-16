"""原始天地交征选点报文、各章半径/期限、地形失败和真实HP写盘边界。"""
from pathlib import Path
import copy,socket,struct,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
from test_shenbing_ground import GroundCastTests,REQUEST,ACTOR,MAP,SCENE,opcodes
from native_shenbing_dabei import DabeifuCast,GROUP,rank,project,publish,defense_disabled,blocks_buff
from native_dungeon_damage import Combatant,CombatStats


class DabeiActiveTests(unittest.TestCase):
    def setUp(self):
        self.fixture=GroundCastTests();self.fixture.setUp()
        self.c=self.fixture.c;self.now=100.;self.events=[]
        self.cast=DabeifuCast(self.c,self.fixture.terrain,lambda event,**kw:self.events.append((event,kw)),clock=lambda:self.now)
        self.c.shenbing_dabei=self.cast;self.c.profile=dict(_shenbing_skills=[122501932])
        self.state=self.fixture.state;self.state.shenbing={'rows':{14:{'level':16}}};self.state.powers={0:(500,1000)}
        self.request=bytearray(REQUEST);self.request[32:36]=GROUP.to_bytes(4,'big');self.request=bytes(self.request)
        self.c.active[2]._restore=lambda:None;self.commits=[]
        def commit(state):self.commits.append(state);self.c.active[2].store.state=state;self.state=state
        self.c.active[2].store._commit=commit

    def ready(self):
        self.assertEqual(self.cast.handle(0x172,self.request),[]);self.fixture.reply();return self.cast.poll()

    def sample(self,position):
        self.fixture.terrain.receive(dict(kind='npc_player_sample',scene=SCENE,actor=str(ACTOR),map_id=MAP,
            position=list(position),physical_position=[position[0],position[1],position[2]*2],z_factor=2))

    def test_current_group_cast_builds_movement_and_real_original_eye(self):
        out=self.ready();self.assertEqual(opcodes(out),[0x15f,0x15f,0x58d,0x161,0x4269,0x161])
        self.assertEqual(self.cast.field['plan'],rank(16));self.assertEqual(self.cast.field['until'],130.)
        self.assertEqual(int.from_bytes(out[1][12:16],'big'),122501932)
        self.assertEqual(int.from_bytes(out[3][24:28],'big'),1299102)
        self.assertEqual(int.from_bytes(out[-1][24:28],'big'),1299105)
        self.assertEqual(self.cast.handle(0x172,self.request),[])
        different=self.request[:36]+b'\0\x05'+self.request[38:]
        self.assertEqual(opcodes(self.cast.handle(0x172,different)),[0x17d,0x1343])

    def test_all_chapter_boundaries_match_original_description(self):
        self.assertIsNone(rank(7))
        for level,reach,duration,defense,attack,heal in((8,2000,20,.1,0,0),(11,2000,20,.1,0,0),(12,3000,25,.2,800,0),(15,3000,25,.2,800,0),(16,4000,30,.3,1200,.03)):
            p=rank(level);self.assertEqual((p.reach,p.duration,p.defense,p.attack,p.healing),(reach,duration,defense,attack,heal))

    def test_ground_failure_and_scene_change_do_not_start_cooldown_or_field(self):
        self.cast.handle(0x172,self.request);self.fixture.reply(ok=False)
        self.assertEqual(opcodes(self.cast.poll()),[0x17d,0x1343]);self.assertEqual(self.cast.cooldowns,{})
        self.cast.handle(0x172,self.request);self.fixture.reply();self.c.npcs.scene='new-scene'
        self.assertEqual(self.cast.poll(),[]);self.assertIsNone(self.cast.field);self.assertEqual(self.cast.cooldowns,{})

    def test_cancelled_terrain_ticket_times_out_and_allows_a_new_cast(self):
        self.cast.handle(0x172,self.request)
        with patch.object(self.fixture.terrain,'take',return_value=None):
            self.now=108.;out=self.cast.poll()
        self.assertEqual(opcodes(out),[0x17d,0x1343]);self.assertIsNone(self.cast.pending)
        self.assertFalse(self.cast.cooldowns);self.sample((103800,128200,26469,0))
        self.assertEqual(self.cast.handle(0x172,self.request),[]);self.assertIsNotNone(self.cast.pending)

    def test_five_second_sampling_does_not_backfill_healing(self):
        self.ready();self.now+=1;self.sample((103903,128372,26470,0))
        self.cast.poll();self.assertEqual(self.state.powers[0],(530,1000));self.assertEqual(len(self.commits),1)
        self.cast.poll();self.assertEqual(len(self.commits),1)
        self.now+=5;self.sample((103903,128372,26470,0));self.cast.poll()
        self.assertEqual(self.state.powers[0],(560,1000));self.assertEqual(len(self.commits),2)

    def test_aura_stops_on_leaving_range_and_on_expiry(self):
        self.ready();self.now+=1;self.sample((104500,128372,26470,0))
        self.assertEqual(opcodes(self.cast.poll()),[0x162]);self.assertEqual(self.state.powers[0],(500,1000))
        self.now=130.;self.sample((103903,128372,26470,0))
        self.assertEqual(opcodes(self.cast.poll()),[0x597]);self.assertIsNone(self.cast.field)

    def test_failed_healing_save_keeps_hp_and_tick_retryable(self):
        self.ready();self.now+=1;self.sample((103903,128372,26470,0));before=copy.deepcopy(self.state.powers)
        with patch.object(self.c.active[2].store,'_commit',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.cast.poll()
        self.assertEqual(self.state.powers,before);self.assertEqual(self.cast.last_tick,100.)
        self.cast.poll();self.assertEqual(self.state.powers[0],(530,1000))

    def test_combat_projection_scales_defense_adds_only_inner_attack_and_expires(self):
        self.ready();e=SimpleNamespace(actor=ACTOR,_career_cast_owner=SimpleNamespace(c=self.c))
        unit=Combatant(ACTOR,'player',500,1000,position=(103903,128372,52940,0),stats=CombatStats(external_defense=100,internal_defense=200,internal_attack=(300,400),external_attack=(500,600)))
        out=project(e,unit)
        self.assertEqual((out.stats.external_defense,out.stats.internal_defense),(130,260))
        self.assertEqual(out.stats.internal_attack,(1500,1600));self.assertEqual(out.stats.external_attack,(500,600))
        self.now=130.;self.assertEqual(project(e,unit),unit)

    def party(self):
        from native_raid_team import Registry,RaidTeam
        registry=Registry(clock=lambda:self.now)
        peer_fixture=GroundCastTests();peer_fixture.setUp();c=peer_fixture.c;actor=ACTOR+1
        c.role=dict(actor_id=actor);c.npcs.scene='b'*32;c.profile=dict(_shenbing_skills=[])
        state=peer_fixture.state;state.shenbing={'rows':{}};state.powers={0:(500,1000)}
        c.active[2]._restore=lambda:None
        def commit(value):c.active[2].store.state=value
        c.active[2].store._commit=commit
        terrain=peer_fixture.terrain;terrain.activate(c.npcs.scene,actor,MAP)
        terrain.receive(dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(actor),map_id=MAP,
            position=[103800,128200,26469,0],physical_position=[103800,128200,52938],z_factor=2))
        service=DabeifuCast(c,terrain,lambda *a,**k:None,clock=lambda:self.now);c.shenbing_dabei=service
        for coordinator,cast in((self.c,self.cast),(c,service)):
            server,client=socket.socketpair();self.addCleanup(server.close);self.addCleanup(client.close)
            coordinator.connection=server;coordinator.session_nonce=str(coordinator.role['actor_id'])
            actor=coordinator.role['actor_id']
            coordinator.team_member=lambda actor=actor:dict(actor=actor,name=str(actor&0xffff),map_id=MAP,instance=0,x=103800,y=128200,
                hp=500,max_hp=1000,mp=100,max_mp=100,dingli=0,max_dingli=0,career=0,level=155,gender=0,gongli=1,zhanli=1)
            def snapshot(cast=cast,coordinator=coordinator):
                scope=cast._scope();sample=cast._sample(scope)
                return publish(coordinator,None,dict(scope=scope,position=(*sample['physical_position'],sample['position'][3]),hp=(500,1000),generation=1,sources=[]))
            coordinator.team=RaidTeam(registry,coordinator,lambda*a,**k:None,effects=snapshot)
            self.addCleanup(coordinator.team.detach)
        registry.create(self.c.team.lease)
        invitation=self.c.team.invite(c.role['actor_id']);c.team.answer(invitation,True)
        self.c.team.refresh_effects();c.team.refresh_effects()
        return c,service,registry

    def test_real_connected_party_moves_only_once_and_receives_array_without_learning(self):
        c,service,registry=self.party();self.ready();self.c.team.refresh_effects()
        first=service.poll();self.assertEqual(opcodes(first),[0x15f,0x161]);self.assertEqual(len(service.received),1)
        self.assertEqual(service.poll(),[])
        e=SimpleNamespace(actor=c.role['actor_id'],_career_cast_owner=SimpleNamespace(c=c))
        unit=Combatant(e.actor,'player',500,1000,position=(103903,128372,52940,0),stats=CombatStats(internal_attack=(10,20)))
        self.assertEqual(project(e,unit).stats.internal_attack,(1210,1220))
        self.assertEqual(c.profile['_shenbing_skills'],[])

    def test_party_transfer_keeps_actual_native_facing_and_does_not_force_zero_when_unknown(self):
        for known in(False,True):
            with self.subTest(known=known):
                c,service,registry=self.party();self.ready();self.c.team.refresh_effects()
                if known:
                    sample=service._sample(service._scope());sample['native_facing']=dict(policy='original-owned-actor-direction-read-only',known=True,
                        getter=0x1a91640,component_getter=0x182d6f0,direction_mode=0,vector=[0.,1.],physical_vector=[0.,1.],unit=[0.,1.])
                    service.terrain.receive(dict(sample,kind='npc_player_sample'))
                first=service.poll();visual=first[0]
                if known:
                    self.assertEqual(visual[38:40],b'\x24\0');self.assertAlmostEqual(struct.unpack_from('>f',visual,40)[0],1.57079632679)
                else:self.assertEqual(visual[38],31)
                self.doCleanups();self.setUp()

    def test_only_actual_hostile_array_disables_defensive_moves(self):
        c,service,registry=self.party();self.ready();self.c.team.refresh_effects()
        position=(103903,128372,52940,0)
        self.assertFalse(defense_disabled(c,position))
        registry.leave(c.team.lease);c.team.refresh_effects()
        self.assertTrue(defense_disabled(c,position))
        self.assertFalse(defense_disabled(c,(104500,128372,52940,0)))
        self.assertFalse(defense_disabled(c,(103903,128372,52940,1)))
        self.now+=1.01;self.assertFalse(defense_disabled(c,position))

    def test_buff_gate_preserves_friendly_and_unrelated_buffs(self):
        c,service,registry=self.party();self.ready();self.c.team.refresh_effects()
        actor=c.role['actor_id'];e=SimpleNamespace(actor=actor,_career_cast_owner=SimpleNamespace(c=c))
        self.assertFalse(blocks_buff(e,{},actor,{'group':161022},actor,self.now))
        registry.leave(c.team.lease);c.team.refresh_effects()
        for group in(161022,181072):
            self.assertTrue(blocks_buff(e,{},actor,{'group':group},actor,self.now))
        self.assertFalse(blocks_buff(e,{},actor,{'group':12345},actor,self.now))
        self.assertFalse(blocks_buff(e,{},ACTOR,{'group':161022},actor,self.now))


if __name__=='__main__':unittest.main()
