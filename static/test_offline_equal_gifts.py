"""Audited offline pools: every branch, and fail-closed resource mutations."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent/'gifts'))
from build_offline_equal_catalog import build_rules,SOURCE,BINDINGS
from gift_catalog import load_catalog
from native_items import NormalItem
from static import test_native_gifts as fixtures

ROOT=Path(__file__).resolve().parents[1]

class OfflineEqualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()
        cls.events=[json.loads(x).get('payload',{}) for x in SOURCE.read_text(encoding='utf-8').splitlines()]
        bindings=[json.loads(x).get('payload',{}) for x in BINDINGS.read_text(encoding='utf-8').splitlines()]
        cls.bindings={r['id']:r['binding'] for e in bindings if e.get('kind')=='gift_item_binding_rows' for r in e['rows']}
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_text(encoding='utf-8'))['items']
        cls.items=fixtures.GiftTests.catalog.items

    def test_rebuild_exact_allowlist_and_unknown_scripts_stay_unsupported(self):
        rules,rejected=build_rules(self.rows,self.items,self.bindings,self.events)
        self.assertEqual(set(rules),{'2220165','1001558','2220407','2220409','2490944','2490967','2491030'})
        loaded=load_catalog()
        for key,rule in rules.items():
            if key in {'2220407','2220409','2490967'}:
                self.assertEqual(loaded['items'][key]['mode'],'native_nonrepeat_fashion')
            elif key in {'2491030','2490944'}:
                self.assertEqual(loaded['items'][key]['mode'],'native_nonrepeat_reward')
            else:self.assertEqual(loaded['items'][key],rule)
        for key in ('1801419','45110104','2490960'):
            self.assertNotIn(key,rules) # None may silently become an equal draw.
        self.assertNotIn('1801419',loaded['unsupported'])
        self.assertEqual(loaded['items']['1801419']['mode'],'offline_progressive_pity')
        self.assertEqual(loaded['items']['45110104']['mode'],'native_cached_random')
        self.assertEqual(loaded['items']['45110104']['cached_pools'][0]['pool_id'],10104)
        self.assertEqual(loaded['items']['2490960']['mode'],'native_select')
        self.assertEqual([c['reward_id'] for c in loaded['items']['2490960']['choices']],[1902157,1902158])
        self.assertIn('1801460',rejected)
        self.assertIn('1801153',rejected)
        self.assertIn('3000447',rejected)

    def test_all_remaining_compatibility_outcomes_deliver_once_and_persist(self):
        base=fixtures.GiftTests();base.setUp()
        try:
            rules=[r for r in load_catalog()['items'].values() if r.get('mode')=='offline_equal_choice']
            self.assertEqual({r['id']for r in rules},{1001558,2220165,2491102})
            count=0
            for rule in rules:
                for index,choice in enumerate(rule['random_choices']):
                    with self.subTest(box=rule['id'],index=index):
                        base.now[0]+=rule['cooldown_ms']/1000
                        base.mall.items.bag.items={(2,7):NormalItem(rule['id'],5,1,7,flags=1)};base.mall.persist()
                        handler=base.handler_for(base.mall,dict(fixtures.ROLE,level=max(1,rule['min_level'])))
                        handler.randbelow=lambda n,selected=index:selected
                        count+=1;packet=fixtures.request(tick=100+count)
                        self.assertEqual(fixtures.error(handler.handle_request(0x3e80,packet)),0)
                        result=base.mall.store.state.items
                        self.assertEqual(len(result),1)
                        self.assertEqual((result[0].template_id,getattr(result[0],'count',1)),(choice[0]['template_id'],choice[0]['count']))
                        state=copy.deepcopy(base.mall.store.state)
                        handler.randbelow=lambda n:self.fail('retry redrew reward')
                        self.assertEqual(fixtures.error(handler.handle_request(0x3e80,packet)),0)
                        self.assertEqual(state,base.mall.store.state)
                        self.assertEqual(base.attach().store.state.items,state.items)
            self.assertEqual(count,7)
        finally:base.tearDown()

    def test_old_open_cannot_overwrite_current_award_or_receipt(self):
        base=fixtures.GiftTests();base.setUp()
        try:
            for box, first in ((1001558,1001554),(2220165,2220166)):
                with self.subTest(box=box):
                    original=base.attach()
                    original.items.bag.items={(2,7):NormalItem(box,5,2,7,flags=1)}
                    original.persist()
                    stale=base.handler_for(base.attach())
                    current=base.handler_for(original)
                    current.randbelow=lambda n:0
                    stale.randbelow=lambda n:1
                    packet=fixtures.request(tick=box)
                    self.assertEqual(fixtures.error(current.handle_request(0x3e80,packet)),0)
                    saved=original.store.path.read_bytes()
                    reply=stale.handle_request(0x3e80,fixtures.request(tick=box+1))
                    self.assertEqual(fixtures.error(reply),-120008)
                    self.assertEqual(original.store.path.read_bytes(),saved)
                    self.assertEqual({i.template_id for i in base.attach().store.state.items},{box,first})
                    self.assertEqual(fixtures.error(current.handle_request(0x3e80,packet)),0)
                    self.assertEqual(original.store.path.read_bytes(),saved)
        finally:base.tearDown()

    def test_extra_reward_currency_or_guarantee_rejects_entire_pool(self):
        for change in ('money','guarantee','missing'):
            events=copy.deepcopy(self.events)
            for event in events:
                if change=='money' and event.get('kind')=='loaded_gift_reward_rows':
                    for reward in event['rows']:
                        if reward['id']==1902527:reward['money_types']=[1];reward['money_counts']=[50]
                if event.get('kind')=='loaded_gift_drop_rows':
                    for drop in event['rows']:
                        if drop['id']==10392:
                            if change=='guarantee':drop['guarantee_num']=10
                            if change=='missing':drop['reward_id']=2**31-1
            rules,rejected=build_rules(self.rows,self.items,self.bindings,events)
            self.assertNotIn('2220407',rules);self.assertIn('2220407',rejected)
            self.assertIn('2220409',rules)

    def test_mixed_scripts_and_incomplete_snapshot_never_compile(self):
        rows=copy.deepcopy(self.rows);rows['2220407']['other_effect']+=';LuaActorUseRandomBox(30288)'
        rules,_=build_rules(rows,self.items,self.bindings,self.events)
        self.assertNotIn('2220407',rules)
        events=[e for e in self.events if e.get('kind')!='loaded_gift_tables_done']
        with self.assertRaisesRegex(ValueError,'incomplete'):build_rules(self.rows,self.items,self.bindings,events)

    def test_one_expiring_reward_rejects_whole_box_without_partial_pool(self):
        events=copy.deepcopy(self.events)
        for event in events:
            if event.get('kind')=='loaded_gift_item_policy_rows':
                for row in event['rows']:
                    if row['id']==8105242:row['expire_duration']=86400
        rules,rejected=build_rules(self.rows,self.items,self.bindings,events)
        self.assertNotIn('2220407',rules)
        self.assertEqual(rejected['2220407']['reason'],'special_item_expiration_not_supported')

if __name__=='__main__':unittest.main()
