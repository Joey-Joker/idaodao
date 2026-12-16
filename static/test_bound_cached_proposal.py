"""Verify the archived all-bound proposal and the current catalog separately."""
from dataclasses import asdict
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import copy,hashlib,json,struct,sys,unittest
from itertools import product
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_inventory_store
import test_cached_random_gifts as base
from gift_cached_random_rules import compile_cached
from native_items import NormalItem

ROOT=Path(__file__).resolve().parents[1]
PROPOSAL=ROOT/'static/gifts/bound_cached_proposal_20261112.json'


def error(packets):return struct.unpack_from('>i',packets[-1],13)[0]


class BoundCachedProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.CachedRandomTests.setUpClass();cls.proposal=json.loads(PROPOSAL.read_bytes());cls.rules=cls.proposal['rules']
    def setUp(self):
        self.case=base.CachedRandomTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def attach(self,tid,name='role',flags=0):
        mall,h=self.case.attach(tid,name,flags)
        h.catalog=dict(self.case.catalog,items={**self.case.catalog['items'],**self.rules})
        return mall,h
    def test_proposal_stays_out_of_running_catalog(self):
        self.assertEqual(self.proposal['status'],'prepared_not_enabled');self.assertFalse(self.proposal['production_changed'])
        for tid in self.rules:
            with self.assertRaisesRegex(ValueError,'conditional_cached_binding'):
                compile_cached(self.case.rows[tid],self.case.mall_catalog.items,self.case.audit)
        for tid in ('1001548', '2490151', '2490610', '2490611'):
            grants = self.case.catalog['items'][tid]['cached_pools'][0]['groups'][0]['choices']
            self.assertTrue(any(not choice['grants'][0]['bound'] for choice in grants))
    def test_all_original_28_reward_counts_weights_chances_and_rounds_are_preserved(self):
        pools={p['id']:p for p in self.case.audit['npc_drop_client']['matches']};count=0
        for rule in self.rules.values():
            for pool in rule['cached_pools']:
                original=pools[pool['pool_id']]
                for group in pool['groups']:
                    raw_group=original['parcels'][group['parcel_index']]['item_groups'][group['group_index']]
                    b=bytes.fromhex(raw_group['raw_hex']);n,d=struct.unpack_from('<f',b,0x24)[0].as_integer_ratio()
                    self.assertEqual(group['probability'],dict(numerator=n,denominator=d));self.assertEqual(group['rounds'],struct.unpack_from('<i',b,0x28)[0])
                    for choice in group['choices']:
                        b=bytes.fromhex(raw_group['items'][choice['index']]['raw_hex'])
                        self.assertEqual(choice['weight'],struct.unpack_from('<i',b,0x3c)[0])
                        grant=choice['grants'][0];self.assertEqual((grant['template_id'],grant['count']),struct.unpack_from('<i',b,0x28)[0:1]+struct.unpack_from('<i',b,0x30)[0:1])
                        self.assertTrue(grant['bound']);count+=1
        self.assertEqual(count,28)
    def test_all_28_choice_weight_boundaries_commit_bound_rewards_reload_and_retry_from_both_source_flags(self):
        for tid,rule in self.rules.items():
            self.assertEqual(len(rule['cached_pools']),1);groups=rule['cached_pools'][0]['groups']
            for selected,group in enumerate(groups):
                start=0
                for choice in group['choices']:
                    for flag in(0,1):
                        for ticket in sorted({start,start+choice['weight']-1}):
                            with self.subTest(item=tid,group=selected,index=choice['index'],flags=flag,ticket=ticket):
                                name=f'{tid}-{selected}-{choice["index"]}-{flag}-{ticket}';mall,h=self.attach(int(tid),name,flag)
                                values=[];expected=Counter()
                                for idx,current in enumerate(groups):
                                    if current['probability']['numerator']<current['probability']['denominator']:values.append(0)
                                    chosen=choice if idx==selected else current['choices'][0]
                                    for _ in range(current['rounds']):
                                        values.append(ticket if idx==selected else 0)
                                        expected.update({g['template_id']:g['count']for g in chosen['grants']})
                                tickets=iter(values);h.randbelow=lambda stop:next(tickets)
                                self.assertEqual(error(h.handle_request(0x3e80,base.request())),0);self.assertEqual(list(tickets),[])
                                self.assertEqual(base.totals(mall.store.state),expected);self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
                                cold,h2=self.attach(int(tid),name,flag);a,b=asdict(cold.store.state),asdict(mall.store.state)
                                for value in(a,b):value['items'].sort(key=lambda item:item['guid'])
                                self.assertEqual(a,b)
                                saved=cold.store.path.read_bytes();h2.randbelow=lambda n:self.fail('committed retry must not draw')
                                self.assertEqual(error(h2.handle_request(0x3e80,base.request())),0);self.assertEqual(cold.store.path.read_bytes(),saved)
                    start+=choice['weight']
    def test_optional_group_probability_exact_hit_miss_boundaries_keep_guaranteed_groups(self):
        for tid,rule in self.rules.items():
            groups=rule['cached_pools'][0]['groups']
            for selected,group in enumerate(groups):
                n,d=group['probability'].values()
                if n==d:continue
                for gate in(n-1,n):
                    mall,h=self.attach(int(tid),f'gate-{tid}-{selected}-{gate}');values=[];expected=Counter()
                    for idx,current in enumerate(groups):
                        chance=current['probability'];hit=idx!=selected or gate<n
                        if chance['numerator']<chance['denominator']:values.append(gate if idx==selected else 0)
                        if hit:
                            for _ in range(current['rounds']):
                                values.append(0);expected.update({g['template_id']:g['count']for g in current['choices'][0]['grants']})
                    tickets=iter(values);h.randbelow=lambda stop:next(tickets)
                    self.assertEqual(error(h.handle_request(0x3e80,base.request())),0);self.assertEqual(list(tickets),[])
                    self.assertEqual(base.totals(mall.store.state),expected)
    def test_every_optional_group_hit_miss_combination_keeps_independent_guaranteed_rewards(self):
        for tid,rule in self.rules.items():
            groups=rule['cached_pools'][0]['groups'];optional=[idx for idx,g in enumerate(groups)if g['probability']['numerator']<g['probability']['denominator']]
            for mask in product((False,True),repeat=len(optional)):
                hits=dict(zip(optional,mask));values=[];expected=Counter()
                for idx,group in enumerate(groups):
                    chance=group['probability'];hit=hits.get(idx,True)
                    if idx in hits:values.append(chance['numerator']-1 if hit else chance['numerator'])
                    if hit:
                        for _ in range(group['rounds']):
                            values.append(0);expected.update({g['template_id']:g['count']for g in group['choices'][0]['grants']})
                mall,h=self.attach(int(tid),f'combined-{tid}-{mask}');tickets=iter(values);h.randbelow=lambda n:next(tickets)
                self.assertEqual(error(h.handle_request(0x3e80,base.request())),0);self.assertEqual(list(tickets),[])
                self.assertEqual(base.totals(mall.store.state),expected)
    def test_full_bag_and_failed_save_preserve_source_without_activating_running_rules(self):
        for tid in self.rules:
            mall,h=self.attach(int(tid),f'full-{tid}');state=copy.deepcopy(mall.store.state)
            state.items=[NormalItem(int(tid),5,2,7)]+[NormalItem(2002018,100+s,9999,s)for s in range(32)if s!=7]
            mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes();h.randbelow=lambda n:0
            self.assertLess(error(h.handle_request(0x3e80,base.request())),0)
            self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
            mall,h=self.attach(int(tid),f'disk-{tid}');mall.persist();saved=mall.store.path.read_bytes();h.randbelow=lambda n:0
            with patch('native_purchase_store.os.replace',side_effect=OSError('test disk failure')):
                io_failed = h.handle_request(0x3e80,base.request())
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
            self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_each_box_on_actual_104_slot_role_copy_preserves_other_progress_and_original_file(self):
        writes=self.enterContext(patch('native_purchase_store.legacy.atomic_replace',wraps=native_inventory_store.atomic_replace))
        original=ROOT/'role_inventory_281475032260659.mall.json';raw=original.read_bytes()
        for tid in self.rules:
            name=f'full-role-{tid}';(self.case.root/(name+'.mall.json')).write_bytes(raw)
            mall,h=self.attach(int(tid),name);state=copy.deepcopy(mall.store.state)
            used={i.position for i in state.items};slot=next(s for s in range(104)if s not in used)
            state.items.append(NormalItem(int(tid),state.next_guid,1,slot,flags=1));state.next_guid+=1
            mall.store._commit(state);mall._restore();before=copy.deepcopy(state);h.randbelow=lambda n:0
            self.assertEqual(error(h.handle_request(0x3e80,base.request(slot=slot))),0)
            cold,_=self.attach(int(tid),name);after=cold.store.state
            self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,int(tid):100.+self.rules[tid]['cooldown_ms']/1000})
            for key,value in asdict(before).items():
                if key not in('items','next_guid','receipts','gift_ready_at'):self.assertEqual(asdict(after)[key],value,key)
            grants=[g for pool in self.rules[tid]['cached_pools']for group in pool['groups']for g in group['choices'][0]['grants']]
            rewards={g['template_id']for g in grants};expected=Counter()
            for i in before.items:expected[(i.template_id,i.flags)]+=getattr(i,'count',1)
            expected[(int(tid),1)]-=1
            for g in grants:expected[(g['template_id'],1)]+=g['count']
            expected=+expected;actual=Counter()
            for i in after.items:actual[(i.template_id,i.flags)]+=getattr(i,'count',1)
            self.assertEqual(actual,expected)
            old={i.guid:asdict(i)for i in before.items if i.template_id not in rewards and i.template_id!=int(tid)}
            self.assertEqual({i.guid:asdict(i)for i in after.items if i.guid in old},old)
            self.assertEqual((after.bag_slots,len(after.installed_bags)),(104,4))
        self.assertTrue(writes.call_args_list)
        self.assertTrue(all(Path(c.args[1]).resolve().is_relative_to(self.case.root.resolve())for c in writes.call_args_list))


if __name__=='__main__':unittest.main()
