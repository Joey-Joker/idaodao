import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_catalog import IdentityCatalog,identity_id
from identity_core import initial_core,validate_core,quote,IdentityRuleError
import identity_protocol

class IdentityCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=IdentityCatalog()
    def setUp(self):
        self.role={'level':130,'gender':'SEX_MALE'}
        self.core=initial_core(130,'SEX_MALE',100,self.catalog)
    def choose(self,iid=9):
        return quote(self.role,self.core,{'action':'change','identity_id':iid,'identity_index':1},100,self.catalog)['progress']

    def test_original_enum_is_not_level_table_row_id(self):
        self.assertEqual(identity_id('IDENTITY_TYPE_SHA_SHOU'),10)
        self.assertEqual(self.catalog.levels[(10,0)]['iID'],'31')
        self.assertEqual(self.catalog.max_slots,9)
        self.assertEqual(len(self.catalog.talents),1081)
        self.assertEqual(self.catalog.config['ICT_IDENTITY_CONDITION_ACTOR_LEVEL'],31)
    def test_initial_empty_only_native_first_slot_and_zero_exp(self):
        self.assertEqual(self.core['identities'],[])
        self.assertEqual(self.core['talent_exp']['exp'],0)
        self.assertEqual(identity_protocol.decode_snapshot(identity_protocol.initial(**self.core)),self.core)
        for idx in (0,2,9,10):
            with self.assertRaises(ValueError):quote(self.role,self.core,{'action':'change','identity_id':9,'identity_index':idx},100,self.catalog)
        after=self.choose();self.assertEqual(after['identities'][0]['level'],0)
        self.assertEqual(after['identities'][0]['talents'],[])
        self.assertEqual(self.core['identities'],[])
    def test_original_sex_validity_and_actor_level(self):
        for iid in (1,3,6):
            with self.assertRaises(ValueError):self.choose(iid)
        female={'level':130,'gender':'SEX_FEMALE'}
        self.assertEqual(quote(female,self.core,{'action':'change','identity_id':1,'identity_index':1},100,self.catalog)['progress']['identities'][0]['identity_id'],1)
        with self.assertRaises(ValueError):quote(dict(self.role,level=30),self.core,{'action':'change','identity_id':9,'identity_index':1},100,self.catalog)
    def test_next_slot_requires_original_medium_stage_not_free_unlock(self):
        core=self.choose();before=copy.deepcopy(core)
        with self.assertRaises(IdentityRuleError):quote(self.role,core,{'action':'unlock','identity_index':2},100,self.catalog)
        self.assertEqual(core,before)
        core['identities'][0]['talents']=[{'talent_id':15,'talent_level':1}]
        core['identities'][0]['level']=1
        q=quote(self.role,core,{'action':'unlock','identity_index':2},100,self.catalog)
        self.assertEqual(q['progress']['identities'][1]['identity_state'],1)
        self.assertEqual(q['costs']['money'],0)
        self.assertEqual(core['identities'][-1]['identity_index'],1)
    def test_genuine_talent_resource_costs_and_no_free_progress(self):
        core=self.choose(8);before=copy.deepcopy(core)
        cmd={'action':'learn','identity_id':8,'talent_id':1,'talent_level':1}
        with self.assertRaises(IdentityRuleError):quote(self.role,core,cmd,100,self.catalog)
        self.assertEqual(core,before)
        core['talent_exp']['exp']=100000
        q=quote(self.role,core,cmd,100,self.catalog)
        self.assertEqual(q['costs']['talent_exp'],18400)
        self.assertEqual(q['progress']['talent_exp']['exp'],81600)
        self.assertEqual(q['progress']['identities'][0]['consume_exp'],18400)
        self.assertEqual(q['packets'][0][4:8],bytes.fromhex('00000c50'))
        self.assertEqual(q['packets'][1][4:8],bytes.fromhex('00000c3c'))
        self.assertEqual(core['talent_exp']['exp'],100000)
        with self.assertRaises(IdentityRuleError):quote(self.role,q['progress'],cmd,100,self.catalog)
    def test_index_resource_multipliers_and_unknown_effects_preserved(self):
        row=self.catalog.talent(8,1,1)
        self.assertEqual(self.catalog.talent_cost(row,2)['talent_exp'],36800)
        moneyrow=self.catalog.talent(8,102,1)
        self.assertEqual(self.catalog.talent_cost(moneyrow,2)['money'],600000)
        self.assertEqual(self.catalog.talent_cost(moneyrow,3)['money'],750000)
        effects=self.catalog.effects(self.catalog.talent(8,3,1))
        self.assertTrue(any(e['type']=='ITE_LEARN_SKILL' and e['param1']==900009 for e in effects))
        self.assertTrue(any(e['type']=='ITAE_MORE_ESCORT_REWARD' for e in self.catalog.effects(row)))
    def test_corrupt_cross_slot_duplicates_and_unknown_talents_rejected(self):
        core=self.choose();core['identities'].append(copy.deepcopy(core['identities'][0]))
        with self.assertRaises(IdentityRuleError):validate_core(core,self.catalog)
        core=self.choose();core['identities'][0]['talents']=[{'talent_id':255,'talent_level':255}]
        with self.assertRaises(IdentityRuleError):validate_core(core,self.catalog)
    def test_unaudited_refund_and_bulk_order_do_not_fake_success(self):
        core=self.choose();before=copy.deepcopy(core)
        for cmd in ({'action':'cancel','identity_id':9},{'action':'one_click_upgrade','identity_id':9,'page':0}):
            with self.assertRaises(IdentityRuleError):quote(self.role,core,cmd,100,self.catalog)
        self.assertEqual(core,before)

    def test_c63_original_enum_aggregation_max_and_highest_level(self):
        record={'identity_index':1,'identity_id':8,'identity_state':2,'level':0,'consume_exp':0,
                'talents':[{'talent_id':1,'talent_level':1}]}
        attrs=self.catalog.attributes([record])
        self.assertEqual(attrs[48],2) # Original ITAE_MORE_ESCORT_REWARD48.
        self.assertEqual(len(attrs),97)
        self.assertEqual(sum(attrs),2)
        # Native integer C63 cannot silently consume fractional original limits.
        matching=[(k,r) for k,r in self.catalog.talents.items() if r.get('enAttrEffect1')=='ITAE_XIA_SHANG_EXTEA_REWARD_RATIO']
        self.assertTrue(matching)
        (iid,tid,lv),_=matching[0]
        record.update(identity_id=iid,talents=[{'talent_id':tid,'talent_level':lv}])
        with self.assertRaises(ValueError):self.catalog.attributes([record])

    def test_linked_duplicate_learning_original_no_cost(self):
        from identity_core import _already_linked
        row=self.catalog.talent(8,40,1)
        self.assertEqual(row['enLinkIdentity1Type'],'IDENTITY_TYPE_LIE_HU')
        record={'identity_index':1,'identity_id':7,'identity_state':2,'level':2,'consume_exp':0,
                'talents':[{'talent_id':33,'talent_level':1}]}
        self.assertTrue(_already_linked({'identities':[record]},row,1))
        self.assertFalse(_already_linked({'identities':[record]},row,2))
        record['identity_state']=1
        self.assertFalse(_already_linked({'identities':[record]},row,1))

    def test_original_reset_preview_counts_money_items_and_cd(self):
        first=self.catalog.reset_cost(0);second=self.catalog.reset_cost(1);third=self.catalog.reset_cost(2)
        self.assertEqual((first['money_type'],first['money']),('MONEY_BANGYIN',100000))
        self.assertEqual(second['money'],500000)
        self.assertEqual(third['items'],[{'template_id':9554010,'count':1}])
        self.assertEqual(self.catalog.reset_cost(999)['items'],third['items'])
        self.assertEqual(first['cooldown_seconds'],0)
        with self.assertRaises(ValueError):self.catalog.reset_cost(-1)

    def test_native_one_click_ui_preview_excludes_auto_and_invalid(self):
        core=self.choose(8);record=core['identities'][0]
        preview=self.catalog.one_click_preview(record,0)
        self.assertTrue(preview['candidates'])
        for node in preview['candidates']:
            row=self.catalog.talent(**{'identity':node['identity_id'],'talent':node['talent_id'],'level':node['talent_level']})
            self.assertNotEqual(row.get('m_bAutoLearn'),'TRUE')
            self.assertEqual(row['m_bIsValid'],'1')
            self.assertEqual(row['enIdentityLevel'],'ILT_LOW')
        self.assertGreater(preview['display_talent_exp_cost'],0)

    def test_atomic_offline_one_click_original_biaoshi_candidates_and_cost(self):
        from identity_core import quote_one_click
        core=self.choose(8);core['talent_exp']['exp']=1000000;before=copy.deepcopy(core)
        q=quote_one_click(self.role,core,{'action':'one_click_upgrade','identity_id':8,'page':0},100,self.catalog)
        self.assertEqual(q['policy'],'offline-original-identity-one-click-v1')
        self.assertEqual(len(q['learned']),19)
        self.assertEqual(q['costs']['talent_exp'],288800)
        self.assertEqual(q['progress']['talent_exp']['exp'],711200)
        self.assertEqual(q['progress']['identities'][0]['consume_exp'],288800)
        self.assertEqual([int.from_bytes(p[4:8]) for p in q['packets']],[0xc52,0xc3c,0xc63])
        self.assertTrue(all('origin' in effect for effect in q['effects']))
        self.assertEqual(core,before)

    def test_one_click_insufficient_exp_and_original_gates_rollback(self):
        from identity_core import quote_one_click
        core=self.choose(8);core['talent_exp']['exp']=288799;before=copy.deepcopy(core)
        with self.assertRaises(IdentityRuleError):quote_one_click(self.role,core,{'action':'one_click_upgrade','identity_id':8,'page':0},100,self.catalog)
        self.assertEqual(core,before)
        core=self.choose(9);core['talent_exp']['exp']=1000000;before=copy.deepcopy(core)
        q=quote_one_click(self.role,core,{'action':'one_click_upgrade','identity_id':9,'page':0},100,self.catalog)
        self.assertTrue(q['learned'])
        self.assertTrue(any(node['reason'].endswith('ITUC_ACHV_REQUEST') for node in q['skipped']))
        self.assertFalse(any(node['talent_id']==102 for node in q['learned']))
        self.assertEqual(core,before)

    def test_original_predecessors_are_or_alternatives(self):
        from identity_core import _check_talent
        record={'identity_index':1,'identity_id':8,'identity_state':2,'level':1,'consume_exp':0,
                'talents':[{'talent_id':7,'talent_level':1},{'talent_id':12,'talent_level':1}]}
        row=self.catalog.talent(8,14,1)
        self.assertEqual((row['iPreTalentID1'],row['iPreTalentID2']),('12','13'))
        _check_talent({'identities':[record]},record,row,130,self.catalog)

if __name__=='__main__':unittest.main()
