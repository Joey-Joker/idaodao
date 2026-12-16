"""真实学习→Coordinator→原地形/空间桥→整组Store，使用临时存档。"""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static/combat')]
import test_literal_skill_books as books_fixture
import test_skill_books as books
from achievement_entities import ExplorationEntities
from career_session import create_career_handlers
from native_achievements import Achievements
from native_entry_skills import EntrySkills
from native_ranking_snapshots import snapshots_for
from native_social import NativeSocial
from npc_terrain import TerrainBridge
from fashion_panda_resources import ROOT,LEASE_MS,material
from npc_protocol import build_npc_leave
from cooldown_protocol import decode_cooldown,CooldownRow

ACTOR=books.ACTOR
SCENE='d'*32


def request(flow=1,*,x=10020,y=20000,layer=0,encoded_z=2100000000,actor=ACTOR,spell=ROOT,direction=0.):
    # Native cast flow is u16, followed by target selector u8.
    body=struct.pack('>IIHB4iffQB',spell,spell,flow,2,layer,x,y,encoded_z,direction,0.,0,0)
    return struct.pack('>IIQQI',28+len(body),0x172,0x172,actor,0x172)+body


def selected_cast(spell,flow=2,*,selected=0):
    body=struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,selected,0)
    return struct.pack('>IIQQI',28+len(body),0x172,0x172,ACTOR,0x172)+body


class PandaSummonTests(unittest.TestCase):
    case=books_fixture.LiteralBookTests.case
    error=books_fixture.LiteralBookTests.error

    @classmethod
    def setUpClass(cls):
        books_fixture.LiteralBookTests.setUpClass()
        cls.catalog=books_fixture.LiteralBookTests.catalog;cls.profiles=books_fixture.LiteralBookTests.profiles

    def start(self,gender=1,*,book=ROOT,other_book=None):
        self.now=100.;self.sent=[];self.events=[]
        learned=self.case(book,count=1,gender=gender)
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use())),0)
        if other_book is not None:
            from native_items import NormalItem
            state=copy.deepcopy(learned.mall.store.state)
            state.items.append(NormalItem(other_book,89,1,0,flags=1))
            learned.mall.store._commit(state);learned.mall._restore()
            self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use(flow=2))),0)
        self.terrain=TerrainBridge(clock=lambda:self.now);self.terrain.bind(self.sent.append)
        self.c=create_career_handlers(CORE/'player_speed_candidate.dat',
            lambda k,**v:self.events.append((k,v)),terrain=self.terrain)[0]
        self.c.profile=learned.current[0];self.c.role=dict(actor_id=ACTOR,name='测试角色');self.c.scene_ready=True
        self.c.npcs=SimpleNamespace(map_id=10001,scene=SCENE,clock=lambda:self.now)
        self.e=EntrySkills(ACTOR,self.c.profile,clock=lambda:self.now)
        self.c.active=[SimpleNamespace(entry_skills=self.e),object(),learned.mall]
        self.c.social=NativeSocial(learned.mall,self.c.role,lambda *args,**kwargs:None)
        self.c.ranking=snapshots_for(learned.mall.store.path.parent)
        self.c.achievements=Achievements(self.c,lambda *args,**kwargs:None)
        self.c.achievements.entities=ExplorationEntities(self.c,lambda *args,**kwargs:None)
        self.m=self.c.fashion_summons;self.m.clock=lambda:self.now
        self.store=learned.mall.store;self.terrain.activate(SCENE,ACTOR,10001);self.sample()
        return learned

    def sample(self,*,battle=0,known=True,x=10000,map_id=10001,facing=None,air=None,z=3000):
        value=dict(kind='npc_player_sample',scene=self.c.npcs.scene,actor=str(ACTOR),map_id=map_id,
            position=[x,20000,z//2,0],physical_position=[x,20000,z],z_factor=2,
            native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='explicit dry test',nodes=0,bytes=10),
                battle=dict(known=known,value=battle==2 if known else None,actor_state=battle if known else None,reason='explicit scoped test',bytes=298)))
        if facing is not None:
            value['native_facing']=dict(known=True,policy='original-owned-actor-direction-read-only',
                getter=0x1a91640,component_getter=0x182d6f0,direction_mode=0,
                vector=facing,physical_vector=facing,unit=facing)
        if air is not None:
            value['native_air']=dict(known=True,policy='original-owned-air-fields-read-only',
                value=air,flags=0x40000 if air else 0,forced=0,extra=0)
        self.assertTrue(self.terrain.receive(value));return value

    def height(self,*,bad=None,delta=0):
        q=next(v['payload']for v in reversed(self.sent)if v['type']=='npc_height_query')
        rows=[]
        for point in q['points']:
            row=dict(key=point['key'],x=point['x'],y=point['y'],ok=point['key']!=bad)
            if row['ok']:row.update(wire_z=1500+delta,physical_z=3000+delta*2,z_factor=2)
            rows.append(row)
        self.assertTrue(self.terrain.receive(dict(q,kind='npc_height_result',points=rows)))

    def space(self,*,known=True,cylinder=True,summon=True):
        q=next(v['payload']for v in reversed(self.sent)if v['type']=='fashion_placement_query')
        self.assertTrue(self.terrain.receive(dict(q,kind='fashion_placement_result',known=known,
            cylinder_ok=cylinder if known else None,summon_ok=summon if known else None,
            **({}if known else dict(reason='test original source unavailable')))))

    def queue(self,flow=1,**kw):
        self.assertEqual(self.c.handle_request(0x172,request(flow,**kw)),[])
        self.assertIsNotNone(self.m.pending)

    def spawn(self):
        self.queue();self.height();self.assertEqual(self.m.poll(),[]);self.space();out=self.m.poll()
        self.assertIsNotNone(self.m.group,self.events);return out

    def test_pet_fishing_requires_a_live_original_pet_and_toggles_assistance(self):
        from fashion_pet_fishing import ASSIST, ROOT as FISHING, SPECIES
        from identity_hunting_pet_catalog import row as resource
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_identity_pets import NativePets, adoption_record, initial_state

        self.start(book=2460111)
        wall = 1800000000
        pets = initial_state()
        identity = SimpleNamespace(c=self.c, clock=lambda: wall, state={'activities': {'pets': pets}})
        identity.pets = NativePets(identity)
        self.c.identity = identity

        def own(*species, expired=False):
            pets['owned'].clear()
            pets['origins'].clear()
            for pet_id in species:
                original = resource(pet_id)
                duration = int(original['original']['iLifeTime'])
                row = adoption_record(original, 3, 'assistance-test-' + str(pet_id),
                                      wall - duration if expired else wall - 60)
                row['frozen_time'] = wall - (0 if expired else 50)
                key = str(row['rid'])
                pets['owned'][key] = row
                pets['origins'][key] = {}

        def cast(flow):
            return self.c.handle_request(0x172, selected_cast(FISHING, flow))

        def dismiss(serial):
            request = struct.pack('>IIQQIIIH', 38, 0x1a4, 0x1a4, ACTOR, 0x1a4, ASSIST, serial, 0)
            return self.c.handle_request(0x1a4, request)

        def rejected(packets):
            self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])

        rejected(cast(2))
        own(30108032)
        rejected(cast(3))
        own(30108027, expired=True)
        rejected(cast(4))
        for index, pet_id in enumerate(sorted(SPECIES)):
            with self.subTest(pet_id=pet_id):
                self.now += 1.1
                own(pet_id)
                with patch.object(self.store, '_commit', side_effect=OSError('assistance commit refused')):
                    rejected(cast(10 + index * 3))
                self.assertNotIn(str(ASSIST), self.e.fresh_state(self.m._scope())['buffs'].get(str(ACTOR), {}))
                out = cast(10 + index * 3)
                serial = self.e.state['buffs'][str(ACTOR)][str(ASSIST)]['serial']
                self.assertIn(build_buff_add(ACTOR, ASSIST, ACTOR, serial, 0, run_forever=True), out)
                rows = [r for p in out if int.from_bytes(p[4:8], 'big') == 0x4269 for r in decode_cooldown(p)[1]]
                self.assertEqual(rows, [CooldownRow(1, FISHING, 1000, 1000), CooldownRow(0, 0, 1000, 1000)])
                self.assertEqual(cast(10 + index * 3), [])
                rejected(cast(11 + index * 3))
                self.assertEqual(dismiss(serial - 1), [])
                if index == 0:
                    self.now += 1.1
                    self.assertIn(build_buff_remove(ACTOR, ASSIST, serial), cast(11 + index * 3))
                elif index == 1:
                    self.assertEqual(dismiss(serial), [build_buff_remove(ACTOR, ASSIST, serial)])
                else:
                    self.e.bind_power_effect(SimpleNamespace(actor_id=ACTOR, powers=self.store.state.powers))
                    self.assertIn(build_buff_remove(ACTOR, ASSIST, serial), self.e.clear())
                self.assertNotIn(str(ASSIST), self.e.fresh_state(self.m._scope())['buffs'].get(str(ACTOR), {}))

    def test_peanut_catches_then_rethrows_and_finishes_on_a_miss(self):
        from fashion_peanut import CHAIN, HIDDEN, MISS, ROOT as PEANUT
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=PEANUT)
        self.queue(flow=1, spell=PEANUT)
        self.height(bad='carrier')
        failed = self.m.poll()
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in failed])
        self.assertNotIn((ACTOR, PEANUT), self.m.cooldowns)
        self.queue(flow=1, spell=PEANUT)
        self.height()
        started = self.m.poll()
        first = self.m.groups[PEANUT]
        actor, = first['actors']
        self.assertIn(build_buff_add(actor, HIDDEN, actor, 1, 0, run_forever=True), started)
        self.assertIn(build_cast_visual_probe(20163054, actor, 0, routine=0x21, caster_direction=0.), started)
        cooldown = self.m.cooldowns[(ACTOR, PEANUT)]
        self.assertEqual(cooldown, 110.)

        for count in range(1, 7):
            with self.subTest(catches=count):
                old = self.m.groups[PEANUT]
                x, _, _ = old['peanut']['position']
                actor, = old['actors']
                self.now = old['peanut']['due']
                self.sample(x=x)
                with patch('fashion_peanut.randbelow', side_effect=[0, 0, 25, 0]):
                    caught = self.m.poll()
                marker = self.e.state['buffs'][str(ACTOR)][str(CHAIN)]
                self.assertEqual((marker['source'], marker['layers']), (actor, count))
                self.assertIn(build_buff_add(ACTOR, CHAIN, actor, marker['serial'], 6000, layers=count), caught)
                self.height()
                if count == 1:
                    with patch.object(self.store, '_commit', side_effect=OSError('retry continuation')):
                        self.assertEqual(self.m.poll(), [])
                    self.assertIs(self.m.groups[PEANUT], old)
                continued = self.m.poll()
                self.assertIn(build_buff_remove(actor, HIDDEN, 1), continued)
                self.assertIn(build_npc_leave(actor), continued)
                self.assertEqual(self.m.cooldowns[(ACTOR, PEANUT)], cooldown)
                group = self.m.groups[PEANUT]
                self.assertEqual(group['templates'], (20161022 if count < 6 else 20161023,))
                self.assertEqual(group['peanut']['position'], (x+300, 20000, 3000))

        self.now = group['peanut']['due']
        self.sample(x=10000)
        actor, = group['actors']
        self.assertIn(build_cast_visual_probe(MISS, actor, 0, routine=0x101, caster_direction=0.), self.m.poll())
        self.assertEqual(self.m.poll(), [])
        self.now = group['until']
        self.assertIn(build_npc_leave(actor), self.m.poll())
        self.assertNotIn(PEANUT, self.m.groups)

    def test_peanut_random_landing_uses_original_layer_and_weight_boundaries(self):
        from fashion_peanut import landing_offset, landing_profiles

        self.assertEqual([(lo, hi) for lo, hi, _, _ in landing_profiles()],
                         [(0, 5), (6, 15), (16, 30), (31, 50), (51, 70), (71, 9999)])
        cases = (
            (0, (32, 89, 14, 299), (89, 299)),
            (5, (33, 0, 99, 699), (90, 1399)),
            (6, (30, 89, 99, 699), (179, 2099)),
            (15, (49, 89, 9, 299), (179, 299)),
            (16, (27, 0, 4, 299), (90, 299)),
            (30, (49, 89, 5, 0), (179, 300)),
            (31, (25, 0, 0, 0), (90, 300)),
            (50, (99, 89, 99, 699), (359, 2099)),
            (51, (0, 0, 99, 699), (0, 2799)),
            (70, (0, 0, 15, 0), (0, 300)),
            (71, (0, 0, 15, 0), (0, 700)),
        )
        for layers, draws, expected in cases:
            with self.subTest(layers=layers), patch('fashion_peanut.randbelow', side_effect=draws):
                self.assertEqual(landing_offset(layers), expected)

    def test_peanut_rethrow_uses_catchers_facing_and_rejects_unreachable_ground(self):
        from fashion_peanut import MISS, ROOT as PEANUT
        from skill_protocol import build_cast_visual_probe

        self.start(book=PEANUT)
        self.queue(spell=PEANUT)
        self.height()
        self.m.poll()
        group = self.m.groups[PEANUT]
        actor, = group['actors']
        self.now = group['peanut']['due']
        self.sample(x=10020, facing=(0, 1))
        with patch('fashion_peanut.randbelow', side_effect=[0, 0, 15, 80]):
            self.m.poll()
        place = group['peanut']['work']['place']
        self.assertEqual((place['x'], place['y']), (10020, 20380))
        self.height(delta=1101)
        self.assertEqual(self.m.poll(), [build_cast_visual_probe(MISS, actor, 0, routine=0x101,
                                                                  caster_direction=0.)])
        self.assertIs(self.m.groups[PEANUT], group)
        self.assertEqual(group['peanut']['phase'], 'miss')

    def test_peanut_guest_catches_once_and_rethrows_without_learning_the_book(self):
        from fashion_peanut import CHAIN, ROOT as PEANUT
        from native_buff_protocol import build_buff_add
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=PEANUT)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update_guest, sent = self.guest(registry, ACTOR+1, 'e'*32)
        other, update_other, other_sent = self.guest(registry, ACTOR+2, 'f'*32)
        self.queue(spell=PEANUT)
        self.height()
        self.m.poll()
        group = self.m.groups[PEANUT]
        p = group['peanut']
        actor, = group['actors']

        def deliver(coordinator, packets):
            for packet in packets:
                if hasattr(packet, 'delivery'):
                    self.assertTrue(coordinator.send_owned_response(coordinator.connection, packet))

        for coordinator in (guest, other):
            packets = coordinator.fashion_summons.poll()
            self.assertEqual(packets, [p['spawn'], p['birth_packet'], p['cues']['throw']])
            deliver(coordinator, packets)
            self.assertEqual(coordinator.fashion_summons.poll(), [])
        self.now = p['due']
        self.sample(x=10400)
        update_guest(position=[10020,20000,1500,0],physical_position=[10020,20000,3000])
        update_other(position=[10020,20000,1500,0],physical_position=[10020,20000,3000])
        self.assertEqual(self.m.poll(), [])
        self.assertEqual(p['phase'], 'throw')

        entry = guest.active[0].entry_skills
        store = guest.active[2].store
        with patch.object(store, '_commit', side_effect=OSError('catch write failed')):
            self.assertEqual(guest.fashion_summons.poll(), [])
        self.assertEqual(p['phase'], 'throw')
        self.assertFalse(registry.peanuts.rethrows)

        with patch('fashion_peanut.randbelow', side_effect=[0,0,15,0]):
            result = guest.fashion_summons.poll()
        caught = build_cast_visual_probe(20163054, actor, 0, routine=0x101,
                                        caster_direction=0., target=ACTOR+1)
        marker = entry.state['buffs'][str(ACTOR+1)][str(CHAIN)]
        self.assertEqual(result, [build_buff_add(ACTOR+1,CHAIN,actor,marker['serial'],6000), caught])
        deliver(guest, result)
        for coordinator in (self.c,other):
            self.assertEqual(packets := coordinator.fashion_summons.poll(), [caught])
            deliver(coordinator, packets)
            self.assertEqual(coordinator.fashion_summons.poll(), [])
        self.assertIsNone(other.active[0].entry_skills.state)
        self.assertFalse([row for row in other_sent if row['type']=='npc_height_query'])
        self.assertNotIn(PEANUT, guest.profile.get('_literal_book_skills', ()))
        denied = guest.handle_request(0x172, request(actor=ACTOR+1, spell=PEANUT, flow=9))
        self.assertIn(0x17d, [int.from_bytes(packet[4:8], 'big') for packet in denied])
        self.assertIsNone(guest.fashion_summons.pending)

        q = next(row['payload'] for row in sent if row['type']=='npc_height_query')
        self.assertEqual((q['actor'],q['scene']), (str(ACTOR+1),'e'*32))
        point, = q['points']
        self.assertEqual((point['x'],point['y']), (10320,20000))
        manager = guest.fashion_summons
        self.assertTrue(manager.terrain.receive(dict(q,kind='npc_height_result',points=[
            dict(point,ok=True,wire_z=1500,physical_z=3000,z_factor=2)])))
        with patch.object(store, '_commit', side_effect=OSError('rethrow write failed')):
            self.assertEqual(manager.poll(), [])
        self.assertNotIn(PEANUT, manager.groups)
        self.assertEqual(len(registry.peanuts.rethrows), 1)
        self.assertIn(build_npc_leave(actor), self.m.clear())
        self.assertIsNone(registry.peanuts.live(actor))
        packets = manager.poll()
        follow = manager.groups[PEANUT]
        follow_rid, = follow['actors']
        self.assertIn(follow['peanut']['spawn'], packets)
        self.assertEqual(follow['scope'][0], ACTOR+1)
        self.assertNotEqual(follow_rid, actor)
        self.assertNotIn((ACTOR+1,PEANUT), manager.cooldowns)
        self.assertEqual(self.m.cooldowns[(ACTOR,PEANUT)], 110.)
        self.assertFalse(registry.peanuts.rethrows)
        received = other.fashion_summons.poll()
        self.assertIn(follow['peanut']['spawn'], received)
        deliver(other, received)
        self.assertIn(follow_rid, registry.peanuts.views[other.team.lease.token])

    def test_peanut_catcher_departure_cancels_terrain_and_cross_instance_cannot_catch(self):
        from fashion_peanut import ROOT as PEANUT
        from native_raid_team import Registry

        self.start(book=PEANUT)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, sent = self.guest(registry, ACTOR+1, 'e'*32)
        other, update_other, _ = self.guest(registry, ACTOR+2, 'f'*32)
        other.instance_id = 7
        registry.publish(other.team.lease, dict(other.team_member(), instance=7),
                         scene=other.npcs.scene, ready=True)
        self.queue(spell=PEANUT)
        self.height()
        self.m.poll()
        group = self.m.groups[PEANUT]
        p = group['peanut']
        self.assertEqual(other.fashion_summons.poll(), [])
        for packet in guest.fashion_summons.poll():
            self.assertTrue(guest.send_owned_response(guest.connection, packet))
        self.now = p['due']
        self.assertTrue(update_other())
        self.assertEqual(other.fashion_summons.poll(), [])
        self.assertEqual(p['phase'], 'throw')
        self.assertTrue(update())
        guest.fashion_summons.poll()
        q = next(row['payload'] for row in sent if row['type']=='npc_height_query')
        manager = guest.fashion_summons
        self.assertIn(q['request_id'], manager.terrain.waiting)
        self.assertIn(build_npc_leave(group['actors'][0]), manager.clear())
        self.assertFalse(registry.peanuts.rethrows)
        self.assertNotIn(q['request_id'], manager.terrain.waiting)
        self.assertFalse(manager.terrain.receive(dict(q,kind='npc_height_result',points=[])))
        guest.team.clear_effects()
        self.assertEqual(manager.poll(), [])
        self.assertNotIn(PEANUT, manager.groups)

    def test_knight_panel_uses_all_three_original_summon_templates_and_two_lifetimes(self):
        from fashion_knights import BIRTH,BIRTH_MS,PANEL,VARIANTS
        from native_buff_protocol import build_buff_add,build_buff_remove

        self.start(book=2020358)
        self.assertTrue(self.e.handles(PANEL))
        actors={}
        for i,(spell,(template,_)) in enumerate(VARIANTS.items(),1):
            with self.subTest(spell=spell):
                self.sample()
                self.queue(spell=spell,flow=i)
                self.height(delta=15);self.assertEqual(self.m.poll(),[])
                query=next(v['payload'] for v in reversed(self.sent) if v['type']=='fashion_placement_query')
                self.assertEqual((query['skill_id'],query['position']),(spell,[10020.,20000.,3030.]))
                result=dict(query,kind='fashion_placement_result',known=True,cylinder_ok=None,summon_ok=True)
                self.assertFalse(self.terrain.receive({k:v for k,v in result.items() if k!='cylinder_ok'}))
                self.assertFalse(self.terrain.receive(dict(result,cylinder_ok=True)))
                self.assertTrue(self.terrain.receive(result))
                packets=self.m.poll()
                group=self.m.groups[spell]
                actor,=group['actors'];actors[spell]=actor
                spawn,=[p[12:] for p in packets if int.from_bytes(p[4:8],'big')==0x58d]
                offset=struct.unpack_from('>I',spawn,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+offset)[0],template)
                self.assertEqual(struct.unpack_from('>iiiB',spawn,0x19),(10020,20000,1515,0))
                self.assertEqual(struct.unpack_from('>Q',spawn,0xd5+offset+8)[0],ACTOR)
                self.assertIn(build_buff_add(actor,BIRTH,ACTOR,1,BIRTH_MS),packets)
                cd=[row for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for row in decode_cooldown(p)[1]]
                self.assertEqual(cd,[CooldownRow(1,spell,300000,300000),CooldownRow(0,0,1000,1000)])
                self.assertEqual(self.c.handle_request(0x172,request(spell=spell,flow=i)),[])
                self.now+=1.01
        self.assertEqual(len(set(actors.values())),3)
        first=next(iter(actors));self.now=399.699
        self.assertEqual(self.m.poll(),[])
        self.now=399.7
        self.assertEqual(self.m.poll(),[build_buff_remove(actors[first],BIRTH,1)])
        self.assertIn(first,self.m.groups)
        self.now=400.
        self.assertEqual(self.m.poll(),[build_npc_leave(actors[first])])
        self.assertEqual(set(self.m.groups),set(actors)-{first})
        self.assertEqual(self.m.poll(),[])

    def test_knight_placement_failure_and_failed_store_can_retry_without_a_spawn_or_cooldown(self):
        from fashion_knights import CALLS

        self.start(book=2020358)
        spell=min(CALLS)
        self.sample(battle=2)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in self.c.handle_request(0x172,request(spell=spell))))
        self.assertIsNone(self.m.pending)
        self.sample()
        before=self.store.path.read_bytes()
        for attempt in (0,1,2):
            self.queue(spell=spell);self.height();self.assertEqual(self.m.poll(),[])
            query=next(v['payload'] for v in reversed(self.sent) if v['type']=='fashion_placement_query')
            self.assertTrue(self.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
                                                       cylinder_ok=None,summon_ok=attempt!=0)))
            if attempt==1:
                with patch.object(self.store,'_commit',side_effect=OSError('knight writer failed')):
                    out=self.m.poll()
            else:out=self.m.poll()
            if attempt!=2:
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
                self.assertEqual(self.store.path.read_bytes(),before)
                self.assertFalse(self.m.groups)
                self.assertFalse(self.m.cooldowns)
            else:
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d for p in out))
                self.assertIn(spell,self.m.groups)

    def test_world_and_flowers_uses_its_nine_original_branches_on_owned_knights(self):
        from fashion_knights import FLOWERS,VARIANTS
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        effects=((20201718,20201719,20201724),(20201720,20201725,20201721),(20201723,20201722,20201726))
        duration=((19000,28300,23300),(26700,27300,26700),(23300,25600,28300))
        for source_gender in range(3):
            self.start(gender=source_gender,book=2020358,other_book=2020317)
            for target_gender,spell in enumerate(VARIANTS):
                with self.subTest(source_gender=source_gender,target_gender=target_gender):
                    flow=20+target_gender
                    self.sample();self.queue(flow=flow,spell=spell)
                    self.height();self.assertEqual(self.m.poll(),[])
                    query=next(v['payload'] for v in reversed(self.sent) if v['type']=='fashion_placement_query')
                    self.assertTrue(self.terrain.receive(dict(query,kind='fashion_placement_result',known=True,
                                                               cylinder_ok=None,summon_ok=True)))
                    self.m.poll()
                    group=self.m.groups[spell]
                    actor,=group['actors']
                    self.now+=1.01;self.sample()
                    bad=self.c.handle_request(0x172,selected_cast(FLOWERS,40+flow,selected=actor+1))
                    self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in bad])
                    req=selected_cast(FLOWERS,flow,selected=actor)
                    if source_gender==0 and target_gender==0:
                        before=copy.deepcopy(self.e.state)
                        with patch.object(self.store,'_commit',side_effect=OSError('flowers write failed')):
                            failed=self.c.handle_request(0x172,req)
                        self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in failed])
                        self.assertEqual(self.e.state,before)
                        self.assertFalse(group['knight']['buffs'])
                        self.assertNotIn((ACTOR,FLOWERS),self.m.cooldowns)
                    out=self.c.handle_request(0x172,req)
                    expected=with_behavior(build_cast_visual_probe(FLOWERS,ACTOR,flow,routine=0x101,
                                                                  caster_direction=0.,target=actor),
                                           effects[source_gender][target_gender])
                    self.assertIn(expected,out)
                    rows=group['knight']['buffs']
                    self.assertEqual(set(rows),{'1080','400256'})
                    for row in rows.values():
                        self.assertAlmostEqual(row['until'],self.now+duration[source_gender][target_gender]/1000)
                    self.assertEqual(self.c.handle_request(0x172,req),[])
                    self.assertEqual(self.m.cooldowns[(ACTOR,FLOWERS)],self.now+60)
                    self.assertEqual(self.m.cooldowns[(ACTOR,0)],self.now+1)
                    self.now+=60.01
                    self.m.poll()
                    self.assertFalse(group['knight']['buffs'])

    def test_xiangsi_tree_and_original_lean_use_one_committed_generation(self):
        from fashion_xiangsi import BIRTH,LEAN,NPC,NPC_MARKS,PERMITS,POSE,ROOT as TREE_ROOT
        from native_buff_protocol import build_buff_add,build_buff_remove
        from static.world_mobs.world_mob_packets import accepted_identity

        for gender, marker in enumerate((NPC_MARKS[1],NPC_MARKS[0],NPC_MARKS[2])):
            with self.subTest(gender=gender):
                self.start(gender=gender,book=20162024)
                self.queue(spell=TREE_ROOT)
                self.height(delta=15)
                self.assertEqual(self.m.poll(),[])
                space=next(v['payload']for v in reversed(self.sent)if v['type']=='fashion_placement_query')
                self.assertEqual((space['skill_id'],space['position']),(TREE_ROOT,[10020.,20000.,3030.]))
                self.space()
                summoned=self.m.poll()
                tree_group=self.m.groups[TREE_ROOT]
                tree,=tree_group['actors']
                spawn,=[p[12:]for p in summoned if int.from_bytes(p[4:8],'big')==0x58d]
                offset=struct.unpack_from('>I',spawn,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+offset)[0],NPC)
                self.assertIn(build_buff_add(tree,BIRTH,ACTOR,1,0,run_forever=True),summoned)
                self.assertEqual(tree_group['until'],220.)
                permits=self.e.state['buffs'][str(ACTOR)]
                for bid in PERMITS:
                    self.assertIn(build_buff_add(ACTOR,bid,ACTOR,permits[str(bid)]['serial'],60000),summoned)

                self.now+=1.01;self.sample()
                def lean(flow,target=tree):
                    return self.c.handle_request(0x172,selected_cast(LEAN,flow,selected=target))
                bad_target=lean(2,(2<<48)|1234)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in bad_target))
                self.sample(x=10800)
                far=lean(3)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in far))
                self.sample()
                serial=self.e.serial
                with patch.object(self.store,'_commit',side_effect=OSError('Xiangsi write failed')):
                    failed=lean(4)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in failed))
                self.assertEqual(self.e.serial,serial)
                self.assertEqual(tree_group['xiangsi']['marks'],{})
                self.assertEqual(set(permits),set(map(str,PERMITS)))

                accepted=lean(4)
                visual,=[p for p in accepted if int.from_bytes(p[4:8],'big')==0x15f]
                self.assertEqual(accepted_identity(visual)['routine'],0x101)
                own=self.e.state['buffs'][str(ACTOR)]
                self.assertEqual(set(own),{str(POSE)})
                pose=own[str(POSE)];target=tree_group['xiangsi']['marks'][str(marker)]
                self.assertIn(build_buff_add(ACTOR,POSE,tree,pose['serial'],120000,statuses=((12,1),(54,1))),accepted)
                self.assertIn(build_buff_add(tree,marker,ACTOR,target['serial'],80000,statuses=((12,1),)),accepted)
                self.assertEqual(lean(4),[])
                cooldowns=[r for p in accepted if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(1,LEAN,5000,5000),cooldowns)
                self.assertIn(CooldownRow(0,0,1000,1000),cooldowns)
                self.now=181.02
                self.assertIn(build_buff_remove(tree,marker,target['serial']),self.m.poll())
                self.now=220.
                removed=self.m.poll()
                self.assertNotIn(build_buff_remove(ACTOR,POSE,pose['serial']),removed)
                self.assertIn(build_buff_remove(tree,BIRTH,1),removed)
                self.assertIn(build_npc_leave(tree),removed)
                self.assertNotIn(TREE_ROOT,self.m.groups)
                self.assertIn(str(POSE),own)
                self.now=221.02
                self.assertIn(build_buff_remove(ACTOR,POSE,pose['serial']),self.e.poll())
                self.assertNotIn(str(POSE),own)

    def test_zengyou_creates_the_original_room_and_runs_the_solo_seat_and_exit(self):
        from fashion_zengyou import BIRTH, EXIT_MARKER, LEAD, LEAVE, NPC, ROOT as ZENGYOU, SIT, SOLO
        from native_buff_protocol import build_buff_add, build_buff_remove

        for gender,creation in enumerate((401915,401916,401917)):
            with self.subTest(gender=gender):
                self.start(gender=gender,book=2020292)
                self.queue(spell=ZENGYOU)
                self.height(delta=5)
                self.assertEqual(self.m.poll(),[])
                self.space()
                packets=self.m.poll()
                group=self.m.groups[ZENGYOU]
                host,=group['actors']
                self.assertEqual(group['templates'],(NPC,))
                self.assertEqual(group['room'].kind,313)
                self.assertEqual(group['room'].occupants()[:3],[host,0,0])
                self.assertEqual(group['until'],460.)
                self.assertIn(group['room'].sync(),packets)
                self.assertIn(build_buff_add(host,BIRTH,host,1,0,run_forever=True),packets)
                own=self.e.state['buffs'][str(ACTOR)]
                marker=own[str(creation)]
                self.assertEqual(set(own),{str(creation)})
                self.assertIn(build_buff_add(ACTOR,creation,ACTOR,marker['serial'],360000),packets)
                cds=[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(1,ZENGYOU,360000,360000),cds)
                self.assertIn(CooldownRow(0,0,1000,1000),cds)
                def cast(spell,flow,target=0):
                    return self.c.handle_request(0x172,selected_cast(spell,flow,selected=target))
                self.assertEqual(int.from_bytes(cast(SIT,2,host)[0][4:8],'big'),0x17d)
                self.now+=1.01;self.sample()
                self.assertEqual(int.from_bytes(cast(SIT,3,host+1)[0][4:8],'big'),0x17d)
                with patch.object(self.store,'_commit',side_effect=OSError('zengyou seat writer failed')):
                    self.assertEqual(int.from_bytes(cast(SIT,3,host)[0][4:8],'big'),0x17d)
                self.assertEqual(group['room'].owner_slot,0)
                self.assertIs(self.e.state['buffs'][str(ACTOR)][str(creation)],marker)

                seated=cast(SIT,3,host)
                own=self.e.state['buffs'][str(ACTOR)]
                self.assertEqual(set(own),set(map(str,(creation,SOLO,LEAD,EXIT_MARKER))))
                for bid in (SOLO,LEAD,EXIT_MARKER):
                    self.assertIn(build_buff_add(ACTOR,bid,ACTOR,own[str(bid)]['serial'],360000,
                                                 statuses=((54,1),(12,1)) if bid==LEAD else ()),seated)
                self.assertIn(group['room'].sync(),seated)
                self.assertEqual(group['room'].owner_slot,1)
                self.assertIn(SIT,[int.from_bytes(p[12:16],'big') for p in seated if int.from_bytes(p[4:8],'big')==0x15f])
                self.assertEqual(cast(SIT,3,host),[])

                self.now+=1.01;self.sample()
                left=cast(LEAVE,4)
                self.assertEqual(group['room'].owner_slot,0)
                self.assertIn(group['room'].sync(),left)
                self.assertIn(LEAVE,[int.from_bytes(p[12:16],'big') for p in left if int.from_bytes(p[4:8],'big')==0x15f])
                for bid in (SOLO,LEAD,EXIT_MARKER):
                    self.assertIn(build_buff_remove(ACTOR,bid,own[str(bid)]['serial']),left)
                self.assertEqual(set(self.e.state['buffs'][str(ACTOR)]),{str(creation)})
                self.now+=5.01;self.sample()
                cast(SIT,5,host)
                self.assertEqual(group['room'].owner_slot,1)
                reseated={bid:self.e.state['buffs'][str(ACTOR)][str(bid)]['serial']
                          for bid in (SOLO,LEAD,EXIT_MARKER)}
                self.now=460.
                closed=self.m.poll()
                self.assertIn(build_buff_remove(ACTOR,creation,marker['serial']),closed)
                for bid,serial in reseated.items():
                    self.assertIn(build_buff_remove(ACTOR,bid,serial),closed)
                self.assertIn(build_buff_remove(host,BIRTH,1),closed)
                self.assertIn(build_npc_leave(host),closed)
                self.assertNotIn(ZENGYOU,self.m.groups)

    def test_zengyou_guest_invitation_poses_and_both_departures(self):
        import fashion_multi_interact as multi
        from fashion_zengyou import EXIT_MARKER, GUEST_LEAVE, JOIN, LEAVE, ROOT as ZENGYOU, SIT, SOLO
        from native_buff_protocol import build_buff_remove
        from native_raid_team import Registry

        guest_actor = ACTOR + 1
        for main_gender in range(3):
            for guest_gender in range(3):
                with self.subTest(main_gender=main_gender, guest_gender=guest_gender):
                    self.start(gender=main_gender, book=2020292)
                    registry = Registry(clock=lambda: self.now)
                    self.online(registry, self.c, ACTOR, SCENE)
                    guest, update_guest, _ = self.guest(registry, guest_actor, 'e'*32, gender=guest_gender)
                    guest_entry = guest.active[0].entry_skills
                    guest_store = guest.active[2].store
                    guest_summons = guest.fashion_summons
                    self.queue(spell=ZENGYOU)
                    self.height();self.m.poll();self.space();self.m.poll()
                    group = self.m.groups[ZENGYOU]
                    host = group['room'].host

                    def invite(result, slot=2):
                        packet = struct.pack('>IIQQIQQi', 48, multi.INVITE, multi.INVITE, ACTOR,
                                             multi.INVITE, host, guest_actor, slot)
                        self.assertEqual(self.c.handle_request(multi.INVITE, packet),
                                         [multi.invite_reply(guest_actor, result=result)])

                    def guest_cast(spell, flow, selected=0):
                        packet = selected_cast(spell, flow, selected=selected)
                        return guest.handle_request(0x172, packet[:16] + struct.pack('>Q', guest_actor) + packet[24:])

                    def opcodes(packets):
                        return [int.from_bytes(packet[4:8], 'big') for packet in packets]

                    invite(-1)
                    self.assertIn(0x17d, opcodes(guest_cast(JOIN, 2, host)))
                    self.now += 1.01
                    self.sample()
                    self.c.handle_request(0x172, selected_cast(SIT, 2, selected=host))
                    self.assertEqual(group['room'].owner_slot, 1)
                    invite(-1, 1)
                    invite(0)
                    self.assertIn(multi.INVITE_NOTIFY, opcodes(guest_summons.poll()))
                    self.assertTrue(update_guest())
                    if (main_gender, guest_gender) == (0, 1):
                        self.now += 1.01
                        self.sample()
                        self.c.handle_request(0x172, selected_cast(LEAVE, 3))
                        self.now += 5.01
                        self.sample()
                        self.c.handle_request(0x172, selected_cast(SIT, 4, selected=host))
                        self.assertEqual(group['room'].owner_slot, 1)
                        self.assertTrue(update_guest())
                        self.assertIn(0x17d, opcodes(guest_cast(JOIN, 3, host)))
                        self.assertIn(build_npc_leave(host), guest_summons.poll())
                        invite(0)
                        self.assertIn(multi.INVITE_NOTIFY, opcodes(guest_summons.poll()))
                    if main_gender == guest_gender == 0:
                        guest_scope = guest_summons._scope()
                        guest_entry.scope, guest_entry.state = guest_scope, guest_entry.fresh_state(guest_scope)
                        blocked = f'{guest_actor}:category:58'
                        guest_entry.state['windows'][blocked] = self.now + 1
                        self.assertIn(0x17d, opcodes(guest_cast(JOIN, 3, host)))
                        del guest_entry.state['windows'][blocked]
                        with patch.object(guest_store, '_commit', side_effect=OSError('guest seat write failed')):
                            self.assertIn(0x17d, opcodes(guest_cast(JOIN, 3, host)))
                        self.assertEqual(group['room'].occupants()[2], 0)
                        self.assertNotIn('zengyou_pair', group)
                        self.assertIsNone(guest_summons.guest_performance)

                    joined = guest_cast(JOIN, 3, host)
                    self.assertIn(0x15f, opcodes(joined))
                    self.assertEqual(group['room'].occupants()[1:3], [ACTOR, guest_actor])
                    guest_owned = guest_entry.state['buffs'][str(guest_actor)]
                    guest_pose = 401918 + 3 * main_gender + guest_gender
                    host_pose = 401927 + 3 * main_gender + guest_gender
                    self.assertEqual(set(guest_owned), {str(i) for i in (401943, EXIT_MARKER, guest_pose)})
                    self.assertEqual(guest_owned['401943']['until'], self.now + 5)
                    self.assertEqual(guest_owned[str(guest_pose)]['source'], guest_actor)
                    guest_serial = guest_owned[str(guest_pose)]['serial']
                    self.assertIn(0x161, opcodes(self.m.poll()))
                    main_owned = self.e.state['buffs'][str(ACTOR)]
                    self.assertEqual(main_owned[str(host_pose)]['source'], guest_actor)
                    self.assertEqual(main_owned[str(host_pose)]['until'], group['until'])
                    self.assertIn(str(SOLO), main_owned)
                    self.assertNotIn(0x161, opcodes(self.m.poll()))
                    self.now += 1.01
                    self.sample()
                    self.assertTrue(update_guest())
                    self.assertIn(0x17d, opcodes(guest_cast(LEAVE, 4)))
                    if main_gender == guest_gender:
                        left = self.c.handle_request(0x172, selected_cast(LEAVE, 4))
                        self.assertIn(build_buff_remove(ACTOR, host_pose, main_owned[str(host_pose)]['serial']), left)
                        guest_left = guest_summons.poll()
                        self.assertIn(GUEST_LEAVE, [int.from_bytes(p[12:16], 'big') for p in guest_left
                                                   if int.from_bytes(p[4:8], 'big') == 0x15f])
                        self.assertEqual(group['room'].occupants()[1:3], [0, 0])
                    else:
                        guest_left = guest_cast(GUEST_LEAVE, 4)
                        serial = main_owned[str(host_pose)]['serial']
                        self.assertIn(build_buff_remove(ACTOR, host_pose, serial), self.m.poll())
                        self.assertEqual(group['room'].occupants()[1:3], [ACTOR, 0])
                        self.assertIn(str(SOLO), self.e.state['buffs'][str(ACTOR)])
                    self.assertIn(build_buff_remove(guest_actor, guest_pose, guest_serial), guest_left)
                    self.assertIsNone(guest_summons.guest_performance)

    def test_star_stack_commits_only_on_ground_and_replaces_the_original_base_after_cooldown(self):
        from math import inf, radians
        from fashion_star_stack import BASE, BASE_STATUSES, NPC, ROOT as STAR
        from native_buff_protocol import build_buff_add, build_buff_remove

        self.start(book=2020304)
        def begin(flow):
            return self.c.handle_request(0x172,selected_cast(STAR,flow))
        def queue(flow):
            self.assertEqual(begin(flow),[])
            self.assertIsNotNone(self.m.pending)
            self.assertEqual(self.sent[-1]['payload']['points'],[dict(key='star-base',x=10020,y=20000,layer=0)])
        self.sample(battle=2)
        self.assertEqual(int.from_bytes(begin(1)[0][4:8],'big'),0x17d)
        self.sample()
        self.e.scope=self.m._scope()
        self.e.state=self.e.fresh_state(self.e.scope)
        self.e.add_buff(self.e.state,ACTOR,300033,10000,[])
        self.assertEqual(int.from_bytes(begin(1)[0][4:8],'big'),0x17d)
        self.e.state['buffs'].clear()
        queue(2)
        self.height(bad='star-base')
        self.assertEqual(int.from_bytes(self.m.poll()[0][4:8],'big'),0x17d)
        queue(3)
        self.height()
        with patch.object(self.store,'_commit',side_effect=OSError('star base write failed')):
            self.assertEqual(int.from_bytes(self.m.poll()[0][4:8],'big'),0x17d)
        self.assertFalse(self.m.groups)
        self.assertFalse(self.m.cooldowns)
        queue(3)
        self.height(delta=9)
        packets=self.m.poll()
        group=self.m.groups[STAR]
        npc,=group['actors']
        self.assertEqual(group['templates'],(NPC,))
        self.assertEqual((group['until'],group['star_stack']['position']),(inf,(10020,20000,3018)))
        self.assertIn(build_buff_add(npc,BASE,npc,1,0,statuses=BASE_STATUSES,run_forever=True),packets)
        spawn,=[p[12:] for p in packets if int.from_bytes(p[4:8],'big')==0x58d]
        offset=struct.unpack_from('>I',spawn,0x36)[0]-7
        tid,facing=struct.unpack_from('>if',spawn,0x41+offset)
        self.assertEqual(tid,NPC)
        self.assertAlmostEqual(facing,radians(100),places=6)
        cd=[row for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for row in decode_cooldown(p)[1]]
        self.assertEqual(cd,[CooldownRow(1,STAR,5000,5000)])
        self.assertEqual(begin(3),[])
        self.assertEqual(int.from_bytes(begin(4)[0][4:8],'big'),0x17d)
        self.assertFalse(any(message['type']=='fashion_placement_query' for message in self.sent))
        self.now+=5.;self.sample()
        queue(4)
        self.height()
        out=self.m.poll()
        self.assertEqual(out[:2],[build_buff_remove(npc,BASE,1),build_npc_leave(npc)])
        self.assertNotIn(npc,self.m.groups[STAR]['actors'])

    def test_carp_runs_original_point_interaction_for_all_three_body_types(self):
        from fashion_carp import INTERACT, LOCK, OWNER_MARK, PERMIT, ROOT as CARP
        from native_buff_protocol import build_buff_add, build_buff_remove
        from static.world_mobs.world_mob_packets import accepted_identity

        for gender, npc_id, birth, direction, point, behavior in (
                (0, 20161003, 300021, 0., (9747, 19971), 20162024),
                (1, 20161004, 300022, 0., (10234, 20054), 20162023),
                (2, 20161004, 300022, 1.5707963267948966, (9965, 20214), 20162023)):
            with self.subTest(gender=gender):
                self.start(gender=gender, book=20162013)
                self.queue(spell=CARP,direction=direction)
                self.height(delta=9)
                self.assertEqual(self.m.poll(), [])
                space=next(v['payload'] for v in reversed(self.sent) if v['type']=='fashion_placement_query')
                self.assertEqual((space['skill_id'], space['position']), (CARP, [10020.,20000.,3018.]))
                self.space()
                spawned=self.m.poll()
                group=self.m.groups[CARP]
                pond,=group['actors']
                self.assertEqual(group['templates'], (npc_id,))
                self.assertEqual(tuple(map(int,group['carp']['point'])), point)
                self.assertEqual(group['until'], 220.)
                self.assertIn(build_buff_add(pond,birth,pond,1,120000), spawned)
                own=self.e.state['buffs'][str(ACTOR)]
                permit=own[str(PERMIT)]
                owner_mark=own[str(OWNER_MARK)]
                for buff, ms in ((PERMIT,78000),(OWNER_MARK,80000),(300033,10000)):
                    self.assertIn(build_buff_add(ACTOR,buff,ACTOR,own[str(buff)]['serial'],ms),spawned)
                self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x187 for p in spawned))
                cd=[row for p in spawned if int.from_bytes(p[4:8],'big')==0x4269 for row in decode_cooldown(p)[1]]
                self.assertEqual(cd,[CooldownRow(1,CARP,0,0)])

                def use(flow, *, xy=point, layer=0):
                    body=struct.pack('>IIHB8iffQB', INTERACT,INTERACT,flow,4,layer,*xy,1509,0,0,0,0,0.,0.,0,0)
                    packet=struct.pack('>IIQQI',28+len(body),0x172,0x172,ACTOR,0x172)+body
                    return self.c.handle_request(0x172,packet)

                self.assertEqual(int.from_bytes(use(2,xy=(10020,20000))[0][4:8],'big'),0x17d)
                self.assertEqual(int.from_bytes(use(3,layer=1)[0][4:8],'big'),0x17d)
                self.sample(x=11000)
                self.assertEqual(int.from_bytes(use(4)[0][4:8],'big'),0x17d)
                self.sample(battle=2)
                self.assertEqual(int.from_bytes(use(5)[0][4:8],'big'),0x17d)
                self.sample()
                with patch.object(self.store,'_commit',side_effect=OSError('carp write failed')):
                    self.assertEqual(int.from_bytes(use(6)[0][4:8],'big'),0x17d)
                self.assertIs(self.e.state['buffs'][str(ACTOR)][str(PERMIT)],permit)

                accepted=use(6)
                visual,=[p for p in accepted if int.from_bytes(p[4:8],'big')==0x15f]
                self.assertEqual(accepted_identity(visual)['routine'],0x101)
                self.assertEqual(struct.unpack_from('>Q',visual,33)[0],pond)
                self.assertEqual(visual[-15:-10],struct.pack('>BI',59,behavior))
                self.assertIn(build_buff_remove(ACTOR,PERMIT,permit['serial']),accepted)
                own=self.e.state['buffs'][str(ACTOR)]
                self.assertNotIn(str(PERMIT),own)
                if gender==1:
                    lock=own[str(LOCK)]
                    self.assertIn(build_buff_add(ACTOR,LOCK,ACTOR,lock['serial'],41000,
                                                statuses=((12,1),(54,1))),accepted)
                    self.now=141.01
                    self.assertIn(build_buff_remove(ACTOR,LOCK,lock['serial']), self.e.poll())
                else:
                    self.assertNotIn(str(LOCK),own)
                self.assertEqual(use(6),[])
                self.assertEqual(int.from_bytes(use(7)[0][4:8],'big'),0x17d)
                self.now=220.
                removed=self.m.poll()
                self.assertIn(build_buff_remove(ACTOR,OWNER_MARK,owner_mark['serial']),removed)
                self.assertIn(build_buff_remove(pond,birth,1),removed)
                self.assertIn(build_npc_leave(pond),removed)

    def test_carp_replacement_keeps_a_single_live_pond_and_grants_new_f_key(self):
        from fashion_carp import INTERACT, OWNER_MARK, PERMIT, ROOT as CARP
        from native_buff_protocol import build_buff_remove

        self.start(book=20162013)
        self.queue(spell=CARP)
        self.height()
        self.assertEqual(self.m.poll(),[])
        self.space()
        self.m.poll()
        old=self.m.groups[CARP]
        pond,=old['actors']
        own=self.e.state['buffs'][str(ACTOR)]
        old_permit,old_mark,gate=(own[str(b)]['serial'] for b in (PERMIT,OWNER_MARK,300033))

        self.queue(2,spell=CARP,x=10200)
        self.height()
        self.assertEqual(self.m.poll(),[])
        self.space(summon=False)
        self.assertEqual(int.from_bytes(self.m.poll()[0][4:8],'big'),0x17d)
        self.assertIs(self.m.groups[CARP],old)
        self.queue(3,spell=CARP,x=10200)
        self.height()
        self.assertEqual(self.m.poll(),[])
        self.space()
        changed=self.m.poll()
        current=self.m.groups[CARP]
        self.assertNotIn(pond,current['actors'])
        self.assertEqual(changed.count(build_npc_leave(pond)),1)
        self.assertEqual(changed.count(build_buff_remove(ACTOR,PERMIT,old_permit)),1)
        self.assertEqual(changed.count(build_buff_remove(ACTOR,OWNER_MARK,old_mark)),1)
        self.assertEqual(self.e.state['buffs'][str(ACTOR)]['300033']['serial'],gate)
        bad=self.c.handle_request(0x172,selected_cast(INTERACT,4,selected=pond))
        self.assertEqual(int.from_bytes(bad[0][4:8],'big'),0x17d)
        self.now=178.01
        self.sample()
        expired=self.c.handle_request(0x172,selected_cast(INTERACT,5,selected=current['actors'][0]))
        self.assertEqual(int.from_bytes(expired[0][4:8],'big'),0x17d)
        self.assertIs(self.m.groups[CARP],current)

        self.queue(6,spell=CARP)
        self.height()
        self.assertEqual(self.m.poll(),[])
        self.space()
        self.m.poll()
        current=self.m.groups[CARP]
        marker=self.e.state['buffs'][str(ACTOR)][str(PERMIT)]
        def dismiss(serial):
            packet=struct.pack('>IIQQIIIH',38,0x1a4,0x1a4,ACTOR,0x1a4,PERMIT,serial,0)
            return self.c.handle_request(0x1a4,packet)
        self.assertEqual(dismiss(old_permit),[])
        self.assertEqual(dismiss(marker['serial']),[build_buff_remove(ACTOR,PERMIT,marker['serial'])])
        revoked=self.c.handle_request(0x172,selected_cast(INTERACT,7,selected=current['actors'][0]))
        self.assertEqual(int.from_bytes(revoked[0][4:8],'big'),0x17d)
        self.assertIs(self.m.groups[CARP],current)

    def test_xiangsi_despawn_revokes_only_permits_issued_by_that_tree(self):
        from fashion_xiangsi import PERMITS,ROOT as TREE_ROOT
        from native_buff_protocol import build_buff_remove

        self.start(book=20162024)
        self.queue(spell=TREE_ROOT);self.height();self.m.poll();self.space();self.m.poll()
        sender,companion=PERMITS
        old=self.e.state['buffs'][str(ACTOR)]
        old_companion=old[str(companion)]['serial']
        # A separately installed generation must survive the old tree's targeted DeadEvent.
        self.e.add_buff(self.e.state,ACTOR,sender,180000,[],literal_book=True)
        retained=old[str(sender)]['serial']
        packets=self.m.clear_group(TREE_ROOT)
        self.assertIn(build_buff_remove(ACTOR,companion,old_companion),packets)
        self.assertNotIn(str(companion),old)
        self.assertEqual(old[str(sender)]['serial'],retained)

    def test_two_independent_original_single_summons_and_expiry(self):
        self.start(book=1088112,other_book=2490874)
        actors={}
        for spell,tid,buff,ttl,hp in ((20162010,20161002,300020,175000,1),
                                     (20182863,20186024,400691,300000,1000)):
            with self.subTest(spell=spell):
                self.queue(spell=spell)
                self.height(delta=15);self.assertEqual(self.m.poll(),[])
                space=next(v['payload']for v in reversed(self.sent)if v['type']=='fashion_placement_query')
                self.assertEqual((space['skill_id'],space['position']),(spell,[10020.,20000.,3030.]))
                self.space();out=self.m.poll()
                spawn,=[p[12:]for p in out if p[4:8]==b'\0\0\x05\x8d']
                delta=struct.unpack_from('>I',spawn,0x36)[0]-7
                actor,=struct.unpack_from('>Q',spawn,0x2e);actors[spell]=actor
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+delta)[0],tid)
                self.assertEqual(struct.unpack_from('>iii',spawn,0x19),(10020,20000,1515))
                self.assertEqual(struct.unpack_from('>IBii',spawn,0x84+delta),(1,1,hp,hp))
                self.assertEqual(struct.unpack_from('>Q',spawn,0xd5+delta+8)[0],ACTOR)
                from native_buff_protocol import build_buff_add
                self.assertIn(build_buff_add(actor,buff,actor,1,ttl),out)
                self.assertFalse(any(p[4:8]==b'\0\0\x05\x97'for p in out))
                self.assertEqual(self.c.handle_request(0x172,request(spell=spell)),[])
        self.assertEqual(len(set(actors.values())),2)
        self.now=275
        self.assertEqual(self.m.poll(),[build_npc_leave(actors[20162010])])
        self.assertEqual({s:g['actors'] for s,g in self.m.groups.items()},{20182863:(actors[20182863],)})
        cooldowns=[row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns,[CooldownRow(1,20162010,125000,300000),CooldownRow(1,20182863,125000,300000)])
        self.now=400
        self.assertEqual(self.m.poll(),[build_npc_leave(actors[20182863])])
        self.assertEqual(self.m.poll(),[])

    def test_pendant_original_rejection_and_io_error_publish_no_summon_or_cooldown(self):
        self.start(book=1088112)
        disk=self.store.path.read_bytes();state=copy.deepcopy(self.e.state)
        for flow in (1,2):
            self.queue(flow,spell=20162010);self.height();self.assertEqual(self.m.poll(),[])
            self.space(summon=flow==2)
            with patch.object(self.store,'_commit',side_effect=OSError('write failure')) as commit:
                out=self.m.poll()
            self.assertEqual(commit.call_count,flow-1)
            self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))
            self.assertFalse(any(p[4:8]in (b'\0\0\x05\x8d',b'\0\0\x01\x61',b'\0\0\x42\x69')for p in out))
            self.assertEqual(self.m.groups,{})
            self.assertEqual(self.m.cooldowns,{})
            self.assertEqual(self.store.path.read_bytes(),disk)
            self.assertEqual(self.e.state,state)

    def test_interactive_summon_roots_keep_original_actor_and_npc_effects(self):
        from fashion_pendant_resources import SHEYUE,WENXIN,XIANGTA,RUXI
        from native_buff_protocol import build_buff_add,build_buff_remove

        cases=(
            (20162611,SHEYUE,20161010,60000,180000,((400112,57000,False),(400110,0,False)),((400100,60000),(400104,60000))),
            (WENXIN,WENXIN,20161035,300000,360000,((300200,299000,True),),((300201,300000),)),
            (XIANGTA,XIANGTA,20161042,300000,310000,((400261,300000,False),),((400260,300000),(400262,299000))),
            (RUXI,RUXI,20161050,360000,360000,((400280,360000,False),(400291,300000,True)),((400281,299000),(400282,300000))),
        )
        for book,spell,template,lifetime,cooldown,birth,owner in cases:
            with self.subTest(spell=spell):
                self.start(book=book)
                self.queue(spell=spell);self.height();self.assertEqual(self.m.poll(),[]);self.space()
                with patch.object(self.store,'_commit',wraps=self.store._commit) as writer:
                    output=self.m.poll()
                self.assertEqual(writer.call_count,1)
                group=self.m.groups[spell]
                actor,=group['actors']
                self.assertEqual((group['templates'],group['until']),((template,),self.now+lifetime/1000))
                spawn,=[p[12:] for p in output if int.from_bytes(p[4:8],'big')==0x58d]
                delta=struct.unpack_from('>I',spawn,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+delta)[0],template)
                self.assertEqual(struct.unpack_from('>Q',spawn,0xd5+delta+8)[0],ACTOR)
                for serial,(buff,duration,from_owner) in enumerate(birth,1):
                    self.assertIn(build_buff_add(actor,buff,ACTOR if from_owner else actor,serial,duration,
                                                run_forever=duration==0),output)
                owned=self.e.state['buffs'][str(ACTOR)]
                for buff,duration in owner:
                    row=owned[str(buff)]
                    self.assertEqual((row['source'],row['until'],row['literal_book_anchor']),(ACTOR,self.now+duration/1000,spell))
                    self.assertIn(build_buff_add(ACTOR,buff,ACTOR,row['serial'],duration),output)
                self.assertEqual(self.m.cooldowns[(ACTOR,spell)],self.now+cooldown/1000)
                self.assertEqual(self.c.handle_request(0x172,request(spell=spell)),[])
                self.now=group['until']
                cleanup=self.m.poll()
                self.assertIn(build_npc_leave(actor),cleanup)
                for serial,(buff,_,_) in enumerate(birth,1):
                    self.assertIn(build_buff_remove(actor,buff,serial),cleanup)
                self.assertEqual(owned,{})
                self.assertEqual(self.m.poll(),[])

    def test_zhuoji_summons_original_npc_and_reclaims_its_permanent_birth_marker(self):
        from fashion_pendant_resources import ZHUOJI
        from native_buff_protocol import build_buff_add,build_buff_remove

        self.start(book=2490831)
        self.queue(spell=ZHUOJI);self.height();self.assertEqual(self.m.poll(),[]);self.space(summon=False)
        rejected=self.m.poll()
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        self.assertNotIn(ZHUOJI,self.m.groups)
        self.assertNotIn((ACTOR,ZHUOJI),self.m.cooldowns)
        self.queue(spell=ZHUOJI);self.height();self.assertEqual(self.m.poll(),[]);self.space()
        out=self.m.poll()
        group=self.m.groups[ZHUOJI]
        actor,=group['actors']
        self.assertEqual(group['templates'],(20186014,))
        self.assertEqual(group['until'],self.now+60)
        spawn,=[p[12:] for p in out if int.from_bytes(p[4:8],'big')==0x58d]
        offset=struct.unpack_from('>I',spawn,0x36)[0]-7
        self.assertEqual(struct.unpack_from('>i',spawn,0x41+offset)[0],20186014)
        self.assertIn(build_buff_add(actor,400658,actor,1,0,run_forever=True),out)
        self.assertIn(CooldownRow(1,ZHUOJI,15000,15000),
                      [row for p in self.m.sync_cooldown() for row in decode_cooldown(p)[1]])
        self.assertEqual(self.c.handle_request(0x172,request(spell=ZHUOJI)),[])
        self.now=group['until']
        self.assertEqual(self.m.poll(),[build_buff_remove(actor,400658,1),build_npc_leave(actor)])

    def test_zhuoji_reacts_once_at_the_authored_range_and_clears_the_reaction_buff(self):
        from fashion_pendant_resources import ZHUOJI
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=2490831)
        self.queue(spell=ZHUOJI,x=10101)
        self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[ZHUOJI]
        actor,=group['actors']
        self.assertEqual(self.m.poll(),[])
        elevated=dict(self.sample(x=10001),position=[10001,20000,1601,0],
                      physical_position=[10001,20000,3202])
        self.assertTrue(self.terrain.receive(elevated))
        self.assertEqual(self.m.poll(),[])
        self.sample(x=10001)
        self.assertEqual(self.m.poll(),[build_buff_remove(actor,400658,1),
            build_buff_add(actor,400659,actor,2,0,run_forever=True),
            build_cast_visual_probe(20182821,actor,0,routine=0x101,caster_direction=0.)])
        self.assertEqual(self.m.poll(),[])
        self.now=group['until']
        self.assertEqual(self.m.poll(),[build_buff_remove(actor,400659,2),build_npc_leave(actor)])
        self.assertEqual(self.m.poll(),[])

    def test_zhuoji_guest_triggers_and_both_connections_receive_the_same_reaction(self):
        import fashion_zhuoji as chicken
        from native_raid_team import Registry

        self.start(book=2490831)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,ACTOR,SCENE)
        guest,sample_guest,_=self.guest(registry,ACTOR+1,'e'*32)
        late,sample_late,_=self.guest(registry,ACTOR+2,'d'*32)
        self.queue(spell=chicken.ROOT,x=10200)
        self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[chicken.ROOT]
        actor,=group['actors']
        self.assertEqual(self.m.poll(),[])
        guest_packets=guest.fashion_summons.poll()
        self.assertEqual(guest_packets,[group['chicken']['spawn'],chicken.add(actor,chicken.BIRTH)])

        def deliver(coordinator, packets):
            for packet in packets:
                self.assertTrue(coordinator.send_owned_response(coordinator.connection,packet))

        deliver(guest,guest_packets)
        self.assertTrue(sample_guest(position=[10100,20000,1500,0],physical_position=[10100,20000,3000]))
        reaction=[chicken.remove(actor,chicken.BIRTH),chicken.add(actor,chicken.SPENT),chicken.visual(actor,group)]
        for coordinator in (guest,self.c):
            out=coordinator.fashion_summons.poll()
            self.assertEqual(out,reaction)
            deliver(coordinator,out)
            view=registry.zhuoji.views[coordinator.team.lease.token][actor]
            self.assertTrue(view.played)
            self.assertEqual(view.buff,chicken.SPENT)
            self.assertEqual(coordinator.fashion_summons.poll(),[])

        self.now+=5
        self.assertTrue(sample_late(position=[10200,20000,1500,0],physical_position=[10200,20000,3000]))
        self.assertEqual(late.fashion_summons.poll(),[])
        self.assertEqual(self.m.clear_group(chicken.ROOT),[chicken.remove(actor,chicken.SPENT),build_npc_leave(actor)])
        self.assertEqual(guest.fashion_summons.poll(),[chicken.remove(actor,chicken.SPENT),build_npc_leave(actor)])
        self.assertEqual(guest.fashion_summons.poll(),[])

    def test_zhuoji_discards_queued_reaction_when_the_summon_is_cleared(self):
        import fashion_zhuoji as chicken
        from native_raid_team import Registry

        self.start(book=2490831)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,ACTOR,SCENE)
        guest,sample_guest,_=self.guest(registry,ACTOR+1,'e'*32)
        self.queue(spell=chicken.ROOT,x=10200)
        self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        actor,=self.m.groups[chicken.ROOT]['actors']
        for packet in guest.fashion_summons.poll():
            self.assertTrue(guest.send_owned_response(guest.connection,packet))
        self.assertTrue(sample_guest(position=[10100,20000,1500,0],physical_position=[10100,20000,3000]))
        queued=guest.fashion_summons.poll()
        self.assertEqual(len(queued),3)
        leave=[chicken.remove(actor,chicken.BIRTH),build_npc_leave(actor)]
        self.assertEqual(self.m.clear_group(chicken.ROOT),leave)
        with patch('native_local_server.wire') as wire:
            for packet in queued:
                self.assertTrue(guest.send_owned_response(guest.connection,packet))
            wire.assert_not_called()
        self.assertEqual(guest.fashion_summons.poll(),leave)
        self.assertEqual(guest.fashion_summons.poll(),[])

    def test_original_multi_interact_hosts_sync_and_close_each_room(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add,build_buff_remove

        def query(host, actor=ACTOR):
            return struct.pack('>IIQQIQ',36,multi.QUERY,multi.QUERY,actor,multi.QUERY,host)

        cases=((20160029,multi.SWING,1,20161006,180,((400048,180000),(400073,160000)),None),
               (2490807,multi.OPERA,4,20186008,360,((400618,360000),),400622),
               (2020080,multi.BELLS,305,20186090,360,((401389,360000),(401414,500),(401413,500)),401393),
               (2020087,multi.DANCE_MAT,308,20186092,300,((401439,299900),),None))
        start=1780000000
        for book,spell,kind,npc,seconds,births,owner_buff in cases:
            with self.subTest(spell=spell):
                self.start(book=book)
                self.store.wall_clock=lambda:start
                self.queue(spell=spell);self.height();self.assertEqual(self.m.poll(),[])
                self.space(summon=None if spell==multi.DANCE_MAT else True)
                with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                    denied=self.m.poll()
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
                self.assertFalse({multi.INFO_SYNC,0x58d,0x161,0x4269}&{int.from_bytes(p[4:8],'big') for p in denied})
                self.assertNotIn(spell,self.m.groups)
                self.queue(spell=spell);self.height();self.assertEqual(self.m.poll(),[])
                self.space(summon=None if spell==multi.DANCE_MAT else True)
                out=self.m.poll()
                group=self.m.groups[spell]
                host=group['actors'][0]
                expected=tuple(range(npc,npc+7)) if spell==multi.DANCE_MAT else (npc,)
                self.assertEqual((group['templates'],group['until']),(expected,self.now+seconds))
                info,=[p for p in out if int.from_bytes(p[4:8],'big')==multi.INFO_SYNC]
                fields=struct.unpack('>I27Q3i4B',info[12:])
                self.assertEqual(fields,(kind,host,ACTOR,host,*([0]*24),start+seconds,0,start,0,0,0,0))
                for serial,(bid,ms) in enumerate(births,1):
                    self.assertIn(build_buff_add(host,bid,host,serial,ms),out)
                if owner_buff is not None:
                    state=self.e.state['buffs'][str(ACTOR)][str(owner_buff)]
                    self.assertIn(build_buff_add(ACTOR,owner_buff,ACTOR,state['serial'],359000),out)
                reply,=self.c.handle_request(multi.QUERY,query(host))
                self.assertEqual(reply[4:12],struct.pack('>II',multi.QUERY_REPLY,multi.QUERY_REPLY))
                self.assertEqual(reply[12:],bytes(4)+info[12:])
                self.assertEqual(self.c.handle_request(multi.QUERY,query(host+1)),[])
                self.assertEqual(self.c.handle_request(multi.QUERY,query(host,actor=ACTOR+1)),[])
                self.assertEqual(self.c.handle_request(multi.QUERY,query(host)+b'\0'),[])
                self.now=group['until']
                self.assertEqual(self.c.handle_request(multi.QUERY,query(host)),[])
                cleanup=self.m.poll()
                close,=[p for p in cleanup if int.from_bytes(p[4:8],'big')==multi.CLOSE_SYNC]
                self.assertEqual(struct.unpack('>IQQ',close[12:]),(kind,host,ACTOR))
                for serial,(bid,_) in enumerate(births,1):
                    self.assertIn(build_buff_remove(host,bid,serial),cleanup)
                self.assertIn(build_npc_leave(host),cleanup)

    def online(self, registry, coordinator, actor, scene):
        import socket
        from native_raid_team import RaidTeam
        from test_fashion_youyu_peers import member

        left, right = socket.socketpair()
        self.addCleanup(right.close)
        self.addCleanup(left.close)
        coordinator.connection = left
        coordinator.role = dict(actor_id=actor, name=member(actor)['name'])
        coordinator.scene_ready = True
        coordinator.npcs = SimpleNamespace(map_id=10001, scene=scene, clock=lambda: self.now)
        coordinator.team_member = lambda: dict(member(actor), map_id=coordinator.npcs.map_id,
                                               gender=coordinator.profile['_role_gender'])
        coordinator.team = RaidTeam(registry, coordinator, lambda *args, **kwargs: None)

    def guest(self, registry, actor, scene, *, gender=1):
        from tempfile import TemporaryDirectory
        from native_growth_profile import compose_profile
        from native_purchase_store import PurchaseStore

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        storage = PurchaseStore(Path(directory.name)/'guest.json', actor, self.catalog.policies,
                                initial_powers={0: (100, 280), 1: (100, 500)})
        profile = compose_profile(dict(self.profiles[5], _role_gender=gender), storage.state)
        terrain = TerrainBridge(clock=lambda: self.now)
        sent = []
        terrain.bind(sent.append)
        coordinator = create_career_handlers(CORE/'player_speed_candidate.dat',
                                            lambda *args, **kwargs: None, terrain=terrain)[0]
        entry = EntrySkills(actor, profile, clock=lambda: self.now)
        coordinator.active = [SimpleNamespace(entry_skills=entry), object(), SimpleNamespace(store=storage)]
        coordinator.profile = profile
        coordinator.fashion_summons.clock = lambda: self.now
        self.online(registry, coordinator, actor, scene)
        coordinator.social = NativeSocial(coordinator.active[2], coordinator.role,
                                          lambda *args, **kwargs: None, team_registry=registry)
        coordinator.ranking = snapshots_for(storage.path.parent)
        coordinator.achievements = Achievements(coordinator, lambda *args, **kwargs: None)
        coordinator.achievements.entities = ExplorationEntities(coordinator, lambda *args, **kwargs: None)
        terrain.activate(scene, actor, 10001)
        sample = dict(self.sample(), actor=str(actor), scene=scene)
        self.assertTrue(terrain.receive(sample))

        def update(**fields):
            return terrain.receive(dict(sample, **fields))
        return coordinator, update, sent

    def test_original_swing_invitation_and_join_keep_the_two_roles_separate(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry

        self.start(book=20160029)
        self.queue(spell=multi.SWING)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[multi.SWING]
        host = group['room'].host
        registry = Registry(clock=lambda: self.now)

        def request(mid, actor, body):
            return struct.pack('>IIQQI', 28+len(body), mid, mid, actor, mid)+body

        def invite(slot=2, invitee=ACTOR+1, sender=ACTOR, room=host):
            return self.c.handle_request(multi.INVITE,
                request(multi.INVITE, sender, struct.pack('>QQI', room, invitee, slot)))

        def query_for(coordinator, room=host):
            return coordinator.handle_request(multi.QUERY,
                request(multi.QUERY, coordinator.role['actor_id'], struct.pack('>Q', room)))

        def cast(coordinator, spell, flow, selected=host):
            packet = selected_cast(spell, flow, selected=selected)
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(0x172, packet[:16]+struct.pack('>Q', actor)+packet[24:])

        def mids(packets):
            return [int.from_bytes(p[4:8], 'big') for p in packets]

        self.online(registry, self.c, ACTOR, SCENE)
        target, update_target, guest_sent = self.guest(registry, ACTOR+1, 'e'*32)
        unrelated, _, _ = self.guest(registry, ACTOR+2, 'f'*32)
        self.assertEqual(query_for(target), [])
        self.assertIn(0x17d, mids(cast(target, 20162041, 1)))
        self.assertEqual(invite(sender=ACTOR+1), [])
        for invalid in (invite(slot=0), invite(slot=3), invite(room=host+1), invite(invitee=ACTOR)):
            self.assertNotEqual(struct.unpack('>iQ', invalid[0][12:])[0], 0)
        target.npcs.map_id = 10002
        target.team._publish()
        self.assertNotEqual(struct.unpack('>iQ', invite()[0][12:])[0], 0)
        target.npcs.map_id = 10001
        target.team._publish()
        reply, = invite()
        self.assertEqual(struct.unpack('>IIiQ', reply[4:]), (0x7aaa, 0x7aaa, 0, ACTOR+1))
        self.assertEqual(unrelated.fashion_summons.poll(), [])
        self.assertEqual(query_for(target), [])
        self.now += 3
        spawn, born, allow, notice = target.fashion_summons.poll()
        self.assertEqual(spawn, group['room_spawn'])
        self.assertEqual(born, build_buff_add(host, 400048, host, 1, 177000))
        self.assertEqual(allow, build_buff_add(host, 400073, host, 2, 157000))
        self.assertEqual(struct.unpack('>IIQI', notice[4:24]), (0x7aab, 0x7aab, ACTOR, 2))
        self.assertEqual(notice[24:260], group['room'].body())
        self.assertEqual(struct.unpack('>IiiiB', notice[260:]), (10001, 10020, 20000, 1500, 0))
        self.assertEqual(query_for(target), [group['room'].query_reply()])
        self.assertEqual(query_for(unrelated), [])
        self.assertEqual(invite(), [reply])
        self.assertEqual(target.fashion_summons.poll(), [])
        self.assertIn(0x17d, mids(cast(unrelated, 20162041, 1)))
        self.assertIn(0x17d, mids(cast(target, 20162042, 2)))
        self.sample()
        self.assertTrue(update_target())
        self.assertIn(0x15f, mids(cast(self.c, 20162042, 3)))
        self.assertIn(multi.INFO_SYNC, mids(target.fashion_summons.poll()))
        self.assertNotIn(multi.SWING, target.profile.get('_literal_book_skills', ()))
        guest_store = target.active[2].store
        with patch.object(guest_store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(target, 20162041, 3)))
        self.assertEqual(group['room'].occupants()[:3], [host, ACTOR, 0])
        self.assertEqual(self.m.poll(), [])
        out = cast(target, 20162041, 3)
        self.assertIn(0x15f, mids(out))
        self.assertIn(group['room'].sync(), out)
        self.assertEqual(group['room'].occupants()[:3], [host, ACTOR, ACTOR+1])
        self.assertIn(group['room'].sync(), self.m.poll())
        guest_entry = target.active[0].entry_skills
        left = self.e.state['buffs'][str(ACTOR)]['400047']
        right = guest_entry.state['buffs'][str(ACTOR+1)]['400047']
        self.assertEqual((left['source'], right['source']), (host, host))
        self.assertIn(0x15f, mids(cast(target, 20162044, 4, selected=0)))
        self.assertIn(build_buff_remove(host, 400052, right['serial']+2), self.m.poll())
        self.assertEqual(group['room'].occupants()[:3], [host, ACTOR, 0])
        self.assertEqual(self.e.state['buffs'][str(ACTOR)]['400047'], left)
        self.assertIn(0x17d, mids(cast(target, 20162041, 5)))
        self.now += 5
        self.sample()
        self.assertTrue(update_target())
        self.assertEqual(invite(), [reply])
        self.assertEqual(mids(target.fashion_summons.poll()), [multi.INVITE_NOTIFY])
        self.assertIn(0x15f, mids(cast(target, 20162041, 6)))
        self.m.poll()
        self.assertEqual(group['room'].occupants()[:3], [host, ACTOR, ACTOR+1])
        guest_cleanup = target.fashion_summons.clear()
        self.assertEqual(group['room'].occupants()[:3], [host, ACTOR, 0])
        self.assertIn(group['room'].close(), guest_cleanup)
        self.assertIn(build_npc_leave(host), guest_cleanup)
        self.assertIn(group['room'].sync(), self.m.poll())
        self.assertEqual(query_for(target), [])

        self.assertEqual(invite(), [reply])
        late_invite = target.fashion_summons.poll()
        self.assertIn(multi.INVITE_NOTIFY, mids(late_invite))
        self.assertIn(build_buff_add(host, 400051, ACTOR, left['serial']+2, 0, run_forever=True), late_invite)
        self.now += 5
        self.assertTrue(update_target())
        self.assertIn(0x15f, mids(cast(target, 20162041, 7)))
        self.m.poll()
        right = guest_entry.state['buffs'][str(ACTOR+1)]['400047']
        owner_fact = self.sample(facing=(1, 0))['native_facing']
        self.assertTrue(update_target(native_facing=dict(owner_fact, vector=(0, 1),
                                                        physical_vector=(0, 1), unit=(0, 1))))
        previous = [storage.path.read_bytes() for storage in (self.store, guest_store)]
        self.m.clear_group(multi.SWING)
        self.assertEqual(query_for(target), [])
        cleanup = target.fashion_summons.poll()
        self.assertIn(build_buff_remove(ACTOR+1, 400047, right['serial']), cleanup)
        self.assertEqual(cleanup[-2:], [group['room'].close(), build_npc_leave(host)])
        self.assertNotIn('400047', guest_entry.state['buffs'][str(ACTOR+1)])
        self.assertEqual(self.m.poll(), [])
        self.height()
        query = next(m['payload'] for m in reversed(guest_sent) if m['type'] == 'npc_height_query')
        self.assertEqual((query['actor'], query['scene']), (str(ACTOR+1), target.npcs.scene))
        heights = [dict(point, ok=True, wire_z=1500, physical_z=3000, z_factor=2) for point in query['points']]
        self.assertTrue(target.fashion_summons.terrain.receive(dict(query, kind='npc_height_result', points=heights)))
        for controller, actor, end in ((self.m, ACTOR, (10600, 20000)), (target.fashion_summons, ACTOR+1, (10000, 20600))):
            roll, = controller.poll()
            self.assertEqual(struct.unpack_from('>IQ', roll, 12), (1107002, actor))
            self.assertEqual(roll[37], 4)
            self.assertEqual(struct.unpack_from('>BBHB', roll, 52)[:2], (31, 0))
            self.assertEqual(roll[56], 4)
            self.assertEqual(tuple(int.from_bytes(roll[o:o+3], 'big') for o in (87, 90, 93)), (*end, 1500))
        self.assertEqual([storage.path.read_bytes() for storage in (self.store, guest_store)], previous)
        self.assertEqual(target.fashion_summons.poll(), [])
        self.assertEqual(self.m.poll(), [])

    def test_swing_expiry_clears_the_seat_even_when_the_roll_origin_changes(self):
        from fashion_multi_interact import SWING

        self.start(book=20160029)
        self.queue(spell=SWING)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[SWING]
        result = self.c.handle_request(0x172, selected_cast(20162042, selected=group['room'].host))
        self.assertIn(group['room'].sync(), result)
        self.now = group['until']
        self.sample(facing=(1, 0))
        cleanup = self.m.poll()
        self.assertIn(group['room'].close(), cleanup)
        self.assertNotIn('400047', self.e.state['buffs'][str(ACTOR)])
        self.height()
        self.sample(x=10200, facing=(1, 0))
        self.assertEqual(self.m.poll(), [])
        self.assertIsNone(self.m.swing_exit)

    def test_late_drum_view_receives_and_releases_both_playing_poses(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry

        self.start(book=2020021)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update_guest, _ = self.guest(registry, ACTOR + 1, 'e'*32)
        guest_member = guest.team_member
        guest.team_member = lambda: dict(guest_member(), x=10000, y=20000)
        guest.team.refresh_effects()
        self.queue(spell=multi.DRUMS)
        self.height();self.m.poll();self.space();self.m.poll()
        group = self.m.groups[multi.DRUMS]
        host = group['room'].host

        def send(coordinator, mid, *ids):
            data = struct.pack('>' + 'Q'*len(ids), *ids)
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(mid, struct.pack('>IIQQI', 28+len(data), mid, mid, actor, mid) + data)

        def cast(coordinator, spell, flow, selected=0):
            packet = selected_cast(spell, flow, selected=selected)
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(0x172, packet[:16] + struct.pack('>Q', actor) + packet[24:])

        owner_joined = cast(self.c, 20200804, 2, host)
        self.assertIn(group['room'].sync(), owner_joined)
        guest.fashion_summons.poll()
        self.assertEqual(send(guest, multi.APPLY, host), [multi.apply_reply(0)])
        self.assertIn(multi.apply_notify(host, ACTOR + 1), self.m.poll())
        self.assertEqual(send(self.c, multi.AUTHORIZE, host, ACTOR + 1), [multi.authorize_reply(ACTOR + 1, 0)])
        guest.fashion_summons.poll()
        guest_joined = cast(guest, 20200804, 3, host)
        self.assertIn(group['room'].sync(), guest_joined)
        self.assertEqual(group['room'].occupants()[1:3], [ACTOR, ACTOR + 1])
        self.m.poll()

        pose = 400884
        owner_serial = self.e.state['buffs'][str(ACTOR)][str(pose)]['serial']
        guest_serial = guest.active[0].entry_skills.state['buffs'][str(ACTOR+1)][str(pose)]['serial']
        self.now += 2.5
        viewer, _, _ = self.guest(registry, ACTOR + 2, 'f'*32)
        viewer_member = viewer.team_member
        viewer.team_member = lambda: dict(viewer_member(), x=10000, y=20000)
        viewer.team.refresh_effects()
        view = viewer.fashion_summons
        packets = view.poll()
        self.assertIn(group['room'].sync(), packets)
        for actor, serial in ((ACTOR, owner_serial), (ACTOR + 1, guest_serial)):
            add = build_buff_add(actor, pose, host, serial, 33500, statuses=((54, 1), (12, 1)))
            self.assertEqual(packets.count(add), 1)
        self.assertEqual(view.poll(), [])

        removed_guest = build_buff_remove(ACTOR + 1, pose, guest_serial)
        self.assertTrue(update_guest())
        self.assertIn(removed_guest, cast(guest, 20200805, 4))
        self.assertEqual(view.poll().count(removed_guest), 1)
        viewer.team_member = lambda: dict(viewer_member(), x=16000, y=20000)
        viewer.team.refresh_effects()
        removed_owner = build_buff_remove(ACTOR, pose, owner_serial)
        departed = view.poll()
        self.assertIn(group['room'].close(), departed)
        self.assertEqual(departed.count(removed_owner), 1)
        self.assertNotIn(removed_guest, departed)
        self.assertEqual(view.poll(), [])

        self.now += 1.5
        viewer.team_member = lambda: dict(viewer_member(), x=10000, y=20000)
        viewer.team.refresh_effects()
        self.assertIn(build_buff_add(ACTOR, pose, host, owner_serial, 32000, statuses=((54, 1), (12, 1))), view.poll())

        self.sample()
        self.assertIn(removed_owner, cast(self.c, 20200805, 5))
        self.assertEqual(view.poll().count(removed_owner), 1)
        self.now += 1.01
        self.sample()
        cast(self.c, 20200804, 6, host)
        replacement = self.e.state['buffs'][str(ACTOR)][str(pose)]['serial']
        replacement_add = build_buff_add(ACTOR, pose, host, replacement, 36000, statuses=((54, 1), (12, 1)))
        replacement_remove = build_buff_remove(ACTOR, pose, replacement)
        self.assertEqual(view.poll().count(replacement_add), 1)
        viewer.team_member = lambda: dict(viewer_member(), x=16000, y=20000)
        viewer.team.refresh_effects()
        self.assertEqual(view.poll().count(replacement_remove), 1)
        self.assertEqual(view.poll(), [])

        viewer.team_member = lambda: dict(viewer_member(), x=10000, y=20000)
        viewer.team.refresh_effects()
        self.assertIn(replacement_add, view.poll())

        viewer.team_member = lambda: dict(viewer_member(), x=16000, y=20000)
        viewer.team.refresh_effects()
        self.now += 1.01
        self.sample()
        cast(self.c, 20200805, 7)
        self.now += 1.01
        self.sample()
        cast(self.c, 20200804, 8, host)
        latest = self.e.state['buffs'][str(ACTOR)][str(pose)]['serial']
        latest_add = build_buff_add(ACTOR, pose, host, latest, 36000, statuses=((54, 1), (12, 1)))
        outside = view.poll()
        self.assertEqual(outside.count(replacement_remove), 1)
        self.assertNotIn(latest_add, outside)
        viewer.team_member = lambda: dict(viewer_member(), x=10000, y=20000)
        viewer.team.refresh_effects()
        self.assertEqual(view.poll().count(latest_add), 1)

        self.m.clear_group(multi.DRUMS)
        closed = view.poll()
        self.assertEqual(closed.count(build_buff_remove(ACTOR, pose, latest)), 1)
        self.assertNotIn(replacement_remove, closed)
        self.assertNotIn(removed_owner, closed)
        self.assertEqual(view.poll(), [])

    def test_room_application_and_approval_grant_one_real_dance_or_drum_seat(self):
        import fashion_multi_interact as multi
        import fashion_dance_mat as dance
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        cases = ((2020087, multi.DANCE_MAT, 20201312, 20201329, 20201330, 401478, 7, False),
                 (2020087, multi.DANCE_MAT, 20201329, 20201312, 20201314, 401440, 7, False),
                 (2020087, multi.DANCE_MAT, 20201312, 20201329, 20201330, 401478, 7, 'active'),
                 (2020087, multi.DANCE_MAT, 20201312, 20201329, 20201330, 401478, 7, 'outro'),
                 (2020021, multi.DRUMS, 20200804, 20200804, 20200805, 400884, 1, False),
                 (2020021, multi.DRUMS, 20200804, 20200804, 20200805, 400884, 1, 'active'),
                 (2020021, multi.DRUMS, 20200804, 20200804, 20200805, 400884, 1, 'guest_first'),
                 (2020021, multi.DRUMS, 20200804, 20200804, 20200805, 400884, 1, 'guest_expiry'),
                 (2020021, multi.DRUMS, 20200804, 20200804, 20200805, 400884, 1, 'queued_guest_expiry'))
        for book, root, first, second, stop, pose, npc_count, close in cases:
            with self.subTest(root=root, second=second, close=close):
                guest_first = close in ('guest_first', 'guest_expiry', 'queued_guest_expiry')
                self.start(book=book)
                registry = Registry(clock=lambda: self.now)
                self.online(registry, self.c, ACTOR, SCENE)
                guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32)
                remote, _, _ = self.guest(registry, ACTOR+2, 'f'*32)
                member = guest.team_member
                guest.team_member = lambda: dict(member(), x=10000, y=20000)
                guest.team.refresh_effects()

                def mids(packets, mid):
                    return [p for p in packets if int.from_bytes(p[4:8], 'big') == mid]

                def request(coordinator, mid, *ids):
                    data = struct.pack('>'+'Q'*len(ids), *ids)
                    actor = coordinator.role['actor_id']
                    return coordinator.handle_request(mid, struct.pack('>IIQQI', 28+len(data), mid, mid, actor, mid)+data)

                def cast(coordinator, spell, flow, selected):
                    packet = selected_cast(spell, flow, selected=selected)
                    actor = coordinator.role['actor_id']
                    return coordinator.handle_request(0x172, packet[:16]+struct.pack('>Q', actor)+packet[24:])

                self.queue(spell=root)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space(summon=None if root == multi.DANCE_MAT else True)
                self.m.poll()
                group = self.m.groups[root]
                host = group['room'].host
                self.assertEqual(len(group['actors']), npc_count)
                if not guest_first:
                    self.assertTrue(mids(cast(self.c, first, 2, host), 0x15f))
                self.assertEqual(remote.fashion_summons.poll(), [])
                self.assertEqual(request(remote, multi.QUERY, host), [])
                self.assertEqual(struct.unpack('>i', request(remote, multi.APPLY, host)[0][12:]), (-1,))
                surrounding = guest.fashion_summons.poll()
                self.assertEqual(len(mids(surrounding, 0x58d)), npc_count)
                if root == multi.DANCE_MAT:
                    self.assertIn(build_buff_add(group['actors'][1], 401445, ACTOR, 1, 299900), surrounding)
                    self.assertIsNone(guest.fashion_summons.dance_offer)
                self.assertIn(group['room'].sync(), surrounding)
                self.assertEqual(request(guest, multi.QUERY, host), [group['room'].query_reply()])
                self.assertTrue(mids(cast(guest, second, 3, host), 0x17d))
                denied = request(self.c, multi.AUTHORIZE, host, ACTOR+1)[0]
                self.assertEqual(struct.unpack('>iQ', denied[12:]), (-1, ACTOR+1))
                for _ in range(2):
                    reply, = request(guest, multi.APPLY, host)
                    self.assertEqual(struct.unpack('>i', reply[12:]), (0,))
                notice, = mids(self.m.poll(), multi.APPLY_NOTIFY)
                self.assertEqual(struct.unpack('>QQ', notice[12:]), (host, ACTOR+1))
                self.assertEqual(struct.unpack('>iQ', request(guest, multi.AUTHORIZE, host, ACTOR+1)[0][12:]), (-1, ACTOR+1))
                approved, = request(self.c, multi.AUTHORIZE, host, ACTOR+1)
                self.assertEqual(struct.unpack('>iQ', approved[12:]), (0, ACTOR+1))
                self.assertTrue(mids(cast(guest, second, 4, host), 0x17d))
                granted = guest.fashion_summons.poll()
                permission, = mids(granted, multi.AUTHORIZE_NOTIFY)
                self.assertEqual(permission[12:], struct.pack('>Q', ACTOR)+group['room'].body())
                target = host
                if second == dance.START:
                    target = 0
                    offer = guest.fashion_summons.dance_offer
                    self.assertEqual((offer.host, offer.until), (host, self.now+1.2))
                    self.assertIn(build_buff_add(ACTOR+1, dance.OFFER_BUFF, host, offer.serial, 1200), granted)
                    x, y, z = group['stage']['point']
                    self.assertTrue(update(position=[x+201, y, z//2, 0], physical_position=[x+201, y, z]))
                    self.assertTrue(mids(cast(guest, second, 5, 0), 0x17d))
                    self.assertIn(build_buff_remove(ACTOR+1, dance.OFFER_BUFF, offer.serial), guest.fashion_summons.poll())
                    self.assertIsNone(guest.fashion_summons.dance_offer)
                    self.assertTrue(update())
                    guest.fashion_summons.poll()
                    offer = guest.fashion_summons.dance_offer
                    self.now += .95
                    self.assertTrue(update())
                    self.sample()
                    refreshed = guest.fashion_summons.poll()
                    next_offer = guest.fashion_summons.dance_offer
                    self.assertNotEqual(next_offer.serial, offer.serial)
                    self.assertIn(build_buff_remove(ACTOR+1, dance.OFFER_BUFF, offer.serial), refreshed)
                    self.assertIn(build_buff_add(ACTOR+1, dance.OFFER_BUFF, host, next_offer.serial, 1200), refreshed)
                with patch.object(guest.active[2].store, '_commit', side_effect=OSError('write failure')):
                    self.assertTrue(mids(cast(guest, second, 5, target), 0x17d))
                self.assertEqual(group['room'].slot_of(ACTOR+1), 0)
                if second == dance.START:
                    self.assertIs(guest.fashion_summons.dance_offer, next_offer)
                joined = cast(guest, second, 5, target)
                self.assertTrue(mids(joined, 0x15f))
                if second == dance.START:
                    self.assertIn(build_buff_remove(ACTOR+1, dance.OFFER_BUFF, next_offer.serial), joined)
                    self.assertIsNone(guest.fashion_summons.dance_offer)
                if close in ('guest_expiry', 'queued_guest_expiry'):
                    self.now += .6
                    self.sample()
                if guest_first:
                    self.assertTrue(mids(cast(self.c, first, 2, host), 0x15f))
                expected = (ACTOR+1, ACTOR) if first == 20201329 or guest_first else (ACTOR, ACTOR+1)
                self.assertEqual(tuple(group['room'].occupants()[1:3]), expected)
                guest_entry = guest.active[0].entry_skills
                self.assertIn(str(pose), guest_entry.state['buffs'][str(ACTOR+1)])
                guest_pose = guest_entry.state['buffs'][str(ACTOR+1)][str(pose)]
                guest_pose_added = bytes.fromhex(guest_pose['literal_native_add'])
                if close != 'queued_guest_expiry':
                    owner_view = self.m.poll()
                    self.assertEqual(mids(owner_view, multi.INFO_SYNC), [group['room'].sync()])
                    self.assertIn(guest_pose_added, owner_view)
                guest_pose_removed = build_buff_remove(ACTOR+1, pose, guest_pose['serial'])

                if close in ('guest_expiry', 'queued_guest_expiry'):
                    if close == 'guest_expiry':
                        remote_member = remote.team_member
                        remote.team_member = lambda: dict(remote_member(), x=10000, y=20000)
                        remote.team.refresh_effects()
                        self.assertIn(build_buff_add(ACTOR+1, pose, host, guest_pose['serial'], 35400,
                                                     statuses=((54, 1), (12, 1))), remote.fashion_summons.poll())
                    self.now += 35.5
                    guest_entry.poll()
                    self.assertNotIn(str(pose), guest_entry.state['buffs'].get(str(ACTOR+1), {}))
                    self.assertEqual(mids(guest.fashion_summons.poll(), 0x162), [])
                    self.assertEqual(tuple(group['room'].occupants()[1:3]), (0, ACTOR))
                    owner_view = self.m.poll()
                    self.assertEqual(mids(owner_view, multi.INFO_SYNC), [group['room'].sync()])
                    self.assertNotIn(guest_pose_added, owner_view)
                    self.assertEqual(owner_view.count(guest_pose_removed), int(close == 'guest_expiry'))
                    if close == 'queued_guest_expiry':
                        self.assertFalse(set(mids(joined, 0x15f) + mids(joined, 0x161)) & set(owner_view))
                    else:
                        self.assertEqual(remote.fashion_summons.poll().count(guest_pose_removed), 1)
                        self.assertNotIn(guest_pose_removed, remote.fashion_summons.poll())
                    self.assertNotIn(guest_pose_removed, self.m.clear_group(root))
                    continue

                if close in ('active', 'guest_first'):
                    closed = self.m.clear_group(root)
                    self.assertEqual(closed.count(guest_pose_removed), 1)
                    departed = guest.fashion_summons.poll()
                    if root == multi.DRUMS:
                        solo_exit = build_cast_visual_probe(20200805, expected[0], 0, routine=0x101, caster_direction=0.)
                        self.assertEqual(mids(closed, 0x15f), [solo_exit] if expected[0] == ACTOR else [])
                        self.assertEqual(mids(departed, 0x15f), [solo_exit] if expected[0] == ACTOR+1 else [])
                    else:
                        for entry, packets in ((self.e, closed), (guest_entry, departed)):
                            self.assertEqual(mids(packets, 0x15f), [build_cast_visual_probe(
                                20201314, entry.actor, 0, routine=0x101, caster_direction=0.)])
                            active = entry.state['buffs'][str(entry.actor)]
                            for buff in (401477, 1002):
                                effect = active[str(buff)]
                                self.assertEqual(effect['until'], self.now+9.2)
                                self.assertEqual(effect['literal_book_source'], 20201314)
                                self.assertLessEqual(effect['serial'], entry.serial)
                            self.assertFalse({'401440', '401478'} & active.keys())
                    self.assertNotIn(str(pose), guest_entry.state['buffs'][str(ACTOR+1)])
                    self.assertIn(build_npc_leave(host), departed)
                    self.assertEqual(guest.fashion_summons.poll(), [])
                    self.assertNotIn(guest_pose_removed, self.m.poll())
                    continue

                if root == multi.DANCE_MAT:
                    self.assertEqual(build_skill_change(20201330, forget=False, source_type=1) in joined, second == 20201329)
                    self.assertNotIn(build_skill_change(20201319, forget=False, source_type=1), joined)
                    self.assertFalse(any(int.from_bytes(p[24:28], 'big') == 401443 for p in mids(joined, 0x161)))
                    self.assertTrue(mids(cast(guest, 20201319, 6, host), 0x17d))
                    self.now += 2.01
                    self.assertTrue(update())
                left = cast(guest, stop, 7, 0)
                self.assertTrue(mids(left, 0x15f))
                if root == multi.DANCE_MAT:
                    self.assertNotEqual(group['room'].slot_of(ACTOR+1), 0)
                    if close == 'outro':
                        active = guest_entry.state['buffs'][str(ACTOR+1)]
                        finish = active['401477']
                        lock = active['1002']
                        self.m.clear_group(root)
                        departed = guest.fashion_summons.poll()
                        self.assertEqual(mids(departed, 0x15f), [])
                        self.assertIn(build_npc_leave(host), departed)
                        self.assertIs(active['401477'], finish)
                        self.assertIs(active['1002'], lock)
                        self.assertNotIn(str(pose), active)
                        self.now += 9.21
                        expired = guest_entry.poll()
                        self.assertIn(build_buff_remove(ACTOR+1, 401477, finish['serial']), expired)
                        self.assertIn(build_buff_remove(ACTOR+1, 1002, lock['serial']), expired)
                        continue
                    self.now += 9.2
                    guest.fashion_summons.poll()
                self.assertEqual(group['room'].slot_of(ACTOR+1), 0)
                self.assertNotEqual(group['room'].slot_of(ACTOR), 0)
                self.assertNotIn(str(pose), guest_entry.state['buffs'][str(ACTOR+1)])
                if root == multi.DANCE_MAT:
                    watched_buffs = (401440 if first == 20201312 else 401478,)
                else:
                    watched_buffs = (400884, 1002)
                owner_rows = self.e.state['buffs'][str(ACTOR)]
                watched = sorted(build_buff_remove(ACTOR, buff, owner_rows[str(buff)]['serial'])
                                 for buff in watched_buffs)
                self.m.clear_group(root)
                self.assertEqual(guest.fashion_summons.poll(),
                                 [*watched, group['room'].close(),
                                  *(build_npc_leave(i) for i in reversed(group['actors']))])

    def test_opera_and_bells_close_play_the_original_exit_for_waiting_and_solo_roles(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe

        cases = ((2490807, multi.OPERA, 0, 20182792, 20182796, 400619),
                 (2490807, multi.OPERA, 0, 20182794, 20182796, 400629),
                 (2020080, multi.BELLS, 1, 20201288, 20201293, 401390),
                 (2020080, multi.BELLS, 1, 20201291, 20201293, 401394))
        for book, root, gender, join, leave, pose in cases:
            with self.subTest(root=root, join=join):
                self.start(book=book, gender=gender)
                self.queue(spell=root)
                self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                group = self.m.groups[root]
                host = group['room'].host
                self.now += .6
                self.sample()
                self.c.handle_request(0x172, selected_cast(join, selected=host))
                self.assertNotEqual(group['room'].owner_slot, 0)
                owned = self.e.state['buffs'][str(ACTOR)]
                remove = build_buff_remove(ACTOR, pose, owned[str(pose)]['serial'])
                exit_action = build_cast_visual_probe(leave, ACTOR, 0, routine=0x101, caster_direction=0.)
                cleanup = self.m.clear_group(root)
                self.assertIn(exit_action, cleanup)
                self.assertIn(remove, cleanup)
                self.assertLess(cleanup.index(exit_action), cleanup.index(build_npc_leave(host)))
                self.assertNotIn(str(pose), owned)
                self.assertEqual(self.m.poll(), [])

    def test_opera_and_bells_invitations_are_bound_to_one_waiting_pose(self):
        import fashion_multi_interact as multi
        from native_raid_team import Registry

        cases = ((2490807, multi.OPERA, 0, 20182792, 20182791, 20182796, 1),
                 (2020080, multi.BELLS, 1, 20201288, 20201289, 20201293, 2))
        for book, root, gender, wait, join, leave, slot in cases:
            with self.subTest(root=root):
                self.start(book=book, gender=gender)
                registry = Registry(clock=lambda: self.now)
                self.online(registry, self.c, ACTOR, SCENE)
                guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32, gender=1)
                self.queue(spell=root)
                self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                group = self.m.groups[root]
                host = group['room'].host
                guest_entry = guest.active[0].entry_skills

                def invite(result, destination=slot):
                    request = struct.pack('>IIQQIQQi', 48, multi.INVITE, multi.INVITE, ACTOR,
                                          multi.INVITE, host, ACTOR+1, destination)
                    self.assertEqual(self.c.handle_request(multi.INVITE, request), [multi.invite_reply(ACTOR+1, result=result)])

                invite(-1)
                self.now += .6
                self.sample()
                self.c.handle_request(0x172, selected_cast(wait, 2, selected=host))
                self.assertEqual(group['room'].slot_of(ACTOR), 3-slot)
                self.sample(battle=2)
                invite(-1)
                self.sample()
                invite(-1, 3-slot)
                invite(-1, -1)
                if root == multi.OPERA:
                    guest.profile['_role_gender'] = gender
                    guest.team._publish()
                    invite(-1)
                    guest.profile['_role_gender'] = 1
                    guest.team._publish()

                guest_scope = guest.fashion_summons._scope()
                guest_entry.scope, guest_entry.state = guest_scope, guest_entry.fresh_state(guest_scope)
                blocked = f'{ACTOR+1}:category:103'
                guest_entry.state['windows'][blocked] = self.now + 1
                invite(0)
                self.assertEqual(guest.fashion_summons.poll(), [])
                del guest_entry.state['windows'][blocked]
                invite(0)
                notice = guest.fashion_summons.poll()
                self.assertIn(multi.INVITE_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in notice])
                self.assertTrue(update())
                cast = selected_cast(join, 7, selected=host)
                cast = cast[:16] + struct.pack('>Q', ACTOR+1) + cast[24:]
                guest_entry.state['windows'][blocked] = self.now + 1
                denied = guest.handle_request(0x172, cast)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                del guest_entry.state['windows'][blocked]

                self.c.handle_request(0x172, selected_cast(leave, 3))
                self.assertEqual(group['room'].slot_of(ACTOR), 0)
                self.now += 2
                self.sample()
                self.c.handle_request(0x172, selected_cast(wait, 4, selected=host))
                self.assertEqual(group['room'].slot_of(ACTOR), 3-slot)
                self.assertTrue(update())
                cast = selected_cast(join, 8, selected=host)
                cast = cast[:16] + struct.pack('>Q', ACTOR+1) + cast[24:]
                denied = guest.handle_request(0x172, cast)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.assertEqual(group['room'].slot_of(ACTOR+1), 0)
                self.assertIn(build_npc_leave(host), guest.fashion_summons.poll())
                self.assertEqual(guest.fashion_summons.poll(), [])
                invite(0)
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == multi.INVITE_NOTIFY
                                    for p in guest.fashion_summons.poll()))

    def test_original_opera_and_bells_wait_then_perform_across_two_connections(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        cases = ((2490807, multi.OPERA, 0, 1, 2, 20182792, 20182791, 20182793, 20182796, 400619, 400629, 400620, 88000, 0, False),
                 (2490807, multi.OPERA, 1, 0, 1, 20182791, 20182792, 20182793, 20182796, 400619, 400629, 400620, 88000, 0, True),
                 (2490807, multi.OPERA, 0, 2, 2, 20182792, 20182791, 20182793, 20182796, 400619, 400629, 400620, 56200, 20182811, False),
                 (2020080, multi.BELLS, 1, 1, 1, 20201288, 20201289, 20201290, 20201293, 401390, 401394, 401413, 117000, 0, False),
                 (2020080, multi.BELLS, 1, 1, 1, 20201288, 20201289, 20201290, 20201293, 401390, 401394, 401413, 117000, 0, True))
        for book, root, gender, guest_gender, first_slot, first, second, song, leave, wait, pose, marker, duration, override, close in cases:
            with self.subTest(root=root, first_slot=first_slot, guest_gender=guest_gender, close=close):
                self.start(book=book, gender=gender)
                self.queue(spell=root)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                self.m.poll()
                group = self.m.groups[root]
                host = group['room'].host
                self.now += .6
                registry = Registry(clock=lambda: self.now)
                self.online(registry, self.c, ACTOR, SCENE)
                guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32, gender=guest_gender)
                guest_entry = guest.active[0].entry_skills

                def cast(c, spell, flow, selected=host):
                    raw = selected_cast(spell, flow, selected=selected)
                    return c.handle_request(0x172, raw[:16]+struct.pack('>Q', c.role['actor_id'])+raw[24:])

                def of_mid(packets, mid):
                    return [p for p in packets if int.from_bytes(p[4:8], 'big') == mid]

                waiting = cast(self.c, first, 2)
                inviter_store = self.store.path.read_bytes()
                self.assertEqual(group['room'].slot_of(ACTOR), first_slot)
                own = self.e.state['buffs'][str(ACTOR)]
                self.assertIn(build_buff_add(ACTOR, wait, host, own[str(wait)]['serial'], 0,
                                             statuses=((12, 1), (54, 1)), run_forever=True), waiting)
                self.assertNotIn(str(pose), own)
                self.assertTrue(of_mid(cast(guest, second, 3), 0x17d))
                raw = struct.pack('>IIQQIQQI', 48, multi.INVITE, multi.INVITE, ACTOR, multi.INVITE, host, ACTOR+1, 3-first_slot)
                self.assertEqual(struct.unpack('>iQ', self.c.handle_request(multi.INVITE, raw)[0][12:]), (0, ACTOR+1))
                self.assertTrue(of_mid(guest.fashion_summons.poll(), multi.INVITE_NOTIFY))
                with patch.object(guest.active[2].store, '_commit', side_effect=OSError('write failure')):
                    self.assertTrue(of_mid(cast(guest, second, 4), 0x17d))
                self.assertEqual(group['room'].slot_of(ACTOR+1), 0)
                opening = cast(guest, second, 4)
                self.assertEqual(group['room'].slot_of(ACTOR+1), 3-first_slot)
                duet_cast, = [p for p in of_mid(opening, 0x15f) if int.from_bytes(p[12:16], 'big') == song]
                lead = group['room'].occupants()[2 if root == multi.OPERA else 1]
                partner = ACTOR+1 if lead == ACTOR else ACTOR
                self.assertEqual((int.from_bytes(duet_cast[16:24], 'big'), int.from_bytes(duet_cast[33:41], 'big')),
                                 (lead, partner))
                if override:
                    self.assertIn(bytes([59])+struct.pack('>I', override), duet_cast)
                self.assertTrue(any(int.from_bytes(p[24:28], 'big') == marker for p in of_mid(opening, 0x161)))
                self.assertIn(duet_cast, self.m.poll())
                own = self.e.state['buffs'][str(ACTOR)]
                guest_owned = guest_entry.state['buffs'][str(ACTOR+1)]
                self.assertAlmostEqual(own[str(pose)]['until']-self.now, duration/1000)
                self.assertAlmostEqual(guest_owned[str(pose)]['until']-self.now, duration/1000)
                self.assertEqual((own['1080']['source'], guest_owned['1080']['source']), (ACTOR+1, ACTOR))
                self.assertAlmostEqual(guest_owned['1080']['until']-self.now, duration/1000)
                self.assertAlmostEqual(guest_owned['1002']['until']-self.now, 116.2 if root == multi.BELLS else duration/1000)
                self.now += .49
                self.m.poll()
                self.assertIn(str(wait), own)
                self.now += .02
                self.sample()
                self.assertTrue(update())
                self.assertIn(build_buff_remove(ACTOR, wait, own[str(wait)]['serial']), self.m.poll())
                self.assertNotIn(str(wait), own)
                if close:
                    closing = self.m.clear_group(root)
                    departed = guest.fashion_summons.poll()
                    for actor, packets in ((ACTOR, closing), (ACTOR+1, departed)):
                        expected = build_cast_visual_probe(leave, actor, 0, routine=0x101, caster_direction=0.)
                        self.assertEqual(of_mid(packets, 0x15f), [expected])
                        self.assertIn(build_npc_leave(host), packets)
                    self.assertNotIn(str(pose), own)
                    self.assertNotIn(str(pose), guest_owned)
                    self.assertEqual(guest.fashion_summons.poll(), [])
                    continue
                self.assertTrue(of_mid(cast(guest, leave, 5, selected=0), 0x15f))
                self.m.poll()
                self.assertEqual(group['room'].occupants()[1:3], [0, 0])
                self.assertNotIn(str(pose), self.e.state['buffs'][str(ACTOR)])
                self.assertNotIn(str(pose), guest_entry.state['buffs'][str(ACTOR+1)])
                self.assertEqual(self.store.path.read_bytes(), inviter_store)

    def test_original_solo_performances_fill_and_release_the_owned_slot(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        cases=((0,2490807,multi.OPERA,20182794,20182796,400629,400620,115000,115010,0),
               (1,2490807,multi.OPERA,20182794,20182796,400629,400620,72000,72000,20182814),
               (2,2490807,multi.OPERA,20182794,20182796,400629,400620,42000,42000,20182815),
               (1,2020080,multi.BELLS,20201291,20201293,401394,401414,117000,116200,0))
        for gender,book,root,action,leave,active,busy,ms,lock_ms,behavior in cases:
            with self.subTest(gender=gender,root=root):
                self.start(gender,book=book)
                self.queue(spell=root);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                group=self.m.groups[root]
                host,=group['actors']
                raw=selected_cast(action,selected=host)
                denied=self.c.handle_request(0x172,selected_cast(action,selected=host+1))
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                self.sample(x=15021)
                denied=self.c.handle_request(0x172,raw)
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                self.sample(battle=2)
                denied=self.c.handle_request(0x172,raw)
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                self.sample()
                before=copy.deepcopy(self.e.state)
                with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                    denied=self.c.handle_request(0x172,raw)
                self.assertFalse({0x15f,0x161,multi.INFO_SYNC}&{int.from_bytes(p[4:8],'big') for p in denied})
                self.assertEqual((self.e.state,group['room'].owner_slot),(before,0))
                out=self.c.handle_request(0x172,raw)
                base=build_cast_visual_probe(action,ACTOR,2,routine=0x101,caster_direction=0.,target=host)
                self.assertIn(with_behavior(base,behavior) if behavior else base,out)
                info,=[p[12:] for p in out if int.from_bytes(p[4:8],'big')==multi.INFO_SYNC]
                self.assertEqual(struct.unpack_from('>4Q',info,20),(host,0,0,ACTOR))
                self.assertEqual(struct.unpack_from('>i',info,224)[0],1)
                owner=self.e.state['buffs'][str(ACTOR)]
                actor_serial,lock_serial=owner[str(active)]['serial'],owner['1002']['serial']
                self.assertIn(build_buff_add(ACTOR,active,ACTOR,actor_serial,ms,statuses=((54,1),)),out)
                self.assertIn(build_buff_add(ACTOR,1002,ACTOR,lock_serial,lock_ms,statuses=((12,1),)),out)
                (actual_busy,host_serial),=group['performance']['host_buffs']
                self.assertEqual(actual_busy,busy)
                self.assertIn(build_buff_add(host,busy,ACTOR,host_serial,ms),out)
                if root==multi.BELLS:
                    self.assertIn(build_buff_remove(host,busy,2),out)
                self.assertEqual(self.c.handle_request(0x172,raw),[])
                denied=self.c.handle_request(0x172,selected_cast(action,flow=3,selected=host))
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                if gender==2:
                    self.now+=ms/1000
                    cleanup=self.m.poll()
                else:
                    leave_request=selected_cast(leave,flow=4,selected=host)
                    with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                        denied=self.c.handle_request(0x172,leave_request)
                    self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                    self.assertEqual(group['room'].owner_slot,3)
                    cleanup=self.c.handle_request(0x172,leave_request)
                    self.assertIn(build_cast_visual_probe(leave,ACTOR,4,routine=0x101,caster_direction=0.),cleanup)
                self.assertEqual(group['room'].owner_slot,0)
                self.assertNotIn('performance',group)
                self.assertIn(build_buff_remove(ACTOR,active,actor_serial),cleanup)
                self.assertIn(build_buff_remove(ACTOR,1002,lock_serial),cleanup)
                self.assertIn(build_buff_remove(host,busy,host_serial),cleanup)
                self.assertIn(group['room'].sync(),cleanup)
                self.assertNotIn(build_npc_leave(host),cleanup)

    def test_swing_uses_original_seats_and_releases_only_the_bound_side(self):
        import fashion_multi_interact as multi
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe

        for spell,slot,weapon,side in ((20162042,1,400050,400051),(20162041,2,400080,400052)):
            with self.subTest(slot=slot):
                self.start(book=20160029)
                self.queue(spell=multi.SWING);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                group=self.m.groups[multi.SWING]
                host,=group['actors']
                raw=selected_cast(spell,selected=host)
                out=self.c.handle_request(0x172,raw)
                self.assertIn(build_cast_visual_probe(spell,ACTOR,2,routine=0x101,caster_direction=0.,target=host),out)
                info,=[p[12:] for p in out if int.from_bytes(p[4:8],'big')==multi.INFO_SYNC]
                expected=[host,0,0]
                expected[slot]=ACTOR
                self.assertEqual(struct.unpack_from('>3Q',info,20),tuple(expected))
                owner=self.e.state['buffs'][str(ACTOR)]
                pose=owner['400047']['serial']
                self.assertIn(build_buff_add(ACTOR,400047,host,pose,180000,statuses=((12,1),(54,1))),out)
                self.assertIn(build_buff_add(ACTOR,weapon,host,owner[str(weapon)]['serial'],0,run_forever=True),out)
                (bid,serial),=group['performance']['host_buffs']
                self.assertEqual(bid,side)
                self.assertIn(build_buff_add(host,side,ACTOR,serial,0,run_forever=True),out)
                self.assertIn(CooldownRow(1,spell,5000,5000),
                              [r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]])
                other=20162042 if slot==2 else 20162041
                denied=self.c.handle_request(0x172,selected_cast(other,flow=3,selected=host))
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                leave=selected_cast(20162044,flow=4,selected=host)
                with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                    denied=self.c.handle_request(0x172,leave)
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                self.assertEqual(group['room'].owner_slot,slot)
                out=self.c.handle_request(0x172,leave)
                self.assertIn(build_buff_remove(host,side,serial),out)
                self.assertIn(build_buff_remove(ACTOR,400047,pose),out)
                self.assertIn(build_buff_remove(ACTOR,weapon,owner[str(weapon)]['serial']),out)
                self.assertIn(build_cast_visual_probe(20162044,ACTOR,4,routine=0x101,caster_direction=0.),out)
                after=self.e.state['buffs'][str(ACTOR)]
                self.assertIn(build_buff_add(ACTOR,400063,ACTOR,after['400063']['serial'],12300,statuses=((25,1),)),out)
                self.assertIn(build_buff_add(ACTOR,1002,ACTOR,after['1002']['serial'],5000,statuses=((12,1),)),out)
                self.assertEqual(group['room'].owner_slot,0)
                self.assertIn(group['room'].sync(),out)
                self.now+=160
                self.sample()
                denied=self.c.handle_request(0x172,selected_cast(other,flow=5,selected=host))
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                self.assertGreater(group['until'],self.now)
                self.assertEqual(group['room'].owner_slot,0)

    def test_drum_room_performs_leaves_and_replaces_the_bound_drum(self):
        from fashion_multi_interact import DRUMS, INFO_SYNC, CLOSE_SYNC
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe

        for end in ('leave','expiry','replace'):
            with self.subTest(end=end):
                self.start(book=2020021)
                self.queue(spell=DRUMS);self.height();self.assertEqual(self.m.poll(),[]);self.space()
                out=self.m.poll()
                group=self.m.groups[DRUMS]
                host,=group['actors']
                self.assertEqual((group['room'].kind,group['templates'],group['until']),(24,(20186051,),self.now+300))
                self.assertIn(build_buff_add(host,400707,host,1,0,run_forever=True),out)
                self.assertIn(CooldownRow(1,DRUMS,30000,30000),
                              [row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]])
                join=selected_cast(20200804,selected=host)
                out=self.c.handle_request(0x172,join)
                state=self.e.state['buffs'][str(ACTOR)]
                pose,lock=state['400884']['serial'],state['1002']['serial']
                hint=state['400912']
                self.assertIn(build_buff_add(ACTOR,400884,host,pose,36000,statuses=((54,1),(12,1))),out)
                self.assertIn(build_buff_add(ACTOR,400912,host,hint['serial'],34000),out)
                self.assertIn(build_buff_add(ACTOR,1002,ACTOR,lock,34000,statuses=((12,1),)),out)
                self.assertIn(build_cast_visual_probe(20200804,ACTOR,2,routine=0x101,caster_direction=0.,target=host),out)
                info,=[p[12:] for p in out if int.from_bytes(p[4:8],'big')==INFO_SYNC]
                self.assertEqual(struct.unpack_from('>2Q',info,20),(host,ACTOR))
                self.assertEqual(group['room'].owner_slot,1)

                if end=='leave':
                    leave=selected_cast(20200805,flow=3)
                    with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                        denied=self.c.handle_request(0x172,leave)
                    self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                    self.assertEqual(group['room'].owner_slot,1)
                    cleanup=self.c.handle_request(0x172,leave)
                    self.assertIn(build_cast_visual_probe(20200805,ACTOR,3,routine=0x101,caster_direction=0.),cleanup)
                    self.assertEqual(self.e.state['buffs'][str(ACTOR)]['400912']['serial'],hint['serial'])
                elif end=='expiry':
                    self.now+=36
                    cleanup=self.m.poll()
                else:
                    self.now+=30;self.sample()
                    self.queue(flow=4,spell=DRUMS);self.height();self.assertEqual(self.m.poll(),[]);self.space()
                    cleanup=self.m.poll()
                    self.assertIn(build_buff_remove(host,400707,1),cleanup)
                    self.assertIn(build_npc_leave(host),cleanup)
                    self.assertTrue(any(int.from_bytes(p[4:8],'big')==CLOSE_SYNC for p in cleanup))
                self.assertEqual(self.m.groups[DRUMS]['room'].owner_slot,0)
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR,400884,pose)),1)
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR,1002,lock)),1)
                active=self.e.state['buffs'][str(ACTOR)]
                self.assertFalse({'400884','1002'}&active.keys())

    def test_mahjong_table_books_both_place_the_original_room(self):
        from fashion_multi_interact import MAHJONG_TABLE
        from native_buff_protocol import build_buff_add, build_buff_remove

        for book in (20200918,20201035):
            with self.subTest(book=book):
                self.start(book=book)
                self.assertIn(MAHJONG_TABLE,self.c.profile['_literal_book_skills'])
                self.queue(spell=MAHJONG_TABLE);self.height()
                self.assertEqual(self.m.poll(),[])
                self.space(summon=None)
                out=self.m.poll()
                group=self.m.groups[MAHJONG_TABLE]
                room=group['room'];host,=group['actors']
                self.assertEqual((room.kind,room.occupants()[:5],room.expires-room.created),
                                 (288,[host,0,0,0,0],1800))
                self.assertIn(room.sync(),out)
                spawn,=(p[12:] for p in out if int.from_bytes(p[4:8],'big')==0x58d)
                delta=struct.unpack_from('>I',spawn,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>iiiB',spawn,0x19),(10020,20000,1500,0))
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+delta)[0],20186066)
                birth=(170417,1299114)
                for serial,buff in enumerate(birth,1):
                    self.assertIn(build_buff_add(host,buff,host,serial,0,run_forever=True),out)
                self.assertEqual(decode_cooldown(out[-1])[1],[CooldownRow(1,MAHJONG_TABLE,180000,180000)])
                self.assertEqual(self.c.handle_request(0x172,request(spell=MAHJONG_TABLE)),[])
                denied=self.c.handle_request(0x172,request(2,spell=MAHJONG_TABLE))
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in denied))

                self.now=group['until']
                self.assertEqual(self.m.poll(),[room.close(),*(
                    build_buff_remove(host,buff,serial) for serial,buff in enumerate(birth,1)),build_npc_leave(host)])
                self.assertNotIn(MAHJONG_TABLE,self.m.groups)

    def test_mahjong_table_checks_map_battle_cylinder_and_commit(self):
        from fashion_multi_interact import MAHJONG_TABLE

        self.start(book=20201035)
        self.c.npcs.map_id=99999
        self.terrain.activate(SCENE,ACTOR,99999);self.sample(map_id=99999)
        denied=self.c.handle_request(0x172,request(spell=MAHJONG_TABLE))
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in denied))
        self.assertFalse(any(p['type']!='npc_scene_context' for p in self.sent))
        self.c.npcs.map_id=10001
        self.terrain.activate(SCENE,ACTOR,10001);self.sample(battle=2)
        denied=self.c.handle_request(0x172,request(spell=MAHJONG_TABLE))
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in denied))
        self.assertFalse(any(p['type']!='npc_scene_context' for p in self.sent))
        self.sample()
        denied=self.c.handle_request(0x172,request(spell=MAHJONG_TABLE,x=10701))
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in denied))
        self.assertFalse(any(p['type']!='npc_scene_context' for p in self.sent))
        for allowed in (False,True):
            self.queue(spell=MAHJONG_TABLE);self.height()
            self.assertEqual(self.m.poll(),[])
            self.space(cylinder=allowed,summon=None)
            with patch.object(self.store,'_commit',side_effect=OSError('test unavailable')) as write:
                denied=self.m.poll()
            self.assertEqual(write.call_count,int(allowed))
            self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d' for p in denied))
            self.assertFalse(self.m.groups)
            self.assertFalse(self.m.cooldowns)
        self.queue(spell=MAHJONG_TABLE);self.height()
        self.assertEqual(self.m.poll(),[])
        self.space(summon=None);self.m.poll()
        self.assertIn(MAHJONG_TABLE,self.m.groups)

    def test_moon_sphere_observation_uses_original_pose_and_independent_room_lifetime(self):
        from fashion_multi_interact import MOON_SPHERE
        from fashion_multi_performance import MOON_LEAVE, MOON_OBSERVE, MOON_POSE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        cases = ((0, 20000, 'leave'), (1, 18967, 'expiry'), (2, 16000, 'close'))
        for gender, lock_ms, end in cases:
            with self.subTest(gender=gender, end=end):
                self.start(gender=gender, book=2020079)
                self.queue(spell=MOON_SPHERE)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                spawned = self.m.poll()
                group = self.m.groups[MOON_SPHERE]
                host, = group['actors']
                self.assertEqual((group['room'].kind, group['templates'], group['until']), (304, (20186089,), 400))
                for serial, buff in enumerate((400707, 401386), 1):
                    self.assertIn(build_buff_add(host, buff, host, serial, 0, run_forever=True), spawned)

                if end == 'close':
                    self.now = 390
                self.sample(x=9400)
                join = selected_cast(MOON_OBSERVE, selected=host)
                denied = self.c.handle_request(0x172, join)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.sample()
                joined = self.c.handle_request(0x172, join)
                self.assertIn(build_cast_visual_probe(MOON_OBSERVE, ACTOR, 2, routine=0x101,
                                                      caster_direction=0., target=host), joined)
                self.assertEqual(group['room'].owner_slot, 1)
                owned = self.e.state['buffs'][str(ACTOR)]
                pose, lock = owned[str(MOON_POSE)]['serial'], owned['1002']['serial']
                (effect, effect_serial), = group['performance']['host_buffs']
                self.assertEqual(effect, 401385)
                self.assertIn(build_buff_add(host, effect, ACTOR, effect_serial, 30000), joined)
                self.assertIn(build_buff_add(ACTOR, MOON_POSE, host, pose, 30000, statuses=((54, 1), (12, 1))), joined)
                self.assertIn(build_buff_add(ACTOR, 1002, ACTOR, lock, lock_ms, statuses=((12, 1),)), joined)
                self.assertIn(CooldownRow(1, MOON_OBSERVE, 35000, 35000),
                              [row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]])

                if end == 'leave':
                    leave = selected_cast(MOON_LEAVE, flow=3)
                    with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
                        denied = self.c.handle_request(0x172, leave)
                    self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                    self.assertEqual(group['room'].owner_slot, 1)
                    cleanup = self.c.handle_request(0x172, leave)
                    self.assertIn(build_cast_visual_probe(MOON_LEAVE, ACTOR, 3, routine=0x101,
                                                          caster_direction=0.), cleanup)
                else:
                    self.now = 400 if end == 'close' else 130
                    cleanup = self.m.poll()
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR, MOON_POSE, pose)), 1)
                self.assertIn(build_buff_remove(ACTOR, 1002, lock), cleanup)
                self.assertIn(build_buff_remove(host, effect, effect_serial), cleanup)
                if end == 'close':
                    self.assertIn(build_cast_visual_probe(MOON_LEAVE, ACTOR, 0, routine=0x101,
                                                          caster_direction=0.), cleanup)
                    self.assertIn(group['room'].close(), cleanup)
                    self.assertIn(build_npc_leave(host), cleanup)
                    self.assertNotIn(MOON_SPHERE, self.m.groups)
                else:
                    self.assertIn(group['room'].sync(), cleanup)
                    self.assertEqual(group['room'].owner_slot, 0)
                    self.assertIs(self.m.groups[MOON_SPHERE], group)
                self.assertEqual(self.m.poll(), [])

    def test_star_sphere_uses_original_room_pose_and_shared_leave(self):
        from fashion_multi_interact import MOON_SPHERE, STAR_SPHERE
        from fashion_multi_performance import MOON_LEAVE, MOON_POSE, STAR_OBSERVE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=2020078, other_book=2020079)
        for flow, root in enumerate((MOON_SPHERE, STAR_SPHERE), 1):
            self.queue(flow=flow, spell=root)
            self.height()
            self.assertEqual(self.m.poll(), [])
            self.space()
            spawned = self.m.poll()
        star = self.m.groups[STAR_SPHERE]
        moon = self.m.groups[MOON_SPHERE]
        host, = star['actors']
        self.assertEqual((star['room'].kind, star['templates'], star['until']), (303, (20186088,), 400))
        for serial, buff in enumerate((400707, 401386), 1):
            self.assertIn(build_buff_add(host, buff, host, serial, 0, run_forever=True), spawned)
        denied = self.c.handle_request(0x172, selected_cast(STAR_OBSERVE, 3, selected=moon['room'].host))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.sample(x=9400)
        denied = self.c.handle_request(0x172, selected_cast(STAR_OBSERVE, 4, selected=host))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.sample()
        joined = self.c.handle_request(0x172, selected_cast(STAR_OBSERVE, 5, selected=host))
        self.assertIn(build_cast_visual_probe(STAR_OBSERVE, ACTOR, 5, routine=0x101,
                                              caster_direction=0., target=host), joined)
        self.assertEqual((star['room'].owner_slot, moon['room'].owner_slot), (1, 0))
        active = self.e.state['buffs'][str(ACTOR)]
        pose, lock = active[str(MOON_POSE)]['serial'], active['1002']['serial']
        (effect, effect_serial), = star['performance']['host_buffs']
        self.assertEqual(effect, 401384)
        self.assertIn(build_buff_add(host, effect, ACTOR, effect_serial, 30000), joined)
        self.assertIn(build_buff_add(ACTOR, MOON_POSE, host, pose, 30000, statuses=((54, 1), (12, 1))), joined)
        self.assertIn(build_buff_add(ACTOR, 1002, ACTOR, lock, 19000, statuses=((12, 1),)), joined)

        leave = selected_cast(MOON_LEAVE, flow=6)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            denied = self.c.handle_request(0x172, leave)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertEqual(star['room'].owner_slot, 1)
        cleanup = self.c.handle_request(0x172, leave)
        self.assertIn(build_cast_visual_probe(MOON_LEAVE, ACTOR, 6, routine=0x101, caster_direction=0.), cleanup)
        self.assertIn(build_buff_remove(ACTOR, MOON_POSE, pose), cleanup)
        self.assertIn(build_buff_remove(ACTOR, 1002, lock), cleanup)
        self.assertIn(build_buff_remove(host, effect, effect_serial), cleanup)
        self.assertEqual((star['room'].owner_slot, moon['room'].owner_slot), (0, 0))
        self.assertIs(self.m.groups[MOON_SPHERE], moon)
        self.now = 400
        self.assertIn(build_npc_leave(host), self.m.poll())

    def test_moon_sphere_guest_observes_after_approval_and_leaves_when_host_closes(self):
        self.sphere_guest_observes(2020079, 20201284, 20201285, 401385)

    def test_star_sphere_guest_observes_after_approval_and_leaves_when_host_closes(self):
        self.sphere_guest_observes(2020078, 20201281, 20201282, 401384)

    def sphere_guest_observes(self, book, root, observe, expected_effect):
        import fashion_multi_interact as multi
        from fashion_multi_performance import MOON_LEAVE, MOON_POSE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=book)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, _, _ = self.guest(registry, ACTOR+1, 'e'*32)
        observer, _, _ = self.guest(registry, ACTOR+2, 'f'*32)
        for nearby in (guest, observer):
            member = nearby.team_member
            nearby.team_member = lambda member=member: dict(member(), x=10000, y=20000)
            nearby.team.refresh_effects()

        self.queue(spell=root)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[root]
        host = group['room'].host
        self.assertIn(group['room'].sync(), guest.fashion_summons.poll())

        def send(coordinator, mid, *ids):
            body = struct.pack('>'+'Q'*len(ids), *ids)
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(mid, struct.pack('>IIQQI', 28+len(body), mid, mid, actor, mid)+body)

        join = selected_cast(observe, selected=host)
        join = join[:16]+struct.pack('>Q', ACTOR+1)+join[24:]
        denied = guest.handle_request(0x172, join)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertEqual(send(guest, multi.APPLY, host), [multi.apply_reply(0)])
        self.assertIn(multi.apply_notify(host, ACTOR+1), self.m.poll())
        self.assertEqual(send(self.c, multi.AUTHORIZE, host, ACTOR+1), [multi.authorize_reply(ACTOR+1, 0)])
        self.assertIn(multi.authorize_notify(group['room']), guest.fashion_summons.poll())
        guest.handle_request(0x172, join)
        self.assertEqual(group['room'].occupants()[1], ACTOR+1)
        performance = guest.fashion_summons.guest_performance.joined
        pose_serial = performance['pose'][1]
        lock_serial = guest.active[0].entry_skills.state['buffs'][str(ACTOR+1)]['1002']['serial']
        (effect, effect_serial), = performance['host_buffs']
        self.assertEqual(effect, expected_effect)

        self.now += 7
        shown = observer.fashion_summons.poll()
        self.assertIn(build_buff_add(host, effect, ACTOR+1, effect_serial, 23000), shown)
        self.assertIn(build_buff_add(ACTOR+1, MOON_POSE, host, pose_serial, 23000,
                                     statuses=((54, 1), (12, 1))), shown)
        self.assertIn(group['room'].sync(), shown)
        self.m.clear_group(root)
        cleanup = guest.fashion_summons.poll()
        self.assertIn(build_cast_visual_probe(MOON_LEAVE, ACTOR+1, 0, routine=0x101,
                                              caster_direction=0.), cleanup)
        self.assertIn(build_buff_remove(ACTOR+1, MOON_POSE, pose_serial), cleanup)
        self.assertIn(build_buff_remove(host, effect, effect_serial), cleanup)
        self.assertIn(build_npc_leave(host), cleanup)
        self.assertEqual(group['room'].slot_of(ACTOR+1), 0)
        self.assertEqual(guest.fashion_summons.poll(), [])
        remote_removals = sorted((build_buff_remove(ACTOR+1, MOON_POSE, pose_serial),
                                  build_buff_remove(ACTOR+1, 1002, lock_serial)))
        self.assertEqual(observer.fashion_summons.poll(),
                         [*remote_removals, group['room'].close(), build_npc_leave(host)])

    def test_moon_bow_owner_can_leave_and_male_pose_keeps_its_last_animation(self):
        from fashion_multi_interact import MOON_BOW
        from fashion_multi_performance import MOON_BOW_EXIT_MARKER, MOON_BOW_JOIN, MOON_BOW_LEAVE, MOON_BOW_POSE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        for gender, pose_ms, lock_ms in ((0, 50000, 50800), (1, 52720, 52720), (2, 52720, 52720)):
            with self.subTest(gender=gender):
                self.start(gender=gender, book=2020136)
                self.queue(spell=MOON_BOW)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                spawned = self.m.poll()
                group = self.m.groups[MOON_BOW]
                host, = group['actors']
                self.assertEqual((group['room'].kind, group['templates'], group['until']), (311, (20186107,), 400))
                self.assertIn(build_buff_add(host, 401730, host, 1, 0, run_forever=True), spawned)
                if gender == 2:
                    self.now = 390
                    self.sample()
                joined = self.c.handle_request(0x172, selected_cast(MOON_BOW_JOIN, selected=host))
                self.assertIn(build_cast_visual_probe(MOON_BOW_JOIN, ACTOR, 2, routine=0x101,
                                                      caster_direction=0., target=host), joined)
                self.assertEqual(group['room'].owner_slot, 1)
                owned = self.e.state['buffs'][str(ACTOR)]
                pose = owned[str(MOON_BOW_POSE)]['serial']
                marker = owned[str(MOON_BOW_EXIT_MARKER)]['serial']
                lock = owned['1002']['serial']
                self.assertIn(build_buff_add(ACTOR, MOON_BOW_POSE, host, pose, pose_ms, statuses=((54, 1), (12, 1))), joined)
                self.assertIn(build_buff_add(ACTOR, MOON_BOW_EXIT_MARKER, host, marker, 0, run_forever=True), joined)
                self.assertIn(build_buff_add(ACTOR, 1002, ACTOR, lock, lock_ms, statuses=((12, 1),)), joined)
                if gender == 0:
                    self.now = 150.1
                    self.assertEqual(self.m.poll(), [])
                    self.assertEqual(group['room'].owner_slot, 1)
                    self.now = 150.81
                    cleanup = self.m.poll()
                elif gender == 1:
                    self.now = 117
                    self.sample()
                    cleanup = self.c.handle_request(0x172, selected_cast(MOON_BOW_LEAVE, flow=3))
                    self.assertIn(build_cast_visual_probe(MOON_BOW_LEAVE, ACTOR, 3, routine=0x101,
                                                          caster_direction=0.), cleanup)
                else:
                    self.now = 400
                    cleanup = self.m.poll()
                    self.assertIn(build_cast_visual_probe(MOON_BOW_LEAVE, ACTOR, 0, routine=0x101,
                                                          caster_direction=0.), cleanup)
                    self.assertIn(group['room'].close(), cleanup)
                    self.assertIn(build_npc_leave(host), cleanup)
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR, MOON_BOW_POSE, pose)), 1)
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR, MOON_BOW_EXIT_MARKER, marker)), 1)
                self.assertEqual(cleanup.count(build_buff_remove(ACTOR, 1002, lock)), 1)
                if gender != 2:
                    self.assertEqual(group['room'].owner_slot, 0)
                    self.assertIn(group['room'].sync(), cleanup)
                self.assertEqual(self.m.poll(), [])

    def test_moon_bow_public_entry_enforces_range_and_timed_guest_leave(self):
        import fashion_multi_interact as multi
        from fashion_multi_performance import MOON_BOW_EXIT_MARKER, MOON_BOW_JOIN, MOON_BOW_LEAVE
        from native_buff_protocol import build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=2020136)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32, gender=0)
        member = guest.team_member
        guest.team_member = lambda: dict(member(), x=10000, y=20000)
        guest.team.refresh_effects()
        self.queue(spell=multi.MOON_BOW)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[multi.MOON_BOW]
        host = group['room'].host

        def action(spell, flow, target=host):
            packet = selected_cast(spell, flow, selected=target)
            return guest.handle_request(0x172, packet[:16]+struct.pack('>Q', ACTOR+1)+packet[24:])

        def rejected(out):
            self.assertEqual(int.from_bytes(out[0][4:8], 'big'), 0x17d)

        rejected(action(MOON_BOW_JOIN, 2))
        self.assertIn(group['room'].sync(), guest.fashion_summons.poll())
        self.assertTrue(update(position=[9769,20000,1500,0],physical_position=[9769,20000,3000]))
        rejected(action(MOON_BOW_JOIN, 2))
        self.assertTrue(update(position=[9770,20000,1500,0],physical_position=[9770,20000,3000]))
        with patch.object(guest.active[2].store, '_commit', side_effect=OSError('write failure')):
            rejected(action(MOON_BOW_JOIN, 2))
        self.assertEqual(group['room'].occupants()[1], 0)
        joined = action(MOON_BOW_JOIN, 2)
        self.assertIn(build_cast_visual_probe(MOON_BOW_JOIN, ACTOR+1, 2, routine=0x101,
                                              caster_direction=0., target=host), joined)
        self.assertEqual(group['room'].occupants()[1], ACTOR+1)
        self.assertIn(group['room'].sync(), self.m.poll())
        self.sample()
        rejected(self.c.handle_request(0x172, selected_cast(MOON_BOW_JOIN, selected=host)))
        self.now = 109.66
        self.assertTrue(update())
        rejected(action(MOON_BOW_LEAVE, 3, 0))
        self.now = 109.68
        self.assertTrue(update())
        left = action(MOON_BOW_LEAVE, 3, 0)
        self.assertIn(build_cast_visual_probe(MOON_BOW_LEAVE, ACTOR+1, 3, routine=0x101,
                                              caster_direction=0.), left)
        self.assertEqual(group['room'].occupants()[1], 0)
        self.now += 1.01
        self.assertTrue(update())
        self.assertIn(build_cast_visual_probe(MOON_BOW_JOIN, ACTOR+1, 4, routine=0x101,
                                              caster_direction=0., target=host), action(MOON_BOW_JOIN, 4))
        exit_marker = guest.fashion_summons.guest_performance.joined['exit_pose'][1]
        self.m.clear_group(multi.MOON_BOW)
        cleanup = guest.fashion_summons.poll()
        self.assertIn(build_cast_visual_probe(MOON_BOW_LEAVE, ACTOR+1, 0, routine=0x101,
                                              caster_direction=0.), cleanup)
        self.assertIn(build_buff_remove(ACTOR+1, MOON_BOW_EXIT_MARKER, exit_marker), cleanup)
        self.assertIn(build_npc_leave(host), cleanup)
        self.assertEqual(guest.fashion_summons.poll(), [])

    def test_moon_pavilion_three_public_seats_release_and_room_expiry(self):
        from fashion_multi_interact import MOON_PAVILION
        from fashion_multi_performance import MOON_PAVILION_LEAVE
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_raid_team import Registry

        self.start(book=2020336)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,ACTOR,SCENE)
        first,first_sample,_=self.guest(registry,ACTOR+1,'e'*32)
        third,third_sample,_=self.guest(registry,ACTOR+2,'f'*32)
        for guest in (first,third):
            member=guest.team_member
            guest.team_member=lambda member=member:dict(member(),x=10000,y=20000)
            guest.team.refresh_effects()

        self.queue(spell=MOON_PAVILION);self.height()
        self.assertEqual(self.m.poll(),[])
        self.space();opened=self.m.poll()
        group=self.m.groups[MOON_PAVILION]
        host=group['room'].host
        self.assertEqual((group['room'].kind,group['until']),(326,400.))
        self.assertIn(build_buff_add(host,402235,host,1,0,run_forever=True),opened)
        self.assertIn(group['room'].sync(),opened)

        def action(client,actor,spell,flow,target=host):
            raw=selected_cast(spell,flow,selected=target)
            return client.handle_request(0x172,raw[:16]+struct.pack('>Q',actor)+raw[24:])

        def assert_denied(packets):
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets))

        assert_denied(action(first,ACTOR+1,20201798,2))
        for guest in (first,third):self.assertIn(group['room'].sync(),guest.fashion_summons.poll())
        self.assertTrue(first_sample(position=[9519,20000,1500,0],physical_position=[9519,20000,3000]))
        assert_denied(action(first,ACTOR+1,20201798,2))
        self.assertTrue(first_sample(position=[9520,20000,1500,0],physical_position=[9520,20000,3000]))
        with patch.object(first.active[2].store,'_commit',side_effect=OSError('write failure')):
            assert_denied(action(first,ACTOR+1,20201798,2))
        self.assertEqual(tuple(group['room'].occupants()[1:4]),(0,0,0))
        occupied=[]
        for i,client,actor in ((0,first,ACTOR+1),(1,self.c,ACTOR),(2,third,ACTOR+2)):
            result=action(client,actor,20201798+i,3+i)
            row=client.active[0].entry_skills.state['buffs'][str(actor)][str(402217+i)]
            self.assertIn(build_buff_add(actor,402217+i,host,row['serial'],0,
                                        statuses=((54,1),(12,1)),run_forever=True),result)
            occupied.append(row)
            if i==0:assert_denied(action(third,ACTOR+2,20201798,3))
        self.assertEqual(tuple(group['room'].occupants()[1:4]),(ACTOR+1,ACTOR,ACTOR+2))
        left=action(first,ACTOR+1,MOON_PAVILION_LEAVE,7,0)
        self.assertIn(build_buff_remove(ACTOR+1,402217,occupied[0]['serial']),left)
        self.assertEqual(tuple(group['room'].occupants()[1:4]),(0,ACTOR,ACTOR+2))

        self.now=400.01
        self.sample();self.assertTrue(third_sample())
        self.assertIn(build_npc_leave(host),self.m.poll())
        closed=third.fashion_summons.poll()
        self.assertIn(build_buff_remove(ACTOR+2,402219,occupied[2]['serial']),closed)
        self.assertIn(build_npc_leave(host),closed)
        self.assertNotIn('402218',self.e.state['buffs'][str(ACTOR)])
        self.assertNotIn(MOON_PAVILION,self.m.groups)

    def test_small_ensemble_five_seats_use_their_own_songs_and_leave(self):
        import fashion_small_ensemble as ensemble
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_entry_skills import args
        from native_raid_team import Registry

        self.start(book=2020042)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,ACTOR,SCENE)
        guests=[self.guest(registry,ACTOR+i,f'{i:032x}') for i in range(1,5)]
        for client,_,_ in guests:
            member=client.team_member
            client.team_member=lambda member=member:dict(member(),x=10000,y=20000)
            client.team.refresh_effects()
        clients=[self.c,*(client for client,_,_ in guests)]

        self.queue(spell=ensemble.ROOT);self.height()
        self.assertEqual(self.m.poll(),[])
        self.space();opened=self.m.poll()
        group=self.m.groups[ensemble.ROOT]
        host=group['room'].host
        self.assertEqual((group['room'].kind,group['until']),(299,400.))
        for serial,bid in enumerate((400707,401185),1):
            self.assertIn(build_buff_add(host,bid,host,serial,0,run_forever=True),opened)

        def action(index,spell,flow,*,target=0):
            raw=selected_cast(spell,flow,selected=target)
            return clients[index].handle_request(0x172,raw[:16]+struct.pack('>Q',ACTOR+index)+raw[24:])

        def denied(packets):
            self.assertIn(0x17d,{int.from_bytes(packet[4:8],'big') for packet in packets})

        def buffs(index):
            entry=clients[index].active[0].entry_skills
            return entry.state['buffs'][str(entry.actor)]

        def change(spell,forget=False):
            return build_skill_change(spell,forget=forget,source_type=1)

        def advance(seconds):
            self.now+=seconds
            self.sample()
            for _,sample,_ in guests:self.assertTrue(sample())

        denied(action(1,20201120,2,target=host))
        for client in clients[1:4]:self.assertIn(group['room'].sync(),client.fashion_summons.poll())

        seats=list(ensemble.SEATS.items())
        poses=[]
        for index,(join,pose) in enumerate(seats):
            with self.subTest(seat=join):
                if index==4:
                    late=clients[index].fashion_summons.poll()
                    self.assertIn(poses[0],late)
                    self.assertNotIn(change(20201134),late)
                if index==1:denied(action(index,seats[0][0],3,target=host))
                packets=action(index,join,4,target=host)
                row=buffs(index)[str(pose)]
                self.assertEqual(row['source'],host)
                wire=build_buff_add(ACTOR+index,pose,host,row['serial'],0,
                                    statuses=((54,1),(12,1)),run_forever=True)
                self.assertIn(wire,packets)
                self.assertIn(change(join+14),packets)
                denied(action(index,join+5,5))
                poses.append(wire)
        self.assertEqual(group['room'].occupants()[1:6],list(range(ACTOR,ACTOR+5)))

        flow=20
        tested=set()

        def play_collect(index,spell):
            nonlocal flow
            flow+=1
            result=action(index,spell,flow)
            row=ensemble.source()['rows'][str(spell)]
            grant,=(op for frame in row['functions']['LogicFunc']['frames']
                    for op in frame['operations'] if op['operation_name']=='AddBuff')
            bid,ms=map(int,args(grant)[2:4])
            effect=buffs(index)[str(bid)]
            self.assertIn(build_buff_add(ACTOR+index,bid,ACTOR+index,effect['serial'],ms,
                                         run_forever=ms==0),result)
            tested.add(spell)
            return result

        for song in range(1,5):
            advance(1.01 if song==1 else 7.01)
            for index,(join,_) in enumerate(seats):
                tunes=play_collect(index,join+14)
                for spell in range(join+1,join+5):self.assertIn(change(spell),tunes)
                self.assertIn(change(join+14,True),tunes)
                flow+=1
                denied(action(index,join+song,flow))
            advance(1.01)
            for index,(join,_) in enumerate(seats):
                chosen=play_collect(index,join+song)
                if song<4:self.assertIn(change(join+5+(song-1)*3),chosen)
            if song==4:break
            for note in range(5+(song-1)*3,8+(song-1)*3):
                advance(1.01)
                for index,(join,_) in enumerate(seats):play_collect(index,join+note)
            for index,(join,_) in enumerate(seats):
                flow+=1
                denied(action(index,join+4,flow))
        self.assertEqual(tested,ensemble.PLAY)
        self.assertEqual(group['room'].occupants()[1:6],list(range(ACTOR,ACTOR+5)))
        advance(1.01)
        left=action(0,ensemble.LEAVE,flow+1)
        self.assertIn(change(20201124,True),left)
        self.assertEqual(group['room'].occupants()[1:6],[0,ACTOR+1,ACTOR+2,ACTOR+3,ACTOR+4])

        records=[(str(pose),buffs(i)[str(pose)]['serial']) for i,(_,pose) in enumerate(seats) if i]
        self.now=400.01
        self.sample()
        for _,sample,_ in guests:self.assertTrue(sample())
        self.assertIn(build_npc_leave(host),self.m.poll())
        for i,(bid,serial) in enumerate(records,1):
            result=clients[i].fashion_summons.poll()
            self.assertIn(build_buff_remove(ACTOR+i,int(bid),serial),result)
            self.assertIn(build_npc_leave(host),result)
            self.assertNotIn(bid,buffs(i))

    def test_candy_uses_the_original_six_outcomes_and_commits_the_roll_with_the_seat(self):
        from random import Random
        from fashion_multi_interact import CANDY
        from fashion_multi_performance import CANDY_EXIT_MARKER, CANDY_JOIN, CANDY_LEAVE
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        expected = ((0, 0, 20200975, 30000, 29000), (9, 1, 20200985, 30500, 30000),
                    (29, 2, 20200988, 27500, 27000), (49, 0, 20200978, 28000, 28000),
                    (69, 1, 20200991, 30500, 30000), (100, 2, 20200994, 32000, 31500))
        for index, (roll, gender, behavior, pose_ms, lock_ms) in enumerate(expected):
            with self.subTest(roll=roll, gender=gender):
                self.start(gender=gender, book=2020037)
                self.queue(spell=CANDY)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                spawned = self.m.poll()
                group = self.m.groups[CANDY]
                host, = group['actors']
                self.assertEqual((group['room'].kind, group['templates'], group['until']), (300, (20186069,), 400))
                self.assertIn(build_buff_add(host, 401109, host, 2, 0, run_forever=True), spawned)
                seed = next(seed for seed in range(2000) if Random(seed).randint(0, 100) == roll)
                self.e.cosmetic_rng.seed(seed)
                before = self.e.cosmetic_rng.getstate()
                join = selected_cast(CANDY_JOIN, selected=host)
                if index == 0:
                    with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
                        denied = self.c.handle_request(0x172, join)
                    self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                    self.assertEqual(group['room'].owner_slot, 0)
                    self.assertEqual(self.e.cosmetic_rng.getstate(), before)
                    self.assertNotIn((ACTOR, CANDY_JOIN), self.m.cooldowns)

                joined = self.c.handle_request(0x172, join)
                cast = build_cast_visual_probe(20200975+index, ACTOR, 2, routine=0x101,
                                               caster_direction=0., target=host)
                self.assertIn(with_behavior(cast, behavior, strike_type=gender), joined)
                self.assertEqual(group['room'].owner_slot, 1)
                self.assertNotEqual(self.e.cosmetic_rng.getstate(), before)
                owned = self.e.state['buffs'][str(ACTOR)]
                bid = 401103+index
                self.assertEqual(set(map(int, owned)) & set(range(401103, 401109)), {bid})
                pose, marker, lock = owned[str(bid)]['serial'], owned[str(CANDY_EXIT_MARKER)]['serial'], owned['1002']['serial']
                self.assertIn(build_buff_add(ACTOR, bid, host, pose, pose_ms, statuses=((54, 1), (12, 1))), joined)
                self.assertIn(build_buff_add(ACTOR, CANDY_EXIT_MARKER, ACTOR, marker, 0, run_forever=True), joined)
                self.assertIn(build_buff_add(ACTOR, 1002, ACTOR, lock, lock_ms, statuses=((12, 1),)), joined)
                self.assertIn(CooldownRow(1, CANDY_JOIN, 20000, 20000),
                              [row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]])
                if index < 5:
                    cleanup = self.c.handle_request(0x172, selected_cast(CANDY_LEAVE, flow=3))
                    self.assertIn(build_cast_visual_probe(CANDY_LEAVE, ACTOR, 3, routine=0x101,
                                                          caster_direction=0.), cleanup)
                else:
                    self.now += pose_ms/1000
                    cleanup = self.m.poll()
                for effect, serial in ((bid, pose), (CANDY_EXIT_MARKER, marker), (1002, lock)):
                    self.assertEqual(cleanup.count(build_buff_remove(ACTOR, effect, serial)), 1)
                self.assertEqual(group['room'].owner_slot, 0)
                self.assertIs(self.m.groups[CANDY], group)
                self.assertIn(group['room'].sync(), cleanup)
                self.assertEqual(self.m.poll(), [])

    def test_candy_public_seat_and_host_close_use_the_actual_guest(self):
        import fashion_multi_interact as multi
        from fashion_multi_performance import CANDY_EXIT_MARKER, CANDY_JOIN, CANDY_LEAVE
        from native_buff_protocol import build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=2020037)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, sample, _ = self.guest(registry, ACTOR+1, 'e'*32)
        member = guest.team_member
        guest.team_member = lambda: dict(member(), x=10000, y=20000)
        guest.team.refresh_effects()
        self.queue(spell=multi.CANDY)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[multi.CANDY]
        host = group['room'].host
        packet = selected_cast(CANDY_JOIN, selected=host)
        guest_cast = packet[:16]+struct.pack('>Q', ACTOR+1)+packet[24:]
        denied = guest.handle_request(0x172, guest_cast)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertIn(group['room'].sync(), guest.fashion_summons.poll())
        self.assertTrue(sample(position=[9519,20000,1500,0],physical_position=[9519,20000,3000]))
        denied = guest.handle_request(0x172, guest_cast)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertTrue(sample())
        self.assertIn(build_cast_visual_probe(CANDY_JOIN, ACTOR+1, 2, routine=0x101,
                                              caster_direction=0., target=host), guest.handle_request(0x172, guest_cast))
        self.assertEqual(group['room'].occupants()[1], ACTOR+1)
        self.assertIn(group['room'].sync(), self.m.poll())
        denied = self.c.handle_request(0x172, packet)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        serial = guest.fashion_summons.guest_performance.joined['exit_pose'][1]
        self.m.clear_group(multi.CANDY)
        cleanup = guest.fashion_summons.poll()
        self.assertIn(build_cast_visual_probe(CANDY_LEAVE, ACTOR+1, 0, routine=0x101,
                                              caster_direction=0.), cleanup)
        self.assertIn(build_buff_remove(ACTOR+1, CANDY_EXIT_MARKER, serial), cleanup)
        self.assertIn(build_npc_leave(host), cleanup)
        self.assertEqual(guest.fashion_summons.poll(), [])

    def test_moonlight_only_grants_actions_for_a_committed_box_and_switches_its_camera(self):
        import fashion_moonlight as moonlight
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=2020059)
        cast = selected_cast(moonlight.ROOT, flow=1)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            denied = self.c.handle_request(0x172, cast)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertNotIn(moonlight.ROOT, self.m.groups)
        self.assertEqual(self.m.poll(), [])

        opened = self.c.handle_request(0x172, cast)
        group = self.m.groups[moonlight.ROOT]
        tag, = group['actors']
        self.assertEqual(group['templates'], (moonlight.NPC,))
        self.assertIn(build_cast_visual_probe(moonlight.ROOT, ACTOR, 1, routine=0x101,
                                              caster_direction=0.), opened)
        self.assertIn(build_buff_add(tag, moonlight.CAMERA, tag, 2, 0, run_forever=True), opened)
        owned = self.e.state['buffs'][str(ACTOR)]
        filter_serial = owned[str(moonlight.FILTER)]['serial']
        mode_serial = owned[str(moonlight.CAMERA_MODE)]['serial']
        self.assertIn(build_buff_add(ACTOR, moonlight.FILTER, ACTOR, filter_serial, 0, run_forever=True), opened)
        view = selected_cast(moonlight.VIEW, flow=2)
        self.now = 105.99
        self.sample()
        self.assertEqual(self.m.poll(), [])
        denied = self.c.handle_request(0x172, view)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.now = 106.
        self.assertEqual(self.m.poll(), [build_skill_change(spell, forget=False, source_type=1) for spell in moonlight.ACTIONS])
        self.assertEqual(self.m.poll(), [])
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            denied = self.c.handle_request(0x172, view)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertIn(str(moonlight.CAMERA), group['moonlight']['tag_buffs'])
        self.assertIn(str(moonlight.CAMERA_MODE), self.e.state['buffs'][str(ACTOR)])
        for explicit_tag in (tag + 1, tag):
            body = struct.pack('>IIHBQffQB', moonlight.VIEW, moonlight.VIEW, 2, 1,
                               explicit_tag, 0., 0., 0, 0)
            packet = struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, ACTOR, 0x172) + body
            switched = self.c.handle_request(0x172, packet)
            if explicit_tag != tag:
                self.assertEqual(int.from_bytes(switched[0][4:8], 'big'), 0x17d)
        self.assertIn(build_buff_remove(tag, moonlight.CAMERA, 2), switched)
        self.assertIn(build_buff_remove(ACTOR, moonlight.CAMERA_MODE, mode_serial), switched)
        denied = self.c.handle_request(0x172, selected_cast(moonlight.VIEW, flow=3))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)

        self.now = 108.
        self.sample()
        toggled = self.c.handle_request(0x172, selected_cast(moonlight.VIEW, flow=3))
        alt = group['moonlight']['tag_buffs'][str(moonlight.ALT_CAMERA)]
        self.assertIn(build_buff_add(tag, moonlight.ALT_CAMERA, ACTOR, alt['serial'], 0, run_forever=True), toggled)
        returned = self.c.handle_request(0x172, selected_cast(moonlight.RETURN, flow=4))
        self.assertIn(build_cast_visual_probe(moonlight.RETURN, ACTOR, 4, routine=0x101,
                                              caster_direction=0.), returned)
        self.assertIn(build_buff_remove(ACTOR, moonlight.FILTER, filter_serial), returned)
        self.assertIn(build_buff_remove(tag, moonlight.ALT_CAMERA, alt['serial']), returned)
        self.assertNotIn(build_buff_remove(tag, moonlight.CAMERA, 2), returned)
        self.assertIn(build_npc_leave(tag), returned)
        for spell in moonlight.ACTIONS:
            self.assertIn(build_skill_change(spell, forget=True, source_type=1), returned)
        self.assertEqual(set(self.e.state['buffs'][str(ACTOR)]), {'1002'})
        self.assertNotIn(moonlight.ROOT, self.m.groups)
        self.assertEqual(self.m.poll(), [])

    def test_moonlight_expiry_and_scene_cleanup_revoke_only_current_box(self):
        import fashion_moonlight as moonlight
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_remove

        for expire in (False, True):
            with self.subTest(expire=expire):
                self.start(book=2020059)
                self.c.handle_request(0x172, selected_cast(moonlight.ROOT, flow=1))
                group = self.m.groups[moonlight.ROOT]
                tag, = group['actors']
                serial = group['moonlight']['owned'][moonlight.FILTER]
                self.now = 106.
                self.assertEqual(len(self.m.poll()), 2)
                if expire:
                    self.now = group['until']
                    out = self.m.poll()
                else:
                    out = self.m.clear()
                self.assertIn(build_buff_remove(ACTOR, moonlight.FILTER, serial), out)
                self.assertIn(build_npc_leave(tag), out)
                self.assertEqual(sum(build_skill_change(spell, forget=True, source_type=1) in out for spell in moonlight.ACTIONS), 2)
                self.assertNotIn(moonlight.ROOT, self.m.groups)
                self.assertEqual(self.m.poll(), [])

    def test_moonlight_owner_reset_or_sender_rebind_revokes_the_box(self):
        import fashion_moonlight as moonlight
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_remove

        for change in ('entry_reset', 'sender_before_grant', 'sender_after_grant'):
            with self.subTest(change=change):
                self.start(book=2020059)
                self.c.handle_request(0x172, selected_cast(moonlight.ROOT, flow=1))
                group = self.m.groups[moonlight.ROOT]
                tag, = group['actors']
                remove_filter = build_buff_remove(ACTOR, moonlight.FILTER,
                                                  group['moonlight']['owned'][moonlight.FILTER])
                grants = [build_skill_change(spell, forget=False, source_type=1) for spell in moonlight.ACTIONS]
                revokes = [build_skill_change(spell, forget=True, source_type=1) for spell in moonlight.ACTIONS]
                self.now = 106.
                if change != 'sender_before_grant':
                    self.assertEqual(self.m.poll(), grants)
                if change == 'entry_reset':
                    self.e.bind_power_effect(SimpleNamespace(actor_id=ACTOR, powers=self.store.state.powers))
                    self.assertIn(remove_filter, self.e.clear())
                else:
                    self.terrain.bind([].append)
                cleanup = self.m.poll()
                self.assertIn(build_npc_leave(tag), cleanup)
                self.assertEqual(remove_filter in cleanup, change != 'entry_reset')
                for grant, revoke in zip(grants, revokes):
                    self.assertNotIn(grant, cleanup)
                    self.assertEqual(revoke in cleanup, change != 'sender_before_grant')
                self.assertNotIn(moonlight.ROOT, self.m.groups)
                self.assertEqual(self.m.poll(), [])

    def test_picnic_five_placements_and_assigned_tea_seats_share_the_blanket_lifetime(self):
        import fashion_multi_interact as multi
        import fashion_picnic as picnic
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=2490884)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, sample_guest, _ = self.guest(registry, ACTOR+1, 'e'*32)
        self.assertEqual(self.c.handle_request(0x172, selected_cast(picnic.ROOT, flow=1)), [])
        space = self.sent[-1]['payload']
        self.assertEqual((space['skill_id'], space['position']), (picnic.ROOT, [10000.,20000.,3000.]))
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(space, kind='fashion_placement_result', known=True,
                                                 cylinder_ok=True, summon_ok=True, sample_sequence=2)))
        opened = self.m.poll()
        blanket = self.m.groups[picnic.ROOT]
        panel = [build_skill_change(spell, forget=False, source_type=1)
                 for spell in (20182878, 20182877, 20182885, 20182886, 20182887)]
        self.assertEqual([packet for packet in opened if packet in panel], panel)
        self.assertIn(build_buff_add(blanket['actors'][0], 400702, blanket['actors'][0], 2, 300000), opened)

        for index, (spell, template) in enumerate(picnic.PROPS.items(), 2):
            self.now += 1.1
            self.sample()
            self.queue(index, spell=spell, x=10000+index*10)
            self.height()
            self.assertEqual(self.m.poll(), [])
            self.space()
            spawned = self.m.poll()
            group = self.m.groups[picnic.TABLE] if spell==picnic.TABLE else blanket
            self.assertEqual(group['templates'][-1], template)
            actor = group['actors'][-1]
            self.assertIn(build_buff_add(actor, 400707, actor, 1, 0, run_forever=True), spawned)
            if template == 20186030:
                self.assertIn(build_buff_add(actor, 400705, actor, 2, 0, run_forever=True), spawned)

        table = self.m.groups[picnic.TABLE]
        host = table['room'].host
        self.assertEqual(table['room'].kind, 7)
        self.assertEqual(table['until'], blanket['until'])
        invite = struct.pack('>IIQQIQQi', 48, multi.INVITE, multi.INVITE, ACTOR, multi.INVITE, host, ACTOR+1, -1)
        self.assertEqual(self.c.handle_request(multi.INVITE, invite), [multi.invite_reply(ACTOR+1, result=-1)])
        left = selected_cast(20182879, 10, selected=host)
        joined = self.c.handle_request(0x172, left)
        self.assertIn(build_cast_visual_probe(20182879, ACTOR, 10, routine=0x101,
                                              caster_direction=0., target=host), joined)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, 0])
        self.assertEqual(self.c.handle_request(multi.INVITE, invite), [multi.invite_reply(ACTOR+1, result=0)])
        right = selected_cast(20182880, 11, selected=host)
        guest_join = right[:16]+struct.pack('>Q', ACTOR+1)+right[24:]
        denied = guest.handle_request(0x172, guest_join)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        notice = guest.fashion_summons.poll()
        self.assertTrue(any(int.from_bytes(p[4:8], 'big')==multi.INVITE_NOTIFY for p in notice))
        self.assertTrue(sample_guest())
        joined = guest.handle_request(0x172, guest_join)
        self.assertIn(build_cast_visual_probe(20182880, ACTOR+1, 11, routine=0x101,
                                              caster_direction=0., target=host), joined)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, ACTOR+1])
        guest_entry = guest.active[0].entry_skills
        pose = guest_entry.state['buffs'][str(ACTOR+1)]['400704']['serial']
        self.assertIn(build_buff_add(ACTOR+1, 400704, host, pose, 0, run_forever=True, statuses=((54,1),(12,1))), joined)
        leave = selected_cast(picnic.LEAVE, 12)
        leave = leave[:16]+struct.pack('>Q', ACTOR+1)+leave[24:]
        exited = guest.handle_request(0x172, leave)
        self.assertIn(build_buff_remove(ACTOR+1, 400704, pose), exited)
        self.assertIn(build_cast_visual_probe(picnic.LEAVE, ACTOR+1, 12, routine=0x101, caster_direction=0.), exited)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, 0])
        self.now += 1
        self.sample()
        self.assertTrue(sample_guest())
        self.assertEqual(self.c.handle_request(multi.INVITE, invite), [multi.invite_reply(ACTOR+1, result=0)])
        guest.fashion_summons.poll()
        right = selected_cast(20182880, 13, selected=host)
        guest_join = right[:16]+struct.pack('>Q', ACTOR+1)+right[24:]
        guest.handle_request(0x172, guest_join)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, ACTOR+1])
        pose = guest_entry.state['buffs'][str(ACTOR+1)]['400704']['serial']
        del self.e.state['buffs'][str(ACTOR)][str(picnic.PLACEMENT_BUFF)]
        self.assertLess(self.now, blanket['until'])
        owner_cleanup = self.m.poll()
        away = guest.fashion_summons.poll()
        self.assertIn(build_cast_visual_probe(picnic.LEAVE, ACTOR, 0, routine=0x101, caster_direction=0.), owner_cleanup)
        self.assertIn(build_cast_visual_probe(picnic.LEAVE, ACTOR+1, 0, routine=0x101, caster_direction=0.), away)
        self.assertIn(build_buff_remove(ACTOR+1, 400704, pose), away)
        self.assertIn(build_npc_leave(host), away)
        self.assertTrue(all(build_npc_leave(actor) in owner_cleanup for actor in (*blanket['actors'], host)))
        self.assertTrue(all(packet in owner_cleanup for packet in picnic.panel(forget=True)))
        self.assertEqual(self.m.groups, {})

    def test_picnic_seated_guest_can_invite_to_the_other_seat(self):
        import fashion_multi_interact as multi
        import fashion_picnic as picnic
        from native_raid_team import Registry

        self.start(book=2490884)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, sample_guest, _ = self.guest(registry, ACTOR+1, 'e'*32)
        other, sample_other, _ = self.guest(registry, ACTOR+2, 'd'*32)
        self.assertEqual(self.c.handle_request(0x172, selected_cast(picnic.ROOT, flow=1)), [])
        space = self.sent[-1]['payload']
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(space, kind='fashion_placement_result', known=True,
                                                 cylinder_ok=True, summon_ok=True, sample_sequence=2)))
        self.m.poll()
        self.now += 1.1
        self.sample()
        self.queue(2, spell=picnic.TABLE)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        table = self.m.groups[picnic.TABLE]
        host = table['room'].host

        def invite(sender, receiver, result):
            source, target = sender.role['actor_id'], receiver.role['actor_id']
            request = struct.pack('>IIQQIQQi', 48, multi.INVITE, multi.INVITE, source,
                                  multi.INVITE, host, target, -1)
            self.assertEqual(sender.handle_request(multi.INVITE, request), [multi.invite_reply(target, result=result)])

        def act(coordinator, spell, flow, *, selected=0):
            request = selected_cast(spell, flow, selected=selected)
            request = request[:16] + struct.pack('>Q', coordinator.role['actor_id']) + request[24:]
            return coordinator.handle_request(0x172, request)

        act(self.c, 20182879, 3, selected=host)
        invite(self.c, guest, 0)
        guest.fashion_summons.poll()
        self.assertTrue(sample_guest())
        act(guest, 20182880, 4, selected=host)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, ACTOR+1])
        invite(guest, other, -1)

        self.now += 1.1
        self.sample()
        act(self.c, picnic.LEAVE, 5)
        self.assertEqual(table['room'].occupants()[1:3], [0, ACTOR+1])
        self.assertTrue(sample_guest())
        invite(guest, guest, -1)
        guest_entry = guest.active[0].entry_skills
        buffs = guest_entry.state['buffs'][str(ACTOR+1)]
        seat_buff = buffs.pop('400704')
        invite(guest, other, -1)
        buffs['400704'] = seat_buff
        self.assertTrue(sample_guest(native_status=self.sample(battle=2)['native_status']))
        invite(guest, other, -1)
        self.assertTrue(sample_guest())
        other_member = other.team_member
        other.team_member = lambda: dict(other_member(), x=100000)
        other.team._publish()
        invite(guest, other, -1)
        other.team_member = other_member
        other.team._publish()
        invite(guest, other, 0)
        notice, = [packet for packet in other.fashion_summons.poll()
                   if int.from_bytes(packet[4:8], 'big') == multi.INVITE_NOTIFY]
        self.assertEqual(struct.unpack_from('>QI', notice, 12), (ACTOR+1, 1))
        self.assertEqual(notice[24:24+len(table['room'].body())], table['room'].body())
        self.assertTrue(sample_other())
        act(other, 20182879, 6, selected=host)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR+2, ACTOR+1])

        self.now += 1.1
        self.assertTrue(sample_guest())
        self.assertTrue(sample_other())
        act(other, picnic.LEAVE, 7)
        self.m.poll()
        invite(guest, self.c, 0)
        notices = self.m.poll()
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in notices], [multi.INVITE_NOTIFY])
        self.assertEqual(struct.unpack_from('>QI', notices[0], 12), (ACTOR+1, 1))
        self.sample()
        act(self.c, 20182879, 8, selected=host)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, ACTOR+1])

        act(guest, picnic.LEAVE, 9)
        invite(guest, other, -1)
        self.assertEqual(table['room'].occupants()[1:3], [ACTOR, 0])

    def test_interactive_summon_write_failure_can_retry_without_spending_cooldown(self):
        from fashion_pendant_resources import WENXIN

        self.start(book=WENXIN)
        self.queue(spell=WENXIN);self.height();self.assertEqual(self.m.poll(),[]);self.space()
        before=(self.store.path.read_bytes(),self.e.state,self.e.serial)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            output=self.m.poll()
        self.assertEqual((self.store.path.read_bytes(),self.e.state,self.e.serial),before)
        self.assertEqual((self.m.groups,self.m.cooldowns,self.m.seen),({},{},{}))
        self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x58d,0x161,0x4269) for p in output))
        self.queue(spell=WENXIN);self.height();self.assertEqual(self.m.poll(),[]);self.space()
        self.m.poll()
        self.assertEqual(self.m.groups[WENXIN]['templates'],(20161035,))

    def test_sheyue_controls_only_committed_cannon_with_original_state_sources(self):
        from fashion_sheyue import ROOT as sheyue, CONTROL
        from native_buff_protocol import build_buff_add,build_buff_remove
        from native_system_chat import SYSTEM_NOTICE
        from skill_protocol import build_cast_visual_probe

        self.start(book=20162611)
        self.queue(spell=sheyue);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[sheyue]
        target,=group['actors']
        raw=selected_cast(CONTROL,selected=target)
        before=copy.deepcopy(self.e.state)
        prior_serial=self.e.serial
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            denied=self.c.handle_request(0x172,raw)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in denied],[0x17d,SYSTEM_NOTICE])
        self.assertEqual((self.e.state,self.e.serial),(before,prior_serial))
        self.assertEqual(set(group['cannon']['buffs']),{'400112'})
        self.assertNotIn((ACTOR,CONTROL),self.m.cooldowns)
        denied=self.c.handle_request(0x172,selected_cast(CONTROL,selected=target+1))
        self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
        out=self.c.handle_request(0x172,raw)
        self.assertIn(build_cast_visual_probe(CONTROL,ACTOR,2,routine=0x101,caster_direction=0.,target=target),out)
        rows=[row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]]
        self.assertIn(CooldownRow(1,CONTROL,5000,5000),rows)
        self.assertIn(CooldownRow(0,0,1000,1000),rows)
        operator=self.e.state['buffs'][str(ACTOR)]['400105']
        self.assertIn(build_buff_add(ACTOR,400105,target,operator['serial'],60000,statuses=((5,1),(54,1))),out)
        for buff in (400102,400107):
            row=group['cannon']['buffs'][str(buff)]
            self.assertEqual((row['source'],row['until']),(ACTOR,self.now+60))
            self.assertIn(build_buff_add(target,buff,ACTOR,row['serial'],60000,statuses=((54,1),)),out)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.now=group['until']
        cleanup=self.m.poll()
        self.assertIn(build_buff_remove(ACTOR,400105,operator['serial']),cleanup)
        for buff in (400102,400107):
            self.assertIn(build_buff_remove(target,buff,group['cannon']['buffs'][str(buff)]['serial']),cleanup)
        self.assertIn(build_npc_leave(target),cleanup)

    def test_sheyue_operator_pose_exit_releases_only_that_cannon(self):
        from fashion_sheyue import ROOT as sheyue, CONTROL
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=20162611)
        self.queue(spell=sheyue)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[sheyue]
        target, = group['actors']
        self.c.handle_request(0x172, selected_cast(CONTROL, selected=target))
        owned = self.e.state['buffs'][str(ACTOR)]
        remove_pose = build_buff_remove(ACTOR, 400105, owned['400105']['serial'])
        effects = group['cannon']['buffs']
        removals = [build_buff_remove(target, sid, effects[str(sid)]['serial']) for sid in (400102, 400107)]
        self.assertEqual(self.m.poll(), [])

        exit_packets = []
        outgoing(self.e, dict(id=95125, fixed_categories=(0, 0, 0, 0)), self.e.state,
                 dict(scope=group['scope']), exit_packets, copy.deepcopy(self.e.state))
        self.assertIn(remove_pose, exit_packets)
        cleanup = self.m.poll()
        self.assertCountEqual(cleanup, removals)
        self.assertEqual(set(effects), {'400112'})
        self.assertEqual(self.m.poll(), [])

        self.now += 5
        self.sample()
        reentered = self.c.handle_request(0x172, selected_cast(CONTROL, flow=3, selected=target))
        self.assertIn(build_cast_visual_probe(CONTROL, ACTOR, 3, routine=0x101,
                                              caster_direction=0., target=target), reentered)
        self.assertEqual(self.m.poll(), [])
        final_cleanup = self.m.clear()
        self.assertIn(build_npc_leave(target), final_cleanup)
        self.assertTrue(all(packet not in final_cleanup for packet in removals))

    def test_sheyue_control_obeys_original_countdown_and_range(self):
        from fashion_sheyue import ROOT as sheyue, CONTROL

        self.start(book=20162611)
        self.queue(spell=sheyue);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[sheyue]
        raw=selected_cast(CONTROL,selected=group['actors'][0])
        self.sample(x=10721)
        self.assertEqual(int.from_bytes(self.c.handle_request(0x172,raw)[0][4:8],'big'),0x17d)
        self.sample(battle=2)
        self.assertEqual(int.from_bytes(self.c.handle_request(0x172,raw)[0][4:8],'big'),0x17d)
        self.now=group['cannon']['buffs']['400112']['until']
        self.assertLess(self.now,group['until'])
        self.sample()
        self.assertEqual(int.from_bytes(self.c.handle_request(0x172,raw)[0][4:8],'big'),0x17d)
        self.assertEqual(set(group['cannon']['buffs']),{'400112'})
        self.assertNotIn((ACTOR,CONTROL),self.m.cooldowns)

    def test_sheyue_invited_guest_sits_and_releases_original_cannon_markers(self):
        import fashion_sheyue as cannon
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=20162611)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32)
        unrelated, update_other, _ = self.guest(registry, ACTOR+2, 'f'*32)
        for coordinator in (guest, unrelated):
            member = coordinator.team_member
            coordinator.team_member = lambda member=member: dict(member(), x=10000, y=20000)
            coordinator.team._publish()
        self.queue(spell=cannon.ROOT)
        self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group = self.m.groups[cannon.ROOT]
        actor, = group['actors']
        entry, store = guest.active[0].entry_skills, guest.active[2].store

        def cast(coordinator, spell, flow, selected):
            raw = selected_cast(spell, flow, selected=selected)
            return coordinator.handle_request(0x172, raw[:16]+struct.pack('>Q', coordinator.role['actor_id'])+raw[24:])

        def mids(packets):
            return [int.from_bytes(p[4:8], 'big') for p in packets]

        self.assertIn(0x17d, mids(cast(guest, cannon.SIT, 2, actor)))
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(self.c, cannon.INVITE, 2, ACTOR+1)))
        self.assertEqual(guest.fashion_summons.poll(), [])
        self.assertIn(0x15f, mids(cast(self.c, cannon.INVITE, 2, ACTOR+1)))
        shown = guest.fashion_summons.poll()
        self.assertIn(group['cannon']['spawn'], shown)
        self.assertEqual(unrelated.fashion_summons.poll(), [])
        permit = entry.state['buffs'][str(ACTOR+1)][str(cannon.INVITED)]
        self.assertEqual((permit['source'], permit['until']),
                         (ACTOR, group['cannon']['buffs'][str(cannon.COUNTDOWN)]['until']))
        self.assertIn(0x17d, mids(cast(guest, cannon.SIT, 3, actor+1)))
        self.assertTrue(update(position=[10721, 20000, 1500, 0], physical_position=[10721, 20000, 3000]))
        self.assertIn(0x17d, mids(cast(guest, cannon.SIT, 4, actor)))
        self.assertTrue(update())
        with patch.object(store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(guest, cannon.SIT, 5, actor)))
        self.assertNotIn('passenger', group['cannon'])
        self.assertEqual(self.m.poll(), [])

        opening = cast(guest, cannon.SIT, 5, actor)
        sit = build_cast_visual_probe(cannon.SIT, ACTOR+1, 5, routine=0x101, caster_direction=0., target=actor)
        align = build_cast_visual_probe(cannon.ALIGN, ACTOR+1, 0, routine=0x101, caster_direction=0., target=actor)
        pose = entry.state['buffs'][str(ACTOR+1)][str(cannon.PASSENGER)]
        pose_packet = build_buff_add(ACTOR+1, cannon.PASSENGER, actor, pose['serial'], 60000,
                                     statuses=((5, 1), (54, 1), (35, 1)))
        self.assertTrue({sit, align, pose_packet,
                         build_buff_remove(ACTOR+1, cannon.INVITED, permit['serial'])} <= set(opening))
        self.assertTrue({sit, align, pose_packet} <= set(self.m.poll()))
        a, b = (group['cannon']['buffs'][str(bid)] for bid in cannon.BOARD_EFFECTS)
        self.assertEqual((a['source'], a['until'], b['until']), (ACTOR+1, self.now+3, self.now+60))
        self.now += 1.5
        self.sample()
        self.assertIn(0x17d, mids(cast(self.c, cannon.CONTROL, 6, actor)))
        self.now += 1.5
        self.sample()
        self.assertIn(0x15f, mids(cast(self.c, cannon.CONTROL, 7, actor)))
        self.now += 1
        self.sample()
        shot = cast(self.c, cannon.FIRE[1], 15, actor)
        effects = [p for p in shot if int.from_bytes(p[4:8], 'big') == 0x15f]
        self.assertEqual(guest.fashion_summons.poll(), effects)
        self.assertEqual(unrelated.fashion_summons.poll(), [])

        exit_packets = []
        outgoing(entry, dict(id=95125, fixed_categories=(0, 0, 0, 0)), entry.state,
                 dict(scope=guest.fashion_summons._scope()), exit_packets, copy.deepcopy(entry.state))
        self.assertIn(build_buff_remove(ACTOR+1, cannon.PASSENGER, pose['serial']), exit_packets)
        self.assertIn(build_npc_leave(actor), guest.fashion_summons.poll())
        removal = self.m.poll()
        self.assertEqual(set(removal), {build_buff_remove(ACTOR+1, cannon.PASSENGER, pose['serial']),
            build_buff_remove(actor, a['id'], a['serial']), build_buff_remove(actor, b['id'], b['serial'])})
        self.assertIn('operation', group['cannon'])
        self.assertEqual(self.m.poll(), [])

        outgoing(self.e, dict(id=95125, fixed_categories=(0, 0, 0, 0)), self.e.state,
                 dict(scope=group['scope']), [], copy.deepcopy(self.e.state))
        self.m.poll()
        self.now += 5
        self.sample()
        self.assertTrue(update_other())
        self.assertIn(0x15f, mids(cast(self.c, cannon.INVITE, 8, ACTOR+2)))
        self.assertTrue(unrelated.fashion_summons.poll())
        self.assertIn(0x15f, mids(cast(unrelated, cannon.SIT, 9, actor)))
        later = group['cannon']['buffs']
        self.assertNotEqual((later[str(a['id'])]['serial'], later[str(b['id'])]['serial']),
                            (a['serial'], b['serial']))
        self.assertIn(build_npc_leave(actor), self.m.clear_group(cannon.ROOT))
        self.assertIn(build_npc_leave(actor), unrelated.fashion_summons.poll())
        self.assertEqual(guest.fashion_summons.poll(), [])

    def test_sheyue_guest_uses_each_shot_path_without_learning_the_book(self):
        import math
        from random import Random
        import fashion_sheyue as cannon
        from fashion_sheyue_flight import AIR_CHOICE, DESCENT, GLIDE, LAND, LAUNCH_LOCK, row
        from fashion_speed_skills import sources
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_remove
        from native_raid_team import Registry

        self.start(book=20162611)
        registry=Registry(clock=lambda:self.now)
        self.online(registry,self.c,ACTOR,SCENE)
        guest,update,sent=self.guest(registry,ACTOR+1,'e'*32)
        manager=guest.fashion_summons
        manager.emit=lambda name,**fields:self.events.append((name,fields))
        entry,store=guest.active[0].entry_skills,guest.active[2].store
        member=guest.team_member
        guest.team_member=lambda:dict(member(),x=10000,y=20000)
        guest.team._publish()
        self.assertNotIn(cannon.ROOT,guest.profile.get('_literal_book_skills',()))
        self.queue(spell=cannon.ROOT);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[cannon.ROOT]
        target,=group['actors']

        def cast(coordinator,spell,flow,selected=0,heading=0.):
            raw=bytearray(selected_cast(spell,flow,selected=selected))
            struct.pack_into('>Q',raw,16,coordinator.role['actor_id'])
            struct.pack_into('>f',raw,39,heading)
            return coordinator.handle_request(0x172,bytes(raw))

        def visuals(packets):
            return [int.from_bytes(p[12:16],'big') for p in packets if p[4:8]==b'\0\0\x01\x5f']

        shots=tuple(zip(cannon.FIRE,(0.,math.pi/2,math.pi),(2000,1500,1000),(2000,1500,1000)))
        for index,(shot,heading,distance,height) in enumerate((*shots,shots[0])):
            with self.subTest(shot=shot,changes_scene=index==3):
                if index:
                    outgoing(self.e,dict(id=95125,fixed_categories=(0,0,0,0)),self.e.state,
                             dict(scope=group['scope']),[],copy.deepcopy(self.e.state))
                    self.m.poll()
                self.sample();self.assertTrue(update())
                flow=20*(index+1)
                invited=cast(self.c,cannon.INVITE,flow,ACTOR+1)
                self.assertIn(cannon.INVITE,visuals(invited),self.events[-1:])
                self.assertIn(group['cannon']['spawn'],manager.poll())
                seated=cast(guest,cannon.SIT,flow+1,target)
                self.assertIn(cannon.SIT,visuals(seated),self.events[-1:])
                self.m.poll()
                pose=entry.state['buffs'][str(ACTOR+1)][str(cannon.PASSENGER)]
                self.now+=3.001
                self.sample()
                self.assertIn(cannon.CONTROL,visuals(cast(self.c,cannon.CONTROL,flow+2,target)))
                self.now+=1.001
                self.sample();self.assertTrue(update())
                if index==0:
                    with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                        denied=cast(self.c,shot,flow+3,target,heading)
                    self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                    self.assertEqual(manager.poll(),[])
                    self.assertIsNone(manager.sheyue_guest_launch)
                self.assertIn(shot,visuals(cast(self.c,shot,flow+3,target,heading)))
                self.assertEqual(cast(self.c,shot,flow+3,target,heading),[])
                before=store.state
                tier=cannon.FIRE.index(shot)
                eject=20162627+tier
                ejected=manager.poll()
                self.assertEqual(visuals(ejected),[shot,cannon.BARREL,eject])
                self.assertIn(build_buff_remove(ACTOR+1,cannon.PASSENGER,pose['serial']),ejected)
                self.assertNotIn(str(cannon.PASSENGER),entry.state['buffs'][str(ACTOR+1)])
                self.assertIn(eject,visuals(self.m.poll()))
                self.assertNotIn('passenger',group['cannon'])
                self.assertEqual(manager.poll(),[])
                request=next(v['payload'] for v in reversed(sent) if v['type']=='npc_height_query')
                end_x=round(10000+distance*math.cos(heading))
                end_y=round(20000+distance*math.sin(heading))
                self.assertEqual((request['actor'],request['points'][-1]['x'],request['points'][-1]['y']),
                                 (str(ACTOR+1),end_x,end_y))
                self.assertTrue(manager.terrain.receive(dict(request,kind='npc_height_result',points=[
                    dict(key=p['key'],x=p['x'],y=p['y'],ok=True,wire_z=1500,physical_z=3000,z_factor=2)
                    for p in request['points']])))
                self.now+=.149
                self.assertEqual(manager.poll(),[])
                self.now+=.002
                if index==3:
                    guest.npcs.scene='b'*32
                    self.assertEqual(manager.poll(),[])
                    self.assertIsNone(manager.sheyue_guest_launch)
                    self.assertIsNone(manager.sheyue_flight)
                    continue
                flight_root=20162630+3*tier
                rise,slide=row(flight_root)['subSkills']['values']
                launched=manager.poll()
                self.assertEqual(visuals(launched),[flight_root,rise])
                packet,=[p for p in launched if p[12:16]==struct.pack('>I',rise)]
                self.assertEqual([int.from_bytes(packet[i:i+3],'big') for i in (85,88,91)],
                                 [end_x,end_y,(3000+height)//2])
                self.assertIs(store.state,before)
                speeds=sources(entry,entry.state)
                self.assertEqual([(s['buff'],s['modifiers']) for s in speeds],[(LAUNCH_LOCK,{'speed_walk_add':100})])
                air=dict(known=True,policy='original-owned-air-fields-read-only',value=True,
                         flags=0x40000,forced=0,extra=0)
                self.now+=3.501
                self.assertTrue(update(position=[end_x,end_y,(3000+height)//2,0],
                                       physical_position=[end_x,end_y,3000+height],native_air=air))
                packets=manager.poll()
                self.assertEqual(visuals(packets),[slide])
                slide_packet,=[p for p in packets if p[12:16]==struct.pack('>I',slide)]
                self.assertEqual(struct.unpack_from('>Bif',slide_packet,38),(46,500,.5))
                active=entry.state['buffs'][str(ACTOR+1)]
                self.assertIn(str(AIR_CHOICE),active)
                if index:
                    self.assertNotIn(str(LAUNCH_LOCK),active)
                self.now+=1.501
                self.assertTrue(update(position=[end_x,end_y,(3000+height)//2,0],
                                       physical_position=[end_x,end_y,3000+height],native_air=air))
                self.assertIn(GLIDE,visuals(cast(guest,GLIDE,flow+4)))
                if tier==1:
                    self.now+=.301
                    self.assertIn(DESCENT,visuals(cast(guest,DESCENT,flow+5)))
                    self.assertTrue(update(native_air=dict(air,value=False,flags=0)))
                    entry.cosmetic_rng.seed(next(i for i in range(100) if Random(i).randint(0,100)>=66))
                    self.assertIn(LAND,visuals(cast(guest,LAND,flow+6)))
                else:
                    self.assertTrue(update(native_air=dict(air,value=False,flags=0)))
                    self.assertTrue(manager.poll())
                self.assertIsNone(manager.sheyue_flight)
                self.now=max(self.now,manager.cooldowns[(ACTOR+1,cannon.GCD)])+.001

    def test_sheyue_client_fire_branches_require_live_controls_and_share_cooldown(self):
        import fashion_sheyue as cannon
        from literal_skill_books import outgoing
        from skill_protocol import build_cast_visual_probe

        self.start(book=20162611)
        self.queue(spell=cannon.ROOT);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group = self.m.groups[cannon.ROOT]
        target, = group['actors']

        def cast(spell, flow, selected=target):
            return self.c.handle_request(0x172, selected_cast(spell, flow, selected=selected))

        def failed(packets):
            return int.from_bytes(packets[0][4:8], 'big') == 0x17d

        self.assertTrue(failed(cast(cannon.FIRE[0], 2)))
        cast(cannon.CONTROL, 3)
        self.assertTrue(failed(cast(cannon.FIRE[0], 4)))
        self.now += 1
        self.sample()
        self.assertTrue(failed(cast(cannon.FIRE[0], 4, target+1)))
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            self.assertTrue(failed(cast(cannon.FIRE[0], 4)))
        self.assertNotIn((ACTOR, 51), self.m.cooldowns)
        for seq, spell in enumerate(cannon.FIRE, 5):
            with self.subTest(spell=spell):
                raw = cast(spell, seq, 0 if seq == 5 else target)
                self.assertIn(build_cast_visual_probe(spell, ACTOR, seq, routine=0x101,
                                                      caster_direction=0., target=target), raw)
                self.assertIn(build_cast_visual_probe(cannon.BARREL, target, 0, routine=0x101), raw)
                self.assertIn(CooldownRow(0, 51, 3000, 3000), decode_cooldown(raw[-1])[1])
                self.assertTrue(failed(cast(cannon.FIRE[-1], seq+20)))
                self.now += 3
                self.sample()
        self.sample(battle=2)
        self.assertTrue(failed(cast(cannon.FIRE[0], 9)))
        self.sample()
        outgoing(self.e, dict(id=95125, fixed_categories=(0, 0, 0, 0)), self.e.state,
                 dict(scope=group['scope']), [], copy.deepcopy(self.e.state))
        self.assertTrue(failed(cast(cannon.FIRE[0], 9)))

    def test_sheyue_wash_runs_original_bound_cannon_callbacks_in_order(self):
        import fashion_sheyue as cannon
        from fashion_sheyue_firing import BUSY, RETURN, RETURN_ROOT, WASH_POSE
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=20162611)
        self.queue(spell=cannon.ROOT);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group = self.m.groups[cannon.ROOT]
        target, = group['actors']
        cast = selected_cast(cannon.WASH, 2, selected=target)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            denied = self.c.handle_request(0x172, cast)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertNotIn('wash', group['cannon'])
        self.assertIn(build_cast_visual_probe(cannon.WASH, ACTOR, 2, routine=0x101,
                                              caster_direction=0., target=target), self.c.handle_request(0x172, cast))
        marker = group['cannon']['buffs'][str(BUSY)]
        self.assertEqual(marker['until'], self.now+2.766)
        self.assertEqual(self.e.state['buffs'][str(ACTOR)]['1002']['until'], self.now+3.04)
        self.now += 2
        self.sample()
        denied = self.c.handle_request(0x172, selected_cast(cannon.CONTROL, 3, selected=target))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertEqual(self.m.poll(), [])
        self.now = marker['until']
        self.sample()
        recoil = self.m.poll()
        self.assertEqual(recoil, [build_buff_remove(target, BUSY, marker['serial']),
            build_cast_visual_probe(RETURN, target, 0, routine=0x101, target=ACTOR)])
        self.assertEqual(self.m.poll(), [])
        self.now += .101
        after = self.m.poll()
        self.assertEqual(after[-2:], [build_cast_visual_probe(RETURN_ROOT, ACTOR, 0, routine=0x101),
                                      build_cast_visual_probe(cannon.BARREL, target, 0, routine=0x101)])
        self.assertEqual(self.e.state['buffs'][str(ACTOR)][str(WASH_POSE)]['until'], self.now+5)
        self.assertEqual(self.m.poll(), [])

        self.now += 3
        self.sample()
        self.c.handle_request(0x172, selected_cast(cannon.WASH, 4, selected=target))
        self.assertIn('wash', group['cannon'])
        self.assertIn(build_npc_leave(target), self.m.clear_group(cannon.ROOT))
        self.now += 3
        self.assertEqual(self.m.poll(), [])

    def _sheyue_launch_query(self):
        import fashion_sheyue as cannon

        self.start(book=20162611)
        self.queue(spell=cannon.ROOT);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        target, = self.m.groups[cannon.ROOT]['actors']
        self._sheyue_wash_to_launch_query(target,2)
        return target

    def _sheyue_wash_to_launch_query(self,target,flow):
        from fashion_sheyue import WASH
        from fashion_sheyue_firing import RETURN_ROOT

        self.sample()
        self.c.handle_request(0x172,selected_cast(WASH,flow,selected=target))
        self.now+=2.766
        self.sample(facing=[1.,0.],air=False)
        self.m.poll()
        self.now+=.101
        self.assertTrue(any(int.from_bytes(p[12:16],'big')==RETURN_ROOT for p in self.m.poll()))

    def test_sheyue_wash_launch_glide_descent_and_observed_ground_cleanup(self):
        from random import Random
        import fashion_sheyue as cannon
        from fashion_sheyue_flight import AIR_CHOICE, DESCENT, DESCENT_POSE, GLIDE, LAND, LAUNCH_LOCK
        from native_buff_protocol import build_buff_add, build_buff_remove

        self._sheyue_launch_query()
        denied=self.c.handle_request(0x172,selected_cast(GLIDE,3))
        self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
        self.assertEqual(self.m.poll(),[])
        query=next(v['payload'] for v in reversed(self.sent) if v['type']=='npc_height_query')
        self.assertEqual([(p['x'],p['y']) for p in query['points']],[(x,20000) for x in range(10000,5999,-1000)])
        self.height()
        out=self.m.poll()
        launch,=[p for p in out if p[4:8]==b'\0\0\x01\x5f']
        self.assertEqual((int.from_bytes(launch[12:16],'big'),launch[37:42]),(20162663,b'\x02\x36\0\x1f\0'))
        self.assertEqual(launch[44],5)
        end=launch[85:95]
        self.assertEqual([int.from_bytes(end[i:i+3],'big') for i in (0,3,6)],[6000,20000,2500])
        locked=self.e.state['buffs'][str(ACTOR)][str(LAUNCH_LOCK)]
        self.assertIn(build_buff_add(ACTOR,LAUNCH_LOCK,ACTOR,locked['serial'],0,statuses=((22,1),),run_forever=True),out)
        self.now+=3.499
        self.sample(x=6000,z=5000,air=True)
        self.assertEqual(self.m.poll(),[])
        self.now+=.002
        self.sample(x=6000,z=5000)
        self.assertEqual(self.m.poll(),[])
        self.sample(x=6000,z=5000,air=True)
        automatic,=[p for p in self.m.poll() if p[4:8]==b'\0\0\x01\x5f']
        self.assertEqual((int.from_bytes(automatic[12:16],'big'),automatic[38],struct.unpack_from('>i',automatic,39)[0]),
                         (20162664,46,1000))
        current=self.e.state['buffs'][str(ACTOR)]
        choice=current[str(AIR_CHOICE)]
        self.assertEqual(choice['until'],self.now+60)
        self.assertEqual(cannon.source()['air_choice_behavior']['dynamic_skill']['mSkillLevelGroups'],[DESCENT])
        denied=self.c.handle_request(0x172,selected_cast(GLIDE,4))
        self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
        self.assertIn(build_npc_leave(self.m.groups[cannon.ROOT]['actors'][0]),self.m.clear_group(cannon.ROOT))
        self.assertIsNotNone(self.m.sheyue_flight)
        self.now+=1.501
        self.sample(x=6080,z=4850,air=True)
        glide,cd=self.c.handle_request(0x172,selected_cast(GLIDE,5))
        self.assertEqual((int.from_bytes(glide[12:16],'big'),glide[38],struct.unpack_from('>i',glide,39)[0]),(GLIDE,46,100))
        self.assertIn(CooldownRow(1,GLIDE,300,300),decode_cooldown(cd)[1])
        self.assertEqual(self.c.handle_request(0x172,selected_cast(GLIDE,5)),[])
        early=self.c.handle_request(0x172,selected_cast(GLIDE,6))
        self.assertEqual(int.from_bytes(early[0][4:8],'big'),0x17d)
        self.now+=.301
        self.sample(x=6140,z=4200,air=True)
        descent=selected_cast(DESCENT,7)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            denied=self.c.handle_request(0x172,descent)
        self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
        self.assertIsNone(self.m.sheyue_flight.stage)
        packets=self.c.handle_request(0x172,descent)
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in packets if p[4:8]==b'\0\0\x01\x5f'],
                         [DESCENT,20162651])
        self.assertIn(build_buff_remove(ACTOR,AIR_CHOICE,choice['serial']),packets)
        pose=self.e.state['buffs'][str(ACTOR)][str(DESCENT_POSE)]
        self.assertIn(build_buff_add(ACTOR,DESCENT_POSE,ACTOR,pose['serial'],0,statuses=((54,1),),run_forever=True),
                      packets)
        self.now+=1.999
        self.sample(x=6150,z=3800,air=True)
        self.assertEqual(self.m.poll(),[])
        self.now+=.002
        continued,=self.m.poll()
        self.assertEqual((int.from_bytes(continued[12:16],'big'),continued[33:35],continued[38],
                          struct.unpack_from('>i',continued,39)[0]),(20162652,b'\0\7',46,800))
        self.now+=.3
        self.sample(x=6150,air=False)
        self.assertEqual(self.m.poll(),[])
        self.e.cosmetic_rng.seed(next(i for i in range(100) if Random(i).randint(0,100)>=66))
        before=self.e.cosmetic_rng.getstate()
        landing=selected_cast(LAND,8,selected=100011)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            denied=self.c.handle_request(0x172,landing)
        self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
        self.assertEqual(self.e.cosmetic_rng.getstate(),before)
        landed=self.c.handle_request(0x172,landing)
        self.assertIn(build_buff_remove(ACTOR,DESCENT_POSE,pose['serial']),landed)
        visual,=[p for p in landed if p[4:8]==b'\0\0\x01\x5f']
        self.assertEqual((int.from_bytes(visual[12:16],'big'),visual[43:45]),(LAND,b'\x3a\4'))
        self.assertIn(CooldownRow(1,LAND,3000,3000),decode_cooldown(landed[-1])[1])
        self.assertIn(CooldownRow(0,9,1000,1000),decode_cooldown(landed[-1])[1])
        self.assertIsNone(self.m.sheyue_flight)
        self.assertNotIn(str(AIR_CHOICE),self.e.state['buffs'][str(ACTOR)])
        self.assertEqual(self.c.handle_request(0x172,landing),[])

    def test_sheyue_dive_landing_requests_wait_for_ground_and_run_original_outcomes(self):
        from random import Random
        from fashion_sheyue_flight import AIR_CHOICE, DESCENT_POSE, DIVE, LAND, LANDING_LOCK
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_add, build_buff_remove

        target=self._sheyue_launch_query()
        cases=((1,0,24,2.800,False),(2,25,50,3.833,False),(3,51,65,3.833,False),(3,51,65,3.833,True))
        for strike,low,high,delay,cancelled in cases:
            with self.subTest(strike=strike,cancelled=cancelled):
                if cancelled:
                    target=self._sheyue_launch_query()
                elif strike>1:
                    self.now+=6
                    self._sheyue_wash_to_launch_query(target,strike+2)
                self.height()
                self.m.poll()
                self.now+=3.501
                self.sample(x=6000,z=5000,air=True)
                self.m.poll()
                self.now+=1.501
                self.sample(x=6000,z=4700,air=True)
                base_flow=10*strike
                denied=self.c.handle_request(0x172,selected_cast(LAND,base_flow,selected=target))
                self.assertEqual(int.from_bytes(denied[0][4:8],'big'),0x17d)
                packets=self.c.handle_request(0x172,selected_cast(DIVE,base_flow+1,selected=target))
                self.assertEqual([int.from_bytes(p[12:16],'big') for p in packets if p[4:8]==b'\0\0\x01\x5f'],
                                 [DIVE,20162666])
                active=self.e.state['buffs'][str(ACTOR)]
                self.assertNotIn(str(AIR_CHOICE),active)
                pose=active[str(DESCENT_POSE)]
                landing=selected_cast(LAND,base_flow+2,selected=target)
                self.assertEqual(self.c.handle_request(0x172,landing),[])
                self.assertEqual(self.c.handle_request(0x172,landing),[])
                self.assertEqual(self.m.poll(),[])
                self.now+=2.001
                self.sample(x=6000,z=3200,air=True)
                continuation,=self.m.poll()
                self.assertEqual((int.from_bytes(continuation[12:16],'big'),continuation[38]),(20162667,46))
                self.assertEqual(self.m.poll(),[])
                seed=next(i for i in range(100) if low<=Random(i).randint(0,100)<=high)
                self.e.cosmetic_rng.seed(seed)
                self.sample(x=6000,air=False)
                landed=self.m.poll()
                self.assertIn(build_buff_remove(ACTOR,DESCENT_POSE,pose['serial']),landed)
                visual,=[p for p in landed if p[4:8]==b'\0\0\x01\x5f']
                self.assertEqual((int.from_bytes(visual[12:16],'big'),visual[43:45]),(LAND,bytes([58,strike])))
                self.assertEqual(self.e.state['buffs'][str(ACTOR)][str(LANDING_LOCK)]['until'],self.now+6)
                self.now+=delay-.001
                self.sample(x=6000,air=False)
                self.assertEqual(self.m.poll(),[])
                self.now+=.002
                self.sample(x=6000,air=False)
                if cancelled:
                    self.e.cancel('interrupt')
                    lock=self.e.state['buffs'][str(ACTOR)][str(LANDING_LOCK)]
                    self.assertEqual(self.m.poll(),[build_buff_remove(ACTOR,LANDING_LOCK,lock['serial'])])
                    self.assertNotIn(str(LANDING_LOCK),self.e.state['buffs'][str(ACTOR)])
                else:
                    loop=self.m.poll()
                    visual,=[p for p in loop if p[4:8]==b'\0\0\x01\x5f']
                    self.assertEqual(int.from_bytes(visual[12:16],'big'),LAND+strike)
                    bid=400113+strike
                    buff=self.e.state['buffs'][str(ACTOR)][str(bid)]
                    self.assertIn(build_buff_add(ACTOR,bid,ACTOR,buff['serial'],0,statuses=((12,1),(54,1)),
                                                 run_forever=True),loop)
                    exited=[]
                    outgoing(self.e,dict(id=95125,fixed_categories=(0,0,0,0)),self.e.state,
                             dict(scope=self.e.scope),exited,copy.deepcopy(self.e.state))
                    self.assertIn(build_buff_remove(ACTOR,bid,buff['serial']),exited)
                self.assertIsNone(self.m.sheyue_flight)
                self.assertEqual(self.m.poll(),[])

    def test_sheyue_wash_launch_rejects_blocked_path_moved_origin_and_old_cannon(self):
        import fashion_sheyue as cannon
        from fashion_sheyue_flight import LAUNCH_LOCK

        target=self._sheyue_launch_query()
        for flow,reason in enumerate(('height','origin','cleared'),2):
            with self.subTest(reason=reason):
                if flow!=2:
                    self.now+=6
                    self._sheyue_wash_to_launch_query(target,flow)
                self.height(delta=1200 if reason=='height' else 0)
                if reason=='origin':
                    self.sample(x=10061,air=False)
                elif reason=='cleared':
                    self.m.clear_group(cannon.ROOT)
                self.assertEqual(self.m.poll(),[])
                self.assertIsNone(self.m.sheyue_flight)
                self.assertNotIn(str(LAUNCH_LOCK),self.e.state['buffs'][str(ACTOR)])

    def test_couch_sit_and_stand_are_bound_to_original_model_and_pose(self):
        from fashion_couch import ROOT as couch,SIT,STAND,POSE,SHOW
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe
        import math

        for gender,delay,stand_ms in ((0,7.91,13500),(1,9.534,13300),(2,5.01,10130)):
            with self.subTest(gender=gender):
                self.start(gender,book=couch)
                self.queue(spell=couch);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                actor,=self.m.groups[couch]['actors']
                for bad in (selected_cast(SIT[(gender+1)%3],selected=actor),selected_cast(SIT[gender],selected=actor+1)):
                    out=self.c.handle_request(0x172,bad)
                    self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
                raw=selected_cast(SIT[gender],selected=actor)
                out=self.c.handle_request(0x172,raw)
                self.assertIn(build_cast_visual_probe(SIT[gender],ACTOR,2,routine=0x101,caster_direction=0.,target=actor),out)
                own=self.e.state['buffs'][str(ACTOR)]
                self.assertNotIn('400262',own)
                self.assertIn(build_buff_add(ACTOR,POSE,ACTOR,own[str(POSE)]['serial'],0,
                                            statuses=((12,1),(54,1)),run_forever=True),out)
                pose=own[str(POSE)]
                self.assertIn(str(SHOW),own)
                self.assertEqual(self.c.handle_request(0x172,raw),[])
                self.now+=delay-.01;self.sample()
                deny=self.c.handle_request(0x172,selected_cast(STAND,3))
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in deny))
                self.now+=.02;self.sample()
                out=self.c.handle_request(0x172,selected_cast(STAND,3))
                self.assertIn(build_cast_visual_probe(STAND,ACTOR,3,routine=0x101,caster_direction=math.pi),out)
                self.assertIn(build_buff_remove(ACTOR,POSE,pose['serial']),out)
                own=self.e.state['buffs'][str(ACTOR)]
                self.assertFalse({str(POSE),str(SHOW)}&own.keys())
                self.assertEqual(own['400266']['until'],self.now+stand_ms/1000)
                self.assertIn(build_buff_remove(ACTOR,400266,own['400266']['serial']),self.m.clear())

    def test_wenxin_stage_commits_with_reciprocal_original_buff_sources(self):
        from fashion_wenxin import ROOT as wenxin, LOCK, OCCUPIED, POSE, READY, STAGE
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe

        self.start(book=wenxin)
        self.queue(spell=wenxin);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[wenxin]
        target,=group['actors']
        ready=self.e.state['buffs'][str(ACTOR)][str(READY)]
        denied=self.c.handle_request(0x172,selected_cast(STAGE,selected=target+1))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        raw=selected_cast(STAGE,selected=target)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            denied=self.c.handle_request(0x172,raw)
        self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x161,0x162,0x4269,0x15f) for p in denied))
        self.assertIs(self.e.state['buffs'][str(ACTOR)][str(READY)],ready)
        self.assertNotIn((ACTOR,STAGE),self.m.cooldowns)
        out=self.c.handle_request(0x172,raw)
        self.assertIn(build_cast_visual_probe(STAGE,ACTOR,2,routine=0x101,caster_direction=0.,target=target),out)
        active=self.e.state['buffs'][str(ACTOR)]
        self.assertNotIn(str(READY),active)
        self.assertIn(build_buff_remove(ACTOR,READY,ready['serial']),out)
        for bid,statuses in ((POSE,((12,1),(54,1))),(LOCK,((29,1),))):
            row=active[str(bid)]
            self.assertEqual((row['source'],row['until']),(target,self.now+300))
            self.assertIn(build_buff_add(ACTOR,bid,target,row['serial'],300000,statuses=statuses),out)
        seat,=[p for p in out if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==OCCUPIED]
        serial=int.from_bytes(seat[36:40],'big')
        self.assertIn(build_buff_add(target,OCCUPIED,ACTOR,serial,0,run_forever=True),out)
        self.assertEqual(self.m.cooldowns[(ACTOR,STAGE)],self.now+5)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        cleanup=self.m.clear()
        self.assertIn(build_npc_leave(target),cleanup)
        self.assertIn(build_buff_remove(target,OCCUPIED,serial),cleanup)
        self.assertFalse({str(POSE),str(LOCK)}&active.keys())

    def test_wenxin_original_pose_exit_releases_the_stage_lock_and_seat(self):
        from fashion_wenxin import ROOT as wenxin, LOCK, OCCUPIED, POSE, STAGE
        from literal_skill_books import outgoing
        from native_buff_protocol import build_buff_remove

        self.start(book=wenxin)
        self.queue(spell=wenxin)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[wenxin]
        target, = group['actors']
        opened = self.c.handle_request(0x172, selected_cast(STAGE, selected=target))
        seat, = [p for p in opened if struct.unpack_from('>I', p, 4)[0] == 0x161
                 and struct.unpack_from('>I', p, 24)[0] == OCCUPIED]
        remove_seat = build_buff_remove(target, OCCUPIED, struct.unpack_from('>I', seat, 36)[0])
        owned = self.e.state['buffs'][str(ACTOR)]
        remove_lock = build_buff_remove(ACTOR, LOCK, owned[str(LOCK)]['serial'])
        remove_pose = build_buff_remove(ACTOR, POSE, owned[str(POSE)]['serial'])
        self.assertEqual(self.m.poll(), [])

        exit_packets = []
        event = dict(id=95125, fixed_categories=(0, 0, 0, 0))
        outgoing(self.e, event, self.e.state, dict(scope=group['scope']), exit_packets, copy.deepcopy(self.e.state))
        self.assertIn(remove_pose, exit_packets)
        self.assertEqual(self.m.poll(), [remove_lock, remove_seat])
        self.assertNotIn(str(LOCK), owned)
        self.assertIn('400256', owned)
        self.assertIs(self.m.groups[wenxin], group)
        self.assertEqual(self.m.poll(), [])
        self.assertNotIn(remove_seat, self.m.clear())

    def test_wenxin_stage_requires_unexpired_event_tag_and_original_range(self):
        from fashion_wenxin import ROOT as wenxin, READY, STAGE

        self.start(book=wenxin)
        self.queue(spell=wenxin);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[wenxin]
        request=selected_cast(STAGE,selected=group['actors'][0])
        self.sample(x=10721)
        denied=self.c.handle_request(0x172,request)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.now=group['wenxin']['until'];self.sample()
        denied=self.c.handle_request(0x172,request)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.assertIn(str(READY),self.e.state['buffs'][str(ACTOR)])
        self.assertNotIn((ACTOR,STAGE),self.m.cooldowns)

    def test_wenxin_invite_and_join_use_the_current_table_on_both_connections(self):
        import fashion_wenxin as wenxin
        import fashion_wenxin_reading as reading
        from emulate_empty_actor import CPU
        from native_buff_protocol import build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        self.start(book=wenxin.ROOT)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32)
        unrelated, _, _ = self.guest(registry, ACTOR+2, 'f'*32)
        member = guest.team_member
        guest.team_member = lambda: dict(member(), x=10000, y=20000)
        guest.team._publish()
        self.queue(spell=wenxin.ROOT)
        self.height();self.assertEqual(self.m.poll(), []);self.space();self.m.poll()
        group = self.m.groups[wenxin.ROOT]
        table, = group['actors']
        entry, store = guest.active[0].entry_skills, guest.active[2].store

        def cast(coordinator, spell, flow, target):
            raw = selected_cast(spell, flow, selected=target)
            return coordinator.handle_request(0x172, raw[:16]+struct.pack('>Q', coordinator.role['actor_id'])+raw[24:])

        def mids(packets):
            return [int.from_bytes(p[4:8], 'big') for p in packets]

        self.assertIn(0x17d, mids(cast(self.c, wenxin.INVITE, 2, ACTOR+1)))
        self.assertIn(0x17d, mids(cast(guest, wenxin.JOIN, 2, table)))
        self.assertIn(0x15f, mids(cast(self.c, wenxin.STAGE, 3, table)))
        own = self.e.state['buffs'][str(ACTOR)]
        self.assertEqual(own[str(wenxin.INVITE_READY)]['source'], table)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(self.c, wenxin.INVITE, 4, ACTOR+1)))
        self.assertEqual(guest.fashion_summons.poll(), [])
        self.assertIn(0x15f, mids(cast(self.c, wenxin.INVITE, 4, ACTOR+1)))
        shown = guest.fashion_summons.poll()
        self.assertIn(group['wenxin']['spawn'], shown)
        self.assertEqual(unrelated.fashion_summons.poll(), [])
        invited = entry.state['buffs'][str(ACTOR+1)][str(wenxin.INVITED)]
        self.assertEqual((invited['source'], invited['until']), (ACTOR, self.now+30))
        self.assertNotIn(wenxin.ROOT, guest.profile.get('_literal_book_skills', ()))

        self.assertIn(0x17d, mids(cast(guest, wenxin.JOIN, 5, table+1)))
        self.assertTrue(update(position=[10721, 20000, 1500, 0], physical_position=[10721, 20000, 3000]))
        self.assertIn(0x17d, mids(cast(guest, wenxin.JOIN, 6, table)))
        self.assertTrue(update())
        with patch.object(store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(guest, wenxin.JOIN, 7, table)))
        self.assertNotIn('guest', group['wenxin'])
        self.assertEqual(self.m.poll(), [])

        opened = cast(guest, wenxin.JOIN, 7, table)
        guest_visual = build_cast_visual_probe(wenxin.JOIN, ACTOR+1, 7, routine=0x101,
                                              caster_direction=0., target=table)
        self.assertIn(guest_visual, opened)
        self.assertEqual(mids(opened).count(0x15f), 1)
        relayed = self.m.poll()
        self.assertIn(guest_visual, relayed)
        self.assertEqual(self.m.poll(), [])
        active = entry.state['buffs'][str(ACTOR+1)]
        self.assertIn(bytes.fromhex(active[str(wenxin.GUEST_POSE)]['literal_native_add']), relayed)
        self.assertNotIn(str(wenxin.INVITED), active)
        self.assertEqual(active[str(wenxin.GUEST_POSE)]['source'], table)
        self.assertEqual(active[str(wenxin.LOCK)]['source'], table)
        self.assertIn(str(wenxin.POSE), self.e.state['buffs'][str(ACTOR)])

        self.assertIn(0x17d, mids(cast(guest, reading.AGREE, 8, table)))
        self.assertIn(0x17d, mids(cast(guest, reading.GUEST_START, 13, table)))
        self.assertIn(0x15f, mids(cast(self.c, reading.BEGIN, 9, table)))
        self.assertIn(0x17d, mids(cast(self.c, reading.HOST_START, 13, table)))
        self.assertIn(0x17d, mids(cast(self.c, reading.DRAW, 10, table)))
        self.assertIn(0x161, mids(guest.fashion_summons.poll()))
        self.assertIn(0x17d, mids(cast(guest, reading.HOST_START, 13, table)))
        ready, = cast(guest, reading.GUEST_START, 13, table)
        self.assertEqual(ready, build_cast_visual_probe(reading.GUEST_START, ACTOR+1, 13,
                                                       routine=0x101, caster_direction=0.))
        self.assertEqual(CPU(ready[12:]).run(0x3BEFEF0), (0, len(ready)-12))
        self.assertEqual(cast(guest, reading.GUEST_START, 13, table), [])
        self.assertEqual(store.state.fashion_lot, {})
        with patch.object(store, '_commit', side_effect=OSError('write failure')):
            self.assertIn(0x17d, mids(cast(guest, reading.AGREE, 11, table)))
        self.assertIn(0x17d, mids(cast(self.c, reading.DRAW, 10, table)))
        self.assertIn(0x161, mids(cast(guest, reading.AGREE, 11, table)))
        self.assertIn(0x161, mids(self.m.poll()))
        self.assertIn(0x17d, mids(cast(self.c, reading.GUEST_START, 13, table)))
        self.assertEqual(mids(cast(self.c, reading.HOST_START, 13, table)), [0x15f])
        self.assertIn(reading.LOT_NOTICE, mids(cast(self.c, reading.DRAW, 12, table)))
        self.assertIn(reading.LOT_NOTICE, mids(cast(guest, reading.DRAW, 12, table)))
        self.assertIn(str(reading.HOST_PANEL), self.e.state['buffs'][str(ACTOR)])

        cleanup = self.m.clear_group(wenxin.ROOT)
        self.assertIn(build_npc_leave(table), cleanup)
        self.assertTrue(set(group['wenxin']['guest'].owner_removals) <= set(cleanup))
        removed = guest.fashion_summons.poll()
        self.assertIn(build_buff_remove(ACTOR+1, wenxin.INVITED, invited['serial']), opened)
        self.assertIn(build_npc_leave(table), removed)
        active = entry.state['buffs'][str(ACTOR+1)]
        self.assertFalse({str(wenxin.GUEST_POSE), str(wenxin.LOCK), str(reading.GUEST_PANEL),
                          str(reading.GUEST_READY)} & active.keys())
        self.assertIn(0x17d, mids(cast(guest, reading.GUEST_START, 14, table)))
        self.assertEqual(guest.fashion_summons.poll(), [])

    def test_wenxin_old_invite_expires_and_owner_leaving_invalidates_a_fresh_offer(self):
        import fashion_wenxin as wenxin
        from literal_skill_books import outgoing
        from native_raid_team import Registry

        self.start(book=wenxin.ROOT)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32)
        member = guest.team_member
        guest.team_member = lambda: dict(member(), x=10000, y=20000)
        guest.team._publish()
        self.queue(spell=wenxin.ROOT)
        self.height();self.assertEqual(self.m.poll(), []);self.space();self.m.poll()
        group = self.m.groups[wenxin.ROOT]
        table, = group['actors']
        self.c.handle_request(0x172, selected_cast(wenxin.STAGE, 2, selected=table))
        self.c.handle_request(0x172, selected_cast(wenxin.INVITE, 3, selected=ACTOR+1))
        self.assertTrue(guest.fashion_summons.poll())
        self.now += 30
        self.assertIn(build_npc_leave(table), guest.fashion_summons.poll())
        self.sample()
        self.assertTrue(update())
        self.c.handle_request(0x172, selected_cast(wenxin.INVITE, 4, selected=ACTOR+1))
        self.assertTrue(guest.fashion_summons.poll())

        event = dict(id=95125, fixed_categories=(0, 0, 0, 0))
        outgoing(self.e, event, self.e.state, dict(scope=group['scope']), [], copy.deepcopy(self.e.state))
        raw = selected_cast(wenxin.JOIN, 5, selected=table)
        raw = raw[:16]+struct.pack('>Q', ACTOR+1)+raw[24:]
        denied = guest.handle_request(0x172, raw)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertIn(build_npc_leave(table), guest.fashion_summons.poll())
        self.assertNotIn('guest', group['wenxin'])

    def test_wenxin_solo_draw_uses_native_codec_and_keeps_the_same_weekly_lot(self):
        import fashion_wenxin as wenxin
        import fashion_wenxin_reading as reading
        from emulate_empty_actor import CPU, OUTPUT
        from native_purchase_store import PurchaseStore
        from skill_protocol import build_cast_visual_probe

        self.start(book=wenxin.ROOT)
        self.c.role['name'] = '问心客'
        wall = 1700000000
        self.store.wall_clock = lambda: wall
        self.queue(spell=wenxin.ROOT)
        self.height();self.assertEqual(self.m.poll(), []);self.space();self.m.poll()
        group = self.m.groups[wenxin.ROOT]
        table, = group['actors']
        self.c.handle_request(0x172, selected_cast(wenxin.STAGE, 2, selected=table))
        start = selected_cast(reading.HOST_START, 7)
        denied = self.c.handle_request(0x172, start)
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in denied])
        self.assertIn(0x161, [int.from_bytes(p[4:8], 'big')
                             for p in self.c.handle_request(0x172, selected_cast(reading.BEGIN, 3))])
        with patch.object(self.store, '_commit') as commit:
            started, = self.c.handle_request(0x172, start)
            commit.assert_not_called()
        self.assertEqual(started, build_cast_visual_probe(reading.HOST_START, ACTOR, 7,
                                                          routine=0x101, caster_direction=0.))
        self.assertEqual(CPU(started[12:]).run(0x3BEFEF0), (0, len(started)-12))
        draw = selected_cast(reading.DRAW, 4)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            failed = self.c.handle_request(0x172, draw)
        self.assertNotIn(reading.LOT_NOTICE, [int.from_bytes(p[4:8], 'big') for p in failed])
        self.assertEqual(self.store.state.fashion_lot, {})
        with patch.object(reading.secrets, 'randbelow', side_effect=(999, 73)):
            results = self.c.handle_request(0x172, draw)
        result, = (p for p in results if int.from_bytes(p[4:8], 'big') == reading.LOT_NOTICE)
        cpu = CPU(result[12:])
        self.assertEqual(cpu.run(0x3bde2f0), (0, len(result)-12))
        self.assertEqual(struct.unpack('<iQ8i', cpu.bytes(OUTPUT, 0x2c)),
                         (101, table, wall, wall+168*3600, 10020, 20000, 0, 10001, 73, 0))
        actor_name = '问心客'.encode('utf-8')+b'\0'
        self.assertEqual(cpu.bytes(OUTPUT+0x2c, len(actor_name)), actor_name)
        self.assertEqual(cpu.bytes(OUTPUT+0x4c, 1), b'\0')

        reopened = PurchaseStore(self.store.path, ACTOR, self.store.policies, wall_clock=lambda: wall)
        self.assertEqual(reopened.state.fashion_lot, dict(id=101, time=wall, angle=73))
        draft = copy.deepcopy(reopened.state)
        with patch.object(reading.secrets, 'randbelow', side_effect=(0, 120)):
            self.assertEqual(reading.draw_once(draft, wall+168*3600-1), reopened.state.fashion_lot)
            self.assertEqual(reading.draw_once(draft, wall+168*3600), dict(id=1, time=wall+168*3600, angle=120))
        output = self.c.handle_request(0x172, selected_cast(reading.DRAW, 5))
        self.assertIn(result, output)
        closed = self.c.handle_request(0x172, selected_cast(reading.END, 6))
        self.assertIn(0x162, [int.from_bytes(p[4:8], 'big') for p in closed])
        self.assertIn(str(wenxin.POSE), self.e.state['buffs'][str(ACTOR)])
        denied = self.c.handle_request(0x172, selected_cast(reading.HOST_START, 8))
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in denied])

    def test_ruxi_sing_commits_original_model_status_and_owned_stage_response(self):
        from fashion_ruxi import ROOT as ruxi, SING
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_system_chat import SYSTEM_NOTICE
        from skill_protocol import build_cast_visual_probe

        for gender, expected in enumerate(({400288:64000}, {400288:70000,400284:64000},
                                          {400288:70000,400284:64000})):
            with self.subTest(gender=gender):
                self.start(gender,book=ruxi)
                self.queue(spell=ruxi);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
                group=self.m.groups[ruxi]
                target,=group['actors']
                raw=selected_cast(SING,selected=target)
                before=copy.deepcopy(self.e.state)
                prior_serial=self.e.serial
                with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                    denied=self.c.handle_request(0x172,raw)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in denied],[0x17d,SYSTEM_NOTICE])
                self.assertEqual(self.e.state,before)
                self.assertEqual(self.e.serial,prior_serial)
                self.assertNotIn((ACTOR,SING),self.m.cooldowns)
                out=self.c.handle_request(0x172,raw)
                self.assertIn(build_cast_visual_probe(SING,ACTOR,2,routine=0x101,caster_direction=0.,target=target),out)
                self.assertIn(build_cast_visual_probe(20164147,target,2,routine=0x101),out)
                self.assertEqual(self.m.cooldowns[(ACTOR,SING)],self.now+70)
                cd=[p for p in self.m.sync_cooldown() if CooldownRow(1,SING,70000,70000) in decode_cooldown(p)[1]]
                self.assertEqual(len(cd),1)
                self.assertIn(cd[0],out)
                owned=self.e.state['buffs'][str(ACTOR)]
                self.assertEqual(set(map(int,owned))&{400284,400288},set(expected))
                for bid, ms in expected.items():
                    state=owned[str(bid)]
                    self.assertEqual((state['source'],state['until']),(ACTOR,self.now+ms/1000))
                    statuses=((12,1),(54,1)) if bid==400288 else ()
                    self.assertIn(build_buff_add(ACTOR,bid,ACTOR,state['serial'],ms,statuses=statuses),out)
                self.assertEqual(self.c.handle_request(0x172,raw),[])
                self.assertEqual(int.from_bytes(self.c.handle_request(0x172,selected_cast(SING,flow=3,selected=target))[0][4:8],'big'),0x17d)
                cleanup=self.m.clear()
                for bid in expected:
                    serial=next(n for _, b, n in group['owned_buffs'] if b==bid)
                    self.assertIn(build_buff_remove(ACTOR,bid,serial),cleanup)
                self.assertIn(build_npc_leave(target),cleanup)

    def test_ruxi_audience_reactions_light_the_committed_stage(self):
        from fashion_ruxi import AUDIENCE, LIGHT, PERFORMER, REACTIONS, ROOT as ruxi, SING
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        def opcode(packet):
            return struct.unpack_from('>I', packet, 4)[0]

        self.start(book=ruxi)
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, ACTOR, SCENE)
        guest, update, _ = self.guest(registry, ACTOR+1, 'e'*32)
        self.queue(spell=ruxi)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[ruxi]
        target, = group['actors']
        guest_manager = guest.fashion_summons
        audience = registry.ruxi_audience

        def react(spell, flow, selected=ACTOR):
            request = selected_cast(spell, flow, selected=selected)
            raw = request[:16] + struct.pack('>Q', ACTOR+1) + request[24:]
            return guest.handle_request(0x172, raw)

        self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 1)))
        self.assertTrue(update(position=[10701, 20000, 1500, 0], physical_position=[10701, 20000, 3000]))
        far = guest_manager.poll()
        self.assertNotIn(guest.team.lease.token, audience.permits)
        self.assertIn(group['ruxi']['spawn'], far)
        for packet in far:
            guest.send_owned_response(guest.connection, packet)
        song = self.c.handle_request(0x172, selected_cast(SING, selected=target))
        watched = guest_manager.poll()
        self.assertTrue(all(packet in watched for packet in song if opcode(packet) == 0x15f))
        self.assertNotIn(guest.team.lease.token, audience.permits)
        self.assertTrue(update())
        first = guest_manager.poll()
        permit = audience.permits[guest.team.lease.token]
        self.assertIn(build_buff_add(ACTOR+1, AUDIENCE, ACTOR, permit.serial, 5000), first)
        pose = self.e.state['buffs'][str(ACTOR)][str(PERFORMER)]
        self.assertIn(build_buff_add(ACTOR, PERFORMER, ACTOR, pose['serial'], 64000), watched)
        self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 2, selected=target)))
        self.assertTrue(update(position=[11201, 20000, 1500, 0], physical_position=[11201, 20000, 3000]))
        self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 2)))
        self.assertTrue(update())
        with patch.object(guest.active[2].store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 3)))
        self.assertNotIn('light', group['ruxi'])

        for index, spell in enumerate(REACTIONS, 3):
            if index > 3:
                self.now += 3
                self.sample()
                self.assertTrue(update())
                guest_manager.poll()
            out = react(spell, index)
            visual = build_cast_visual_probe(spell, ACTOR+1, index, routine=0x101, caster_direction=0., target=ACTOR)
            self.assertIn(visual, out)
            serial, until = group['ruxi']['light']
            self.assertEqual(until, self.now + 20)
            light = build_buff_add(target, LIGHT, ACTOR, serial, 20000)
            host_updates = self.m.poll()
            self.assertIn(light, host_updates)
            self.assertIn(visual, host_updates)
            queued, = [packet for packet in guest_manager.poll() if packet == light]
            self.assertIn(0x17d, map(opcode, react(REACTIONS[-1], 10+index)))

        self.assertIn(build_npc_leave(target), guest_manager.clear())
        self.now += 10
        self.sample()
        self.assertTrue(update())
        late = guest_manager.poll()
        self.assertIn(group['ruxi']['spawn'], late)
        self.assertIn(build_buff_add(target, LIGHT, ACTOR, serial, 10000), late)
        for packet in late:
            guest.send_owned_response(guest.connection, packet)
        self.c.npcs.scene = 'f'*32
        with patch('native_local_server.wire') as wire:
            self.assertTrue(guest.send_owned_response(guest.connection, queued))
            wire.assert_not_called()
        self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 29)))
        self.c.npcs.scene = SCENE
        self.assertIn(build_buff_remove(target, LIGHT, serial), self.m.clear())
        cleanup = guest_manager.poll()
        self.assertIn(build_npc_leave(target), cleanup)
        self.assertIn(build_buff_remove(ACTOR, PERFORMER, pose['serial']), cleanup)
        self.assertNotIn(guest.team.lease.token, audience.permits)
        self.assertIn(0x17d, map(opcode, react(REACTIONS[0], 30)))

    def test_ruxi_right_click_dismisses_only_the_current_sing_permission(self):
        from fashion_ruxi import ROOT as ruxi, READY, SING
        from native_buff_protocol import build_buff_remove

        self.start(book=ruxi)
        self.queue(spell=ruxi)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[ruxi]
        target, = group['actors']
        owned = self.e.state['buffs'][str(ACTOR)]
        serial = owned[str(READY)]['serial']
        opcode = 0x1a4
        self.c.npcs.handle_request = lambda mid, packet: [] if mid == opcode else None
        headers = (38, opcode, opcode, ACTOR, opcode)
        stale = struct.pack('>IIQQIIIH', *headers, READY, serial + 1, 1)
        foreign = struct.pack('>IIQQIIIH', 38, opcode, opcode, ACTOR + 1, opcode, READY, serial, 2)
        self.assertEqual(self.c.handle_request(opcode, stale), [])
        self.assertEqual(self.c.handle_request(opcode, foreign), [])
        self.assertIn(str(READY), owned)

        packet = struct.pack('>IIQQIIIH', *headers, READY, serial, 3)
        removal = build_buff_remove(ACTOR, READY, serial)
        self.assertEqual(self.c.handle_request(opcode, packet), [removal])
        self.assertNotIn(str(READY), owned)
        self.assertEqual(self.c.handle_request(opcode, packet), [])
        denied = self.c.handle_request(0x172, selected_cast(SING, selected=target))
        self.assertEqual(struct.unpack_from('>I', denied[0], 4)[0], 0x17d)
        self.assertIs(self.m.groups[ruxi], group)
        self.assertNotIn(removal, self.m.clear())

    def test_ruxi_performer_status_refreshes_near_its_own_stage(self):
        from fashion_ruxi import ROOT as ruxi, SING
        from native_buff_protocol import build_buff_add, build_buff_remove

        self.start(book=ruxi)
        self.queue(spell=ruxi)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[ruxi]
        target, = group['actors']
        self.c.handle_request(0x172, selected_cast(SING, selected=target))
        owned = self.e.state['buffs'][str(ACTOR)]
        performer = owned['400284']
        bind = owned['400288']
        self.assertEqual(self.m.poll(), [])

        self.now = performer['until'] - 1
        self.sample()
        updated = self.m.poll()
        renewed = owned['400284']
        self.assertIn(build_buff_remove(ACTOR, 400284, performer['serial']), updated)
        self.assertIn(build_buff_add(ACTOR, 400284, ACTOR, renewed['serial'], 64000), updated)
        self.assertEqual(renewed['until'], self.now + 64)
        self.assertIs(owned['400288'], bind)
        self.assertEqual(self.m.poll(), [])

        self.now = renewed['until'] - 1
        self.sample(x=10721)
        self.assertEqual(self.m.poll(), [])
        self.assertIs(owned['400284'], renewed)
        self.now = renewed['until']
        self.sample()
        self.assertEqual(self.m.poll(), [])
        self.assertIs(owned['400284'], renewed)
        cleanup = self.m.clear()
        self.assertIn(build_buff_remove(ACTOR, 400284, renewed['serial']), cleanup)
        self.assertNotIn(build_buff_remove(ACTOR, 400284, performer['serial']), cleanup)

    def test_ruxi_sing_requires_original_range_nonbattle_and_unexpired_permission(self):
        from fashion_ruxi import ROOT as ruxi, READY, SING

        self.start(book=ruxi)
        self.queue(spell=ruxi);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        target,=self.m.groups[ruxi]['actors']
        raw=selected_cast(SING,selected=target)
        denied=self.c.handle_request(0x172,selected_cast(SING,selected=target+1))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.sample(x=10721)
        denied=self.c.handle_request(0x172,raw)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.sample(battle=2)
        denied=self.c.handle_request(0x172,raw)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.now=self.e.state['buffs'][str(ACTOR)][str(READY)]['until']
        self.sample()
        denied=self.c.handle_request(0x172,raw)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in denied))
        self.assertNotIn((ACTOR,SING),self.m.cooldowns)

    def test_couch_enjoyment_generates_both_dancers_after_terrain_and_committed_write(self):
        from fashion_couch import ROOT as couch,SIT,DANCE,DANCER_BUFF
        from native_buff_protocol import build_buff_add,build_buff_remove

        self.start(1,book=couch)
        self.queue(spell=couch);self.height();self.assertEqual(self.m.poll(),[]);self.space();self.m.poll()
        group=self.m.groups[couch]
        self.c.handle_request(0x172,selected_cast(SIT[1],selected=group['actors'][0]))
        self.now+=9.54;self.sample()
        raw=selected_cast(DANCE,3)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.height(bad='20161043')
        rejected=self.m.poll()
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        self.assertNotIn('show',group['couch'])
        self.assertNotIn((ACTOR,DANCE),self.m.cooldowns)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.height(delta=7)
        with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
            output=self.m.poll()
        self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x58d,0x161,0x4269) for p in output))
        self.assertNotIn('show',group['couch'])
        self.assertNotIn((ACTOR,DANCE),self.m.cooldowns)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.height(delta=7)
        with patch.object(self.store,'_commit',wraps=self.store._commit) as writer:
            out=self.m.poll()
        self.assertEqual(writer.call_count,1)
        actors,due=group['couch']['show']
        spawns=[p[12:] for p in out if int.from_bytes(p[4:8],'big')==0x58d]
        self.assertEqual(len(spawns),2)
        for data,template,actor in zip(spawns,(20161043,20161044),actors,strict=True):
            delta=struct.unpack_from('>I',data,0x36)[0]-7
            self.assertEqual(struct.unpack_from('>Q',data,0x2e)[0],actor)
            self.assertEqual(struct.unpack_from('>i',data,0x41+delta)[0],template)
            self.assertEqual(struct.unpack_from('>i',data,0x21)[0],1507)
        self.assertIn(build_buff_add(actors[1],DANCER_BUFF,actors[1],1,0,run_forever=True),out)
        self.assertEqual(self.m.cooldowns[(ACTOR,DANCE)],self.now+45)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        self.now=due
        self.assertEqual(self.m.poll(),[build_buff_remove(actors[1],DANCER_BUFF,1),
                                       build_npc_leave(actors[1]),build_npc_leave(actors[0])])
        self.assertIs(self.m.groups[couch],group)

    def test_xueyi_original_birth_and_recast_replace_only_its_previous_carrier(self):
        from native_buff_protocol import build_buff_add
        spell=20201310
        self.start(book=2020089)
        previous=None
        for flow in (1,2):
            self.queue(flow,spell=spell)
            self.height();self.assertEqual(self.m.poll(),[]);self.space()
            out=self.m.poll()
            actor,=self.m.groups[spell]['actors']
            self.assertEqual(self.m.groups[spell]['templates'],(20186091,))
            spawn,=[p[12:]for p in out if p[4:8]==b'\0\0\x05\x8d']
            name_delta=struct.unpack_from('>I',spawn,0x36)[0]-7
            self.assertEqual(struct.unpack_from('>Q',spawn,0x2e)[0],actor)
            self.assertEqual(struct.unpack_from('>i',spawn,0x41+name_delta)[0],20186091)
            self.assertIn(build_buff_add(actor,401438,actor,1,299900),out)
            cooldown,=[p for p in out if p[4:8]==b'\0\0\x42\x69']
            self.assertEqual(decode_cooldown(cooldown)[1],[CooldownRow(1,spell,30000,30000)])
            if previous is not None:
                self.assertNotEqual(actor,previous)
                self.assertEqual(out[0],build_npc_leave(previous))
            previous=actor
            if flow==1:
                before=copy.deepcopy(self.m.groups)
                blocked=self.c.handle_request(0x172,request(2,spell=spell))
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in blocked))
                self.assertEqual(self.m.groups,before)
                self.now+=30;self.sample()
        self.now=self.m.groups[spell]['until']
        self.assertEqual(self.m.poll(),[build_npc_leave(actor)])
        self.assertEqual(self.m.poll(),[])

    def test_pinganye_three_original_births_and_remove_before_leave(self):
        from native_buff_protocol import build_buff_add, build_buff_remove
        spell=20182667
        for gender,tid,buff in ((0,20186001,400493),(1,20186002,400494),(2,20186003,400495)):
            with self.subTest(gender=gender):
                self.start(gender,book=spell)
                self.queue(spell=spell)
                self.height();self.assertEqual(self.m.poll(),[]);self.space()
                out=self.m.poll()
                actor,=self.m.groups[spell]['actors']
                spawn,=[p[12:]for p in out if p[4:8]==b'\0\0\x05\x8d']
                name_delta=struct.unpack_from('>I',spawn,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',spawn,0x41+name_delta)[0],tid)
                self.assertIn(build_buff_add(actor,buff,actor,1,299900),out)
                cd,=[p for p in out if p[4:8]==b'\0\0\x42\x69']
                self.assertEqual(decode_cooldown(cd)[1],[CooldownRow(1,spell,30000,30000)])
                expected=[build_buff_remove(actor,buff,1),build_npc_leave(actor)]
                if gender==0:
                    self.now+=30;self.sample()
                    self.queue(2,spell=spell);self.height();self.assertEqual(self.m.poll(),[]);self.space()
                    with patch.object(self.store,'_commit',side_effect=OSError('write failure')):
                        blocked=self.m.poll()
                    self.assertEqual(self.m.groups[spell]['actors'],(actor,))
                    self.assertFalse(any(p in blocked for p in expected))
                    self.queue(3,spell=spell);self.height();self.assertEqual(self.m.poll(),[]);self.space()
                    self.assertEqual(self.m.poll()[:2],expected)
                else:
                    self.now=self.m.groups[spell]['until']
                    self.assertEqual(self.m.poll(),expected)
                    self.assertEqual(self.m.poll(),[])

    def test_yipo_bamboo_uses_live_panda_and_original_gender_actions(self):
        from fashion_panda_bamboo import ACTION, ACTION_LOCK, ANIMATION_LOCK_MS
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_wear_skills import YIPO_ROOT
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe
        import test_fashion_spatial_cast as original

        for gender, lock_ms in enumerate((16670, 13000, 13000)):
            with self.subTest(gender=gender):
                session = original.SpatialTests()
                self.addCleanup(session.doCleanups)
                session.start(YIPO_ROOT, gender=gender, additional_spells=(ROOT,))
                self.c, self.e, self.store = session.c, session.e, session.store
                self.terrain, self.sent = session.terrain, session.sent
                self.m = self.c.fashion_summons
                self.m.clock = lambda: session.now
                actor = self.e.actor
                self.queue(flow=70, actor=actor, x=10120, y=20208)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                self.m.poll()
                group = self.m.groups[ROOT]
                panda = group['bamboo_panda']['actor']
                self.assertEqual(group['bamboo_panda']['position'], (10000, 20000, 3000))

                def cast(spell, flow, target=0):
                    return self.c.handle_request(0x172, original.request(spell, flow, actor=actor, selected=target))

                def rejected(packets):
                    self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])

                rejected(cast(ACTION, 71, panda))
                draft = copy.deepcopy(self.store.state)
                draft.fashion_owned[3643] = 0
                ids = [0] * 35
                ids[0] = 3643
                draft.fashion_sets[1] = build_set_wire(ids).hex()
                self.store._commit(draft)
                session.mall._restore()
                body = b'\3\1' + bytes(4)
                self.c.handle_request(0x48a, struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, 72, actor, 0x48a)+body)
                opened = cast(YIPO_ROOT, 73)
                session.now += .71
                session.sample()
                opened += self.c.poll_replies()
                self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), opened)
                self.assertTrue(self.e.handles(ACTION))
                gcd_until = self.m.cooldowns[(actor, 0)]
                self.assertEqual(gcd_until, group['created_at'] + 1.0)
                self.assertLess(session.now, gcd_until)
                rejected(cast(ACTION, 82, panda))
                session.now = gcd_until
                session.sample()
                rejected(cast(ACTION, 74, group['actors'][1]))
                session.sample(x=10101)
                rejected(cast(ACTION, 75, panda))
                session.sample(battle=True)
                rejected(cast(ACTION, 76, panda))
                session.sample()
                with patch.object(self.store, '_commit', side_effect=OSError('panda cast was not saved')):
                    rejected(cast(ACTION, 77, panda))
                self.assertNotIn(str(ACTION_LOCK), self.e.state['buffs'][str(actor)])
                self.assertNotIn((actor, ACTION), self.m.cooldowns)

                packets = cast(ACTION, 77, panda)
                behavior = ACTION + gender
                visual = build_cast_visual_probe(ACTION, actor, 77, routine=0x101, caster_direction=0, target=panda)
                self.assertIn(with_behavior(visual, behavior), packets)
                own = self.e.state['buffs'][str(actor)]
                for bid, ms in ((ACTION_LOCK, lock_ms), (1002, ANIMATION_LOCK_MS[behavior])):
                    self.assertIn(build_buff_add(actor, bid, actor, own[str(bid)]['serial'], ms,
                                                 statuses=((12, 1),) if bid == 1002 else ()), packets)
                rows = [r for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269 for r in decode_cooldown(p)[1]]
                self.assertEqual(rows, [CooldownRow(1, ACTION, 20000, 20000), CooldownRow(0, 0, 7000, 7000)])
                self.assertEqual(cast(ACTION, 77, panda), [])
                rejected(cast(ACTION, 78, panda))
                serials = {bid: own[str(bid)]['serial'] for bid in (ACTION_LOCK, 1002)}
                session.now += 17
                session.sample()
                expired = self.c.poll_replies()
                for bid, serial in serials.items():
                    self.assertIn(build_buff_remove(actor, bid, serial), expired)
                rejected(cast(ACTION, 79, panda))
                session.now += 4
                session.sample()
                self.assertIn(0x15f, [int.from_bytes(p[4:8], 'big') for p in cast(ACTION, 80, panda)])
                own = self.e.state['buffs'][str(actor)]
                serials = {bid: own[str(bid)]['serial'] for bid in (ACTION_LOCK, 1002)}
                removed = self.m.clear_group(ROOT)
                for bid, serial in serials.items():
                    self.assertIn(build_buff_remove(actor, bid, serial), removed)
                rejected(cast(ACTION, 81, panda))

    def test_yipo_bamboo_does_not_reuse_another_actors_authorization(self):
        from fashion_panda_bamboo import ACTION, ACTION_LOCK
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_temporary_skills import grants
        from fashion_wear_skills import YIPO_PANEL, YIPO_ROOT
        import test_fashion_spatial_cast as original

        session = original.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(YIPO_ROOT, additional_spells=(ROOT,))
        self.c, self.e, self.store = session.c, session.e, session.store
        self.terrain, self.sent = session.terrain, session.sent
        self.m = self.c.fashion_summons
        self.m.clock = lambda: session.now
        actor = self.e.actor
        self.queue(flow=70, actor=actor, x=10120, y=20208)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[ROOT]
        panda = group['bamboo_panda']['actor']

        def cast(spell, flow, target=0):
            return self.c.handle_request(0x172, original.request(spell, flow, actor=actor, selected=target))

        draft = copy.deepcopy(self.store.state)
        draft.fashion_owned[3643] = 0
        ids = [0] * 35
        ids[0] = 3643
        draft.fashion_sets[1] = build_set_wire(ids).hex()
        self.store._commit(draft)
        session.mall._restore()
        body = b'\3\1' + bytes(4)
        self.c.handle_request(0x48a, struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, 72, actor, 0x48a)+body)
        opened = cast(YIPO_ROOT, 73)
        session.now += .71
        session.sample()
        opened += self.c.poll_replies()
        self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), opened)
        self.assertTrue(self.e.handles(ACTION))

        other_actor = actor + 1
        own = self.e.state['buffs'][str(actor)]
        permit = copy.deepcopy(own.pop(str(YIPO_PANEL)))
        permit['source'] = other_actor
        other_buffs = self.e.state['buffs'].setdefault(str(other_actor), {})
        self.assertNotIn(str(YIPO_PANEL), other_buffs)
        other_buffs[str(YIPO_PANEL)] = permit
        other_entry = copy.copy(self.e)
        other_entry.actor = other_actor
        self.assertEqual(grants(other_entry, self.e.state).get(ACTION), {YIPO_ROOT})
        self.assertNotIn(YIPO_ROOT, grants(self.e, self.e.state).get(ACTION, ()))

        own_before = copy.deepcopy(own)
        other_before = copy.deepcopy(other_buffs)
        cooldowns_before = copy.deepcopy(self.m.cooldowns)
        performance_gcd_before = self.m.performance_gcd
        self.assertNotIn(str(ACTION_LOCK), own_before)
        self.assertNotIn((actor, ACTION), cooldowns_before)
        packets = cast(ACTION, 74, panda)
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.e.state['buffs'][str(actor)], own_before)
        self.assertEqual(self.e.state['buffs'][str(other_actor)], other_before)
        self.assertEqual(self.m.cooldowns, cooldowns_before)
        self.assertEqual(self.m.performance_gcd, performance_gcd_before)
        self.assertNotIn(str(ACTION_LOCK), self.e.state['buffs'][str(actor)])
        self.assertNotIn((actor, ACTION), self.m.cooldowns)

    def test_actual_book_three_genders_emit_complete_original_group_and_born_once(self):
        for gender,parent in enumerate((20186052,20186053,20186054)):
            with self.subTest(gender=gender):
                learned=self.start(gender);before=copy.deepcopy(self.store.state);profile=copy.deepcopy(self.c.profile)
                self.queue();self.assertEqual(self.c.handle_request(0x172,request()),[])
                self.assertEqual(len([q for q in self.sent if q['type']=='npc_height_query']),1)
                self.height();self.assertEqual(self.m.poll(),[]);self.assertIsNone(self.m.group)
                self.space()
                with patch.object(self.store,'_commit',wraps=self.store._commit)as commit:out=self.m.poll()
                self.assertEqual(commit.call_count,1);self.assertEqual(self.store.state,before);self.assertEqual(self.c.profile,profile)
                spawns=[p for p in out if p[4:8]==b'\0\0\x05\x8d'];self.assertEqual(len(spawns),4)
                self.assertEqual(self.m.group['templates'],(parent,20186055,20186056,20186060))
                births=[]
                for spawn,tid in zip(spawns,self.m.group['templates']):
                    b=spawn[12:];name_len=struct.unpack_from('>I',b,0x36)[0];delta=name_len-7
                    self.assertEqual(struct.unpack_from('>i',b,0x41+delta)[0],tid)
                    self.assertEqual(struct.unpack_from('>iii',b,0x19)[2],1500)
                    self.assertEqual(struct.unpack_from('>Q',b,0xd5+delta+8)[0],ACTOR)
                    self.assertEqual(struct.unpack_from('>IBii',b,0x84+delta),(1,1,1000,1000))
                    self.assertEqual(struct.unpack_from('>ii',b,0x5c+delta),(14,3))
                    actor=struct.unpack_from('>Q',b,0x2e)[0]
                    for buff in material()['templates'][tid]['buffs']:
                        p=next(p for p in out if p[4:8]==b'\0\0\x01\x61'and struct.unpack_from('>Q',p,12)[0]==actor
                            and struct.unpack_from('>I',p,24)[0]==buff)
                        self.assertEqual(struct.unpack_from('>Q',p,28)[0],actor)
                        self.assertEqual(struct.unpack_from('>I',p,41)[0],LEASE_MS);births.append(buff)
                self.assertEqual(len(births),8);self.assertEqual(len(set(self.m.group['actors'])),4)
                cd=next(p for p in out if p[4:8]==b'\0\0\x42\x69')
                self.assertEqual(decode_cooldown(cd)[1],[CooldownRow(1,ROOT,180000,180000)])
                self.assertEqual(self.c.handle_request(0x172,request()),[]);self.assertEqual(self.m.poll(),[])
                self.assertFalse(self.e.handles(20200830));self.assertNotIn(20200830,profile['_literal_book_skills'])

    def test_missing_ground_and_original_false_or_unknown_never_publish_partial_group_or_cd(self):
        for mode in('child_ground','cylinder','summon','unknown'):
            with self.subTest(mode=mode):
                self.start();disk=self.store.path.read_bytes();self.queue();self.height(bad='panda1'if mode=='child_ground'else None)
                out=self.m.poll()
                if mode!='child_ground':
                    self.assertEqual(out,[]);self.space(known=mode!='unknown',cylinder=mode!='cylinder',summon=mode!='summon');out=self.m.poll()
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out));self.assertIsNone(self.m.group)
                self.assertEqual(self.m.cooldowns,{});self.assertEqual(self.m.serial,0);self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertFalse(any(p[4:8]in(b'\0\0\x05\x8d',b'\0\0\x01\x61',b'\0\0\x42\x69')for p in out))

    def test_original_learning_map_battle_range_and_wire_target_gates(self):
        for mode in('unlearned','map','battle','unknown','range','layer','target'):
            with self.subTest(mode=mode):
                self.start();kw={}
                if mode=='unlearned':self.c.profile['_literal_book_skills']=[]
                elif mode=='map':
                    self.c.npcs.map_id=10352;self.terrain.activate(SCENE,ACTOR,10352);self.sample(map_id=10352)
                elif mode=='battle':self.sample(battle=2)
                elif mode=='unknown':self.sample(known=False)
                elif mode=='range':kw['x']=11000
                elif mode=='layer':kw['layer']=1
                raw=request(**kw)
                if mode=='target':raw=raw[:38]+b'\x03'+raw[39:]
                out=self.c.handle_request(0x172,raw)
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out),self.events)
                self.assertIsNone(self.m.pending);self.assertEqual(self.m.cooldowns,{})

    def test_sender_profile_scene_or_position_change_between_queries_cannot_commit(self):
        for mode in('sender','profile','scene','position'):
            with self.subTest(mode=mode):
                self.start();self.queue();self.height();self.m.poll();self.space()
                if mode=='sender':self.terrain.bind([].append);self.sample()
                elif mode=='profile':self.c.profile=dict(self.c.profile)
                elif mode=='scene':self.c.npcs.scene='e'*32
                else:self.sample(x=12000)
                out=self.m.poll();self.assertIsNone(self.m.group);self.assertEqual(self.m.cooldowns,{})
                self.assertFalse(any(p[4:8]==b'\0\0\x05\x8d'for p in out))

    def test_failed_store_keeps_existing_group_and_retry_has_one_fresh_commit(self):
        self.start();self.spawn()
        owner=self.m.group['bamboo_panda']['owner']
        old=copy.deepcopy(self.m.group,{id(reference):reference for reference in owner});serial=self.m.serial
        self.now+=180.01;self.sample();self.queue(2);self.height();self.m.poll();self.space();disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('test unavailable')):out=self.m.poll()
        self.assertEqual(self.m.group,old);self.assertEqual(self.m.serial,serial);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(any(p[4:8]in(b'\0\0\x05\x8d',b'\0\0\x05\x97')for p in out))
        self.queue(3);self.height();self.m.poll();self.space();out=self.m.poll()
        leaves=[p for p in out if p[4:8]==b'\0\0\x05\x97']
        self.assertEqual(leaves,[build_npc_leave(a)for a in reversed(old['actors'])])
        self.assertTrue(set(old['actors']).isdisjoint(self.m.group['actors']));self.assertEqual(self.m.serial,serial+1)

    def test_expiry_death_and_explicit_scene_cleanup_remove_all_four_without_late_spawn(self):
        for mode in('expiry','death','transfer'):
            with self.subTest(mode=mode):
                self.start();self.spawn();actors=self.m.group['actors']
                if mode=='expiry':self.now+=LEASE_MS/1000;out=self.m.poll()
                elif mode=='death':self.store.state.powers[0]=(0,280);out=self.m.poll()
                else:out=self.m.clear();self.c.npcs.scene='e'*32
                self.assertEqual(out,[build_npc_leave(a)for a in reversed(actors)]);self.assertIsNone(self.m.group)
                self.assertEqual(self.m.poll(),[])

    def test_outstanding_cast_timeout_and_scene_switch_never_create_a_group(self):
        self.start();self.queue();self.now+=10.1;out=self.m.poll()
        self.assertIsNone(self.m.pending);self.assertIsNone(self.m.group);self.assertEqual(self.m.cooldowns,{})
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))
        self.sample();self.queue(2);self.height();self.m.poll();self.c.npcs.scene='e'*32
        self.assertEqual(self.m.poll(),[]);self.assertIsNone(self.m.pending)

    def test_original_pose_skillout_is_atomic_with_group_and_pending_entry_is_cancelled(self):
        from native_items import NormalItem
        from fashion_skill_protocol import build_skill_change
        learned=self.start();draft=copy.deepcopy(self.store.state)
        draft.items.append(NormalItem(2020071,89,1,0,flags=1));self.store._commit(draft);learned.mall._restore()
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80,books.use(flow=2))),0)
        self.c.profile=learned.current[0];self.e.update_profile(self.c.profile)
        scope=(ACTOR,10001,SCENE,0);self.e.scope=scope;self.e.state=self.e.fresh_state(scope)
        self.e.operations(self.e.row(20201245),'LogicFunc',self.e.state,
            dict(scope=scope,literal_book_root=20201245),[])
        self.assertTrue(self.e.handles(20200814));before=copy.deepcopy(self.e.state)
        self.e.pending=dict(valid=True);self.queue();self.height();self.m.poll();self.space()
        with patch.object(self.store,'_commit',side_effect=OSError('test unavailable')):out=self.m.poll()
        self.assertEqual(self.e.state,before);self.assertIsNotNone(self.e.pending)
        self.assertNotIn(build_skill_change(20200814,forget=True,source_type=1),out)
        self.queue(2);self.height();self.m.poll();self.space();out=self.m.poll()
        self.assertIsNotNone(self.m.group);self.assertIsNone(self.e.pending)
        self.assertFalse(self.e.handles(20200814));self.assertIn(build_skill_change(20200814,forget=True,source_type=1),out)

    def test_original_common_meditation_clears_and_binding_rejects_without_state_change(self):
        from native_buff_protocol import build_buff_remove
        self.start();scope=(ACTOR,10001,SCENE,0);self.e.scope=scope;self.e.state=self.e.fresh_state(scope)
        self.e.add_buff(self.e.state,ACTOR,1102,20000,[])
        old=copy.deepcopy(self.e.state['buffs'][str(ACTOR)]['1102']);before=copy.deepcopy(self.e.state)
        self.queue();self.assertEqual(self.e.state,before);self.height();self.m.poll();self.space();out=self.m.poll()
        self.assertNotIn('1102',self.e.state['buffs'][str(ACTOR)])
        self.assertIn(build_buff_remove(ACTOR,1102,old['serial']),out)
        self.start();self.e.scope=scope;self.e.state=self.e.fresh_state(scope)
        self.e.add_buff(self.e.state,ACTOR,11010,20000,[]);before=copy.deepcopy(self.e.state);serial=self.e.serial
        out=self.c.handle_request(0x172,request())
        self.assertIsNone(self.m.pending);self.assertEqual(self.e.state,before);self.assertEqual(self.e.serial,serial)
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out));self.assertEqual(self.m.cooldowns,{})

    def test_old_group_expiry_keeps_new_validated_placement_pending(self):
        self.start();self.spawn()
        old_actors=self.m.group['actors']
        self.now=self.m.group['until']-.1;self.sample();self.queue(2);self.height();self.m.poll();self.space()
        self.now+=.2;self.sample();out=self.m.poll()
        self.assertIsNotNone(self.m.group);self.assertTrue(set(old_actors).isdisjoint(self.m.group['actors']))
        self.assertEqual(out[:4],[build_npc_leave(a)for a in reversed(old_actors)])


if __name__=='__main__':unittest.main()
