"""Original achievement requests against wardrobe ownership and printed protocol replies."""

from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

import native_inventory_store
from native_role_store import save_roles
from test_career_session_integration import CareerSessionTests as SessionFixture, op
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from skill_protocol import decode_learn_all
from literal_skill_books import project, unlocked
from fashion_protocol import build_collect_result
import wardrobe_title as titles


def batch_rows(packet):
    count, = struct.unpack_from('>i',packet,12)
    return list(struct.iter_unpack('>IiI',packet[16:16+12*count]))


class WardrobeAchievementTests(unittest.TestCase):
    def setUp(self):
        self.fixture = SessionFixture()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.role = dict(self.fixture.session.roles.roles[0], career=5, level=150)
        save_roles(self.fixture.root/'offline_roles.json', [self.role])
        self.session = self.login()
        self.actor = self.role['actor_id']
        self.store = self.session.active[2].store
        self.flow = 100

    def login(self, *, terrain=None):
        if terrain is None:
            session = self.fixture.fresh()
        else:
            from test_career_session_integration import CANDIDATE
            from career_session import create_career_handlers
            session = create_career_handlers(CANDIDATE,lambda *a,**kw:None,terrain=terrain)[0]
        self.fixture.login(session)
        self.fixture.select(session,self.role)
        return session

    def send(self, mid, body, *, session=None, actor=None):
        self.flow += 1
        return (session or self.session).handle_request(mid,request(actor or self.actor,mid,self.flow,body))

    def claim(self, aid, *, session=None):
        return self.send(0x1d6d,struct.pack('>I',aid),session=session)

    def batch(self, *achievements):
        return self.send(0x1d77,struct.pack(f'>i{len(achievements)}I',len(achievements),*achievements))

    def loaded(self, session):
        return self.send(0xd47,struct.pack('>III',session.travel.location['map_id'],0,0),session=session)

    def collect(self, template):
        item = next(i for i in self.store.state.items if i.template_id==template)
        return self.send(0x48a,struct.pack('>BBHi',1,2,item.position,77))

    def charm(self, packets):
        return [struct.unpack_from('>QQ',p,12) for p in packets if op(p)==0x11f6]

    def use(self, template):
        item = next(i for i in self.store.state.items if i.template_id == template)
        packets = self.send(0x3e80, struct.pack('>BBHBIHHHi',3,2,item.position,0,0,1,0,0,77))
        self.assertEqual(struct.unpack_from('>i',next(p for p in packets if op(p)==0x3e81),13)[0],0)
        return packets

    def test_summer_mount_title_purchase_collect_select_and_reload(self):
        state=deepcopy(self.store.state)
        state.wallets.update(points=60000,bound_points=15000)
        self.store._commit(state)
        self.session.active[2]._restore()
        self.assertNotIn(titles.INITIAL,[op(p) for p in self.loaded(self.session)])
        self.assertEqual(self.send(titles.SELECT,titles.selection(0)),[])
        paid=checkout([(11480,4,51200,0),(11481,1,12800,1)],tick=95,actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b,paid),0x3a6c),0)
        self.assertEqual((self.store.state.wallets['points'],self.store.state.wallets['bound_points']),(8800,2200))
        now=self.store.mono_clock()
        self.enterContext(patch.object(self.store,'mono_clock',lambda:now))
        self.enterContext(patch.object(self.session.gifts,'clock',lambda:now))
        self.enterContext(patch.object(self.session.gifts,'randbelow',return_value=0))
        for template in range(4017499,4017504):
            now+=1
            self.use(2491564)
            if template==4017503:
                final_slot=next(i.position for i in self.store.state.items if i.template_id==template)
                saved=self.store.path.read_bytes()
                with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
                    self.assertEqual(self.collect(template),[build_collect_result(0,77,error=-120008)])
                self.assertEqual(self.store.path.read_bytes(),saved)
                self.assertFalse(titles.owns_title(self.store.state.fashion_owned))
            collected=self.collect(template)
            self.assertEqual(result(collected,0x48b),0)
            self.assertEqual([p[12:] for p in collected if op(p)==titles.ACQUIRED],
                             [struct.pack('>HI',997,0)] if template==4017503 else [])

        replay=request(self.actor,0x48a,self.flow,struct.pack('>BBHi',1,2,final_slot,77))
        saved=self.store.path.read_bytes()
        messages=[op(p) for p in self.session.handle_request(0x48a,replay)]
        self.assertIn(titles.INITIAL,messages)
        self.assertNotIn(titles.ACQUIRED,messages)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.send(titles.SELECT,titles.selection(4),actor=self.actor+1),[])
        self.assertEqual(self.send(titles.SELECT,struct.pack('>8H',1,*([0]*7))),[])
        self.assertEqual(self.send(titles.SELECT,struct.pack('>8H',997,997,*([0]*6))),[])
        saved=self.store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            self.assertEqual(self.send(titles.SELECT,titles.selection(4)),[])
        self.assertEqual(self.store.path.read_bytes(),saved)
        selected,=self.send(titles.SELECT,titles.selection(4))
        self.assertEqual((op(selected),selected[12:]),(titles.SELECTED,b'\0'+titles.selection(4)))
        self.assertEqual(self.store.state.wardrobe_title_slot,4)
        saved=self.store.path.read_bytes()
        self.assertEqual(self.send(titles.SELECT,titles.selection(4)),[selected])
        self.assertEqual(self.store.path.read_bytes(),saved)
        cold=self.login()
        initial=next(p for p in self.loaded(cold) if op(p)==titles.INITIAL)
        self.assertEqual(initial[12:28],titles.selection(4))
        self.assertEqual(initial[33+997//8],1<<(997%8))
        self.assertEqual(cold.active[2].store.state.wardrobe_title_slot,4)
        clear,=self.send(titles.SELECT,titles.selection(None),session=cold)
        self.assertEqual(clear[12:],bytes(17))
        self.assertIsNone(self.login().active[2].store.state.wardrobe_title_slot)

    def test_summer_title_old_complete_wardrobe_and_native_codecs(self):
        from pathlib import Path
        import sys
        root=Path(__file__).resolve().parent
        source=json.loads((root/'mall/zhufeng_title_source_20261118.json').read_bytes())
        row=source['source_title_table']['row']
        self.assertEqual((row['nTitle_id'],row['nExpireTime'],row['nWear_buff_id'],row['nSpell_id']),(997,0,0,0))
        self.assertEqual(row['szSourceDesc'],'集齐夏日坐骑盲盒中所有坐骑获取')
        with patch.object(sys,'path',[str(root/'mall'),*sys.path]):
            from emulate_empty_actor import CPU, OUTPUT

        state=deepcopy(self.store.state)
        state.fashion_owned.update(dict.fromkeys(titles.MOUNTS,0))
        state.fashion_owned[6420]=int(self.store.wall_clock())+300
        self.assertFalse(titles.initial(state))
        state.fashion_owned[6420]=0
        self.store._commit(state)
        old=json.loads(self.store.path.read_bytes())
        old['version']=62
        old.pop('achievements',None)
        self.assertNotIn('wardrobe_title_slot',old)
        self.store.path.write_text(json.dumps(old),encoding='utf-8')
        cold=self.login()
        initial=next(p for p in self.loaded(cold) if op(p)==titles.INITIAL)
        selected,=self.send(titles.SELECT,titles.selection(7),session=cold)
        vectors=((initial[12:],0x3939df0),(titles.acquired()[12:],0x3ac1910),
                 (titles.selection(7),0x3ac13c0),(selected[12:],0x3ac1840))
        for data,decoder in vectors:
            with self.subTest(decoder=hex(decoder)):
                cpu=CPU(data)
                self.assertEqual(cpu.run(decoder),(0,len(data)))
                self.assertNotEqual(CPU(data[:-1]).run(decoder)[0],0)
        cpu=CPU(initial[12:])
        cpu.run(0x3939df0)
        self.assertEqual(cpu.read(OUTPUT+0x29+997//8,1),1<<(997%8))
        self.assertEqual(cpu.read(OUTPUT+0xb5+997*4,4),0)
        self.assertEqual(cpu.read(OUTPUT+0x1235,4),0)

    def test_tangyun_checkout_wrappers_charm_and_hidden_reward(self):
        import fashion_small_ensemble as ensemble
        from npc_terrain import TerrainBridge
        from test_fashion_panda_summons import request as place, selected_cast

        state = deepcopy(self.store.state)
        state.wallets.update(points=50000,bound_points=20000)
        self.store._commit(state)
        self.session.active[2]._restore()
        self.loaded(self.session)
        paid=checkout([(9619,4,39200,0),(9620,1,12800,1)],tick=89,actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b,paid),0x3a6c),0)
        self.assertEqual({k:self.store.state.wallets[k]for k in ('points','bound_points')},
                         {'points':10800,'bound_points':7200})
        self.assertLess(struct.unpack_from('>i',self.claim(26400)[0],16)[0],0)

        tickets=[]
        def draw(total):
            tickets.append(total)
            return 0
        rewards=((2490986,8103781,2020047,20201104),(2490987,8103779,2020043,20201044),
                 (2490988,8103782,2020045,20201074),(2490989,8103783,2020046,20201089),
                 (2490990,8103780,2020044,20201059))
        now=self.store.mono_clock()
        self.enterContext(patch.object(self.store,'mono_clock',lambda:now))
        self.enterContext(patch.object(self.session.gifts,'clock',lambda:now))
        with patch.object(self.session.gifts,'randbelow',side_effect=draw):
            for aid,(wrapper,ornament,book,spell) in enumerate(rewards,26391):
                now+=1
                self.use(2490985)
                self.use(wrapper)
                packets=self.use(book)
                _,skills=decode_learn_all(next(p for p in packets if op(p)==0x187))
                self.assertIn(spell,{s.skill_id for s in skills})
                collected=self.collect(ornament)
                self.assertEqual(result(collected,0x48b),0)
                requirement=next(p for p in collected if op(p)==0x1d79)
                expected=(1,aid-26391+26552) if aid<26395 else (5,26552,26553,26554,26555,26556)
                self.assertEqual(struct.unpack_from(f'>i{len(expected)-1}I',requirement,12),expected)
                self.assertEqual(self.charm(self.claim(aid))[-1][0],30 if aid==26395 else 15)
        self.assertEqual(tickets,[200,153,106,59,12])

        saved=self.store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            self.assertLess(struct.unpack_from('>i',self.claim(26400)[0],16)[0],0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertNotIn(26400,self.store.state.wardrobe_achievements)
        self.assertFalse(any(i.template_id==2020042 for i in self.store.state.items))
        records=batch_rows(self.batch(26400,26400)[0])
        self.assertEqual([r[1] for r in records],[0,0])
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==2020042),1)
        self.use(2020042)
        self.assertIn(20201119,unlocked(self.store.state.skill_books))
        sent=[]
        terrain=TerrainBridge(clock=lambda:now)
        terrain.bind(sent.append)
        cold=self.login(terrain=terrain)
        self.assertEqual(self.charm(self.loaded(cold)),[(0,90)])
        self.assertIn(20201119,unlocked(cold.active[2].store.state.skill_books))
        saved=self.store.path.read_bytes()
        self.assertEqual(struct.unpack_from('>i',self.claim(26400,session=cold)[0],16)[0],0)
        self.assertEqual(self.store.path.read_bytes(),saved)

        summons=cold.fashion_summons
        summons.clock=lambda:now
        cold.active[0].entry_skills.clock=lambda:now
        sample=dict(kind='npc_player_sample',scene=cold.npcs.scene,actor=str(self.actor),map_id=cold.npcs.map_id,
                    position=[10000,20000,1500,0],physical_position=[10000,20000,3000],z_factor=2,
                    native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='test',nodes=0,bytes=10),
                                       battle=dict(known=True,value=False,actor_state=0,reason='test',bytes=298)))
        self.assertTrue(terrain.receive(sample))
        self.assertEqual(cold.handle_request(0x172,place(1,actor=self.actor,spell=ensemble.ROOT)),[])
        heights=next(m['payload'] for m in reversed(sent) if m['type']=='npc_height_query')
        points=[dict(key=p['key'],x=p['x'],y=p['y'],ok=True,wire_z=1500,physical_z=3000,z_factor=2)
                for p in heights['points']]
        self.assertTrue(terrain.receive(dict(heights,kind='npc_height_result',points=points)))
        self.assertEqual(summons.poll(),[])
        query=next(m['payload'] for m in reversed(sent) if m['type']=='fashion_placement_query')
        self.assertTrue(terrain.receive(dict(query,kind='fashion_placement_result',known=True,cylinder_ok=True,summon_ok=True)))
        self.assertIn(0x15f,map(op,summons.poll()))
        group=summons.groups[ensemble.ROOT]
        self.assertEqual(group['room'].kind,299)

        def action(spell, flow, target=0):
            packet=selected_cast(spell,flow,selected=target)
            return cold.handle_request(0x172,packet[:16]+struct.pack('>Q',self.actor)+packet[24:])

        self.assertIn(0x15f,map(op,action(20201120,2,group['room'].host)))
        self.assertEqual(group['room'].occupants()[1],self.actor)
        now+=1.01
        self.assertTrue(terrain.receive(sample))
        self.assertIn(0x15f,map(op,action(20201134,3)))
        now+=1.01
        self.assertTrue(terrain.receive(sample))
        self.assertIn(0x15f,map(op,action(20201121,4)))
        now+=1.01
        self.assertTrue(terrain.receive(sample))
        self.assertIn(0x15f,map(op,action(ensemble.LEAVE,5)))
        self.assertEqual(group['room'].occupants()[1],0)

    def test_tangyun_solo_action_native_visual_phases(self):
        import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        progress=dict(literal=dict(items=list(range(2020042,2020048)),receipts={}))
        profile=project(self.session.profile,progress,state=self.store.state)
        for index,spell in enumerate((20201104,20201044,20201074,20201089,20201059),1):
            with self.subTest(spell=spell):
                route=audit.RouteCase(profile)
                try:
                    self.assertTrue(route.skills.entry_skills.handles(spell))
                    route.route(spell,index)
                    route.drain()
                    self.assertTrue(route.skills.entry_skills.last_result.get('accepted'),route.events[-12:])
                    self.assertTrue(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==spell for p in route.outputs))
                    self.assertFalse(any(op(p)==0x17d for p in route.outputs))
                finally:
                    route.close()

    def test_four_seasons_purchase_collect_wear_and_claim_original_reward(self):
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        from achievement_protocol import build_requirement_value
        from fashion_protocol import build_set_wire
        from gift_nonrepeat_rules import FOUR_SEASONS, FOUR_SEASONS_HAIR, load_rules
        from native_head_print import SET_REQUEST, SET_RESULT, STYLE, SYNC
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from wardrobe_achievements import FOUR_SEASONS_REWARD

        self.loaded(self.session)
        before = dict(self.store.state.wallets)
        paid = checkout([(9530, 5, 84000, 0), (9531, 1, 16800, 1)], tick=84, actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b, paid), 0x3a6c), 0)
        self.assertEqual(self.store.state.wallets, dict(before, points=before['points']-84000,
                                                      bound_points=before['bound_points']-16800))
        now = self.store.mono_clock()
        self.enterContext(patch.object(self.store, 'mono_clock', lambda: now))
        self.enterContext(patch.object(self.session.gifts, 'clock', lambda: now))
        bounds = []

        def draw(total):
            bounds.append(total)
            return 0

        self.enterContext(patch.object(self.session.gifts, 'randbelow', side_effect=draw))
        self.assertEqual(result(self.claim(FOUR_SEASONS_REWARD), 0x1d6e, offset=16), -120008)
        choices = load_rules()[FOUR_SEASONS]['weighted_draws'][0]['choices']
        charm = 0
        for index, choice in enumerate(choices):
            now += 1
            self.use(FOUR_SEASONS)
            if index == 0:
                fashion_count = Conditions(self.store.state, self.role).value(
                    catalog()['requirements']['830'])
                hair, = (item for item in self.store.state.items if item.template_id == FOUR_SEASONS_HAIR)
                self.assertEqual(hair.flags, 1)
                self.assertEqual(result(self.collect(FOUR_SEASONS_HAIR), 0x48b), 0)
                synced = self.session.achievements.sync()
                self.assertIn(build_requirement_value(830, fashion_count + 1), synced)
                ready = set()
                for packet in synced:
                    if op(packet) == 0x1d79:
                        count, = struct.unpack_from('>i', packet, 12)
                        ready.update(struct.unpack_from(f'>{count}I', packet, 16))
                self.assertIn(830, ready)
            else:
                self.assertFalse(any(item.template_id == FOUR_SEASONS_HAIR for item in self.store.state.items))
            wrapper = choice['grants'][0]['template_id']
            self.use(wrapper)
            suit = choice['wardrobe_set']
            for tid, fid in suit:
                self.assertEqual(result(self.collect(tid), 0x48b), 0)
                self.assertEqual(self.store.state.fashion_owned[fid], 0)
            parts = [0] * 35
            parts[0] = 4702
            for slot, (_, fid) in zip((2, 3, 6), suit, strict=True):
                parts[slot] = fid
            wire = build_set_wire(parts)
            self.assertEqual(result(self.send(0x48a, b'\x02\x01'+wire+bytes(4)), 0x48b), 0)
            self.assertEqual(result(self.send(0x48a, b'\x03\x01'+bytes(4)), 0x48b), 0)
            self.assertEqual(self.store.state.fashion_active, 1)
            points = 20 if index < 5 else 45
            charm += points
            self.assertEqual(self.charm(self.claim(26348 + index)), [(points, charm)])
        self.assertEqual(bounds, [100, 75, 59, 40, 24, 5])
        records = batch_rows(self.batch(FOUR_SEASONS_REWARD, FOUR_SEASONS_REWARD)[0])
        self.assertEqual([error for _, error, _ in records], [0, 0])
        item, = (item for item in self.store.state.items if item.template_id == 1801462)
        self.assertEqual((item.count, item.flags), (1, 1))
        display = struct.pack('>ii', 0, STYLE)
        self.assertEqual(result(self.send(SET_REQUEST, display), SET_RESULT), -120008)
        saved = self.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('isolated disk failure')):
            io_source = next(i for i in self.store.state.items if i.template_id == 1801462)
            io_failed = self.send(0x3e80, struct.pack('>BBHBIHHHi',3,2,io_source.position,0,0,1,0,0,77))
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        raw = request(self.actor, 0x3e80, self.flow+1, struct.pack('>BBHBIHHHi',3,2,item.position,0,0,1,0,0,77))
        unlocked = self.use(1801462)
        sync = next(p for p in unlocked if op(p) == SYNC)
        decoder = CPU(struct.pack('>I', SYNC)+sync[12:])
        self.assertEqual(decoder.run(0x3ca5d80), (0, len(sync)-8))
        self.assertEqual((decoder.read(OUTPUT+4,4),decoder.read(OUTPUT+8,4)),(1,STYLE))
        self.assertEqual(decoder.read(OUTPUT+4+0x194,4),0)
        self.assertEqual(decoder.read(OUTPUT+4+0x558,4),3)
        self.assertFalse(any(i.template_id==1801462 for i in self.store.state.items))
        saved = self.store.path.read_bytes()
        self.assertIn(sync, self.session.handle_request(0x3e80, raw))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(result(self.send(SET_REQUEST, struct.pack('>ii',1,STYLE)), SET_RESULT), -120008)
        self.assertEqual(self.send(SET_REQUEST, display, actor=self.actor+1), [])
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('isolated display failure')):
            self.assertEqual(result(self.send(SET_REQUEST, display), SET_RESULT), -120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        selected, = self.send(SET_REQUEST, display)
        self.assertEqual(struct.unpack_from('>iiiii', selected, 12), (0, 3, STYLE, 0, 0))
        decoder = CPU(struct.pack('>I', SET_RESULT)+selected[12:])
        self.assertEqual(decoder.run(0x3ca5d80), (0, len(selected)-8))
        self.assertEqual(decoder.read(OUTPUT+12,4), STYLE)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.send(SET_REQUEST, display), [selected])
        self.assertEqual(self.store.path.read_bytes(), saved)
        cold = self.login()
        loaded = self.loaded(cold)
        self.assertEqual(self.charm(loaded), [(0, 145)])
        head = next(p for p in loaded if op(p) == SYNC)
        self.assertEqual(struct.unpack_from('>iiiiiii',head,12),(1,STYLE,0,3,STYLE,0,0))
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.claim(FOUR_SEASONS_REWARD, session=cold), 0x1d6e, offset=16), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        cleared, = self.send(SET_REQUEST, struct.pack('>ii',0,0), session=cold)
        self.assertEqual(struct.unpack_from('>iiiii', cleared, 12), (0, 3, 0, 0, 0))
        reopened = self.login()
        head = next(p for p in self.loaded(reopened) if op(p) == SYNC)
        self.assertEqual(struct.unpack_from('>iiiiiii',head,12),(1,STYLE,0,3,0,0,0))

    def test_liu_li_yan_purchase_wear_extend_and_expire_original_head_print(self):
        from fashion_protocol import build_set_wire
        from native_head_print import SET_REQUEST, SET_RESULT, SYNC, TIMED_ITEM, TIMED_SECONDS, TIMED_STYLE
        from role_fashion_projection import project_role_fashion
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        self.loaded(self.session)
        before = dict(self.store.state.wallets)
        payment = checkout([(4207,1,68800,0), (4209,1,68800,1)], tick=88, actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b, payment), 0x3a6c), 0)
        self.assertEqual(self.store.state.wallets, dict(before,points=before['points']-68800,
                                                      bound_points=before['bound_points']-68800))
        self.assertEqual(sum(item.template_id==6100730 for item in self.store.state.items), 2)
        self.assertEqual(sum(item.template_id==TIMED_ITEM for item in self.store.state.items), 2)
        self.assertEqual(result(self.collect(6100730), 0x48b), 0)
        self.assertEqual(self.store.state.fashion_owned[2572], 0)
        ids = [0]*35
        ids[12] = 2572
        self.assertEqual(result(self.send(0x48a,b'\x02\x01'+build_set_wire(ids)+bytes(4)),0x48b),0)
        self.assertEqual(result(self.send(0x48a,b'\x03\x01'+bytes(4)),0x48b),0)
        self.assertEqual(project_role_fashion(self.store.state)['equipment'][28],6100730)

        now = int(self.store.wall_clock())
        mono = self.store.mono_clock()
        self.enterContext(patch.object(self.store,'wall_clock',lambda:now))
        self.enterContext(patch.object(self.store,'mono_clock',lambda:mono))
        self.enterContext(patch.object(self.session.gifts,'clock',lambda:mono))
        display = struct.pack('>ii',0,TIMED_STYLE)
        self.assertEqual(result(self.send(SET_REQUEST,display),SET_RESULT),-120008)
        source = next(item for item in self.store.state.items if item.template_id==TIMED_ITEM)
        raw = request(self.actor,0x3e80,self.flow+1,struct.pack('>BBHBIHHHi',3,2,source.position,0,0,1,0,0,77))
        delivered = self.use(TIMED_ITEM)
        first_deadline = now+TIMED_SECONDS
        sync = next(p for p in delivered if op(p)==SYNC)
        self.assertEqual(struct.unpack_from('>iiiiiiii',sync,12),(0,1,TIMED_STYLE,first_deadline,3,0,0,0))
        cpu = CPU(struct.pack('>I',SYNC)+sync[12:])
        self.assertEqual(cpu.run(0x3ca5d80),(0,len(sync)-8))
        self.assertEqual(tuple(cpu.read(OUTPUT+offset,4)for offset in (0x198,0x19c,0x1a0)),(1,TIMED_STYLE,first_deadline))
        selected,=self.send(SET_REQUEST,display)
        self.assertEqual(struct.unpack_from('>iiiii',selected,12),(0,3,TIMED_STYLE,0,0))

        now += 32*86400
        mono += 1
        saved = self.store.path.read_bytes()
        retry = self.session.handle_request(0x3e80,raw)
        self.assertEqual(struct.unpack_from('>iiiiiiii',next(p for p in retry if op(p)==SYNC),12),
                         (0,1,TIMED_STYLE,first_deadline,3,TIMED_STYLE,0,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        second = self.use(TIMED_ITEM)
        deadline = first_deadline+TIMED_SECONDS
        self.assertEqual(struct.unpack_from('>iiiiiiii',next(p for p in second if op(p)==SYNC),12),
                         (0,1,TIMED_STYLE,deadline,3,TIMED_STYLE,0,0))
        self.assertFalse(any(item.template_id==TIMED_ITEM for item in self.store.state.items))

        cold = self.login()
        cold_store=cold.active[2].store
        self.enterContext(patch.object(cold_store,'wall_clock',lambda:now))
        packets = self.loaded(cold)
        self.assertEqual(struct.unpack_from('>iiiiiiii',next(p for p in packets if op(p)==SYNC),12),
                         (0,1,TIMED_STYLE,deadline,3,TIMED_STYLE,0,0))
        now = deadline-1
        self.assertFalse(any(op(p)==SYNC for p in cold.poll_replies()))
        now = deadline
        expired,=(p for p in cold.poll_replies() if op(p)==SYNC)
        self.assertEqual(struct.unpack_from('>iiiiii',expired,12),(0,0,3,0,0,0))
        self.assertFalse(any(op(p)==SYNC for p in cold.poll_replies()))
        self.assertEqual(result(self.send(SET_REQUEST,display,session=cold),SET_RESULT),-120008)
        again = self.login()
        self.enterContext(patch.object(again.active[2].store,'wall_clock',lambda:now))
        self.assertIn(expired,self.loaded(again))
        self.assertEqual(project_role_fashion(again.active[2].store.state)['equipment'][28],6100730)

    def test_event_timed_head_prints_sync_when_they_expire_online(self):
        from native_head_print import EVENT_TIMED_PRINTS, SYNC, unlock

        now = 1_900_000_000
        deadlines = {}
        draft = deepcopy(self.store.state)
        for index, (style, seconds, _) in enumerate(EVENT_TIMED_PRINTS.values()):
            deadline = now + 100 + index
            unlock(draft, style, deadline - seconds)
            deadlines[style] = deadline
        self.store._commit(draft)
        self.session.active[2]._restore()

        for style, deadline in sorted(deadlines.items(), key=lambda row: row[1]):
            with patch.object(self.store, 'wall_clock', return_value=deadline - 1):
                self.assertNotIn(SYNC, [op(packet) for packet in self.session.fashion.expire()])
            with patch.object(self.store, 'wall_clock', return_value=deadline):
                packets = self.session.fashion.expire()
            self.assertIn(SYNC, [op(packet) for packet in packets])

    def test_summer_balloon_collection_claim_remains_gated_and_persists_all_charm(self):
        from wardrobe_achievements import BALLOON_REWARD

        self.loaded(self.session)
        paid = checkout([(9731, 4, 35200, 0), (9732, 1, 12800, 1)], tick=85, actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b, paid), 0x3a6c), 0)
        now = self.store.mono_clock()
        self.enterContext(patch.object(self.store, 'mono_clock', lambda: now))
        self.enterContext(patch.object(self.session.gifts, 'clock', lambda: now))
        self.enterContext(patch.object(self.session.gifts, 'randbelow', return_value=0))
        self.assertEqual(result(self.claim(BALLOON_REWARD), 0x1d6e, offset=16), -120008)
        for index, book in enumerate((2020066, 2020065, 2020067, 2020068, 2020072)):
            now += 1
            self.use(2491030)
            aid, rid = 26494 + index, 26749 + index
            self.assertEqual(result(self.claim(aid), 0x1d6e, offset=16), -120008)
            learned = self.use(book)
            refreshed = next(p for p in learned if op(p) == 0x1d79)
            self.assertEqual(struct.unpack_from('>iI', refreshed, 12), (1, rid))
            response = self.claim(aid)
            self.assertEqual(self.charm(response), [(10, 10 * (index + 1))])
            if index == 4:
                requirement = next(p for p in response if op(p) == 0x1d79)
                self.assertEqual(struct.unpack_from('>iI', requirement, 12), (1, 9))
        self.assertFalse(any(i.template_id == 2020070 for i in self.store.state.items))
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('isolated disk failure')):
            saved = self.store.path.read_bytes()
            self.assertEqual(result(self.claim(BALLOON_REWARD), 0x1d6e, offset=16), -120008)
            self.assertEqual(self.store.path.read_bytes(), saved)

        records = batch_rows(self.batch(BALLOON_REWARD, BALLOON_REWARD)[0])
        self.assertEqual([error for _, error, _ in records], [0, 0])
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2020070), 1)
        learned = self.use(2020070)
        requirement = next(p for p in learned if op(p) == 0x1d79)
        self.assertEqual(struct.unpack_from('>iI', requirement, 12), (1, 26816))
        self.assertTrue({20201252, 20201259, 20201260, 20201264, 20201265} <= set(unlocked(self.store.state.skill_books)))
        self.assertEqual(self.charm(self.claim(26567)), [(30, 80)])
        cold = self.login()
        self.assertEqual(self.charm(self.loaded(cold)), [(0, 80)])
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.claim(BALLOON_REWARD, session=cold), 0x1d6e, offset=16), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_summer_balloon_claim_full_inventory_rolls_back_dependent_batch(self):
        from native_items import NormalItem
        from wardrobe_achievements import BALLOON_REWARD

        state = deepcopy(self.store.state)
        state.skill_books['literal'] = {'items': [2020065, 2020066, 2020067, 2020068, 2020072], 'receipts': {}}
        free = sorted(set(range(state.bag_slots)) - {i.position for i in state.items})
        for slot in free:
            state.items.append(NormalItem(1000929, state.next_guid, 1, slot, flags=1))
            state.next_guid += 1
        self.store._commit(state)
        self.session.active[2]._restore()
        ordered = (BALLOON_REWARD, 26494, 26495, 26496, 26497, 26498)
        saved = self.store.path.read_bytes()
        failed = batch_rows(self.batch(*ordered)[0])
        self.assertEqual([(aid, error) for aid, error, _ in failed], [(aid, -120008) for aid in ordered])
        self.assertEqual(self.store.path.read_bytes(), saved)

        state = deepcopy(self.store.state)
        state.items = [item for item in state.items if item.position != free[-1]]
        self.store._commit(state)
        self.session.active[2]._restore()
        packets = self.batch(*ordered)
        records = batch_rows(packets[0])
        self.assertEqual([(aid, error) for aid, error, _ in records], [(aid, 0) for aid in ordered])
        self.assertEqual(self.charm(packets), [(50, 50)])
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2020070), 1)

    def test_tingbing_checkout_collect_claim_retry_and_relogin(self):
        state = deepcopy(self.store.state)
        state.wallets['score'] = 300000
        self.store._commit(state)
        self.session.active[2]._restore()
        first = self.loaded(self.session)
        self.assertEqual(self.charm(first),[(0,0)])

        paid = checkout([(1363,1,258888,2)],tick=33,actor=self.actor)
        self.assertEqual(result(self.session.handle_request(0x3a6b,paid),0x3a6c),0)
        self.assertEqual(self.store.state.wallets['score'],41112)
        body = self.collect(6007114)
        self.assertEqual(result(body,0x48b),0)
        self.assertNotIn(0x1d79,[op(p)for p in body])
        before = self.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',self.claim(23520)[0],16)[0],0)
        self.assertEqual(self.store.path.read_bytes(),before)

        packets = self.collect(6007123)
        self.assertEqual(result(packets,0x48b),0)
        refresh = next(p for p in packets if op(p)==0x1d79)
        self.assertEqual(struct.unpack_from('>i2I',refresh,12),(2,23520,23521))
        self.assertLess([op(p)for p in packets].index(0x48b),[op(p)for p in packets].index(0x1d79))
        self.assertEqual(self.store.state.fashion_owned,{1758:0,1511:0})

        before = self.store.path.read_bytes()
        state = self.store.state
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            failed = self.claim(23520)
        self.assertLess(struct.unpack_from('>i',failed[0],16)[0],0)
        self.assertEqual(self.charm(failed),[])
        self.assertIs(self.store.state,state)
        self.assertEqual(self.store.path.read_bytes(),before)

        claimed = self.claim(23520)
        stamp = self.store.state.wardrobe_achievements[23520]
        self.assertEqual(struct.unpack_from('>IiIIIi',claimed[0],12),(23520,0,stamp,0,0,4))
        self.assertEqual(self.charm(claimed),[(125,125)])
        before = self.store.path.read_bytes()
        self.assertEqual(self.charm(self.claim(23520)),[(0,125)])
        self.assertEqual(self.store.path.read_bytes(),before)
        cold = self.login()
        first = self.loaded(cold)
        sync = next(p for p in first if op(p)==0x1d6b)
        self.assertEqual(struct.unpack_from('>6I',sync,12),(0,0,1,23520,stamp,4))
        self.assertEqual(self.charm(first),[(0,125)])
        self.assertEqual(self.charm(self.claim(23520,session=cold)),[(0,125)])
        self.assertNotIn(0x1d6b,[op(p)for p in self.loaded(cold)])

    def test_batch_checks_owner_career_and_permanence_and_pays_once(self):
        state = deepcopy(self.store.state)
        state.fashion_owned.update({5102:0,5103:2_000_000_000,736:0,796:0,856:0,916:0})
        self.store._commit(state)
        before = self.store.path.read_bytes()
        self.assertEqual(self.send(0x1d6d,struct.pack('>I',26375),actor=self.actor+1),[])
        self.assertEqual(self.send(0x1d77,struct.pack('>iI',21,26375)),[])
        self.assertEqual(self.send(0x1d77,struct.pack('>iI',2,26375)),[])
        self.assertEqual(self.store.path.read_bytes(),before)

        answer = self.batch(26375,26376,23003,99999,26375)
        stamp = self.store.state.wardrobe_achievements[26375]
        self.assertEqual(op(answer[0]),0x1d78)
        rows=batch_rows(answer[0])
        self.assertEqual([r[0]for r in rows],[26375,26376,23003,99999,26375])
        self.assertEqual([r[2]for r in rows],[stamp,0,0,0,stamp])
        self.assertEqual([r[1]==0 for r in rows],[True,False,False,False,True])
        self.assertEqual(self.charm(answer),[(10,10)])
        self.assertEqual(self.store.state.wardrobe_achievements,{26375:stamp})

    def test_legacy_wardrobe_can_claim_and_other_session_cannot_overwrite_claim(self):
        from native_purchase_store import PurchaseStore

        state = deepcopy(self.store.state)
        state.fashion_owned.update({5102:0,5103:0})
        self.store._commit(state)
        legacy=json.loads(self.store.path.read_bytes())
        legacy['version']=56
        legacy.pop('achievements',None)
        legacy['social'].pop('donation',None)
        self.assertNotIn('wardrobe_achievements',legacy)
        self.store.path.write_text(json.dumps(legacy),encoding='utf8')
        wall = self.store.wall_clock()
        def same_wall_store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: wall, **kwargs)
        with patch('native_mall.PurchaseStore', side_effect=same_wall_store):
            fresh = self.login()
            first = self.loaded(fresh)
            other = self.login()
        store = fresh.active[2].store
        self.assertEqual(store.state.wardrobe_achievements,{})
        self.assertEqual(store.persisted_sha256, other.active[2].store.persisted_sha256)
        messages = [op(p)for p in first]
        self.assertLess(messages.index(0x1d6b),messages.index(0x1d79))
        self.assertTrue({26536,26537} <= {rid for p in first if op(p)==0x1d79 for rid in struct.unpack_from('>'+str(struct.unpack_from('>i',p,12)[0])+'I',p,16)})
        self.assertEqual(self.charm(self.claim(26375,session=fresh)),[(10,10)])
        before = store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',self.claim(26376,session=other)[0],16)[0],0)
        self.assertEqual(store.path.read_bytes(),before)
        latest = self.login()
        self.assertEqual(self.charm(self.claim(26376,session=latest)),[(10,20)])

    def test_login_preserves_fitting_completion_and_isolates_other_role(self):
        shop = self.session.fitting_lottery.shop
        first = shop.lottery['lucky_draw']['16']
        pool = str(shop.lottery['configs'][str(first['nOneSSRId'])]['nPoolId'])
        state = deepcopy(self.store.state)
        state.fashion_owned[5102]=0
        state.fitting_lottery['pools'][pool]=dict(count=9800,guarantee=[0]*5,groups={},special=0,extra=0)
        self.store._commit(state)
        self.assertEqual(self.charm(self.claim(26375)),[(10,10)])
        first = self.loaded(self.login())
        completed = next(p for p in first if op(p)==0x1d6b)
        self.assertEqual(struct.unpack_from('>3I',completed,12),(0,0,2))
        self.assertEqual([aid for aid, _ in struct.iter_unpack('>II',completed[24:24+8*struct.unpack_from('>I',completed,20)[0]])],[26375,37573])
        self.assertEqual(self.charm(first),[(0,10)])

        self.role=dict(self.role,actor_id=self.actor+100,name='独立衣柜')
        self.actor=self.role['actor_id']
        save_roles(self.fixture.root/'offline_roles.json',[self.role])
        other = self.login()
        first = self.loaded(other)
        self.assertEqual(struct.unpack_from('>3I',next(p for p in first if op(p)==0x1d6b),12),(0,0,0))
        self.assertEqual(self.charm(first),[(0,0)])
        self.assertEqual(self.charm(self.claim(26375,session=other)),[])
