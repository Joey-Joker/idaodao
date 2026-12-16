"""原动作书、完整召白鹭转场与非战斗位面内的时装施放。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as fixture
import test_fashion_white_egret_summons as egret
import test_skill_books as books
from native_items import NormalItem
from fashion_peach_skills import ROOT,STOP
from fashion_white_egret_resources import MAP,PLANE
import fashion_fangcun_resources as fangcun
from native_career_speed_owner import decode as speed
from fashion_skill_protocol import build_skill_change


class PrivateFashionTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample

    def start(self):
        fixture.SpatialTests.start(self,ROOT)
        self.c.travel.clock=lambda:self.now
        self.c.white_egret_summons.clock=lambda:self.now
        self.learn(2460110,50)

    def learn(self,book,flow):
        state=copy.deepcopy(self.store.state);used={i.position for i in state.items}
        pos=next(p for p in range(state.bag_slots)if p not in used)
        state.items.append(NormalItem(book,state.next_guid,1,pos,flags=1));state.next_guid+=1
        self.store._commit(state);self.mall._restore()
        out=self.c.handle_request(0x3e80,books.use(position=pos,flow=flow,actor=self.owner))
        self.assertEqual(struct.unpack_from('>i',next(p for p in out if fixture.fixture.op(p)==0x3e81),13)[0],0)

    def loaded(self,map_id,flow):
        return self.c.handle_request(0xd47,struct.pack('>IIIIQIIII',40,0xd47,0,flow,self.owner,0xd47,map_id,0,0))

    def enter(self,*,confirm=True):
        self.c.handle_request(0x172,egret.request(actor=self.owner,flow=51))
        actor=self.c.white_egret_summons.group['actors'][0]
        self.c.handle_request(0x151a,egret.request(0x151a,npc=actor,actor=self.owner,flow=52))
        self.assertEqual(self.store.state.travel['instance']['plane_id'],PLANE)
        if confirm:
            self.loaded(MAP,53);self.sample()
            self.assertTrue(self.c.scene_ready)
            self.assertEqual(self.store.state.travel['instance']['phase'],'active')

    def cast(self,spell=ROOT,flow=54):
        return self.c.handle_request(0x172,fixture.request(spell,flow,actor=self.owner,selected=(2<<48)|12345))

    def drain(self):
        out=[]
        for _ in range(8):
            self.sample();out+=self.c.accepted_combat(self.c.active[0].poll_replies())
            if self.e.pending is None:return out
            self.now+=1
        self.fail('Original Entry phases did not finish')

    def test_learned_shape_and_temporary_restore_work_in_confirmed_egret_room(self):
        self.start();self.enter();inventory=copy.deepcopy(self.store.state.items);wallet=copy.deepcopy(self.store.state.wallets)
        out=self.cast();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        scope=(self.owner,MAP,self.c.npcs.scene,self.store.state.travel['instance']['id'])
        self.assertEqual(self.e.scope,scope);self.assertEqual(self.e.authority('snapshot',dict(spell=ROOT,target=0))['scope'],scope)
        self.assertTrue(any(fixture.fixture.op(p)==0x161 for p in out));self.assertTrue(self.e.handles(STOP))
        self.drain();before=copy.deepcopy(self.store.state.travel['instance']['casts'])
        self.assertEqual(self.cast(),[]);self.assertEqual(self.store.state.travel['instance']['casts'],before)
        base=speed(next(p for p in self.c.roles.scene_packets if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11))
        out=self.cast(STOP,55);self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertTrue(any(fixture.fixture.op(p)==0x162 for p in out));self.assertFalse(self.e.handles(STOP))
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),out)
        restored=speed(next(p for p in out if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11))
        self.assertEqual((restored['walk'],restored['back']),(base['walk'],base['back']))
        self.drain();self.assertGreaterEqual(len(self.store.state.travel['instance']['casts']),4)
        self.assertEqual(self.store.state.items,inventory);self.assertEqual(self.store.state.wallets,wallet)

    def test_loading_room_never_installs_or_consumes_random(self):
        self.start();self.enter(confirm=False);before=self.e.cosmetic_rng.getstate();disk=self.store.path.read_bytes()
        out=self.cast();self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out))
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.cosmetic_rng.getstate(),before)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertFalse(self.e.handles(STOP))

    def test_fangcun_room_uses_exact_plane_map_pair_for_self_actions(self):
        self.start();self.learn(2490830,56)
        self.c.handle_request(0x172,egret.request(actor=self.owner,flow=57,spell=fangcun.ROOT))
        actor=self.c.white_egret_summons.groups[fangcun.ROOT]['actors'][0]
        self.c.handle_request(0x151a,egret.request(0x151a,npc=actor,actor=self.owner,flow=58,function=fangcun.FUNCTION))
        self.loaded(fangcun.MAP,59);self.sample()
        room=self.store.state.travel['instance']
        with patch.dict(room,plane_id=PLANE):
            self.cast(flow=60)
            self.assertFalse(self.e.last_result['accepted'])
        out=self.cast(flow=61)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(self.e.scope,(self.owner,fangcun.MAP,self.c.npcs.scene,room['id']))
        self.assertTrue(any(fixture.fixture.op(p)==0x161 for p in out));self.assertTrue(self.e.handles(STOP))

    def test_changed_room_session_instance_scene_and_travel_remain_rejected(self):
        self.start();self.enter();room=self.store.state.travel['instance'];disk=self.store.path.read_bytes()
        cases=[(room,dict(session='another-session')),(room,dict(phase='loading')),
            (room,dict(map_id=MAP+1)),(room,dict(plane_id=PLANE+1)),
            (self.c.__dict__,dict(instance_id=room['id']+1)),(self.c.npcs.__dict__,dict(map_id=MAP+1)),
            (self.c.travel.__dict__,dict(scene='old-scene')),(self.c.travel.location,dict(map_id=10001)),
            (self.store.state.travel,dict(pending=dict(token='another-transfer')))]
        for i,(obj,changed)in enumerate(cases,60):
            with self.subTest(changed=changed),patch.dict(obj,changed):
                before=self.e.cosmetic_rng.getstate();out=self.cast(flow=i)
                self.assertFalse(self.e.last_result['accepted']);self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out))
                self.assertEqual(self.e.cosmetic_rng.getstate(),before);self.assertFalse(self.e.handles(STOP))
        self.assertEqual(self.store.path.read_bytes(),disk)

    def test_actual_store_failure_retries_without_random_effect_or_receipt_leak(self):
        self.start();self.enter();before=copy.deepcopy(self.e.state);rng=self.e.cosmetic_rng.getstate();disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('injected durable Store failure')):out=self.cast()
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.state,before)
        self.assertEqual(self.e.cosmetic_rng.getstate(),rng);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(any(fixture.fixture.op(p)in(0x161,0x162,0xda3)for p in out))
        out=self.cast();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertTrue(any(fixture.fixture.op(p)==0x161 for p in out));self.assertNotEqual(self.e.cosmetic_rng.getstate(),rng)

    def test_original_battle_gate_and_final_commit_recheck_in_room(self):
        self.start();self.enter();before=self.e.cosmetic_rng.getstate();disk=self.store.path.read_bytes()
        for mode in('battle','unknown'):
            self.sample(battle=mode=='battle',known=mode!='unknown');out=self.cast()
            self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.cosmetic_rng.getstate(),before)
        self.sample();authority=self.e.authority
        def enter_battle(action,proposal):
            if action=='commit':self.sample(battle=True)
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=enter_battle):out=self.cast()
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.cosmetic_rng.getstate(),before)
        self.assertEqual(self.store.path.read_bytes(),disk)

    def test_room_does_not_admit_career_skill_through_cosmetic_authority(self):
        self.start();self.enter();career=next(s for s,v in self.e.data['entries'].items()if not v.get('literal_book')and self.e.handles(s))
        with self.assertRaisesRegex(ValueError,'entry_instance_loading'):
            self.e.authority('snapshot',dict(spell=career,target=0))

    def test_return_clears_shape_and_temporary_restore_before_old_scene_is_gone(self):
        self.start();first=self.c.travel.location['map_id'];self.enter();self.cast();self.assertTrue(self.e.handles(STOP))
        out=self.c.handle_request(0x4e2f,egret.request(0x4e2f,actor=self.owner,flow=80))
        self.assertTrue(any(fixture.fixture.op(p)==0x162 for p in out));self.assertFalse(self.e.handles(STOP))
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),out)
        self.loaded(first,81);self.assertIsNone(self.store.state.travel['instance']);self.assertIsNone(self.e.state)

    def test_original_cooldown_is_kept_after_restore_and_rejected_draw_is_not_consumed(self):
        self.start();self.enter();self.cast();self.cast(STOP,55)
        before=self.e.cosmetic_rng.getstate();disk=self.store.path.read_bytes()
        out=self.cast(flow=56);self.assertFalse(self.e.last_result['accepted'])
        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out))
        self.assertEqual(self.e.cosmetic_rng.getstate(),before);self.assertEqual(self.store.path.read_bytes(),disk)
        self.now+=1.1;self.sample();self.cast(flow=57)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)

    def test_original_no_battle_gate_spatial_action_uses_same_room_transaction(self):
        from literal_skill_books import material
        self.start();spell=20182872
        book=next(t for t,row in material()['books'].items()if spell in row['learns'])
        self.learn(book,56);self.enter();self.sample(known=False)
        self.assertEqual(self.cast(spell),[]);self.assertIsNotNone(self.s.pending)
        q=next(v['payload']for v in reversed(self.sent)if v['type']=='fashion_placement_query')
        self.sample(known=False)
        self.assertTrue(self.terrain.receive(dict(q,kind='fashion_placement_result',known=True,
            cylinder_ok=True,summon_ok=None,sample_sequence=self.sequence)))
        out=self.s.poll();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(self.e.scope[3],self.store.state.travel['instance']['id'])
        self.assertTrue(any(fixture.fixture.op(p)==0x15f for p in out));self.drain()

    def test_original_agua_ten_minute_expiry_restores_room_speed_exactly_once(self):
        self.start();self.learn(2020036,56);self.enter();self.cast(20200948);self.drain()
        row=self.e.state['buffs'][str(self.owner)]['401060']
        self.assertEqual(row['original_lifetime_literal'],600000);self.assertTrue(self.e.handles(20200949))
        self.now=row['until']+.01;self.sample();disk=self.store.path.read_bytes()
        out=self.c.accepted_combat(self.c.active[0].poll_replies())
        speeds=[speed(p)for p in out if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11]
        self.assertTrue(speeds)
        base=speed(next(p for p in self.c.roles.scene_packets if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11))
        self.assertEqual((speeds[-1]['walk'],speeds[-1]['back']),(base['walk'],base['back']))
        self.assertTrue(any(fixture.fixture.op(p)==0x162 for p in out));self.assertFalse(self.e.handles(20200949))
        self.assertIn(build_skill_change(20200949,forget=True,source_type=1),out)
        self.assertEqual(self.store.path.read_bytes(),disk)
        self.now+=.3;self.sample();out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertFalse(any(fixture.fixture.op(p)==0xda3 for p in out))

    def test_agua_expiry_keeps_whole_draft_until_fresh_sample_then_restores_once(self):
        self.start();self.learn(2020036,56);self.enter();self.cast(20200948);self.drain()
        row=self.e.state['buffs'][str(self.owner)]['401060'];before=copy.deepcopy(self.e.state)
        self.now=row['until']+.01;disk=self.store.path.read_bytes()
        out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertEqual(self.e.state,before);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(any(fixture.fixture.op(p)in(0x161,0x162,0x10cf,0xda3)for p in out))
        self.sample();out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertTrue(any(fixture.fixture.op(p)==0x162 for p in out))
        self.assertIn(build_skill_change(20200949,forget=True,source_type=1),out)
        restored=[speed(p)for p in out if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11]
        self.assertEqual([(p['walk'],p['back'])for p in restored],[(500,300)])
        self.assertNotIn('401060',self.e.state['buffs'].get(str(self.owner),{}))


if __name__=='__main__':unittest.main()
