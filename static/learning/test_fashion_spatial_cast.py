"""临时原生角色、真实动作书/Entry/Store与受控空间查询结果。"""
from pathlib import Path
import copy,json,shutil,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_career_session_integration as fixture
import test_skill_books as books
from career_session import create_career_handlers
from fashion_spatial_skills import SPECS
from literal_skill_books import material
from native_items import NormalItem
from npc_terrain import TerrainBridge
from cooldown_protocol import decode_cooldown,CooldownRow
from native_skill_cooldowns import binding


def request(spell,flow=1,*,actor=books.ACTOR,selected=0):
    body=struct.pack('>IIHBffQB',spell,spell,flow,3,0.,0.,selected,0)
    return struct.pack('>IIIIQI',28+len(body),0x172,0,flow,actor,0x172)+body


class SpatialTests(unittest.TestCase):
    def start(self,spell=20200709,*,gender=0,all_books=False,taoyuan_gift=False,additional_spells=()):
        f=fixture.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        from native_dungeon_runtime import MAPS
        (f.root/'offline_dungeon_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy='offline-dungeon-combat-v1',maps=sorted(MAPS))))
        shutil.copyfile(CORE/'offline_world_mob_rules.json',f.root/'offline_world_mob_rules.json')
        self.now=100.;self.sequence=0;self.sent=[];self.terrain=TerrainBridge(clock=lambda:self.now);self.terrain.bind(self.sent.append)
        self.c=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**k:None,terrain=self.terrain)[0]
        f.login(self.c);role=self.c.roles.roles[0];role['model']=(struct.pack('>I',gender)+bytes.fromhex(role['model'])[4:]).hex()
        f.select(self.c,role);self.owner=role['actor_id'];self.mall=self.c.active[2];self.store=self.mall.store
        self.c.handle_request(0xd47,struct.pack('>IIIIQIIII',40,0xd47,0,10,self.owner,0xd47,self.c.travel.location['map_id'],0,0))
        self.assertIsNotNone(self.c.dungeon);self.assertIsNotNone(self.c.world_mobs)
        state=copy.deepcopy(self.store.state);used={i.position for i in state.items};positions=[]
        for sid in SPECS if all_books else (spell,*additional_spells):
            book=2491536 if taoyuan_gift else next(tid for tid,row in material()['books'].items()if sid in row['learns'])
            pos=next(p for p in range(state.bag_slots)if p not in used);used.add(pos);positions.append(pos)
            state.items.append(NormalItem(book,state.next_guid,1,pos,flags=1));state.next_guid+=1
        self.store._commit(state);self.mall._restore()
        if taoyuan_gift:
            draw, blueprint, book = {20201760:(50,182636,2020326),20201761:(0,182633,2020327)}[spell]
            with patch.object(self.c.gifts,'randbelow',return_value=draw):
                opened=self.c.handle_request(0x3e80,books.use(position=positions[0],flow=20,actor=self.owner))
            self.assertEqual(struct.unpack_from('>i',next(p for p in opened if fixture.op(p)==0x3e81),13)[0],0)
            self.assertTrue(any(i.template_id==blueprint for i in self.store.state.items))
            self.assertFalse(any(i.template_id==2491536 for i in self.store.state.items))
            positions=[next(i.position for i in self.store.state.items if i.template_id==book)]
        for i,pos in enumerate(positions):
            out=self.c.handle_request(0x3e80,books.use(position=pos,flow=i+30,actor=self.owner))
            self.assertEqual(struct.unpack_from('>i',next(p for p in out if fixture.op(p)==0x3e81),13)[0],0)
        self.e=self.c.active[0].entry_skills;self.e.clock=lambda:self.now
        self.c.dungeon.clock=lambda:self.now;self.c.world_mobs.clock=lambda:self.now
        self.s=self.c.fashion_spatial;self.s.clock=lambda:self.now;self.sample()

    def sample(self,*,x=10000,battle=False,known=True):
        self.sequence+=1
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample',scene=self.c.npcs.scene,actor=str(self.owner),map_id=self.c.npcs.map_id,
            position=[x,20000,1500,0],physical_position=[x,20000,3000],z_factor=2,
            placement_sequence=self.sequence,
            native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='test',nodes=0,bytes=10),
                battle=dict(known=known,value=battle if known else None,actor_state=2 if battle else 0 if known else None,reason='test',bytes=298)))))

    def queue(self,spell=20200709,flow=1,**kw):
        out=self.c.handle_request(0x172,request(spell,flow,actor=self.owner,**kw));self.assertEqual(out,[])
        self.assertIsNotNone(self.s.pending);return out

    def answer(self,*,known=True,cylinder=True,sample=True,battle=False):
        q=next(v['payload']for v in reversed(self.sent)if v['type']=='fashion_placement_query')
        self.assertEqual(q['position'],[10000.,20000.,3000.])
        payload=dict(q,kind='fashion_placement_result',known=known,cylinder_ok=cylinder if known else None,summon_ok=None)
        if known:
            if sample:self.sample(battle=battle)
            payload['sample_sequence']=self.sequence if sample else self.sequence+1
        if not known:payload['reason']='explicit test source unavailable'
        self.assertTrue(self.terrain.receive(payload))

    def finish(self,*,cylinder=True):
        self.answer(cylinder=cylinder);out=self.s.poll()
        out+=self.c.accepted_combat(self.c.active[0].poll_replies())
        return out

    def test_interaction_poses_grant_and_clear_their_own_temporary_exit(self):
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_protocol import SkillEntry,build_learn_all

        for spell,buff,leave in ((20201591,401990,20201625),(20201601,401982,20201602),
                                 (20201661,402049,20201662),(20201706,402114,20201734),
                                 (20201762,402154,20201763),(20201879,402362,20201880),
                                 (20201946,402451,20201947),(20202019,402606,20202020)):
            with self.subTest(spell=spell):
                self.start(spell)
                summons=self.c.fashion_summons;summons.clock=lambda:self.now
                permanently_learned=spell==20201661
                self.assertEqual(self.e.handles(leave),permanently_learned)
                self.assertIn(0x17d,map(fixture.op,self.c.handle_request(0x172,request(leave,1,actor=self.owner))))
                if spell in SPECS:
                    self.queue(spell,2)
                    self.assertIn(0x17d,map(fixture.op,self.finish(cylinder=False)))
                    self.assertFalse(self.e.handles(leave))
                    self.queue(spell,3)
                    out=self.finish()
                else:
                    out=self.c.handle_request(0x172,request(spell,3,actor=self.owner))
                    out+=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                pose=self.e.state['buffs'][str(self.owner)][str(buff)]
                self.assertEqual((pose['source'],pose['literal_book_anchor']),(self.owner,spell))
                self.assertIn(build_buff_add(self.owner,buff,self.owner,pose['serial'],0,
                                            statuses=((54,1),(12,1)),run_forever=True),out)
                self.assertIn(build_skill_change(leave,forget=False,source_type=1),out)
                self.assertTrue(self.e.handles(leave))
                self.assertEqual(leave in self.c.profile['skills'],permanently_learned)

                leave_cd=binding(leave)
                self.now=max([self.now,self.c.world_mobs.cooldowns.get(leave_cd['cd_id'],0)]
                    +[summons.cooldowns.get((self.owner,g['id']),0) for g in leave_cd['groups'] if g['duration_ms']>0])
                self.sample()
                self.c.accepted_combat(self.c.active[0].poll_replies())
                out=self.c.handle_request(0x172,request(leave,4,actor=self.owner))
                out+=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertIn(build_buff_remove(self.owner,buff,pose['serial']),out)
                self.assertIn(build_skill_change(leave,forget=True,source_type=1),out)
                self.assertNotIn(str(buff),self.e.state['buffs'].get(str(self.owner),{}))
                self.assertEqual(self.e.handles(leave),permanently_learned)
                if permanently_learned:
                    saved=next(SkillEntry(**row) for row in self.c.profile['skill_entries'] if row['skill_id']==leave)
                    self.assertIn(build_learn_all(self.owner,[saved]),out)
                    self.now=max([self.now,self.c.world_mobs.cooldowns.get(leave_cd['cd_id'],0)]
                        +[summons.cooldowns.get((self.owner,g['id']),0) for g in leave_cd['groups'] if g['duration_ms']>0])
                    self.sample();self.c.accepted_combat(self.c.active[0].poll_replies())
                    self.assertIn(0x17d,map(fixture.op,self.c.handle_request(0x172,request(leave,5,actor=self.owner))))

    def test_all_learned_spatial_roots_use_own_query_and_same_entry_transaction(self):
        self.start(all_books=True);before=copy.deepcopy(self.store.state.items)
        summons=self.c.fashion_summons;summons.clock=lambda:self.now
        for flow,spell in enumerate(SPECS,1):
            with self.subTest(spell=spell):
                cooldown=binding(spell)
                self.now=max([self.now]+[summons.cooldowns.get((self.owner,g['id']),0) for g in cooldown['groups'] if g['duration_ms']>0])
                self.sample();self.queue(spell,flow,selected=(2<<48)|12345)
                out=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                total=int(material()['rows'][spell]['cdLength'])
                rows=[r for p in out if fixture.op(p)==0x4269 for r in decode_cooldown(p)[1]]
                if total:
                    self.assertIn(CooldownRow(1,cooldown['cd_id'],total,total),rows)
                    self.assertAlmostEqual(self.c.world_mobs.cooldowns[cooldown['cd_id']]-self.now,total/1000)
                else:
                    self.assertFalse(any(r.type==1 and r.id==cooldown['cd_id'] for r in rows))
                    self.assertLessEqual(self.c.world_mobs.cooldowns.get(cooldown['cd_id'],self.now),self.now)
                self.assertTrue(any(fixture.op(p)==0x15f and int.from_bytes(p[12:16],'big')==spell for p in out))
                self.assertIsNone(self.s.pending);self.assertEqual(self.c.handle_request(0x172,request(spell,flow,actor=self.owner)),[])
                pose_exit={20201591:20201625,20201762:20201763}.get(spell)
                if pose_exit is not None:
                    self.now=max([self.now]+[summons.cooldowns.get((self.owner,g['id']),0) for g in binding(pose_exit)['groups'] if g['duration_ms']>0])
                    self.sample()
                    self.c.handle_request(0x172,request(pose_exit,flow,actor=self.owner))
                    self.c.accepted_combat(self.c.active[0].poll_replies())
                    self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                buffs=self.e.state['buffs'].get(str(self.owner),{})
                blocked_until=max((buffs[key]['until'] for key in ('400488','400492','401858','402172','402177') if key in buffs),default=0)
                if blocked_until>self.now and flow<len(SPECS):
                    self.now=blocked_until+.01
                    self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertEqual(self.store.state.items,before)

    def test_ding_and_ice_cream_draw_one_original_delayed_branch(self):
        import random

        cases=((20201555,20201556,33,{401883:6100}),(20201555,20201557,34,{401883:11400}),
               (20201555,20201558,67,{401885:6100,401817:16100}),
               (20201621,20201622,33,{401858:11000}),(20201621,20201623,66,{401858:11000}),
               (20201621,20201624,67,{401858:11000}))
        for spell,child,value,buffs in cases:
            with self.subTest(spell=spell,draw=value):
                self.start(spell)
                seed=next(n for n in range(1000) if random.Random(n).randint(0,99)==value)
                self.e.cosmetic_rng.seed(seed)
                trial=random.Random(seed);trial.randint(0,99)
                before=self.e.cosmetic_rng.getstate()
                combat=self.c.world_mobs.rng.getstate()
                if spell in SPECS:
                    self.queue(spell,1)
                    self.assertIn(0x17d,map(fixture.op,self.finish(cylinder=False)))
                    self.assertEqual(self.e.cosmetic_rng.getstate(),before)
                    self.queue(spell,2)
                    ack=self.finish()
                else:
                    ack=self.c.handle_request(0x172,request(spell,2,actor=self.owner))
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(self.e.cosmetic_rng.getstate(),trial.getstate())
                self.assertNotIn(0x161,map(fixture.op,ack))
                self.assertEqual(self.c.handle_request(0x172,request(spell,2,actor=self.owner)),[])

                self.now+=.099;self.sample()
                before_due=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertNotIn(0x161,map(fixture.op,before_due))
                self.now+=.002;self.sample()
                out=self.c.accepted_combat(self.c.active[0].poll_replies())
                visuals=[int.from_bytes(p[12:16],'big')for p in out if fixture.op(p)==0x15f]
                self.assertEqual(visuals,[child])
                active=self.e.state['buffs'][str(self.owner)]
                self.assertEqual({r['id']:r['original_lifetime_literal']for r in active.values()},buffs)
                self.assertTrue(all(r['literal_book_anchor']==spell for r in active.values()))
                self.assertEqual(self.e.cosmetic_rng.getstate(),trial.getstate())
                self.assertEqual(self.c.world_mobs.rng.getstate(),combat)

    def test_taoyuan_books_use_original_model_specific_lifetimes(self):
        from native_buff_protocol import build_buff_add, build_buff_remove

        for spell, buff, durations in ((20201760,402172,(45000,55000,44000)),
                                       (20201761,402177,(55400,52000,57500))):
            for gender, duration in enumerate(durations):
                with self.subTest(spell=spell, gender=gender):
                    self.start(spell,gender=gender,taoyuan_gift=True)
                    self.queue(spell)
                    blocked=self.finish(cylinder=False)
                    self.assertFalse(any(fixture.op(p)==0x15f for p in blocked))
                    self.assertNotIn(str(buff),self.e.state['buffs'].get(str(self.owner),{}))
                    self.sample();self.queue(spell,2)
                    packets=self.finish()
                    self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                    instance=self.e.state['buffs'][str(self.owner)][str(buff)]
                    self.assertEqual(instance['original_lifetime_literal'],duration)
                    self.assertIn(build_buff_add(self.owner,buff,self.owner,instance['serial'],duration),packets)
                    self.assertIn(CooldownRow(1,spell,60000,60000),
                        [row for p in packets if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]])
                    self.now+=duration/1000+.01
                    end=self.c.accepted_combat(self.c.active[0].poll_replies())
                    self.assertIn(build_buff_remove(self.owner,buff,instance['serial']),end)

    def test_shared_emote_status_uses_original_space_and_model_lifetimes(self):
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe
        from test_fashion_youyu_protocol import CPU

        for spell,gender,lifetime,cooldown in ((20201731,0,44000,45000),
                                              (20201736,0,31000,60000),
                                              (20201736,1,29200,60000),
                                              (20201736,2,20000,60000),
                                              (20201758,0,16700,17000),
                                              (20201759,0,20500,27000),
                                              (20201759,1,22200,27000),
                                              (20201759,2,26200,27000)):
            with self.subTest(spell=spell,gender=gender):
                self.start(spell,gender=gender)
                self.assertTrue(self.e.handles(spell))
                self.queue(spell)
                query=self.sent[-1]['payload']
                self.assertEqual((query['skill_id'],query['position']),(spell,[10000.,20000.,3000.]))
                rejected=self.finish(cylinder=False)
                self.assertIn(0x17d,map(fixture.op,rejected))
                self.assertNotIn((spell,1),self.e.seen)

                self.queue(spell,2)
                packets=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                action=build_cast_visual_probe(spell,self.owner,2,routine=0x101,caster_direction=0.)
                self.assertIn(action,packets)
                self.assertEqual(CPU(action[12:]).run(0x3BEFEF0),(0,len(action)-12))
                buff=self.e.state['buffs'][str(self.owner)]['401858']
                self.assertEqual((buff['source'],buff['literal_book_anchor']),(self.owner,spell))
                added=build_buff_add(self.owner,401858,self.owner,buff['serial'],lifetime)
                self.assertIn(added,packets)
                self.assertEqual(CPU(added[12:]).run(0x3bf05b0),(0,len(added)-12))
                self.assertIn(CooldownRow(1,spell,cooldown,cooldown),
                              [row for p in packets if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]])
                self.assertAlmostEqual(buff['until']-self.now,lifetime/1000)
                self.now=buff['until'];self.sample()
                packets=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertIn(build_buff_remove(self.owner,401858,buff['serial']),packets)

    def test_mingyou_learns_checks_own_space_and_expires_both_original_statuses(self):
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_protocol import build_cast_visual_probe
        from test_fashion_youyu_protocol import CPU

        spell=20182800
        self.start(spell)
        self.assertTrue(self.e.handles(spell))
        self.queue(spell,1,selected=(1<<48)|12345)
        rejected=self.finish(cylinder=False)
        self.assertIn(0x17d,map(fixture.op,rejected))
        self.assertNotIn((spell,1),self.e.seen)

        self.queue(spell,2)
        self.answer(battle=True)
        rejected=self.s.poll()
        self.assertIn(0x17d,map(fixture.op,rejected))
        self.assertNotIn((spell,2),self.e.seen)

        self.sample();self.queue(spell,3,selected=(1<<48)|12345)
        packets=self.finish()
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        action=build_cast_visual_probe(spell,self.owner,3,routine=0x101,caster_direction=0.)
        self.assertIn(action,packets)
        self.assertEqual(CPU(action[12:]).run(0x3BEFEF0),(0,len(action)-12))
        buffs=self.e.state['buffs'][str(self.owner)]
        for status,duration in ((400488,38000),(400633,5000)):
            row=buffs[str(status)]
            self.assertEqual((row['source'],row['literal_book_anchor']),(self.owner,spell))
            added=build_buff_add(self.owner,status,self.owner,row['serial'],duration)
            self.assertIn(added,packets)
            self.assertEqual(CPU(added[12:]).run(0x3bf05b0),(0,len(added)-12))
        self.assertIn(CooldownRow(1,spell,10000,10000),
                      [row for p in packets if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]])

        long,short=(build_buff_remove(self.owner,status,buffs[str(status)]['serial']) for status in (400488,400633))
        self.now=buffs['400633']['until'];self.sample()
        packets=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(short,packets)
        self.assertNotIn(long,packets)
        self.now=buffs['400488']['until'];self.sample()
        packets=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(long,packets)
        self.assertNotIn(short,packets)

    def test_jiange_uses_authored_behavior_and_lifetime_for_all_three_models(self):
        from native_buff_protocol import build_buff_add,build_buff_remove
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        spell=20182662
        for gender,duration,override in ((0,27500,None),(1,26500,20182776),(2,25500,20182777)):
            with self.subTest(gender=gender):
                self.start(spell,gender=gender)
                self.queue(spell,selected=(2<<48)|12345)
                out=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                default=build_cast_visual_probe(spell,self.owner,1,routine=0x101,caster_direction=0.)
                self.assertIn(default if override is None else with_behavior(default,override),out)
                own=self.e.state['buffs'][str(self.owner)]
                added={bid:own[str(bid)] for bid in (400492,400488)}
                for bid,row in added.items():
                    self.assertEqual(row['original_lifetime_literal'],duration)
                    self.assertIn(build_buff_add(self.owner,bid,self.owner,row['serial'],duration),out)
                packets=[row for p in out if fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(1,spell,20000,20000),packets)
                self.now+=duration/1000+.01
                out=self.c.accepted_combat(self.c.active[0].poll_replies())
                for bid,row in added.items():
                    self.assertIn(build_buff_remove(self.owner,bid,row['serial']),out)
                    self.assertNotIn(str(bid),self.e.state['buffs'].get(str(self.owner),{}))

    def test_feihua_model_paths_and_slides_use_original_channel_holds(self):
        from common_motion_protocol import append_events, build_ascend_event, build_descend_event, build_export_path_event
        from fashion_feihua import ROOT
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe
        from test_fashion_youyu_protocol import CPU

        for gender,child,path in ((0,1109931,10),(1,1109941,11),(2,1109941,11)):
            with self.subTest(gender=gender):
                self.start(ROOT,gender=gender)
                self.assertFalse(self.e.handles(child))
                self.queue(ROOT,1)
                rejected=self.finish(cylinder=False)
                self.assertTrue(any(fixture.op(p)==0x17d for p in rejected))
                self.assertNotIn((ROOT,1),self.e.seen)
                self.queue(ROOT,2)
                output=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                visual=lambda sid:build_cast_visual_probe(sid,self.owner,2,routine=0x101,caster_direction=0.)
                opening_slide=build_descend_event(gravity=1000,speed_factor=1.,velocity=0,velocity_max=630,start_time=0)
                opening=append_events(visual(ROOT),[build_ascend_event(),opening_slide])
                self.assertIn(opening,output)
                self.assertEqual(CPU(opening[12:]).run(0x3BEFEF0),(0,len(opening)-12))
                self.assertNotIn('19098',self.e.state['buffs'].get(str(self.owner),{}))
                self.now+=.011;self.sample()
                output=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertIn(append_events(visual(child),[build_export_path_event(path,1)]),output)
                pose=self.e.state['buffs'][str(self.owner)]['19098']
                self.assertEqual((pose['source'],pose['until'],pose['literal_book_anchor']),
                                 (self.owner,self.now+9,ROOT))
                self.now+=8.499;self.sample()
                self.assertFalse(any(fixture.op(p)==0x15f for p in self.c.accepted_combat(self.c.active[0].poll_replies())))
                self.now+=.002;self.sample()
                output=self.c.accepted_combat(self.c.active[0].poll_replies())
                slide=build_descend_event(gravity=600,speed_factor=1.2,velocity=500,velocity_max=0,start_time=0)
                descent=append_events(visual(child+1),[slide])
                self.assertIn(descent,output)
                self.assertEqual(CPU(descent[12:]).run(0x3BEFEF0),(0,len(descent)-12))
                self.assertEqual(self.e.pending['next_at'],self.now+2)
                self.now=pose['until'];self.sample()
                output=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertIn(build_buff_remove(self.owner,19098,pose['serial']),output)
                self.assertFalse(self.e.handles(child))
                self.assertFalse(self.e.handles(child+1))

    def test_feihua_leaving_scene_revokes_original_pending_path(self):
        from fashion_feihua import ROOT
        from native_travel_catalog import route

        self.start(ROOT)
        self.queue(ROOT)
        self.finish()
        old=self.e
        self.assertEqual(old.pending['index'],1)
        self.c.transfer_scene(route(39)['location'],prepare=False)
        self.now+=9
        self.assertIsNone(old.pending)
        self.assertFalse(any(fixture.op(p)==0x15f for p in old.poll()))

    def test_jiange_original_roll_clears_lock_with_timed_buff_and_cooldown_intact(self):
        from native_buff_protocol import build_buff_remove

        spell=20182662
        self.start(all_books=True)
        self.queue(spell)
        self.finish()
        own=copy.deepcopy(self.e.state['buffs'][str(self.owner)])
        self.queue(20200709,2)
        self.finish()
        self.assertEqual(self.e.last_result['reason'],'original_cosmetic_SkillOutFunc_blocked')
        self.sample()
        out=self.c.handle_request(0x172,request(1107002,3,actor=self.owner))
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertIn(build_buff_remove(self.owner,400492,own['400492']['serial']),out)
        current=self.e.state['buffs'][str(self.owner)]
        self.assertNotIn('400492',current)
        self.assertEqual(current['400488'],own['400488'])
        self.assertEqual(self.c.world_mobs.cooldowns[spell],self.now+20)

    def test_daoshu_uses_original_default_and_both_timed_buffs(self):
        from native_buff_protocol import build_buff_remove
        from skill_protocol import build_cast_visual_probe

        spell = 20182813
        self.start(spell)
        self.queue(spell)
        out = self.finish()
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertEqual(self.e.row(spell)['behaviorID'], 20182830)
        default = build_cast_visual_probe(spell, self.owner, 1, routine=0x101, caster_direction=0.)
        self.assertIn(default, out)
        own = self.e.state['buffs'][str(self.owner)]
        added = {bid: own[str(bid)] for bid in (400492, 400488)}
        for row in added.values():
            self.assertEqual(row['original_lifetime_literal'], 15300)
            self.assertAlmostEqual(row['until'] - self.now, 15.3)

        self.now += 15.31
        out = self.c.accepted_combat(self.c.active[0].poll_replies())
        for bid, old in added.items():
            self.assertIn(build_buff_remove(self.owner, bid, old['serial']), out)
            self.assertNotIn(str(bid), self.e.state['buffs'].get(str(self.owner), {}))

    def test_daoshu_blocks_other_actions_and_roll_removes_only_its_lock(self):
        from native_buff_protocol import build_buff_remove

        self.start(all_books=True)
        self.queue(20182813)
        self.finish()
        before = copy.deepcopy(self.e.state['buffs'][str(self.owner)])

        self.sample()
        self.queue(20200709, 2)
        self.finish()
        self.assertEqual(self.e.last_result['reason'], 'original_cosmetic_SkillOutFunc_blocked')
        self.assertEqual(self.e.state['buffs'][str(self.owner)], before)

        self.sample()
        out = self.c.handle_request(0x172, request(1107002, 3, actor=self.owner))
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn(build_buff_remove(self.owner, 400492, before['400492']['serial']), out)
        own = self.e.state['buffs'][str(self.owner)]
        self.assertNotIn('400492', own)
        self.assertEqual(own['400488'], before['400488'])

    def test_native_false_and_unknown_never_commit_or_cancel_prior_action(self):
        for known in(True,False):
            with self.subTest(known=known):
                self.start();before=self.store.path.read_bytes();state=copy.deepcopy(self.e.state);serial=self.e.cancellation_serial
                self.queue();self.answer(known=known,cylinder=False)
                with patch.object(self.store,'_commit',wraps=self.store._commit)as writer:out=self.s.poll()
                self.assertFalse(writer.called);self.assertEqual(self.store.path.read_bytes(),before)
                self.assertEqual(self.e.state,state);self.assertEqual(self.e.cancellation_serial,serial)
                self.assertTrue(any(fixture.op(p)==0x17d for p in out));self.assertFalse(any(fixture.op(p)==0x15f for p in out))

    def test_moved_or_expired_point_cannot_reuse_positive_query(self):
        for mode in('move','timeout','stale'):
            with self.subTest(mode=mode):
                self.start();self.queue();self.answer()
                if mode=='move':self.sample(x=10001)
                else:self.now+=3.1 if mode=='timeout'else .5;self.sample()
                before=self.store.path.read_bytes();out=self.s.poll()
                self.assertFalse(self.e.last_result.get('accepted',False));self.assertEqual(self.store.path.read_bytes(),before)
                self.assertTrue(any(fixture.op(p)==0x17d for p in out))

    def test_missing_proof_rejects_but_zero_cost_visual_needs_no_extra_store_write(self):
        self.start();before=self.store.path.read_bytes();out=self.c.active[0].handle_request(0x172,request(20200709,actor=self.owner))
        self.assertFalse(self.e.last_result['accepted']);self.assertTrue(any(fixture.op(p)==0x17d for p in out))
        self.queue(flow=2);self.answer()
        with patch.object(self.store,'_commit',side_effect=OSError('no durable change'))as writer:out=self.s.poll()
        self.assertTrue(self.e.last_result['accepted']);self.assertFalse(writer.called)
        self.assertEqual(self.store.path.read_bytes(),before);self.assertTrue(any(fixture.op(p)==0x4269 for p in out))

    def test_cancel_role_scene_sender_and_lost_permission_revoke_pending(self):
        for mode in('cancel','scene','sender','permission'):
            with self.subTest(mode=mode):
                self.start();self.queue();self.answer();before=self.store.path.read_bytes()
                if mode=='cancel':self.e.cancel('other_accepted_cast')
                elif mode=='scene':self.c.scene_ready=False
                elif mode=='sender':self.terrain.bind([].append)
                else:self.c.profile['_literal_book_skills']=[]
                out=self.s.poll();self.assertIsNone(self.s.pending);self.assertEqual(self.store.path.read_bytes(),before)
                self.assertFalse(any(fixture.op(p)==0x15f for p in out))

    def test_original_battle_block_is_from_actual_native_status(self):
        self.start();self.sample(battle=True);self.queue();self.answer(battle=True);before=self.store.path.read_bytes()
        out=self.s.poll();self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.store.path.read_bytes(),before)
        self.assertTrue(any(fixture.op(p)==0x17d for p in out))

    def test_original_no_battle_gate_is_preserved_when_that_optional_fact_is_unknown(self):
        self.start(20200902);self.sample(known=False);self.queue(20200902);self.answer();self.sample(known=False);self.s.poll()
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)

    def test_positive_result_needs_at_least_its_actual_native_position_generation(self):
        self.start();self.queue();self.answer(sample=False);before=self.store.path.read_bytes();out=self.s.poll()
        self.assertIsNone(self.s.pending);self.assertEqual(self.store.path.read_bytes(),before)
        self.assertFalse(any(fixture.op(p)==0x15f for p in out));self.assertTrue(any(fixture.op(p)==0x17d for p in out))

    def test_original_gender_override_and_literal_dance_lifetimes(self):
        from skill_protocol import build_cast_visual_probe
        from skill_behavior_protocol import with_behavior
        for gender,behavior,milliseconds in((0,None,23230),(1,20200717,26400),(2,20200718,26100)):
            with self.subTest(gender=gender):
                self.start(all_books=True,gender=gender)
                summons=self.c.fashion_summons;summons.clock=lambda:self.now
                self.queue(20200714);out=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                want=build_cast_visual_probe(20200714,self.owner,1,routine=0x101,caster_direction=0.)
                if behavior is not None:want=with_behavior(want,behavior)
                self.assertIn(want,out)
                group0,=(g for g in binding(20200714)['groups'] if g['id']==0)
                self.assertEqual(summons.cooldowns[(self.owner,0)],self.now+group0['duration_ms']/1000)
                self.now=max([self.now]+[summons.cooldowns.get((self.owner,g['id']),0) for g in binding(20182872)['groups'] if g['duration_ms']>0])
                self.sample();self.c.accepted_combat(self.c.active[0].poll_replies())
                self.queue(20182872,flow=2);out=self.finish()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                buff=self.e.state['buffs'][str(self.owner)]['400690']
                self.assertEqual(buff['original_lifetime_literal'],milliseconds)
                self.assertAlmostEqual(buff['until']-self.now,milliseconds/1000)

    def test_final_commit_checks_latest_position_and_battle_outside_frozen_combat_pose(self):
        for mode in('position','battle'):
            with self.subTest(mode=mode):
                self.start();self.queue();self.answer();authority=self.e.authority;disk=self.store.path.read_bytes()
                def changed_at_commit(action,proposal):
                    if action=='commit':self.sample(x=10001 if mode=='position'else 10000,battle=mode=='battle')
                    return authority(action,proposal)
                with patch.object(self.e,'authority',side_effect=changed_at_commit):out=self.s.poll()
                self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertFalse(any(fixture.op(p)==0x15f for p in out))


if __name__=='__main__':unittest.main()
