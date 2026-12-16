"""真实双 socket/Coordinator 原队伍与龙首山入口；所有存档只在临时目录。

地形桥使用明确的测试物理高度1000/原wire高度500；不启动游戏或HTTP，
不复制NPC、不手工设置instance，也不授予伪造目标。
"""
from pathlib import Path
import copy,json,math,random,shutil,struct,sys,time,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
from static.skill_semantics.test_player_combat_session import ConnectionOwner,fixture
from native_dungeon_runtime import MAPS
from native_dungeon_damage import POLICY
from native_dungeon_content import content
from native_facing_fact import POLICY as FACING
from native_raid_team import Registry
from native_role_store import save_roles
from build_scene_probe import decode_scene
from static.world_mobs.test_world_mob_runtime import request as skill_request

MAP=10906
PLANE=504306


def op(packet):return int.from_bytes(packet[4:8],'big')


class DungeonConnection(ConnectionOwner):
    def __init__(self,test,role,x):
        self.y=20000;self.wire_z=500;self.physical_z=1000;self.layer=0
        self.terrain_messages=[];self.answer_heights=True
        self.hold_shared_frames=False;self.held_frames=[]
        super().__init__(test,role,x)

    def _create(self):
        super()._create()
        self.c.dungeon.clock=lambda:self.test.now
        self.c.dungeon.rng=random.Random(self.role['actor_id'])
        self.terrain.bind(self._terrain_command)
        self.sample()

    def _terrain_command(self,message):
        self.terrain_messages.append(copy.deepcopy(message))
        if message['type']=='npc_height_query'and self.answer_heights:
            q=message['payload']
            accepted=self.terrain.receive(dict(kind='npc_height_result',
                request_id=q['request_id'],scene=q['scene'],actor=q['actor'],map_id=q['map_id'],
                points=[dict(p,ok=True,wire_z=self.wire_z,physical_z=self.physical_z,z_factor=2)
                        for p in q['points']]))
            if not accepted:raise AssertionError('owned original terrain query response refused')

    def sample(self):
        c=self.c;self.sequence+=1
        accepted=self.terrain.receive(dict(kind='npc_player_sample',scene=c.npcs.scene,
            actor=str(self.role['actor_id']),map_id=c.npcs.map_id,
            position=[self.x,self.y,self.wire_z,self.layer],
            physical_position=[self.x,self.y,self.physical_z],z_factor=2,
            placement_sequence=self.sequence,native_status=dict(
                water=dict(known=True,value=False,status_enum=24,reason='fixture',nodes=0,bytes=10),
                battle=dict(known=True,value=False,actor_state=0,reason='fixture',bytes=298)),
            native_facing=dict(policy=FACING,known=True,getter=0x1a91640,component_getter=0x182d6f0,
                direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.])))
        if not accepted:raise AssertionError('actual dungeon terrain sample refused')

    def at(self,x,y,layer=0):
        def place():
            self.x=x;self.y=y;self.layer=layer;self.sample()
        self.call(place)
        return self.request(0xc,struct.pack('>iiiB',x,y,self.wire_z,layer),flow=450+self.sequence)

    def send(self,packet):
        from native_longshou_party import Frame
        if self.hold_shared_frames and type(packet)is Frame:
            if not any(p is packet for p in self.held_frames):self.held_frames.append(packet)
            return None
        return super().send(packet)

    def send_held(self,count=None):
        count=len(self.held_frames)if count is None else count
        out=[]
        for _ in range(count):
            packet=self.held_frames[0]
            sent=super().send(packet)
            self.held_frames.pop(0)
            if sent is not None:out.append(sent)
        return out

    def dungeon_state(self):
        return self.call(lambda:dict(context=copy.deepcopy(self.c.instances.context),
            pending=copy.deepcopy(self.store.state.travel['pending']),
            scene=self.c.npcs.scene,ready=self.c.scene_ready,
            location=copy.deepcopy(self.c.travel.location),
            boss=copy.deepcopy(self.c.dungeon.boss),flow=self.c.dungeon.flow,
            units=tuple(self.c.dungeon.dungeon_units),file=self.store.path.read_bytes(),
            entry=copy.deepcopy(self.e.state),powers=copy.deepcopy(self.effect.powers)))


class LongshouPartyCase(unittest.TestCase):
    """可复用的真实入口fixture；修改职业可覆盖career_pair。"""
    career_pair=(0,0)
    role_level=130
    expanded_config=False

    def setUp(self):
        self.f=fixture.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        shutil.copyfile(CORE/'offline_world_mob_rules.json',self.f.root/'offline_world_mob_rules.json')
        rules=dict(version=1,enabled=True,policy=POLICY,maps=sorted(MAPS))
        if self.expanded_config:
            from native_all_dungeon_content import supported_maps
            from native_fybattle_portal import Portal
            rules=dict(version=2,enabled=True,policy=POLICY,content='all65',maps=sorted(supported_maps()))
            factory=lambda *args,**kwargs:Portal(*args,**dict(kwargs,start_http=False))
            portal_patch=patch('native_fybattle_portal.Portal',side_effect=factory)
            portal_patch.start();self.addCleanup(portal_patch.stop)
        (self.f.root/'offline_dungeon_rules.json').write_text(json.dumps(rules),encoding='utf8')
        base=self.f.session.roles.roles[0]
        roles=[dict(base,actor_id=base['actor_id']+950+i,career=career,level=self.role_level,name='共享谢晋'+str(i))
               for i,career in enumerate(self.career_pair)]
        save_roles(self.f.root/'offline_roles.json',roles)
        self.now=time.monotonic();self.registry=Registry(clock=lambda:self.now)
        self.casts=None;self.service=None
        self.a=DungeonConnection(self,roles[0],10000);self.addCleanup(self.a.close)
        self.b=DungeonConnection(self,roles[1],10100);self.addCleanup(self.b.close)
        self.sent={owner.role['actor_id']:[]for owner in(self.a,self.b)}
        self.origins={}
        self.assertNotEqual(self.a.thread.ident,self.b.thread.ident)
        self.flush(2)

    def record(self,owner,packets):
        self.sent[owner.role['actor_id']].extend(packets)
        return packets

    def flush(self,rounds=1):
        for _ in range(rounds):
            for owner in(self.a,self.b):
                if not owner.closed:self.record(owner,owner.pump())

    def advance(self,seconds):
        until=self.now+seconds
        while self.now<until:
            self.now=min(until,self.now+.2)
            for owner in(self.a,self.b):
                if not owner.closed:owner.call(owner.sample)
            self.flush()

    def team(self):
        a=self.a.role['actor_id'];b=self.b.role['actor_id']
        self.record(self.a,self.a.request(0x23bd,b'\1',flow=300));self.flush()
        team_id=self.a.call(lambda:self.a.c.team.team_id)
        self.assertGreater(team_id,0)
        name=self.b.role['name'].encode('utf8')+b'\0'
        self.record(self.a,self.a.request(0x232f,struct.pack('>QI',b,len(name))+name,flow=301))
        self.flush()
        self.assertTrue(any(op(p)==0x2331 for p in self.sent[b]))
        self.record(self.b,self.b.request(0x2332,struct.pack('>iQQi',0,a,team_id,0),flow=302))
        self.flush(2)
        view=self.registry.room_snapshot(team_id)
        self.assertEqual((view['leader'],view['members']),(a,(a,b)))
        self.assertEqual(self.b.call(lambda:self.b.c.team.team_id),team_id)
        return team_id

    def enter(self,owner,*,load=True):
        self.origins[owner.role['actor_id']]=owner.call(lambda:copy.deepcopy(owner.c.travel.current_location()))
        packets=self.record(owner,owner.request(0x3f4,struct.pack('>i',PLANE),flow=400))
        acknowledgement=next(p for p in packets if op(p)==0x3f5)
        self.assertEqual(struct.unpack_from('>i',acknowledgement,12)[0],0,owner.events[-5:])
        scene=decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],MAP)
        self.assertGreater(scene['instance'],0)
        state=owner.dungeon_state()
        self.assertEqual(state['context']['phase'],'loading')
        self.assertIsNotNone(state['pending'])
        self.assertFalse(state['ready'])
        if load:self.loaded(owner)
        return scene['instance']

    def loaded(self,owner,*,distance=2000):
        self.record(owner,owner.request(0xd47,struct.pack('>III',MAP,0,0),flow=401))
        row=content(MAP)['bosses'][0]['position']
        self.record(owner,owner.at(row['x']+distance,row['y'],row['layer']))
        state=owner.dungeon_state()
        self.assertIsNone(state['pending'])
        self.assertTrue(state['ready'])
        self.assertEqual(state['context']['phase'],'active')
        self.assertEqual(state['context']['origin'],self.origins[owner.role['actor_id']])

    def enter_pair(self):
        self.team();first=self.enter(self.a);second=self.enter(self.b)
        self.flush(4)
        return first,second

    def complete_return(self,owner):
        origin=self.origins[owner.role['actor_id']]
        state=owner.dungeon_state()
        self.assertIsNone(state['context'])
        self.assertEqual(state['location'],origin)
        self.record(owner,owner.request(0xd47,struct.pack('>III',origin['map_id'],0,0),flow=510))
        self.record(owner,owner.at(origin['x'],origin['y'],origin['layer']))
        state=owner.dungeon_state()
        self.assertIsNone(state['pending'])
        self.assertTrue(state['ready'])


class LongshouPartyEntryTests(LongshouPartyCase):
    def test_real_native_team_keeps_two_socket_threads_and_temporary_stores(self):
        self.team()
        for owner in(self.a,self.b):
            self.assertEqual(owner.call(lambda:owner.c.team.lease.owner_thread),owner.thread.ident)
            self.assertTrue(owner.call(lambda:owner.store.path.is_relative_to(self.f.root)))
            self.assertTrue(any(op(p)==0x233b for p in self.sent[owner.role['actor_id']]))

    def test_member_original_entry_before_leader_is_rejected_without_travel_write(self):
        self.team();before=self.b.dungeon_state()
        packets=self.record(self.b,self.b.request(0x3f4,struct.pack('>i',PLANE),flow=390))
        response=next(p for p in packets if op(p)==0x3f5)
        self.assertNotEqual(struct.unpack_from('>i',response,12)[0],0)
        self.assertNotIn(0x3fd,[op(p)for p in packets])
        after=self.b.dungeon_state()
        self.assertEqual(after['file'],before['file'])
        self.assertIsNone(after['context']);self.assertIsNone(after['pending'])
        self.assertIsNone(self.b.call(lambda:self.b.c.shared_npc))

    def test_original_solo_entry_keeps_private_boss_and_instance(self):
        instance=self.enter(self.a);self.flush(4)
        a=self.a.dungeon_state();b=self.b.dungeon_state()
        self.assertEqual(a['context']['id'],instance)
        self.assertEqual(a['boss']['row']['template_id'],10105406)
        self.assertEqual(a['boss']['hp'],(60387,60387))
        self.assertEqual(a['context']['hp'][str(a['boss']['actor'])],[60387,60387])
        self.assertIsNone(self.a.call(lambda:self.a.c.shared_npc))
        self.assertIsNone(b['context']);self.assertIsNone(b['boss'])
        self.assertFalse(any(op(p)==0x58d and
                            int.from_bytes(p[12+0x2e:12+0x36],'big')==a['boss']['actor']
                            for p in self.sent[self.b.role['actor_id']]))

    def test_original_entry_loads_each_member_and_spawns_only_one_authority(self):
        first,second=self.enter_pair()
        self.assertEqual(first,second)
        a=self.a.dungeon_state();b=self.b.dungeon_state()
        self.assertIsNotNone(a['boss']);self.assertIsNone(b['boss'])
        self.assertEqual(a['boss']['row']['template_id'],10105406)
        self.assertEqual(a['boss']['hp'],(60387,60387))
        actor=a['boss']['actor']
        self.assertEqual(b['context']['hp'],{})
        self.assertEqual(b['units'],())
        self.assertEqual(b['flow'],0)
        self.assertNotEqual(a['scene'],b['scene'])
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),1)
        for owner in(self.a,self.b):
            spawns=[p for p in self.sent[owner.role['actor_id']]if op(p)==0x58d
                    and int.from_bytes(p[12+0x2e:12+0x36],'big')==actor]
            self.assertEqual(len(spawns),1)

    def test_nearby_member_starts_shared_spawn_while_leader_stays_far(self):
        self.team()
        instance=self.enter(self.a,load=False)
        self.loaded(self.a,distance=30000)
        self.flush(3)
        self.assertIsNone(self.a.dungeon_state()['boss'])

        self.assertEqual(self.enter(self.b),instance)
        self.flush(4)
        boss=self.a.dungeon_state()['boss']
        self.assertIsNotNone(boss)
        self.assertIsNone(self.b.dungeon_state()['boss'])
        for owner in (self.a,self.b):
            spawns=[packet for packet in self.sent[owner.role['actor_id']] if op(packet)==0x58d
                    and int.from_bytes(packet[58:66],'big')==boss['actor']]
            self.assertEqual(len(spawns),1)

    def test_original_172_cannot_charge_before_complete_npc_socket_delivery(self):
        from native_longshou_party import validate_target
        self.b.hold_shared_frames=True
        self.enter_pair()
        actor=self.a.dungeon_state()['boss']['actor']
        self.assertTrue(self.b.held_frames)
        self.assertEqual(op(self.b.held_frames[0]),0x58d)
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.delivered),0)
        with self.assertRaises(ValueError):
            self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        before=self.b.dungeon_state()
        raw=skill_request(18108001,77,actor,actor=self.b.role['actor_id'],direction=0.)
        packets=self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(packets)
        after=self.b.dungeon_state()
        self.assertEqual(after['file'],before['file'])
        self.assertEqual(after['powers'],before['powers'])
        self.record(self.b,self.b.send_held(1))
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.delivered),0)
        with self.assertRaises(ValueError):
            self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.record(self.b,self.b.send_held())
        self.b.hold_shared_frames=False
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.assertTrue(self.b.call(lambda:validate_target(target)))
        self.assertEqual(target.actor,actor)
        self.assertGreater(target.generation,0)
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.delivered),target.generation)

    def test_original_owner_exit_revokes_target_and_each_member_returns_to_origin(self):
        from native_longshou_party import validate_target
        self.enter_pair()
        actor=self.a.dungeon_state()['boss']['actor']
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.assertTrue(self.b.call(lambda:validate_target(target)))
        self.record(self.a,self.a.request(0x4e2f,struct.pack('>i',0),flow=500))
        self.flush(3)
        with self.assertRaises(ValueError):self.b.call(lambda:validate_target(target))
        for owner in(self.a,self.b):
            self.complete_return(owner)
            returns=[decode_scene(p)for p in self.sent[owner.role['actor_id']]if op(p)==0x3fd]
            self.assertTrue(any(p['map_id']==self.origins[owner.role['actor_id']]['map_id']
                                and p['instance']==0 for p in returns))

    def test_original_entry_store_failure_revokes_reservation_and_allows_same_request_retry(self):
        team_id=self.team()
        for owner in(self.a,self.b):
            with self.subTest(actor=owner.role['actor_id']):
                before=owner.dungeon_state()
                raw=owner.raw(0x3f4,struct.pack('>i',PLANE),flow=610)
                with patch.object(owner.store,'_commit',side_effect=OSError('temporary entry Store failure')):
                    with self.assertRaisesRegex(OSError,'temporary entry Store failure'):
                        owner.dispatch(raw)
                after=owner.dungeon_state()
                self.assertEqual(after['file'],before['file'])
                self.assertIsNone(after['context']);self.assertIsNone(after['pending'])
                self.assertIsNone(owner.call(lambda:owner.c.shared_npc))
                token=owner.call(lambda:owner.c.team.lease.token)
                with self.registry.lock:
                    encounter=self.registry._longshou_party.encounters[team_id]
                    self.assertNotIn(token,encounter.members)
                    self.assertEqual(encounter.closed,owner is self.a)
                self.origins[owner.role['actor_id']]=owner.call(lambda:copy.deepcopy(owner.c.travel.current_location()))
                packets=self.record(owner,owner.dispatch(raw))
                acknowledgement=next(p for p in packets if op(p)==0x3f5)
                self.assertEqual(struct.unpack_from('>i',acknowledgement,12)[0],0)
                self.loaded(owner)
        self.flush(4)
        self.assertEqual(self.a.dungeon_state()['context']['id'],self.b.dungeon_state()['context']['id'])
        self.assertIsNotNone(self.a.dungeon_state()['boss'])
        self.assertIsNone(self.b.dungeon_state()['boss'])

    def test_original_member_leave_revokes_target_immediately_then_returns_only_member(self):
        from native_longshou_party import validate_target
        self.enter_pair();before=self.a.dungeon_state();actor=before['boss']['actor']
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.record(self.b,self.b.request(0x2338,struct.pack('>Q',self.b.role['actor_id']),flow=620))
        with self.assertRaises(ValueError):self.b.call(lambda:validate_target(target))
        chosen=self.a.call(lambda:self.a.c.shared_npc.choose())
        self.assertNotEqual(chosen['actor'],self.b.role['actor_id'])
        self.record(self.a,self.a.pump())
        self.flush(3);self.complete_return(self.b)
        after=self.a.dungeon_state()
        self.assertEqual(after['context']['id'],before['context']['id'])
        self.assertEqual(after['boss']['actor'],actor)
        self.assertEqual(after['boss']['hp'],before['boss']['hp'])
        self.assertFalse(self.a.call(lambda:self.a.c.shared_npc.encounter.closed))

    def test_original_owner_leave_immediately_revokes_member_target_and_returns_both(self):
        from native_longshou_party import validate_target
        self.enter_pair();actor=self.a.dungeon_state()['boss']['actor']
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.record(self.a,self.a.request(0x2338,struct.pack('>Q',self.a.role['actor_id']),flow=621))
        with self.assertRaises(ValueError):self.b.call(lambda:validate_target(target))
        self.flush(3)
        for owner in(self.a,self.b):self.complete_return(owner)

    def test_all_dead_five_second_reset_requires_new_generation_complete_delivery(self):
        from native_longshou_party import validate_target
        self.b.hold_shared_frames=True
        self.enter_pair();actor=self.a.dungeon_state()['boss']['actor']
        old_target=self.a.call(lambda:self.a.c.shared_npc.target(None,actor))
        old_count=len(self.b.held_frames)
        self.assertGreater(old_count,1)
        self.assertTrue(all(p.generation==old_target.generation for p in self.b.held_frames))
        # 只安排本人死亡Store夹具；入本、首领、代次及reset仍走真实入口/轮询。
        for owner in(self.a,self.b):
            def dead():
                draft=copy.deepcopy(owner.store.state)
                draft.powers[0]=(0,draft.powers[0][1])
                owner.store._commit(draft);owner.c.active[2]._restore()
            owner.call(dead)
        self.flush(2)
        self.advance(4.9)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.generation),old_target.generation)
        self.advance(.2);self.flush(2)
        generation=self.a.call(lambda:self.a.c.shared_npc.encounter.generation)
        self.assertEqual(generation,old_target.generation+1)
        with self.assertRaises(ValueError):self.a.call(lambda:validate_target(old_target))
        for owner in(self.a,self.b):
            self.assertGreater(owner.call(lambda:owner.store.state.powers[0][0]),0)
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),2)
        self.record(self.b,self.b.send_held(old_count))
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.delivered),0)
        with self.assertRaises(ValueError):self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.assertEqual([op(p)for p in self.b.held_frames[:3]],[0x597,0x58d,0xda3])
        self.record(self.b,self.b.send_held(2))
        with self.assertRaises(ValueError):self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.record(self.b,self.b.send_held())
        self.b.hold_shared_frames=False
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.assertEqual(target.generation,generation)
        self.assertTrue(self.b.call(lambda:validate_target(target)))

    def test_inactive_reset_cancels_the_replaced_boss_chase_query(self):
        self.enter_pair()
        runtime=self.a.c.dungeon
        boss=self.a.call(lambda:runtime.boss)
        self.a.answer_heights=False
        self.a.call(lambda:boss.update(aggro=True,next_attack=self.now+30))
        self.flush(2)
        pending=self.a.call(lambda:runtime.pending_height)
        self.assertEqual(pending['kind'],'move')
        query=next(message['payload'] for message in self.a.terrain_messages
                   if message['type']=='npc_height_query' and message['payload']['request_id']==pending['id'])

        self.now+=1.1
        self.flush(2)
        self.assertIs(self.a.call(lambda:runtime.boss),boss)
        self.now+=5.01
        self.flush(2)
        self.assertIsNot(self.a.call(lambda:runtime.boss),boss)
        self.assertIsNone(self.a.call(lambda:runtime.pending_height))
        cancels=[request_id for message in self.a.terrain_messages if message['type']=='npc_height_cancel'
                 for request_id in message['payload']['request_ids']]
        self.assertEqual(cancels.count(pending['id']),1)
        answer=dict(query,kind='npc_height_result',points=[dict(query['points'][0],ok=False)])
        self.assertFalse(self.a.call(lambda:self.a.terrain.receive(answer)))

    def test_owner_original_exit_cancels_queued_paid_member_phase_and_returns_member(self):
        self.enter_pair();before=self.a.dungeon_state();actor=before['boss']['actor']
        raw=skill_request(18108001,640,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        for _ in range(30):
            self.now+=.1;self.b.call(self.b.sample)
            self.record(self.b,self.b.pump())
            if self.b.call(lambda:self.b.c.shared_npc.combat.pending is not None):break
        member=self.b.call(lambda:self.b.c.shared_npc)
        self.assertTrue(self.b.call(lambda:member.combat.pending is not None))
        self.assertIsNone(self.b.call(lambda:member.encounter.combat_active))
        queue=self.b.call(lambda:copy.deepcopy(tuple(member.encounter.combat_queue)))
        self.assertEqual(len(queue),1)
        self.assertEqual(queue[0]['status'],'queued')
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['boss']['hp'])
        paid=self.b.dungeon_state()
        self.record(self.a,self.a.request(0x4e2f,struct.pack('>i',0),flow=641))
        self.flush(4)
        self.assertTrue(self.b.call(lambda:member.closed))
        self.assertFalse(self.b.call(lambda:member.blocked))
        self.assertIsNone(self.b.call(lambda:member.combat.pending))
        self.assertEqual(self.b.call(lambda:tuple(member.encounter.combat_queue)),())
        self.assertIsNone(self.b.call(lambda:member.encounter.combat_active))
        self.assertEqual(self.b.call(lambda:member.encounter.npc['hp']),before['boss']['hp'])
        after=self.b.dungeon_state()
        self.assertEqual(after['powers'][9],paid['powers'][9])
        self.assertEqual(after['powers'][3],paid['powers'][3])
        for owner in(self.a,self.b):self.complete_return(owner)

    def test_dead_owner_keeps_damaged_npc_generation_and_ai_chasing_live_member(self):
        self.enter_pair();actor=self.a.dungeon_state()['boss']['actor']
        self.record(self.b,self.b.dispatch(skill_request(18108001,650,actor,
            actor=self.b.role['actor_id'],direction=0.)))
        self.advance(1.5);self.flush(8)
        row=content(MAP)['bosses'][0]
        # 原追击范围9700、行走300；在范围内拉开，观察5秒AI而不依赖近战承伤。
        point=row['position'];live_position=(point['x']+6000,point['y'],1000)
        self.record(self.b,self.b.at(live_position[0],live_position[1],point['layer']))
        self.flush(2)
        before=self.a.dungeon_state()
        self.assertTrue(0<before['boss']['hp'][0]<before['boss']['hp'][1])
        generation=self.a.call(lambda:self.a.c.shared_npc.encounter.generation)
        def dead_owner():
            draft=copy.deepcopy(self.a.store.state)
            draft.powers[0]=(0,draft.powers[0][1])
            self.a.store._commit(draft);self.a.c.active[2]._restore()
        self.a.call(dead_owner)
        self.advance(5.2);self.flush(2)
        after=self.a.dungeon_state()
        self.assertEqual(self.a.call(lambda:self.a.store.state.powers[0][0]),0)
        self.assertGreater(self.b.call(lambda:self.b.store.state.powers[0][0]),0)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.generation),generation)
        self.assertEqual(after['boss']['hp'],before['boss']['hp'])
        self.assertEqual(after['context']['hp'][str(actor)],list(before['boss']['hp']))
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),1)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.b.role['actor_id'])
        self.assertLess(math.dist(after['boss']['physical'][:3],live_position),
                        math.dist(before['boss']['physical'][:3],live_position))

    def test_all_dead_reset_store_failure_retains_old_npc_then_retries_one_commit(self):
        from native_longshou_party import validate_target
        self.enter_pair();actor=self.a.dungeon_state()['boss']['actor']
        self.record(self.b,self.b.dispatch(skill_request(18108001,660,actor,
            actor=self.b.role['actor_id'],direction=0.)))
        self.advance(1.5);self.flush(8)
        hurt=self.a.dungeon_state()['boss']['hp']
        self.assertTrue(0<hurt[0]<hurt[1])
        # 本人死亡Store是故障夹具；首领受伤和重置都通过正式攻击/轮询完成。
        for owner in(self.a,self.b):
            def dead():
                draft=copy.deepcopy(owner.store.state)
                draft.powers[0]=(0,draft.powers[0][1])
                owner.store._commit(draft);owner.c.active[2]._restore()
            owner.call(dead)
        self.flush(2);self.advance(4.9)
        before=self.a.dungeon_state()
        targets={owner:owner.call(lambda:owner.c.shared_npc.target(None,actor))
                 for owner in(self.a,self.b)}
        generation=targets[self.a].generation
        spawn_count=sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)for event,_ in owner.events)
        with patch.object(self.a.store,'_commit',side_effect=OSError('temporary reset Store failure'))as writer:
            with self.assertRaisesRegex(OSError,'temporary reset Store failure'):self.advance(.2)
            self.assertEqual(writer.call_count,1)
        failed=self.a.dungeon_state()
        self.assertEqual(failed['file'],before['file'])
        self.assertEqual(failed['boss']['hp'],hurt)
        self.assertEqual(failed['context']['hp'][str(actor)],list(hurt))
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.generation),generation)
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),spawn_count)
        for owner in(self.a,self.b):
            self.assertEqual(owner.call(lambda:owner.c.shared_npc.delivered),generation)
            self.assertTrue(owner.call(lambda:validate_target(targets[owner])))
            self.assertEqual(owner.call(lambda:owner.store.state.powers[0][0]),0)
        with patch.object(self.a.store,'_commit',wraps=self.a.store._commit)as writer:
            self.record(self.a,self.a.pump())
            self.assertEqual(writer.call_count,1)
        reset=self.a.dungeon_state()
        self.assertEqual(reset['boss']['hp'],(hurt[1],hurt[1]))
        self.assertEqual(reset['context']['hp'][str(actor)],[hurt[1],hurt[1]])
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.generation),generation+1)
        self.flush(3)
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),spawn_count+1)
        for owner in(self.a,self.b):
            self.assertGreater(owner.call(lambda:owner.store.state.powers[0][0]),0)
            with self.assertRaises(ValueError):owner.call(lambda:validate_target(targets[owner]))
            self.assertEqual(owner.call(lambda:owner.c.shared_npc.delivered),generation+1)


class LongshouExpandedEntryTests(LongshouPartyCase):
    expanded_config=True

    def test_all65_constructed_coordinators_enter_shared_original_instance(self):
        from native_all_instance_admission import AllInstanceAdmission
        from native_all_dungeon_content import content as expanded_content,supported_maps
        import native_all_dungeon_attacks
        for owner in(self.a,self.b):
            def construction():
                c=owner.c
                return dict(expanded=c.expanded,catalog_type=type(c.instances.catalog),
                    content=c.dungeon.content_provider,attacks=c.dungeon.attack_provider,
                    rewards=c.dungeon.dungeon_rewards.__module__,maps=frozenset(c.portal.maps),
                    fybattle_maps={row['map_id'] for row in c.fybattle.portal_entries()},
                    http=c.portal.http,http_thread=c.portal.http_thread,port=c.portal.port,
                    store_under_tmp=owner.store.path.is_relative_to(self.f.root))
            actual=owner.call(construction)
            self.assertTrue(actual['expanded'])
            self.assertIs(actual['catalog_type'],AllInstanceAdmission)
            self.assertIs(actual['content'],expanded_content)
            self.assertIs(actual['attacks'],native_all_dungeon_attacks)
            self.assertEqual(actual['rewards'],'native_all_dungeon_rewards')
            self.assertEqual(actual['maps'],supported_maps()|actual['fybattle_maps'])
            self.assertEqual((actual['http'],actual['http_thread'],actual['port']),(None,None,0))
            self.assertTrue(actual['store_under_tmp'])
        first,second=self.enter_pair();a=self.a.dungeon_state();b=self.b.dungeon_state()
        self.assertEqual(first,second)
        self.assertNotEqual(a['scene'],b['scene'])
        self.assertEqual(a['boss']['row']['template_id'],10105406)
        self.assertEqual(a['boss']['hp'],(60387,60387))
        self.assertIsNone(b['boss']);self.assertEqual(b['context']['hp'],{})
        self.assertEqual(sum(event=='dungeon_boss_spawned'for owner in(self.a,self.b)
                             for event,_ in owner.events),1)
        actor=a['boss']['actor']
        for owner in(self.a,self.b):
            self.assertEqual(owner.call(lambda:owner.c.shared_npc.target(None,actor).actor),actor)
            spawns=[p for p in self.sent[owner.role['actor_id']]if op(p)==0x58d
                    and int.from_bytes(p[12+0x2e:12+0x36],'big')==actor]
            self.assertEqual(len(spawns),1)


if __name__=='__main__':unittest.main()
