"""Temporary original music flats, atomic profile/powers and offline expiry."""
import copy,json,sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
STATIC=Path(__file__).resolve().parent
sys.path.insert(0,str(STATIC));sys.path.insert(0,str(STATIC/'identity'))
import test_career_session_integration as career
import test_identity_music_local_gain as original
import identity_music_local_gain as gain
import identity_music_effects as effects
from career_profiles import load_profiles
from native_growth_profile import compose_profile,apply_sources
from progression_state import clamped_powers,align_powers
from native_purchase_store import PurchaseError

def lease(song=1,grade=0,serial=1,*,start_ms=1000000):
    proof,_,end=original.completed(song,grade,serial,start_ms=start_ms)
    q=gain.quote_gain({},proof,duration_ms=600000,now_ms=end,instance_id=0x6d000000+serial)
    return q['state_after'],end

class ProfileTests(unittest.TestCase):
    def test_actual_flat_values_derive_once_and_never_change_permanent_rating(self):
        for song,grade in ((1,6),(7,7),(9,4)):
            state=NS(cultivation={},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
            saved,now=lease(song,grade,song);base=load_profiles(130)[5]
            plain=compose_profile(base,state,music_now_ms=now)
            state.identity={'activities':{'music_local_gain':saved}}
            actual=compose_profile(base,state,music_now_ms=now)
            bid=next(iter(saved['completed'].values()))['buff_id']
            expected=apply_sources(plain,[effects.source_for_buff(bid)])
            self.assertEqual(actual['primary'],expected['primary'])
            self.assertEqual(actual['fight'],expected['fight'])
            self.assertEqual(actual['_ratings'],plain['_ratings'])
            self.assertEqual(actual['_rating_basis'],plain['_rating_basis'])
            expired=compose_profile(base,state,music_now_ms=now+600000)
            self.assertEqual(expired['fight'],plain['fight'])
            self.assertEqual(expired['primary'],plain['primary'])
            self.assertEqual(saved['leases'],state.identity['activities']['music_local_gain']['leases'])
    def test_maximum_changes_never_restore_health_or_revive(self):
        profile={'powers':[1700,500]}
        self.assertEqual(clamped_powers({0:(300,1000),1:(200,300)},profile),{0:(300,1700),1:(200,500)})
        self.assertEqual(clamped_powers({0:(0,1000),1:(0,300)},profile),{0:(0,1700),1:(0,500)})
        self.assertEqual(clamped_powers({0:(1400,1700),1:(450,500)},{'powers':[1000,300]}),{0:(1000,1000),1:(300,300)})

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.f=career.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.f.root.joinpath('offline_identity_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy='offline-original-cost-identity-v1')))
        self.role=self.f.session.roles.roles[0];self.role['level']=130;self.role['actor_id']=original.ACTOR
        self.f.select(self.f.session,self.role);self.c=self.f.session;self.h=self.c.identity;self.mall=self.c.active[2]
        s=copy.deepcopy(self.mall.store.state)
        self.health=s.powers[0][1]//2;s.powers[0]=(self.health,s.powers[0][1]);s.powers[1]=(123,s.powers[1][1])
        self.mall.store._commit(s);self.mall._restore()
    def test_failed_completion_then_retry_expire_and_reload_keep_current_health(self):
        saved,now=lease(start_ms=(self.h.state['vitality']['last_update']+1)*1000)
        before=copy.deepcopy(self.mall.store.state);disk=self.mall.store.path.read_bytes()
        profile=copy.deepcopy(self.c.profile);new=copy.deepcopy(self.h.state);new['activities']['music_local_gain']=saved
        with patch('native_purchase_store.os.replace',side_effect=OSError('test disk unavailable')):
            with self.assertRaises(OSError):
                self.h._commit('music_complete',{'test':'completion'},b'owned-completion',self.h._plan(new),now_ms=now)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),disk)
        self.assertEqual(self.c.profile,profile)
        packets=self.h._commit('music_complete',{'test':'completion'},b'owned-completion',self.h._plan(new),now_ms=now)
        self.assertIn(0x515,[career.op(p) for p in packets])
        self.assertEqual(self.mall.store.state.powers[0],(self.health,before.powers[0][1]+700))
        self.assertEqual(self.mall.store.state.powers[1][0],123)
        after=self.mall.store.path.read_bytes()
        self.h._commit('music_complete',{'test':'completion'},b'owned-completion',self.h._plan(new),now_ms=now+300000)
        self.assertEqual(self.mall.store.path.read_bytes(),after)
        self.assertEqual(self.mall.store.state.powers[0][0],self.health)
        # The actual login alignment also preserves current HP/MP when the
        # saved larger maximum expires while disconnected.
        plain=compose_profile(self.c.base_profile,self.mall.store.state,music_now_ms=now+600000)
        self.assertTrue(align_powers(self.mall,plain,lambda *a,**kw:None))
        self.assertEqual(self.mall.store.state.powers[0],(self.health,before.powers[0][1]))
        expired=gain.advance(saved,actor=self.mall.actor,now_ms=now+600000)['state_after']
        new=copy.deepcopy(self.h.state);new['activities']['music_local_gain']=expired
        self.h._commit('music_gain_expire',{'test':'expiry'},b'owned-expiry',self.h._plan(new),now_ms=now+600000)
        self.assertEqual(self.mall.store.state.powers[0],(self.health,before.powers[0][1]))
        self.assertEqual(self.c.profile['fight'],profile['fight'])
        from native_purchase_store import PurchaseStore
        restored=PurchaseStore(self.mall.store.path,self.mall.actor,self.mall.store.policies)
        self.assertEqual(restored.state.identity['activities']['music_local_gain']['leases'],{})
        self.assertEqual(restored.state.powers[0][0],self.health)
    def test_foreign_actor_gain_rejected_before_disk_or_profile_changes(self):
        saved,_=lease();before=copy.deepcopy(self.mall.store.state);disk=self.mall.store.path.read_bytes()
        foreign=copy.deepcopy(saved);foreign['actor']+=1
        for event in foreign['completed'].values():event['actor']+=1;event['source_actor']+=1
        new=copy.deepcopy(before);new.identity['activities']['music_local_gain']=foreign
        with self.assertRaises(PurchaseError):self.mall.store._commit(new)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),disk)

if __name__=='__main__':unittest.main()
