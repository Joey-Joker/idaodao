"""Original cost/link resources, paid-credit and old-C3C migration tests."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_core as core
import identity_protocol as wire
import identity_reset as reset
from identity_catalog import IdentityCatalog

class ResetTests(unittest.TestCase):
    def test_default_components_detached_and_custom_catalog_not_cached(self):
        groups=reset.components();key=next(iter(groups));expected=list(groups[key]);groups[key].clear()
        self.assertEqual(reset.components()[key],expected)
        custom=IdentityCatalog();self.assertEqual(reset.components(custom),reset.components())
        linked=next(k for k,v in reset.components(custom).items()if len(v)>1)
        for row in custom.talents.values():
            for i in range(1,8):row['enLinkIdentity'+str(i)+'Type']='IDENTITY_TYPE_NONE'
        self.assertEqual(reset.components(custom)[linked],[':'.join(map(str,linked))])
        row=custom.talents[linked];row.update(enLinkIdentity1Type='IDENTITY_TYPE_8',iLinkTalent1ID='999999')
        with self.assertRaises(ValueError):reset.components(custom)
    @classmethod
    def setUpClass(cls):cls.catalog=IdentityCatalog()
    def setUp(self):
        self.role={'level':130,'gender':1};self.now=1000;self.history={}
        self.s=core.initial_core(130,1,self.now);self.s['talent_exp']['exp']=1_000_000
        self.s=core.quote(self.role,self.s,dict(action='change',identity_id=8,identity_index=1),self.now)['progress']
        # Explicit pre-opened slot fixture isolates refund/source arithmetic;
        # it does not claim the empty identity satisfies real unlock stage gates.
        self.s['identities'].append(dict(identity_index=2,identity_id=10,identity_state=2,level=0,consume_exp=0,talents=[]))
        self.ledger=reset.migrate(self.s)
    def learn(self,iid,tid,level=1,receipt=None):
        receipt=receipt or f'r{len(self.history)}';cmd=dict(action='learn',identity_id=iid,talent_id=tid,talent_level=level)
        before=copy.deepcopy(self.s);q=core.quote(self.role,before,cmd,self.now,self.catalog)
        self.s=q['progress'];self.ledger=reset.append_learning(self.ledger,before,self.s,cmd,
            actual_talent_exp=q['costs']['talent_exp'],receipt=receipt,catalog=self.catalog)
        self.history[receipt]=dict(operation='core_learn',command=cmd,response=[p.hex()for p in q['packets']])
        return q
    def cancel(self,iid,**kw):
        q=reset.quote_reset(self.s,self.ledger,dict(action='cancel',identity_id=iid),self.now,
            cooldown_policy=reset.COOLDOWN_POLICY,catalog=self.catalog,**kw)
        self.s=q['progress'];self.ledger=q['ledger'];return q
    def test_original_first_second_third_costs_and_explicit_cd_policy(self):
        with self.assertRaisesRegex(ValueError,'cooldown omitted'):reset.reset_cost(self.s,1000)
        q=reset.reset_cost(self.s,1000,cooldown_policy=reset.COOLDOWN_POLICY)
        self.assertEqual(q['costs'],{'bound_silver':100000});self.assertEqual(q['metadata']['cooldown_source'],reset.COOLDOWN_POLICY)
        self.s['reset_times']=1
        self.assertEqual(reset.reset_cost(self.s,1000,cooldown_policy=reset.COOLDOWN_POLICY)['costs'],{'bound_silver':500000})
        self.s['reset_times']=2
        self.assertEqual(reset.reset_cost(self.s,1000,cooldown_policy=reset.COOLDOWN_POLICY)['template_costs'],[dict(template_id=9554010,count=1)])
        self.s['last_reset_time']=999
        with self.assertRaisesRegex(ValueError,'cooldown active'):reset.reset_cost(self.s,1000,cooldown_seconds=10)
    def test_actual_paid_then_link_free_transfer_last_alias_refund_once(self):
        paid=self.learn(8,16);free=self.learn(10,1)
        self.assertEqual(paid['costs']['talent_exp'],15200);self.assertEqual(free['costs']['talent_exp'],0)
        self.assertEqual(len(self.ledger['credits']),1);exp=self.s['talent_exp']['exp']
        q=self.cancel(8);self.assertEqual(q['refund_exp'],0);self.assertEqual(self.s['talent_exp']['exp'],exp)
        b=next(r for r in self.s['identities']if r['identity_id']==10)
        self.assertEqual(b['consume_exp'],15200);self.assertEqual(len(q['transfers']),1)
        q=self.cancel(10);self.assertEqual(q['refund_exp'],15200);self.assertEqual(self.s['talent_exp']['exp'],1_000_000)
        self.assertEqual(self.s['talent_exp']['cost_exp'],0)
        self.assertTrue(all(r['status']=='refunded'for r in self.ledger['credits'].values()))
        with self.assertRaises(ValueError):self.cancel(10)
    def test_free_alias_reset_first_no_refund_then_original_payer_full(self):
        self.learn(8,16);self.learn(10,1)
        self.assertEqual(self.cancel(10)['refund_exp'],0)
        self.assertEqual(self.cancel(8)['refund_exp'],15200)
    def test_relearn_after_reset_pays_new_credit_not_duplicate_old_refund(self):
        self.learn(8,16);self.cancel(8);self.cancel(10);before=copy.deepcopy(self.s)
        self.s=core.quote(self.role,self.s,dict(action='change',identity_id=8,identity_index=1),self.now)['progress']
        self.ledger=reset.rebind_unchanged(self.ledger,before,self.s)
        self.learn(8,16,receipt='new-paid');self.assertEqual(len(self.ledger['credits']),2)
        self.assertEqual(self.cancel(8)['refund_exp'],15200)
        self.assertEqual(self.s['talent_exp']['exp'],1_000_000)
    def test_migrate_complete_original_C3C_history_proves_shared_payer(self):
        self.learn(8,16);self.learn(10,1)
        migrated=reset.migrate(self.s,self.history)
        self.assertEqual(migrated['migration'],'complete-original-C3C-receipts')
        q=reset.quote_reset(self.s,migrated,dict(action='cancel',identity_id=8),1000,cooldown_policy=reset.COOLDOWN_POLICY)
        self.assertEqual(q['refund_exp'],0);self.assertEqual(q['transfers'][0]['to_identity'],10)
    def test_ambiguous_old_shared_paid_reset_refused_unshared_can_refund(self):
        self.learn(8,16);self.learn(10,1)
        migrated=reset.migrate(self.s,{})
        self.assertIn('unattributed',migrated['migration'])
        with self.assertRaisesRegex(ValueError,'旧档共享付费'):reset.quote_reset(self.s,migrated,dict(action='cancel',identity_id=8),1000,cooldown_policy=reset.COOLDOWN_POLICY)
        # The free alias has consume_exp0: removing it cannot create a refund.
        q=reset.quote_reset(self.s,migrated,dict(action='cancel',identity_id=10),1000,cooldown_policy=reset.COOLDOWN_POLICY)
        q=reset.quote_reset(q['progress'],q['ledger'],dict(action='cancel',identity_id=8),1000,cooldown_policy=reset.COOLDOWN_POLICY)
        self.assertEqual(q['refund_exp'],15200)
    def test_old_incomplete_or_corrupt_history_does_not_claim_proven(self):
        self.learn(8,16);self.learn(10,1)
        one={'free':self.history['r1']}
        self.assertIn('unattributed',reset.migrate(self.s,one)['migration'])
        bad=copy.deepcopy(self.history);bad['r0']['response']=['00000000']
        self.assertIn('unattributed',reset.migrate(self.s,bad)['migration'])
    def test_one_click_multiple_node_credit_and_history_migration(self):
        # Actual original one-click planner selects every reachable rank; all
        # fees come from its actual plan and linked rule, not a fake list price.
        cmd=dict(action='one_click_upgrade',identity_id=8,page=0)
        before=copy.deepcopy(self.s);q=core.quote(self.role,before,cmd,1000)
        ledger=reset.append_learning(self.ledger,before,q['progress'],cmd,actual_talent_exp=q['costs']['talent_exp'],receipt='batch')
        history={'batch':dict(operation='core_one_click_upgrade',command=cmd,response=[p.hex()for p in q['packets']])}
        migrated=reset.migrate(q['progress'],history)
        self.assertEqual(migrated['migration'],'complete-original-C3C-receipts')
        self.assertEqual(sum(r['amount']for r in ledger['credits'].values()),q['costs']['talent_exp'])
    def test_actual_cost_source_mismatch_and_stale_ledger_refused(self):
        before=copy.deepcopy(self.s);cmd=dict(action='learn',identity_id=8,talent_id=16,talent_level=1)
        q=core.quote(self.role,before,cmd,1000)
        with self.assertRaisesRegex(ValueError,'actual cost'):reset.append_learning(self.ledger,before,q['progress'],cmd,actual_talent_exp=999,receipt='bad')
        self.learn(8,16);bad=copy.deepcopy(self.s);bad['identities'][0]['consume_exp']+=1
        with self.assertRaisesRegex(ValueError,'stale core'):reset.validate_ledger(self.ledger,bad)
    def test_spent_total_underflow_and_credit_source_mutation_fail(self):
        self.learn(8,16);bad=copy.deepcopy(self.ledger);next(iter(bad['credits'].values()))['receipt']='different'
        with self.assertRaisesRegex(ValueError,'source receipt key'):reset.validate_ledger(bad,self.s)
        self.s['talent_exp']['cost_exp']=0
        with self.assertRaisesRegex(ValueError,'spent total'):self.cancel(8)
    def test_zero_cost_talent_never_becomes_refundable_list_price(self):
        self.learn(10,49);self.assertEqual(self.ledger['credits'],{})
        self.assertEqual(self.cancel(10)['refund_exp'],0)
    def test_complete_history_order_does_not_depend_on_json_key_sort(self):
        self.learn(8,16,receipt='z-first');self.learn(10,1,receipt='a-second')
        history={k:self.history[k]for k in sorted(self.history)}
        m=reset.migrate(self.s,history);self.assertEqual(m['migration'],'complete-original-C3C-receipts')
        self.assertEqual(reset.quote_reset(self.s,m,dict(action='cancel',identity_id=8),1000,cooldown_policy=reset.COOLDOWN_POLICY)['refund_exp'],0)
    def test_verified_native_cd_override_is_distinct_from_local_zero(self):
        q=reset.reset_cost(self.s,5000,cooldown_seconds=3600)
        self.assertEqual(q['metadata']['cooldown_source'],'verified-native-current-row')
        self.assertEqual(q['metadata']['cooldown_seconds'],3600)
    def test_refund_cap_stall_and_unknown_auto_train_fail_atomically(self):
        self.learn(8,16);before=copy.deepcopy(self.s);ledger=copy.deepcopy(self.ledger)
        capped=copy.deepcopy(self.s);capped['talent_exp']['exp']=capped['talent_exp']['max_exp']
        with self.assertRaisesRegex(ValueError,'超出原上限'):reset.quote_reset(capped,self.ledger,dict(action='cancel',identity_id=8),1000,cooldown_policy=reset.COOLDOWN_POLICY)
        with self.assertRaisesRegex(ValueError,'摆摊'):self.cancel(8,stalled=True)
        self.s['train']=[dict(identity_id=8,talent_id=16,talent_level=1,value=1)]
        with self.assertRaisesRegex(ValueError,'training/automatic'):self.cancel(8)
        self.s=before;self.assertEqual(self.ledger,ledger)
    def test_craft_source_recomputed_but_recipes_independent_progress_preserved(self):
        import identity_crafting
        s=copy.deepcopy(self.s);a=next(r for r in s['identities']if r['identity_id']==8)
        a['talents']=[dict(talent_id=17,talent_level=2)]
        levels=reset.craft_levels(s);self.assertEqual(levels[7],2)
        craft=identity_crafting.initial_state();craft['skills']['7']['level']=2
        original=copy.deepcopy(craft);q=reset.reconcile_crafting(craft,self.s)
        self.assertEqual(q['skills']['7']['level'],1);self.assertEqual(q['proficiency'],original['proficiency'])
        self.assertEqual(q['completed'],original['completed']);self.assertEqual(q['skills']['7']['recipes'],original['skills']['7']['recipes'])
        self.assertEqual(len(q['skills']),20)
    def test_full_activity_and_permanent_grant_ledgers_not_in_reset_scope(self):
        self.learn(8,16);identity=dict(core=copy.deepcopy(self.s),activities={'entitlements':{'gift':{'count':1}},'atlas':{'recipes':{'once':100}},'assassination':{'daily_used':15}})
        before=copy.deepcopy(identity['activities']);q=self.cancel(8);identity['core']=q['progress']
        self.assertEqual(before,identity['activities']);self.assertTrue(q['metadata']['permanent_entitlements_preserved'])
        self.assertFalse(q['metadata']['refunds_items']);self.assertFalse(q['metadata']['refunds_money'])

if __name__=='__main__':unittest.main()
