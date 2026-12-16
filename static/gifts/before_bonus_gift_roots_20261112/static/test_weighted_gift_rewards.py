"""原普通掉落权重区间、固定奖励、批量、空额外奖励和原子存档。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,reward_grants
from gift_weighted_rules import compile_weighted
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
FIXED={2490962:{},2220215:{1801570:3},2220401:{1801578:1,2220213:10,450041001:15},
       2220402:{10701030:20,1801578:1,1801596:1},2220406:{150241:10,1801578:1,3000383:1},
       2220416:{2220213:5,1801578:1,3000383:1,450041001:30},
       2220446:{1001808:1,1801401:6,1801402:2},2220449:{150021:6,10701030:40},
       2491891:{151202:1,151301:36,151302:6},2220447:{}}
MONEY={2220215:{'bound_silver':1000000},2220401:{'bound_silver':1500000},
       2220402:{'bound_silver':2000000},2220406:{'bound_silver':2000000},
       2220416:{'bound_silver':2000000},2220449:{'bound_silver':10500000,'shenbing_soul':70},2220447:{'qingmei_tokens':60}}


def request(batch=1,tick=1):
    body=struct.pack('>BBHBIHHHi',3,2,7,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body


def totals(state):
    result=Counter()
    for i in state.items:result[i.template_id]+=getattr(i,'count',1)
    return result


class WeightedGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.gifts=load_catalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.controls={r['id']:r for r in cls.audit['controls']};cls.drops={r['id']:r for r in cls.audit['drops']}
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.events=[]
    def attach(self,tid,count=1,name='role'):
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),bag=NS(items={(2,7):NormalItem(tid,5,count,7)},
            effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        return mall,Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',
            lambda kind,**kw:self.events.append((kind,kw)),catalog=self.gifts,clock=lambda:100.)
    def test_catalog_recovers_only_complete_ordinary_pools(self):
        rules={int(k):r for k,r in self.gifts['items'].items()if r.get('mode')=='native_weighted_normal'}
        self.assertEqual(set(rules),set(FIXED))
        for tid,row in rules.items():
            self.assertEqual(row['script'],self.rows[str(tid)]['other_effect'])
            self.assertIn('original server function is not recovered',row['policy'])
            targets=[]
            for draw in row['weighted_draws']:
                control=self.controls[draw['control_id']]
                self.assertEqual(control['type'],1)
                original=[self.drops[i]for i in control['drop_ids']]
                self.assertEqual([c['drop_id']for c in draw['choices']],control['drop_ids'])
                self.assertEqual(draw['total_weight'],sum(d['prob']for d in original))
                for choice,drop in zip(draw['choices'],original):
                    self.assertEqual((choice['weight'],choice['reward_id']),(drop['prob'],drop['reward_id']))
                    reward=self.audit['rewards'][str(drop['reward_id'])]
                    self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in choice['grants']],
                        list(zip(reward['item_ids'],reward['item_counts'],map(bool,reward['item_bind']))))
                    targets.extend(reward['item_ids'])
            self.assertEqual({g['template_id']for g in reward_grants(row)},set(FIXED[tid])|set(targets))
    def test_every_original_weight_interval_both_ends_deliver_exactly_then_reload_retry(self):
        for tid in FIXED:
            draw=self.gifts['items'][str(tid)]['weighted_draws'][0];control=self.controls[draw['control_id']]
            start=0
            for drop_id in control['drop_ids']:
                drop=self.drops[drop_id];reward=self.audit['rewards'][str(drop['reward_id'])]
                for ticket in sorted({start,start+drop['prob']-1}):
                    with self.subTest(item=tid,drop=drop_id,ticket=ticket):
                        name=f'{tid}-{drop_id}-{ticket}';mall,h=self.attach(tid,name=name)
                        before=dict(mall.store.state.wallets);calls=[]
                        def choose(total):calls.append(total);return ticket
                        h.randbelow=choose;result=h.handle_request(0x3e80,request())
                        self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                        self.assertEqual(calls,[draw['total_weight']])
                        expected=Counter(FIXED[tid]);expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
                        self.assertEqual(totals(mall.store.state),expected)
                        for key,amount in MONEY.get(tid,{}).items():self.assertEqual(mall.store.state.wallets[key],before.get(key,0)+amount)
                        for grant_id,flag in zip(reward['item_ids'],reward['item_bind']):
                            expected_flag=int(bool(flag)or self.audit['item_policies'][str(grant_id)]['binding']==2)
                            self.assertEqual(next(i.flags for i in mall.store.state.items if i.template_id==grant_id),expected_flag)
                        event=next(e for k,e in reversed(self.events)if k=='gift_opened')
                        self.assertEqual(event['weighted_draws'],[dict(control_id=control['id'],drop_id=drop_id,reward_id=reward['id'])])
                        loaded,h2=self.attach(tid,name=name);saved=loaded.store.path.read_bytes()
                        self.assertEqual(loaded.store.state.items,mall.store.state.items)
                        h2.randbelow=lambda n:self.fail('committed retry must not draw again')
                        self.assertEqual(struct.unpack_from('>i',h2.handle_request(0x3e80,request())[-1],13)[0],0)
                        self.assertEqual(loaded.store.path.read_bytes(),saved)
                start+=drop['prob']
    def test_batch_three_preserves_all_fixed_rewards_wallets_and_independent_draws(self):
        for tid in (2220416,2220446,2220449):
            with self.subTest(item=tid):
                mall,h=self.attach(tid,3,name=str(tid));before=dict(mall.store.state.wallets)
                draw=self.gifts['items'][str(tid)]['weighted_draws'][0]
                indices=[0,1,len(draw['choices'])-1];tickets=[];expected=Counter({k:v*3 for k,v in FIXED[tid].items()})
                for index in indices:
                    tickets.append(sum(c['weight']for c in draw['choices'][:index]))
                    reward=self.audit['rewards'][str(draw['choices'][index]['reward_id'])]
                    expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
                source=iter(tickets);h.randbelow=lambda n:next(source)
                result=h.handle_request(0x3e80,request(3));self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                self.assertEqual(totals(mall.store.state),expected)
                for key,count in MONEY.get(tid,{}).items():self.assertEqual(mall.store.state.wallets[key],before.get(key,0)+3*count)
                event=next(e for k,e in reversed(self.events)if k=='gift_opened')
                self.assertEqual(len(event['weighted_draws']),3);self.assertEqual(event['consumed'],3)
    def test_original_empty_extra_reward_keeps_guaranteed_rewards_at_batch_limit(self):
        mall,h=self.attach(2220449,99);h.randbelow=lambda n:n-1
        self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request(99))[-1],13)[0],0)
        self.assertEqual(totals(mall.store.state),Counter({k:v*99 for k,v in FIXED[2220449].items()}))
        self.assertEqual(mall.store.state.wallets['bound_silver'],10500000*99)
        self.assertEqual(len(next(e for k,e in self.events if k=='gift_opened')['weighted_draws']),99)
    def test_full_bag_disk_failure_and_overuse_keep_box_and_wallet(self):
        mall,h=self.attach(2220402,2);h.randbelow=lambda n:0
        for pos in range(32):
            if pos!=7:mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
        mall.persist();saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        mall,h=self.attach(2220449,2,name='disk');h.randbelow=lambda n:0;mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(3))[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):h.handle_request(0x3e80,request())
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.items.bag.items[(2,7)].count,2)
    def test_complete_batch_currency_capacity_rejects_without_partial_rewards(self):
        mall,h=self.attach(2220449,3);h.randbelow=lambda n:n-1
        proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=500000000000-10500000*3+1
        mall.store._commit(proposed);before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(3))[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
        self.assertFalse(any(k=='gift_opened'for k,e in self.events))
    def test_compiler_rejects_hidden_effects_pity_nonreplacement_expiry_and_other_rewards(self):
        row=self.rows['2220449']
        for change in(dict(other_effect=row['other_effect']+';evil()'),dict(condition='return HasVIP()'),dict(cost_item=1)):
            with self.subTest(change=change),self.assertRaises(ValueError):compile_weighted(dict(row,**change),self.catalog.items,self.audit)
        for field,value in(('type',1),('guarantee_num',10),('step_right',20),('limit_type',1),('expired',1),('generic_not_put_back',1)):
            audit=copy.deepcopy(self.audit)
            first=self.controls[1066]['drop_ids'][0]
            next(d for d in audit['drops']if d['id']==first)[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);audit['item_policies']['2220449']['expire_duration']=60
        with self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);rid=self.drops[self.controls[1066]['drop_ids'][0]]['reward_id'];audit['rewards'][str(rid)]['money_types']=[19]
        with self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)


if __name__=='__main__':unittest.main()
