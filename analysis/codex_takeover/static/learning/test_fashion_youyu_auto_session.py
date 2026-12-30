"""临时真实Coordinator、RaidTeam、World与socket的自动有鱼会话绑定。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import select,shutil,socket,struct,sys,unittest

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_career_session_integration as fixture
from career_session import create_career_handlers
from fashion_youyu_cast import Casts
from fashion_youyu_peers import Peers
from native_raid_team import Registry,RaidTeam
from native_local_server import ReplaySession,LocalServer,FrameReader,wire
from native_facing_fact import POLICY
from npc_terrain import TerrainBridge


class YouyuAutoSessionTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        shutil.copyfile(CORE/'offline_world_mob_rules.json',self.f.root/'offline_world_mob_rules.json')
        self.now=100.;self.registry=Registry(clock=lambda:self.now);self.peers=Peers(self.registry);self.casts=Casts(self.peers)

    def fresh(self):
        terrain=TerrainBridge(clock=lambda:self.now);sent=[];terrain.bind(sent.append)
        c=create_career_handlers(fixture.CANDIDATE,lambda *a,**k:None,
            terrain=terrain,team_registry=self.registry,youyu_casts=self.casts)[0]
        server,client=socket.socketpair();client.settimeout(1)
        self.addCleanup(client.close);self.addCleanup(server.close);self.addCleanup(c.close)
        replay=ReplaySession(fixture.CANDIDATE,[c],connection=server)
        self.f.login(c)
        return SimpleNamespace(c=c,terrain=terrain,sent=sent,replay=replay,server=server,client=client,sequence=0)

    def owned(self,s,mid,body=b'',flow=10):
        return struct.pack('>IIQQI',28+len(body),mid,flow,s.c.role['actor_id'],mid)+body

    def ready(self,s,role=None):
        self.f.select(s.c,role or s.c.roles.roles[0])
        raw=self.owned(s,0xd47,struct.pack('>III',s.c.travel.location['map_id'],0,0))
        s.c.handle_request(0xd47,raw)
        self.assertTrue(s.c.scene_ready);self.assertIs(type(s.c.team),RaidTeam)
        self.assertTrue(s.c.world_mobs.active())

    def sample(self,s,*,facing=True,x=10000,y=20000,z=3000,battle=False,follow_mode=None,air=None,
               air_motion=None,action_mode=None,link_free=None,flight_link=None,z_factor=2):
        s.sequence+=1;c=s.c
        payload=dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(c.role['actor_id']),map_id=c.npcs.map_id,
            position=[x,y,z//z_factor,0],physical_position=[x,y,z],z_factor=z_factor,placement_sequence=s.sequence,
            native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='fixture',nodes=0,bytes=10),
                battle=dict(known=True,value=battle,actor_state=2 if battle else 0,reason='fixture',bytes=298)))
        if facing:
            payload['native_facing']=dict(policy=POLICY,known=True,getter=0x1a91640,component_getter=0x182d6f0,
                direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.])
        if follow_mode is not None:
            from test_youyu_follow_mode_transaction import mode_fact
            payload['native_follow_mode']=mode_fact(follow_mode)
        if air is not None:
            from native_air_fact import POLICY as AIR_POLICY
            payload['native_air']=dict(known=True,policy=AIR_POLICY,flags=0x40000 if air else 0,
                                       forced=0,extra=0,value=air)
            if air_motion is not None:
                payload['native_air']['motion']=list(air_motion)
        if action_mode is not None:
            from fashion_paired_flight import IDLE_POLICY
            payload['native_paired_flight_idle']=dict(policy=IDLE_POLICY,mode=action_mode)
        if link_free is not None:
            payload['native_move_link_free']=link_free
        if flight_link is not None:
            leader,serial=flight_link
            payload['native_paired_flight_link']=dict(policy='original-paired-flight-component',source=str(leader),serial=serial)
        self.assertTrue(s.terrain.receive(payload))

    def pump(self,s,packets=None):
        received=[]
        def take(n):
            data=b''
            while len(data)<n:
                part=s.client.recv(n-len(data))
                if not part:raise AssertionError('temporary socket closed before response')
                data+=part
            return data
        for packet in s.c.iter_replies() if packets is None else packets:
            LocalServer._send_response(None,s.server,packet,s.replay)
            if select.select([s.client],[],[],.01)[0]:
                raw=take(struct.unpack('<I',take(4))[0]);self.assertEqual(raw,bytes(packet));received.append(raw)
        return received

    def test_first_poll_binds_only_ready_actual_world_owner_and_requires_native_facing(self):
        s=self.fresh();self.pump(s);self.assertIsNone(s.c.fashion_youyu)
        self.f.select(s.c,s.c.roles.roles[0]);self.pump(s);self.assertIsNone(s.c.fashion_youyu)
        self.ready(s);self.assertIsNone(s.c.fashion_youyu)
        self.pump(s);owner=s.c.fashion_youyu
        self.assertIs(owner.host,s.c.world_mobs);self.assertIs(owner.tx.lease,s.c.team.lease)
        self.assertNotIn(owner.tx.lease.token,self.peers.views)
        self.sample(s,facing=False);self.pump(s);self.assertNotIn(owner.tx.lease.token,self.peers.views)
        self.sample(s);self.pump(s);view=self.peers._view(owner.tx.lease)
        self.assertEqual(view.physical,(10000,20000,3000,0));self.assertAlmostEqual(view.direction,1.5707963267948966)
        self.assertEqual(len(view.equipment),51)
        self.assertFalse(s.c.active[0].entry_skills.handles(20201199));self.assertFalse(s.c.active[0].entry_skills.handles(20201200))

    def test_first_request_binds_but_client_movement_never_publishes_native_pose(self):
        s=self.fresh();self.ready(s)
        s.c.handle_request(0xc,self.owned(s,0xc,struct.pack('>iiiB',10000,20000,1500,0)))
        owner=s.c.fashion_youyu;self.assertIsNotNone(owner);self.assertTrue(s.c.movement.sampled)
        self.pump(s);self.assertNotIn(owner.tx.lease.token,self.peers.views)
        self.sample(s);self.pump(s);self.assertIn(owner.tx.lease.token,self.peers.views)

    def test_logout_reselect_and_committed_transfer_revoke_old_views(self):
        s=self.fresh();self.ready(s);self.sample(s);self.pump(s)
        old=s.c.fashion_youyu;lease=old.tx.lease;scene=s.c.npcs.scene;role=dict(s.c.role)
        raw=self.owned(s,0x2dd,struct.pack('>II',self.f.uid,2)+bytes(8))
        replies=s.c.handle_request(0x2dd,raw);self.assertTrue(replies)
        self.assertTrue(old.closed);self.assertNotIn(lease.token,self.peers.views);self.assertNotIn(lease.token,self.registry.peers)
        self.assertIs(s.c.connection,s.server);self.assertIsNone(s.c.fashion_youyu)
        self.ready(s,role);self.sample(s);self.pump(s);current=s.c.fashion_youyu
        self.assertIsNot(current.tx.lease,lease);self.assertNotEqual(s.c.npcs.scene,scene)
        before=current.tx.lease.token
        from native_travel_catalog import route
        s.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertTrue(current.closed);self.assertIsNone(s.c.fashion_youyu);self.assertNotIn(before,self.peers.views)

    def test_two_real_connections_share_manager_and_deliver_visible_player_entries(self):
        second=self.f.create(0)
        a=self.fresh();b=self.fresh();self.ready(a,a.c.roles.roles[0]);self.ready(b,second)
        self.sample(a,action_mode=3);self.sample(b,x=10010,action_mode=6)
        self.pump(a);self.pump(b);received=self.pump(a)
        ao=a.c.fashion_youyu;bo=b.c.fashion_youyu
        self.assertIs(ao.manager,bo.manager);self.assertIs(ao.manager,self.casts)
        self.assertIsNot(ao.tx.lease,bo.tx.lease)
        self.assertIn(bo.tx.lease.token,self.peers.views)
        self.assertIn(bo.tx.lease.token,[key[0]for key in self.peers.shown[ao.tx.lease.token]])
        self.assertIn(ao.tx.lease.token,[key[0]for key in self.peers.shown[bo.tx.lease.token]])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x579 for p in received))

        from fashion_paired_flight import ORDINARY_ENTRY,original
        from fashion_youyu_effects import _cast_context

        source=self.casts.snapshots[ao.tx.lease.token]
        row=original()['rows'][str(ORDINARY_ENTRY)]['fields']
        conditions,= (frame['conditions'] for frame in row['PreCastFunc']['frames']
                      if frame['conditions'][0]['operation_name']=='IsIdle')
        def blocked():
            target=self.casts.snapshots[bo.tx.lease.token]
            context=_cast_context(source,target,ORDINARY_ENTRY,source.context,None)
            return ao.entry.condition(conditions,source.state,context)

        self.assertTrue(blocked())
        self.sample(b,x=10010,action_mode=3);self.pump(b)
        self.assertFalse(blocked())
        self.sample(b,x=10010);self.pump(b)
        with self.assertRaisesRegex(ValueError,'Original target idle state unavailable'):
            blocked()
        self.now+=1.01;self.pump(a)
        self.assertNotIn(ao.tx.lease.token,self.casts.snapshots)

    def duet_pair(self,book,skill,*,models=(0,1),invite=True,source_level=None,extra_books=()):
        import copy
        import fashion_youyu_protocol as duet
        from native_items import NormalItem
        from test_skill_books import use
        second=self.f.create(0)
        a=self.fresh();b=self.fresh()
        first=a.c.roles.roles[0]
        first['model']=f'{models[0]:08x}'+first['model'][8:]
        if source_level is not None:first['level']=source_level
        next(r for r in b.c.roles.roles if r['actor_id']==second['actor_id'])['model']=f'{models[1]:08x}'+second['model'][8:]
        self.ready(a,first);self.ready(b,second)
        for player in (a,b):
            player.c.active[0].entry_skills.clock=lambda:self.now
        actor=a.c.role['actor_id'];target=b.c.role['actor_id']
        self.assertEqual((a.c.profile['_role_gender'],b.c.profile['_role_gender']),models)
        mall=a.c.world_mobs.mall;draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(item,88+i,1,i,flags=1) for i,item in enumerate((book,*extra_books))]
        mall.store._commit(draft);mall._restore()
        self.sample(a);self.sample(b,x=10010)
        for i,item in enumerate((book,*extra_books)):
            learned=a.c.handle_request(0x3e80,use(i,flow=i+1,actor=actor))
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x187 for p in learned),item)
            self.pump(a,learned)
        self.assertIn(skill,a.c.profile['skills']);self.assertNotIn(skill,b.c.profile['skills'])
        self.pump(a);self.pump(b);self.pump(a)
        if not invite:return a,b,actor,target
        self.assertEqual(a.c.handle_request(duet.INVITE,self.owned(a,duet.INVITE,duet.payload(duet.INVITE,44,target,skill))),[])
        invited=self.pump(b)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==duet.INVITED and p[12:]==duet.payload(duet.INVITED,44,actor,skill)
                            for p in invited))
        answer=self.owned(b,duet.ANSWER,duet.payload(duet.ANSWER,0,actor,skill,0))
        self.assertEqual(b.c.handle_request(duet.ANSWER,answer),[])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==duet.RESULT for p in self.pump(a)))
        return a,b,actor,target

    def duet_packets(self,a,b,*,target_x=10010,rounds=8):
        received=[[],[]]
        for _ in range(rounds):
            for player,packets in zip((a,b),received):
                self.sample(player,x=10000 if player is a else target_x)
                packets.extend(self.pump(player))
        return received

    def test_rest_summons_share_original_spawn_and_clear_only_observed_props(self):
        from copy import deepcopy
        import fashion_red_bean_rest as red_bean
        import fashion_spirit_formation as spirit
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from npc_protocol import build_npc_leave
        from role_fashion_projection import _catalog
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2020057, red_bean.ROOT, models=(0, 1), invite=False,
                                        extra_books=(2020032, 2020083, 2020084))
        manager = a.c.fashion_summons
        manager.clock = lambda: self.now

        def use(root, flow):
            self.sample(a)
            return self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=root, flow=flow)))

        def nearby(x=10010):
            self.sample(b, x=x)
            return self.pump(b)

        packets = use(red_bean.ROOT, 81)
        tree, = manager.groups[red_bean.ROOT]['actors']
        spawn, = [p for p in packets if fixture.op(p) == 0x58d]
        tree_buffs = [p for p in packets if fixture.op(p) == 0x161 and int.from_bytes(p[12:20], 'big') == tree]
        self.assertEqual(len(tree_buffs), 1)
        observed = nearby()
        self.assertIn(spawn, observed)
        self.assertIn(tree_buffs[0], observed)
        self.assertLess(observed.index(spawn), observed.index(tree_buffs[0]))
        self.assertNotIn(spawn, nearby())
        tree_removal, = manager.groups[red_bean.ROOT]['birth_removals']
        away = nearby(x=20000)
        self.assertLess(away.index(tree_removal), away.index(build_npc_leave(tree)))
        self.assertIn(spawn, nearby())
        self.now += 1.01
        use(red_bean.LEAVE, 82)
        retired = nearby()
        self.assertLess(retired.index(tree_removal), retired.index(build_npc_leave(tree)))
        self.assertNotIn(build_npc_leave(tree), nearby())


        mall = a.c.world_mobs.mall
        draft = deepcopy(mall.store.state)
        for index, garment in enumerate((4711, 1986), 1):
            slots = [0] * 35
            slots[_catalog()['fashions'][str(garment)]['allowed_set_slots'][0]] = garment
            draft.fashion_owned[garment] = 0
            draft.fashion_sets[index] = build_set_wire(slots).hex()
        mall.store._commit(draft)
        mall._restore()

        for index, (root, outfit) in enumerate(((spirit.JULING, 1), (spirit.FULING, 2), (spirit.REST, 2))):
            with self.subTest(root=root):
                self.now += 1.01
                if index < 2:
                    frame = self.owned(a, 0x48a, struct.pack('>BBi', 3, outfit, 0))
                    equipped = self.pump(a, a.c.handle_request(0x48a, frame))
                    self.assertTrue(any(fixture.op(p) == 0x48b and not int.from_bytes(p[12:16], 'big')
                                        for p in equipped))
                packets = use(root, 85 + index)
                packets.extend(self.pump(a))
                self.assertTrue(a.c.active[0].entry_skills.last_result['accepted'],
                                a.c.active[0].entry_skills.last_result)
                self.assertNotIn(root, manager.groups)
                self.assertNotIn(0x58d, map(fixture.op, nearby()))
                self.now += .8
                self.sample(a)
                packets.extend(self.pump(a))
                group = manager.groups[root]
                formation, = group['actors']
                spawn, = [p for p in packets if fixture.op(p) == 0x58d]
                buffs = [p for p in packets if fixture.op(p) == 0x161 and int.from_bytes(p[12:20], 'big') == formation]
                self.assertTrue(buffs)
                leave = build_npc_leave(formation)
                removals = group['birth_removals']

                if root == spirit.JULING:
                    self.sample(b, x=10010)
                    queued = b.c.fashion_summons.poll()
                    self.assertIn(spawn, self.pump(b, [p for p in queued if p == spawn]))
                    partial = nearby(x=20000)
                    self.assertIn(leave, partial)
                    self.assertTrue(set(removals).isdisjoint(partial))
                    self.assertEqual(self.pump(b, [p for p in queued if p in buffs]), [])

                observed = nearby()
                self.assertEqual([p for p in observed if p == spawn or p in buffs], [spawn, *buffs])
                self.assertNotIn(build_skill_change(spirit.LEAVE, forget=False, source_type=1), observed)
                self.assertNotIn(spawn, nearby())

                if root == spirit.REST:
                    self.now += 31
                    self.assertNotIn(leave, nearby())
                    owner_exit = use(spirit.LEAVE, 89)
                    self.assertIn(leave, owner_exit)
                else:
                    self.now += 30.01
                retired = nearby()
                self.assertTrue(all(retired.index(removed) < retired.index(leave) for removed in removals))
                self.assertNotIn(leave, nearby())
                self.sample(a)
                self.pump(a)
                self.assertNotIn(root, manager.groups)

    def test_held_prop_pose_is_visible_and_stale_add_is_dropped_after_outfit_change(self):
        from copy import deepcopy
        from fashion_held_props import ROOT, PANEL
        from fashion_protocol import build_set_wire
        from native_buff_protocol import build_buff_add, build_buff_remove
        from role_fashion_projection import _catalog
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2460109, ROOT, invite=False)
        entry = a.c.active[0].entry_skills
        mall = a.c.world_mobs.mall
        garment, action, pose = 5004, 20200958, 401066
        draft = deepcopy(mall.store.state)
        for index, equipped in enumerate((garment, 4615), 1):
            slots = [0] * 35
            slots[_catalog()['fashions'][str(equipped)]['allowed_set_slots'][0]] = equipped
            draft.fashion_owned[equipped] = 0
            draft.fashion_sets[index] = build_set_wire(slots).hex()
        draft.fashion_sets[3] = build_set_wire().hex()
        mall.store._commit(draft)
        mall._restore()

        def wear(index):
            frame = self.owned(a, 0x48a, struct.pack('>BBi', 3, index, 0))
            packets = self.pump(a, a.c.handle_request(0x48a, frame))
            self.assertTrue(any(fixture.op(p) == 0x48b and not int.from_bytes(p[12:16], 'big') for p in packets))

        def use(skill, flow):
            self.sample(a)
            self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            self.now += .9
            self.sample(a)
            self.pump(a)

        wear(1)
        use(ROOT, 91)
        use(action, 92)
        held = entry.state['buffs'][str(actor)][str(pose)]
        expected = build_buff_add(actor, pose, actor, held['serial'], 0, run_forever=True)
        self.assertEqual(bytes.fromhex(held['literal_native_add']), expected)

        self.sample(b, x=10010)
        nearby = self.pump(b)
        self.assertEqual(nearby.count(expected), 1)
        self.assertFalse(any(fixture.op(p) == 0x161 and int.from_bytes(p[24:28], 'big') == PANEL for p in nearby))
        self.assertNotIn(expected, self.pump(b))

        self.sample(b, x=20000)
        self.assertIn(0x583, map(fixture.op, self.pump(b)))
        self.sample(b, x=10010)
        self.assertIn(expected, self.pump(b))

        use(20182906, 93)
        self.sample(b, x=10010)
        self.assertIn(build_buff_remove(actor, pose, held['serial']), self.pump(b))

        wear(2)
        use(ROOT, 94)
        use(20200818, 95)
        self.sample(b, x=10010)
        self.assertTrue(b.c.fashion_youyu.publish_current())
        lease = b.c.fashion_youyu.tx.lease
        pose = 400934
        queued = next(frame for frame in self.peers.poll(lease)
                      if frame.kind == 'buff_add' and frame.buff.id == pose)
        active = entry.state['buffs'][str(actor)][str(pose)]
        self.assertEqual(queued.packet, build_buff_add(actor, pose, actor, active['serial'], 0,
                                                      statuses=((54, 1),), run_forever=True))
        wear(3)
        self.sample(a)
        self.pump(a)
        self.assertFalse(self.peers.send(lease, b.server, queued))
        self.assertNotIn(str(pose), entry.state['buffs'].get(str(actor), {}))

    def test_rest_drag_waits_for_the_casters_live_ground_instead_of_using_map_entry_position(self):
        from copy import deepcopy
        from fashion_rest_drag import ACTIONS
        from native_buff_protocol import build_buff_remove
        from native_items import NormalItem
        from static.travel.position_correction import build_physical_correction
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        find, rest = 20201688, 20201201
        a, b, actor, target = self.duet_pair(2020309, find, invite=False)
        for player, partner in ((a, target), (b, actor)):
            store = player.c.active[2].store
            draft = deepcopy(store.state)
            draft.social['tongxin'] = dict(partner=partner, id=123, created_at=1800000000)
            if player is b:
                draft.items = [NormalItem(2020050, 88, 1, 0, flags=1)]
            store._commit(draft)
            player.c.active[2]._restore()
            player.c.fashion_summons.clock = lambda: self.now
            self.pump(player)

        self.pump(b, b.c.handle_request(0x3e80, use(actor=target)))
        self.assertIn(rest, b.c.profile['_literal_book_skills'])
        b_entry = b.c.active[0].entry_skills
        self.sample(b, x=10200)
        self.pump(b, b.c.handle_request(0x172, cast(target, 0, sid=rest, flow=280)))
        self.now += .9
        self.sample(b, x=10200)
        self.pump(b)
        pose = b_entry.state['buffs'][str(target)]['401278']
        self.sample(a)
        self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=find, flow=281)))
        self.assertIn(build_buff_remove(target, 401278, pose['serial']), self.pump(b))

        def queries():
            return [msg['payload'] for msg in b.sent if msg['type'] == 'npc_height_query'
                    and msg['payload']['points'][0]['key'] == 'rest-drag']

        self.now += 2.001
        self.pump(a)
        self.sample(b, x=10200)
        self.pump(b)
        self.assertEqual(queries(), [])

        self.sample(a, x=10080, y=20020)
        self.pump(a)
        self.pump(b)
        first, = queries()
        self.assertEqual([(p['x'], p['y']) for p in first['points']], [(10080, 20020)])

        self.now += 1.001
        self.pump(a)
        self.sample(b, x=10200)
        self.pump(b)

        def settle(query):
            return b.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(p, ok=True, wire_z=1600, physical_z=3200, z_factor=2) for p in query['points']]))

        self.assertFalse(settle(first))
        self.sample(a, x=10090, y=20030)
        self.pump(a)
        self.pump(b)
        _, current = queries()
        self.assertEqual([(p['x'], p['y']) for p in current['points']], [(10090, 20030)])
        self.assertTrue(settle(current))
        result = self.pump(b)
        self.assertIn(build_physical_correction(target, 10090, 20030, 3200), result)
        _, _, mark, _ = ACTIONS[find]
        self.assertEqual(b_entry.state['buffs'][str(target)][str(mark)]['source'], actor)
        self.assertEqual(self.registry.rest_drags, {})

    def test_held_butterflies_share_return_once_and_clear_without_a_second_visual(self):
        from copy import deepcopy
        import fashion_held_props as held
        from fashion_protocol import build_set_wire
        from fashion_stop_skills import CANCEL
        from native_buff_protocol import build_buff_remove
        from role_fashion_projection import _catalog
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2460109, held.ROOT, invite=False)
        entry = a.c.active[0].entry_skills
        mall = a.c.world_mobs.mall
        garment, action = 4615, 20200818
        outfit = [0] * 35
        outfit[_catalog()['fashions'][str(garment)]['allowed_set_slots'][0]] = garment
        draft = deepcopy(mall.store.state)
        draft.fashion_owned[garment] = 0
        draft.fashion_sets[1] = build_set_wire(outfit).hex()
        mall.store._commit(draft)
        mall._restore()
        equip = self.owned(a, 0x48a, struct.pack('>BBi', 3, 1, 0))
        equipped = self.pump(a, a.c.handle_request(0x48a, equip))
        self.assertTrue(any(fixture.op(p) == 0x48b and not int.from_bytes(p[12:16], 'big')
                            for p in equipped))

        def use(skill, flow):
            self.sample(a)
            packets = self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            packets.extend(self.pump(a))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            return packets

        def receive():
            self.sample(b, x=10010)
            return self.pump(b)

        use(held.ROOT, 274)
        self.now += 1.1
        use(action, 275)
        pose = entry.state['buffs'][str(actor)][str(held.BUTTERFLIES)]
        add = bytes.fromhex(pose['literal_native_add'])
        remove = build_buff_remove(actor, held.BUTTERFLIES, pose['serial'])
        self.assertIn(add, receive())

        returned = use(CANCEL, 276)
        visual, = [packet for packet in returned if fixture.op(packet) == 0x15f
                   and int.from_bytes(packet[12:16], 'big') == held.RETURN
                   and int.from_bytes(packet[35:37], 'big') == 0x101]
        self.assertEqual(receive().count(visual), 1)
        self.assertNotIn(visual, receive())
        self.now += 4.49
        self.sample(a)
        self.pump(a)
        self.assertNotIn(remove, receive())
        self.assertIn(str(held.BUTTERFLIES), entry.state['buffs'][str(actor)])

        self.now += .011
        self.sample(a)
        owner_end, viewer_end = self.pump(a), receive()
        self.assertIn(remove, owner_end)
        self.assertIn(remove, viewer_end)
        for packet in owner_end + viewer_end:
            if fixture.op(packet) == 0x15f:
                self.assertNotIn(int.from_bytes(packet[12:16], 'big'), (held.RETURN, held.CLEAR))

    def test_held_umbrellas_share_the_original_fold_and_retire_the_active_pose(self):
        from copy import deepcopy
        import fashion_held_props as held
        from fashion_protocol import build_set_wire
        from fashion_stop_skills import CANCEL
        from native_buff_protocol import build_buff_remove
        from role_fashion_projection import _catalog
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2460109, held.ROOT, invite=False)
        entry = a.c.active[0].entry_skills
        mall = a.c.world_mobs.mall
        data = held.original()
        cases = [(skill, next(iter(held.UMBRELLAS.intersection(buffs))))
                 for skill, buffs in data['effects'].items() if held.UMBRELLAS.intersection(buffs)]
        self.assertEqual(len(cases), 5)

        def receive(x=10010):
            self.sample(b, x=x)
            return self.pump(b)

        def use(skill, flow):
            self.sample(a)
            packets = self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            packets.extend(self.pump(a))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            return packets

        for index, (skill, pose_id) in enumerate(cases):
            with self.subTest(skill=skill):
                garment = data['garments'][skill]
                outfit = [0] * 35
                outfit[_catalog()['fashions'][str(garment)]['allowed_set_slots'][0]] = garment
                draft = deepcopy(mall.store.state)
                draft.fashion_owned[garment] = 0
                draft.fashion_sets[1] = build_set_wire(outfit).hex()
                mall.store._commit(draft)
                mall._restore()
                request = self.owned(a, 0x48a, struct.pack('>BBi', 3, 1, 0))
                equipped = self.pump(a, a.c.handle_request(0x48a, request))
                self.assertTrue(any(fixture.op(p) == 0x48b and not int.from_bytes(p[12:16], 'big')
                                    for p in equipped))

                flow = 250 + index * 3
                use(held.ROOT, flow)
                self.now += 1.1
                use(skill, flow + 1)
                pose = entry.state['buffs'][str(actor)][str(pose_id)]
                add = bytes.fromhex(pose['literal_native_add'])
                remove = build_buff_remove(actor, pose_id, pose['serial'])
                self.assertIn(add, receive())

                opening = use(CANCEL, flow + 2)
                chant, = [p for p in opening if fixture.op(p) == 0x15f
                          and int.from_bytes(p[12:16], 'big') == held.FOLD_UMBRELLA
                          and int.from_bytes(p[35:37], 'big') == 0x21]
                self.assertEqual(receive().count(chant), 1)
                self.assertNotIn(chant, receive())
                self.now += 4.49
                self.sample(a)
                self.pump(a)
                self.assertNotIn(remove, receive())
                self.now += .011
                self.sample(a)
                self.assertIn(remove, self.pump(a))
                self.assertIn(remove, receive())

    def test_ordinary_idle_slots_reach_visible_roles_and_drop_overwritten_frames(self):
        import fashion_idle_slots as idle
        from skill_protocol import response

        a, b, actor, _ = self.duet_pair(2020010, 20200774, invite=False, extra_books=(2020074,))
        lease = b.c.fashion_youyu.tx.lease

        def put(slots):
            body = struct.pack(f'>{len(slots) + 1}I', len(slots), *slots)
            out = self.pump(a, a.c.handle_request(idle.SET, self.owned(a, idle.SET, body)))
            self.assertIn(response(idle.RESULT, bytes(4)), out)
            self.sample(a)
            self.pump(a)

        def sync_packet(slots):
            return response(idle.SYNC, struct.pack(f'>QI{len(slots)}I', actor, len(slots), *slots))

        put([20200774])
        self.assertIn(sync_packet([20200774]), self.pump(b))
        self.assertNotIn(sync_packet([20200774]), self.pump(b))

        put([20201266, 0])
        queued = next(frame for frame in self.peers.poll(lease) if frame.packet == sync_packet([20201266, 0]))
        put([])
        self.assertFalse(self.peers.send(lease, b.server, queued))
        self.assertIn(sync_packet([0]), self.pump(b))

        self.sample(b, x=20000)
        self.assertIn(0x583, map(fixture.op, self.pump(b)))
        put([20201266])
        self.assertNotIn(sync_packet([20201266]), self.pump(b))
        self.sample(b, x=10010)
        self.assertIn(sync_packet([20201266]), self.pump(b))

    def test_nearby_roles_see_rest_and_elegant_poses_without_getting_exit_permission(self):
        from copy import deepcopy
        from fashion_elegant_idle import LEAVE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2020050, 20201201, invite=False, extra_books=(18070, 2020332, 20200922))
        entry = a.c.active[0].entry_skills
        observer = b.c.active[0].entry_skills
        store = a.c.world_mobs.store
        progress = deepcopy(store.state)
        progress.welfare.update(total=1, series=1, cycle=1)
        store._commit(progress)

        def use(skill, flow, *, observer_x=10010):
            self.sample(a)
            self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            self.now += .9
            self.sample(a)
            self.pump(a)
            self.sample(b, x=observer_x)
            return self.pump(b)

        status = ((59, 1),)
        cases = ((20201201, ((401278, status),)), (202114675, ((310129, status),)),
                 (20201786, ((402189, status), (402224, ()))))
        for index, (skill, poses) in enumerate(cases):
            tracked = use(skill, 101 + index * 2)
            instances = entry.state['buffs'][str(actor)]
            adds = [build_buff_add(actor, pose, actor, instances[str(pose)]['serial'], 0,
                                  statuses=statuses, run_forever=True) for pose, statuses in poses]
            removes = [build_buff_remove(actor, pose, instances[str(pose)]['serial']) for pose, _ in poses]
            for packet in adds:
                self.assertEqual(tracked.count(packet), 1)
            self.assertTrue(entry.handles(LEAVE))
            self.assertFalse(observer.handles(LEAVE))
            self.assertNotIn(0x10cf, map(fixture.op, tracked))

            self.sample(b, x=20000)
            self.assertIn(0x583, map(fixture.op, self.pump(b)))
            self.sample(b, x=10010)
            reentered = self.pump(b)
            self.assertTrue(set(adds).issubset(reentered))

            left = use(LEAVE, 102 + index * 2)
            self.assertTrue(set(removes).issubset(left))
            self.assertFalse(entry.handles(LEAVE))
            self.assertFalse(observer.handles(LEAVE))

        use(20200922, 107, observer_x=20000)
        pose = entry.state['buffs'][str(actor)]['401000']
        self.assertEqual(pose['original_lifetime_literal'], 8000)
        self.now += 2
        self.sample(a)
        self.pump(a)
        self.sample(b, x=10010)
        remaining = round((pose['until'] - self.now) * 1000)
        self.assertGreater(remaining, 0)
        self.assertLess(remaining, 8000)
        seen = self.pump(b)
        self.assertIn(build_buff_add(actor, 401000, actor, pose['serial'], remaining, statuses=status), seen)
        self.assertNotIn(build_buff_add(actor, 401000, actor, pose['serial'], 8000, statuses=status), seen)
        self.assertFalse(observer.handles(LEAVE))

        self.now = pose['until'] + .001
        self.sample(a)
        self.pump(a)
        self.sample(b, x=10010)
        self.assertIn(build_buff_remove(actor, 401000, pose['serial']), self.pump(b))
        self.assertFalse(entry.handles(LEAVE))

    def test_cliff_sit_pose_is_visible_until_the_original_stand_action(self):
        from fashion_cliff_sit import BIND, POSE, SIT, STAND
        from native_buff_protocol import build_buff_add, build_buff_remove
        from test_fashion_youyu_cast import request as cast

        a, b, actor, _ = self.duet_pair(2490864, SIT, invite=False)
        entry = a.c.active[0].entry_skills
        observer = b.c.active[0].entry_skills

        def use(skill, flow):
            self.sample(a)
            packets = self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            for _ in range(4):
                self.now += .9
                self.sample(a)
                packets.extend(self.pump(a))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            return packets

        def receive(x):
            self.sample(b, x=x)
            return self.pump(b)

        sit = use(SIT, 111)
        active = entry.state['buffs'][str(actor)]
        pose = build_buff_add(actor, POSE, actor, active[str(POSE)]['serial'], 0, run_forever=True)
        bind = bytes.fromhex(active[str(BIND)]['literal_native_add'])
        self.assertIn(pose, sit)
        self.assertIn(bind, sit)
        nearby = receive(10010)
        self.assertEqual(nearby.count(pose), 1)
        self.assertNotIn(bind, nearby)
        self.assertTrue(entry.handles(STAND))
        self.assertFalse(observer.handles(STAND))

        self.assertIn(0x583, map(fixture.op, receive(20000)))
        self.assertIn(pose, receive(10010))
        removed = build_buff_remove(actor, POSE, active[str(POSE)]['serial'])
        self.assertIn(removed, use(STAND, 112))
        nearby = receive(10010)
        self.assertIn(removed, nearby)
        self.assertNotIn(pose, nearby)

    def test_five_tang_instruments_share_performances_and_preserve_the_performers_menu(self):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from test_fashion_youyu_cast import request as cast

        cases = (
            (2020043, 20201044, 401110, 20201045, 20201049, 20201058),
            (2020044, 20201059, 401125, 20201060, 20201064, 20201073),
            (2020045, 20201074, 401140, 20201075, 20201079, 20201088),
            (2020046, 20201089, 401155, 20201090, 20201094, 20201103),
            (2020047, 20201104, 401170, 20201105, 20201109, 20201118),
        )
        extras = tuple(case[0] for case in cases[1:])
        a, b, actor, _ = self.duet_pair(cases[0][0], cases[0][1], invite=False, extra_books=extras)
        entry = a.c.active[0].entry_skills
        observer = b.c.active[0].entry_skills

        def use(skill, flow):
            self.sample(a)
            own = self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))
            self.now += 1.1
            self.sample(a)
            own.extend(self.pump(a))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            return own, nearby()

        def nearby(x=10010):
            self.sample(b, x=x)
            return self.pump(b)

        attack = next(s for s, metadata in entry.data['entries'].items()
                      if metadata.get('basic_attack') and entry.handles(s))
        for index, (_, root, pose_id, menu, note, back) in enumerate(cases):
            with self.subTest(root=root):
                flow = 120 + index * 6
                own, viewed = use(root, flow)
                pose = entry.state['buffs'][str(actor)][str(pose_id)]
                add = build_buff_add(actor, pose_id, actor, pose['serial'], 0,
                                     statuses=((54, 1), (12, 1)), run_forever=True)
                pose_removal = build_buff_remove(actor, pose_id, pose['serial'])
                self.assertIn(add, own)
                self.assertEqual(viewed.count(add), 1)
                self.assertIn(build_skill_change(menu, forget=False, source_type=1), own)
                self.assertNotIn(0x10cf, map(fixture.op, viewed))

                use(menu, flow + 1)
                self.assertTrue(entry.handles(note))
                self.assertFalse(observer.handles(note))
                played, heard = use(note, flow + 2)
                song, = [row for row in entry.state['buffs'][str(actor)].values()
                         if row.get('literal_book_source') == note]
                song_packet = bytes.fromhex(song['literal_native_add'])
                song_removal = build_buff_remove(actor, song['id'], song['serial'])
                self.assertIn(song_packet, played)
                self.assertIn(0x583, map(fixture.op, nearby(x=20000)))
                reentered = nearby()
                self.assertEqual(reentered.count(add), 1)
                if song['original_lifetime_literal']:
                    self.assertEqual(song['original_lifetime_literal'], 110000)
                    first_remaining = round((song['until'] - self.now) * 1000)
                    self.assertGreater(first_remaining, 0)
                    self.assertIn(build_buff_add(actor, song['id'], actor, song['serial'], first_remaining), heard)
                    self.now += 2
                    self.sample(a)
                    self.pump(a)
                    nearby(x=20000)
                    remaining = round((song['until'] - self.now) * 1000)
                    self.assertIn(build_buff_add(actor, song['id'], actor, song['serial'], remaining), nearby())
                    self.assertEqual(remaining, first_remaining - 2000)
                    self.now = song['until'] + .001
                    self.sample(a)
                    self.pump(a)
                    expired = nearby()
                    self.assertIn(song_removal, expired)
                    self.assertNotIn(pose_removal, expired)
                else:
                    self.assertIn(song_packet, heard)
                    self.assertIn(song_packet, reentered)
                _, switched = use(note + 1, flow + 3)
                next_song, = [row for row in entry.state['buffs'][str(actor)].values()
                              if row.get('literal_book_source') == note + 1]
                self.assertNotIn(str(song['id']), entry.state['buffs'][str(actor)])
                if not song['original_lifetime_literal']:
                    self.assertIn(song_removal, switched)
                next_removal = build_buff_remove(actor, next_song['id'], next_song['serial'])
                _, restored = use(back, flow + 4)
                self.assertTrue(entry.handles(menu))
                self.assertFalse(observer.handles(menu))
                self.assertNotIn(pose_removal, restored)

                own, viewed = use(attack, flow + 5)
                self.assertTrue({pose_removal, next_removal}.issubset(own))
                self.assertTrue({pose_removal, next_removal}.issubset(viewed))

    def test_prop_stop_chant_is_shared_only_while_the_viewer_sees_the_original_pose(self):
        from fashion_stop_skills import CANCEL
        from native_buff_protocol import build_buff_remove
        from test_fashion_youyu_cast import request as cast

        cases = ((1090115, 20182636, 20182637, 400430, 1.5),
                 (2490713, 20182659, 20182660, 400485, 4.5),
                 (2490829, 20182815, 20182816, 400652, 4.5))
        a, b, actor, _ = self.duet_pair(cases[0][0], cases[0][1], invite=False,
                                       extra_books=tuple(case[0] for case in cases[1:]))
        entry = a.c.active[0].entry_skills
        observer = b.c.active[0].entry_skills

        def nearby(x=10010):
            self.sample(b, x=x)
            return self.pump(b)

        def use(skill, flow):
            self.sample(a)
            return self.pump(a, a.c.handle_request(0x172, cast(actor, 0, sid=skill, flow=flow)))

        for index, (_, root, stop, pose_id, delay) in enumerate(cases):
            with self.subTest(root=root):
                self.now += 1.1
                use(root, 180 + index * 2)
                self.assertTrue(entry.last_result['accepted'], entry.last_result)
                self.pump(a)
                pose = entry.state['buffs'][str(actor)][str(pose_id)]
                add = bytes.fromhex(pose['literal_native_add'])
                remove = build_buff_remove(actor, pose_id, pose['serial'])
                self.assertIn(add, nearby())
                self.assertNotIn(add, nearby())
                self.assertFalse(observer.handles(stop))

                self.now += 1.1
                self.sample(a)
                self.pump(a)
                self.sample(b, x=10010)
                self.pump(b)
                opening = use(CANCEL, 181 + index * 2) + self.pump(a)
                chant, = [p for p in opening if fixture.op(p) == 0x15f
                          and int.from_bytes(p[12:16], 'big') == stop
                          and int.from_bytes(p[35:37], 'big') == 0x21]
                if index == 1:
                    lease = b.c.fashion_youyu.tx.lease
                    self.assertIn(chant, [frame.packet for frame in self.peers.visual_cues.get(lease.token, ())])
                    self.assertNotIn(chant, nearby(x=20000))
                    self.assertIn(add, nearby())
                    self.assertNotIn(chant, nearby())
                else:
                    heard = nearby()
                    self.assertEqual(heard.count(chant), 1)
                    self.assertNotIn(remove, heard)
                    self.assertNotIn(chant, nearby())
                self.now += delay - .01
                self.sample(a)
                self.pump(a)
                self.assertNotIn(remove, nearby())
                self.now += .011
                self.sample(a)
                self.assertIn(remove, self.pump(a))
                self.assertIn(remove, nearby())
                self.assertFalse(observer.handles(stop))

    def test_rabbit_books_join_relink_and_restore_speed_through_actual_sockets(self):
        from copy import deepcopy
        from fashion_follow_variants import RABBIT
        import fashion_youyu_protocol as duet
        from native_items import NormalItem
        from native_career_speed_owner import KEY
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        def op(packet):return int.from_bytes(packet[4:8],'big')

        second,third=self.f.create(0),self.f.create(1)
        head,front,tail=players=tuple(self.fresh() for _ in range(3))
        for player,role in zip(players,(head.c.roles.roles[0],second,third),strict=True):
            self.ready(player,role)
            entry=player.c.active[0].entry_skills
            entry.clock=lambda:self.now
            mall=player.c.world_mobs.mall
            draft=deepcopy(mall.store.state)
            draft.items=[NormalItem(2020095,88,1,0,flags=1)]
            mall.store._commit(draft);mall._restore()
            self.sample(player,follow_mode='old')
            self.assertIn(0x187,[op(p) for p in self.pump(player,player.c.handle_request(0x3e80,use(actor=entry.actor)))])
            self.assertEqual(set(player.c.profile['_literal_book_skills']),{RABBIT.solo,RABBIT.join,RABBIT.leave})

        def actor(player):return player.c.role['actor_id']
        def send(player,skill,flow,*,target=0):
            return player.c.handle_request(0x172,cast(actor(player),target,sid=skill,flow=flow))
        def buffs(player):
            entry=player.c.active[0].entry_skills
            return (entry.state or {}).get('buffs',{}).get(str(entry.actor),{})
        def speed(player):
            entry=player.c.active[0].entry_skills
            return entry.state['status'][KEY]['effective']

        positions=(10000,10040,10135)
        modes=('old','old','new')
        def tick(count):
            out=[[] for _ in players]
            for _ in range(count):
                for player,x,mode,packets in zip(players,positions,modes,out,strict=True):
                    self.sample(player,x=x,follow_mode=mode)
                    packets.extend(self.pump(player))
            return out

        def accept(source,target):
            raw=self.owned(source,duet.INVITE,duet.payload(duet.INVITE,17,actor(target),RABBIT.join))
            self.assertEqual(source.c.handle_request(duet.INVITE,raw),[])
            self.assertIn(duet.INVITED,map(op,self.pump(target)))
            raw=self.owned(target,duet.ANSWER,duet.payload(duet.ANSWER,0,actor(source),RABBIT.join,0))
            self.assertEqual(target.c.handle_request(duet.ANSWER,raw),[])
            self.assertIn(duet.RESULT,map(op,self.pump(source)))

        tick(3)
        base={actor(p):self.peers._view(p.c.fashion_youyu.tx.lease).speed_info[:2] for p in players}
        self.assertIn(0x17d,map(op,send(front,RABBIT.join,51,target=actor(head))))
        self.assertIn(0x15f,map(op,self.pump(head,send(head,RABBIT.solo,52))))
        tick(3)
        self.assertIn(str(RABBIT.solo_pose),buffs(head))
        accept(front,head)
        self.assertEqual(send(front,RABBIT.join,53,target=actor(head)),[])
        joined=tick(8)
        self.assertIn(duet.FOLLOW_MODIFY,map(op,joined[1]))
        self.assertNotIn(str(RABBIT.solo_pose),buffs(head))
        self.assertEqual(buffs(front)[str(RABBIT.link)]['source'],actor(head))
        self.assertEqual(buffs(head)[str(RABBIT.leader_pose)]['source'],actor(front))
        for player in (head,front):
            self.assertEqual(speed(player),tuple(max(0,v-360) for v in base[actor(player)]))

        accept(tail,front)
        self.assertEqual(send(tail,RABBIT.join,54,target=actor(front)),[])
        joined=tick(8)
        self.assertIn(duet.FOLLOW_ALL,map(op,joined[2]))
        self.assertEqual(buffs(tail)[str(RABBIT.link)]['source'],actor(front))
        groups=self.casts.transactions.groups
        before=groups.current(head.c.fashion_youyu.tx.lease)
        self.assertEqual((before.join,tuple(m.lease.actor for m in before.members)),(RABBIT.join,tuple(map(actor,players))))
        self.assertEqual(send(front,RABBIT.leave,55),[])
        left=tick(8)
        after=groups.current(head.c.fashion_youyu.tx.lease)
        self.assertEqual((after.token,after.version,tuple(m.lease.actor for m in after.members)),
                         (before.token,before.version+1,(actor(head),actor(tail))))
        self.assertEqual(buffs(tail)[str(RABBIT.link)]['source'],actor(head))
        self.assertEqual(speed(front),base[actor(front)])
        self.assertFalse(set(map(str,RABBIT.buffs))&buffs(front).keys())
        self.assertTrue(any(op(p)==duet.FOLLOW_MODIFY and
                            struct.unpack_from('>QQiiB',p,12)==(actor(head),actor(front),0,60,duet.REMOVE)
                            for p in left[0]))

        self.assertEqual(send(tail,RABBIT.leave,56),[])
        tick(8)
        self.assertFalse(groups.active)
        for player in players:
            self.assertEqual(speed(player),base[actor(player)])
            self.assertFalse(set(map(str,RABBIT.buffs))&buffs(player).keys())
        self.now+=1
        tick(3)
        self.assertFalse(groups.retirements)

    def test_wood_train_join_append_and_restore_tail_through_actual_sockets(self):
        from copy import deepcopy
        from fashion_protocol import build_set_wire
        from fashion_shangwan import ROOT, TRAIN_JOIN, TRAIN_LEAVE
        from fashion_youyu_protocol import FOLLOW_ALL, FOLLOW_MODIFY, ADD, REMOVE
        from native_buff_protocol import build_buff_add
        from native_items import NormalItem
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        second,third,fourth=self.f.create(0),self.f.create(1),self.f.create(2)
        head,rider,tail,rear=(self.fresh() for _ in range(4))
        players=(head,rider,tail,rear)
        positions=(10000,10101,10300,10380)
        modes=('old','new','old','new')
        for player,role in zip(players,(head.c.roles.roles[0],second,third,fourth),strict=True):
            self.ready(player,role)
            player.c.active[0].entry_skills.clock=lambda:self.now
        ids=tuple(player.c.role['actor_id'] for player in players)

        def tick(count=1):
            received=[[] for _ in players]
            for _ in range(count):
                for i,(player,x,mode) in enumerate(zip(players,positions,modes,strict=True)):
                    self.sample(player,x=x,follow_mode=mode)
                    received[i].extend(self.pump(player))
            return received

        def op(packet):return struct.unpack_from('>I',packet,4)[0]
        def send(player,skill,target=0,flow=71):
            return player.c.handle_request(0x172,cast(player.c.role['actor_id'],target,sid=skill,flow=flow))
        def own(player):
            e=player.c.active[0].entry_skills
            return e.state['buffs'].get(str(e.actor),{})
        def speed(player):
            return self.peers._view(player.c.fashion_youyu.tx.lease).speed_info[:2]
        def wear(player,index):
            request=self.owned(player,0x48a,struct.pack('>BBi',3,index,0))
            self.assertTrue(any(op(reply)==0x48b and not int.from_bytes(reply[12:16],'big')
                                for reply in self.pump(player,player.c.handle_request(0x48a,request))))

        for player in players:
            mall=player.c.world_mobs.mall
            draft=deepcopy(mall.store.state)
            draft.items=[NormalItem(ROOT,88,1,0,flags=1)]
            draft.fashion_owned[5559]=0
            outfit=[0]*35;outfit[12]=5559
            draft.fashion_sets[1]=build_set_wire(outfit).hex()
            draft.fashion_sets[2]=build_set_wire([0]*35).hex()
            mall.store._commit(draft);mall._restore()
            self.sample(player,follow_mode='old')
            self.assertIn(0x187,map(op,self.pump(player,player.c.handle_request(0x3e80,use(actor=player.c.role['actor_id'])))))
            wear(player,1)
        tick(3)
        base_head,base_rider,base_tail,base_rear=map(speed,players)
        self.assertIn(0x15f,map(op,self.pump(head,send(head,ROOT))))
        tick(3)
        self.assertIn(0x17d,map(op,send(rider,TRAIN_JOIN,ids[0])))
        positions=(10000,10080,10300,10380)
        tick(2)
        self.assertEqual(send(rider,TRAIN_JOIN,ids[0]),[],rider.c.active[0].entry_skills.last_result)
        first=tick(8)
        self.assertTrue(rider.c.active[0].entry_skills.last_result['accepted'],rider.c.active[0].entry_skills.last_result)
        self.assertEqual(own(rider)['401827']['source'],ids[0]);self.assertEqual(own(head)['401826']['source'],ids[1])
        self.assertEqual(own(rider)['1007']['source'],ids[0]);self.assertNotIn('401828',own(head))
        gaze=build_buff_add(ids[1],1007,ids[0],own(rider)['1007']['serial'],0,statuses=((25,1),),run_forever=True)
        self.assertIn(gaze,first[1])
        self.assertEqual(speed(rider),(base_rider[0]+500,max(0,base_rider[1]-720)))
        self.assertIn(FOLLOW_MODIFY,map(op,first[0]));self.assertIn(FOLLOW_ALL,map(op,first[1]))
        self.assertIn(0x17d,map(op,send(tail,TRAIN_JOIN,ids[0],flow=72)))
        self.assertEqual(send(tail,TRAIN_JOIN,ids[1],flow=72),[],tail.c.active[0].entry_skills.last_result)
        joined=tick(8)
        self.assertTrue(tail.c.active[0].entry_skills.last_result['accepted'],tail.c.active[0].entry_skills.last_result)
        self.assertEqual(own(tail)['401827']['source'],ids[1]);self.assertNotIn('401828',own(rider))
        links=[struct.unpack_from('>QQiiB',p,12) for p in joined[0] if op(p)==FOLLOW_MODIFY]
        self.assertEqual(links,[(ids[0],ids[2],0,60,ADD)])

        self.assertEqual(send(tail,TRAIN_LEAVE,flow=73),[],tail.c.active[0].entry_skills.last_result)
        left=tick(8)
        self.assertNotIn('1007',own(tail));self.assertNotIn('401826',own(rider))
        self.assertEqual(speed(tail),base_tail)
        self.assertEqual(own(rider)['401828']['source'],ids[0])
        self.assertEqual([struct.unpack_from('>QQiiB',p,12) for p in left[0] if op(p)==FOLLOW_MODIFY],
                         [(ids[0],ids[2],0,60,REMOVE)])
        self.assertEqual(send(rider,TRAIN_LEAVE,flow=74),[],rider.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertIn('401824',own(head));self.assertEqual(own(head)['401828']['source'],ids[0])
        self.assertNotIn('401825',own(head));self.assertNotIn('401827',own(rider))
        self.assertEqual(speed(rider),base_rider)
        self.assertEqual(self.casts.transactions.groups.active,{})

        self.now+=1.1
        tick(3)
        self.assertEqual(send(rider,TRAIN_JOIN,ids[0],flow=75),[],rider.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertEqual(send(tail,TRAIN_JOIN,ids[1],flow=76),[],tail.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertEqual(send(rear,TRAIN_JOIN,ids[2],flow=77),[],rear.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertEqual(own(rear)['401827']['source'],ids[2])
        prefix_link = own(rider)['401827'].copy()
        head_speed = speed(head)
        self.assertEqual(send(tail,TRAIN_LEAVE,flow=78),[],tail.c.active[0].entry_skills.last_result)
        split=tick(8)
        groups=self.casts.transactions.groups
        group=groups.current(head.c.fashion_youyu.tx.lease)
        self.assertEqual(tuple(member.lease.actor for member in group.members),ids[:2])
        self.assertEqual(own(rider)['401827'],prefix_link)
        self.assertEqual(own(rider)['401828']['source'],ids[0])
        self.assertEqual(own(rider)['2102174']['source'],ids[0])
        self.assertEqual(speed(head),head_speed)
        self.assertEqual((speed(tail),speed(rear)),(base_tail,base_rear))
        self.assertTrue({'401823','401827','1007'}.isdisjoint(own(rear)))
        self.assertEqual(groups.retirements,{})
        for frames in split[:2]:
            self.assertEqual([struct.unpack_from('>QQiiB',p,12) for p in frames if op(p)==FOLLOW_MODIFY],
                             [(ids[0],ids[3],0,60,REMOVE),(ids[0],ids[2],0,60,REMOVE)])
        samples=[p for p in split[1] if op(p)==FOLLOW_ALL]
        self.assertEqual(len(samples),1)
        self.assertEqual(struct.unpack_from('>i',samples[0],12)[0],2)

        self.now+=1.1
        tick(3)
        self.assertEqual(send(rear,TRAIN_JOIN,ids[1],flow=79),[],rear.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertEqual(own(rear)['401827']['source'],ids[1])
        self.assertEqual(send(rider,TRAIN_LEAVE,flow=80),[],rider.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertIn('401824',own(head))
        self.assertEqual(own(head)['401828']['source'],ids[0])
        self.assertEqual((speed(rider),speed(rear)),(base_rider,base_rear))
        self.assertEqual(groups.active,{})
        self.assertEqual(groups.retirements,{})

        self.assertEqual(send(rider,TRAIN_JOIN,ids[0],flow=81),[],rider.c.active[0].entry_skills.last_result)
        tick(8)
        self.assertIn('401827',own(rider))
        wear(rider,2)
        switched=tick(8)
        self.assertTrue({'401823','401827','1007'}.isdisjoint(own(rider)))
        self.assertTrue({'401825','401826','2102175'}.isdisjoint(own(head)))
        self.assertEqual((speed(head),speed(rider)),(base_head,base_rider))
        self.assertEqual(self.casts.transactions.groups.active,{})
        self.assertEqual([struct.unpack_from('>QQiiB',p,12) for p in switched[0] if op(p)==FOLLOW_MODIFY],
                         [(ids[0],ids[0],0,60,REMOVE)])
        self.assertIn(0x17d,map(op,send(rider,TRAIN_JOIN,ids[0],flow=82)))

    def test_wood_train_death_releases_follow_and_speed_without_a_position_sample(self):
        from copy import deepcopy
        from fashion_protocol import build_set_wire
        from fashion_shangwan import ROOT, TRAIN_JOIN
        from fashion_youyu_protocol import REMOVE, follow_modify
        from native_buff_protocol import build_buff_remove
        from native_career_speed_owner import decode as decode_speed
        from native_items import NormalItem
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        second = self.f.create(0)
        head, rider = self.fresh(), self.fresh()
        self.ready(head, head.c.roles.roles[0])
        self.ready(rider, second)
        actor, target = head.c.role['actor_id'], rider.c.role['actor_id']
        outfit = [0] * 35
        outfit[12] = 5559
        for player in (head, rider):
            player.c.active[0].entry_skills.clock = lambda: self.now
            mall = player.c.world_mobs.mall
            draft = deepcopy(mall.store.state)
            draft.items = [NormalItem(ROOT, 88, 1, 0, flags=1)]
            draft.fashion_owned[5559] = 0
            draft.fashion_sets[1] = build_set_wire(outfit).hex()
            mall.store._commit(draft)
            mall._restore()
            self.sample(player, follow_mode='old')
            learned = player.c.handle_request(0x3e80, use(actor=player.c.role['actor_id']))
            self.assertTrue(any(p[4:8] == b'\0\0\x01\x87' for p in self.pump(player, learned)))
            wear = self.owned(player, 0x48a, struct.pack('>BBi', 3, 1, 0))
            self.pump(player, player.c.handle_request(0x48a, wear))

        def tick(count):
            for _ in range(count):
                self.sample(head, follow_mode='old')
                self.sample(rider, x=10080, follow_mode='new')
                self.pump(head)
                self.pump(rider)

        tick(3)
        first, second = head.c.fashion_youyu, rider.c.fashion_youyu
        base = self.peers._view(second.tx.lease).speed_info[:2]
        self.pump(head, head.c.handle_request(0x172, cast(actor, 0, sid=ROOT)))
        tick(3)
        self.assertEqual(rider.c.handle_request(0x172, cast(target, actor, sid=TRAIN_JOIN)), [])
        tick(8)
        group = self.casts.transactions.groups.current(second.tx.lease)
        self.assertEqual(tuple(m.lease.actor for m in group.members), (actor, target))
        self.assertEqual((first.follow_state.mode, second.follow_state.mode), ('old', 'new'))
        self.assertGreater(self.peers._view(second.tx.lease).speed_info[0], base[0])
        own_rows = second.entry.state['buffs'][str(target)]
        removed = [build_buff_remove(target, bid, own_rows[str(bid)]['serial'])
                   for bid in (401823, 401827, 1007)]
        detach = follow_modify(actor, actor, REMOVE, knot_x=0, knot_y=60, x=0, y=0, direction=0.)

        self.now += 2
        store = second.host.store
        draft = deepcopy(store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        store._commit(draft)
        dead_replies = self.pump(rider)
        for packet in removed:
            self.assertIn(packet, dead_replies)
        self.assertEqual(dead_replies.count(detach), 1)
        speeds = [decode_speed(p) for p in dead_replies if p[4:8] == b'\0\0\x0d\xa3']
        self.assertEqual([(p['walk'], p['back']) for p in speeds], [base])
        self.assertIsNone(second.follow_state)
        self.assertNotIn(detach, self.pump(rider))

        self.sample(head, follow_mode='old')
        self.assertEqual(self.pump(head).count(detach), 1)
        self.assertIsNone(first.follow_state)
        self.assertEqual(self.casts.transactions.groups.retirements, {})

    def test_cat_cart_ground_guest_uses_original_handshake_and_exact_mount_lifetime(self):
        from copy import deepcopy
        import fashion_ground_passenger as ground
        from fashion_lotus_aircraft import GETOFF_REQUEST, SYNC_GETON, SYNC_GETOFF, board, getoff
        from fashion_protocol import build_set_wire
        from fashion_shangwan import ROOT
        from native_items import NormalItem
        from native_mount_status import FASHION_RIDE
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        second=self.f.create(0)
        driver,guest=self.fresh(),self.fresh()
        self.ready(driver)
        self.ready(guest,second)
        for player in (driver,guest):
            player.c.active[0].entry_skills.clock=lambda:self.now
        rider_id=guest.c.role['actor_id']
        driver_id=driver.c.role['actor_id']
        mount=driver.c.active[0].entry_skills
        identities=struct.pack('>QQ',rider_id,driver_id)
        active=self.registry.ground_passengers

        def send(player,mid,body):
            return self.pump(player,player.c.handle_request(mid,self.owned(player,mid,body)))

        def messages(frames,mid):
            return [p for p in frames if int.from_bytes(p[4:8],'big') == mid]

        def decode(packet):
            cpu=CPU(packet[12:])
            cpu.reg.update(rdx=int.from_bytes(packet[4:8],'big'),r8=STREAM)
            self.assertEqual(cpu.run(0x3C010F0),(0,len(packet)-12))
            return cpu

        mall=driver.c.world_mobs.mall
        draft=deepcopy(mall.store.state)
        draft.items=[NormalItem(ROOT,88,1,0,flags=1)]
        draft.fashion_owned[5780]=0
        outfit=[0]*35
        outfit[12]=5780
        draft.fashion_sets[1]=build_set_wire(outfit).hex()
        draft.fashion_sets[2]=build_set_wire([0]*35).hex()
        mall.store._commit(draft)
        mall._restore()
        self.sample(driver)
        self.sample(guest,x=10080)
        self.pump(driver,driver.c.handle_request(0x3e80,use(actor=driver_id)))
        self.assertTrue(messages(send(driver,0x48a,struct.pack('>BBi',3,1,0)),0x48b))
        mount_packets=self.pump(driver,driver.c.handle_request(0x172,cast(driver_id,0,sid=ROOT,flow=71)))
        self.assertTrue(messages(mount_packets,0x161),mount.last_result)
        mount_pair=mount.state['status'][FASHION_RIDE]
        self.pump(driver)
        self.pump(guest)

        from native_purchase_store import commit_family_saves,purchase_save_guard
        driver_store,guest_store=driver.c.active[2].store,guest.c.active[2].store
        driver_state,guest_state=deepcopy(driver_store.state),deepcopy(guest_store.state)
        relation_id=0x7100000000000001
        driver_state.social['tongxin']=dict(partner=rider_id,id=relation_id,created_at=1)
        guest_state.social['tongxin']=dict(partner=driver_id,id=relation_id,created_at=1)
        with purchase_save_guard:
            commit_family_saves(driver_store.path.resolve().parent,
                                [(driver_store,driver_state),(guest_store,guest_state)])

        def boarding_count(store):
            return store.state.achievements.get('counters',{}).get('6634',0)

        def prepare():
            invite=struct.pack('>Qii',rider_id,1,0)
            self.assertEqual(send(driver,ground.INVITE,invite),[])
            invitation,=messages(self.pump(guest),ground.ASK)
            original=decode(invitation)
            self.assertEqual((original.read(OUTPUT,8),original.read(OUTPUT+40,4),original.read(OUTPUT+44,8)),
                             (driver_id,1,rider_id))
            self.assertFalse(messages(self.pump(guest),ground.ASK))
            prepared,=messages(send(guest,ground.ANSWER,identities+b'\x01'),ground.PREPARE)
            original=decode(prepared)
            self.assertEqual((original.read(OUTPUT,8),original.read(OUTPUT+8,4),original.read(OUTPUT+12,8)),
                             (rider_id,1,driver_id))
            self.assertIn(prepared,self.pump(driver))
            self.assertEqual(active.rides[driver.c.team.lease.token].phase,'prepared')

        prepare()
        self.assertTrue(messages(send(driver,ground.CONFIRM,identities+struct.pack('>i',1)),ground.ERROR))
        approach,=messages(send(guest,ground.APPROACH,identities+bytes(4)),ground.APPROACH_SYNC)
        decode(approach)
        self.assertIn(approach,self.pump(driver))
        self.assertEqual(send(guest,ground.CONFIRM,identities+struct.pack('>i',1)),[])
        self.assertFalse(messages(self.pump(guest),SYNC_GETON))
        self.assertEqual((boarding_count(driver_store),boarding_count(guest_store)),(0,0))
        from unittest.mock import patch
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('fixture journal failed')):
            failed=self.pump(driver)
        self.assertFalse(messages(failed,SYNC_GETON))
        self.assertTrue(messages(failed,ground.CANCEL_SYNC))
        self.assertTrue(messages(self.pump(guest),ground.CANCEL_SYNC))
        self.assertFalse(active.rides)
        self.assertEqual((boarding_count(driver_store),boarding_count(guest_store)),(0,0))
        prepare()
        self.assertEqual(send(guest,ground.CONFIRM,identities+struct.pack('>i',1)),[])
        self.assertFalse(messages(self.pump(guest),SYNC_GETON))
        expected=board(driver_id,rider_id,vehicle=5,seat=1)
        for player in (driver,guest):
            packet,=messages(self.pump(player),SYNC_GETON)
            self.assertEqual(packet,expected)
            original=decode(packet)
            self.assertEqual((original.read(OUTPUT,4),original.read(OUTPUT+4,8),original.read(OUTPUT+13,8),
                              original.read(OUTPUT+0xd5,4)),(5,driver_id,rider_id,1))
        self.assertEqual((boarding_count(driver_store),boarding_count(guest_store)),(1,1))
        from achievement_protocol import build_requirement_value
        from native_purchase_store import PurchaseStore
        for player,store in ((driver,driver_store),(guest,guest_store)):
            packets=player.c.achievements.sync(force=True)
            self.assertIn(build_requirement_value(6634,1),packets)
            refreshed=set()
            for packet in packets:
                if int.from_bytes(packet[4:8],'big')==0x1d79:
                    count,=struct.unpack_from('>i',packet,12)
                    refreshed.update(struct.unpack_from(f'>{count}I',packet,16))
            self.assertIn(6634,refreshed)
            reloaded=PurchaseStore(store.path,store.actor,store.policies)
            self.assertEqual(reloaded.state.achievements['counters']['6634'],1)
        self.pump(driver)
        self.pump(guest)
        self.assertEqual((boarding_count(driver_store),boarding_count(guest_store)),(1,1))
        self.assertEqual(mount.state['status'][FASHION_RIDE],mount_pair)

        left=getoff(driver_id,rider_id,vehicle=5)
        self.assertEqual(messages(send(guest,GETOFF_REQUEST,b'\x00'),SYNC_GETOFF),[left])
        self.assertEqual(messages(self.pump(driver),SYNC_GETOFF),[left])
        decode(left)
        self.assertFalse(active.rides)
        self.assertEqual(mount.state['status'][FASHION_RIDE],mount_pair)

        prepare()
        self.assertEqual(send(guest,ground.CONFIRM,identities+struct.pack('>i',1)),[])
        self.assertTrue(messages(send(driver,0x48a,struct.pack('>BBi',3,2,0)),0x48b))
        for player in (driver,guest):
            frames=self.pump(player)
            self.assertFalse(messages(frames,SYNC_GETON))
            cancelled,=messages(frames,ground.CANCEL_SYNC)
            decode(cancelled)
        self.assertFalse(active.rides)
        self.assertNotIn(FASHION_RIDE,mount.state['status'])

    def test_laiyi_learns_in_actual_coordinator_and_runs_through_both_socket_replies(self):
        from fashion_youyu_peers import LAIYI
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020002,LAIYI)
        request=cast(actor,target,sid=LAIYI)
        self.assertEqual(a.c.handle_request(0x172,request),[],a.c.active[0].entry_skills.last_result)
        received=self.duet_packets(a,b)
        for packets in received:
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==LAIYI]
            self.assertEqual(phases,[(LAIYI,actor,0,1,target,71,1),(LAIYI,actor,0,1,target,71,0x101)],
                             (a.c.active[0].entry_skills.last_result,[[p[4:8].hex() for p in batch]for batch in received]))

    def test_carry_uses_reciprocal_original_poses_and_only_carrier_can_release(self):
        import fashion_carry as carry
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_career_speed_owner import decode as decode_speed
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(20160018,carry.ROOT)
        owners=(a.c.fashion_youyu,b.c.fashion_youyu)
        base=self.peers._view(owners[0].tx.lease).speed_info[:2]
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=carry.ROOT)),[],owners[0].entry.last_result)
        batches=self.duet_packets(a,b)
        effects=[]
        for owner,own,other,bid in zip(owners,(actor,target),(target,actor),(300014,300015)):
            rows=owner.entry.state['buffs'][str(own)]
            self.assertEqual(set(map(int,rows)),{carry.GATE,bid},owners[0].entry.last_result)
            for num in (carry.GATE,bid):
                row=rows[str(num)]
                self.assertEqual(row['source'],other)
                effects.append((own,num,other,row['serial']))
        reduced=tuple(max(0,v-395)for v in base)
        self.assertEqual(self.peers._view(owners[0].tx.lease).speed_info[:2],reduced)
        for batch in batches:
            actual=[decode_speed(p) for p in batch if fixture.op(p)==0xda3 and len(p)==32 and p[22]==11
                    and int.from_bytes(p[12:20],'big')==actor]
            self.assertTrue(any((row['walk'],row['back'])==reduced for row in actual))
            for own,bid,other,serial in effects:
                self.assertIn(build_buff_add(own,bid,other,serial,0,run_forever=True,
                    statuses=carry.STATUSES if bid in carry.POSES else ()),batch)
            phases=[struct.unpack_from('>IQQBQHH',p,12)for p in batch
                    if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==carry.ROOT]
            self.assertEqual(phases,[(carry.ROOT,actor,0,1,target,71,1),(carry.ROOT,actor,0,1,target,71,0x101)])
        self.assertTrue(owners[0].entry.handles(carry.RELEASE))
        self.assertFalse(owners[1].entry.handles(carry.RELEASE))
        rejected=b.c.handle_request(0x172,cast(target,0,sid=carry.RELEASE,flow=72))
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in rejected],[0x17d])

        from native_raid_actor_protocol import build_move
        carrier_view=self.peers._view(owners[0].tx.lease)
        speed=carrier_view.speed
        direction=carrier_view.direction
        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40002,float(speed),600.,-200.,-1000.))
        self.pump(a)
        rise=build_move(actor,((10000,20000,1500,0),(10100,20000,1700,0)),direction,
                        speed=speed,air=(4,speed,300,100,500))
        self.assertEqual(self.pump(b).count(rise),1)
        self.sample(a,x=10200,z=3200,air=True,air_motion=(0x40003,float(speed),-400.,0.,-2000.))
        self.pump(a)
        slide=build_move(actor,((10100,20000,1700,0),(10200,20000,1600,0)),direction,
                         speed=speed,air=(1,speed,200,0,1000))
        self.assertEqual(self.pump(b).count(slide),1)
        self.sample(a,x=10300,air=False)
        self.pump(a)
        landed=build_move(actor,((10200,20000,1600,0),(10300,20000,1500,0)),direction,speed=speed)
        self.assertEqual(self.pump(b).count(landed),1)
        self.sample(a)
        self.pump(a)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,0,sid=carry.RELEASE,flow=73)),[])
        for batch in self.duet_packets(a,b):
            actual=[decode_speed(p) for p in batch if fixture.op(p)==0xda3 and len(p)==32 and p[22]==11
                    and int.from_bytes(p[12:20],'big')==actor]
            self.assertTrue(any((row['walk'],row['back'])==base for row in actual))
            for own,bid,_,serial in effects:self.assertIn(build_buff_remove(own,bid,serial),batch)
        for owner in owners:
            self.assertFalse(carry.member(owner.entry.state,owner.entry.actor))
            self.assertFalse(owner.entry.handles(carry.RELEASE))
        self.assertEqual(self.peers._view(owners[0].tx.lease).speed_info[:2],base)

    def test_carry_waits_for_valid_air_motion_and_revalidates_queued_frames(self):
        import fashion_carry as carry
        from fashion_youyu_peers import Packet as PeerPacket
        from native_raid_actor_protocol import build_move,build_stop
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(20160018,carry.ROOT)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=carry.ROOT)),[])
        self.duet_packets(a,b)
        owner=a.c.fashion_youyu;watcher=b.c.fashion_youyu
        view=self.peers._view(owner.tx.lease)
        origin=(10000,20000,1500,0);top=(10100,20000,1700,0)
        def movement(batch):
            return [p for p in batch if fixture.op(p)==7 and struct.unpack_from('>Q',p,12)[0]==actor]

        for native_air,motion in ((None,None),(True,None),(True,(0x40002,-1.,600.,-200.,-1000.))):
            with self.subTest(air=native_air,motion=motion):
                self.sample(a,x=10020,z=3200,air=native_air,air_motion=motion)
                self.pump(a)
                self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40002,float(view.speed),600.,-200.,-1000.))
        self.pump(a)
        rise=build_move(actor,(origin,top),view.direction,speed=view.speed,air=(4,view.speed,300,100,500))
        self.assertEqual(movement(self.pump(b)),[rise])
        self.sample(a,x=10200,z=3200,air=True)
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10200,z=3200)
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[])

        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40003,float(view.speed),-400.,0.,-2000.))
        owner.publish_current();watcher.publish_current()
        delayed,=(frame for frame in self.peers.poll(watcher.tx.lease) if frame.kind=='move')
        slide=build_move(actor,(top,top),view.direction,speed=view.speed,air=(1,view.speed,200,0,1000))
        self.assertEqual(delayed.packet,slide)
        self.sample(a,x=10100,z=3400,air=True)
        owner.publish_current()
        self.assertEqual(self.pump(b,[PeerPacket(delayed)]),[])
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40003,float(view.speed),-400.,0.,-2000.))
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[slide])
        self.sample(a,x=10100,z=3400,air=False)
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[build_stop(actor,top,view.direction)])
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10200,air=False)
        owner.publish_current();watcher.publish_current()
        delayed,=(frame for frame in self.peers.poll(watcher.tx.lease) if frame.kind=='move')
        self.sample(a,x=10200)
        owner.publish_current()
        self.assertEqual(self.pump(b,[PeerPacket(delayed)]),[])
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10200,air=False)
        self.pump(a)
        ground=build_move(actor,(top,(10200,20000,1500,0)),view.direction,speed=view.speed)
        self.assertEqual(movement(self.pump(b)),[ground])

    def test_carry_reversed_models_retire_carrier_when_passenger_leaves_scene(self):
        import fashion_carry as carry
        from native_buff_protocol import build_buff_remove
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(20160018,carry.ROOT,models=(2,0))
        owner=b.c.fashion_youyu;base=self.peers._view(owner.tx.lease).speed_info[:2]
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=carry.ROOT)),[])
        self.duet_packets(a,b)
        rows=owner.entry.state['buffs'].get(str(target),{})
        self.assertEqual(set(map(int,rows)),{carry.GATE,400064},a.c.fashion_youyu.entry.last_result)
        self.assertTrue(owner.entry.handles(carry.RELEASE))
        self.assertNotIn(carry.ROOT,b.c.profile['skills'])
        removed=[build_buff_remove(target,row['id'],row['serial']) for row in rows.values()]
        a.c.transfer_scene(route(39)['location'],prepare=False)
        outbound=self.pump(b)
        for packet in removed:self.assertIn(packet,outbound)
        self.assertFalse(carry.member(owner.entry.state,target))
        self.assertFalse(owner.entry.handles(carry.RELEASE))
        self.assertEqual(self.peers._view(owner.tx.lease).speed_info[:2],base)

    def test_carry_restores_carrier_speed_when_passenger_dies(self):
        self.assert_carry_clears_on_death(passenger_dies=True)

    def test_carry_restores_carrier_speed_when_carrier_dies(self):
        self.assert_carry_clears_on_death(passenger_dies=False)

    def assert_carry_clears_on_death(self, *, passenger_dies):
        from copy import deepcopy
        import fashion_carry as carry
        from native_buff_protocol import build_buff_remove
        from native_career_speed_owner import decode as decode_speed
        from test_fashion_youyu_cast import request as cast

        a, b, actor, target = self.duet_pair(20160018, carry.ROOT)
        carrier, passenger = a.c.fashion_youyu, b.c.fashion_youyu
        base = self.peers._view(carrier.tx.lease).speed_info[:2]
        self.assertEqual(a.c.handle_request(0x172, cast(actor, target, sid=carry.ROOT)), [])
        self.duet_packets(a, b)
        removals = [tuple(build_buff_remove(owner.entry.actor, row['id'], row['serial'])
                          for row in owner.entry.state['buffs'][str(owner.entry.actor)].values())
                    for owner in (carrier, passenger)]
        self.assertEqual(self.peers._view(carrier.tx.lease).speed_info[0], base[0] - 395)
        self.now += 2
        injured, survivor = (b, a) if passenger_dies else (a, b)
        store = injured.c.fashion_youyu.host.store
        draft = deepcopy(store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        store._commit(draft)

        injured_replies = self.pump(injured)
        survivor_replies = self.pump(survivor)
        self.sample(survivor)
        survivor_replies.extend(self.pump(survivor))
        carrier_replies, passenger_replies = ((survivor_replies, injured_replies) if passenger_dies
                                              else (injured_replies, survivor_replies))
        for outbound, expected in zip((carrier_replies, passenger_replies), removals, strict=True):
            for packet in expected:
                self.assertIn(packet, outbound)
        restored, = [decode_speed(p) for p in carrier_replies if p[4:8] == b'\0\0\x0d\xa3']
        self.assertEqual((restored['walk'], restored['back']), base)
        self.assertFalse(carrier.entry.handles(carry.RELEASE))
        self.assertIsNone(carry.member(passenger.entry.state, target))

    def test_snow_throws_without_invitation_and_expires_each_original_status(self):
        from fashion_youyu_protocol import SNOW
        from native_buff_protocol import build_buff_add,build_buff_remove
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(20162014,SNOW,invite=False)
        self.sample(b,x=12001);self.pump(b)
        rejected=a.c.handle_request(0x172,cast(actor,target,sid=SNOW,flow=70))
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in rejected],[0x17d])
        self.assertEqual(a.c.fashion_youyu.entry.last_result['reason'],'target_out_of_range')
        self.assertNotIn(SNOW,a.c.world_mobs.cooldowns)
        self.sample(b,x=12000);self.pump(b)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=SNOW)),[],a.c.fashion_youyu.entry.last_result)
        removals={}
        for player,packets in zip((a,b),self.duet_packets(a,b,target_x=12000)):
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==SNOW]
            self.assertEqual(phases,[(SNOW,actor,0,1,target,71,1),(SNOW,actor,0,1,target,71,0x101)],
                             a.c.fashion_youyu.entry.last_result)
            own=player.c.role['actor_id'];buffs=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            expected={'1080':(target if own==actor else actor,103.,3000)}
            if own==target:expected['250003']=(actor,110.,10000)
            self.assertEqual({bid:(row['source'],row['until'],row['original_lifetime_literal'])
                              for bid,row in buffs.items()},expected)
            for bid,(source,_,milliseconds) in expected.items():
                serial=buffs[bid]['serial']
                statuses=((54,1),(12,1)) if bid=='1080' else ()
                self.assertIn(build_buff_add(own,int(bid),source,serial,milliseconds,statuses=statuses),packets)
                removals[own,bid]=build_buff_remove(own,int(bid),serial)
        self.assertEqual(a.c.world_mobs.cooldowns[SNOW],110.)
        self.assertNotIn(SNOW,b.c.world_mobs.cooldowns)
        self.now=103.
        for (player,own),packets in zip(((a,actor),(b,target)),self.duet_packets(a,b,target_x=12000)):
            self.assertIn(removals[own,'1080'],packets)
            self.assertNotIn('1080',player.c.fashion_youyu.entry.state['buffs'].get(str(own),{}))
        self.assertIn('250003',b.c.fashion_youyu.entry.state['buffs'][str(target)])
        rejected=a.c.handle_request(0x172,cast(actor,target,sid=SNOW,flow=72))
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in rejected],[0x17d])
        self.assertEqual(a.c.fashion_youyu.entry.last_result['reason'],'cooldown')
        self.now=110.
        self.assertIn(removals[target,'250003'],self.duet_packets(a,b,target_x=12000)[1])
        self.assertNotIn('250003',b.c.fashion_youyu.entry.state['buffs'].get(str(target),{}))

    def test_bianchacha_grants_the_unlearned_recipient_its_own_exit(self):
        self.check_target_transform(2020282,20201514,401815,20201515)

    def test_laicengceng_grants_the_unlearned_recipient_its_own_exit(self):
        self.check_target_transform(2020283,20201516,401816,20201517)

    def check_target_transform(self,book,spell,buff,leave):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(book,spell,invite=False)
        recipient=b.c.fashion_youyu.entry
        lease=b.c.fashion_youyu.tx.lease
        baseline=self.peers._view(lease).speed_info[:2]

        def use_root(flow):
            return a.c.handle_request(0x172,cast(actor,target,sid=spell,flow=flow))

        def opcode(packet):
            return int.from_bytes(packet[4:8],'big')

        self.assertFalse(recipient.handles(leave))
        self.sample(b,x=11001);self.pump(b)
        self.assertIn(0x17d,map(opcode,use_root(70)))
        self.assertEqual(a.c.fashion_youyu.entry.last_result['reason'],'target_out_of_range')
        self.sample(b,x=11000,battle=True);self.pump(b)
        self.assertIn(0x17d,map(opcode,use_root(71)))
        self.assertEqual(a.c.fashion_youyu.entry.last_result['reason'],'original_NeedsStatusFunc_blocked')
        self.assertNotIn(spell,a.c.world_mobs.cooldowns)

        self.sample(b,x=11000);self.pump(b)
        self.assertEqual(use_root(72),[],a.c.fashion_youyu.entry.last_result)
        self.sample(b,x=11000,battle=True);self.pump(b)
        self.pump(a)
        self.assertFalse(recipient.handles(leave))
        self.assertNotIn(spell,a.c.world_mobs.cooldowns)
        self.sample(b,x=11000);self.pump(b);self.pump(a)

        self.assertEqual(use_root(73),[],a.c.fashion_youyu.entry.last_result)
        source_packets,target_packets=self.duet_packets(a,b,target_x=11000)
        self.assertTrue(a.c.fashion_youyu.entry.last_result['accepted'],a.c.fashion_youyu.entry.last_result)
        pose=recipient.state['buffs'][str(target)][str(buff)]
        self.assertEqual((pose['source'],pose['literal_book_anchor']),(actor,spell))
        add=build_buff_add(target,buff,actor,pose['serial'],0,statuses=((54,1),),run_forever=True)
        self.assertIn(add,source_packets)
        self.assertIn(add,target_packets)
        grant=build_skill_change(leave,forget=False,source_type=1)
        self.assertNotIn(grant,source_packets)
        self.assertIn(grant,target_packets)
        self.assertTrue(recipient.handles(leave))
        self.assertNotIn(leave,b.c.profile['skills'])
        self.assertEqual(self.peers._view(lease).speed_info[:2],tuple(max(0,v-150)for v in baseline))
        self.assertEqual(a.c.world_mobs.cooldowns[spell],self.now+90.)

        out=b.c.handle_request(0x172,cast(target,0,sid=leave,flow=74))
        out=self.pump(b,out)+self.pump(b)
        self.assertTrue(recipient.last_result['accepted'],recipient.last_result)
        remove=build_buff_remove(target,buff,pose['serial'])
        self.assertIn(remove,out)
        self.assertIn(build_skill_change(leave,forget=True,source_type=1),out)
        self.assertFalse(recipient.handles(leave))
        packets=self.duet_packets(a,b,target_x=11000)
        self.assertIn(remove,packets[0])
        self.assertEqual(self.peers._view(lease).speed_info[:2],baseline)
        self.assertIn(0x17d,map(opcode,use_root(75)))
        self.assertEqual(a.c.fashion_youyu.entry.last_result['reason'],'cooldown')

    def test_sword_duet_waits_for_target_cylinder_and_commits_both_model_packets(self):
        from fashion_sword_duet import ROOT
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(ROOT,ROOT,models=(1,0))
        entry=a.c.active[0].entry_skills
        for flow,cylinder_ok,move in ((69,False,False),(70,True,True),(71,True,False)):
            request=cast(actor,target,sid=ROOT,flow=flow)
            self.assertEqual(a.c.handle_request(0x172,request),[],entry.last_result)
            self.assertEqual(a.c.handle_request(0x172,request),[])
            query=a.sent[-1]
            self.assertEqual(query['type'],'fashion_placement_query')
            self.assertEqual(query['payload']['position'],[10010,20000,3000])
            self.assertEqual(query['payload']['target_actor'],str(target))
            self.assertEqual(self.casts.transactions.reserved,{})
            self.sample(a)
            if move:
                self.sample(b,x=10011);self.pump(b)
            result=dict(query['payload'],kind='fashion_placement_result',known=True,
                        cylinder_ok=cylinder_ok,summon_ok=None,sample_sequence=a.sequence)
            self.assertTrue(a.terrain.receive(result))
            if flow!=71:
                packets=self.pump(a)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets),entry.last_result)
                self.assertNotIn(ROOT,a.c.world_mobs.cooldowns)
                self.sample(b,x=10010);self.pump(b)
        self.pump(a)
        receiver=b.c.fashion_youyu.tx
        self.assertIn(receiver.lease.token,self.casts.transactions.reserved)
        current_context=receiver.context
        from unittest.mock import patch
        def with_regenerated_power():
            context=current_context()
            powers=dict(context['powers']);current,maximum=powers[4]
            powers[4]=(current+1 if current<maximum else current-1,maximum)
            return dict(context,powers=powers)
        with patch.object(receiver,'context',with_regenerated_power):
            received=self.duet_packets(a,b)
        for player,packets,other in zip((a,b),received,(target,actor)):
            phases=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==ROOT]
            self.assertEqual([struct.unpack_from('>IQQBQHH',p,12) for p in phases],
                             [(ROOT,actor,0,1,target,71,1),(ROOT,actor,0,1,target,71,0x101)],entry.last_result)
            self.assertEqual(phases[1][-15:-8],struct.pack('>BiBB',59,20182775,58,0))
            rows=player.c.active[0].entry_skills.state['buffs'][str(player.c.role['actor_id'])]
            for bid in ('400256','400488','1080'):
                self.assertEqual(rows[bid]['original_lifetime_literal'],33000)
            self.assertEqual(rows['1080']['source'],other)
            self.assertEqual(rows['400256']['source'],actor)
        self.assertEqual(a.c.world_mobs.cooldowns.get(ROOT),self.now+40)
        self.assertNotIn(ROOT,b.c.world_mobs.cooldowns)

    def test_child_companion_book_summons_and_hides_active_practice_child(self):
        import copy
        import child_protocol
        from unittest.mock import patch
        from cooldown_protocol import CooldownRow,decode_cooldown
        from fashion_child_companion import SPELL,TEMPLATE,RESPAWN
        from native_items import NormalItem
        from static.companions.test_child_protocol import child,CPU,OUTPUT,STREAM
        from test_skill_books import use

        player=self.fresh()
        role=player.c.roles.roles[0]
        role['level']=100
        self.ready(player,role)
        actor=role['actor_id']
        mall=player.c.active[2]
        store=mall.store
        manager=player.c.fashion_summons
        manager.clock=lambda:self.now
        store.wall_clock=lambda:1800000000

        def cast(flow):
            body=struct.pack('>IIHBffQB',101,SPELL,flow,3,1.25,0.,0,0)
            return player.c.handle_request(0x172,self.owned(player,0x172,body))

        practice_flow=60
        def practice(index):
            nonlocal practice_flow
            practice_flow+=1
            mid=child_protocol.PRACTICE_REQ
            packets=self.pump(player,player.c.handle_request(mid,self.owned(player,mid,struct.pack('>i',index),flow=practice_flow)))
            self.assertEqual(store.state.children['practice'],index)
            return packets

        def respawn(packet):
            cpu=CPU(packet[12:])
            cpu.put('rdx',RESPAWN)
            cpu.put('r8',STREAM)
            self.assertEqual(cpu.run(0x3bd43d0),(0,12))
            self.assertEqual(cpu.read(OUTPUT,4),0)
            return cpu.read(OUTPUT+4,8)

        self.sample(player)
        self.assertIn(0x17d,map(fixture.op,self.pump(player,cast(51))))
        pupil=child()
        pupil['fashion']['sets']=[[0]*35 for _ in range(30)]
        draft=copy.deepcopy(store.state)
        draft.children['children']=[pupil]
        draft.fashion_owned[3801]=0
        draft.items=[NormalItem(88573,88,1,0,flags=1)]
        store._commit(draft)
        mall._restore()
        learned=self.pump(player,player.c.handle_request(0x3e80,use(actor=actor)))
        self.assertIn(0x187,map(fixture.op,learned))
        self.assertIn(SPELL,player.c.profile['_literal_book_skills'])
        self.assertIn(0x17d,map(fixture.op,self.pump(player,cast(52))))
        practice(pupil['index'])
        self.sample(player,battle=True)
        self.assertIn(0x17d,map(fixture.op,self.pump(player,cast(53))))
        self.sample(player)
        draft=copy.deepcopy(store.state)
        draft.children['children'][0]['lesson']['start']=int(store.wall_clock())
        store._commit(draft)
        self.assertIn(0x17d,map(fixture.op,self.pump(player,cast(54))))
        self.assertNotIn((actor,SPELL),manager.cooldowns)
        draft=copy.deepcopy(store.state)
        draft.children['children'][0]['lesson']['start']=pupil['lesson']['start']
        store._commit(draft)

        shown=self.pump(player,cast(55))
        rid=respawn(next(p for p in shown if fixture.op(p)==RESPAWN))
        spawn=next(p for p in shown if fixture.op(p)==0x58d)
        cpu=CPU(spawn[12:])
        self.assertEqual(cpu.run(0x3aee950),(0,len(spawn)-12))
        self.assertEqual(cpu.read(OUTPUT+0x132,8),rid)
        self.assertEqual(cpu.read(OUTPUT+0x15a,4),TEMPLATE)
        self.assertEqual(cpu.read(OUTPUT+0x53ee,8),actor)
        self.assertEqual(cpu.read(OUTPUT+0x53f8,4),pupil['index'])
        self.assertEqual(cpu.read(OUTPUT+0x543c,4),pupil['fashion']['sets'][2][0])
        self.assertEqual(cpu.read(OUTPUT+0x5828,4),1)
        cds=[r for p in shown if fixture.op(p)==0x4269 for r in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(1,SPELL,10000,10000),cds)
        self.assertIn(CooldownRow(0,0,500,500),cds)
        self.assertEqual(cast(55),[])
        self.assertIn(0x17d,map(fixture.op,self.pump(player,cast(56))))

        outfit=[0]*35
        outfit[2]=3801
        config=child_protocol.FASHION_CONFIG_REQ
        body=struct.pack('>QB35i',pupil['rid'],3,*outfit)
        configured=self.pump(player,player.c.handle_request(config,self.owned(player,config,body)))
        self.assertEqual(struct.unpack_from('>i',next(p for p in configured if fixture.op(p)==config+1),12)[0],0)
        self.assertNotIn(0x58d,map(fixture.op,self.pump(player)))
        choose=child_protocol.FASHION_SELECT_REQ
        raw=self.owned(player,choose,struct.pack('>QB',pupil['rid'],3))
        saved=store.path.read_bytes()
        commit=store._commit
        def fail_outfit_commit(proposed):
            if proposed.children['children'][0]['fashion']['selected']==3:
                raise OSError('outfit save failed')
            return commit(proposed)
        with patch.object(store,'_commit',side_effect=fail_outfit_commit):
            rejected=self.pump(player,player.c.handle_request(choose,raw))
        self.assertEqual(struct.unpack_from('>i',next(p for p in rejected if fixture.op(p)==choose+1),12)[0],-120008)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertNotIn(0x58d,map(fixture.op,self.pump(player)))
        selected=self.pump(player,player.c.handle_request(choose,raw))
        self.assertEqual(struct.unpack_from('>i',next(p for p in selected if fixture.op(p)==choose+1),12)[0],0)
        refreshed=self.pump(player)
        self.assertIn(struct.pack('>Q',rid),[p[12:] for p in refreshed if fixture.op(p)==0x597])
        self.assertEqual(respawn(next(p for p in refreshed if fixture.op(p)==RESPAWN)),rid)
        spawn=next(p for p in refreshed if fixture.op(p)==0x58d)
        cpu=CPU(spawn[12:])
        self.assertEqual(cpu.run(0x3aee950),(0,len(spawn)-12))
        self.assertEqual(cpu.read(OUTPUT+0x543c+2*4,4),3801)
        self.assertEqual(cpu.read(OUTPUT+0x132,8),rid)
        self.pump(player,player.c.handle_request(choose,raw))
        self.assertNotIn(0x58d,map(fixture.op,self.pump(player)))

        deadline=int(store.wall_clock())+5
        draft=copy.deepcopy(store.state)
        draft.fashion_owned[3801]=deadline
        store._commit(draft)
        mall._restore()
        self.assertNotIn(0x58d,map(fixture.op,self.pump(player)))
        store.wall_clock=lambda:deadline
        expired=self.pump(player)
        from child_fashion import project
        self.assertIn(child_protocol.build_full(project(store.state,deadline)),expired)
        spawn=next(p for p in expired if fixture.op(p)==0x58d)
        cpu=CPU(spawn[12:])
        self.assertEqual(cpu.run(0x3aee950),(0,len(spawn)-12))
        self.assertEqual(cpu.read(OUTPUT+0x543c+2*4,4),0)
        self.assertEqual(store.state.children['children'][0]['fashion']['sets'][3][2],3801)
        self.assertNotIn(0x58d,map(fixture.op,self.pump(player)))
        draft=copy.deepcopy(store.state)
        draft.fashion_owned[3801]=0
        store._commit(draft)
        mall._restore()
        renewed=self.pump(player)
        spawn=next(p for p in renewed if fixture.op(p)==0x58d)
        cpu=CPU(spawn[12:])
        self.assertEqual(cpu.run(0x3aee950),(0,len(spawn)-12))
        self.assertEqual(cpu.read(OUTPUT+0x543c+2*4,4),3801)

        self.now+=10
        self.sample(player)
        hidden=self.pump(player,cast(57))
        self.assertEqual(respawn(next(p for p in hidden if fixture.op(p)==RESPAWN)),0)
        self.assertIn(struct.pack('>Q',rid),[p[12:] for p in hidden if fixture.op(p)==0x597])
        self.assertIsNone(manager.child_companion)
        self.now+=10
        self.sample(player)
        self.assertIn(RESPAWN,map(fixture.op,self.pump(player,cast(58))))
        self.assertIn(0x597,map(fixture.op,practice(0)))
        self.assertIsNone(manager.child_companion)

        practice(pupil['index'])
        self.now+=10
        self.sample(player)
        self.assertIn(RESPAWN,map(fixture.op,self.pump(player,cast(59))))
        from native_travel_catalog import route
        player.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertIsNone(manager.child_companion)
        self.assertIn(0x597,map(fixture.op,player.c.scene_cleanup))
        self.assertEqual(respawn(next(p for p in player.c.scene_cleanup if fixture.op(p)==RESPAWN)),0)

    def check_bingdi(self,book,skill,models,child,behavior,linked_ms,visual_ms=None,placement_skill=None):
        from cooldown_protocol import CooldownRow,decode_cooldown
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        a,b,actor,target=self.duet_pair(book,skill,models=models,invite=False)
        a.c.fashion_summons.clock=lambda:self.now
        def activate(flow):
            body=struct.pack('>IIHBffQB',101,skill,flow,3,1.25,0.,0,0)
            return a.c.handle_request(0x172,self.owned(a,0x172,body))

        self.assertIn(0x17d,map(fixture.op,activate(67)))
        self.assertNotIn((actor,skill),a.c.fashion_summons.cooldowns)
        self.pump(a,a.c.handle_request(0x6e30,self.owned(a,0x6e30,struct.pack('>II',1,skill))))
        self.sample(b,x=10101)
        self.pump(b)
        self.assertIn(0x17d,map(fixture.op,activate(64)))
        self.assertNotIn((actor,skill),a.c.fashion_summons.cooldowns)
        self.sample(b,x=10010)
        self.pump(b)
        if placement_skill is not None:
            for flow,allowed in ((68,False),(69,True)):
                self.assertEqual(activate(flow),[],a.c.fashion_youyu.entry.last_result)
                query=a.sent[-1]
                self.assertEqual(query['type'],'fashion_placement_query')
                self.assertEqual((query['payload']['skill_id'],query['payload']['target_actor']),(placement_skill,str(target)))
                self.assertFalse(self.casts.transactions.reserved)
                self.sample(a)
                self.assertTrue(a.terrain.receive(dict(query['payload'],kind='fashion_placement_result',known=True,
                    cylinder_ok=allowed,summon_ok=None,sample_sequence=a.sequence)))
                if not allowed:
                    self.assertIn(0x17d,map(fixture.op,self.pump(a)))
                    self.assertNotIn((actor,skill),a.c.fashion_summons.cooldowns)
        else:
            self.assertEqual(activate(69),[],a.c.fashion_youyu.entry.last_result)
        received=self.duet_packets(a,b)
        default=build_cast_visual_probe(child,actor,69,routine=0x101,caster_direction=1.25,target=target)
        if behavior is not None:default=with_behavior(default,behavior)
        for batch in received:
            self.assertEqual(batch.count(default),1,a.c.fashion_youyu.entry.last_result)
        for player,owner,other in ((a,actor,target),(b,target,actor)):
            buffs=player.c.fashion_youyu.entry.state['buffs'][str(owner)]
            self.assertEqual(buffs['1080']['source'],other)
            self.assertAlmostEqual(buffs['1080']['until'],self.now+linked_ms/1000)
            if visual_ms is not None:
                self.assertEqual(buffs['400256']['source'],actor)
                self.assertAlmostEqual(buffs['400256']['until'],self.now+visual_ms/1000)
        cd=[row for p in received[0] if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(0,83,120000,120000),cd)
        self.assertEqual(a.c.fashion_summons.cooldowns[actor,skill],self.now+300)
        self.assertEqual(a.c.fashion_summons.cooldowns[actor,83],self.now+120)
        self.assertNotIn((target,skill),b.c.fashion_summons.cooldowns)
        self.assertIn(0x17d,map(fixture.op,activate(70)))
        self.now+=25
        synced=[row for p in a.c.fashion_summons.sync_cooldown() if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(0,83,95000,120000),synced)
        self.assertIn(CooldownRow(1,skill,275000,300000),synced)

    def test_bingdi_zhuoxin_dispatches_body_specific_duet_after_cylinder(self):
        self.check_bingdi(2470087,332000150,(0,1),332000054,None,18500,15000,332000050)

    def test_bingdi_yonghuai_dispatches_loli_behavior_override(self):
        self.check_bingdi(2470088,332000151,(1,2),332000132,332000137,9000)

    def test_bingdi_xintian_dispatches_body_specific_duet_after_cylinder(self):
        self.check_bingdi(2470089,332000152,(1,2),332000143,None,20500,20500,332000140)

    def test_wangfanhua_requires_current_target_space_and_dispatches_the_female_pair(self):
        from fashion_youyu_protocol import cast as visual
        from native_buff_protocol import build_buff_add,build_buff_remove
        from test_fashion_youyu_cast import request as cast

        root,child=20201677,20201685
        a,b,actor,target=self.duet_pair(2020308,root,models=(1,1))
        self.assertTrue(all(spell in a.c.profile['_literal_book_skills'] for spell in range(root,root+10)))
        direct=a.c.handle_request(0x172,cast(actor,target,sid=child,flow=66))
        self.assertIn(0x17d,map(fixture.op,direct))
        for flow,allowed in ((67,False),(68,True)):
            request=cast(actor,target,sid=root,flow=flow)
            self.assertEqual(a.c.handle_request(0x172,request),[])
            query=a.sent[-1]
            self.assertEqual(query['type'],'fashion_placement_query')
            self.assertEqual((query['payload']['skill_id'],query['payload']['target_actor'],query['payload']['position']),
                             (root,str(target),[10010.,20000.,3000.]))
            self.assertFalse(self.casts.transactions.reserved)
            self.sample(a)
            self.assertTrue(a.terrain.receive(dict(query['payload'],kind='fashion_placement_result',known=True,
                cylinder_ok=allowed,summon_ok=None,sample_sequence=a.sequence)))
            if not allowed:
                self.assertIn(0x17d,map(fixture.op,self.pump(a)))
                self.assertNotIn(root,a.c.world_mobs.cooldowns)

        received=self.duet_packets(a,b)
        default=visual(child,actor,target,68,routine=0x101,direction=1.25)
        for batch in received:
            self.assertEqual(batch.count(default),1)
        removals={}
        for player,owner,other in ((a,actor,target),(b,target,actor)):
            entry=player.c.fashion_youyu.entry
            rows=entry.state['buffs'][str(owner)]
            self.assertEqual(rows['400256']['source'],actor)
            for bid in ('400256','1080','402072'):
                self.assertAlmostEqual(rows[bid]['until'],self.now+32)
            removals[owner]=[build_buff_remove(owner,int(bid),rows[bid]['serial']) for bid in ('400256','1080','402072')]
            for bid in ('1080','402072'):
                self.assertEqual(rows[bid]['source'],other)
        pose=a.c.fashion_youyu.entry.state['buffs'][str(actor)]['402077']
        self.assertAlmostEqual(pose['until'],self.now+31.5)
        self.assertEqual(pose['source'],actor)
        for batch in received:
            self.assertIn(build_buff_add(actor,402077,actor,pose['serial'],31500),batch)
        self.assertEqual(a.c.world_mobs.cooldowns[root],self.now+50)
        self.assertNotIn(root,b.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertFalse(self.casts.transactions.reserved)
        self.now+=31.5
        opening_end,_=self.duet_packets(a,b)
        self.assertIn(build_buff_remove(actor,402077,pose['serial']),opening_end)
        self.now+=.5
        for player,owner,batch in zip((a,b),(actor,target),self.duet_packets(a,b)):
            self.assertTrue(all(packet in batch for packet in removals[owner]))
            rows=player.c.fashion_youyu.entry.state['buffs'].get(str(owner),{})
            self.assertFalse(set(rows)&{'400256','1080','402072','402077'})

    def shuangfei_placement(self,a,actor,target,flow,*,cylinder=True):
        from fashion_shuangfei import ROOT
        from test_fashion_youyu_cast import request as cast
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT,flow=flow)),[])
        query=a.sent[-1]
        self.assertEqual(query['type'],'fashion_placement_query')
        self.assertEqual((query['payload']['position'],query['payload']['target_actor']),([10010,20000,3000],str(target)))
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query['payload'],kind='fashion_placement_result',known=True,
            cylinder_ok=cylinder,summon_ok=None,sample_sequence=a.sequence)))

    def check_shuangfei_variant(self,models,duration,behavior):
        from fashion_shuangfei import BUFF,ROOT
        from fashion_youyu_protocol import cast as visual
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_behavior_protocol import with_behavior
        a,b,actor,target=self.duet_pair(20162017,ROOT,models=models)
        self.shuangfei_placement(a,actor,target,70,cylinder=False)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in self.pump(a)))
        self.assertNotIn(ROOT,a.c.world_mobs.cooldowns)
        self.shuangfei_placement(a,actor,target,71)
        received=self.duet_packets(a,b)
        expiry=self.now+duration/1000
        source=a.c.fashion_youyu.entry
        self.assertTrue(source.last_result['accepted'],source.last_result)
        packets=[];removals={}
        for player,own,other in ((a,actor,target),(b,target,actor)):
            pose=player.c.fashion_youyu.entry.state['buffs'][str(own)][str(BUFF)]
            self.assertEqual((pose['source'],pose['until'],pose['original_lifetime_literal']),(other,expiry,duration))
            packets.append(build_buff_add(own,BUFF,other,pose['serial'],duration,statuses=((54,1),)))
            removals[own]=build_buff_remove(own,BUFF,pose['serial'])
        default=visual(ROOT,actor,target,71,routine=0x101,direction=1.25)
        if behavior is not None:default=with_behavior(default,behavior)
        for batch in received:
            self.assertIn(default,batch)
            for row in packets:self.assertIn(row,batch)
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],self.now+30)
        self.assertNotIn(ROOT,b.c.world_mobs.cooldowns)
        self.now=expiry
        for (player,own),batch in zip(((a,actor),(b,target)),self.duet_packets(a,b)):
            self.assertIn(removals[own],batch)
            self.assertNotIn(str(BUFF),player.c.fashion_youyu.entry.state['buffs'].get(str(own),{}))

    def test_shuangfei_default_variant_both_owners_expire_after_34_seconds(self):
        self.check_shuangfei_variant((0,1),34000,None)

    def test_shuangfei_model_override_both_owners_expire_after_24_seconds(self):
        self.check_shuangfei_variant((2,0),24000,20182020)

    def test_shuangfei_retains_decorator_source_and_clears_receiver_on_departure(self):
        from fashion_shuangfei import BUFF,ROOT
        from native_buff_protocol import build_buff_remove
        from native_travel_catalog import route
        a,b,actor,target=self.duet_pair(20162017,ROOT)
        self.shuangfei_placement(a,actor,target,71)
        self.duet_packets(a,b)
        entry=b.c.fashion_youyu.entry
        pose=entry.state['buffs'][str(target)][str(BUFF)]
        self.assertEqual(pose['source'],actor)
        a.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertIn(build_buff_remove(target,BUFF,pose['serial']),self.pump(b))
        self.assertNotIn(str(BUFF),entry.state['buffs'].get(str(target),{}))

    def test_shuangfei_manual_air_recovery_retires_both_flight_effects(self):
        from fashion_shuangfei import BUFF,RECOVERY,ROOT
        from native_buff_protocol import build_buff_remove
        from test_fashion_spatial_cast import request as cast_self
        a,b,actor,target=self.duet_pair(20162017,ROOT,source_level=35)
        entry=a.c.fashion_youyu.entry
        self.assertTrue(entry.handles(RECOVERY))
        rejected=a.c.handle_request(0x172,cast_self(RECOVERY,70,actor=actor))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected),entry.last_result)
        self.assertNotIn(RECOVERY,a.c.world_mobs.cooldowns)
        self.pump(a,rejected)
        self.shuangfei_placement(a,actor,target,71)
        self.duet_packets(a,b)
        target_entry=b.c.fashion_youyu.entry
        source_row=entry.state['buffs'][str(actor)][str(BUFF)]
        target_row=target_entry.state['buffs'][str(target)][str(BUFF)]
        self.assertTrue(source_row['shuangfei_default_sent'])
        self.sample(a)
        immediate=a.c.handle_request(0x172,cast_self(RECOVERY,72,actor=actor))
        first,second=self.duet_packets(a,b)
        self.assertEqual((entry.last_result['spell'],entry.last_result['accepted']),(RECOVERY,True),entry.last_result)
        self.assertIn(build_buff_remove(actor,BUFF,source_row['serial']),immediate+first)
        self.assertIn(build_buff_remove(target,BUFF,target_row['serial']),second)
        self.assertNotIn(str(BUFF),target_entry.state['buffs'].get(str(target),{}))
        self.assertFalse(target_entry.handles(RECOVERY))
        def recovery_packets(batch):
            return [p for p in batch if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big')==RECOVERY and int.from_bytes(p[16:24],'big')==target]
        self.assertEqual(recovery_packets(second),[])
        self.now=100.099
        self.assertEqual(recovery_packets(self.duet_packets(a,b)[1]),[])
        self.now=100.100
        output=recovery_packets(self.duet_packets(a,b)[1])
        self.assertEqual((target_entry.last_result.get('spell'),target_entry.last_result.get('accepted')),
                         (RECOVERY,True),target_entry.last_result)
        self.assertEqual(len(output),1)
        motion=next(job for job in b.c.world_mobs._entry_motion_jobs.values()
                    if job['phase']['root']==RECOVERY)
        query=next(event['payload'] for event in b.sent if event['type']=='npc_height_query'
                   and event['payload']['request_id']==motion['ticket'])
        self.assertEqual(query['actor'],str(target))
        self.assertTrue(b.terrain.receive(dict(query,kind='npc_height_result',
            points=[dict(p,ok=True,wire_z=1500,physical_z=3000,z_factor=2) for p in query['points']])))
        default,=recovery_packets(self.duet_packets(a,b)[1])
        self.assertTrue(motion['phase']['done'])
        self.assertIn(bytes([54,0,31]),default)
        self.assertIn('11004',target_entry.state['buffs'][str(target)])
        self.assertFalse(target_entry.handles(RECOVERY))
        self.assertEqual(recovery_packets(self.duet_packets(a,b)[1]),[])

    def test_shuangfei_queued_recovery_cannot_follow_source_to_another_scene(self):
        from fashion_shuangfei import RECOVERY,ROOT
        from native_travel_catalog import route
        from test_fashion_spatial_cast import request as cast_self
        a,b,actor,target=self.duet_pair(20162017,ROOT,source_level=35)
        self.shuangfei_placement(a,actor,target,71)
        self.duet_packets(a,b)
        self.pump(a,a.c.handle_request(0x172,cast_self(RECOVERY,72,actor=actor)))
        self.duet_packets(a,b)
        owner=b.c.fashion_youyu
        self.assertIsNotNone(owner.shuangfei_recovery)
        a.c.transfer_scene(route(39)['location'],prepare=False)
        self.now=100.100;self.sample(b,x=10010)
        output=self.pump(b)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==RECOVERY
                             for p in output))
        self.assertIsNone(owner.shuangfei_recovery)

    def check_greeting_duet(self,book,skill,models,presentation,behavior,buffs,*,source_level):
        from fashion_youyu_protocol import DUET_CHILDREN,cast as visual
        from skill_behavior_protocol import with_behavior
        from skill_protocol import decode_cast_request
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(book,skill,models=models,source_level=source_level)
        if presentation!=skill:
            denied=a.c.handle_request(0x172,cast(actor,target,sid=presentation,flow=69))
            self.assertEqual([int.from_bytes(p[4:8],'big') for p in denied],[0x17d])
        request=cast(actor,target,sid=skill,flow=71)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        received=self.duet_packets(a,b)
        self.assertTrue(a.c.fashion_youyu.entry.last_result['accepted'],a.c.fashion_youyu.entry.last_result)
        direction=decode_cast_request(request)['caster_direction']
        expected=visual(presentation,actor,target,71,routine=0x101,direction=direction)
        if behavior is not None:expected=with_behavior(expected,behavior)
        for packets in received:
            phases=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in DUET_CHILDREN[skill]|{skill}]
            self.assertEqual(phases,[visual(skill,actor,target,71,routine=1,direction=direction),expected])
        for index,bid,source,duration in buffs:
            player,other=((a,actor),(b,target))[index]
            record=player.c.fashion_youyu.entry.state['buffs'][str(other)][str(bid)]
            self.assertEqual((record['source'],record['until'],record['literal_book_anchor']),
                             ((actor,target)[source],self.now+duration,skill))
        self.assertEqual(a.c.world_mobs.cooldowns[skill],self.now+10)
        self.assertNotIn(skill,b.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,request),[])

    def test_huanjian_loli_male_runs_child_logic_and_both_buff_sources(self):
        from fashion_youyu_protocol import HUANJIAN
        self.check_greeting_duet(20160001,HUANJIAN,(2,0),331185,None,
            ((0,400256,0,10),(0,1080,1,11.5),(1,1080,0,11.5),(1,250001,0,12)),source_level=30)

    def test_huanjian_loli_pair_uses_original_root_override_without_child(self):
        from fashion_youyu_protocol import HUANJIAN
        self.check_greeting_duet(20160001,HUANJIAN,(2,2),HUANJIAN,99916,(),source_level=30)

    def test_huanjian_female_loli_dispatches_child_from_root_logic(self):
        from fashion_youyu_protocol import HUANJIAN
        self.check_greeting_duet(20160001,HUANJIAN,(1,2),331186,None,
            ((0,1080,1,11.5),(1,1080,0,11.5),(1,250001,0,12)),source_level=30)

    def test_yonghuai_male_female_runs_original_child_precast(self):
        from fashion_youyu_protocol import YONGHUAI
        self.check_greeting_duet(20160012,YONGHUAI,(0,1),331122,None,((0,1080,1,18),(1,1080,0,18)),source_level=1)

    def test_yonghuai_female_loli_uses_override_and_root_logic(self):
        from fashion_youyu_protocol import YONGHUAI
        self.check_greeting_duet(20160012,YONGHUAI,(1,2),YONGHUAI,99918,((0,1080,1,9),(1,1080,0,9)),source_level=1)

    def test_song_commits_original_child_once_for_both_connections(self):
        from fashion_youyu_protocol import SONG,DUET_CHILDREN
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020058,SONG)
        entry=a.c.active[0].entry_skills
        for child in DUET_CHILDREN[SONG]:
            self.assertNotIn(child,a.c.profile['skills'])
            denied=a.c.handle_request(0x172,cast(actor,target,sid=child))
            self.assertEqual([int.from_bytes(p[4:8],'big')for p in denied],[0x17d])
        for flow,target_x in ((70,10002),(71,10001)):
            self.sample(b,x=target_x);self.pump(b)
            request=cast(actor,target,sid=SONG,flow=flow)
            self.assertEqual(a.c.handle_request(0x172,request),[])
            query=a.sent[-1]
            self.assertEqual(query['type'],'fashion_placement_query')
            self.assertEqual(query['payload']['position'],[target_x,20000,3000])
            self.assertEqual(query['payload']['target_actor'],str(target))
            self.sample(a)
            result=dict(query['payload'],kind='fashion_placement_result',known=True,
                        cylinder_ok=True,summon_ok=None,sample_sequence=a.sequence)
            self.assertTrue(a.terrain.receive(result))
            if flow==70:
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in self.pump(a)))
                self.assertEqual(entry.last_result['reason'],'target_out_of_range')
                self.assertNotIn(SONG,a.c.world_mobs.cooldowns)
        received=self.duet_packets(a,b,target_x=10001)
        for player,packets,other in zip((a,b),received,(target,actor)):
            phases=[struct.unpack_from('>IQQBQHH',p,12)for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in DUET_CHILDREN[SONG]|{SONG}]
            self.assertEqual(phases,[(SONG,actor,0,1,target,71,1),(20201219,actor,0,1,target,71,0x101)],
                             entry.last_result)
            own=player.c.role['actor_id']
            buffs=player.c.active[0].entry_skills.state['buffs'][str(own)]
            for bid,source in (('400256',actor),('1080',other),('400951',own)):
                self.assertEqual((buffs[bid]['source'],buffs[bid]['literal_book_anchor'],buffs[bid]['until']),
                                 (source,SONG,self.now+80))
        self.assertEqual(a.c.world_mobs.cooldowns.get(SONG),self.now+50)
        self.assertNotIn(SONG,b.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.now+=80
        for player,x in ((a,10000),(b,10001)):
            self.sample(player,x=x)
            packets=self.pump(player)
            own=player.c.role['actor_id']
            removed={int.from_bytes(p[28:32],'big')for p in packets
                     if int.from_bytes(p[4:8],'big')==0x162 and int.from_bytes(p[12:20],'big')==own}
            self.assertTrue({400256,1080,400951}<=removed)
            self.assertTrue(all(str(bid) not in player.c.active[0].entry_skills.state['buffs'].get(str(own),{})
                                for bid in (400256,1080,400951)))

    def test_farshore_female_loli_uses_original_child_and_40_second_statuses(self):
        from fashion_youyu_protocol import FARSHORE
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(FARSHORE,FARSHORE,models=(1,2))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=FARSHORE)),[])
        received=self.duet_packets(a,b)
        for player,packets,other in zip((a,b),received,(target,actor)):
            phases=[struct.unpack_from('>IQQBQHH',p,12)for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big') in (FARSHORE,20200906)]
            self.assertEqual(phases,[(FARSHORE,actor,0,1,target,71,1),(20200906,actor,0,1,target,71,0x101)])
            own=player.c.role['actor_id']
            buffs=player.c.active[0].entry_skills.state['buffs'][str(own)]
            self.assertEqual({bid:row['until']for bid,row in buffs.items()},
                             {'400256':self.now+40,'1080':self.now+40,'400951':self.now+40})
            self.assertEqual((buffs['1080']['source'],buffs['400951']['source']),(other,own))
        self.assertEqual(a.c.world_mobs.cooldowns.get(FARSHORE),self.now+50)
        self.assertNotIn(FARSHORE,b.c.world_mobs.cooldowns)

    def swing_seated_pair(self):
        from fashion_multi_interact import SWING
        from test_fashion_panda_summons import request as plain_cast, selected_cast

        a,b,actor,_=self.duet_pair(20160029,SWING,invite=False)
        manager=a.c.fashion_summons
        manager.clock=lambda:self.now

        def answer_height(ticket):
            query=next(job['payload'] for job in reversed(a.sent)
                       if job['type']=='npc_height_query' and job['payload']['request_id']==ticket)
            heights=[dict(point,ok=True,wire_z=1500,physical_z=3000,z_factor=2)
                     for point in query['points']]
            self.assertTrue(a.terrain.receive(dict(query,kind='npc_height_result',points=heights)))

        self.pump(a,a.c.handle_request(0x172,plain_cast(actor=actor,spell=SWING)))
        answer_height(manager.pending['ticket'])
        self.pump(a)
        query=next(job['payload'] for job in reversed(a.sent) if job['type']=='fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
            cylinder_ok=True,summon_ok=True,sample_sequence=a.sequence)))
        self.pump(a)
        group=manager.groups[SWING]
        host=group['room'].host
        seat=selected_cast(20162042,selected=host)
        seat=seat[:16]+struct.pack('>Q',actor)+seat[24:]
        self.assertIn(0x15f,map(fixture.op,self.pump(a,a.c.handle_request(0x172,seat))))
        self.assertEqual(group['room'].occupants()[1],actor)
        return a,b,actor,group,answer_height

    def test_swing_manual_dismount_tracks_remaining_gaze_and_bind_after_reentry(self):
        from fashion_multi_interact import INVITE, INVITE_NOTIFY
        from native_buff_protocol import build_buff_add, build_buff_remove, buff_add_with_remaining_lifetime
        from test_fashion_panda_summons import selected_cast

        a,b,actor,group,_=self.swing_seated_pair()
        invite=self.owned(a,INVITE,struct.pack('>QQI',group['room'].host,b.c.role['actor_id'],2))
        self.pump(a,a.c.handle_request(INVITE,invite))
        self.assertIn(INVITE_NOTIFY,map(fixture.op,self.pump(b)))
        leave=selected_cast(20162044,flow=4,selected=group['room'].host)
        leave=leave[:16]+struct.pack('>Q',actor)+leave[24:]
        own=self.pump(a,a.c.handle_request(0x172,leave))
        self.assertEqual(group['room'].occupants()[1],0)
        active=a.c.active[0].entry_skills.state['buffs'][str(actor)]
        gaze=build_buff_add(actor,400063,actor,active['400063']['serial'],12300,statuses=((25,1),))
        bind=build_buff_add(actor,1002,actor,active['1002']['serial'],5000,statuses=((12,1),))
        self.assertIn(gaze,own)
        self.assertIn(bind,own)
        self.pump(a)
        observed=self.pump(b)
        self.assertEqual((observed.count(gaze),observed.count(bind)),(1,1))

        self.sample(b,x=20000)
        self.pump(b)
        self.now+=1
        self.sample(a)
        self.pump(a)
        self.sample(b,x=10010)
        reentry=self.pump(b)
        self.assertIn(buff_add_with_remaining_lifetime(gaze,11300),reentry)
        self.assertIn(buff_add_with_remaining_lifetime(bind,4000),reentry)
        self.assertNotIn(gaze,reentry)
        self.assertNotIn(bind,reentry)

        for elapsed,buff in ((4,1002),(7.4,400063)):
            self.now+=elapsed
            self.sample(a);self.sample(b,x=10010)
            self.pump(a)
            removal=build_buff_remove(actor,buff,active[str(buff)]['serial'])
            self.assertEqual(self.pump(b).count(removal),1)
            self.assertNotIn(removal,self.pump(b))

    def test_swing_room_closure_shares_the_original_roll_with_current_viewers(self):
        from fashion_multi_interact import SWING
        from fashion_swing_exit import ROLL
        from fashion_youyu_peers import Packet as PeerPacket
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        a,b,actor,group,answer_height=self.swing_seated_pair()
        observer_role=self.f.create(1)
        observer=self.fresh()
        self.ready(observer,observer_role)
        self.sample(observer,x=10030)
        self.pump(observer)
        host=group['room'].host
        manager=a.c.fashion_summons
        self.now=group['until']
        self.sample(a);self.sample(b,x=10010);self.sample(observer,x=10030)
        self.pump(a)
        self.pump(observer)
        self.assertNotIn(SWING,manager.groups)
        roll=with_behavior(build_cast_visual_probe(ROLL,actor,host&0xffff,routine=0x101,
                                                   caster_direction=1.5707963267948966),11061,strike_type=0)
        self.assertNotIn(roll,self.pump(b))
        self.assertIsNotNone(manager.swing_exit)
        answer_height(manager.swing_exit['ticket'])
        replies=a.c.iter_replies()
        for packet in replies:
            if fixture.op(packet)==0x15f and struct.unpack_from('>I',packet,12)[0]==ROLL:
                break
            self.pump(a,[packet])
        else:
            self.fail('The seated player did not produce the original close roll')
        self.assertEqual(packet[52],31)
        self.assertNotIn(roll,self.pump(b))
        self.assertEqual(self.pump(a,[packet]),[bytes(packet)])
        self.pump(a,replies)
        observer_owner=observer.c.fashion_youyu
        delayed,=(frame for frame in self.peers.poll(observer_owner.tx.lease)
                  if frame.kind=='actor_cast')
        self.sample(observer,x=20000)
        observer_owner.publish_current()
        self.assertEqual(self.pump(observer,[PeerPacket(delayed)]),[])
        self.assertNotIn(roll,self.pump(observer))
        self.sample(observer,x=10030)
        self.assertNotIn(roll,self.pump(observer))
        self.assertEqual(self.pump(b).count(roll),1)
        self.assertNotIn(roll,self.pump(b))

    def sheyue_cannon_pair(self):
        import fashion_sheyue as cannon
        from test_fashion_panda_summons import request as placement_cast

        a,b,actor,_=self.duet_pair(20162611,cannon.ROOT,invite=False,models=(1,0))
        manager=a.c.fashion_summons
        manager.clock=lambda:self.now
        b.c.fashion_summons.clock=lambda:self.now

        self.pump(a,a.c.handle_request(0x172,placement_cast(actor=actor,spell=cannon.ROOT)))
        self.answer_sheyue_height(a,manager.pending['ticket'])
        self.pump(a)
        query=next(job['payload'] for job in reversed(a.sent) if job['type']=='fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
            cylinder_ok=True,summon_ok=True,sample_sequence=a.sequence)))
        self.pump(a)
        target,=manager.groups[cannon.ROOT]['actors']
        return a,b,target

    def answer_sheyue_height(self,player,ticket):
        query=next(job['payload'] for job in reversed(player.sent)
                   if job['type']=='npc_height_query' and job['payload']['request_id']==ticket)
        heights=[dict(point,ok=True,wire_z=1500,physical_z=3000,z_factor=2)
                 for point in query['points']]
        self.assertTrue(player.terrain.receive(dict(query,kind='npc_height_result',points=heights)))

    def sheyue_cast(self,player,spell,flow,target):
        from test_fashion_panda_summons import selected_cast

        raw=selected_cast(spell,flow=flow,selected=target)
        raw=raw[:16]+struct.pack('>Q',player.c.role['actor_id'])+raw[24:]
        received=self.pump(player,player.c.handle_request(0x172,raw))
        self.assertIn(spell,self.cast_ids(received))
        return received

    @staticmethod
    def cast_ids(packets):
        return {struct.unpack_from('>I',p,12)[0] for p in packets if fixture.op(p)==0x15f}

    def test_sheyue_nearby_cannon_visibility_survives_invitation_and_releases_seat(self):
        import fashion_sheyue as cannon
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave
        from test_fashion_panda_summons import selected_cast

        a,b,target=self.sheyue_cannon_pair()
        manager=a.c.fashion_summons
        group=manager.groups[cannon.ROOT]
        apparatus=group['cannon']
        spawn=apparatus['spawn']
        birth=build_buff_add(target,400110,target,2,0,run_forever=True)
        countdown=build_buff_add(target,cannon.COUNTDOWN,target,1,57000)
        actor=b.c.role['actor_id']
        init=self.pump(b)
        self.assertEqual(init.count(spawn),1)
        self.assertLess(init.index(spawn),init.index(birth))
        self.assertIn(countdown,init)
        self.assertNotIn(spawn,self.pump(a))
        self.assertNotIn(spawn,self.pump(b))
        request=selected_cast(cannon.SIT,flow=1,selected=target)
        request=request[:16]+struct.pack('>Q',actor)+request[24:]
        self.assertIn(0x17d,map(fixture.op,self.pump(b,b.c.handle_request(0x172,request))))

        self.sheyue_cast(a,cannon.INVITE,2,actor)
        invited=self.pump(b)
        self.assertNotIn(spawn,invited)
        self.assertNotIn(birth,invited)
        self.assertNotIn(countdown,invited)
        seated=self.sheyue_cast(b,cannon.SIT,3,target)
        occupied=apparatus['buffs']['400108']
        occupancy=bytes.fromhex(occupied['literal_native_add'])
        self.assertEqual(seated.count(occupancy),1)
        self.assertNotIn(occupancy,self.pump(b))

        observer_role=self.f.create(1)
        observer=self.fresh()
        self.ready(observer,observer_role)
        self.sample(observer,x=10030)
        entered=self.pump(observer)
        self.assertEqual(entered.count(spawn),1)
        self.assertIn(occupancy,entered)
        self.assertLess(entered.index(birth),entered.index(occupancy))
        passenger=b.c.active[0].entry_skills.state['buffs'][str(actor)]['400103']
        sit_pose=bytes.fromhex(passenger['literal_native_add'])
        self.assertNotIn(sit_pose,entered)
        self.assertEqual(self.pump(observer).count(sit_pose),1)

        self.now+=3.001
        self.sample(a);self.sample(b);self.sample(observer,x=10030)
        self.pump(b)
        controlled=self.sheyue_cast(a,cannon.CONTROL,4,target)
        private=bytes.fromhex(apparatus['buffs']['400102']['literal_native_add'])
        busy=bytes.fromhex(apparatus['buffs']['400107']['literal_native_add'])
        self.assertIn(private,controlled)
        self.pump(a)
        controller=a.c.role['actor_id']
        operation=a.c.active[0].entry_skills.state['buffs'][str(controller)]['400105']
        operating_pose=bytes.fromhex(operation['literal_native_add'])
        clear_operator=build_buff_remove(controller,400105,operation['serial'])
        seen=self.pump(observer)
        self.assertIn(busy,seen)
        self.assertNotIn(private,seen)
        self.assertEqual(seen.count(operating_pose),1)
        self.assertNotIn(operating_pose,self.pump(observer))
        self.now+=1.001
        self.sample(a);self.sample(b);self.sample(observer,x=10030)
        self.pump(a);self.pump(b)
        from skill_protocol import build_cast_visual_probe
        barrel=build_cast_visual_probe(cannon.BARREL,target,0,routine=0x101)
        shot=selected_cast(cannon.FIRE[1],flow=5,selected=target)
        shot=shot[:16]+struct.pack('>Q',controller)+shot[24:]
        replies=a.c.handle_request(0x172,shot)
        self.assertNotIn(barrel,self.pump(observer))
        self.assertEqual(self.pump(a,replies).count(barrel),1)
        ejected=self.pump(b)
        self.assertIn(20162628,self.cast_ids(ejected))
        self.assertEqual(ejected.count(barrel),1)
        self.assertNotIn(build_npc_leave(target),ejected)
        self.pump(b)
        self.pump(a)
        removed=build_buff_remove(target,400108,occupied['serial'])
        clear_passenger=build_buff_remove(actor,400103,passenger['serial'])
        for viewer in (b,observer):
            out=self.pump(viewer)
            self.assertEqual(out.count(removed),1)
            if viewer is observer:
                self.assertEqual(out.count(clear_passenger),1)
                self.assertEqual(out.count(barrel),1)
            else:
                self.assertNotIn(barrel,out)
            self.assertNotIn(build_npc_leave(target),out)
            self.assertNotIn(removed,self.pump(viewer))
        # Only the cannon is outside the visibility radius at this position.
        self.sample(observer,x=5005)
        lease=observer.c.team.lease
        scope=observer.c.fashion_summons._scope()
        native=observer.terrain.player_sample(scope[2],scope[0],scope[1])
        queued=self.registry.cannon_views.poll(lease,scope,native)
        teardown=[packet for packet in queued if packet.action in ('clear_birth','leave')]
        self.assertEqual([packet.action for packet in teardown],['clear_birth','leave'])
        self.assertEqual(self.pump(observer,teardown),[])
        out=self.pump(observer)
        from native_raid_actor_protocol import build_leave
        self.assertNotIn(build_leave(controller),out)
        self.assertIn(build_npc_leave(target),out)
        self.assertLess(out.index(clear_operator),out.index(build_buff_remove(target,400110,2)))
        self.assertLess(out.index(build_buff_remove(target,400110,2)),out.index(build_npc_leave(target)))
        self.sample(observer,x=10030)
        out=self.pump(observer)
        self.assertEqual(out.count(spawn),1)
        self.assertNotIn(occupancy,out)
        rebound=self.pump(observer)
        self.assertTrue(any(fixture.op(packet)==0x161 and
                            struct.unpack_from('>I',packet,24)[0]==400105 for packet in rebound))
        self.assertNotIn(sit_pose,rebound)
        self.assertNotIn(barrel,rebound)
        self.now+=3.001
        self.sample(a);self.sample(b);self.sample(observer,x=10030)
        self.pump(b)
        second=self.sheyue_cast(a,cannon.FIRE[0],6,target)
        self.assertEqual(second.count(barrel),1)
        self.assertEqual(self.pump(b).count(barrel),1)
        native=observer.terrain.player_sample(scope[2],scope[0],scope[1])
        delayed,=(p for p in self.registry.cannon_views.poll(lease,scope,native) if p.action=='cue')
        self.sample(observer,x=5005)
        self.assertNotIn(barrel,self.pump(observer))
        self.sample(observer,x=10030)
        self.assertNotIn(barrel,self.pump(observer))
        self.assertEqual(self.pump(observer,[delayed]),[])
        self.now=group['until']
        self.sample(a);self.sample(b);self.sample(observer,x=10030)
        self.pump(a)
        for viewer in (b,observer):
            self.assertEqual(self.pump(viewer).count(build_npc_leave(target)),1)
            self.assertNotIn(build_npc_leave(target),self.pump(viewer))

    def launch_sheyue_recoil(self,a,b,target):
        import fashion_sheyue as cannon
        from fashion_sheyue_firing import RETURN_ROOT
        from skill_protocol import build_cast_visual_probe

        self.sheyue_cast(a,cannon.WASH,2,target)
        self.now+=2.766
        self.sample(a,air=False);self.sample(b)
        self.pump(a);self.pump(b)
        self.now+=.101
        barrel=build_cast_visual_probe(cannon.BARREL,target,0,routine=0x101)
        fired=self.pump(a)
        self.assertIn(RETURN_ROOT,self.cast_ids(fired))
        self.assertEqual(fired.count(barrel),1)
        self.assertEqual(self.pump(b).count(barrel),1)
        self.assertNotIn(barrel,self.pump(b))
        ticket=next(job['payload']['request_id'] for job in reversed(a.sent) if job['type']=='npc_height_query'
                    and all(point['key'].startswith('sheyue-launch:') for point in job['payload']['points']))
        self.answer_sheyue_height(a,ticket)
        self.assertIn(20162663,self.cast_ids(self.pump(a)))

    def test_sheyue_recoil_flight_is_shared_as_native_air_movement(self):
        a,b,target=self.sheyue_cannon_pair()
        self.launch_sheyue_recoil(a,b,target)
        self.assert_sheyue_peer_motion(a,b,20162664)

    def test_sheyue_launched_guest_is_shared_as_native_air_movement(self):
        import fashion_sheyue as cannon

        a,b,target=self.sheyue_cannon_pair()
        self.sample(b)
        self.sheyue_cast(a,cannon.INVITE,2,b.c.role['actor_id'])
        self.pump(b)
        self.sheyue_cast(b,cannon.SIT,3,target)
        self.pump(a)
        self.now+=3.001
        self.sample(a);self.sample(b)
        self.sheyue_cast(a,cannon.CONTROL,4,target)
        self.now+=1.001
        self.sample(a);self.sample(b)
        self.sheyue_cast(a,cannon.FIRE[1],5,target)
        self.assertIn(20162628,self.cast_ids(self.pump(b)))
        manager=b.c.fashion_summons
        self.answer_sheyue_height(b,manager.sheyue_guest_launch.query.ticket)
        self.now=manager.sheyue_guest_launch.due
        self.assertIn(20162634,self.cast_ids(self.pump(b)))
        self.assert_sheyue_peer_motion(b,a,20162635)

    def assert_sheyue_peer_motion(self,a,b,automatic_slide):
        from fashion_youyu_peers import Packet as PeerPacket
        from native_raid_actor_protocol import build_move, build_stop

        actor=a.c.role['actor_id']
        manager=a.c.fashion_summons
        self.sample(b)
        self.pump(a)
        view=self.peers._view(a.c.fashion_youyu.tx.lease)
        self.pump(b)

        def movement(batch):
            return [p for p in batch if fixture.op(p)==7 and struct.unpack_from('>Q',p,12)[0]==actor]

        # The actor is airborne, but the first sample has no controller motion values.
        self.sample(a,x=10020,z=3200,air=True)
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,air=True,air_motion=(0x40002,900.,600.,-200.,-1000.))
        self.pump(a)
        origin=(10000,20000,1500,0)
        takeoff=build_move(actor,(origin,origin),view.direction,speed=view.speed,air=(4,900,300,100,500))
        self.assertEqual(movement(self.pump(b)),[takeoff])
        self.assertEqual(movement(self.pump(b)),[])

        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40002,900.,600.,-200.,-1000.))
        self.pump(a)
        rise=build_move(actor,((10000,20000,1500,0),(10100,20000,1700,0)),view.direction,
                        speed=view.speed,air=(4,900,300,100,500))
        self.assertEqual(movement(self.pump(b)),[rise])

        self.now=manager.sheyue_flight.due
        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.sample(b)
        self.assertIn(automatic_slide,self.cast_ids(self.pump(a)))
        top=(10100,20000,1700,0)
        slide=build_move(actor,(top,top),view.direction,
                         speed=view.speed,air=(1,500,200,0,1000))
        watcher=b.c.fashion_youyu
        watcher.publish_current()
        delayed,=(frame for frame in self.peers.poll(watcher.tx.lease) if frame.kind=='move')
        self.assertEqual(delayed.packet,slide)
        self.sample(a,x=10100,z=3400,air=True)
        a.c.fashion_youyu.publish_current()
        self.assertEqual(self.pump(b,[PeerPacket(delayed)]),[])
        self.assertEqual(movement(self.pump(b)),[])
        self.sample(a,x=10100,z=3400,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.pump(a)
        self.assertEqual(movement(self.pump(b)),[slide])
        self.sample(a,x=10200,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.pump(a)
        ground=(10200,20000,1500,0)
        descend=build_move(actor,(top,ground),view.direction,speed=view.speed,air=(1,500,200,0,1000))
        self.assertEqual(movement(self.pump(b)),[descend])
        self.sample(a,x=10200,air=False)
        self.pump(a)
        self.assertIsNone(manager.sheyue_flight)
        self.pump(a)
        landed=build_stop(actor,ground,view.direction)
        self.assertEqual(movement(self.pump(b)),[landed])
        self.assertEqual(movement(self.pump(b)),[])

    def test_sheyue_shares_the_landing_animation_and_persistent_end_pose(self):
        from random import Random
        import fashion_sheyue as cannon
        from fashion_sheyue_flight import DIVE, LAND
        from native_buff_protocol import build_buff_add, build_buff_remove

        a,b,target=self.sheyue_cannon_pair()
        self.launch_sheyue_recoil(a,b,target)
        actor=a.c.role['actor_id']
        manager=a.c.fashion_summons
        self.now=manager.sheyue_flight.due
        self.sample(a,z=4600,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.sample(b)
        self.pump(a);self.pump(b)
        self.now+=1.501
        self.sample(a,z=4300,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.sample(b)
        self.sheyue_cast(a,DIVE,3,0)
        self.pump(a);self.pump(b)

        self.now+=2.001
        self.sample(a,x=10010,z=3600,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.sample(b)
        self.pump(a);self.pump(b)
        entry=a.c.active[0].entry_skills
        entry.cosmetic_rng.seed(next(seed for seed in range(100) if Random(seed).randint(0,100)<=24))
        self.sample(a,x=10020,air=False)
        from test_fashion_panda_summons import selected_cast
        raw=selected_cast(LAND,flow=4)
        raw=raw[:16]+struct.pack('>Q',actor)+raw[24:]
        local=self.pump(a,a.c.handle_request(0x172,raw))
        touchdown,=(packet for packet in local if fixture.op(packet)==0x15f)
        self.assertEqual(touchdown[43:45],b'\x3a\x01')
        observed=self.pump(b)
        self.assertEqual(observed.count(touchdown),1)
        ground,=(packet for packet in observed if fixture.op(packet)==7 and packet[-7]==0)
        self.assertLess(observed.index(ground),observed.index(touchdown))
        self.assertNotIn(touchdown,self.pump(b))

        self.now=manager.sheyue_flight.due
        self.sample(a,x=10020,air=False);self.sample(b)
        self.pump(a);self.pump(a)
        pose=entry.state['buffs'][str(actor)]['400114']
        add=build_buff_add(actor,400114,actor,pose['serial'],0,statuses=((12,1),(54,1)),run_forever=True)
        self.assertEqual(self.pump(b).count(add),1)
        self.sample(b,x=20000)
        self.pump(b)
        self.sample(b)
        reentry=self.pump(b)
        self.assertIn(add,reentry)
        self.assertNotIn(touchdown,reentry)
        self.sheyue_cast(a,cannon.WASH,5,target)
        self.pump(a)
        removed=build_buff_remove(actor,400114,pose['serial'])
        self.assertEqual(self.pump(b).count(removed),1)
        self.assertNotIn(removed,self.pump(b))

    def wenxin_reading_pair(self):
        import fashion_wenxin as wenxin
        import fashion_wenxin_reading as reading
        from native_buff_protocol import build_buff_add
        from test_fashion_panda_summons import request as placement, selected_cast

        a,b,actor,guest=self.duet_pair(wenxin.ROOT,wenxin.ROOT,invite=False)
        manager=a.c.fashion_summons
        manager.clock=lambda:self.now
        b.c.fashion_summons.clock=lambda:self.now
        self.pump(a,a.c.handle_request(0x172,placement(actor=actor,spell=wenxin.ROOT)))
        ticket=manager.pending['ticket']
        height=next(job['payload'] for job in a.sent if job['type']=='npc_height_query'
                    and job['payload']['request_id']==ticket)
        points=[dict(point,ok=True,wire_z=1500,physical_z=3000,z_factor=2) for point in height['points']]
        self.assertTrue(a.terrain.receive(dict(height,kind='npc_height_result',points=points)))
        self.pump(a)
        query=next(job['payload'] for job in reversed(a.sent) if job['type']=='fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
            cylinder_ok=True,summon_ok=True,sample_sequence=a.sequence)))
        self.pump(a)
        group=manager.groups[wenxin.ROOT]
        table,=group['actors']
        desk=group['wenxin']
        spawn=desk['spawn']
        layout=build_buff_add(table,wenxin.TABLE,actor,1,299000)
        first=self.pump(b)
        self.assertEqual(first.count(spawn),1)
        self.assertIn(layout,first)
        self.assertLess(first.index(spawn),first.index(layout))

        def request_for(player,spell,flow,target):
            raw=selected_cast(spell,flow=flow,selected=target)
            return raw[:16]+struct.pack('>Q',player.c.role['actor_id'])+raw[24:]

        def perform(player,spell,flow,target):
            raw=request_for(player,spell,flow,target)
            received=self.pump(player,player.c.handle_request(0x172,raw))
            self.assertIn(spell,self.cast_ids(received))
            return received

        staged=perform(a,wenxin.STAGE,2,table)
        self.pump(a)
        host_pose=next(p for p in staged if fixture.op(p)==0x161 and p[24:28]==struct.pack('>I',wenxin.POSE))
        self.assertEqual(self.pump(b).count(host_pose),1)
        perform(a,wenxin.INVITE,3,guest)
        invited=self.pump(b)
        self.assertNotIn(spawn,invited)
        self.assertNotIn(host_pose,invited)
        self.assertTrue(any(fixture.op(p)==0x161 and p[24:28]==struct.pack('>I',wenxin.INVITED)
                            for p in invited))
        joined=perform(b,wenxin.JOIN,4,table)
        self.pump(b)
        guest_pose=next(p for p in joined if fixture.op(p)==0x161 and p[24:28]==struct.pack('>I',wenxin.GUEST_POSE))
        self.assertEqual(self.pump(a).count(guest_pose),1)
        self.assertNotIn(guest_pose,self.pump(a))
        perform(a,reading.BEGIN,5,table)
        self.pump(b)
        perform(b,reading.AGREE,6,table)
        self.pump(a)
        return SimpleNamespace(a=a,b=b,actor=actor,guest=guest,group=group,table=table,
                               host_pose=host_pose,guest_pose=guest_pose,request=request_for,perform=perform)

    def test_wenxin_table_and_both_seats_are_visible_with_their_original_lifetimes(self):
        import fashion_wenxin as wenxin
        import fashion_wenxin_reading as reading
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave
        from skill_protocol import build_cast_visual_probe
        from static.mall.emulate_empty_actor import CPU

        pair=self.wenxin_reading_pair()
        a,b,actor,guest=pair.a,pair.b,pair.actor,pair.guest
        group,table=pair.group,pair.table
        desk=group['wenxin']
        spawn=desk['spawn']
        layout=build_buff_add(table,wenxin.TABLE,actor,1,299000)
        host_pose,guest_pose=pair.host_pose,pair.guest_pose
        request_for,perform=pair.request,pair.perform
        old_start,=perform(a,reading.HOST_START,7,table)
        self.assertEqual(self.pump(b).count(old_start),1)

        self.now+=.2
        observer_role=self.f.create(1)
        observer=self.fresh()
        self.ready(observer,observer_role)
        self.sample(observer,x=10030)
        first=self.pump(observer)
        remain=build_buff_add(table,wenxin.TABLE,actor,1,298800)
        self.assertEqual(first.count(spawn),1)
        self.assertIn(remain,first)
        self.assertNotIn(layout,first)
        self.assertNotIn(host_pose,first)
        self.assertNotIn(guest_pose,first)
        seen=self.pump(observer)
        from native_buff_protocol import buff_add_with_remaining_lifetime
        for pose in (host_pose,guest_pose):
            self.assertIn(buff_add_with_remaining_lifetime(pose,299800),seen)
        self.assertNotIn(reading.LOT_NOTICE,map(fixture.op,[*first,*seen]))
        self.assertNotIn(reading.HOST_START,self.cast_ids([*first,*seen]))

        self.pump(b)
        for player,skill,flow in ((a,reading.HOST_START,8),(b,reading.GUEST_START,8)):
            start=build_cast_visual_probe(skill,player.c.role['actor_id'],flow,routine=0x101,caster_direction=0.)
            request=request_for(player,skill,flow,table)
            opening=player.c.handle_request(0x172,request)
            self.assertEqual(opening,[start])
            for recipient in (a,b,observer):
                if recipient is not player:
                    self.assertNotIn(start,self.pump(recipient))
            received,=self.pump(player,opening)
            self.assertEqual(received,start)
            self.assertEqual(CPU(received[12:]).run(0x3BEFEF0),(0,len(received)-12))
            for recipient in (a,b,observer):
                if recipient is not player:
                    self.assertEqual(self.pump(recipient).count(start),1,(skill,recipient.c.role['actor_id']))
            self.assertEqual(player.c.handle_request(0x172,request),[])
            for recipient in (a,b,observer):
                self.assertNotIn(skill,self.cast_ids(self.pump(recipient)))
        self.assertIn(reading.LOT_NOTICE,map(fixture.op,perform(a,reading.DRAW,9,table)))
        self.assertIn(reading.LOT_NOTICE,map(fixture.op,perform(b,reading.DRAW,9,table)))
        self.assertNotIn(reading.LOT_NOTICE,map(fixture.op,self.pump(observer)))

        perform(a,reading.END,11,table)

        left=build_buff_remove(table,wenxin.TABLE,1)
        host_remove=build_buff_remove(actor,wenxin.POSE,int.from_bytes(host_pose[36:40],'big'))
        guest_remove=build_buff_remove(guest,wenxin.GUEST_POSE,int.from_bytes(guest_pose[36:40],'big'))
        self.now=desk['until']
        self.sample(a);self.sample(b,x=10010);self.sample(observer,x=10030)
        self.pump(a);self.pump(b)
        ending=self.pump(observer)
        self.assertLess(ending.index(host_remove),ending.index(left))
        self.assertLess(ending.index(guest_remove),ending.index(left))
        self.assertNotIn(build_npc_leave(table),ending)
        self.now=group['until']
        self.sample(a);self.sample(observer,x=10030)
        self.pump(a)
        self.assertEqual(self.pump(observer).count(build_npc_leave(table)),1)

    def check_wenxin_queued_starts(self,retirement):
        from copy import deepcopy
        from math import dist
        import fashion_wenxin as wenxin
        import fashion_wenxin_reading as reading
        from fashion_youyu_peers import Packet, VISIBLE_RADIUS
        from literal_skill_books import outgoing

        pair=self.wenxin_reading_pair()
        a,b=pair.a,pair.b
        observer_role=self.f.create(1)
        observer=self.fresh()
        self.ready(observer,observer_role)
        self.sample(observer,x=10030)
        self.pump(observer);self.pump(observer)
        self.pump(a);self.pump(b)
        host_start,=pair.perform(a,reading.HOST_START,7,pair.table)
        guest_start,=pair.perform(b,reading.GUEST_START,8,pair.table)
        starts=(host_start,guest_start)
        queued=[]
        for player,expected in ((a,[guest_start]),(b,[host_start]),(observer,list(starts))):
            packets=[Packet(frame) for frame in self.peers.poll(player.c.team.lease) if frame.packet in starts]
            self.assertEqual(packets,expected,(retirement,player.c.role['actor_id']))
            queued.append((player,packets))
        if retirement=='end':
            pair.perform(a,reading.END,9,pair.table)
        elif retirement in ('host_leave','guest_leave'):
            player,pose=(a,wenxin.POSE) if retirement=='host_leave' else (b,wenxin.GUEST_POSE)
            entry=player.c.active[0].entry_skills
            outgoing(entry,dict(id=95125,fixed_categories=(0,0,0,0)),entry.state,
                     dict(scope=entry.scope),[],deepcopy(entry.state))
            self.assertNotIn(str(pose),entry.state['buffs'][str(entry.actor)])
        else:
            self.sample(observer,x=5011)
            self.assertTrue(observer.c.fashion_youyu.publish_current())
            view=self.peers._view(observer.c.team.lease)
            for player in (a,b):
                self.assertTrue(self.peers._visible(view,self.peers._view(player.c.team.lease)))
            self.assertGreater(dist(view.physical[:3],pair.group['wenxin']['position']),VISIBLE_RADIUS)
        for player,packets in queued:
            expected=packets if retirement=='range' and player is not observer else []
            self.assertEqual(self.pump(player,packets),expected)
            self.assertEqual(self.pump(player,packets),[])
            self.assertTrue(set(starts).isdisjoint(self.pump(player)))
        if retirement=='range':
            self.sample(observer,x=10030)
            restored=[*self.pump(observer),*self.pump(observer)]
            for pose in (pair.host_pose,pair.guest_pose):
                self.assertIn(pose,restored)
            self.assertTrue(set(starts).isdisjoint(restored))
            for player,packets in queued:
                self.assertEqual(self.pump(player,packets),[])

    def test_wenxin_queued_starts_are_retired_by_end(self):
        self.check_wenxin_queued_starts('end')

    def test_wenxin_queued_starts_are_retired_when_host_leaves(self):
        self.check_wenxin_queued_starts('host_leave')

    def test_wenxin_queued_starts_are_retired_when_guest_leaves(self):
        self.check_wenxin_queued_starts('guest_leave')

    def test_wenxin_queued_starts_are_retired_when_observer_leaves_view(self):
        self.check_wenxin_queued_starts('range')

    def test_yaoyan_loli_male_keeps_target_and_same_root_with_original_behavior_override(self):
        from fashion_youyu_protocol import YAOYAN
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2490877,YAOYAN,models=(2,0))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=YAOYAN)),[])
        received=self.duet_packets(a,b)
        for player,packets in zip((a,b),received):
            phases=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==YAOYAN]
            self.assertEqual([struct.unpack_from('>IQQBQHH',p,12)for p in phases],
                             [(YAOYAN,actor,0,1,target,71,1),(YAOYAN,actor,0,1,target,71,0x101)])
            self.assertEqual(phases[1][-15:-8],struct.pack('>BiBB',59,20182873,58,0))
            own=player.c.role['actor_id']
            buffs=player.c.active[0].entry_skills.state['buffs'][str(own)]
            self.assertEqual({bid:row['original_lifetime_literal']for bid,row in buffs.items()},
                             {'400256':38600,'1080':38600,'400690':38600})
        self.assertEqual(a.c.world_mobs.cooldowns.get(YAOYAN),self.now+40)
        self.assertNotIn(YAOYAN,b.c.world_mobs.cooldowns)

    def test_qianyuan_publishes_target_tie_until_source_changes_scene(self):
        from fashion_youyu_protocol import QIANYUAN
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2490859,QIANYUAN,models=(0,0))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=QIANYUAN)),[])
        query=a.sent[-1]
        self.assertEqual(query['type'],'fashion_placement_query')
        self.assertEqual(query['payload']['target_actor'],str(target))
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query['payload'],kind='fashion_placement_result',
            known=True,cylinder_ok=True,summon_ok=None,sample_sequence=a.sequence)))
        received=self.duet_packets(a,b)
        source_entry=a.c.active[0].entry_skills
        target_entry=b.c.active[0].entry_skills
        tie=target_entry.state['buffs'][str(target)]['400676']
        add=build_buff_add(target,400676,actor,tie['serial'],0,run_forever=True)
        for packets in received:
            self.assertEqual(packets.count(add),1)
            default=next(packet for packet in packets if packet[4:8]==b'\x00\x00\x01\x5f'
                         and struct.unpack_from('>HH',packet,41)==(71,0x101))
            self.assertEqual(default[-15:-8],struct.pack('>BiBB',59,20182851,58,0))
        self.assertNotIn('400676',source_entry.state['buffs'][str(actor)])
        self.assertEqual(a.c.world_mobs.cooldowns.get(QIANYUAN),self.now+10)

        self.now+=9.3
        self.sample(a);self.sample(b,x=10010)
        self.pump(a);self.pump(b)
        self.assertEqual(set(target_entry.state['buffs'][str(target)]),{'400676'})
        remove=build_buff_remove(target,400676,tie['serial'])
        a.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertFalse(self.registry.peers[a.c.team.lease.token].ready)
        self.assertEqual(self.pump(b).count(remove),1)
        self.assertNotIn('400676',target_entry.state['buffs'].get(str(target),{}))
        self.assertNotIn(remove,self.pump(b))

    def test_holding_hands_recipient_can_release_without_learning_the_book(self):
        from fashion_holding_hands import ROOT, RELEASE, STATUSES
        from fashion_temporary_skills import grants
        from fashion_youyu_protocol import cast as cast_reply
        from native_buff_protocol import build_buff_add,build_buff_remove
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(ROOT,ROOT)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT)),[])
        ae,be=(s.c.active[0].entry_skills for s in (a,b))
        received=self.duet_packets(a,b)
        first=ae.state['buffs'][str(actor)]['400699']
        second=be.state['buffs'][str(target)]['400700']
        start=cast_reply(ROOT,actor,target,71,routine=0x101,direction=1.25)
        for packets in received:
            self.assertEqual(packets.count(start),1)
            self.assertEqual(packets.count(build_buff_add(actor,400699,target,first['serial'],0,
                statuses=STATUSES,run_forever=True)),1)
            self.assertEqual(packets.count(build_buff_add(target,400700,actor,second['serial'],0,
                statuses=STATUSES,run_forever=True)),1)
        self.assertEqual(grants(be,be.state)[RELEASE],{ROOT})
        self.assertEqual(b.c.handle_request(0x172,cast(target,0,sid=RELEASE,flow=72)),[])
        default=cast_reply(RELEASE,target,None,72,routine=0x101,direction=1.25)
        for packets in self.duet_packets(a,b):
            self.assertEqual(packets.count(build_buff_remove(actor,400699,first['serial'])),1)
            self.assertEqual(packets.count(build_buff_remove(target,400700,second['serial'])),1)
            self.assertEqual(packets.count(default),1)
        self.assertNotIn(RELEASE,grants(be,be.state))
        self.assertNotIn('400699',ae.state['buffs'].get(str(actor),{}))
        rejected=b.c.handle_request(0x172,cast(target,0,sid=RELEASE,flow=73))
        self.assertTrue(rejected)
        self.assertFalse(be.last_result['accepted'])

    def test_holding_hands_male_pair_clears_on_partner_transfer(self):
        from fashion_holding_hands import ROOT, RELEASE
        from fashion_temporary_skills import grants
        from native_buff_protocol import build_buff_remove
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(ROOT,ROOT,models=(0,0))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT)),[])
        self.duet_packets(a,b)
        ae=a.c.active[0].entry_skills;be=b.c.active[0].entry_skills
        self.assertIn('400708',be.state['buffs'][str(target)])
        self.assertNotIn('400700',be.state['buffs'][str(target)])
        first=ae.state['buffs'][str(actor)]['400699']
        b.c.transfer_scene(route(39)['location'],prepare=False)
        packet=build_buff_remove(actor,400699,first['serial'])
        self.assertEqual(self.pump(a).count(packet),1)
        self.assertNotIn(RELEASE,grants(ae,ae.state))
        self.assertNotIn(packet,self.pump(a))

    def held_flight_pair(self):
        from fashion_holding_hands import ROOT
        from fashion_paired_flight import ENABLE, HELD_ENTRY, MODE
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(ROOT,ROOT,source_level=50,extra_books=(2460114,))
        source=a.c.fashion_youyu
        toggle=struct.pack('>IIHBffQB',ENABLE,ENABLE,70,3,1.25,0.,0,0)
        self.pump(a,a.c.handle_request(0x172,self.owned(a,0x172,toggle,70)))
        self.duet_packets(a,b)
        self.assertIn(str(MODE),source.entry.state['buffs'][str(actor)])
        self.assertNotIn(HELD_ENTRY,self.peers._view(source.tx.lease).learned)

        replies=a.c.handle_request(0x172,cast(actor,target,sid=ROOT))
        self.assertEqual(replies,[],source.entry.last_result)
        self.duet_packets(a,b)
        passenger=b.c.fashion_youyu
        self.assertIn(HELD_ENTRY,self.peers._view(source.tx.lease).learned)
        self.assertNotIn(HELD_ENTRY,self.peers._view(passenger.tx.lease).learned)
        return a,b,source,passenger

    def test_held_flight_permission_tracks_the_initiator_mode_and_original_hand_instance(self):
        import copy
        from fashion_holding_hands import RELEASE
        from fashion_paired_flight import HELD_ENTRY, MODE
        from fashion_temporary_skills import changes, grants
        from fashion_youyu_effects import quote_held_takeoff
        from native_buff_protocol import build_buff_remove
        from native_entry_skills import RESOURCE_INDEX
        from test_fashion_youyu_cast import request as cast

        a,b,source,passenger=self.held_flight_pair()
        actor,target=source.entry.actor,passenger.entry.actor

        state=source.entry.state
        disabled=copy.deepcopy(state)
        del disabled['buffs'][str(actor)][str(MODE)]
        self.assertNotIn(HELD_ENTRY,grants(source.entry,disabled))
        self.assertEqual(changes(source.entry,state,disabled),[])

        initiator=source.manager.snapshots[source.tx.lease.token]
        guest=source.manager.snapshots[passenger.tx.lease.token]
        old_states=copy.deepcopy((state,passenger.entry.state))
        setup=quote_held_takeoff(initiator,guest,entry=source.entry)
        self.assertEqual(setup['mode_serial'],state['buffs'][str(actor)][str(MODE)]['serial'])
        first,bind,rise,slide=setup['stages']
        self.assertEqual([(step['skill'],step['hold_ms']) for step in setup['stages']],
                         [(1200031,200),(1200032,200),(1200033,5100),(1200034,1000)])
        def buffs(step):
            return {rid:active for rid,active,_ in step['buffs']}
        first_buffs=buffs(first)
        self.assertIn('400699',first_buffs[actor])
        self.assertNotIn('400700',first_buffs[target])
        self.assertEqual(first_buffs[target]['18094']['source'],actor)
        self.assertEqual(first_buffs[actor]['18095']['source'],actor)
        self.assertIn(build_buff_remove(target,400700,old_states[1]['buffs'][str(target)]['400700']['serial']),
                      first['packets'])
        bound=buffs(bind)
        self.assertNotIn('400699',bound[actor])
        self.assertEqual(bound[target]['18091']['source'],actor)
        self.assertEqual(bound[actor]['18090']['source'],target)
        self.assertIn('18092',bound[actor])
        self.assertEqual(bind['callbacks'],(('EventSource','EventSource',1200051,1000),))
        mana=RESOURCE_INDEX['Mana']
        before_mana=initiator.context['powers'][mana]
        self.assertEqual(rise['costs'],{mana:(before_mana[0]-50,before_mana[1])})
        self.assertEqual(rise['mana_restore_delay_ms'],4000)
        self.assertEqual(buffs(rise)[actor]['11052']['layers'],9)
        self.assertIn(('Soar',('1500','3000','1','4.0')),rise['motion'])
        self.assertEqual(rise['callbacks'],(('EventTarget','EventTarget',1200052,2000),))
        self.assertEqual(slide['motion'],(('Slide',('0','1000','1','0','10000','False')),))
        self.assertEqual(slide['costs'],{})
        self.assertEqual(source.host.store.state.powers[mana],before_mana)
        self.assertEqual((source.entry.state,passenger.entry.state),old_states)

        self.sample(b,x=10201)
        distant=passenger.publish_current()
        self.assertTrue(distant)
        with self.assertRaisesRegex(ValueError,'target_out_of_range'):
            quote_held_takeoff(initiator,source.manager.snapshots[passenger.tx.lease.token],entry=source.entry)
        self.sample(b,x=10010)
        self.assertTrue(passenger.publish_current())

        store=source.host.store
        draft=copy.deepcopy(store.state)
        draft.powers[mana]=(49,before_mana[1])
        store._commit(draft)
        self.assertTrue(source.publish_current())
        with self.assertRaisesRegex(ValueError,'NeedsCostExtraFunc'):
            quote_held_takeoff(source.manager.snapshots[source.tx.lease.token],
                               source.manager.snapshots[passenger.tx.lease.token],entry=source.entry)
        self.assertEqual(store.state.powers[mana],(49,before_mana[1]))
        self.assertEqual((source.entry.state,passenger.entry.state),old_states)

        self.assertEqual(b.c.handle_request(0x172,cast(target,0,sid=RELEASE,flow=72)),[])
        self.duet_packets(a,b)
        self.assertIn(str(MODE),source.entry.state['buffs'][str(actor)])
        self.assertNotIn(HELD_ENTRY,self.peers._view(source.tx.lease).learned)
        with self.assertRaises(ValueError):
            quote_held_takeoff(initiator,guest,entry=source.entry)

    def test_held_flight_commits_each_phase_and_retries_a_failed_mana_write_once(self):
        from unittest.mock import patch
        from fashion_paired_flight import CHECKPOINT
        from native_basic_attacks import ROOTS
        from native_buff_protocol import build_buff_remove
        from native_dungeon_packets import build_unit_powers
        from native_entry_skills import RESOURCE_INDEX
        from native_travel_catalog import route

        a,b,source,passenger=self.held_flight_pair()
        actor,target=source.entry.actor,passenger.entry.actor
        mana=RESOURCE_INDEX['Mana']
        store=source.host.store
        before,maximum=store.state.powers[mana]
        source_combo=str(ROOTS[source.entry.profile['id']])
        passenger_combo=str(ROOTS[passenger.entry.profile['id']])
        source.entry.state['combos'].update({source_combo: 1, '1200030': 1})
        passenger.entry.state['combos'][passenger_combo]=1
        self.assertTrue(source.publish_current())
        self.assertTrue(passenger.publish_current())

        def begin(index):
            guest=source.manager.snapshots[passenger.tx.lease.token]
            return source.start_held_phase(guest,'held-test',index)

        def stamp(owner):
            return owner.entry.state['status'][CHECKPOINT]

        self.assertEqual(begin(0).common['stage'],1200031)
        self.now+=.025
        self.duet_packets(a,b)
        self.assertEqual(stamp(source),stamp(passenger))
        self.assertEqual(stamp(source)['phase'],1)
        self.assertAlmostEqual(stamp(source)['due'],self.now+.2)
        self.assertIn('400699',source.entry.state['buffs'][str(actor)])
        self.assertNotIn('400700',passenger.entry.state['buffs'][str(target)])
        self.assertIn(source_combo,source.entry.state['combos'])
        with self.assertRaisesRegex(ValueError,'not due'):
            begin(1)

        self.now=stamp(source)['due']
        self.duet_packets(a,b)
        self.assertEqual(begin(1).common['stage'],1200032)
        self.duet_packets(a,b)
        self.assertEqual(stamp(source)['phase'],2)
        self.assertNotIn('400699',source.entry.state['buffs'][str(actor)])
        self.assertEqual(passenger.entry.state['buffs'][str(target)]['18091']['source'],actor)
        self.assertEqual(store.state.powers[mana],(before,maximum))
        self.assertEqual(source.entry.state['combos'],{'1200030': 1})
        self.assertEqual(passenger.entry.state['combos'],{passenger_combo: 1})

        source.entry.state['combos'][source_combo]=1
        self.now=stamp(source)['due']
        self.duet_packets(a,b)
        with patch.object(store,'_commit',side_effect=OSError('test write failure')):
            self.assertEqual(begin(2).common['stage'],1200033)
            failed=self.duet_packets(a,b)
        self.assertEqual(stamp(source)['phase'],2)
        self.assertEqual(stamp(passenger)['phase'],2)
        self.assertEqual(store.state.powers[mana],(before,maximum))
        self.assertNotIn('11052',source.entry.state['buffs'][str(actor)])
        self.assertIn(source_combo,source.entry.state['combos'])
        feedback=build_unit_powers(actor,powers={mana:(before-50,maximum)})
        self.assertNotIn(feedback,failed[0])

        begin(2)
        replies=self.duet_packets(a,b)
        self.assertEqual(replies[0].count(feedback),1)
        self.assertEqual(store.state.powers[mana],(before-50,maximum))
        self.assertEqual(source.entry.state['status']['mana_restore_at'],self.now+4)
        self.assertEqual(stamp(source)['phase'],3)
        self.assertEqual(source.entry.state['combos'],{'1200030': 1})
        self.assertEqual(passenger.entry.state['combos'],{passenger_combo: 1})
        with self.assertRaisesRegex(ValueError,'checkpoint has changed'):
            begin(2)

        self.now=stamp(source)['due']
        self.duet_packets(a,b)
        before_slide=store.state.powers[mana]
        self.assertEqual(begin(3).common['stage'],1200034)
        self.duet_packets(a,b)
        self.assertEqual(stamp(source)['phase'],4)
        self.assertEqual(stamp(source),stamp(passenger))
        self.assertEqual(store.state.powers[mana],before_slide)

        active=source.entry.state['buffs'][str(actor)]
        flight_serial=active['18090']['serial']
        source.entry.add_buff(source.entry.state,actor,11052,7000,[],layers=1)
        unrelated_serial=active['11052']['serial']
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertEqual(self.pump(a).count(build_buff_remove(actor,18090,flight_serial)),1)
        self.assertNotIn(CHECKPOINT,source.entry.state['status'])
        self.assertIn('18089',active)
        self.assertEqual(active['11052']['serial'],unrelated_serial)

    def test_held_flight_shortcut_runs_all_phases_and_retires_after_ground_sample(self):
        from unittest.mock import patch
        from fashion_paired_flight import CHECKPOINT, HELD_ENTRY
        from common_motion_protocol import append_events,build_descend_event
        from native_dungeon_packets import build_unit_powers
        from skill_protocol import build_cast_visual_probe

        a,b,source,passenger=self.held_flight_pair()
        actor,target=source.entry.actor,passenger.entry.actor
        before,maximum=source.host.store.state.powers[1]
        flow,direction=75,1.25
        body=struct.pack('>IIHBffQB',HELD_ENTRY,HELD_ENTRY,flow,3,direction,0.,0,0)
        req=self.owned(a,0x172,body,flow)
        self.assertEqual(a.c.handle_request(0x172,req),[])
        self.assertEqual(a.c.handle_request(0x172,req),[])
        replies=self.duet_packets(a,b)
        ack=build_cast_visual_probe(HELD_ENTRY,actor,flow,routine=1,caster_direction=direction)
        self.assertEqual(replies[0].count(ack),1)
        for index,skill in enumerate((1200032,1200033,1200034),2):
            stamp=source.entry.state['status'][CHECKPOINT]
            self.assertEqual(stamp['phase'],index-1)
            self.now=stamp['due']
            if skill == 1200033:
                failed = [[], []]
                debit_writes=[]
                save=source.host.store._commit
                def fail_debit(draft):
                    if draft.powers[1]==(before-50,maximum):
                        debit_writes.append(draft)
                        raise OSError('temporary save failure')
                    return save(draft)
                with patch.object(source.host.store, '_commit', side_effect=fail_debit):
                    for _ in range(8):
                        for sent, packets in zip(failed, self.duet_packets(a, b, rounds=1), strict=True):
                            sent.extend(packets)
                        if debit_writes:
                            break
                self.assertEqual(len(debit_writes), 1)
                self.assertEqual(source.host.store.state.powers[1], (before, maximum))
                for owner in (source, passenger):
                    self.assertEqual(owner.entry.state['status'][CHECKPOINT]['phase'], 2)
                self.assertFalse(any(fixture.op(p) == 0x15f and int.from_bytes(p[12:16], 'big') == skill
                                     for packets in failed for p in packets))
            received=self.duet_packets(a,b)
            for sent,more in zip(replies,received,strict=True):sent.extend(more)
            default=build_cast_visual_probe(skill,actor,flow,routine=0x101,caster_direction=direction,
                                             target=None if skill==1200034 else target)
            if skill==1200034:
                default=append_events(default,(build_descend_event(gravity=1000,speed_factor=1.,
                    velocity=0,velocity_max=0,start_time=0),))
            for packets in received:self.assertEqual(packets.count(default),1)
            if skill==1200033:
                pending=source.entry.state['status'][CHECKPOINT]['callbacks']
                self.assertEqual([call[:2] for call in pending],[(actor,1200051),(target,1200052)])
                for rid,child,due in pending:
                    self.now=due
                    if child==1200052:
                        self.sample(a);self.sample(b,x=10010)
                        self.assertTrue(passenger.publish_current())
                        self.pump(a)
                        self.assertTrue(source.tx.blocked)
                        self.sample(b,x=10030)
                        self.pump(b)
                    self.duet_packets(a,b,target_x=10030 if child==1200052 else 10010,rounds=16)
                    self.assertIn(CHECKPOINT,source.entry.state['status'],(child,source.entry.last_result))
                    self.assertNotIn(child,[call[1] for call in source.entry.state['status'][CHECKPOINT]['callbacks']])
                self.assertEqual(passenger.entry.state['buffs'][str(target)]['18096']['source'],target)
        self.assertEqual(replies[0].count(build_unit_powers(actor,powers={1:(before-50,maximum)})),1)
        self.assertEqual(a.c.handle_request(0x172,req),[])
        self.assertEqual(source.host.store.state.powers[1],(before-50,maximum))
        self.now=source.entry.state['status'][CHECKPOINT]['due']
        self.sample(a,air=True);self.sample(b,x=10010)
        self.pump(a);self.pump(b)
        self.assertIn(CHECKPOINT,source.entry.state['status'])
        self.sample(a,air=False);self.sample(b,x=10010)
        self.pump(a);self.pump(b)
        for owner in (source,passenger):self.assertNotIn(CHECKPOINT,owner.entry.state['status'])

    def test_ordinary_paired_flight_runs_original_rise_callback_and_slide(self):
        from unittest.mock import patch
        from common_motion_protocol import append_events,build_descend_event
        from fashion_paired_flight import CANCEL,CHECKPOINT,ENABLE,ORDINARY_ENTRY,ORDINARY_RISE,ORDINARY_SLIDE
        from skill_protocol import build_cast_visual_probe
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(2460114,ENABLE,source_level=50,invite=False)
        source,passenger=a.c.fashion_youyu,b.c.fashion_youyu
        toggle=struct.pack('>IIHBffQB',ENABLE,ENABLE,70,3,1.25,0.,0,0)
        self.pump(a,a.c.handle_request(0x172,self.owned(a,0x172,toggle,70)))
        received=[[],[]]
        def settle(rounds=8,*,x=10010,mode=3,free=True,air=None):
            for _ in range(rounds):
                self.sample(a,link_free=True,air=air)
                received[0].extend(self.pump(a))
                self.sample(b,x=x,action_mode=mode,link_free=free,z_factor=1)
                received[1].extend(self.pump(b))

        before,maximum=source.host.store.state.powers[1]
        for options in (dict(mode=6),dict(free=False),dict(x=10601)):
            settle(2,**options)
            rejected=a.c.handle_request(0x172,cast(actor,target,sid=ORDINARY_ENTRY))
            self.assertTrue(rejected,source.entry.last_result)
            self.assertFalse(source.entry.last_result['accepted'])
            self.assertEqual(source.host.store.state.powers[1],(before,maximum))

        settle(2)
        raced=cast(actor,target,sid=ORDINARY_ENTRY,flow=74)
        self.assertEqual(a.c.handle_request(0x172,raced),[])
        self.sample(b,x=10010,action_mode=6,link_free=True)
        with patch.object(source.host.store,'_commit',wraps=source.host.store._commit) as write:
            settle(mode=6)
            self.assertTrue(all(args[0].powers[1]==(before,maximum) for args,_ in write.call_args_list))
        self.assertFalse(source.entry.last_result['accepted'],source.entry.last_result)
        self.assertEqual(source.host.store.state.powers[1],(before,maximum))

        settle(2)
        req=cast(actor,target,sid=ORDINARY_ENTRY,flow=75)
        replies=a.c.handle_request(0x172,req)
        self.assertEqual(replies,[],source.entry.last_result)
        self.assertIn(('Soar',('1500','3000','1','2.0')),source.tx.active.effects.common['motion'])
        replies=a.c.handle_request(0x172,req)
        self.assertEqual(replies,[],source.entry.last_result)
        settle()
        self.assertTrue(source.entry.last_result['accepted'],source.entry.last_result)
        stamp=source.entry.state['status'][CHECKPOINT]
        self.assertEqual(stamp,passenger.entry.state['status'][CHECKPOINT])
        self.assertEqual(stamp['phase'],1)
        self.assertAlmostEqual(stamp['due']-self.now,5.1)
        self.assertEqual(source.host.store.state.powers[1],(before-50,maximum))
        self.assertEqual(source.entry.state['buffs'][str(actor)]['11052']['layers'],9)
        linked=passenger.entry.state['buffs'][str(target)]['18091']
        self.assertEqual(linked['source'],actor)
        self.assertEqual(linked['lifetime_policy'],'offline-scene-until-clear')
        self.assertEqual(bytes.fromhex(linked['literal_native_add'])[40],1)
        ack=build_cast_visual_probe(ORDINARY_ENTRY,actor,75,routine=1,caster_direction=1.25,target=target)
        rise=build_cast_visual_probe(ORDINARY_RISE,actor,75,routine=0x101,caster_direction=1.25,target=target)
        self.assertEqual(received[0].count(ack),1)
        self.assertEqual([packets.count(rise) for packets in received],[1,1])
        from native_buff_protocol import build_buff_remove
        from native_raid_actor_protocol import build_leave

        role=self.f.create(1)
        observer=self.fresh()
        self.ready(observer,role)
        observer.c.active[0].entry_skills.clock=lambda:self.now
        def observe(x,rounds=2):
            packets=[]
            for _ in range(rounds):
                self.sample(observer,x=x)
                packets.extend(self.pump(observer))
            return packets

        linked_packet=bytes.fromhex(linked['literal_native_add'])
        unlink=build_buff_remove(target,linked['id'],linked['serial'])
        self.assertEqual([packets.count(linked_packet) for packets in received],[1,1])
        sampled=observe(15007)
        self.assertNotIn(linked_packet,sampled)
        self.assertTrue(any(fixture.op(p)==0x579 and int.from_bytes(p[46:54],'big')==target for p in sampled))
        self.assertEqual(observe(10020).count(linked_packet),1)
        self.assertNotIn(linked_packet,observe(10020))
        outside=observe(15007)
        self.assertEqual(outside.count(unlink),1)
        self.assertLess(outside.index(unlink),outside.index(build_leave(actor)))
        self.assertEqual(observe(10020).count(linked_packet),1)
        outside=observe(20000)
        self.assertEqual(outside.count(unlink),1)
        self.assertLess(outside.index(unlink),min(outside.index(build_leave(actor)),outside.index(build_leave(target))))
        self.assertEqual(observe(10020).count(linked_packet),1)

        from native_raid_actor_protocol import build_move
        speed=self.peers._view(source.tx.lease).speed
        head=self.peers._view(source.tx.lease).direction
        self.sample(a,z=3400,link_free=True,air=True,air_motion=(0x40002,900.,600.,-200.,-1000.))
        self.pump(a)
        rise_move=build_move(actor,((10000,20000,1500,0),(10000,20000,1700,0)),head,
                             speed=speed,air=(4,900,300,100,500))
        airborne=observe(10020)
        self.assertEqual(airborne.count(rise_move),1)
        self.assertEqual(self.pump(b).count(rise_move),1)
        self.assertFalse(any(fixture.op(p)==7 and int.from_bytes(p[12:20],'big')==actor and p[-7]==0 for p in airborne))
        self.assertNotIn(rise_move,observe(10020))

        binding=(actor,linked['serial'])
        self.sample(b,x=10000,y=19900,z=3400,link_free=False,flight_link=binding,z_factor=1)
        self.pump(b)
        passenger_view=self.peers._view(passenger.tx.lease)
        passenger_rise=build_move(target,((10010,20000,1500,0),(10000,19900,1700,0)),
                                  passenger_view.direction,speed=passenger_view.speed,air=(4,900,300,100,500))
        self.assertEqual(observe(10020).count(passenger_rise),1)
        self.assertEqual(self.pump(a).count(passenger_rise),1)
        self.assertNotIn(passenger_rise,observe(10020))

        (rid,child,at),=stamp['callbacks']
        self.assertEqual((rid,child),(target,1200052))
        self.now=at
        settle(free=False)
        self.assertIn('18096',passenger.entry.state['buffs'][str(target)])
        self.now=stamp['due']
        settle(free=False)
        slide=build_cast_visual_probe(ORDINARY_SLIDE,actor,75,routine=0x101,caster_direction=1.25)
        slide=append_events(slide,(build_descend_event(gravity=1000,speed_factor=1.,
                            velocity=0,velocity_max=0,start_time=0),))
        self.assertEqual([packets.count(slide) for packets in received],[1,1])
        self.assertEqual(source.entry.state['status'][CHECKPOINT]['phase'],2)
        self.sample(a,z=3200,link_free=True,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.pump(a)
        self.sample(b,x=10000,y=19900,z=3200,link_free=False,flight_link=binding,z_factor=1)
        self.pump(b)
        from fashion_youyu_peers import Packet as PeerPacket
        watcher=observer.c.fashion_youyu
        self.sample(observer,x=10020)
        self.assertTrue(watcher.publish_current())
        queued=next(frame for frame in self.peers.poll(watcher.tx.lease)
                    if frame.kind=='move' and frame.subject.actor==target)
        self.assertEqual(queued.packet[-7],1)
        self.sample(a,z=3200,link_free=True,air=True)
        self.assertTrue(source.publish_current())
        self.assertEqual(self.pump(observer,[PeerPacket(queued)]),[])
        self.assertFalse(any(frame.kind=='move' and frame.subject.actor==target
                             for frame in self.peers.poll(watcher.tx.lease)))
        self.sample(a,z=3200,link_free=True,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.assertTrue(source.publish_current())
        incoming=observe(10020)
        descending=next(p for p in incoming if fixture.op(p)==7 and int.from_bytes(p[12:20],'big')==actor)
        self.assertEqual(descending[-7],1)
        self.assertEqual(struct.unpack_from('>4H',descending,20),(500,200,0,1000))
        passenger_slide=build_move(target,((10000,19900,1700,0),(10000,19900,1600,0)),
                                   passenger_view.direction,speed=passenger_view.speed,air=(1,500,200,0,1000))
        self.assertEqual(incoming.count(passenger_slide),1)
        self.now=source.entry.state['status'][CHECKPOINT]['due']
        self.sample(a,z=3200,link_free=True,air=True,air_motion=(0x40003,500.,-400.,0.,-2000.))
        self.pump(a)
        self.assertIn(CHECKPOINT,source.entry.state['status'])
        settle(2,air=False)
        for owner in (source,passenger):
            self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
        landed=observe(10020)
        self.assertEqual(landed.count(unlink),1)
        self.assertTrue(any(fixture.op(p)==7 and int.from_bytes(p[12:20],'big')==actor and p[-7]==0 for p in landed))
        self.assertTrue(any(fixture.op(p)==7 and int.from_bytes(p[12:20],'big')==target and p[-7]==0 for p in landed))
        self.assertNotIn(unlink,observe(10020))
        self.assertEqual(a.c.handle_request(0x172,req),[])
        self.assertEqual(source.host.store.state.powers[1],(before-50,maximum))

        settle(2)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ORDINARY_ENTRY,flow=76)),[])
        settle()
        self.assertEqual(passenger.entry.state['status'][CHECKPOINT]['phase'],1)
        cancel=struct.pack('>IIHBffQB',CANCEL,CANCEL,77,3,1.25,0.,0,0)
        self.assertEqual(b.c.handle_request(0x172,self.owned(b,0x172,cancel,77)),[])
        settle(free=False)
        for owner in (source,passenger):
            self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
        self.assertEqual(source.host.store.state.powers[1],(before-100,maximum))

    def test_held_flight_passenger_cancel_runs_leader_recovery_and_retires_callbacks(self):
        from common_motion_protocol import append_events,build_descend_event,build_soar_event
        from fashion_paired_flight import CANCEL,CHECKPOINT,HELD_ENTRY,MODE,PASSENGER_LINK
        from fashion_temporary_skills import grants
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe
        from skill_support import build_cast_failure

        a,b,leader,passenger=self.held_flight_pair()
        leader_id,passenger_id=leader.entry.actor,passenger.entry.actor
        mana=leader.host.store.state.powers[1]
        direction=1.25

        def request(player,skill,flow):
            body=struct.pack('>IIHBffQB',skill,skill,flow,3,direction,0.,0,0)
            return self.owned(player,0x172,body,flow)

        self.assertEqual(b.c.handle_request(0x172,request(b,CANCEL,80)),[build_cast_failure(CANCEL,80)])
        self.assertEqual(a.c.handle_request(0x172,request(a,HELD_ENTRY,75)),[])
        self.duet_packets(a,b)
        for phase in (2,3):
            self.now=leader.entry.state['status'][CHECKPOINT]['due']
            self.duet_packets(a,b)
            self.assertEqual(leader.entry.state['status'][CHECKPOINT]['phase'],phase)
        self.assertEqual(leader.host.store.state.powers[1],(mana[0]-50,mana[1]))
        self.assertIn(CANCEL,grants(passenger.entry,passenger.entry.state))
        self.assertNotIn(CANCEL,grants(leader.entry,leader.entry.state))
        self.assertEqual(a.c.handle_request(0x172,request(a,CANCEL,81)),[build_cast_failure(CANCEL,81)])
        active=leader.entry.state['buffs'][str(leader_id)]
        leader.entry.add_buff(leader.entry.state,leader_id,11052,7000,[],layers=1)
        independent=active['11052']['serial']
        self.assertTrue(leader.publish_current())
        link=passenger.entry.state['buffs'][str(passenger_id)][str(PASSENGER_LINK)]
        flow=82
        cancel=request(b,CANCEL,flow)
        self.assertEqual(b.c.handle_request(0x172,cancel),[])
        self.assertEqual(b.c.handle_request(0x172,cancel),[])
        a_packets,b_packets=self.duet_packets(a,b)
        leader_heading=self.peers._view(leader.tx.lease).direction
        ack=build_cast_visual_probe(CANCEL,passenger_id,flow,routine=1,caster_direction=direction)
        cancel_out=build_cast_visual_probe(CANCEL,passenger_id,flow,routine=0x101,caster_direction=direction)
        soar=build_cast_visual_probe(1200018,leader_id,flow,routine=0x101,caster_direction=leader_heading)
        soar=append_events(soar,(build_soar_event(height=3000,distance=0,soar_time=0,slide_velocity=0,
                                                slide_velocity_max=0,slide_gravity=0,slide_speed_factor=1.),))
        slide=build_cast_visual_probe(1200020,leader_id,flow,routine=0x101,caster_direction=leader_heading)
        slide=append_events(slide,(build_descend_event(gravity=500,speed_factor=1.,velocity=0,velocity_max=0,start_time=0),))
        self.assertEqual(b_packets.count(ack),1)
        self.assertNotIn(build_cast_failure(CANCEL,flow),b_packets)
        for packets in (a_packets,b_packets):
            self.assertEqual(packets.count(build_buff_remove(passenger_id,PASSENGER_LINK,link['serial'])),1)
            self.assertEqual([p for p in packets if p in (cancel_out,soar,slide)],[cancel_out,soar,slide])
        for owner in (leader,passenger):self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
        self.assertIsNone(leader.held_cast)
        self.assertIn(str(MODE),leader.entry.state['buffs'][str(leader_id)])
        self.assertEqual(leader.entry.state['buffs'][str(leader_id)]['11052']['serial'],independent)
        self.assertEqual(leader.host.store.state.powers[1],(mana[0]-50,mana[1]))
        self.assertEqual(b.c.handle_request(0x172,cancel),[])
        self.assertEqual(b.c.handle_request(0x172,request(b,CANCEL,83)),[build_cast_failure(CANCEL,83)])
        self.now+=6
        later=self.duet_packets(a,b)
        for owner in (leader,passenger):
            self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
            self.assertNotIn('18096',owner.entry.state['buffs'].get(str(owner.entry.actor),{}))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==1200034
                             for packets in later for p in packets))

    def test_held_flight_retires_own_link_before_the_partner_leaves_view(self):
        from fashion_paired_flight import CANCEL, CHECKPOINT, HELD_ENTRY, MODE, PASSENGER_LINK
        from fashion_temporary_skills import grants
        from native_buff_protocol import build_buff_remove
        from native_raid_actor_protocol import build_leave

        a,b,leader,passenger=self.held_flight_pair()
        actor,target=leader.entry.actor,passenger.entry.actor
        initial=leader.host.store.state.powers[1]
        body=struct.pack('>IIHBffQB',HELD_ENTRY,HELD_ENTRY,75,3,1.25,0.,0,0)
        self.assertEqual(a.c.handle_request(0x172,self.owned(a,0x172,body,75)),[])
        self.duet_packets(a,b)
        for phase in (2,3):
            self.now=leader.entry.state['status'][CHECKPOINT]['due']
            self.duet_packets(a,b)
            self.assertEqual(leader.entry.state['status'][CHECKPOINT]['phase'],phase)

        passenger_link=passenger.entry.state['buffs'][str(target)][str(PASSENGER_LINK)]
        unlink=build_buff_remove(target,PASSENGER_LINK,passenger_link['serial'])
        self.assertIn(CANCEL,grants(passenger.entry,passenger.entry.state))
        self.sample(b,x=14900)
        self.assertNotIn(unlink,self.pump(b))
        self.assertIn(CHECKPOINT,passenger.entry.state['status'])

        self.sample(b,x=16001)
        self.assertTrue(passenger.publish_current())
        for client,peer in ((b,actor),(a,target)):
            packets=self.pump(client)
            self.assertEqual(packets.count(unlink),1)
            self.assertLess(packets.index(unlink),packets.index(build_leave(peer)))
        for owner in (leader,passenger):
            self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
        self.assertNotIn(CANCEL,grants(passenger.entry,passenger.entry.state))
        self.assertIn(str(MODE),leader.entry.state['buffs'][str(actor)])
        self.assertEqual(leader.host.store.state.powers[1],(initial[0]-50,initial[1]))
        self.assertNotIn(unlink,self.pump(b))

    def test_held_flight_passenger_cancel_before_takeoff_retries_after_owner_tick(self):
        from fashion_paired_flight import CANCEL,CHECKPOINT,HELD_ENTRY
        from skill_protocol import build_cast_visual_probe

        a,b,leader,passenger=self.held_flight_pair()
        mana=leader.host.store.state.powers[1]

        def request(player,skill,flow):
            body=struct.pack('>IIHBffQB',skill,skill,flow,3,1.25,0.,0,0)
            return self.owned(player,0x172,body,flow)

        self.assertEqual(a.c.handle_request(0x172,request(a,HELD_ENTRY,75)),[])
        self.duet_packets(a,b)
        self.now=leader.entry.state['status'][CHECKPOINT]['due']
        self.duet_packets(a,b)
        self.assertEqual(leader.entry.state['status'][CHECKPOINT]['phase'],2)
        # 模拟发起者已发布快照后普通周期更新，首次准备仍使用旧快照。
        leader.entry.state['version']+=1
        self.assertEqual(b.c.handle_request(0x172,request(b,CANCEL,76)),[])
        _,received=self.duet_packets(a,b,rounds=16)
        ack=build_cast_visual_probe(CANCEL,passenger.entry.actor,76,routine=1,caster_direction=1.25)
        self.assertEqual(received.count(ack),1)
        self.assertEqual(passenger.entry.last_result,dict(accepted=True,spell=CANCEL,flow=76))
        for owner in (leader,passenger):self.assertNotIn(CHECKPOINT,owner.entry.state['status'])
        self.now+=6
        self.duet_packets(a,b)
        self.assertEqual(leader.host.store.state.powers[1],mana)

    def test_holding_hands_releases_both_roles_when_the_partner_leaves_view(self):
        from fashion_holding_hands import ROOT, RELEASE
        from fashion_temporary_skills import grants
        from native_buff_protocol import build_buff_remove
        from test_fashion_youyu_cast import request as cast

        a, b, actor, target = self.duet_pair(ROOT, ROOT)
        self.assertEqual(a.c.handle_request(0x172, cast(actor, target, sid=ROOT)), [])
        self.duet_packets(a, b)
        first, second = a.c.fashion_youyu, b.c.fashion_youyu
        first_pose = first.entry.state['buffs'][str(actor)]['400699']
        second_pose = second.entry.state['buffs'][str(target)]['400700']
        self.sample(b, x=14900)
        self.assertTrue(second.publish_current())
        removed = build_buff_remove(actor, 400699, first_pose['serial'])
        self.assertNotIn(removed, self.pump(a))
        self.sample(b, x=16001)
        self.assertTrue(second.publish_current())
        self.assertFalse(self.peers._visible(self.peers._view(first.tx.lease), self.peers._view(second.tx.lease)))

        self.assertEqual(self.pump(a).count(removed), 1)
        self.assertIn(build_buff_remove(target, 400700, second_pose['serial']), self.pump(b))
        for owner in (first, second):
            self.assertNotIn(RELEASE, grants(owner.entry, owner.entry.state))

    def test_holding_hands_local_death_clears_pose_with_stale_peer_position(self):
        from copy import deepcopy
        from fashion_holding_hands import ROOT, RELEASE
        from fashion_temporary_skills import grants
        from native_buff_protocol import build_buff_remove
        from test_fashion_youyu_cast import request as cast

        a, b, actor, target = self.duet_pair(ROOT, ROOT)
        self.assertEqual(a.c.handle_request(0x172, cast(actor, target, sid=ROOT)), [])
        self.duet_packets(a, b)
        first, second = a.c.fashion_youyu, b.c.fashion_youyu
        first_pose = first.entry.state['buffs'][str(actor)]['400699']
        second_pose = second.entry.state['buffs'][str(target)]['400700']
        self.now += 2
        self.sample(a)
        store = first.host.store
        draft = deepcopy(store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        store._commit(draft)

        self.assertIn(build_buff_remove(actor, 400699, first_pose['serial']), self.pump(a))
        self.assertNotIn(RELEASE, grants(first.entry, first.entry.state))
        self.sample(b)
        self.assertIn(build_buff_remove(target, 400700, second_pose['serial']), self.pump(b))
        self.assertNotIn(RELEASE, grants(second.entry, second.entry.state))

    def test_holding_hands_release_retires_an_unsent_start_animation(self):
        from fashion_holding_hands import ROOT, RELEASE
        from fashion_youyu_protocol import cast as cast_reply
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(ROOT,ROOT)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT)),[])
        source=a.c.fashion_youyu
        for _ in range(8):
            for player in (a,b):
                owner=player.c.fashion_youyu
                owner.publish_current()
                result=owner.poll()
                if result is not None:self.pump(player,result.packets)
        old_default=cast_reply(ROOT,actor,target,71,routine=0x101,direction=1.25)
        self.assertEqual(source.entry.pending['index'],0)
        self.assertTrue(source.publication.active)
        self.assertEqual(b.c.handle_request(0x172,cast(target,0,sid=RELEASE,flow=72)),[])
        release_default=cast_reply(RELEASE,target,None,72,routine=0x101,direction=1.25)
        for packets in self.duet_packets(a,b):
            self.assertIn(release_default,packets)
            self.assertNotIn(old_default,packets)

    def queued_duet_start(self, a, b, actor, target, root):
        from test_fashion_youyu_cast import request as cast
        self.assertEqual(a.c.handle_request(0x172, cast(actor, target, sid=root)), [])
        source = a.c.fashion_youyu
        for _ in range(8):
            source.poll()
            if source.publication is not None:
                break
            b.c.fashion_youyu.poll()
        return source.delivery_replies()

    def test_holding_hands_drops_queued_start_after_partner_transfer(self):
        from fashion_holding_hands import ROOT
        from native_travel_catalog import route
        a, b, actor, target = self.duet_pair(ROOT, ROOT)
        queued = self.queued_duet_start(a, b, actor, target, ROOT)
        effects = [bytes(packet) for packet in queued
                   if struct.unpack_from('>I', packet, 4)[0] in (0x161, 0x15f)]
        self.assertEqual(len(effects), 3)
        b.c.transfer_scene(route(39)['location'], prepare=False)
        self.assertTrue(set(effects).isdisjoint(self.pump(a, queued)))
        self.pump(a)
        self.assertFalse(self.casts.delivery.blocked(a.c.fashion_youyu))

    def test_holding_hands_drops_queued_start_when_partner_leaves_view(self):
        from fashion_holding_hands import ROOT

        a, b, actor, target = self.duet_pair(ROOT, ROOT)
        queued = self.queued_duet_start(a, b, actor, target, ROOT)
        effects = {bytes(packet) for packet in queued if struct.unpack_from('>I', packet, 4)[0] in (0x161, 0x15f)}
        self.assertEqual(len(effects), 3)
        self.pump(b)
        self.sample(b, x=16001)
        self.assertTrue(b.c.fashion_youyu.publish_current())
        self.assertTrue(effects.isdisjoint(self.pump(a, queued)))
        self.pump(a)
        self.assertFalse(self.casts.delivery.blocked(a.c.fashion_youyu))

    def test_nearby_player_receives_animal_form_and_never_replays_a_cancelled_pose(self):
        import copy
        import random
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_career_speed_owner import decode as decode_speed
        from native_items import NormalItem
        from native_raid_actor_protocol import build_leave
        from test_fashion_youyu_cast import request as cast
        from test_skill_books import use

        wolf,sheep=20201372,20201373
        a,b,actor,_=self.duet_pair(2020112,wolf,invite=False)
        mall=a.c.world_mobs.mall
        state=copy.deepcopy(mall.store.state)
        state.items.append(NormalItem(2020113,state.next_guid,1,0,flags=1))
        state.next_guid+=1
        mall.store._commit(state);mall._restore()
        self.pump(a,a.c.handle_request(0x3e80,use(flow=2,actor=actor)))
        self.assertIn(sheep,a.c.profile['_literal_book_skills'])
        for player in (a,b):
            player.c.world_mobs.clock=lambda:self.now
        self.duet_packets(a,b)
        owner=a.c.fashion_youyu
        base=self.peers._view(owner.tx.lease).speed_info[:2]
        entry=owner.entry
        seed=next(i for i in range(250) if random.Random(i).randint(0,99)==0)

        def cast_form(root,bid,flow):
            entry.cosmetic_rng.seed(seed)
            self.pump(a,a.c.handle_request(0x172,cast(actor,0,sid=root,flow=flow)))
            row=entry.state['buffs'][str(actor)][str(bid)]
            return (build_buff_add(actor,bid,actor,row['serial'],0,statuses=((54,1),),run_forever=True),
                    build_buff_remove(actor,bid,row['serial']))

        def speeds(packets):
            return [(row['walk'],row['back']) for raw in packets if fixture.op(raw)==0xda3
                    and len(raw)==32 and raw[22]==11 for row in (decode_speed(raw),) if row['actor']==actor]

        added,removed=cast_form(wolf,401584,61)
        _,watched=self.duet_packets(a,b)
        self.assertEqual(watched.count(added),1)
        self.assertIn(tuple(max(0,v-150) for v in base),speeds(watched))
        self.assertNotIn(build_skill_change(20201380,forget=False,source_type=1),watched)
        self.sample(b,x=16001)
        self.assertIn(build_leave(actor),self.pump(b))
        self.sample(b,x=10010)
        reentered=self.pump(b)
        self.assertLess(next(i for i,p in enumerate(reentered) if fixture.op(p)==0x579),reentered.index(added))

        result=a.c.handle_request(0x172,cast(actor,0,sid=20201380,flow=62))
        self.pump(a,result)
        _,watched=self.duet_packets(a,b)
        self.assertEqual(watched.count(removed),1)
        self.assertIn(base,speeds(watched))
        self.assertNotIn(removed,self.pump(b))

        added,removed=cast_form(sheep,401587,63)
        self.pump(a)
        queued,=[packet for packet in b.c.fashion_youyu.network_replies() if bytes(packet)==added]
        result=a.c.handle_request(0x172,cast(actor,0,sid=20201381,flow=64))
        self.assertIn(removed,[bytes(packet) for packet in result])
        self.assertNotIn(added,self.pump(b,[queued]))
        self.pump(a,result)
        _,watched=self.duet_packets(a,b)
        self.assertNotIn(added,watched)
        self.assertNotIn(removed,watched)
        self.assertFalse(b.c.fashion_youyu.entry.handles(20201381))

    def test_transform_drops_the_queued_pose_when_the_recipient_transfers(self):
        from native_travel_catalog import route

        a,b,actor,target=self.duet_pair(2020282,20201514,invite=False)
        self.duet_packets(a,b)
        queued=self.queued_duet_start(a,b,actor,target,20201514)
        effects=[bytes(packet) for packet in queued if packet[4:8] in (b'\0\0\x01\x5f',b'\0\0\x01\x61')]
        self.assertEqual(len(effects),2,a.c.fashion_youyu.entry.last_result)
        old=b.c.fashion_youyu.entry
        self.assertTrue(old.handles(20201515))
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertFalse(old.handles(20201515))
        self.assertTrue(set(effects).isdisjoint(self.pump(a,queued)))
        self.assertFalse(self.casts.delivery.blocked(a.c.fashion_youyu))

    def test_transform_drops_an_unsent_pose_after_its_recipient_exits_it(self):
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(2020283,20201516,invite=False)
        self.duet_packets(a,b)
        queued=self.queued_duet_start(a,b,actor,target,20201516)
        old_add=[bytes(packet) for packet in queued if int.from_bytes(packet[4:8],'big')==0x161]
        self.assertEqual(len(old_add),1,a.c.fashion_youyu.entry.last_result)
        self.pump(b)
        recipient=b.c.fashion_youyu.entry
        self.assertTrue(recipient.handles(20201517))
        result=b.c.handle_request(0x172,cast(target,0,sid=20201517,flow=72))
        self.pump(b,result)
        self.pump(b)
        self.assertFalse(recipient.handles(20201517),recipient.last_result)
        self.assertTrue(set(old_add).isdisjoint(self.pump(a,queued)))
        self.assertFalse(self.casts.delivery.blocked(a.c.fashion_youyu))

    def test_carry_drops_queued_speed_reduction_after_passenger_transfer(self):
        from fashion_carry import ROOT, member
        from native_career_speed_owner import decode as decode_speed
        from native_travel_catalog import route
        a, b, actor, target = self.duet_pair(20160018, ROOT)
        owner = a.c.fashion_youyu
        base = self.peers._view(owner.tx.lease).speed_info[:2]
        queued = self.queued_duet_start(a, b, actor, target, ROOT)
        reduced, = [bytes(packet) for packet in queued if struct.unpack_from('>I', packet, 4)[0] == 0xda3]
        self.assertEqual(decode_speed(reduced)['actor'], actor)
        b.c.transfer_scene(route(39)['location'], prepare=False)
        self.assertNotIn(reduced, self.pump(a, queued))
        self.pump(a)
        self.assertIsNone(member(owner.entry.state, actor))
        self.assertEqual(self.peers._view(owner.tx.lease).speed_info[:2], base)

    def test_carry_drops_queued_start_and_speed_when_passenger_dies(self):
        from copy import deepcopy
        from fashion_carry import ROOT, member

        a, b, actor, target = self.duet_pair(20160018, ROOT)
        carrier, passenger = a.c.fashion_youyu, b.c.fashion_youyu
        queued = self.queued_duet_start(a, b, actor, target, ROOT)
        effects = {bytes(packet) for packet in queued if packet[4:8] in (b'\0\0\x01\x5f', b'\0\0\x01\x61', b'\0\0\x0d\xa3')}
        self.assertEqual({struct.unpack_from('>I', packet, 4)[0] for packet in effects}, {0x15f, 0x161, 0xda3})
        store = passenger.host.store
        draft = deepcopy(store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        store._commit(draft)

        self.pump(b)
        self.assertTrue(effects.isdisjoint(self.pump(a, queued)))
        self.pump(a)
        self.assertFalse(self.casts.delivery.blocked(carrier))
        self.assertIsNone(member(carrier.entry.state, actor))

    def test_clock_flower_commits_the_same_wheel_and_action_to_both_sockets(self):
        from fashion_clock_flower import ROOT
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020311,ROOT,models=(1,2))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT)),[],
                         a.c.active[0].entry_skills.last_result)
        received=self.duet_packets(a,b)
        spawn,=[p for p in received[0] if p[4:8]==b'\0\0\x05\x8d']
        body=spawn[12:]
        delta=struct.unpack_from('>I',body,0x36)[0]-7
        wheel=struct.unpack_from('>Q',body,0x2e)[0]
        self.assertEqual(struct.unpack_from('>i',body,0x41+delta)[0],20186151)
        self.assertEqual(struct.unpack_from('>iiiB',body,0x19),(10010,20000,1500,0))
        self.assertEqual(struct.unpack_from('>Q',body,0xd5+delta+8)[0],target)
        effect=build_buff_add(wheel,402096,wheel,1,0,run_forever=True)
        for player,packets in zip((a,b),received):
            self.assertEqual(packets.count(spawn),1)
            self.assertEqual(packets.count(effect),1)
            default,=[p for p in packets if p[4:8]==b'\0\0\x01\x5f' and
                int.from_bytes(p[12:16],'big')==ROOT and struct.unpack_from('>HH',p,41)==(71,0x101)]
            self.assertEqual(default[-15:-8],struct.pack('>BiBB',59,20201700,58,0))
            self.assertGreater(packets.index(default),packets.index(effect))
            entry=player.c.active[0].entry_skills
            active=entry.state['buffs'][str(entry.actor)]
            self.assertEqual({k:v['original_lifetime_literal'] for k,v in active.items()},
                {'400256':26700,'1080':26700})
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],self.now+60)
        self.now+=27
        for packets in self.duet_packets(a,b):
            self.assertEqual(packets.count(build_buff_remove(wheel,402096,1)),1)
            self.assertEqual(packets.count(build_npc_leave(wheel)),1)

    def test_clock_flower_revalidates_target_before_commit_and_clears_after_transfer(self):
        from fashion_clock_flower import ROOT
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020311,ROOT,models=(0,0))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT)),[],
                         a.c.active[0].entry_skills.last_result)
        packets=self.duet_packets(a,b,target_x=10020)
        self.assertFalse(any(p[4:8]==b'\0\0\x05\x8d' for rows in packets for p in rows))
        self.assertNotIn(ROOT,a.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=ROOT,flow=72)),[])
        packets,_=self.duet_packets(a,b,target_x=10020)
        spawn,=[p for p in packets if p[4:8]==b'\0\0\x05\x8d']
        wheel=struct.unpack_from('>Q',spawn,12+0x2e)[0]
        b.c.transfer_scene(route(39)['location'],prepare=False)
        from npc_protocol import build_npc_leave
        self.assertEqual(self.pump(a).count(build_npc_leave(wheel)),1)
        self.assertNotIn(build_npc_leave(wheel),self.pump(a))

    def test_fish_duet_commits_authored_model_branch_and_prop_to_both_players(self):
        import fashion_fish_duet as fish
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave
        from test_fashion_youyu_cast import request as cast

        a,b,actor,target=self.duet_pair(2020129,fish.ROOT,models=(2,1))
        self.assertTrue((fish.BRANCHES | {20201461}).issubset(a.c.profile['skills']))
        marker_body=struct.pack('>IIHBffQB',901,20201461,69,3,0.,0.,0,0)
        denied=a.c.handle_request(0x172,self.owned(a,0x172,marker_body))
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in denied],[0x17d])
        self.assertEqual(self.pump(a,denied),denied)
        self.assertNotIn(20201461,a.c.world_mobs.cooldowns)
        for spell,target_x in ((20201452,10010),(fish.ROOT,10101)):
            self.sample(b,x=target_x);self.pump(b)
            denied=a.c.handle_request(0x172,cast(actor,target,sid=spell,flow=70))
            self.assertEqual([int.from_bytes(p[4:8],'big') for p in denied],[0x17d])
            self.assertNotIn(fish.ROOT,a.c.world_mobs.cooldowns)
        self.sample(b,x=10100);self.pump(b)
        packet=cast(actor,target,sid=fish.ROOT)
        self.assertEqual(a.c.handle_request(0x172,packet),[],a.c.fashion_youyu.entry.last_result)
        received=self.duet_packets(a,b,target_x=10100)
        spawn,=[p for p in received[0] if int.from_bytes(p[4:8],'big')==0x58d]
        prop=struct.unpack_from('>Q',spawn,12+0x2e)[0]
        name_delta=struct.unpack_from('>I',spawn,12+0x36)[0]-7
        self.assertEqual(struct.unpack_from('>i',spawn,12+0x41+name_delta)[0],fish.NPC)
        self.assertEqual(struct.unpack_from('>iiiB',spawn,12+0x19),(10100,20000,1500,0))
        effect=build_buff_add(prop,fish.EFFECT,prop,1,0,run_forever=True)
        for player,packets in zip((a,b),received):
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets if int.from_bytes(p[4:8],'big')==0x15f]
            self.assertEqual(phases,[(fish.ROOT,actor,0,1,target,71,1),(20201452,actor,0,1,target,71,0x101)])
            self.assertEqual((packets.count(spawn),packets.count(effect)),(1,1))
            own=player.c.role['actor_id']
            active=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            self.assertEqual({bid:(row['source'],row['until']) for bid,row in active.items()},
                             {'400256':(actor,self.now+11),'1080':(target if own==actor else actor,self.now+11),
                              str(fish.TRANSFORM):(actor,self.now+30)})
        self.assertEqual(a.c.world_mobs.cooldowns[fish.ROOT],self.now+50)
        self.assertNotIn(fish.ROOT,b.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        self.now+=60
        for packets in self.duet_packets(a,b,target_x=10100):
            self.assertEqual(packets.count(build_buff_remove(prop,fish.EFFECT,1)),1)
            self.assertEqual(packets.count(build_npc_leave(prop)),1)

    def test_fish_duet_drops_queued_action_and_prop_after_the_recipient_transfers(self):
        import fashion_fish_duet as fish
        from native_travel_catalog import route

        a,b,actor,target=self.duet_pair(2020129,fish.ROOT)
        queued=self.queued_duet_start(a,b,actor,target,fish.ROOT)
        old=[bytes(packet) for packet in queued if struct.unpack_from('>I',packet,4)[0] in (0x15f,0x161,0x58d)]
        self.assertEqual(len(old),9,a.c.fashion_youyu.entry.last_result)
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertTrue(set(old).isdisjoint(self.pump(a,queued)))
        self.assertFalse(self.casts.delivery.blocked(a.c.fashion_youyu))

    def test_xinyi_commits_precast_child_and_keeps_each_original_status_duration(self):
        from fashion_youyu_protocol import XINYI
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(XINYI,XINYI,models=(0,2))
        self.sample(b,x=10101);self.pump(b)
        denied=a.c.handle_request(0x172,cast(actor,target,sid=XINYI,flow=70))
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in denied],[0x17d])
        self.assertNotIn(XINYI,a.c.world_mobs.cooldowns)
        self.sample(b,x=10010);self.pump(b)
        packet=cast(actor,target,sid=XINYI)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        for player,packets in zip((a,b),self.duet_packets(a,b)):
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in (XINYI,20162753)]
            self.assertEqual(phases,[(XINYI,actor,0,1,target,71,1),(20162753,actor,0,1,target,71,0x101)])
            own=player.c.role['actor_id']
            buffs=player.c.active[0].entry_skills.state['buffs'][str(own)]
            self.assertEqual({bid:row['until'] for bid,row in buffs.items()},
                             {'400256':self.now+15,'1080':self.now+22})
        self.assertEqual(a.c.world_mobs.cooldowns.get(XINYI),self.now+20)
        self.assertEqual(a.c.handle_request(0x172,packet),[])

    def test_zhuoxin_checks_the_selected_child_range_before_committing(self):
        from copy import deepcopy
        from fashion_youyu_protocol import ZHUOXIN
        from achievement_protocol import build_requirement_value
        from native_purchase_store import PurchaseStore,commit_family_saves,purchase_save_guard
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2490634,ZHUOXIN)
        from achievement_catalog import event_requirements,referenced_requirement_ids
        from fashion_youyu_cast import TONGXIN_ACHIEVEMENT_ACTIONS
        expected={row['iAchvReqParam1'] for row in event_requirements()[411]
                  if row['dwAchvReqId'] in referenced_requirement_ids()}
        self.assertEqual(TONGXIN_ACHIEVEMENT_ACTIONS,expected)
        stores=(a.c.world_mobs.store,b.c.world_mobs.store)
        changes=[]
        for store,partner in zip(stores,(target,actor)):
            draft=deepcopy(store.state)
            draft.social['tongxin']=dict(partner=partner,id=123,created_at=1800000000)
            changes.append((store,draft))
        with purchase_save_guard:
            commit_family_saves(stores[0].path.resolve().parent,changes)
        for player in (a,b):player.c.active[2]._restore()
        self.sample(b,x=10214);self.pump(b)
        declined=a.c.handle_request(0x172,cast(actor,target,sid=ZHUOXIN,flow=70))
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in declined],[0x17d])
        self.assertNotIn(ZHUOXIN,a.c.world_mobs.cooldowns)
        self.assertEqual(a.c.world_mobs.store.state.achievements.get('counters',{}).get('6632',0),0)
        self.sample(b,x=10213);self.pump(b)
        accepted=cast(actor,target,sid=ZHUOXIN)
        self.assertEqual(a.c.handle_request(0x172,accepted),[])
        received=self.duet_packets(a,b,target_x=10213)
        for player,packets in zip((a,b),received):
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in (ZHUOXIN,20162760)]
            self.assertEqual(phases,[(ZHUOXIN,actor,0,1,target,71,1),(20162760,actor,0,1,target,71,0x101)])
            own=player.c.role['actor_id']
            self.assertEqual(player.c.active[0].entry_skills.state['buffs'][str(own)]['1080']['until'],self.now+18.5)
        self.assertEqual(a.c.world_mobs.cooldowns.get(ZHUOXIN),self.now+20)
        self.assertEqual(a.c.world_mobs.store.state.achievements['counters']['6632'],1)
        self.assertNotIn('6632',b.c.world_mobs.store.state.achievements.get('counters',{}))
        self.assertEqual(a.c.handle_request(0x172,accepted),[])
        self.assertEqual(a.c.world_mobs.store.state.achievements['counters']['6632'],1)
        packets=[*received[0],*self.pump(a,a.c.achievements.sync(force=True))]
        self.assertEqual(packets.count(build_requirement_value(6632,1)),1)
        refreshed=set()
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==0x1d79:
                count,=struct.unpack_from('>i',packet,12)
                refreshed.update(struct.unpack_from(f'>{count}I',packet,16))
        self.assertIn(6632,refreshed)
        reloaded=PurchaseStore(stores[0].path,stores[0].actor,stores[0].policies)
        self.assertEqual(reloaded.state.achievements['counters']['6632'],1)

    def test_xintian_preserves_the_same_model_duet_and_exact_milliseconds(self):
        from fashion_youyu_protocol import XINTIAN
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(XINTIAN,XINTIAN,models=(1,1))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=XINTIAN)),[])
        for player,packets in zip((a,b),self.duet_packets(a,b)):
            phases=[struct.unpack_from('>IQQBQHH',p,12) for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in (XINTIAN,20200888)]
            self.assertEqual(phases,[(XINTIAN,actor,0,1,target,71,1),(20200888,actor,0,1,target,71,0x101)])
            own=player.c.role['actor_id']
            rows=player.c.active[0].entry_skills.state['buffs'][str(own)]
            self.assertEqual({bid:row['original_lifetime_literal']for bid,row in rows.items()},
                             {'400256':14433,'1080':14433})
        self.assertEqual(a.c.world_mobs.cooldowns.get(XINTIAN),self.now+20)
        self.assertNotIn(XINTIAN,b.c.world_mobs.cooldowns)
        self.assertNotIn('6633',a.c.world_mobs.store.state.achievements.get('counters',{}))

    def test_wanyue_accepts_root_before_delayed_child_and_delivers_once(self):
        from fashion_youyu_protocol import WANYUE,DUET_CHILDREN
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020339,WANYUE)
        self.assertLessEqual(DUET_CHILDREN[WANYUE]|{WANYUE},set(a.c.profile['_literal_book_skills']))
        e=a.c.fashion_youyu.entry
        e.scope=a.c.fashion_youyu.tx.context()['scope'];e.state=e.fresh_state(e.scope)
        for bid in (1002,301110):e.add_buff(e.state,actor,bid,5000,[])
        self.pump(a)
        packet=cast(actor,target,sid=WANYUE)
        self.assertEqual(a.c.handle_request(0x172,packet),[],e.last_result)

        def phases(packets):
            return [struct.unpack_from('>IQQBQHH',p,12)for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f]

        for packets in self.duet_packets(a,b):
            self.assertEqual(phases(packets),[(WANYUE,actor,0,1,target,71,1)])
        self.assertFalse({'1002','301110','400256','1080'}&e.state['buffs'].get(str(actor),{}).keys())
        self.assertEqual(a.c.world_mobs.cooldowns[WANYUE],200.)
        self.assertAlmostEqual(a.c.next_skill_poll_delay(),.1)
        self.now=100.099
        self.assertEqual([phases(packets)for packets in self.duet_packets(a,b,target_x=10035)],[[],[]])
        self.assertNotIn('1080',b.c.fashion_youyu.entry.state['buffs'].get(str(target),{}))
        self.now=100.1
        for player,packets in zip((a,b),self.duet_packets(a,b,target_x=10035)):
            self.assertEqual(phases(packets),[(20201818,actor,0,1,target,71,0x101)])
            own=player.c.role['actor_id'];buffs=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            self.assertEqual(set(buffs),{'400256','1080'})
            self.assertEqual(buffs['400256']['source'],actor)
            self.assertEqual(buffs['1080']['source'],target if own==actor else actor)
            for buff in buffs.values():
                self.assertEqual(buff['literal_book_source'],20201818)
                self.assertEqual(buff['original_lifetime_literal'],21300)
                self.assertAlmostEqual(buff['until'],121.4)
        self.assertEqual(a.c.world_mobs.cooldowns[WANYUE],200.)
        self.assertNotIn(WANYUE,b.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d
            for p in a.c.handle_request(0x172,cast(actor,target,sid=20201818))))
        self.assertEqual([phases(packets)for packets in self.duet_packets(a,b)],[[],[]])

    def test_wanyue_drops_child_if_target_moves_out_of_child_range(self):
        from fashion_youyu_protocol import WANYUE,DUET_CHILDREN
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020339,WANYUE,models=(1,2))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=WANYUE)),[])
        self.duet_packets(a,b)
        owner=a.c.fashion_youyu
        self.assertEqual(owner.delayed_child.parent.common['child'],20201820)
        self.sample(b,x=10220);self.pump(b)
        self.now=100.1
        for player,packets in zip((a,b),self.duet_packets(a,b,target_x=10220)):
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f
                and int.from_bytes(p[12:16],'big') in DUET_CHILDREN[WANYUE] for p in packets))
            own=player.c.role['actor_id']
            self.assertFalse({'400256','1080'}&player.c.fashion_youyu.entry.state['buffs'].get(str(own),{}).keys())
        self.assertTrue(owner.entry.last_result['accepted'])
        self.assertEqual(a.c.world_mobs.cooldowns[WANYUE],200.)
        self.assertIsNone(owner.delayed_child)
        self.assertFalse(self.casts.frames)

    def test_wanyue_drops_child_when_target_leaves_after_root(self):
        from fashion_youyu_protocol import WANYUE,DUET_CHILDREN
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast
        a,b,actor,target=self.duet_pair(2020339,WANYUE)
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=WANYUE)),[])
        self.duet_packets(a,b)
        owner=a.c.fashion_youyu;retired=b.c.fashion_youyu
        self.assertIsNotNone(owner.delayed_child)
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertTrue(retired.closed)
        self.now=100.1
        self.sample(a)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f
            and int.from_bytes(p[12:16],'big') in DUET_CHILDREN[WANYUE] for p in self.pump(a)))
        self.assertFalse({'400256','1080'}&owner.entry.state['buffs'].get(str(actor),{}).keys())
        self.assertTrue(owner.entry.last_result['accepted'])
        self.assertEqual(a.c.world_mobs.cooldowns[WANYUE],200.)
        self.assertIsNone(owner.delayed_child)
        self.assertFalse(self.casts.frames)

    def test_jiaoyou_summons_the_shell_after_the_duet_and_cleans_up_once(self):
        from fashion_youyu_protocol import cast as visual
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import build_npc_leave
        from test_fashion_youyu_cast import request as cast

        root,child,summon=20201803,20201805,20201831
        a,b,actor,target=self.duet_pair(2020337,root)
        owner=a.c.fashion_youyu
        request=cast(actor,target,sid=root,flow=59)
        self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,cast(actor,actor,sid=summon))))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        start=visual(root,actor,target,59,routine=1,direction=1.25)
        self.assertTrue(all(start in packets for packets in self.duet_packets(a,b)))
        due=owner.delayed_child.due
        self.now=due
        default=visual(child,actor,target,59,routine=0x101,direction=1.25)
        received=self.duet_packets(a,b)
        self.assertTrue(all(packets.count(default)==1 for packets in received))
        self.assertFalse(any(fixture.op(packet)==0x58d for packets in received for packet in packets))
        self.assertEqual(a.c.world_mobs.cooldowns[root],200.)
        for player,own,other in ((a,actor,target),(b,target,actor)):
            rows=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            self.assertEqual({bid:(row['source'],row['until']) for bid,row in rows.items()},
                             {'400256':(actor,due+70),'1080':(other,due+70)})

        self.now=due+.199
        self.duet_packets(a,b)
        def shell_queries():
            return [job['payload'] for job in a.sent if job['type']=='npc_height_query'
                    and any(point['key']=='jiaoyou-shell' for point in job['payload']['points'])]
        self.assertEqual(shell_queries(),[])
        self.now=due+.2
        self.sample(a,x=10004);self.pump(a)
        query,=shell_queries()
        self.assertEqual((query['actor'],query['seed_z']),(str(actor),1500))
        point,=query['points']
        self.assertEqual((point['x'],point['y'],point['layer']),(10104,20000,0))
        self.assertTrue(a.terrain.receive(dict(query,kind='npc_height_result',points=[dict(point,
                              ok=True,wire_z=1512,physical_z=3024,z_factor=2)])))
        b.c.fashion_youyu.entry.cancel('new_entry')
        self.pump(b)
        self.sample(a,x=10004)
        source_packets=self.pump(a)
        target_packets=self.pump(b)
        spawn,=[p for p in source_packets if fixture.op(p)==0x58d]
        prop=struct.unpack_from('>Q',spawn,12+0x2e)[0]
        name_delta=struct.unpack_from('>I',spawn,12+0x36)[0]-7
        self.assertEqual(struct.unpack_from('>i',spawn,12+0x41+name_delta)[0],20186161)
        self.assertEqual(struct.unpack_from('>iiiB',spawn,12+0x19),(10104,20000,1512,0))
        effect=build_buff_add(prop,402236,prop,1,0,run_forever=True)
        for packets in (source_packets,target_packets):
            self.assertEqual((packets.count(spawn),packets.count(effect)),(1,1))
            self.assertLess(packets.index(spawn),packets.index(effect))
        self.assertFalse(self.casts.delivery.blocked(b.c.fashion_youyu))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertTrue(all(spawn not in packets for packets in self.duet_packets(a,b)))
        self.now+=69
        for packets in self.duet_packets(a,b):
            self.assertEqual(packets.count(build_buff_remove(prop,402236,1)),1)
            self.assertEqual(packets.count(build_npc_leave(prop)),1)
        for packets in self.duet_packets(a,b):
            self.assertNotIn(build_npc_leave(prop),packets)

    def test_jiaoyou_discards_a_pending_shell_after_the_summoner_changes_scene(self):
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast

        root=20201803
        a,b,actor,target=self.duet_pair(2020337,root)
        owner=a.c.fashion_youyu
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=root)),[])
        self.duet_packets(a,b)
        self.now=owner.delayed_child.due
        self.duet_packets(a,b)
        self.now=owner.publication.summon_due
        self.duet_packets(a,b)
        query,=[job['payload'] for job in a.sent if job['type']=='npc_height_query'
                and any(point['key']=='jiaoyou-shell' for point in job['payload']['points'])]
        self.assertIn(query['request_id'],a.terrain.waiting)
        a.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertTrue(owner.closed)
        self.assertNotIn(query['request_id'],a.terrain.waiting)
        answer=dict(query,kind='npc_height_result',points=[dict(query['points'][0],
                    ok=True,wire_z=1512,physical_z=3024,z_factor=2)])
        self.assertFalse(a.terrain.receive(answer))
        self.sample(b,x=10010)
        self.assertFalse(any(fixture.op(packet)==0x58d for packet in self.pump(b)))
        self.assertFalse(self.casts.delivery.props)

    def test_yeshanghai_checks_both_actions_and_keeps_the_npc_after_the_player_pose_expires(self):
        from fashion_youyu_protocol import cast as visual
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import build_npc_leave
        from test_fashion_youyu_cast import request as cast

        root,child=20201748,20201753
        a,b,actor,target=self.duet_pair(2020323,root,models=(2,1))
        owner=a.c.fashion_youyu
        request=cast(actor,target,sid=root,flow=60)
        self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,cast(actor,target,sid=child))))

        def placement(skill,x,allowed=True):
            job=next(job['payload']for job in reversed(a.sent)if job['type']=='fashion_placement_query')
            self.assertEqual((job['skill_id'],job['position'],job['target_actor']),
                             (skill,[float(x),20000.,3000.],str(target)))
            self.sample(a)
            self.assertTrue(a.terrain.receive(dict(job,kind='fashion_placement_result',known=True,
                cylinder_ok=allowed,summon_ok=None,sample_sequence=a.sequence)))

        self.assertEqual(a.c.handle_request(0x172,request),[])
        placement(root,10010,allowed=False)
        self.assertIn(0x17d,map(fixture.op,self.pump(a)))
        self.assertNotIn(root,a.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        placement(root,10010)
        start=visual(root,actor,target,60,routine=1,direction=1.25)
        self.assertTrue(all(batch.count(start)==1 for batch in self.duet_packets(a,b)))
        self.assertEqual(a.c.world_mobs.cooldowns[root],200.)
        self.now=owner.delayed_child.due
        self.sample(b,x=10020);self.pump(b);self.pump(a)
        placement(child,10020)
        default=visual(child,actor,target,60,routine=0x101,direction=1.25)
        received=self.duet_packets(a,b,target_x=10020)
        self.assertTrue(all(batch.count(default)==1 for batch in received))
        self.assertFalse(any(fixture.op(packet)==0x58d for batch in received for packet in batch))
        player_removals=set()
        for player,own in ((a,actor),(b,target)):
            rows=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            self.assertEqual(set(rows),{'400256','1080'})
            for row in rows.values():
                self.assertEqual(row['until'],self.now+100)
                player_removals.add(build_buff_remove(own,row['id'],row['serial']))

        query,=[job['payload'] for job in a.sent if job['type']=='npc_height_query'
                and any(point['key']=='yeshanghai-npc' for point in job['payload']['points'])]
        point,=query['points']
        self.assertEqual((point['x'],point['y'],point['layer']),(10000,19450,0))
        self.assertTrue(a.terrain.receive(dict(query,kind='npc_height_result',points=[dict(point,
                              ok=True,wire_z=1512,physical_z=3024,z_factor=2)])))
        received=self.duet_packets(a,b,target_x=10020)
        spawn,=[packet for packet in received[0] if fixture.op(packet)==0x58d]
        npc=struct.unpack_from('>Q',spawn,12+0x2e)[0]
        name_delta=struct.unpack_from('>I',spawn,12+0x36)[0]-7
        self.assertEqual(struct.unpack_from('>ifB',spawn,12+0x41+name_delta),(20186156,0.,100))
        self.assertEqual(struct.unpack_from('>iiiB',spawn,12+0x19),(10000,19450,1512,0))
        effects=tuple(build_buff_add(npc,buff,npc,serial,0,run_forever=True)
                      for serial,buff in enumerate((402169,402170),1))
        for batch in received:
            self.assertEqual([p for p in batch if p==spawn or p in effects],[spawn,*effects])

        leave=build_npc_leave(npc)
        self.now+=100.001
        received=self.duet_packets(a,b,target_x=10020)
        self.assertLessEqual(player_removals,set().union(*received))
        self.assertTrue(all(leave not in batch for batch in received))
        self.now+=5
        for batch in self.duet_packets(a,b,target_x=10020):
            self.assertEqual([p for p in batch if p in (
                build_buff_remove(npc,402169,1),build_buff_remove(npc,402170,2),leave)],
                [build_buff_remove(npc,402169,1),build_buff_remove(npc,402170,2),leave])
        self.assertTrue(all(leave not in batch for batch in self.duet_packets(a,b,target_x=10020)))

    def test_fengxie_queries_the_selected_branch_at_the_targets_current_position(self):
        from fashion_youyu_protocol import cast as visual
        from native_buff_protocol import build_buff_remove
        from test_fashion_youyu_cast import request as cast

        root,child=20201746,20201738
        a,b,actor,target=self.duet_pair(2020322,root)
        owner=a.c.fashion_youyu
        request=cast(actor,target,sid=root,flow=57)
        self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,cast(actor,target,sid=child))))

        def query(skill,x):
            job=next(job for job in reversed(a.sent) if job['type']=='fashion_placement_query')
            self.assertEqual(job['type'],'fashion_placement_query')
            args=job['payload']
            self.assertEqual((args['skill_id'],args['position'],args['target_actor']),
                             (skill,[float(x),20000.,3000.],str(target)))
            return args

        def reply(args,allowed=True):
            self.sample(a)
            return a.terrain.receive(dict(args,kind='fashion_placement_result',known=True,
                cylinder_ok=allowed,summon_ok=None,sample_sequence=a.sequence))

        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertTrue(reply(query(root,10010),allowed=False))
        self.assertIn(0x17d,map(fixture.op,self.pump(a)))
        self.assertNotIn(root,a.c.world_mobs.cooldowns)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertTrue(reply(query(root,10010)))
        start=visual(root,actor,target,57,routine=1,direction=1.25)
        self.assertTrue(all(packets.count(start)==1 for packets in self.duet_packets(a,b)))
        due=owner.delayed_child.due
        self.assertEqual(a.c.world_mobs.cooldowns[root],160.)

        self.now=due-.001
        self.sample(b,x=10030);self.pump(b);self.pump(a)
        query(root,10010)
        self.now=due
        self.sample(a);self.pump(a)
        old=query(child,10030)
        self.sample(b,x=10060);self.pump(b);self.pump(a)
        current=query(child,10060)
        self.assertNotEqual(old['request_id'],current['request_id'])
        self.assertFalse(reply(old))
        self.assertTrue(reply(current))

        default=visual(child,actor,target,57,routine=0x101,direction=1.25)
        for packets in self.duet_packets(a,b,target_x=10060):
            self.assertEqual(packets.count(default),1)
        removals=set()
        for player,own,other in ((a,actor,target),(b,target,actor)):
            rows=player.c.fashion_youyu.entry.state['buffs'][str(own)]
            self.assertEqual(set(rows),{'400256','1080'})
            self.assertEqual(rows['400256']['source'],actor)
            self.assertEqual(rows['1080']['source'],other)
            for row in rows.values():
                self.assertEqual((row['literal_book_source'],row['original_lifetime_literal']),(child,30000))
                removals.add(build_buff_remove(own,row['id'],row['serial']))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.now+=30.001
        self.assertLessEqual(removals,set().union(*self.duet_packets(a,b,target_x=10060)))
        self.assertFalse(owner.host.terrain.enable_fashion_placement().waiting)

    def test_fengxie_does_not_emit_a_child_when_its_own_cylinder_is_blocked(self):
        from fashion_youyu_protocol import cast as visual
        from test_fashion_youyu_cast import request as cast

        root,child=20201746,20201740
        a,b,actor,target=self.duet_pair(2020322,root,models=(1,2))
        owner=a.c.fashion_youyu
        request=cast(actor,target,sid=root,flow=58)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        for skill,allowed in ((root,True),(child,False)):
            args=a.sent[-1]['payload']
            self.assertEqual(args['skill_id'],skill)
            self.sample(a)
            self.assertTrue(a.terrain.receive(dict(args,kind='fashion_placement_result',known=True,
                cylinder_ok=allowed,summon_ok=None,sample_sequence=a.sequence)))
            packets=self.duet_packets(a,b)
            if allowed:
                start=visual(root,actor,target,58,routine=1,direction=1.25)
                self.assertTrue(all(start in batch for batch in packets))
                self.now=owner.delayed_child.due
                self.duet_packets(a,b)
            else:
                self.assertFalse(any(fixture.op(packet)==0x15f for batch in packets for packet in batch))
        self.assertEqual(a.c.world_mobs.cooldowns[root],160.)
        self.assertIsNone(owner.delayed_child)
        self.assertFalse(self.casts.transactions.reserved)
        self.assertFalse(a.terrain.enable_fashion_placement().waiting)
        for player,own in ((a,actor),(b,target)):
            rows=player.c.fashion_youyu.entry.state['buffs'].get(str(own),{})
            self.assertFalse({'400256','1080'}&rows.keys())

    def test_five_books_deliver_only_the_accepted_delayed_duet_with_original_expiry(self):
        from copy import deepcopy
        from unittest.mock import patch
        import fashion_youyu_protocol as duet
        from fashion_youyu_effects import skill_row
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_items import NormalItem
        from test_fashion_youyu_cast import request as cast
        from test_fashion_youyu_protocol import CPU
        from test_skill_books import use

        cases=((2020347,20201863,20201865,20201865,100,21300,31900),
               (2020360,20201934,20201936,20201937,100,16100,17800),
               (2020373,20201985,20201987,20201987,40,21700,21700),
               (2020382,20202031,20202033,20202033,40,21700,21700),
               (2020391,20202069,20202071,20202071,40,21700,21700))
        a,b,actor,target=self.duet_pair(cases[0][0],cases[0][1],invite=False)
        mall=a.c.world_mobs.mall
        draft=deepcopy(mall.store.state)
        for position,(book,*_) in enumerate(cases[1:]):
            draft.items.append(NormalItem(book,draft.next_guid,1,position,flags=1))
            draft.next_guid+=1
        mall.store._commit(draft);mall._restore()
        for position in range(len(cases)-1):
            self.pump(a,a.c.handle_request(0x3e80,use(position,flow=10+position,actor=actor)))
        self.duet_packets(a,b)
        source=a.c.fashion_youyu
        events=[]
        for player in (a,b):
            player.c.world_mobs.clock=lambda:self.now
            player.c.fashion_youyu.entry.emit=lambda name,**data:events.append((name,data))

        def phases(packets):
            return [p for p in packets if fixture.op(p)==0x15f]

        for flow,(_,root,child,behavior,cooldown,interaction_ms,bind_ms) in enumerate(cases,60):
            with self.subTest(root=root):
                events.clear()
                learned=set(a.c.profile['_literal_book_skills'])
                self.assertLessEqual(set(range(root,root+10)),learned)
                request=cast(actor,target,sid=root,flow=flow,direction=0.)
                self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,request)))
                self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,cast(actor,target,sid=child,flow=flow))))
                invite=self.owned(a,duet.INVITE,duet.payload(duet.INVITE,flow,target,root))
                self.assertEqual(a.c.handle_request(duet.INVITE,invite),[])
                self.assertIn(duet.INVITED,map(fixture.op,self.pump(b)))
                answer=self.owned(b,duet.ANSWER,duet.payload(duet.ANSWER,0,actor,root,0))
                self.assertEqual(b.c.handle_request(duet.ANSWER,answer),[])
                self.assertIn(duet.RESULT,map(fixture.op,self.pump(a)))
                self.assertEqual(a.c.handle_request(0x172,request),[],source.entry.last_result)
                start=duet.cast(root,actor,target,flow,routine=1,direction=0.)
                self.assertEqual([phases(p) for p in self.duet_packets(a,b)],[[start],[start]])
                due=source.delayed_child.due
                self.assertAlmostEqual(due,self.now+.1)
                self.assertAlmostEqual(a.c.world_mobs.cooldowns[root],self.now+cooldown)
                self.assertNotIn(root,b.c.world_mobs.cooldowns)
                self.now=due-.001
                self.assertEqual([phases(p) for p in self.duet_packets(a,b)],[[],[]])
                if root==duet.KUIJU:
                    target_owner=b.c.fashion_youyu
                    old_power=self.casts.snapshots[target_owner.tx.lease.token].context['powers'][4]
                    ticker=b.c.active[1].power4
                    ticker.reset()
                    with patch.object(ticker,'clock',side_effect=(1000.,1001.)):
                        self.assertEqual(ticker.poll(),[])
                        self.assertTrue(self.pump(b,ticker.poll()))
                    self.assertGreater(b.c.world_mobs.store.state.powers[4][0],old_power[0])
                self.now=due
                packets=self.duet_packets(a,b)
                default=duet.cast(child,actor,target,flow,routine=0x101,direction=0.)
                self.assertEqual(skill_row(child)['behaviorID'],behavior)
                self.assertEqual([phases(p) for p in packets],[[default],[default]],events[-12:])
                self.assertEqual(CPU(default[12:]).run(0x3BEFEF0),(0,len(default)-12))
                removals={}
                for player,own,other in ((a,actor,target),(b,target,actor)):
                    rows=player.c.fashion_youyu.entry.state['buffs'][str(own)]
                    self.assertEqual(set(rows),{'400256','1080'})
                    for status,creator,millis,parameters in ((400256,actor,interaction_ms,((54,1),)),
                                                              (1080,other,bind_ms,((54,1),(12,1)))):
                        row=rows[str(status)]
                        self.assertEqual((row['source'],row['literal_book_source']),(creator,child))
                        self.assertAlmostEqual(row['until'],due+millis/1000)
                        added=build_buff_add(own,status,creator,row['serial'],millis,statuses=parameters)
                        for reply in packets:self.assertIn(added,reply)
                        removals.setdefault(row['until'],set()).add(build_buff_remove(own,status,row['serial']))
                self.assertEqual(a.c.handle_request(0x172,request),[])
                self.assertEqual([phases(p) for p in self.duet_packets(a,b)],[[],[]])
                for when,expected in sorted(removals.items()):
                    self.now=when+.001
                    observed=set().union(*self.duet_packets(a,b))
                    self.assertTrue(expected.issubset(observed))

    def test_longqi_drops_a_delayed_child_when_its_partner_transfers(self):
        from native_travel_catalog import route
        from test_fashion_youyu_cast import request as cast

        root,child=20201863,20201867
        a,b,actor,target=self.duet_pair(2020347,root,models=(1,2))
        self.assertEqual(a.c.handle_request(0x172,cast(actor,target,sid=root)),[])
        self.duet_packets(a,b)
        owner=a.c.fashion_youyu
        self.assertEqual(owner.delayed_child.parent.common['child'],child)
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.now=owner.delayed_child.due
        self.sample(a)
        self.assertFalse(any(fixture.op(p)==0x15f and int.from_bytes(p[12:16],'big')==child for p in self.pump(a)))
        self.assertFalse({'400256','1080'}&owner.entry.state['buffs'].get(str(actor),{}).keys())
        self.assertEqual(a.c.world_mobs.cooldowns[root],200.)
        self.assertIsNone(owner.delayed_child)

    def test_huanye_requires_owned_thanks_and_sows_once_on_normal_entry(self):
        from fashion_hufang import ROOT, SOW, THANKS, FLOWERS
        from fashion_temporary_skills import changes
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_skill_cooldowns import binding,build_skill_cooldown
        second=self.f.create(0)
        a=self.fresh();b=self.fresh();self.ready(a);self.ready(b,second)
        self.sample(a);self.sample(b,x=10010)
        self.pump(a);self.pump(b);self.pump(a)
        e=b.c.fashion_youyu.entry;e.clock=lambda:self.now
        world=b.c.world_mobs;world.clock=lambda:self.now
        source=a.c.role['actor_id'];recipient=b.c.role['actor_id']
        self.assertNotIn(ROOT,b.c.profile.get('_literal_book_skills',()))

        def request(flow):
            return self.owned(b,0x172,struct.pack('>IIHBffQB',flow,SOW,flow,3,0.,0.,0,0))

        rejected=self.pump(b,b.c.handle_request(0x172,request(71)))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        e.scope=b.c.fashion_youyu.tx.context()['scope'];e.state=e.fresh_state(e.scope)
        # Use the original area effect instance as the input to the independent recipient cast.
        e.add_buff(e.state,recipient,THANKS,20000,[],source=source,literal_book=True)
        active=e.state['buffs'][str(recipient)];thanks=active[str(THANKS)]
        self.assertFalse(e.handles(SOW))
        thanks.update(literal_book_anchor=ROOT,literal_book_source=ROOT)
        self.assertTrue(e.handles(SOW))
        self.assertEqual(changes(e,None,e.state),[])
        self.assertTrue(b.c.fashion_youyu.publish_current())
        self.assertIn(SOW,self.peers._view(b.c.fashion_youyu.tx.lease).learned)
        frames=self.pump(b,b.c.handle_request(0x172,request(72)))
        frames+=self.pump(b)
        own=e.state['buffs'][str(recipient)]
        self.assertIn(str(FLOWERS),own,(e.last_result,[p.hex() for p in frames]))
        plant=own[str(FLOWERS)]
        self.assertNotIn(str(THANKS),own)
        self.assertIn(build_buff_remove(recipient,THANKS,thanks['serial']),frames)
        self.assertIn(build_buff_add(recipient,FLOWERS,recipient,plant['serial'],1000),frames)
        self.assertIn(build_skill_cooldown(binding(SOW)),frames)
        self.assertEqual(world.cooldowns[SOW],110.)
        self.assertFalse(e.handles(SOW))
        self.assertNotIn(SOW,b.c.profile['skills'])
        duplicate=self.pump(b,b.c.handle_request(0x172,request(72)))
        self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x161,0x4269) for p in duplicate))
        self.now=101.;self.sample(b,x=10010)
        self.assertIn(build_buff_remove(recipient,FLOWERS,plant['serial']),self.pump(b))

    def test_self_selected_fashion_effects_remain_on_the_caster(self):
        import copy
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_items import NormalItem
        from test_skill_books import use
        from test_fashion_youyu_cast import request as cast
        from static.world_mobs.world_mob_packets import accepted_identity

        ding,griffin=20201558,20201499
        a,b,actor,target=self.duet_pair(2020289,ding,invite=False)
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items.append(NormalItem(2020300,draft.next_guid,1,0,flags=1))
        draft.next_guid+=1
        mall.store._commit(draft);mall._restore()
        self.pump(a,a.c.handle_request(0x3e80,use(flow=2,actor=actor)))
        self.assertIn(griffin,a.c.profile['_literal_book_skills'])
        for player in (a,b):
            player.c.world_mobs.clock=lambda:self.now
        entry=a.c.fashion_youyu.entry
        target_entry=b.c.fashion_youyu.entry
        self.duet_packets(a,b)
        self.assertTrue(entry.handles(ding) and entry.handles(griffin))

        for flow,(skill,expected,cooldown) in enumerate((
                (ding,((401885,6100),(401817,16100)),10),(griffin,((401436,10000),),20)),80):
            with self.subTest(spell=skill):
                if skill==ding:
                    self.sample(a,battle=True);self.pump(a)
                    blocked=a.c.handle_request(0x172,cast(actor,target,sid=skill,flow=flow-1))
                    self.assertIn(0x17d,map(fixture.op,self.pump(a,blocked)))
                    self.assertNotIn(skill,a.c.world_mobs.cooldowns)
                    self.sample(a);self.pump(a)
                packets=self.pump(a,a.c.handle_request(0x172,cast(actor,target,sid=skill,flow=flow)))
                own,_=self.duet_packets(a,b)
                packets.extend(own)
                self.assertTrue(entry.last_result['accepted'],entry.last_result)
                default=[accepted_identity(p) for p in packets if fixture.op(p)==0x15f
                         and int.from_bytes(p[12:16],'big')==skill]
                self.assertTrue(any(row['is_default'] for row in default))
                self.assertTrue(all(target not in row['targets'] for row in default))
                self.assertEqual(a.c.world_mobs.cooldowns[skill],self.now+cooldown)
                own_rows=entry.state['buffs'][str(actor)]
                other_rows=(target_entry.state or {}).get('buffs',{}).get(str(target),{})
                removals=[]
                for bid,duration in expected:
                    row=own_rows[str(bid)]
                    self.assertEqual((row['source'],row['literal_book_anchor']),(actor,skill))
                    self.assertAlmostEqual(row['until'],self.now+duration/1000)
                    self.assertIn(build_buff_add(actor,bid,actor,row['serial'],duration),packets)
                    self.assertNotIn(str(bid),other_rows)
                    removals.append(build_buff_remove(actor,bid,row['serial']))
                self.now+=max(duration for _,duration in expected)/1000
                expired,_=self.duet_packets(a,b)
                self.assertTrue(all(packet in expired for packet in removals))

    def test_lingrun_applies_self_origin_target_speed_inside_the_original_rectangle(self):
        import copy
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use

        spell,buff=20201633,402010
        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=players=tuple(self.fresh()for _ in range(4))
        self.ready(a)
        for player,role in zip(players[1:],roles):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020303,88,1,0,flags=1)]
        mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id'];target=b.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertIn(spell,a.c.profile['_literal_book_skills'])
        self.assertNotIn(spell,b.c.profile.get('_literal_book_skills',()))
        points=[(10000,20000),(10500,20075),(10800,20025),(10400,20076)]

        def collect(*,battle=False):
            batches=[[] for _ in players]
            for _ in range(7):
                for player,batch,(x,y) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,battle=battle and player is a)
                    batch.extend(self.pump(player))
            return batches

        def request(flow):
            return self.owned(a,0x172,struct.pack('>IIHBffQB',flow,spell,flow,3,0.,0.,d.c.role['actor_id'],0))

        def default(batch):
            return [v for p in batch if fixture.op(p)==0x15f and int.from_bytes(p[12:16],'big')==spell
                    if (v:=accepted_identity(p))['routine']==0x101]

        collect(battle=True)
        self.assertIn(0x17d,map(fixture.op,a.c.handle_request(0x172,request(81))))
        self.assertNotIn(spell,a.c.world_mobs.cooldowns)
        protected=c.c.fashion_youyu.entry
        protected.scope=c.c.fashion_youyu.tx.context()['scope'];protected.state=protected.fresh_state(protected.scope)
        protected.add_buff(protected.state,protected.actor,401440,120000,[])
        collect()
        lease=b.c.fashion_youyu.tx.lease
        baseline=self.peers._view(lease).speed_info[:2]
        self.assertEqual(a.c.handle_request(0x172,request(82)),[])
        batches=collect()
        self.assertEqual([tuple(v['targets'])for v in default(batches[0])],[(target,)])
        self.assertEqual([tuple(v['targets'])for v in default(batches[1])],[(target,)])
        self.assertTrue(all(not default(batch)for batch in batches[2:]))
        recipient=b.c.fashion_youyu.entry
        row=recipient.state['buffs'][str(target)][str(buff)]
        self.assertEqual((row['source'],row['literal_book_anchor'],row['until']),(target,spell,160.))
        add=build_buff_add(target,buff,target,row['serial'],60000,statuses=((54,1),))
        self.assertTrue(all(batch.count(add)==1 for batch in batches[:2]))
        for player in (a,c,d):
            entry=player.c.fashion_youyu.entry
            self.assertNotIn(str(buff),(entry.state or {}).get('buffs',{}).get(str(entry.actor),{}))
        self.assertEqual(self.peers._view(lease).speed_info[:2],tuple(max(0,v-150)for v in baseline))
        self.assertEqual(a.c.world_mobs.cooldowns[spell],110.)
        self.assertEqual(a.c.handle_request(0x172,request(82)),[])

        self.now=160.
        expired=collect()
        self.assertIn(build_buff_remove(target,buff,row['serial']),expired[1])
        self.assertEqual(self.peers._view(lease).speed_info[:2],baseline)
        points[1]=(10099,20000)
        collect()
        self.assertEqual(a.c.handle_request(0x172,request(83)),[])
        action,=default(collect()[0])
        self.assertFalse(action['targets'])
        self.assertEqual(a.c.world_mobs.cooldowns[spell],170.)

    def test_both_splash_books_use_rectangle_and_learned_single_target_actions(self):
        import copy
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use

        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=players=tuple(self.fresh() for _ in range(4))
        self.ready(a)
        for player,role in zip(players[1:],roles):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020340,88,1,0,flags=1),NormalItem(2020341,89,1,1,flags=1)]
        mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id']
        for index in range(2):
            self.pump(a,a.c.handle_request(0x3e80,use(position=index,flow=index+1,actor=actor)))
        self.assertTrue(set(range(20201827,20201831))<=set(a.c.profile['_literal_book_skills']))
        points=[(10000,20000),(10500,20075),(10500,20076),(10600,20000)]

        def collect(*,source_battle=False):
            batches=[[] for _ in players]
            for _ in range(7):
                for player,batch,(x,y) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,battle=player is d or source_battle and player is a)
                    batch.extend(self.pump(player))
            return batches

        def cast(spell,flow,target):
            raw=self.owned(a,0x172,struct.pack('>IIHBffQB',flow,spell,flow,3,0.,0.,target,0))
            return a.c.handle_request(0x172,raw)

        def entry(player):return player.c.fashion_youyu.entry

        def speed(player):
            return self.peers._view(player.c.fashion_youyu.tx.lease).speed_info[:2]

        def targets(batch,spell):
            return [tuple(v['targets']) for p in batch if fixture.op(p)==0x15f
                    and int.from_bytes(p[12:16],'big')==spell
                    if (v:=accepted_identity(p))['routine']==0x101]

        collect(source_battle=True)
        self.assertIn(0x17d,map(fixture.op,cast(20201828,80,entry(c).actor)))
        self.assertNotIn(20201828,a.c.world_mobs.cooldowns)
        collect()
        from native_skill_cooldowns import binding
        for root in (20162606,20201505,20201633,20201828,20201830):
            self.assertEqual([(g['id'],int(g['duration_ms'])) for g in binding(root)['groups']
                              if g['id'] in (0,9) and g['duration_ms']>0],[(0,1000),(9,1000)])
        summons=a.c.fashion_summons
        summons.clock=lambda:self.now
        summons.cooldowns[(actor,9)]=self.now+1
        blocked_cooldowns=copy.deepcopy(summons.cooldowns)
        rejected=cast(20201828,79,entry(c).actor)
        self.assertIn(0x17d,map(fixture.op,rejected))
        self.assertEqual(summons.cooldowns,blocked_cooldowns)
        self.assertNotIn(20201828,a.c.world_mobs.cooldowns)
        self.assertFalse(self.casts.frames)
        self.assertFalse(self.casts.transactions.reserved)
        summons.cooldowns.pop((actor,9))
        baseline={entry(p).actor:speed(p) for p in (b,c)}
        for k,(root,child,buff) in enumerate(((20201828,20201827,402243),(20201830,20201829,402254))):
            with self.subTest(spell=root):
                flow=81+3*k
                self.assertEqual(cast(root,flow,entry(c).actor),[])
                opened=collect()
                self.assertEqual(targets(opened[0],root),[])
                self.assertEqual(a.c.world_mobs.cooldowns[root],self.now+8)
                self.assertEqual(summons.cooldowns[(actor,0)],self.now+1)
                self.assertEqual(summons.cooldowns[(actor,9)],self.now+1)
                self.assertEqual(summons.shared_group_records[(actor,9)],(self.now+1,1000))
                self.now+=4.999
                inside,outside=b,c
                if k:
                    points[1],points[2]=points[2],points[1]
                    inside,outside=c,b
                self.assertEqual(targets(collect()[0],root),[])
                self.now+=.002
                area=collect()
                self.assertEqual(targets(area[0],root),[(entry(inside).actor,)])
                self.assertEqual(targets(area[0],child),[(entry(inside).actor,)])
                self.assertEqual(cast(root,flow,entry(c).actor),[])
                self.assertIn(0x17d,map(fixture.op,cast(child,flow+1,entry(d).actor)))
                self.assertEqual(cast(child,flow+2,entry(outside).actor),[],entry(a).last_result)
                direct=collect()
                self.assertEqual(targets(direct[0],child),[(entry(outside).actor,)])
                self.assertNotIn(child,a.c.world_mobs.cooldowns)
                active=[]
                for player,batch,anchor in ((inside,area[players.index(inside)],root),
                                            (outside,direct[players.index(outside)],child)):
                    owner=entry(player)
                    row=owner.state['buffs'][str(owner.actor)][str(buff)]
                    self.assertEqual((row['source'],row['literal_book_source'],row['literal_book_anchor'],row['until']),
                                     (actor,child,anchor,self.now+60))
                    self.assertIn(build_buff_add(owner.actor,buff,actor,row['serial'],60000,statuses=((54,1),)),batch)
                    self.assertEqual(speed(player),tuple(max(0,v-150) for v in baseline[owner.actor]))
                    active.append(row)
                self.now+=60.01
                expired=collect()
                for player,row in zip((inside,outside),active):
                    owner=entry(player)
                    self.assertIn(build_buff_remove(owner.actor,buff,row['serial']),expired[players.index(player)])
                    self.assertEqual(speed(player),baseline[owner.actor])

    def _youyu_group9_boundary_case(self):
        import copy
        from native_items import NormalItem
        from test_skill_books import use

        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=players=tuple(self.fresh() for _ in range(4))
        self.ready(a)
        for player,role in zip(players[1:],roles):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020340,88,1,0,flags=1)]
        mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(position=0,flow=1,actor=actor)))
        self.assertIn(20201828,a.c.profile['_literal_book_skills'])
        points=[(10000,20000),(10500,20075),(10500,20076),(10600,20000)]

        def collect(*,source_battle=False):
            batches=[[] for _ in players]
            for _ in range(7):
                for player,batch,(x,y) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,battle=source_battle and player is a)
                    batch.extend(self.pump(player))
            return batches

        def cast(spell,flow,target):
            raw=self.owned(a,0x172,struct.pack('>IIHBffQB',flow,spell,flow,3,0.,0.,target,0))
            return a.c.handle_request(0x172,raw)

        return copy, a, c, actor, c.c.role['actor_id'], collect, cast

    def test_youyu_group9_exact_deadline_accepts_and_installs_original_groups(self):
        copy,a,c,actor,target,collect,cast=self._youyu_group9_boundary_case()
        summons=a.c.fashion_summons;summons.clock=lambda:self.now
        root=20201828
        collect()
        deadline=self.now+1.
        summons.cooldowns[(actor,9)]=deadline
        before=copy.deepcopy(summons.cooldowns)
        denied=cast(root,70,target)
        self.assertIn(0x17d,map(fixture.op,denied))
        self.assertEqual(summons.cooldowns,before)
        self.assertNotIn(root,a.c.world_mobs.cooldowns)
        self.now=deadline
        collect()
        self.assertEqual(cast(root,71,target),[])
        collect()
        self.assertEqual(a.c.world_mobs.cooldowns[root],self.now+8)
        self.assertEqual(summons.cooldowns[(actor,0)],self.now+1)
        self.assertEqual(summons.cooldowns[(actor,9)],self.now+1)
        self.assertEqual(summons.shared_group_records[(actor,9)],(self.now+1,1000))

    def test_youyu_group9_rechecked_before_commit_after_plan(self):
        copy,a,c,actor,target,collect,cast=self._youyu_group9_boundary_case()
        summons=a.c.fashion_summons;summons.clock=lambda:self.now
        root=20201828
        collect()
        before_cooldowns=copy.deepcopy(summons.cooldowns)
        before_records=copy.deepcopy(summons.shared_group_records)
        import traceback
        store=a.c.world_mobs.store
        original_commit=store._commit
        resource_tick_path=CORE/'native_resource_tick_receipt.py'
        request_commits=[]
        transaction=a.c.fashion_youyu.tx
        original_charge=transaction.commit
        injected=[]

        def observe_commit(proposed):
            stack=traceback.extract_stack()
            resource_tick=any(frame.name=='commit' and Path(frame.filename).resolve()==resource_tick_path for frame in stack)
            if not resource_tick:request_commits.append(proposed)
            return original_commit(proposed)

        def inject_group9(effects):
            summons.cooldowns[(actor,9)]=self.now+1.
            injected.append(effects)
            return original_charge(effects)

        with patch.object(store,'_commit',side_effect=observe_commit), patch.object(transaction,'commit',side_effect=inject_group9):
            self.assertEqual(cast(root,72,target),[])
            self.assertTrue(self.casts.transactions.reserved)
            rejected=collect()
        self.assertEqual(len(injected),1)
        self.assertEqual(request_commits,[])
        self.assertIn(0x17d,map(fixture.op,rejected[0]))
        self.assertIn('冷却',a.c.fashion_youyu.entry.last_result['reason'])
        self.assertNotIn(root,a.c.world_mobs.cooldowns)
        self.assertEqual(summons.cooldowns,{**before_cooldowns,(actor,9):self.now+1.})
        self.assertEqual(summons.shared_group_records,before_records)
        self.assertFalse(self.casts.frames)
        self.assertFalse(self.casts.transactions.reserved)
        self.assertNotIn((root,72),a.c.fashion_youyu.entry.seen)

    def test_production_ingress_routes_youyu_group9_rejection_through_coordinator(self):
        import copy
        import json
        import traceback
        from native_items import NormalItem
        from test_skill_books import use

        for career in (1,0,5):self.f.create(career)
        root=20201828
        terrain=TerrainBridge(clock=lambda:self.now);terrain.bind(lambda payload:None)
        coordinators=[]

        def handler_factory(emit):
            c=create_career_handlers(fixture.CANDIDATE,emit,terrain=terrain,team_registry=self.registry,
                                     youyu_casts=self.casts)[0]
            original_bind=c.bind_connection

            def bind_and_prepare(connection):
                original_bind(connection)
                self.f.login(c);self.f.select(c,c.roles.roles[0])
                actor=c.role['actor_id']
                c.active[0].entry_skills.clock=lambda:self.now;c.world_mobs.clock=lambda:self.now
                mall=c.world_mobs.mall;draft=copy.deepcopy(mall.store.state)
                draft.items=[NormalItem(2020340,88,1,0,flags=1)];mall.store._commit(draft);mall._restore()
                c.handle_request(0x3e80,use(position=0,flow=1,actor=actor))
                self.assertIn(root,c.profile['_literal_book_skills'])
                scene_request=struct.pack('>IIQQI',40,0xd47,10,actor,0xd47)+struct.pack('>III',c.travel.location['map_id'],0,0)
                c.handle_request(0xd47,scene_request)
                self.assertTrue(c.scene_ready);self.assertIs(type(c.team),RaidTeam)
                summons=c.fashion_summons;summons.clock=lambda:self.now
                summons.cooldowns[(actor,9)]=self.now+1.
                self.sample(SimpleNamespace(c=c,terrain=terrain,sequence=0))

            c.bind_connection=bind_and_prepare
            coordinators.append(c)
            return [c]

        server=LocalServer(fixture.CANDIDATE,Path(self.f.root)/'youyu_production_ingress.server.jsonl',
                           handler_factory).start()
        request_commits=[]

        def observe_commit(proposed):
            stack=traceback.extract_stack()
            ingress_request=any(frame.name=='respond' and Path(frame.filename).resolve()==CORE/'native_local_server.py'
                               for frame in stack)
            if ingress_request:request_commits.append(proposed)
            return original_commit(proposed)

        try:
            with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                client.settimeout(3)
                if not server.connected.wait(10):
                    self.fail(server.log_path.read_text(encoding='utf-8'))
                c=coordinators[0];actor=c.role['actor_id']
                summons=c.fashion_summons;entry=c.active[0].entry_skills;store=c.world_mobs.store
                before_cooldowns=copy.deepcopy(summons.cooldowns)
                before_records=copy.deepcopy(summons.shared_group_records)
                before_gcd=summons.performance_gcd
                before_world_cooldowns=copy.deepcopy(c.world_mobs.cooldowns)
                original_commit=store._commit
                body=struct.pack('>IIHBffQB',73,root,73,3,0.,0.,actor,0)
                request=struct.pack('>IIQQI',28+len(body),0x172,10,actor,0x172)+body
                with patch.object(entry,'plan',wraps=entry.plan) as plans, \
                     patch.object(store,'_commit',side_effect=observe_commit):
                    client.sendall(wire(request))
                    received=FrameReader()
                    packets=[]
                    while not any(fixture.op(packet)==0x17d for packet in packets):
                        try:chunk=client.recv(65536)
                        except TimeoutError:self.fail(server.log_path.read_text(encoding='utf-8'))
                        if not chunk:self.fail(server.log_path.read_text(encoding='utf-8'))
                        packets.extend(received.feed(chunk))
                    self.assertFalse(received.pending)
                    plans.assert_not_called()
        finally:
            server.close()

        rejected=[packet for packet in packets if fixture.op(packet)==0x17d]
        self.assertEqual(len(rejected),1)
        self.assertIn('冷却',entry.last_result['reason'])
        self.assertEqual(request_commits,[])
        self.assertEqual(summons.cooldowns,before_cooldowns)
        self.assertEqual(summons.shared_group_records,before_records)
        self.assertEqual(summons.performance_gcd,before_gcd)
        self.assertEqual(c.world_mobs.cooldowns,before_world_cooldowns)
        self.assertNotIn(root,c.world_mobs.cooldowns)
        self.assertFalse(self.casts.frames)
        self.assertFalse(self.casts.transactions.reserved)
        self.assertNotIn((root,73),entry.seen)
        rows=[json.loads(line)for line in server.log_path.read_text(encoding='utf-8').splitlines()]
        request_rows=[row for row in rows if row.get('kind')=='request' and row.get('mid')==0x172]
        response_rows=[row for row in rows if row.get('kind')=='response' and row.get('mid')==0x17d]
        self.assertEqual(len(request_rows),1);self.assertEqual(request_rows[0]['hex'],request.hex())
        self.assertEqual(len(response_rows),1);self.assertEqual(response_rows[0]['hex'],rejected[0].hex())
        connection_id=request_rows[0]['connection_id']
        self.assertEqual(connection_id,response_rows[0]['connection_id'])
        connection_rows=[row for row in rows if row.get('connection_id')==connection_id]
        self.assertEqual(sum(row.get('kind')=='connected' for row in connection_rows),1)
        self.assertEqual(sum(row.get('kind')=='disconnected' for row in connection_rows),1)
        self.assertFalse(any(row.get('kind')=='handler_close_error' for row in connection_rows))
        self.assertFalse(any(row.get('kind')=='connection_error'for row in rows))
        self.assertFalse(server.connections)
        self.assertFalse(server.control_queues)

    def test_hammer_waits_for_its_original_target_and_cast_time(self):
        import copy
        import fashion_hammer as hammer
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use

        roles=[self.f.create(career) for career in (1,0)]
        a,b,c=players=tuple(self.fresh() for _ in range(3))
        for player,role in zip(players,(a.c.roles.roles[0],*roles)):
            self.ready(player,role)
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020330,88,1,0,flags=1)]
        mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertTrue(hammer.ROUTES|{hammer.MISS}<=set(a.c.profile['_literal_book_skills']))
        self.assertEqual(a.c.profile['_role_gender'],0)
        points=[(10000,20000),(10040,20016),(10060,20000)]

        def collect(*,battle=False):
            batches=[[] for _ in players]
            for _ in range(7):
                for player,batch,(x,y) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,battle=battle and player is a)
                    batch.extend(self.pump(player))
            return batches

        def cast(spell,flow,target):
            raw=self.owned(a,0x172,struct.pack('>IIHBffQB',flow,spell,flow,3,0.,0.,target,0))
            return a.c.handle_request(0x172,raw)

        def actions(batch,spell,routine):
            return [tuple(v['targets']) for p in batch if fixture.op(p)==0x15f
                    and int.from_bytes(p[12:16],'big')==spell
                    if (v:=accepted_identity(p))['routine']==routine]

        def buff(player):
            entry=player.c.fashion_youyu.entry
            return entry.state['buffs'].get(str(entry.actor),{}).get('402255')

        collect(battle=True)
        target=b.c.role['actor_id']
        self.assertIn(0x17d,map(fixture.op,cast(hammer.ROOT,80,target)))
        self.assertNotIn(hammer.ROOT,a.c.world_mobs.cooldowns)
        points[2]=(10071,20000)
        collect()
        self.assertEqual(cast(hammer.ROOT,81,target),[])
        self.assertFalse(actions(collect()[0],hammer.MISS,0x101))
        self.assertEqual(a.c.world_mobs.cooldowns[hammer.ROOT],110.)
        self.now=100.099
        self.assertFalse(actions(collect()[0],hammer.MISS,0x101))
        self.now=100.101
        self.assertEqual(len(actions(collect()[0],hammer.MISS,0x101)),1)
        self.assertIsNone(buff(b))

        self.now=110.01
        points[1]=(10040,20000)
        collect()
        self.assertEqual(cast(hammer.ROOT,82,c.c.role['actor_id']),[])
        self.assertFalse(actions(collect()[0],20201787,0x21))
        points[2]=(10035,20000)
        self.now=110.111
        opened=collect()
        for batch in opened[:2]:self.assertEqual(actions(batch,20201787,0x21),[(target,)])
        self.assertIsNone(buff(b))
        self.now=112.410
        collect()
        self.assertIsNone(buff(b))
        self.now=112.412
        settled=collect()
        row=buff(b)
        self.assertIsNotNone(row)
        self.assertEqual((row['source'],row['literal_book_source'],row['until']),(target,20201787,self.now+1))
        self.assertIn(build_buff_add(target,402255,target,row['serial'],1000),settled[1])
        self.assertIsNone(buff(c))
        self.now=113.413
        self.assertIn(build_buff_remove(target,402255,row['serial']),collect()[1])

        for flow,(spell,hold) in enumerate(((20201787,2.3),(20201788,2.7),(20201789,2.7)),83):
            with self.subTest(spell=spell):
                points[1]=(10051,20000)
                collect()
                self.assertIn(0x17d,map(fixture.op,cast(spell,flow+10,target)))
                points[1]=(10040,20000)
                collect()
                self.assertEqual(cast(spell,flow,target),[])
                self.assertEqual(actions(collect()[0],spell,0x21),[(target,)])
                self.assertEqual(a.c.world_mobs.cooldowns[spell],self.now+1)
                self.now+=hold-.001
                collect()
                self.assertIsNone(buff(b))
                self.now+=.002
                collect()
                row=buff(b)
                self.assertIsNotNone(row)
                self.assertEqual((row['source'],row['literal_book_source']),(target,spell))
                self.now+=1.001
                collect()
                self.assertIsNone(buff(b))

        self.assertEqual(cast(20201787,86,target),[])
        self.assertEqual(actions(collect()[0],20201787,0x21),[(target,)])
        points[1]=(10060,20000)
        self.now+=2.301
        collect()
        self.assertIsNone(buff(b))
        self.assertIsNone(buff(c))

        points[1]=(10040,20000)
        collect()
        self.assertEqual(cast(20201787,87,target),[])
        self.assertEqual(actions(collect()[0],20201787,0x21),[(target,)])
        target_entry=b.c.fashion_youyu.entry
        target_entry.state['windows'][f'{target}:category:115']=self.now+3
        self.now+=2.301
        collect()
        self.assertIsNone(buff(b))

        # The 70-unit opening and 50-unit postponed cast are separate selectors.
        self.now+=3
        target_entry.add_buff(target_entry.state,target,401817,1000,[])
        points[2]=(10060,20000)
        collect()
        self.assertEqual(cast(hammer.ROOT,88,target),[])
        collect()
        self.now+=.101
        cancelled=collect()
        self.assertFalse(actions(cancelled[0],20201787,0x21))
        self.assertFalse(actions(cancelled[0],hammer.MISS,0x101))
        self.assertIsNone(buff(b))
        self.assertIsNone(buff(c))
        self.assertIsNone(a.c.fashion_youyu.delayed_child)

    def test_buxiu_delays_spread_and_gives_recipients_their_own_temporary_skills(self):
        import copy
        import fashion_buxiu as buxiu
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_career_speed_owner import decode as decode_speed
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use

        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=players=tuple(self.fresh() for _ in range(4))
        for player,role,gender in zip(players,(a.c.roles.roles[0],*roles),(0,1,0,2)):
            live=next(r for r in player.c.roles.roles if r['actor_id']==role['actor_id'])
            live['model']=f'{gender:08x}'+live['model'][8:]
            self.ready(player,role)
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
            self.assertEqual(player.c.profile['_role_gender'],gender)
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020141,88,1,0,flags=1)]
        mall.store._commit(draft);mall._restore()
        self.pump(a,a.c.handle_request(0x3e80,use(actor=a.c.role['actor_id'])))
        points=[10000,10550,10400,10551]

        def entry(player):return player.c.fashion_youyu.entry

        def collect(*,battle=False):
            batches=[[] for _ in players]
            for _ in range(8):
                for player,batch,x in zip(players,batches,points):
                    self.sample(player,x=x,battle=battle and player is a)
                    batch.extend(self.pump(player))
            return batches

        def cast(player,spell,flow):
            body=struct.pack('>IIHBffQB',flow,spell,flow,3,0.,0.,d.c.role['actor_id'],0)
            return player.c.handle_request(0x172,self.owned(player,0x172,body))

        def forms(player):
            owner=entry(player)
            return {r['id']:r for r in (owner.state or {}).get('buffs',{}).get(str(owner.actor),{}).values()
                    if r['id'] in buxiu.BUFFS}

        def speeds(player):
            return self.peers._view(player.c.fashion_youyu.tx.lease).speed_info[:2]

        def spread_targets(batch):
            return [tuple(v['targets']) for p in batch if fixture.op(p)==0x15f
                    and int.from_bytes(p[12:16],'big')==buxiu.SPREAD
                    if (v:=accepted_identity(p))['routine']==0x101]

        collect(battle=True)
        self.assertIn(0x17d,map(fixture.op,cast(a,buxiu.ROOT,81)))
        self.assertIn(0x17d,map(fixture.op,cast(b,buxiu.SPREAD,81)))
        self.assertFalse(entry(b).handles(buxiu.RELEASE))
        protected=entry(c)
        protected.scope=c.c.fashion_youyu.tx.context()['scope'];protected.state=protected.fresh_state(protected.scope)
        protected.add_buff(protected.state,protected.actor,401676,120000,[])
        collect()
        baseline={entry(player).actor:speeds(player) for player in players}
        self.assertEqual(cast(a,buxiu.ROOT,82),[])
        immediate=collect()
        self.assertEqual(set(forms(a)),{401744,401747})
        self.assertEqual(speeds(a),tuple(max(0,v-422) for v in baseline[entry(a).actor]))
        appearance=forms(a)[401747]
        self.assertIn(build_buff_add(entry(a).actor,401747,entry(a).actor,appearance['serial'],30000),immediate[2])
        self.assertTrue(all(not forms(p) for p in players[1:]))
        self.assertEqual(a.c.world_mobs.cooldowns[buxiu.ROOT],145.)

        self.now=100.099;collect()
        self.assertFalse(forms(b))
        self.now=100.101
        delayed=collect()
        target=entry(b)
        self.assertEqual(spread_targets(delayed[0]),[(target.actor,)])
        self.assertEqual(set(forms(b)),{401745,401747})
        form=forms(b)[401745]
        self.assertEqual((form['source'],form['literal_book_source'],form['literal_book_anchor']),
                         (entry(a).actor,buxiu.SPREAD,buxiu.ROOT))
        self.assertEqual(form['until'],self.now+30)
        self.assertIn(build_buff_add(target.actor,401745,entry(a).actor,form['serial'],30000,statuses=((54,1),)),delayed[1])
        granted=[build_skill_change(sid,forget=False,source_type=1) for sid in (buxiu.RELEASE,buxiu.SPREAD)]
        self.assertTrue(all(packet in delayed[1] and packet not in delayed[0] for packet in granted))
        self.assertEqual(speeds(b),tuple(max(0,v-427) for v in baseline[target.actor]))
        self.assertTrue(all(not forms(p) for p in (c,d)))
        self.assertNotIn(buxiu.ROOT,b.c.profile.get('_literal_book_skills',()))
        self.assertTrue(target.handles(buxiu.RELEASE))

        points[3]=11100;collect()
        self.assertEqual(cast(b,buxiu.SPREAD,82),[])
        repeated=collect()
        last=entry(d)
        self.assertEqual(spread_targets(repeated[1]),[(last.actor,)])
        self.assertEqual(set(forms(d)),{401746,401747})
        self.assertEqual(forms(d)[401746]['source'],target.actor)
        self.assertEqual(speeds(d),tuple(max(0,v-442) for v in baseline[last.actor]))
        self.assertEqual(b.c.world_mobs.cooldowns[buxiu.SPREAD],self.now+5)
        self.assertIn(0x17d,map(fixture.op,cast(b,buxiu.SPREAD,83)))

        release=self.pump(b,cast(b,buxiu.RELEASE,84))
        self.assertFalse(forms(b));self.assertFalse(target.handles(buxiu.RELEASE))
        self.assertIn(build_buff_remove(target.actor,401745,form['serial']),release)
        self.assertTrue(all(build_skill_change(sid,forget=True,source_type=1) in release
                            for sid in (buxiu.RELEASE,buxiu.SPREAD)))
        own_speed=[decode_speed(p) for p in release if fixture.op(p)==0xda3 and len(p)==32 and p[22]==11]
        self.assertIn(baseline[target.actor],[(row['walk'],row['back']) for row in own_speed if row['actor']==target.actor])
        watched=collect()
        self.assertIn(build_buff_remove(target.actor,401745,form['serial']),watched[0])
        self.assertEqual(speeds(b),baseline[target.actor])
        self.assertEqual(set(forms(d)),{401746,401747})
        self.now=130.102;collect()
        self.assertFalse(forms(a));self.assertFalse(forms(d))
        self.assertFalse(last.handles(buxiu.SPREAD));self.assertEqual(speeds(d),baseline[last.actor])

    def test_kaitian_uses_body_facing_sector_and_only_marks_players_inside(self):
        import copy
        import math
        from unittest.mock import patch
        from native_buff_protocol import build_buff_add
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use

        spell,buff=20201304,401436
        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=players=tuple(self.fresh() for _ in range(4))
        self.ready(a)
        for player,role in zip(players[1:],roles):
            self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall
        draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020081,88,1,0,flags=1)]
        mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertIn(spell,a.c.profile['_literal_book_skills'])
        points=[(10000,20000,3000),(10000,20550,3000),(10300,20000,3000),(10000,19990,3000)]

        def collect():
            batches=[[] for _ in players]
            for _ in range(7):
                for player,batch,(x,y,z) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,z=z)
                    batch.extend(self.pump(player))
            return batches

        def cast(flow):
            selected=d.c.role['actor_id']
            return self.owned(a,0x172,struct.pack('>IIHBffQB',flow,spell,flow,3,-math.pi/2,0.,selected,0))

        def visuals(batch):
            return [accepted_identity(packet) for packet in batch if fixture.op(packet)==0x15f
                    and int.from_bytes(packet[12:16],'big')==spell]

        collect()
        request=cast(74)
        self.assertEqual(a.c.handle_request(0x172,request),[])
        batches=collect()
        hits=tuple(sorted(p.c.role['actor_id'] for p in (b,c)))
        self.assertEqual(a.c.world_mobs.cooldowns[spell],115.)
        for player,batch in zip(players,batches):
            entry=player.c.fashion_youyu.entry
            row=(entry.state or {}).get('buffs',{}).get(str(entry.actor),{}).get(str(buff))
            if player in (b,c):
                self.assertEqual((row['source'],row['until']),(actor,110.))
                packet=build_buff_add(entry.actor,buff,actor,row['serial'],10000)
                self.assertEqual(batch.count(packet),1)
            else:
                self.assertIsNone(row)
        for batch in batches[:3]:
            action,=[v for v in visuals(batch) if v['routine']==0x101]
            self.assertEqual(tuple(action['targets']),hits)
        self.assertFalse(visuals(batches[3]))
        self.assertEqual(a.c.handle_request(0x172,request),[])

        self.now=115.
        collect()
        self.assertEqual(a.c.handle_request(0x172,cast(75)),[])
        transaction=a.c.fashion_youyu.tx
        context=transaction.context
        with patch.object(transaction,'context',side_effect=lambda:dict(context(),original_native_facing_radians=-math.pi/2)):
            batches=collect()
        self.assertIn(0x17d,map(fixture.op,batches[0]))
        self.assertEqual(a.c.world_mobs.cooldowns[spell],115.)
        self.assertTrue(all(not visuals(batch) for batch in batches))
        self.assertFalse(self.casts.transactions.reserved)

        points[1:]=[(10000,20551,3000),(10000,20100,3600),(10000,19990,3000)]
        collect()
        self.assertEqual(a.c.handle_request(0x172,cast(76)),[])
        batches=collect()
        action,=[v for v in visuals(batches[0]) if v['routine']==0x101]
        self.assertFalse(action['targets'])
        self.assertEqual(a.c.world_mobs.cooldowns[spell],130.)
        for player in (b,c,d):
            entry=player.c.fashion_youyu.entry
            self.assertNotIn(str(buff),entry.fresh_state(entry.scope)['buffs'].get(str(entry.actor),{}))

    def test_hufang_resolves_multiple_current_players_and_grants_huanye(self):
        import copy
        from fashion_hufang import ROOT,SOW,THANKS,FLOWERS
        from native_buff_protocol import build_buff_add
        from native_items import NormalItem
        from test_skill_books import use
        roles=[self.f.create(career) for career in (1,0,5)]
        a,b,c,d=(self.fresh() for _ in range(4))
        self.ready(a);players=(a,b,c,d)
        for player,role in zip(players[1:],roles):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall;draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(20162015,88,1,0,flags=1)];mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertIn(ROOT,a.c.profile['skills'])
        points=[(20000,3000),(20600,3300),(19800,3000),(20600,3302)]

        def collect():
            batches=[[] for _ in players]
            for _ in range(7):
                for player,packets,(y,z) in zip(players,batches,points):
                    self.sample(player,y=y,z=z);packets.extend(self.pump(player))
            return batches

        def phases(packets):
            return [struct.unpack_from('>QBHH',p,24)[-1] for p in packets
                    if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==ROOT]

        collect()
        request=self.owned(a,0x172,struct.pack('>IIHBffQB',1,ROOT,71,3,0.,0.,0,0))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertEqual([phases(p) for p in collect()],[[1,0x21],[],[],[]])
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],130.)
        self.assertAlmostEqual(a.c.next_skill_poll_delay(),4.4)
        self.now=104.399;points[2]=(21199,3000)
        self.assertEqual([phases(p) for p in collect()],[[],[],[],[]])
        for player in players:self.assertFalse(player.c.active[0].entry_skills.handles(SOW))
        self.now=104.4
        result=collect();self.assertEqual([phases(p) for p in result],[[0x101],[0x101],[0x101],[]])
        for player,batch in zip(players[:3],result):
            entry=player.c.fashion_youyu.entry;rid=player.c.role['actor_id']
            thanks=entry.state['buffs'][str(rid)][str(THANKS)]
            self.assertAlmostEqual(thanks['until'],124.4)
            self.assertEqual(thanks['source'],actor)
            self.assertEqual(batch.count(build_buff_add(rid,THANKS,actor,thanks['serial'],20000)),1)
            self.assertTrue(entry.handles(SOW))
        self.assertFalse(d.c.fashion_youyu.entry.handles(SOW))
        self.assertNotIn(ROOT,b.c.profile.get('_literal_book_skills',()))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertEqual([phases(p) for p in collect()],[[],[],[],[]])
        for player in (a,b,c):
            sow=self.owned(player,0x172,struct.pack('>IIHBffQB',2,SOW,72,3,0.,0.,0,0))
            self.pump(player,player.c.handle_request(0x172,sow));self.pump(player)
            entry=player.c.fashion_youyu.entry;own=entry.state['buffs'][str(entry.actor)]
            self.assertIn(str(FLOWERS),own,entry.last_result)
            self.assertNotIn(str(THANKS),own)

        self.now=130.;collect()
        request=self.owned(a,0x172,struct.pack('>IIHBffQB',3,ROOT,73,3,0.,0.,0,0))
        self.assertEqual(a.c.handle_request(0x172,request),[])
        self.assertEqual(phases(collect()[0]),[1,0x21])
        self.now=134.399;collect()
        retired=b.c.fashion_youyu;token=retired.tx.lease.token
        self.now=134.4;self.sample(a);self.pump(a)
        self.assertIn(token,self.casts.transactions.reserved)
        from native_travel_catalog import route
        b.c.transfer_scene(route(39)['location'],prepare=False)
        self.assertTrue(retired.closed)
        finished=[[],[]]
        for _ in range(8):
            for player,packets,(y,z) in zip((a,c),finished,(points[0],points[2])):
                self.sample(player,y=y,z=z);packets.extend(self.pump(player))
        self.assertEqual([phases(p) for p in finished],[[0x101],[0x101]])
        self.assertFalse(self.casts.frames)
        self.assertFalse(self.casts.transactions.reserved)

    def test_lieai_uses_delayed_hit_vector_and_empty_branch(self):
        import copy
        from fashion_lieai import ROOT,HIT,MISS
        from native_buff_protocol import build_buff_add
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use
        roles=[self.f.create(career) for career in (1,0,5)]
        players=tuple(self.fresh() for _ in range(4));a,b,c,d=players
        self.ready(a)
        for player,role in zip(players[1:],roles):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall;draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(2020280,88,1,0,flags=1)];mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id'];self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertLessEqual({ROOT,HIT,MISS},set(a.c.profile['_literal_book_skills']))
        points=[(10000,20000),(10400,20075),(10600,20076),(10800,20020)]

        def collect(*,battle=False):
            batches=[[] for _ in players]
            for _ in range(6):
                for player,packets,(x,y) in zip(players,batches,points):
                    self.sample(player,x=x,y=y,battle=battle and player is a);packets.extend(self.pump(player))
            return batches

        def request(flow,sid=ROOT):
            return self.owned(a,0x172,struct.pack('>IIHBffQB',flow,sid,flow,3,0.,0.,0,0))

        def phases(batch):
            chosen=[accepted_identity(p) for p in batch if int.from_bytes(p[4:8],'big')==0x15f
                    and int.from_bytes(p[12:16],'big') in (ROOT,HIT,MISS)]
            return [(p['skill_id'],p['routine'],p['targets']) for p in chosen]

        collect(battle=True)
        refused=self.pump(a,a.c.handle_request(0x172,request(68)))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in refused))
        self.assertNotIn(ROOT,a.c.world_mobs.cooldowns)
        collect()
        for sid in (HIT,MISS):
            refused=self.pump(a,a.c.handle_request(0x172,request(69,sid)))
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in refused))
        protected=d.c.fashion_youyu.entry;protected.scope=d.c.fashion_youyu.tx.context()['scope']
        protected.state=protected.fresh_state(protected.scope)
        protected.add_buff(protected.state,protected.actor,401440,20000,[])
        collect()
        packet=request(71)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        self.assertEqual([phases(batch) for batch in collect()],[[(ROOT,1,()),(ROOT,0x21,())],[],[],[]])
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],110.)
        self.now=101.499;points[2]=(10600,20020)
        self.assertEqual([phases(batch) for batch in collect()],[[],[],[],[]])
        self.now=101.5
        result=collect();targets=tuple(sorted(p.c.role['actor_id'] for p in (b,c)))
        self.assertEqual([phases(batch) for batch in result],[[(ROOT,0x101,()),(HIT,0x101,targets)]]*3+[[]])
        for player,batch in zip((b,c),result[1:3]):
            entry=player.c.fashion_youyu.entry
            buff=entry.state['buffs'][str(entry.actor)]['401805']
            self.assertEqual(buff['until'],116.5)
            self.assertEqual(buff['literal_book_source'],HIT)
            self.assertIn(build_buff_add(entry.actor,401805,actor,buff['serial'],15000),batch)
        for batch in (result[0],result[3]):
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==401805 for p in batch))
        self.assertNotIn('401805',protected.state['buffs'].get(str(protected.actor),{}))
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],110.)

        self.now=117.;points[1:]=[(9900,20000),(10400,20076),(10800,20020)]
        collect()
        self.assertEqual(a.c.handle_request(0x172,request(72)),[])
        self.assertEqual(phases(collect()[0]),[(ROOT,1,()),(ROOT,0x21,())])
        self.now=118.499;collect()
        self.now=118.5
        self.assertEqual([phases(batch)for batch in collect()],[[(ROOT,0x101,()),(MISS,0x101,())],[],[],[]])
        self.assertFalse(self.casts.frames)

        self.now=129.;collect()
        self.assertEqual(a.c.handle_request(0x172,request(73)),[])
        self.assertEqual(phases(collect()[0]),[(ROOT,1,()),(ROOT,0x21,())])
        self.now=130.499;collect(battle=True)
        self.now=130.5
        self.assertEqual([phases(batch)for batch in collect(battle=True)],[[],[],[],[]])
        self.assertIsNone(a.c.fashion_youyu.delayed_child)
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],139.)

    def test_biaoyixia_shows_opening_and_rechecks_moved_source_and_target_battle(self):
        import copy
        from fashion_lieai import BIAOYIXIA as ROOT,BIAO_HIT as HIT
        from native_items import NormalItem
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_skill_books import use
        others=[self.f.create(career) for career in (1,0,5)]
        players=tuple(self.fresh()for _ in range(4));a,b,c,d=players
        first=a.c.roles.roles[0]
        first['model']='00000001'+first['model'][8:]
        self.ready(a,first)
        for player,role in zip(players[1:],others):self.ready(player,role)
        for player in players:
            player.c.active[0].entry_skills.clock=lambda:self.now
            player.c.world_mobs.clock=lambda:self.now
        mall=a.c.world_mobs.mall;draft=copy.deepcopy(mall.store.state)
        draft.items=[NormalItem(20162604,88,1,0,flags=1)];mall.store._commit(draft);mall._restore()
        actor=a.c.role['actor_id'];rid_b=b.c.role['actor_id'];rid_c=c.c.role['actor_id']
        self.pump(a,a.c.handle_request(0x3e80,use(actor=actor)))
        self.assertIn(ROOT,a.c.profile['skills'])
        self.assertNotIn(HIT,a.c.profile['_literal_book_skills'])
        positions=[10000,10400,11050,10600];battle=[False,False,False,True]

        def collect():
            result=[[]for _ in players]
            for _ in range(7):
                for player,packets,x,in_battle in zip(players,result,positions,battle):
                    self.sample(player,x=x,battle=in_battle);packets.extend(self.pump(player))
            return result

        def request(flow,skill=ROOT):
            return self.owned(a,0x172,struct.pack('>IIHBffQB',flow,skill,flow,3,0.,0.,0,0))

        def phases(packets):
            selected=[accepted_identity(p)for p in packets if int.from_bytes(p[4:8],'big')==0x15f
                      and int.from_bytes(p[12:16],'big') in (ROOT,HIT)]
            return [(p['skill_id'],p['routine'],p['targets'])for p in selected]

        collect()
        refused=self.pump(a,a.c.handle_request(0x172,request(70,HIT)))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in refused))
        packet=request(71)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        opening=[(ROOT,1,()),(ROOT,0x21,(rid_b,))]
        self.assertEqual([phases(p)for p in collect()],[opening,opening,[],[]])
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],108.)
        self.assertEqual(a.c.fashion_youyu.tx.context()['position'][0],10000)
        self.now=101.499;positions[0]=10200;battle[1]=True
        self.assertEqual([phases(p)for p in collect()],[[],[],[],[]])
        self.now=101.5
        hit=[(ROOT,0x101,()),(HIT,0x101,(rid_c,))]
        self.assertEqual([phases(p)for p in collect()],[hit,[],hit,[]])
        self.assertEqual(a.c.fashion_youyu.tx.context()['position'][0],10200)
        self.assertEqual(a.c.handle_request(0x172,packet),[])
        self.assertEqual(a.c.world_mobs.cooldowns[ROOT],108.)
        self.now=109.;positions[0]=11200;collect()
        self.assertEqual(a.c.handle_request(0x172,request(72)),[])
        self.assertEqual([phases(p)for p in collect()],[[(ROOT,1,()),(ROOT,0x21,())],[],[],[]])
        self.now=110.499;collect()
        self.now=110.5
        self.assertEqual([phases(p)for p in collect()],[[(ROOT,0x101,())],[],[],[]])
        self.assertFalse(self.casts.frames)

    def test_direct_role_reselection_retires_published_owner_before_new_scene_load(self):
        s=self.fresh();self.ready(s);self.sample(s);self.pump(s)
        old=s.c.fashion_youyu;token=old.tx.lease.token;scene=s.c.npcs.scene
        self.f.select(s.c,s.c.roles.roles[0])
        self.assertTrue(old.closed);self.assertIsNone(s.c.fashion_youyu);self.assertNotIn(token,self.peers.views)
        self.assertFalse(s.c.scene_ready);self.assertIs(s.c.connection,s.server)
        raw=self.owned(s,0xd47,struct.pack('>III',s.c.travel.location['map_id'],0,0))
        s.c.handle_request(0xd47,raw);self.sample(s);self.pump(s)
        self.assertIsNot(s.c.fashion_youyu,old);self.assertNotEqual(s.c.npcs.scene,scene)
        self.assertIn(s.c.fashion_youyu.tx.lease.token,self.peers.views)

    def test_reselection_clears_actual_entry_buff_pending_and_issued_before_new_publication(self):
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe
        s=self.fresh();self.ready(s);self.sample(s);self.pump(s)
        owner=s.c.fashion_youyu;e=owner.entry;scope=owner.tx.context()['scope']
        e.state=e.fresh_state(scope);e.scope=scope
        e.add_buff(e.state,e.actor,401273,0,[],lifetime='cosmetic-scene',literal_book=True)
        buff=e.state['buffs'][str(e.actor)]['401273']
        remove=build_buff_remove(e.actor,401273,buff['serial'])
        ack=build_cast_visual_probe(20201198,e.actor,77,routine=1,caster_direction=0.)
        e.pending=dict(plan=dict(spell=20201198,scope=scope,generation=e.generation),
            index=0,mode='open',next_at=self.now+1,binding={'charged':True},valid=True)
        issued=dict(valid=True,generation=e.generation,kind='root');e.issued[ack]=issued
        cancellation=e.cancellation_serial
        packets=self.f.select(s.c,s.c.roles.roles[0])
        self.assertIn(remove,packets);self.assertIs(s.c.active[0].entry_skills,e)
        self.assertIsNone(e.pending);self.assertFalse(issued['valid']);self.assertIsNone(e.scope);self.assertIsNone(e.state)
        self.assertGreater(e.cancellation_serial,cancellation);self.assertTrue(owner.closed)
        raw=self.owned(s,0xd47,struct.pack('>III',s.c.travel.location['map_id'],0,0))
        s.c.handle_request(0xd47,raw);self.sample(s);self.pump(s)
        view=self.peers._view(s.c.fashion_youyu.tx.lease)
        self.assertNotIn(401273,{buff.id for buff in view.buffs})


class YouyuPrivateAutoSessionTests(unittest.TestCase):
    def test_confirmed_white_egret_room_uses_actual_private_owner_and_native_facing(self):
        import test_fashion_private_scene as private_fixture
        from fashion_white_egret_resources import MAP
        case=private_fixture.PrivateFashionTests();self.addCleanup(case.doCleanups)
        case.start();case.enter();c=case.c
        self.assertFalse(c.dungeon.active());self.assertTrue(c.scene_ready)
        self.assertFalse(case.e.handles(20201198))
        server,client=socket.socketpair();self.addCleanup(client.close);self.addCleanup(server.close)
        self.addCleanup(c.close)
        c.connection=server;registry=Registry(clock=lambda:case.now)
        c.team=RaidTeam(registry,c,lambda *a,**k:None)
        casts=Casts(Peers(registry));owner=casts.bind_session(c)
        self.assertIsNotNone(owner);self.assertIs(owner.host,c.dungeon);self.assertIs(owner.tx.lease,c.team.lease)
        case.sample()
        payload=case.terrain.player_sample(c.npcs.scene,case.owner,MAP)
        case.sequence+=1;payload['placement_sequence']=case.sequence
        payload['native_facing']=dict(policy=POLICY,known=True,getter=0x1a91640,component_getter=0x182d6f0,
            direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.])
        self.assertTrue(case.terrain.receive(payload));self.assertTrue(owner.publish_current(),owner.peer_publication_error)
        context=owner.tx.context();room=case.store.state.travel['instance']
        self.assertTrue(context['private']);self.assertEqual(context['scope'],(case.owner,MAP,c.npcs.scene,room['id']))
        self.assertTrue(owner._host_identity(context['scope']))
        self.assertEqual(casts.transactions.peers._view(owner.tx.lease).scope,context['scope'])
        self.assertFalse(case.e.handles(20201199));self.assertFalse(case.e.handles(20201200))
        from native_entry_runtime import _snapshot
        from unittest.mock import patch
        before=case.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'entry_not_learned'):
            _snapshot(c.dungeon,dict(spell=20201198,flow=0,target=0,observe_only=False))
        mismatches=[(room,dict(session='other-session')),
            (c.__dict__,dict(instance_id=room['id']+1)),
            (c.travel.__dict__,dict(scene='old-scene')),
            (case.store.state.travel,dict(pending=dict(token='another-transfer')))]
        for obj,change in mismatches:
            with self.subTest(change=change),patch.dict(obj,change):
                with self.assertRaisesRegex(ValueError,'fashion_private_room_unconfirmed'):owner.tx.context()
        case.sequence+=1;payload['placement_sequence']=case.sequence
        payload['native_status']['battle']=dict(known=False,value=None,actor_state=None,reason='fixture unknown',bytes=298)
        self.assertTrue(case.terrain.receive(payload))
        with self.assertRaisesRegex(ValueError,'fashion_private_native_battle_unavailable'):owner.tx.context()
        self.assertFalse(owner.publish_current());self.assertNotIn(owner.tx.lease.token,casts.transactions.peers.views)
        for spell in(20201198,20201199,20201200):self.assertFalse(case.e.handles(spell))
        self.assertEqual(case.store.path.read_bytes(),before)


if __name__=='__main__':unittest.main()
