"""Original CPU bit4 codec plus temporary real Store/Items/identity replay.

No real roles, native process, networking, input or production resource grants.
"""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
import native_power4 as xp
from native_purchase_store import PurchaseStore,PurchaseError,VERSION
from native_item_effects import ItemEffects
from career_profiles import load_profiles
from progression_state import scaled_powers,clamped_powers,align_powers
from emulate_empty_actor import CPU,OUTPUT
ACTOR=281475032260659


class Clock:
    def __init__(self):self.now=100.
    def __call__(self):return self.now
    def add(self,n):self.now+=n


class Power4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130)
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.path=self.root/'role.mall.json'
        self.clock=Clock();self.profile=copy.deepcopy(self.profiles[5]);self.events=[]
        self.store=PurchaseStore(self.path,ACTOR,{},initial_powers={0:(123,1000),1:(17,100)},mono_clock=self.clock,wall_clock=lambda:10000.)
        self.effect=ItemEffects(ACTOR,{0:(123,1000),1:(17,100),3:(100,100),9:(13,200)},clock=self.clock)
        self.active=dict(actor=ACTOR,map_id=10011,scene='a'*32,instance=0)
    def ticker(self):return xp.Power4Ticker(self.store,self.effect,lambda:self.profile,lambda:self.active,lambda *a,**k:self.events.append((a,k)))
    def set_xp(self,current,maximum=1000):
        state=copy.deepcopy(self.store.state);state.powers[4]=(current,maximum);self.store._commit(state);self.effect.powers[4]=(current,maximum)

    def test_original_spec14_current_scene_values_stay_zero_no_login_refill(self):
        for profile in self.profiles.values():
            self.assertEqual(profile['powers'][4],0);self.assertEqual(xp.original_spec(profile),(1000,1))
            self.assertEqual(xp.aligned_pair(profile),(0,1000));self.assertEqual(xp.aligned_pair(profile,(321,500)),(321,1000))
        ticker=self.ticker();self.assertEqual(self.store.state.powers[4],(0,1000));self.assertEqual(self.effect.powers[4],(0,1000))
        self.assertEqual(self.store.state.powers[0],(123,1000));self.assertEqual(self.effect.powers[9],(13,200))
        self.assertEqual(ticker.poll(),[]);self.assertEqual(self.store.state.powers[4],(0,1000))

    def test_original_da3_only_bit4_and_native_integer_cache_callback(self):
        ticker=self.ticker();ticker.poll();self.clock.add(1.);packets=ticker.poll()
        self.assertEqual(len(packets),1);packet=packets[0]
        self.assertEqual(int.from_bytes(packet[4:8],'big'),0xDA3);self.assertEqual(struct.unpack_from('>IBii',packet,23),(16,1,1,1000))
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ADE570),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+16,4),1);self.assertEqual(cpu.read(OUTPUT+20,4),1000)
        cpu=CPU(b'');cache=OUTPUT+0x1000;pair=OUTPUT+0x2000;cpu.reg.update(rdx=cache,r8=pair,r9=pair+4)
        cpu.write(pair,1,4);cpu.write(pair+4,1000,4);cpu.run(0x1D81620)
        self.assertEqual(cpu.read(cache+0x120,4)^0xA59CF5B6,1);self.assertEqual(cpu.read(cache+0x124,4)^0xA59CF5B6,1000)
        self.assertEqual(self.events[-1][1]['policy'],'offline-active-second-xp-v1');self.assertFalse(self.events[-1][1]['original_tick_proven'])

    def test_fractional_active_seconds_duplicate_polls_and_maximum_clamp(self):
        ticker=self.ticker();ticker.poll()
        for _ in range(9):self.clock.add(.1);self.assertEqual(ticker.poll(),[])
        self.clock.add(.1);self.assertEqual(len(ticker.poll()),1);self.assertEqual(self.store.state.powers[4],(1,1000))
        raw=self.path.read_bytes();self.assertEqual(ticker.poll(),[]);self.assertEqual(raw,self.path.read_bytes())
        self.set_xp(999);self.clock.add(2);ticker.poll();self.assertEqual(self.store.state.powers[4],(1000,1000))
        self.clock.add(1);self.assertEqual(ticker.poll(),[]);self.assertEqual(self.store.state.powers[4],(1000,1000))

    def test_inactive_death_role_map_scene_instance_and_bool_never_accumulate(self):
        ticker=self.ticker();ticker.poll();self.clock.add(.75);ticker.poll()
        for change in(None,False,True,dict(self.active,actor=ACTOR+1),dict(self.active,scene='not-scene')):
            self.active=change;self.clock.add(1);self.assertEqual(ticker.poll(),[])
        self.active=dict(actor=ACTOR,map_id=10011,scene='a'*32,instance=0);ticker.poll();self.clock.add(.8);ticker.poll()
        for change in(dict(self.active,scene='b'*32),dict(self.active,map_id=10298),dict(self.active,instance=7)):
            self.active=change;self.clock.add(.8);ticker.poll();self.assertEqual(self.store.state.powers[4][0],0)
        state=copy.deepcopy(self.store.state);state.powers[0]=(0,1000);self.store._commit(state);self.clock.add(1);ticker.poll()
        state=copy.deepcopy(self.store.state);state.powers[0]=(123,1000);self.store._commit(state);ticker.poll()
        self.assertEqual(self.store.state.powers[4][0],0);self.clock.add(1);ticker.poll();self.assertEqual(self.store.state.powers[4][0],1)

    def test_long_gap_clock_reversal_disconnect_reset_and_relogin_no_elapsed_grant(self):
        ticker=self.ticker();ticker.poll();self.clock.add(600);self.assertEqual(ticker.poll(),[])
        self.clock.add(1);ticker.poll();self.assertEqual(self.store.state.powers[4][0],1)
        self.clock.add(-.5);self.assertEqual(ticker.poll(),[]);self.clock.add(.5);self.assertEqual(ticker.poll(),[])
        ticker.reset();self.clock.add(1000);self.assertEqual(ticker.poll(),[])
        raw=self.path.read_bytes();reloaded=PurchaseStore(self.path,ACTOR,{},mono_clock=self.clock,wall_clock=lambda:20000.)
        effect=ItemEffects(ACTOR,dict(self.effect.powers),clock=self.clock)
        again=xp.Power4Ticker(reloaded,effect,lambda:self.profile,lambda:self.active)
        self.assertEqual(again.poll(),[]);self.assertEqual(effect.powers[4],(1,1000));self.assertEqual(raw,self.path.read_bytes())

    def test_max_increase_does_not_fill_and_decrease_does_not_percentage_scale(self):
        self.set_xp(321);ticker=self.ticker();ticker.poll();self.profile['fight'][64]=2000
        self.clock.add(.5);self.assertEqual(len(ticker.poll()),1);self.assertEqual(self.store.state.powers[4],(321,2000))
        self.profile['fight'][64]=200;self.clock.add(.5);ticker.poll();self.assertEqual(self.store.state.powers[4],(200,200))
        self.profile['fight'][64]=1000;self.clock.add(.5);ticker.poll();self.assertEqual(self.store.state.powers[4],(200,1000))
        for helper in(scaled_powers,clamped_powers):
            before={0:(50,100),1:(5,10),4:(123,500)};profile=dict(powers=[1000,100],fight=[0]*64+[1000,1])
            self.assertEqual(helper(before,profile)[4],(123,1000))
        self.assertEqual(self.effect.powers[9],(13,200));self.assertEqual(self.store.state.powers[0],(123,1000))

    def test_explicit_zero_and_hpmp_only_inventory_commits_preserve_resource4(self):
        self.set_xp(321);self.store.commit_inventory([],dict(self.store.state.powers)|{0:(100,1000)}, {})
        self.store.commit_inventory([],{0:(90,1000),1:(8,100)}, {})
        self.assertEqual(self.store.state.powers[4],(321,1000))
        self.store.commit_inventory([],{0:(90,1000),1:(8,100),4:(0,1000)}, {})
        reload=PurchaseStore(self.path,ACTOR,{},mono_clock=self.clock,wall_clock=lambda:10000.)
        self.assertEqual(reload.state.powers[4],(0,1000));self.assertEqual(json.loads(self.path.read_text())['version'],VERSION)

    def test_optional_xp_validation_is_strict_and_legacy_codec_still_rejects4(self):
        self.set_xp(3);good=json.loads(self.path.read_text())
        for bad in(None,[],[0,0],[1001,1000],[True,1000],[0,True],[0,2**31],[.5,1000]):
            doc=copy.deepcopy(good);doc['powers']['4']=bad;self.path.write_text(json.dumps(doc))
            with self.assertRaises((ValueError,TypeError)):PurchaseStore(self.path,ACTOR,{})
        for extra in('3','5','04'):
            doc=copy.deepcopy(good);doc['powers'][extra]=[0,1000];self.path.write_text(json.dumps(doc))
            with self.assertRaises(PurchaseError):PurchaseStore(self.path,ACTOR,{})
        from native_inventory_store import decode
        shell=self.store._legacy_shell(self.store.state)
        with self.assertRaises(ValueError):decode(shell,ACTOR,10000.,self.clock())
        shell['powers'].pop('4');self.assertEqual(set(decode(shell,ACTOR,10000.,self.clock()).powers),{0,1})

    def test_atomic_failure_does_not_mutate_disk_state_effect_or_bank_failed_second(self):
        ticker=self.ticker();ticker.poll();self.clock.add(1)
        before=copy.deepcopy(self.store.state);raw=self.path.read_bytes();effect=dict(self.effect.powers)
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('temporary test failure')):
            with self.assertRaises(OSError):ticker.poll()
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.effect.powers,effect)
        self.assertIsNone(ticker.last);self.assertEqual(list(self.root.glob('*.tmp')),[])
        self.assertEqual(ticker.poll(),[]);self.clock.add(1);ticker.poll();self.assertEqual(self.store.state.powers[4][0],1)

    def test_items_unbound_default_never_recovers_and_bound_is_absolute(self):
        import native_gameplay as game
        with patch.object(game,'HERE',self.root):items=game.Items(ACTOR,lambda *a,**k:None,profile=self.profile)
        self.assertEqual(items.bag.effect_handler.powers[4],(0,1000));self.assertEqual(items.poll_replies(),[])
        self.clock.add(500);self.assertEqual(items.poll_replies(),[])
        items.bag.effect_handler.clock=self.clock;items.bind_power4(self.store,lambda:self.active,profile_provider=lambda:self.profile)
        self.assertEqual(items.poll_replies(),[]);self.clock.add(1);self.assertEqual(len(items.poll_replies()),1)
        items.reset_power4();self.clock.add(1000);self.assertEqual(items.poll_replies(),[])

    def test_foreign_store_effect_binding_fails_before_any_migration(self):
        self.effect.actor_id=ACTOR+1
        with self.assertRaisesRegex(ValueError,'actor mismatch'):self.ticker()
        self.assertNotIn(4,self.store.state.powers);self.assertFalse(self.path.exists())

    def bound_items(self,emit=None):
        import native_gameplay as game
        with patch.object(game,'HERE',self.root):
            items=game.Items(ACTOR,emit or (lambda *a,**k:self.events.append((a,k))),profile=self.profile)
        items.bag.effect_handler.clock=self.clock
        items.bind_power4(self.store,lambda:self.active,profile_provider=lambda:self.profile)
        return items

    def test_automatic_io_backoff_limits_logs_and_never_banks_failed_seconds(self):
        items=self.bound_items();items.poll_replies()
        with patch.object(self.store,'_commit',side_effect=OSError('temporary full disk')):
            for _ in range(10):
                self.clock.add(1);self.assertEqual(items.poll_replies(),[])
        errors=[e for e in self.events if e[0]==('offline_xp4_auto_io_backoff',)]
        self.assertEqual(len(errors),1);self.assertEqual(self.store.state.powers[4],(0,1000))
        self.clock.add(1);self.assertEqual(items.poll_replies(),[])
        self.clock.add(1);self.assertEqual(items.poll_replies(),[])
        self.clock.add(1);self.assertEqual(len(items.poll_replies()),1)
        self.assertEqual(self.store.state.powers[4],(1,1000))

    def test_optional_log_io_failure_keeps_committed_da3_but_corruption_propagates(self):
        def broken_logger(*args,**fields):raise OSError('log unavailable')
        items=self.bound_items(broken_logger);items.poll_replies();self.clock.add(1)
        packets=items.poll_replies();self.assertEqual(len(packets),1)
        self.assertEqual(self.store.state.powers[4],(1,1000))
        self.assertEqual(items.bag.effect_handler.powers[4],(1,1000))
        self.clock.add(1)
        with patch.object(self.store,'_commit',side_effect=ValueError('corrupt state')):
            with self.assertRaisesRegex(ValueError,'corrupt state'):items.poll_replies()
        self.assertEqual(self.store.state.powers[4],(1,1000))

    def test_gm_plain_hpmp_restore_does_not_fill_xp_but_explicit_ui_all_does(self):
        from gm_core import execute
        self.set_xp(321)
        items=NS(bag=NS(effect_handler=self.effect),equipment=());mall=NS(store=self.store,actor=ACTOR,items=items,catalog=NS(policies={}))
        mall._restore=lambda:self.effect.powers.update(self.store.state.powers)
        execute(mall,dict(action='restore'),'a'*32)
        self.assertEqual(self.store.state.powers[4],(321,1000));self.assertEqual(self.effect.powers[4],(321,1000))
        result,_=execute(mall,dict(action='restore_resources',scope='all'),'b'*32)
        self.assertEqual(self.store.state.powers[4],(1000,1000));self.assertIn('杀意',result['message'])

    def test_actual_music_complete_replay_max_expiry_preserve_xp_and_do_not_heal(self):
        from static.identity import test_native_identity_music_gain as music_fixture
        music_fixture.GainTests.setUpClass();f=music_fixture.GainTests();f.setUp();self.addCleanup(f.doCleanups)
        f.install(1,2);state=copy.deepcopy(f.store.state);state.powers[4]=(321,1000);f.store._commit(state)
        hp=state.powers[0][0];mp=state.powers[1][0]
        f.play();f.finish();self.assertEqual(f.store.state.powers[4],(321,1000))
        raised=f.store.state.powers[0][1];self.assertEqual(f.store.state.powers[0][0],hp);self.assertEqual(f.store.state.powers[1][0],mp)
        raw=f.path.read_bytes();f.adapter.handle_request(0x4FA9,f.last);f.adapter.poll_replies();self.assertEqual(raw,f.path.read_bytes())
        f.clock.now+=601;f.adapter.poll_replies()
        self.assertEqual(f.store.state.powers[4],(321,1000));self.assertLess(f.store.state.powers[0][1],raised)
        self.assertEqual(f.store.state.powers[0][0],hp);self.assertEqual(f.store.state.powers[1][0],mp)


if __name__=='__main__':unittest.main()
