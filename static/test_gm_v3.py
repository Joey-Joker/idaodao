"""GM level transport and actual save/profile preflight, only temporary files."""
import copy,json,struct,sys,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_v2 as fixtures
from gm_core import execute,snapshot,GM_VERSION
from gm_online_level import OnlineLevel,align_identity,xp_thresholds
from native_role_store import load_roles,save_roles
from native_growth_profile import compose_profile
from progression_state import scaled_powers
from career_profiles import load_profiles

class OnlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.ExpandedGMTests.setUpClass()
    def setUp(self):
        self.fixture=fixtures.ExpandedGMTests();self.fixture.setUp()
        self.mall=self.fixture.mall;self.role=copy.deepcopy(self.fixture.role)
        profile=compose_profile(self.fixture.profile,self.mall.store.state)
        proposed=copy.deepcopy(self.mall.store.state);proposed.powers=scaled_powers(proposed.powers,profile)
        self.mall.store._commit(proposed);self.mall._restore()
        self.skills=SimpleNamespace(update_profile=lambda p:setattr(self.skills,'profile',p),profile=profile)
        self.events=[]
        self.c=SimpleNamespace(active=[self.skills,self.mall.items,self.mall],scene_ready=True,identity=None,
            role=self.role,roles=SimpleNamespace(roles=[self.role]),gm=SimpleNamespace(profile=profile),
            profile=profile,base_profile=self.fixture.profile,team=None,emit=lambda *a,**k:self.events.append((a,k)))
        self.handler=OnlineLevel(self.c,self.c.emit)
    def tearDown(self):self.fixture.tearDown()
    def apply(self,level,rid=None):
        return self.handler(self.mall,self.role,dict(action='set_level',level=level),rid or f'{level:032x}')
    def test_upgrade_downgrade_and_current_role_profile_are_consistent(self):
        old=copy.deepcopy(self.mall.store.state)
        result,packets=self.apply(130)
        self.assertFalse(result['requires_relogin']);self.assertEqual(self.role['level'],130)
        self.assertEqual(load_roles(self.fixture.root/'offline_roles.json')[0]['level'],130)
        self.assertEqual(self.c.base_profile['level'],130);self.assertIs(self.c.profile,self.skills.profile)
        self.assertIs(self.c.profile,self.mall.items.profile)
        self.assertIs(self.c.profile,self.c.gm.profile)
        fields=struct.unpack('>iQiiQQQ',packets[0][12:])
        self.assertEqual(fields[:4],(0,self.role['actor_id'],130,110))
        self.assertEqual(fields[4:],(0,xp_thresholds()[(5,130)],0))
        self.assertEqual(self.mall.store.state.items,old.items)
        for field in ('wallets','cultivation','equipped','travel','installed_bags','ready_at'):
            self.assertEqual(getattr(self.mall.store.state,field),getattr(old,field),field)
        after=copy.deepcopy(self.mall.store.state)
        self.apply(1);self.assertEqual(self.role['level'],1)
        self.assertEqual(self.mall.store.state.powers[0][1],self.c.profile['powers'][0])
        self.assertEqual(self.mall.store.state.cultivation,after.cultivation)
    def test_completed_retry_never_rolls_back_a_later_level(self):
        self.apply(130,'a'*32);self.apply(110,'b'*32)
        before=self.mall.store.path.read_bytes();result,packets=self.apply(130,'a'*32)
        self.assertEqual(struct.unpack('>iQiiQQQ',packets[0][12:])[2],110);self.assertEqual(self.role['level'],110)
        self.assertEqual(result['runtime_level'],110)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_failure_after_commit_retries_runtime_without_reapplying_state(self):
        rid=self.fixture.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        with patch.object(self.skills,'update_profile',side_effect=ValueError('projection failure')):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'pending')
        self.assertEqual(load_roles(self.fixture.root/'offline_roles.json')[0]['level'],130)
        self.assertNotEqual(self.skills.profile['level'],130)
        before=self.mall.store.path.read_bytes()
        packets=self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'applied');self.assertTrue(packets)
        self.assertEqual(self.skills.profile['level'],130);self.assertEqual(self.c.base_profile['level'],130)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_restore_failure_after_commit_is_pending_until_live_projection_recovers(self):
        rid=self.fixture.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        with patch.object(self.mall,'_restore',side_effect=OSError('restore failure')):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'pending')
        self.assertEqual(self.role['level'],110)
        before=self.mall.store.path.read_bytes()
        self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'applied')
        self.assertEqual(self.role['level'],130);self.assertEqual(self.skills.profile['level'],130)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_queue_ack_failure_replays_current_packets_without_rewriting_or_healing(self):
        import sqlite3
        rid=self.fixture.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        with patch.object(self.fixture.bus,'finish',side_effect=sqlite3.OperationalError('ack failure')):
            with self.assertRaises(sqlite3.OperationalError):
                self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'pending')
        before=self.mall.store.path.read_bytes()
        packets=self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'applied');self.assertTrue(packets)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_preflight_failure_during_pending_role_intent_keeps_later_commands_waiting(self):
        rid=self.fixture.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        commit=self.mall.store._commit;calls=[0]
        def fail_final(state):
            calls[0]+=1
            if calls[0]==2:raise OSError('final commit')
            return commit(state)
        with patch.object(self.mall.store,'_commit',side_effect=fail_final):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        later=self.fixture.bus.submit(self.role['actor_id'],dict(action='wallet',currency='silver',amount=1))
        with patch('gm_level_protocol.build_level_sync',side_effect=ValueError('temporary resource fault')):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'pending')
        self.assertEqual(self.fixture.bus.get(later)['state'],'pending')
        self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'applied')
        self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.fixture.bus.get(later)['state'],'applied')
    def test_preflight_failure_never_writes_either_file(self):
        before=self.mall.store.path.read_bytes();roles=(self.fixture.root/'offline_roles.json').read_bytes()
        with patch('gm_level_protocol.build_level_sync',side_effect=ValueError('codec')):
            with self.assertRaises(ValueError):self.apply(130)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual((self.fixture.root/'offline_roles.json').read_bytes(),roles)
        self.assertEqual(self.role['level'],110)
    def test_role_write_and_final_commit_retry_apply_runtime_only_once(self):
        rid=self.fixture.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        with patch('gm_levels.save_roles',side_effect=OSError('blocked')):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(self.role['level'],110);self.assertEqual(self.fixture.bus.get(rid)['state'],'pending')
        commit=self.mall.store._commit
        with patch.object(self.mall.store,'_commit',side_effect=OSError('final')):
            self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertEqual(load_roles(self.fixture.root/'offline_roles.json')[0]['level'],130)
        self.assertEqual(self.role['level'],110)
        packets=self.fixture.bus.process(self.mall,self.role,self.c.profile,True,level_handler=self.handler)
        self.assertTrue(packets);self.assertEqual(self.role['level'],130)
        self.assertEqual(self.fixture.bus.get(rid)['state'],'applied')
        self.assertEqual(len(self.events),1)
    def test_scene_not_ready_never_changes_level(self):
        self.c.scene_ready=False
        self.assertFalse(self.handler.ready())
        with self.assertRaises(ValueError):self.apply(130)
        self.assertEqual(self.role['level'],110)
    def test_live_bridge_waits_for_scene_then_publishes_new_level(self):
        from gm_core import LiveGM
        self.c.hunyuan=SimpleNamespace(query=lambda:None)
        bridge=LiveGM(self.mall,self.role,self.c.profile,self.c.emit,coordinator=self.c);self.c.gm=bridge
        rid=bridge.bus.submit(self.role['actor_id'],dict(action='set_level',level=130))
        self.c.scene_ready=False;self.assertEqual(bridge.poll(),[])
        self.assertEqual(bridge.bus.get(rid)['state'],'pending')
        self.c.scene_ready=True;bridge.next_poll=0
        self.assertTrue(bridge.poll());self.assertEqual(bridge.bus.get(rid)['state'],'applied')
        bridge.next_poll=0;bridge.last_publish=0;bridge.poll()
        self.assertEqual(bridge.bus.read_snapshot(self.role['actor_id'])['level'],130)
        self.assertEqual(bridge.bus.read_snapshot(self.role['actor_id'])['gm_version'],GM_VERSION)
    def test_every_career_updates_the_real_skill_handler_and_powers(self):
        from native_gameplay import Skills
        candidate=Path(__file__).resolve().parents[1]/'player_speed_candidate.dat'
        for career,base in load_profiles(110).items():
            with self.subTest(career=career):
                role=dict(self.role,career=career,level=110)
                save_roles(self.fixture.root/'offline_roles.json',[role])
                self.role.clear();self.role.update(role)
                self.c.roles.roles=[self.role]
                self.c.profile=compose_profile(base,self.mall.store.state)
                real=Skills(candidate,self.c.emit,profile=self.c.profile,actor=role['actor_id'])
                self.c.active[0]=real
                real.bind_power_effect(self.mall.items.bag.effect_handler)
                result,packets=self.apply(120,f'{career+500:032x}')
                self.assertEqual(real.profile['level'],120)
                self.assertEqual(self.mall.store.state.powers[0][1],real.profile['powers'][0])
                self.assertEqual(real.actor,role['actor_id'])
                self.assertEqual(self.role['level'],120)
                self.assertNotIn(0x343,[int.from_bytes(p[4:8],'big')for p in packets])
    def test_identity_caps_preserve_balance_jobs_and_history(self):
        import identity_core
        from vitality_state import initialize,base_maximum
        proposed=copy.deepcopy(self.mall.store.state);now=int(time.time())
        proposed.identity['core']=identity_core.initial_core(110,'SEX_MALE',now)
        proposed.identity['vitality']=initialize(5,110,now,current=1234,restore_sec=60,restore_count=640)
        core=copy.deepcopy(proposed.identity['core']);activities=copy.deepcopy(proposed.identity['activities'])
        align_identity(proposed,dict(self.role,level=130),now=now,schedule=())
        self.assertEqual(proposed.identity['vitality']['current'],1234)
        self.assertEqual(proposed.identity['vitality']['maximum'],base_maximum(5,130))
        self.assertEqual(proposed.identity['core']['identities'],core['identities'])
        self.assertEqual(proposed.identity['core']['train'],core['train'])
        self.assertEqual(proposed.identity['core']['talent_exp']['exp'],core['talent_exp']['exp'])
        self.mall.store._commit(proposed);self.mall._restore()
        self.c.identity=SimpleNamespace(clock=lambda:now,schedule=())
        result,packets=self.apply(130,'f'*32)
        self.assertFalse(result['requires_relogin'])
        self.assertEqual(self.mall.store.state.identity['vitality']['current'],1234)
        self.assertGreater(len(packets),8) # Native vitality + identity core sync are encoded too.
    def test_snapshot_and_presets_use_actual_catalog_without_granting(self):
        from gm_server import GMApp
        from native_mall_catalog import MallCatalog
        from gm_features import item_catalog,category,PRESETS
        catalog=MallCatalog();self.assertEqual(item_catalog(catalog)['4022002']['name'],'中级矢袋王屋')
        app=SimpleNamespace(catalog=catalog,fixed_gifts={})
        rows=GMApp.find_items(app,'4022002','',0,'identity')['items']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['feature_category'],'identity')
        for key in PRESETS:
            self.assertTrue(GMApp.find_items(app,'','',0,key)['items'],key)
        before=self.mall.store.path.read_bytes();data=snapshot(self.mall,self.role,self.c.profile,True)
        self.assertEqual(data['gm_version'],GM_VERSION);self.assertEqual(len(data['attributes']),5)
        self.assertTrue({'心法','经脉','灵势','经纬','珑铸','领悟','身份'}<={r['name'] for r in data['progression']})
        self.assertEqual(self.mall.store.path.read_bytes(),before)

if __name__=='__main__':unittest.main()
