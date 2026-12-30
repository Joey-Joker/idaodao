"""Real schema21 PurchaseStore + ordered Incoming + relog bridge verification."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore,VERSION
from native_shenbing_combat import ShenbingCombat,bind
from native_shenbing_combat_runtime import runtime_part,replace_part,ROSE_SCHEMA
from native_shenbing_advanced_qls import QlsRejected
from native_combat_effect_pipeline import quote,committed
from shenbing_state import default_progress

ACTOR=0x1000000001234
SCOPE=(ACTOR,10940,'bridge-scene',0)
def progress(level=8):
    p=default_progress();p['rows'][15]=dict(level=level,zhiliao={},zhuhun=0);p['qls_enabled']=1
    return p

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'role.mall.json';self.now=100.
        self.store=self.load();state=copy.deepcopy(self.store.state);state.shenbing=progress();self.store._commit(state)
        self.controller=ShenbingCombat(ACTOR,self.store,clock=lambda:self.now)
    def load(self):
        return PurchaseStore(self.path,ACTOR,{},initial_powers={0:(10,100),1:(40,100)},
            initial_wallets=dict(points=0,bound_points=0,score=0))
    def incoming(self,controller=None,damage=50,event='npc:1'):
        controller=controller or self.controller
        return quote(SCOPE,event,damage,controller.store.state.powers,(controller,))
    def persist(self,plan,controller=None):
        controller=controller or self.controller
        proposed=controller.replace_state(controller.store.state,plan)
        controller.store._commit(proposed);committed(plan)
        return proposed
    def test_one_schema21_write_contains_hp_and_runtime_then_relog_retains_icd(self):
        self.assertGreaterEqual(VERSION,21);plan=self.incoming();before=self.path.read_bytes()
        proposed=self.controller.replace_state(self.store.state,plan)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(proposed.powers[0],(25,100));self.assertEqual(runtime_part(proposed.shenbing_runtime,'qls',actor=ACTOR)['ready_at'],400.)
        self.store._commit(proposed);committed(plan)
        disk=json.loads(self.path.read_bytes())
        self.assertEqual(disk['version'],VERSION);self.assertEqual(disk['powers']['0'],[25,100])
        self.assertEqual(runtime_part(disk['shenbing_runtime'],'qls',actor=ACTOR)['ready_at'],400.)
        self.now=104.;fresh=ShenbingCombat(ACTOR,self.load(),clock=lambda:self.now)
        self.assertFalse(fresh.can_defend(SCOPE))
        again=self.incoming(fresh,damage=30,event='npc:2')
        self.assertEqual(again.hp_after,(0,100));self.assertEqual(again.stages[0].transition.reason,'rebirth_cooldown')
        self.assertFalse(fresh.qls.dump_runtime()['ready_at']==0)
    def test_store_failure_leaves_hp_disk_and_controller_icd_unchanged(self):
        plan=self.incoming();proposed=self.controller.replace_state(self.store.state,plan)
        disk=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(),disk);self.assertEqual(self.store.state,state)
        self.assertEqual(self.controller.qls.runtime.ready_at,0)
        self.assertTrue(self.controller.can_defend(SCOPE))
        with self.assertRaisesRegex(QlsRejected,'store_commit_required'):committed(plan)
    def test_hp_omitted_from_runtime_commit_is_rejected(self):
        plan=self.incoming();wrong=copy.deepcopy(self.store.state)
        wrong.shenbing_runtime=self.controller.after_state(plan);self.store._commit(wrong)
        with self.assertRaisesRegex(QlsRejected,'hp_mp_commit_required'):committed(plan)
        self.assertEqual(self.controller.qls.runtime.ready_at,0)
    def test_can_defend_current_flags_and_scope_without_profile_authority(self):
        self.assertTrue(self.controller.can_defend(SCOPE))
        proposed=copy.deepcopy(self.store.state);proposed.shenbing['qls_enabled']=0;self.store._commit(proposed)
        self.assertFalse(self.controller.can_defend(SCOPE))
        self.assertEqual(self.incoming().stages[0].transition.reason,'qls_not_owned_enabled')
        self.assertFalse(self.controller.can_defend((ACTOR+1,10940,'bridge-scene',0)))
    def test_same_store_profile_sync_rebind_reuses_controller_and_scene_reentry_loads_icd(self):
        c=SimpleNamespace(active=[None,None,SimpleNamespace(actor=ACTOR,store=self.store)],
            role=dict(actor_id=ACTOR),npcs=SimpleNamespace(map_id=10940,scene='bridge-scene'))
        controller=bind(c,clock=lambda:self.now);self.persist(self.incoming(controller),controller)
        runtime=copy.deepcopy(controller.qls.dump_runtime())
        # Profile replacements and repeated binding do not recreate the clock.
        c.profile={'unrelated':'new stats'}
        self.assertIs(bind(c,clock=lambda:0),controller)
        self.assertEqual(controller.qls.dump_runtime(),runtime)
        c.npcs.scene='reentered';self.assertFalse(controller.can_defend(SCOPE))
        self.now=104.;self.assertFalse(controller.can_defend((ACTOR,10940,'reentered',0)))
        c.active[2].store=self.load();fresh=bind(c,clock=lambda:self.now)
        self.assertIsNot(fresh,controller);self.assertEqual(fresh.qls.runtime.ready_at,400.)
    def test_changed_progress_or_hp_between_quote_and_store_rejects_whole_proposal(self):
        plan=self.incoming();old=copy.deepcopy(self.store.state)
        newer=copy.deepcopy(old);newer.shenbing['qls_enabled']=0;self.store._commit(newer)
        with self.assertRaisesRegex(QlsRejected,'progress_changed'):self.controller.replace_state(self.store.state,plan)
        self.store._commit(old)
        newer=copy.deepcopy(old);newer.powers[0]=(9,100);self.store._commit(newer)
        with self.assertRaisesRegex(ValueError,'resources changed'):self.controller.replace_state(self.store.state,plan)
    def test_version20_bind_is_read_only_and_first_real_hit_migrates_hp_plus_icd(self):
        doc=json.loads(self.path.read_bytes());doc['version']=20;doc.pop('shenbing_runtime')
        self.path.write_text(json.dumps(doc),encoding='utf8');disk=self.path.read_bytes()
        fresh=ShenbingCombat(ACTOR,self.load(),clock=lambda:self.now)
        self.assertEqual(self.path.read_bytes(),disk)
        self.persist(self.incoming(fresh),fresh)
        doc=json.loads(self.path.read_bytes())
        self.assertEqual((doc['version'],doc['powers']['0'],runtime_part(doc['shenbing_runtime'],'qls',actor=ACTOR)['ready_at']),(VERSION,[25,100],400.))
    def test_plain_damage_preserves_uninitialized_runtime_and_other_state(self):
        plan=self.incoming(damage=1);before=copy.deepcopy(self.store.state)
        after=self.persist(plan)
        self.assertEqual(after.powers[0],(9,100));self.assertEqual(after.shenbing_runtime,{})
        self.assertEqual(after.shenbing,before.shenbing);self.assertEqual(after.wallets,before.wallets)
    def test_wrapper_proposal_preserves_independent_rose_cooldown(self):
        # Pure future-format proposal test;the existing real Store21 validator
        # is deliberately NOT bypassed to claim a durable schema22 write.
        rose=dict(schema=ROSE_SCHEMA,actor=ACTOR,version=1,last_cast_serial=3,ready_at=130.,events=['root:3'])
        state=copy.deepcopy(self.store.state)
        state.shenbing_runtime=replace_part({},'rose',rose,actor=ACTOR)
        owner=SimpleNamespace(actor=ACTOR,state=state)
        controller=ShenbingCombat(ACTOR,owner,clock=lambda:self.now)
        plan=self.incoming(controller)
        proposed=controller.replace_state(owner.state,plan)
        self.assertEqual(runtime_part(proposed.shenbing_runtime,'rose',actor=ACTOR),rose)
        self.assertEqual(runtime_part(proposed.shenbing_runtime,'qls',actor=ACTOR)['ready_at'],400.)
        self.assertEqual(runtime_part(owner.state.shenbing_runtime,'qls',actor=ACTOR),{})

if __name__=='__main__':unittest.main()
