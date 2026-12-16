"""Real Skills ROOT172 -> scoped Store cost -> original timed child15Fs.

All native positions/clock are isolated fixtures; no real game is opened.
"""
from pathlib import Path
import copy,sys,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE),str(HERE.parent/'mall')]
import audit_normal_skill_routes as audit
from native_gaibang_xp import ROOT,CHILDREN,load_plan
from native_dungeon_damage import quote_player_attack,skill_metadata
from native_purchase_store import PurchaseStore
from native_zhenwu_dungeon import signature
from skill_protocol import build_cast_visual_probe
from emulate_empty_actor import CPU,OUTPUT

class GaibangDungeonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=audit.load_profiles(130)[3];audit.fixture.RuntimeTests.setUpClass()
    def setUp(self):
        self.case=audit.RouteCase(self.profile);self.addCleanup(self.case.close)
        self.r=self.case.r;self.s=self.case.skills;self.store=self.case.store;self.clock=self.case.clock;self.b=self.r.boss
        self.g=self.s.gaibang_xp
        # Explicit test-only resource; production initializes0 and restores
        # only through the separately declared offline active-second policy.
        self.seed_xp(1000)
        def restore():self.case.effect.powers.update(self.store.state.powers)
        self.case.f.mall._restore=restore
    def seed_xp(self,current):
        state=copy.deepcopy(self.store.state);state.powers[4]=(current,self.profile['fight'][64]);self.store._commit(state)
        self.case.effect.powers[4]=state.powers[4]
    def start(self,flow=2):
        out=self.case.route(ROOT,flow)
        self.assertTrue(self.g.last_result and self.g.last_result.get('accepted'),self.case.events[-3:]);return out
    def step(self,delta=0):
        self.clock.advance(max(0,self.g.active['next_at']-self.clock())+delta)
        raw=self.s.poll_replies();return raw,self.r.accepted(raw)
    def receipts(self):return [v for v in self.r.context['casts']if ':xp:'in v]
    def test_real_root_ten_timed_stages_original_fields_nine_hits_and_visual_only(self):
        hp=self.b['hp'];profile=copy.deepcopy(self.case.profile);row=copy.deepcopy(self.b['row']);plans=[];started=[]
        def quote(*a,**kw):p=quote_player_attack(*a,**kw);plans.append(p);return p
        with patch('native_dungeon_damage.quote_player_attack',side_effect=quote):
            out=self.start();self.assertEqual(self.b['hp'],hp)
            ack=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
            self.assertEqual(signature(ack),(ROOT,audit.ACTOR,2,1));self.assertEqual(self.store.state.powers[4],(500,1000))
            self.assertEqual(len(self.receipts()),1);self.assertEqual(self.r.cooldowns[ROOT],120.)
            for ordinal,child in enumerate(CHILDREN,1):
                before=self.b['hp'];at=self.clock();raw,out=self.step();started.append(self.clock())
                self.assertEqual(len(raw),1);self.assertEqual(signature(raw[0])[:3],(child,audit.ACTOR,2))
                if ordinal==10:
                    self.assertEqual(signature(raw[0])[3],0x21);self.assertEqual(self.b['hp'],before)
                    self.clock.advance(1.199);self.assertEqual(self.s.poll_replies(),[])
                    raw,out=self.step(.00001);self.assertEqual(signature(raw[0])[3],0x101)
                else:self.assertEqual(signature(raw[0])[3],0x101)
                self.assertEqual(self.store.state.powers[4],(500,1000));self.assertEqual(self.r.cooldowns[ROOT],120.)
                self.assertEqual(self.b['hp'][1],700000)
                if ordinal==9:self.assertEqual(self.b['hp'],before)
                else:self.assertLess(self.b['hp'][0],before[0])
                disk=self.store.path.read_bytes();self.r.accepted(raw);self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertEqual(len(self.receipts()),ordinal+1)
            self.assertEqual([p['skill_id']for p in plans],[s for s in CHILDREN if s!=13401601])
            self.assertEqual([p['maximum_reach']for p in plans],[700]*8+[1800])
            self.assertTrue(all(p['resolved_spell']is None for p in plans))
            plan,_=load_plan()
            for i in range(1,10):self.assertGreaterEqual(started[i]-started[i-1]+1e-8,plan['stages'][i-1]['duration_seconds'])
            self.assertEqual(self.case.profile,profile);self.assertEqual(self.b['row'],row)
            # Original native15F/event37 and DA3 decode the actual last hit.
            visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f);cpu=CPU(visual[12:])
            self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12));self.assertEqual(cpu.read(OUTPUT,4),CHILDREN[-1])
            event=OUTPUT+0x21A+(cpu.read(OUTPUT+0x219,1)-1)*0x111
            self.assertEqual(cpu.read(event,1),37);self.assertEqual(cpu.read(event+4,4),plans[-1]['damage'])
            power=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3);cpu=CPU(power[12:])
            self.assertEqual(cpu.run(0x3ADE570),(0,len(power)-12));self.assertEqual(cpu.read(OUTPUT+16,4),self.b['hp'][0])
        self.clock.advance(max(0,self.g.active['next_at']-self.clock()));self.assertEqual(self.s.poll_replies(),[]);self.assertIsNone(self.g.active)
        disk=self.store.path.read_bytes();self.assertEqual(self.case.route(ROOT,2),[]);self.assertEqual(self.store.path.read_bytes(),disk)
        reopened=PurchaseStore(self.store.path,audit.ACTOR,self.case.f.policies)
        self.assertEqual(reopened.state.powers[4],(500,1000));self.assertEqual(reopened.state.travel['instance']['casts'],self.r.context['casts'])
    def test_original_threshold_missing_pool_and_no_private_authority_never_charge(self):
        for value in (499,0):
            self.seed_xp(value);disk=self.store.path.read_bytes();out=self.case.route(ROOT,value+2)
            self.assertTrue(out);self.assertIsNone(self.g.active);self.assertEqual(self.store.path.read_bytes(),disk)
        state=copy.deepcopy(self.store.state);state.powers.pop(4);self.store._commit(state);self.case.effect.powers.pop(4)
        self.case.route(ROOT,700);self.assertIsNone(self.g.active);self.assertEqual(self.r.cooldowns,{})
        self.seed_xp(500);self.g.authority=None;disk=self.store.path.read_bytes();self.case.route(ROOT,701)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertIsNone(self.g.active)
    def test_cost_mp_and_cd_once_atomic_io_failure_retry_same_normal_request(self):
        before=self.store.path.read_bytes();mp=self.store.state.powers[1]
        def meta(sid,p=None):return dict(skill_metadata(sid,p),mp_cost=37)if sid==ROOT else skill_metadata(sid,p)
        with patch('native_dungeon_runtime.skill_metadata',side_effect=meta):
            with patch.object(self.r,'_commit',side_effect=PermissionError('synthetic atomic failure')):
                out=self.case.route(ROOT,2)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in out));self.assertEqual(self.store.path.read_bytes(),before)
            self.assertIsNone(self.g.active);self.assertEqual(self.r.cooldowns,{});self.assertNotIn((ROOT,2),self.r.casts);self.assertNotIn((ROOT,2),self.s.seen)
            self.start();self.assertEqual(self.store.state.powers[1][0],mp[0]-37);self.step();self.step()
            self.assertEqual(self.store.state.powers[1][0],mp[0]-37);self.assertEqual(self.store.state.powers[4],(500,1000))
    def test_no_catchup_aggregation_after_stalled_tick(self):
        self.start();self.clock.advance(100);raw,out=self.step();self.assertEqual(len(raw),1)
        self.assertEqual(signature(raw[0])[0],CHILDREN[0]);self.assertEqual(len(self.receipts()),2)
        self.assertEqual(self.s.poll_replies(),[])
    def test_forged_or_arbitrary_child_cannot_use_root_authority(self):
        self.start();hp=self.b['hp'];packet=build_cast_visual_probe(CHILDREN[0],audit.ACTOR,2,routine=0x101,caster_direction=.5)
        self.r.accepted([packet]);self.assertEqual(self.b['hp'],hp);self.assertEqual(len(self.receipts()),1)
        # The original declared descendants are not a client-cast grant.
        self.case.route(CHILDREN[0],77);self.assertEqual(self.b['hp'],hp);self.assertEqual(len(self.receipts()),1)
        self.step();self.assertLess(self.b['hp'][0],hp[0])
    def test_fresh_native_range_height_layer_missing_are_consumed_whiffs(self):
        for kind in ('range','height','layer','missing','moving_target'):
            self.setUp();self.start();hp=self.b['hp'];point=self.case.f.terrain.point
            if kind=='range':self.case.f.terrain.point=(self.b['physical'][0]+701,*point[1:])
            elif kind=='height':self.case.f.terrain.point=(*point[:2],point[2]+701,point[3])
            elif kind=='layer':self.case.f.terrain.point=(*point[:3],1)
            elif kind=='missing':self.case.f.terrain.have_sample=False
            else:
                p=self.b['physical'];w=self.b['wire'];self.b['step']=dict(start=p,end=(p[0]+3000,*p[1:]),wire_end=(w[0]+3000,*w[1:]),begin=self.clock(),end_at=self.clock()+2);self.clock.advance(1)
            raw,out=self.step()
            with self.subTest(kind=kind):self.assertEqual(self.b['hp'],hp);self.assertEqual(len(self.receipts()),2)
            self.case.f.terrain.point=point;self.case.f.terrain.have_sample=True;self.b['step']=None;self.r.accepted(raw)
            self.assertEqual(self.b['hp'],hp)
    def test_phase_io_failure_is_atomic_and_exact_issued_packet_can_retry(self):
        self.start();hp=self.b['hp'];disk=self.store.path.read_bytes();raw=self.s.poll_replies()
        with patch.object(self.r,'_commit',side_effect=OSError('phase persistence failure')):
            with self.assertRaises(OSError):self.r.accepted(raw)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.b['hp'],hp);self.assertEqual(len(self.receipts()),1)
        self.r.accepted(raw);self.assertLess(self.b['hp'][0],hp[0]);self.assertEqual(len(self.receipts()),2)
    def test_rejected_other_cast_preserves_sequence_and_entry_scope_failures_never_charge(self):
        self.start();self.case.route(13123001,3);self.assertTrue(self.g.token['valid']);hp=self.b['hp'];self.step();self.assertLess(self.b['hp'][0],hp[0])
        for kind in ('native','intro','boss','owner'):
            self.setUp();disk=self.store.path.read_bytes()
            if kind=='native':self.case.f.terrain.have_sample=False
            elif kind=='intro':self.r.intros=NS(blocked=lambda bid:True)
            elif kind=='boss':self.b['hp']=(0,self.b['hp'][1])
            else:self.g.actor+=1
            self.case.route(ROOT,2)
            with self.subTest(kind=kind):self.assertIsNone(self.g.active);self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.r.cooldowns,{})
    def test_new_generation_does_not_reuse_old_owned_packet_and_late_postpone_retains_hold(self):
        self.start();old=self.s.poll_replies();self.r.accepted(old);self.r.before_leave();self.clock.advance(20.01)
        self.start(3);hp=self.b['hp'];disk=self.store.path.read_bytes();self.assertEqual(self.r.accepted(old),[])
        self.assertEqual(self.b['hp'],hp);self.assertEqual(self.store.path.read_bytes(),disk)
        for _ in range(10):self.step()
        # The tenth call opened134017;its DEFAULT is delayed by actual1200ms.
        self.assertEqual(self.g.active['mode'],'default');self.clock.advance(5);raw,out=self.step()
        self.assertEqual(signature(raw[0])[3],0x101);self.assertGreaterEqual(self.g.active['next_at']-self.clock(),2.15-1e-8)
        self.assertEqual(self.s.poll_replies(),[])
    def test_scope_cancellation_new_cast_exit_death_instance_scene_and_boss(self):
        for kind in ('othercast','exit','reset','death','instance','map','scene','boss','career','intro'):
            self.setUp();self.start();raw=self.s.poll_replies();hp=self.b['hp']
            if kind=='othercast':self.case.route(13106001,3);hp=self.b['hp']
            elif kind=='exit':self.r.before_leave()
            elif kind=='reset':self.r.scene_loaded(audit.MAP)
            elif kind=='death':
                state=copy.deepcopy(self.store.state);state.powers[0]=(0,state.powers[0][1]);self.store._commit(state)
            elif kind=='instance':
                state=copy.deepcopy(self.store.state);state.travel['instance']['id']+=1;self.store._commit(state)
            elif kind=='map':
                state=copy.deepcopy(self.store.state);state.travel['instance']['map_id']=10940;state.travel['instance']['location']['map_id']=10940;self.store._commit(state)
            elif kind=='scene':self.r.c.npcs.scene=43
            elif kind=='boss':self.b['actor']+=1
            elif kind=='career':self.r.c.profile=dict(self.case.profile,id=5)
            else:self.r.intros=NS(blocked=lambda bid:True)
            out=self.r.accepted(raw)
            with self.subTest(kind=kind):self.assertEqual(self.b['hp'],hp);self.assertFalse(self.g.token['valid'])
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15f for p in out))
    def test_kill_reward_hp_and_phase_one_transaction_cancels_remaining(self):
        state=copy.deepcopy(self.store.state);state.travel['instance']['hp'][str(self.b['actor'])]=[1,700000];self.store._commit(state);self.b['hp']=(1,700000)
        self.r.reward_provider=lambda *a:[dict(template=150246,count=4,bound=True)]
        self.start();raw,out=self.step();self.assertEqual(self.b['hp'],(0,700000));self.assertIsNone(self.g.active)
        self.assertEqual(self.r.context['dead'],[self.b['actor']]);self.assertEqual(len(self.receipts()),2)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x533 for p in out));disk=self.store.path.read_bytes()
        self.r.accepted(raw);self.assertEqual(self.store.path.read_bytes(),disk)

if __name__=='__main__':unittest.main()
