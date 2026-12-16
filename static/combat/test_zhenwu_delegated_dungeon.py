"""Real Skills18101001->18102001->600ms native tail,temporary real Store."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE),str(HERE.parent/'mall')]
import audit_normal_skill_routes as audit
from native_dungeon_damage import quote_player_attack,skill_metadata
from native_dungeon_runtime import actor_id
from native_purchase_store import PurchaseStore
from native_zhenwu_window import ZhenwuWindow
from skill_protocol import build_cast_visual_probe
from emulate_empty_actor import CPU,OUTPUT

class ZhenwuDelegatedDungeonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=audit.load_profiles(130)[0];audit.fixture.RuntimeTests.setUpClass()
    def setUp(self):
        self.case=audit.RouteCase(self.profile);self.addCleanup(self.case.close)
        self.r=self.case.r;self.s=self.case.skills;self.store=self.case.store;self.clock=self.case.clock;self.b=self.r.boss
    def prepare(self):self.case.route(18101001,1)
    def start(self):
        out=self.case.route(18102001,2)
        self.assertIn('driver',self.r.casts[(18102001,2)]);self.assertEqual(self.r.casts[(18102001,2)]['driver']['status'],'armed')
        self.due=self.s.zhenwu_window.driver_tail[0];self.tail=list(self.s.zhenwu_window.driver_tail[1]);return out
    def finish(self):
        self.clock.advance(max(0,self.due-self.clock())+.00001)
        packets=self.s.poll_replies();return self.r.accepted(packets)
    def phase_receipts(self):return [x for x in self.r.context['casts']if ':driver:18101501:default'in x]
    def prepare_generic(self):
        # 当前配置从真实18101001窗口受理原script_casts18101501；旧18102001
        # 已由description_driver接管，不能手填owner恢复旧不可达的通用路径。
        profile=copy.deepcopy(self.case.profile);profile['_description_semantics_enabled']=True
        self.case.c.profile=self.case.profile=profile;self.s.update_profile(profile)
        from native_zhenwu_shadow import CareerPuppet
        self.case.c.shadow=CareerPuppet(dict(actor_id=self.s.actor,career=0,model='00000000'),self.case.emit)
        self.assertTrue(self.case.c.shadow.on_ground_sample(self.case.movement))
        self.prepare();self.r.accepted(self.s.poll_replies())
        self.assertIs(self.s.entry_skills._career_cast_owner,self.r)
        self.assertTrue(self.s.zhenwu_window.permits(18101501))
        self.assertIn(18101501,profile['script_casts']);self.assertFalse(self.s.entry_skills.handles(18101501))
    def start_generic(self):
        out=self.case.route(18101501,2);cast=self.r.casts[(18101501,2)]
        self.assertTrue(cast['accepted']);self.assertTrue(cast['charged'])
        self.assertNotIn('entry_controller',cast);self.assertNotIn('description_driver',cast)
        self.due=self.s.zhenwu_window.driver_tail[0];self.tail=list(self.s.zhenwu_window.driver_tail[1]);return out
    def generic_receipts(self):return [x for x in self.r.context['casts']if x==f'{self.r.instance}:18101501:2']
    def test_actual_normal_root_only_delayed_default_hits_original_child_once(self):
        self.prepare_generic();hp=self.b['hp'];profile=copy.deepcopy(self.case.profile);row=copy.deepcopy(self.b['row']);plans=[]
        def quote(*a,**kw):plan=quote_player_attack(*a,**kw);plans.append(plan);return plan
        with patch('native_dungeon_damage.quote_player_attack',side_effect=quote):
            initial=self.start_generic();self.assertEqual(self.b['hp'],hp);self.assertEqual(plans,[])
            self.clock.advance(.599);self.assertFalse(self.s.poll_replies());self.assertEqual(self.b['hp'],hp)
            out=self.finish()
        self.assertEqual(len(plans),1);plan=plans[0]
        self.assertEqual(plan['skill_id'],18101501);self.assertIsNone(plan['resolved_spell'])
        self.assertEqual([h['skill_id']for h in plan['hits']],[18101501]);self.assertEqual(plan['maximum_reach'],400)
        f=plan['hits'][0]['original_fields'];self.assertEqual(f['m_eLifeDamageType'],8);self.assertEqual(f['m_nLifeDamageValue'],3)
        self.assertLess(self.b['hp'][0],hp[0]);self.assertEqual(self.b['hp'][1],700000);self.assertEqual(len(self.generic_receipts()),1)
        self.assertEqual(self.case.profile,profile);self.assertEqual(self.b['row'],row)
        # Original native codecs consume actual emitted feedback,not a mock.
        visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15F)
        cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12));self.assertEqual(cpu.read(OUTPUT,4),18101501)
        self.assertEqual(cpu.read(OUTPUT+0x15,8),self.b['actor']);event=OUTPUT+0x21A+(cpu.read(OUTPUT+0x219,1)-1)*0x111
        self.assertEqual(cpu.read(event,1),37);self.assertEqual(cpu.read(event+4,4),plan['damage'])
        power=next(p for p in out if int.from_bytes(p[4:8],'big')==0xDA3);cpu=CPU(power[12:])
        self.assertEqual(cpu.run(0x3ADE570),(0,len(power)-12));self.assertEqual(cpu.read(OUTPUT+16,4),self.b['hp'][0]);self.assertEqual(cpu.read(OUTPUT+20,4),700000)
        after=self.store.path.read_bytes();self.r.accepted(self.tail);self.assertEqual(self.store.path.read_bytes(),after)
        self.case.route(18101501,2);self.assertEqual(self.store.path.read_bytes(),after);self.assertEqual(len(self.generic_receipts()),1)
        reopened=PurchaseStore(self.store.path,audit.ACTOR,self.case.f.policies)
        self.assertEqual(reopened.state.travel['instance']['hp'][str(self.b['actor'])],list(self.b['hp']))
        self.assertIn(f'{self.r.instance}:18101501:2',reopened.state.travel['instance']['casts'])
    def test_parent_mp_and_original_cd_charge_once_not_again_for_late_child(self):
        self.prepare();before=self.store.state.powers[1]
        # Positive MP is a synthetic charge-once fixture;original rootMP0 is
        # left unchanged in production and in the captured skill resources.
        def meta(sid,p=None):return dict(skill_metadata(sid,p),mp_cost=37)if sid==18102001 else skill_metadata(sid,p)
        with patch('native_dungeon_runtime.skill_metadata',side_effect=meta):
            self.start();self.assertEqual(self.store.state.powers[1][0],before[0]-37)
            cd=dict(self.r.cooldowns);self.finish();self.assertEqual(self.store.state.powers[1][0],before[0]-37);self.assertEqual(self.r.cooldowns,cd)
        self.assertEqual(cd[self.r._cd_key(18102001)],100+skill_metadata(18102001,self.case.profile)['cooldown_ms']/1000)
    def test_source_window_actual_request_and_exact_tail_are_required(self):
        # A profile.script_casts list or manually opened controller alone is
        # insufficient:there must be a same-scene accepted basic request.
        self.s.zhenwu_window.on_cast(18101001);out=self.case.route(18102001,2)
        self.assertFalse(self.r.casts[(18102001,2)]['accepted']);self.assertNotIn('driver',self.r.casts[(18102001,2)])
        self.assertEqual(self.phase_receipts(),[])
        # Genuine normal source still works on a fresh case.
        self.setUp();self.prepare();self.start();hp=self.b['hp']
        forged=build_cast_visual_probe(18101501,audit.ACTOR,2,routine=0x100,caster_direction=0.)
        self.clock.advance(.7);self.r.accepted([forged]);self.assertEqual(self.b['hp'],hp)
        self.assertFalse(self.r.casts[(18102001,2)]['hit']);self.assertEqual(self.phase_receipts(),[])
        self.r.accepted(self.s.poll_replies());self.assertLess(self.b['hp'][0],hp[0])
    def test_early_copy_of_real_tail_and_repeated_initial_do_not_advance_or_double_hit(self):
        self.prepare();initial=self.start();hp=self.b['hp'];mp=self.store.state.powers[1];cd=dict(self.r.cooldowns)
        self.r.accepted(self.tail);self.r.accepted(initial)
        self.assertEqual(self.b['hp'],hp);self.assertEqual(self.phase_receipts(),[]);self.assertEqual(self.store.state.powers[1],mp);self.assertEqual(self.r.cooldowns,cd)
        self.finish();self.assertLess(self.b['hp'][0],hp[0]);self.assertEqual(len(self.phase_receipts()),1)
    def test_script_child_does_not_gain_arbitrary_cross_root_damage_authority(self):
        self.prepare();self.case.route(18106001,2);hp=self.b['hp']
        # Normal other-root acknowledgement exists,but a different script
        # child in that flow must still pass the original graph test.
        self.r.accepted([build_cast_visual_probe(18101501,audit.ACTOR,2,routine=0x100,caster_direction=0.)])
        self.assertEqual(self.b['hp'],hp);self.assertEqual(self.phase_receipts(),[])
        self.assertTrue(any(e=='dungeon_hit_rejected'and v.get('reason')=='resolved_skill_not_descendant'for e,v in self.case.events))
    def test_new_accepted_cast_cancels_source_tail_rejected_cast_does_not(self):
        self.prepare();self.start();self.case.route(18106001,3);hp=self.b['hp']
        self.assertIsNone(self.s.zhenwu_window.driver_tail);self.clock.advance(.7);self.r.accepted(self.s.poll_replies());self.assertEqual(self.b['hp'],hp)
        self.assertEqual(self.r.casts[(18102001,2)]['driver']['status'],'cancelled')
        #18103001 is now a recovered active entry,not a rejection fixture.
        self.setUp();self.prepare();self.start();hp=self.b['hp'];self.case.route(18116001,3)
        self.assertIsNotNone(self.s.zhenwu_window.driver_tail);self.finish();self.assertLess(self.b['hp'][0],hp[0])
        self.setUp();self.prepare();self.start();self.case.route(18103001,3)
        self.assertTrue(self.s.entry_skills.last_result['accepted']);self.assertIsNone(self.s.zhenwu_window.driver_tail)
    def test_scene_exit_reset_death_boss_and_career_changes_cannot_reactivate_tail(self):
        for kind in ('scene','exit','reset','death','boss','career','window','expired','intro'):
            self.setUp();self.prepare();self.start();hp=self.b['hp']
            if kind=='scene':self.r.c.npcs.scene=43
            elif kind=='exit':self.r.before_leave()
            elif kind=='reset':self.r.scene_loaded(audit.MAP)
            elif kind=='death':
                s=copy.deepcopy(self.store.state);s.powers[0]=(0,s.powers[0][1]);self.store._commit(s)
            elif kind=='boss':self.b['actor']+=1
            elif kind=='career':self.r.c.profile=dict(self.case.profile,id=5)
            elif kind=='window':self.s.zhenwu_window=ZhenwuWindow(audit.ACTOR,self.clock)
            elif kind=='expired':self.clock.advance(3.)
            elif kind=='intro':self.r.intros=NS(blocked=lambda bid:True)
            self.clock.advance(.7);self.r.accepted(self.tail if kind in('window','reset')else self.s.poll_replies())
            with self.subTest(kind=kind):self.assertEqual(self.b['hp'],hp);self.assertEqual(self.phase_receipts(),[])
            if kind=='scene':
                self.r.c.npcs.scene=42;self.r.accepted(self.tail);self.assertEqual(self.b['hp'],hp)
    def test_fresh_native_range_is400_not_parent4000_and_whiff_has_one_receipt(self):
        for kind in ('far','height','layer','missing','moving_target'):
            self.setUp();self.prepare();self.start();hp=self.b['hp'];original=self.case.f.terrain.point
            if kind=='far':self.case.f.terrain.point=(self.b['physical'][0]+401,*original[1:])
            elif kind=='height':self.case.f.terrain.point=(*original[:2],original[2]+401,original[3])
            elif kind=='layer':self.case.f.terrain.point=(*original[:3],1)
            elif kind=='missing':self.case.f.terrain.have_sample=False
            else:
                p=self.b['physical'];self.b['step']=dict(start=p,end=(p[0]+2000,*p[1:]),begin=self.clock(),end_at=self.clock()+2)
            self.finish()
            with self.subTest(kind=kind):self.assertEqual(self.b['hp'],hp);self.assertEqual(len(self.phase_receipts()),1)
            self.case.f.terrain.point=original;self.case.f.terrain.have_sample=True;self.b['step']=None
            self.r.accepted(self.tail);self.assertEqual(self.b['hp'],hp)
        self.setUp();self.prepare();self.start();p=self.b['physical'];self.case.f.terrain.point=(p[0]+400,*p[1:]);hp=self.b['hp']
        self.finish();self.assertLess(self.b['hp'][0],hp[0])
    def test_failed_commit_preserves_hp_phase_receipt_and_allows_same_owned_tail_retry(self):
        self.prepare_generic();self.start_generic();hp=self.b['hp'];disk=self.store.path.read_bytes();self.clock.advance(.7);tail=self.s.poll_replies()
        before=copy.deepcopy((self.store.state,self.s.entry_skills.state,self.r.casts,self.r.rng.getstate()))
        with patch.object(self.store,'_commit',side_effect=OSError('synthetic atomic failure')):
            with self.assertRaises(OSError):self.r.accepted(tail)
        self.assertEqual(self.b['hp'],hp);self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.generic_receipts(),[])
        self.assertEqual((self.store.state,self.s.entry_skills.state,self.r.casts,self.r.rng.getstate()),before)
        self.assertFalse(self.r.casts[(18101501,2)]['hit'])
        with patch.object(self.store,'_commit',wraps=self.store._commit)as writes:self.r.accepted(tail)
        self.assertEqual(writes.call_count,1);self.assertLess(self.b['hp'][0],hp[0]);self.assertEqual(len(self.generic_receipts()),1)
        after=self.store.path.read_bytes();rng=self.r.rng.getstate()
        with patch.object(self.store,'_commit',wraps=self.store._commit)as writes:self.r.accepted(tail)
        self.assertEqual(writes.call_count,0);self.assertEqual(self.store.path.read_bytes(),after);self.assertEqual(self.r.rng.getstate(),rng)
    def test_real_delayed_kill_reward_and_phase_receipt_are_one_transaction(self):
        self.prepare_generic();s=copy.deepcopy(self.store.state);s.travel['instance']['hp'][str(self.b['actor'])]=[1,700000]
        self.store._commit(s);self.b['hp']=(1,700000);self.r.reward_provider=lambda *a:[dict(template=150246,count=4,bound=True)]
        self.start_generic()
        with patch.object(self.store,'_commit',wraps=self.store._commit)as writes:out=self.finish()
        self.assertEqual(writes.call_count,1);self.assertEqual(self.b['hp'],(0,700000));self.assertEqual(len(self.generic_receipts()),1)
        self.assertEqual(self.r.context['dead'],[self.b['actor']]);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x533 for p in out))
        self.assertEqual(self.store.state.travel['dungeons']['records'][str(audit.MAP)]['kills'],{'1':1})
        raw=self.store.path.read_bytes();self.r.accepted(self.tail);self.assertEqual(self.store.path.read_bytes(),raw)
    def test_role_deactivation_can_clear_pending_driver_after_handlers_detach(self):
        self.prepare();self.start();raw=self.store.path.read_bytes()
        # Coordinator deactivation detaches active handlers before reset.
        self.r.c.active=[];self.r.reset()
        self.assertIsNone(self.r.instance);self.assertEqual(self.r.casts,{})
        self.assertEqual(self.store.path.read_bytes(),raw)

if __name__=='__main__':unittest.main()
