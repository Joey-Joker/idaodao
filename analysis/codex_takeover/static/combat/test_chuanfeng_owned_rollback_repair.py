"""Identity-owned outer-I/O atomicity, actual typed casts/real issued phases.

Temporary Store and captured original NPC fixture only. Does not operate the
game, write production files or replace authoritative damage with a mock.
"""
from pathlib import Path
import copy,sys,unittest,struct
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_owned_authority as fxt
from static.combat import test_basic_owned_atomic_rollback as basic
from static.combat.test_basic_attack_real_routes import positive_feedback
from static.identity.test_native_identity_contracts import cast,ACTOR
from native_entry_owned_authority import owned_entry_request,owned_entry_atomic_rollback

FIELDS=('state','scope','pending','issued','seen','generation','last_result')

class ChuanfengOwnedRollbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fxt.OwnedEntryTests.setUpClass()
    def setUp(self):
        self.f=fxt.OwnedEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.c;self.skills=self.f.skills;self.e=self.skills.entry_skills
        self.owner=self.f.owner;self.w=self.f.w;self.clock=self.f.f.clock;self.target=self.f.target
        self.effect=self.f.f.effect;self.c.movement=self.skills.movement;self.w.rng=lambda:0.
        pos=self.f.f.terrain.pos
        body=struct.pack('>iiiB',round(pos[0]),round(pos[1]),500,pos[3])
        stop=struct.pack('>IIQQI',28+len(body),0xc,0,ACTOR,0xc)+body
        self.skills.movement.observe(0xc,stop)
    def ledger(self):return copy.deepcopy({k:getattr(self.e,k)for k in FIELDS})
    def hp(self):return {rid:mob['hp']for rid,mob in self.w.state['mobs'].items()}
    def marker(self):return self.e.state.get('buffs',{}).get(str(ACTOR),{}).get('171084')if self.e.state else None
    def raw_visuals(self,root,flow,target=None):
        inner=self.f.preflight(root,flow,target=self.target if target is None else target)
        with owned_entry_request(self.c,self.owner,inner):
            return self.skills.handle_request(0x172,inner)or[]
    def failure_then_retry(self,operation,*,retry=None):
        hp=self.hp();state=self.ledger();disk=self.f.f.path.read_bytes();store=copy.deepcopy(self.f.f.store.state)
        resources=copy.deepcopy(self.effect.powers);serial=self.e.serial;observed=[]
        persist=self.owner._persist_combat
        def fail(combat):
            observed.append((self.hp(),copy.deepcopy(self.marker())))
            self.assertNotEqual(self.hp(),hp,'Fixture did not reach the real damage commit boundary')
            self.assertIsNotNone(self.marker(),'Fixture did not reach Chuanfeng installation')
            # Exercise the real identity snapshot/Store validation and atomic
            # writer; fail only its final replace inside this outer persist.
            with patch('native_purchase_store.os.replace',side_effect=OSError('owned outer persistence failure')):
                return persist(combat)
        with patch.object(self.owner,'_persist_combat',side_effect=fail):
            with self.assertRaisesRegex(OSError,'owned outer persistence failure'):operation()
        self.assertTrue(observed)
        self.assertEqual(self.hp(),hp)
        self.assertEqual(self.f.f.path.read_bytes(),disk);self.assertEqual(self.f.f.store.state,store)
        self.assertEqual(self.ledger(),state,'Entry ledger/scope/receipt leaked across failed outer commit')
        self.assertEqual(self.effect.powers,resources)
        self.assertGreater(self.e.serial,serial,'Allocated Buff serial must not be rewound')
        packets=(retry or operation)();hits=positive_feedback(packets)
        self.assertTrue(hits,'Retry must settle the real accepted hit')
        self.assertIsNotNone(self.marker())
        self.assertEqual(self.effect.powers,resources)
        receipts=self.e.state['status']['chuanfeng_hit_receipts'];self.assertEqual(len(receipts),1)
        self.assertEqual(len([p for p in packets if int.from_bytes(p[4:8],'big')==0x161
            and int.from_bytes(p[24:28],'big')==171084]),1)
        after=self.hp();state=self.ledger();disk=self.f.f.path.read_bytes()
        again=(retry or operation)()
        self.assertFalse(positive_feedback(again));self.assertEqual(self.hp(),after)
        self.assertEqual(self.ledger(),state);self.assertEqual(self.f.f.path.read_bytes(),disk)
    def test_generic_kuangfeng_first_hit_outer_save_failure_restores_initial_scope_and_marker(self):
        self.assertIsNone(self.e.scope);self.assertIsNone(self.e.state)
        raw=self.raw_visuals(17121901,701)
        self.failure_then_retry(lambda:self.c.accepted_combat(raw))
    def test_delayed_heiwu_default_outer_failure_restores_ledger_then_raw_default_retries_once(self):
        self.c.handle_request(0x172,cast(17105001,702,self.target))
        self.assertTrue(self.skills.pending)
        self.clock.now=max(self.clock.now,self.skills.pending[0][0])+.001
        raw=self.skills.poll_replies();self.assertTrue(raw)
        self.failure_then_retry(lambda:self.c.accepted_combat(raw))
    def test_actual_feique_landing_outer_failure_restores_marker_scope_and_retries_only_once(self):
        self.c.handle_request(0x172,cast(17104001,703,self.target))
        self.assertTrue(self.w.landings);self.assertIsNone(self.marker())
        self.clock.now=max(j['due']for j in self.w.landings.values())+.001
        self.failure_then_retry(lambda:self.w.atomic(self.w.poll_replies))
    def test_basic_issued_phase_existing_rollback_still_restores_chuanfeng(self):
        self.c.handle_request(0x172,cast(17100001,704,self.target))
        raw=[]
        for _ in range(12):
            self.clock.now=max(self.clock.now,self.e.pending['next_at'])+.00001
            due=self.skills.poll_replies()
            raw=[p for p in due if self.e.authorize(p)and self.e.authorize(p)['kind']=='default']
            if raw:break
            self.c.accepted_combat(due)
        self.assertTrue(raw)
        self.failure_then_retry(lambda:self.c.accepted_combat(raw))
    def test_nonbasic_entry_phase_chuanfeng_and_done_receipt_join_outer_save(self):
        self.c.handle_request(0x172,cast(17102001,705,self.target))
        raw=self.skills.poll_replies()
        self.assertTrue(raw);self.assertFalse(self.e.data['entries'][17102001].get('basic_attack',False))
        self.failure_then_retry(lambda:self.c.accepted_combat(raw))
    def test_replaced_store_is_never_given_the_previous_store_ledger(self):
        mall=self.c.active[2];store=mall.store;replacement=object()
        try:
            with self.assertRaisesRegex(OSError,'different Store'):
                with owned_entry_atomic_rollback(self.c):
                    mall.store=replacement
                    self.e.last_result['belongs_to_replacement_store']=True
                    raise OSError('different Store')
            self.assertIs(mall.store,replacement)
            self.assertTrue(self.e.last_result['belongs_to_replacement_store'])
        finally:mall.store=store

if __name__=='__main__':unittest.main()
