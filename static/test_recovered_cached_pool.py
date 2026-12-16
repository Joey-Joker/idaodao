"""见合/引征原10104池：购买、额外掉落、下游使用和完整原子事务。"""
from collections import Counter
import copy,hashlib,json
from pathlib import Path
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_cached_random_rules import compile_pool as compile_snapshot
from gift_decoded_cached_rules import compile_pool,load_first_purchase_pool,load_pools,SOURCE
from native_items import NormalItem
import test_simple_gift_rewards as simple
from test_native_mall import request as buy_request
from test_native_select_gifts import request as select_request

ROOT=Path(__file__).resolve().parents[1]
BOX=45110104
FIXED=45110005
RARE={45110205:45002401,45110206:45002501,45110207:45002601,45110208:45002701,45110209:45002801}


def code(packets):return int.from_bytes(packets[-1][13:17],'big',signed=True)


def totals(state):
    result=Counter()
    for item in state.items:result[item.template_id,item.flags]+=getattr(item,'count',1)
    return result


class RecoveredCachedPoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simple.SimpleRewardsTests.setUpClass()
        cls.catalog=simple.SimpleRewardsTests.catalog;cls.gifts=simple.SimpleRewardsTests.gifts
        cls.rule=cls.gifts['items'][str(BOX)]
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())

    setUp=simple.SimpleRewardsTests.setUp
    attach=simple.SimpleRewardsTests.attach

    def use(self,mall,handler,tid=BOX,tick=1,batch=1):
        item=next(i for i in mall.store.state.items if i.template_id==tid)
        raw=simple.request(batch,tick,item.position)
        return handler.handle_request(0x3e80,raw),raw

    def test_selected_pool_is_byte_verified_original_and_only_one_legacy_rule_changes(self):
        folder=ROOT/'static/gifts/npc401_resources_20261112'
        report=json.loads((folder/'decoding_progress.json').read_bytes())
        raw=(folder/'NpcDropTableClient_Retail_rows.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),report['decoded_rows_sha256'])
        pools={p['m_nId']:p for p in json.loads(raw)}
        self.assertEqual(load_pools(),{10104:pools[10104]})
        self.assertEqual(self.rule['script'],'LuaActorUseRandomBox(10104) ')
        self.assertEqual(self.rule['mode'],'native_cached_random')
        self.assertEqual([g['total_weight']for g in self.rule['cached_pools'][0]['groups']],[30,35])
        self.assertEqual([c['weight']for c in self.rule['cached_pools'][0]['groups'][1]['choices']],[10,10,5,5,5])
        # The adjacent original pools have both retained native memory fields
        # and decoded fields; their independent compilations must agree.
        for old in self.audit['npc_drop_client']['matches']:
            if old['id']in(10101,10102,10103):
                self.assertEqual(compile_pool(pools[old['id']],self.catalog.items,self.audit['item_policies']),
                    compile_snapshot(old,self.catalog.items,self.audit['item_policies']))
        with patch('gift_cached_random_rules.load_decoded_pools',return_value={}):before=load_catalog()
        changed={k for k in set(before['items'])|set(self.gifts['items'])if before['items'].get(k)!=self.gifts['items'].get(k)}
        self.assertEqual(changed,{str(BOX)})
        self.assertEqual(before['items'][str(BOX)]['mode'],'offline_guaranteed_only')
        self.assertEqual(before['unsupported'],self.gifts['unsupported'])
        self.assertEqual({int(key)for key,r in self.gifts['items'].items()if r.get('mode','').startswith('offline_')},
                         {int(key)for key,r in before['items'].items()if r.get('mode','').startswith('offline_')}
                         - {BOX})
        with patch.object(Path,'read_bytes',return_value=SOURCE.read_bytes()+b' '):
            with self.assertRaisesRegex(ValueError,'evidence changed'):load_pools()

    def test_purchase_exact_price_then_all_five_bonus_wrappers_and_four_self_choices(self):
        start=0
        for index,(tid,target)in enumerate(RARE.items()):
            mall,h=self.attach(2220250,1,name=f'purchase-{tid}');wallets=dict(mall.store.state.wallets)
            packet=buy_request([(10498,1,3980,0)])
            replies=mall.handle_request(0x3a6b,packet)
            reply=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6c)
            self.assertEqual(int.from_bytes(reply[12:16],'big',signed=True),0)
            self.assertEqual(mall.store.state.wallets,dict(wallets,points=wallets['points']-3980))
            self.assertEqual(totals(mall.store.state)[BOX,1],1)
            saved=mall.store.path.read_bytes();mall.handle_request(0x3a6b,packet)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            paid=dict(mall.store.state.wallets);tickets=iter([0,0,start]);h.randbelow=lambda n:next(tickets)
            replies,raw=self.use(mall,h);self.assertEqual(code(replies),0);self.assertEqual(list(tickets),[])
            self.assertEqual(totals(mall.store.state),Counter({(2220250,1):1,(FIXED,1):4,(tid,1):1}))
            saved=mall.store.path.read_bytes();h.randbelow=lambda n:self.fail('replay must not draw')
            self.assertEqual(code(h.handle_request(0x3e80,raw)),0);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(code(self.use(mall,h,tid,tick=2)[0]),0)
            self.assertEqual(totals(mall.store.state)[target,1],1)
            for tick,choice in enumerate([0,1,0,1],3):
                self.now+=1
                item=next(i for i in mall.store.state.items if i.template_id==FIXED)
                self.assertEqual(code(h.handle_request(0x3e80,select_request(tick,slot=item.position,indices=(choice,)))),0)
            expected=Counter({(2220250,1):1,(45002601,1):2,(45002701,1):2});expected[target,1]+=1
            self.assertEqual(totals(mall.store.state),expected);self.assertEqual(mall.store.state.wallets,paid)
            loaded,h2=self.attach(2220250,1,name=f'purchase-{tid}')
            restored=copy.deepcopy(loaded.store.state);expected_state=copy.deepcopy(mall.store.state)
            restored.items.sort(key=lambda i:(i.container,i.position,i.guid))
            expected_state.items.sort(key=lambda i:(i.container,i.position,i.guid))
            self.assertEqual(restored,expected_state)
            h2.randbelow=lambda n:self.fail('cold replay must not draw')
            saved=loaded.store.path.read_bytes();self.assertEqual(code(h2.handle_request(0x3e80,raw)),0)
            self.assertEqual(loaded.store.path.read_bytes(),saved)
            start+=[10,10,5,5,5][index]

    def test_exact_binary32_chance_and_every_weight_interval_end_with_both_source_flags(self):
        chance=self.rule['cached_pools'][0]['groups'][1]['probability']
        self.assertEqual(chance,dict(numerator=9395241,denominator=268435456))
        start=0
        for choice in self.rule['cached_pools'][0]['groups'][1]['choices']:
            tid=choice['grants'][0]['template_id']
            for ticket in(start,start+choice['weight']-1):
                for flags in(0,1):
                    mall,h=self.attach(BOX,1,name=f'{tid}-{ticket}-{flags}',flags=flags);wallets=dict(mall.store.state.wallets)
                    values=iter([0,chance['numerator']-1,ticket]);bounds=[]
                    def choose(stop):bounds.append(stop);return next(values)
                    h.randbelow=choose;self.assertEqual(code(self.use(mall,h)[0]),0)
                    self.assertEqual(bounds,[30,chance['denominator'],35]);self.assertEqual(list(values),[])
                    self.assertEqual(totals(mall.store.state),Counter({(FIXED,1):4,(tid,1):1}))
                    self.assertEqual(mall.store.state.wallets,wallets)
                    loaded,_=self.attach(BOX,1,name=f'{tid}-{ticket}-{flags}',flags=flags)
                    self.assertEqual(loaded.store.state,mall.store.state)
            start+=choice['weight']
        for ticket in(chance['numerator'],chance['denominator']-1):
            mall,h=self.attach(BOX,1,name=f'miss-{ticket}');values=iter([29,ticket])
            h.randbelow=lambda n:next(values)
            self.assertEqual(code(self.use(mall,h)[0]),0);self.assertEqual(list(values),[])
            self.assertEqual(totals(mall.store.state),Counter({(FIXED,1):4}))

    def test_single_use_and_original_200ms_cooldown(self):
        mall,h=self.attach(BOX,2);h.randbelow=lambda n:0;mall.persist()
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        self.assertLess(code(self.use(mall,h,batch=2)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(code(self.use(mall,h)[0]),0)
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        self.assertLess(code(self.use(mall,h,tick=2)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.now+=.201;self.assertEqual(code(self.use(mall,h,tick=2)[0]),0)
        self.assertEqual(totals(mall.store.state),Counter({(FIXED,1):8,(45110205,1):2}))

    def test_full_bag_hit_rolls_back_both_rewards_but_miss_uses_freed_slot(self):
        mall,h=self.attach(BOX,1)
        mall.items.bag.items.update({(2,p):NormalItem(2002018,100+p,9999,p)for p in range(32)if p!=7})
        mall.persist();before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes();h.randbelow=lambda n:0
        self.assertLess(code(self.use(mall,h)[0]),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        h.randbelow=lambda n:n-1
        self.assertEqual(code(self.use(mall,h)[0]),0)
        self.assertEqual(totals(mall.store.state),Counter({(2002018,0):31*9999,(FIXED,1):4}))
        self.assertEqual(mall.store.state.wallets,before.wallets)

    def test_disk_failure_keeps_source_all_rewards_and_receipts(self):
        mall,h=self.attach(BOX,1);mall.persist();before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        h.randbelow=lambda n:0
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed, _ = self.use(mall,h)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_complete_104_slot_role_copy_preserves_other_progress(self):
        (self.root/'full.mall.json').write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        mall,h=self.attach(BOX,1,name='full');proposed=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in proposed.items};slot=next(p for p in range(104)if(2,p)not in occupied)
        proposed.items.append(NormalItem(BOX,proposed.next_guid,1,slot,flags=1));proposed.next_guid+=1
        mall.store._commit(proposed);mall._restore();before=copy.deepcopy(mall.store.state);h.randbelow=lambda n:0
        self.assertEqual(code(self.use(mall,h)[0]),0);after=copy.deepcopy(mall.store.state)
        expected=totals(before);expected[BOX,1]-=1;expected[FIXED,1]+=4;expected[45110205,1]+=1
        self.assertEqual(totals(after),+expected);self.assertEqual(after.wallets,before.wallets)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertTrue(all(after.receipts[k]==v for k,v in before.receipts.items()))
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,BOX:100.2})
        after.items=before.items;after.next_guid=before.next_guid;after.receipts=before.receipts;after.gift_ready_at=before.gift_ready_at
        self.assertEqual(after,before)

    def test_unknown_controls_stay_disabled_and_failed_complete_upgrade_preserves_approved_rule(self):
        pool=load_pools()[10104];policies=self.audit['item_policies']
        for field in('m_iActivityArray','is_limitplay','m_training_nodrop','m_bNeedCheckPickCondion'):
            changed=copy.deepcopy(pool);changed[field]=[1]if field=='m_iActivityArray'else 1
            with self.assertRaisesRegex(ValueError,'drop_group'):compile_pool(changed,self.catalog.items,policies)
        changed=copy.deepcopy(pool);changed['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][1]['m_vecNpcDropItems'][0]['m_nIndepDropCtrlId']=273
        with self.assertRaisesRegex(ValueError,'item_control'):compile_pool(changed,self.catalog.items,policies)
        with patch('gift_cached_random_rules.load_decoded_pools',return_value={10104:changed}):fallback=load_catalog()
        self.assertEqual(fallback['items'][str(BOX)]['mode'],'offline_guaranteed_only')
        for tid in(1001558,2220165):self.assertEqual(self.gifts['items'][str(tid)]['mode'],'offline_equal_choice')
        with self.assertRaisesRegex(ValueError,'drop_group'):
            compile_pool(load_first_purchase_pool(),self.catalog.items,policies,item_template=BOX)


if __name__=='__main__':unittest.main()
