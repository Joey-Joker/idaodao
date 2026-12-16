"""Temporary-only purchase atomicity, migration and mixed bag persistence."""
from pathlib import Path
from copy import deepcopy
from dataclasses import asdict,replace
import json,sys,tempfile,unittest
import struct
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_purchase_store import PurchaseStore,ItemPolicy,Offer,PurchaseError,MAX_MONEY,MAX_LINES,VERSION
from native_items import NormalItem,EquipmentItem
import native_inventory_store as legacy
import child_state
from fashion_protocol import build_set_wire

ACTOR=0x10000034fa031
POLICIES={2220250:ItemPolicy('normal',9999),2002018:ItemPolicy('normal',9999),
          100:ItemPolicy('normal',10,allowed_flags=(0,1)),200:ItemPolicy('equipment',1,1000)}
class PurchaseTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'bag.json'
    def tearDown(self):self.tmp.cleanup()
    def store(self,**kwargs):
        return PurchaseStore(self.path,ACTOR,POLICIES,initial_wallets={'coin':100},
             wall_clock=lambda:1000.,mono_clock=lambda:100.,**kwargs)
    def test_legacy_migration_preserves_consumed_bag_slot_and_cooldown(self):
        legacy.save_state(self.path,ACTOR,[NormalItem(2220250,8,4,17)],{0:(100,280),1:(250,500)},
                          {2220250:150.},wall_now=1000.,mono_now=100.)
        old=self.path.read_bytes();s=self.store();self.assertEqual(old,self.path.read_bytes())
        self.assertTrue(s.purchase(Offer('goods',100,3,'coin',7),2,'request-1'))
        reloaded=self.store();self.assertEqual(reloaded.state.wallets,{'coin':86})
        self.assertIn(NormalItem(2220250,8,4,17),reloaded.state.items)
        self.assertEqual(reloaded.state.ready_at,{2220250:150.})
        self.assertEqual(reloaded.state.powers,{0:(100,280),1:(250,500)})
        self.assertEqual(sum(i.count for i in reloaded.state.items if i.template_id==100),6)
    def test_schema53_migrates_empty_story_without_writing(self):
        store=self.store();store._commit(store.state)
        doc=json.loads(self.path.read_bytes());doc.pop('story_opening');doc['version']=53
        doc['social'].pop('reviews');doc['social'].pop('family_funds')
        doc['social'].pop('brewing')
        doc['social'].pop('wine_scores')
        self.path.write_text(json.dumps(doc),encoding='utf-8');original=self.path.read_bytes()
        self.assertEqual(self.store().state.story_opening,{})
        self.assertEqual(self.path.read_bytes(),original)

    def test_permanent_head_print_save_keeps_selection_with_timed_unlock_and_expiry(self):
        from native_head_print import MAX_EXPIRY, STYLE, TIMED_SECONDS, TIMED_STYLE, effective, unlock

        store = self.store()
        permanent = {'owned':[STYLE],'shown':[STYLE,0,0]}
        store._commit(replace(store.state,head_print=permanent))
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 110
        self.path.write_text(json.dumps(doc),encoding='utf8')
        original = self.path.read_bytes()
        store = self.store()
        self.assertEqual(store.state.head_print, permanent)
        self.assertEqual(self.path.read_bytes(), original)
        state = replace(store.state)
        unlock(state, TIMED_STYLE, 1000)
        deadline = 1000+TIMED_SECONDS
        self.assertEqual(effective(state.head_print,1000),([STYLE],{str(TIMED_STYLE):deadline},[STYLE,0,0]))
        self.assertEqual(effective(state.head_print,deadline),([STYLE],{},[STYLE,0,0]))
        state.head_print['shown'] = [TIMED_STYLE,0,0]
        store._commit(state)

        stored = self.store()
        self.assertEqual(effective(stored.state.head_print,deadline),([STYLE],{},[0,0,0]))
        renewed = replace(stored.state)
        unlock(renewed,TIMED_STYLE,deadline+1)
        self.assertEqual(renewed.head_print,{
            'owned':[STYLE],'shown':[0,0,0],'timed':{str(TIMED_STYLE):deadline+1+TIMED_SECONDS},
        })
        before = renewed.head_print.copy()
        with self.assertRaisesRegex(PurchaseError,'原协议范围'):
            unlock(renewed,TIMED_STYLE,MAX_EXPIRY)
        self.assertEqual(renewed.head_print,before)

    def test_schema52_save_migrates_children_read_only_then_commits_current_schema(self):
        s=self.store();s._commit(s.state)
        doc=json.loads(self.path.read_text(encoding='utf-8'))
        doc['version']=52;doc.pop('story_opening');doc.pop('children')
        doc['social'].pop('reviews');doc['social'].pop('family_funds')
        doc['social'].pop('brewing')
        doc['social'].pop('wine_scores')
        self.path.write_text(json.dumps(doc),encoding='utf-8');original=self.path.read_bytes()
        migrated=self.store()
        self.assertEqual(migrated.state.children,child_state.initial())
        self.assertEqual(self.path.read_bytes(),original)
        migrated.commit_inventory(migrated.state.items,migrated.state.powers,migrated.state.ready_at)
        saved=json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(saved['version'],VERSION)
        self.assertEqual(saved['children'],child_state.initial())
        self.assertEqual(self.store().state.children,child_state.initial())
    def test_schema53_rejects_corrupt_children_without_resetting_save(self):
        s=self.store();s._commit(s.state)
        doc=json.loads(self.path.read_text(encoding='utf-8'));doc['children']=[{}]
        self.path.write_text(json.dumps(doc),encoding='utf-8');corrupt=self.path.read_bytes()
        with self.assertRaises(PurchaseError):self.store()
        self.assertEqual(self.path.read_bytes(),corrupt)
    def test_equipment_and_normal_roundtrip_after_move(self):
        s=self.store();s.purchase(Offer('gear',200,1,'coin',10),2,'gear-1')
        s.purchase(Offer('stack',100,7,'coin',1,flags=1),2,'stack-1')
        self.assertEqual([i.count for i in s.state.items if type(i) is NormalItem],[10,4])
        moved=[replace(i,position=31) if i.position==0 else i for i in s.state.items]
        s.commit_inventory(moved,s.state.powers,s.state.ready_at)
        loaded=self.store();self.assertEqual(loaded.state.items,sorted(s.state.items,key=lambda i:i.position))
        self.assertEqual(loaded.state.wallets,{'coin':78});self.assertEqual(len(loaded.state.receipts),2)
        self.assertEqual(len([i for i in loaded.state.items if type(i) is EquipmentItem]),2)
        self.assertEqual(len({i.guid for i in loaded.state.items}),4)
    def test_exact_retry_survives_restart_but_different_intent_is_rejected(self):
        s=self.store();o=Offer('g',100,1,'coin',5)
        self.assertTrue(s.purchase(o,2,'same'));saved=self.path.read_bytes()
        s=self.store();self.assertFalse(s.purchase(o,2,'same'));self.assertEqual(saved,self.path.read_bytes())
        with self.assertRaises(PurchaseError):s.purchase(o,3,'same')
        self.assertTrue(s.purchase(o,2,'new'));self.assertEqual(s.state.wallets['coin'],80)
    def test_full_bag_does_not_debit_or_add_receipt(self):
        items=[EquipmentItem(200,i+1,i,1000) for i in range(32)]
        s=self.store(initial_items=items);before=s.state
        with self.assertRaises(PurchaseError):s.purchase(Offer('x',100,1,'coin',1),1,'full')
        self.assertIs(before,s.state);self.assertFalse(self.path.exists())
    def test_write_failure_preserves_both_old_file_and_live_state(self):
        s=self.store();o=Offer('g',100,1,'coin',5);s.purchase(o,1,'ok')
        before=s.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):s.purchase(o,2,'failed')
        self.assertIs(before,s.state);self.assertEqual(raw,self.path.read_bytes())
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
    def test_stack_fills_without_needing_a_new_slot(self):
        items=[EquipmentItem(200,i+1,i,1000) for i in range(31)]+[NormalItem(100,99,8,31)]
        s=self.store(initial_items=items);s.purchase(Offer('g',100,1,'coin',1),2,'merge')
        self.assertEqual(len(s.state.items),32);self.assertEqual(s.state.items[-1].count,10)
    def test_money_limit_quantity_and_unknown_policy_reject_atomically(self):
        s=self.store();before=s.state
        for o,q in [(Offer('g',100,1,'coin',101),1),(Offer('g',100,1,'coin',1),0),
                    (Offer('g',999,1,'coin',1),1),(Offer('g',100,1,'other',1),1),
                    (Offer('g',100,1,'coin',MAX_MONEY),2),(Offer('g',100,1,'coin',1,flags=4),1)]:
            with self.assertRaises(PurchaseError):s.purchase(o,q,'bad')
            self.assertIs(before,s.state)
        s.purchase(Offer('limited',100,1,'coin',1,purchase_limit=2),2,'l1')
        before=s.state
        with self.assertRaises(PurchaseError):s.purchase(Offer('limited',100,1,'coin',1,purchase_limit=2),1,'l2')
        self.assertIs(before,s.state)
    def test_foreign_corrupt_and_duplicate_slot_saves_are_not_reset(self):
        s=self.store();s.purchase(Offer('g',100,1,'coin',1),1,'a');raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):PurchaseStore(self.path,ACTOR+1,POLICIES)
        d=json.loads(raw);d['items']*=2;self.path.write_text(json.dumps(d),encoding='utf-8')
        with self.assertRaises(PurchaseError):self.store()
        self.path.write_bytes(b'{broken')
        with self.assertRaises(PurchaseError):self.store()
        self.assertEqual(self.path.read_bytes(),b'{broken')
    def test_cart_commits_once_and_deducts_aggregated_currencies(self):
        s=PurchaseStore(self.path,ACTOR,POLICIES,initial_wallets={'coin':100,'bound':50},
            wall_clock=lambda:1000.,mono_clock=lambda:100.)
        entries=[(Offer('g',100,3,'coin',5),2),(Offer('gear',200,1,'bound',7),2),
                 (Offer('g',100,3,'coin',5),1)]
        with patch.object(s,'_commit',wraps=s._commit) as commit:
            self.assertTrue(s.purchase_cart(entries,'cart'));self.assertEqual(commit.call_count,1)
        self.assertEqual(s.state.wallets,{'coin':85,'bound':36})
        self.assertEqual(sum(i.count for i in s.state.items if type(i) is NormalItem),9)
        self.assertEqual(len([i for i in s.state.items if type(i) is EquipmentItem]),2)
        old=self.path.read_bytes();loaded=self.store()
        self.assertFalse(loaded.purchase_cart(entries,'cart'));self.assertEqual(old,self.path.read_bytes())
    def test_cart_later_capacity_failure_rolls_back_earlier_line(self):
        s=self.store(initial_items=[EquipmentItem(200,i+1,i,1000) for i in range(31)])
        s.commit_inventory(s.state.items,s.state.powers,{})
        old=self.path.read_bytes();before=s.state
        with self.assertRaises(PurchaseError):
            s.purchase_cart([(Offer('first',100,1,'coin',5),1),(Offer('last',200,1,'coin',7),1)],'full-cart')
        self.assertIs(before,s.state);self.assertEqual(old,self.path.read_bytes())
    def test_cart_aggregate_balance_and_limit_are_validated_before_commit(self):
        s=self.store();before=s.state
        with self.assertRaises(PurchaseError):
            s.purchase_cart([(Offer('a',100,1,'coin',60),1),(Offer('b',100,1,'coin',60),1)],'cost')
        limited=Offer('limited',100,1,'coin',1,purchase_limit=3)
        with self.assertRaises(PurchaseError):s.purchase_cart([(limited,2),(limited,2)],'limit')
        with self.assertRaises(PurchaseError):s.purchase_cart([(limited,1),(replace(limited,unit_price=2),1)],'changed')
        self.assertIs(before,s.state);self.assertFalse(self.path.exists())
    def test_cart_replace_failure_keeps_all_lines_uncommitted(self):
        s=self.store();s.purchase(Offer('existing',100,1,'coin',1),1,'before')
        before=s.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('failure')):
            with self.assertRaises(OSError):
                s.purchase_cart([(Offer('a',100,1,'coin',1),2),(Offer('b',200,1,'coin',1),2)],'failed-cart')
        self.assertIs(before,s.state);self.assertEqual(raw,self.path.read_bytes())
    def test_old_flat_v2_receipt_remains_idempotent(self):
        s=self.store();o=Offer('old',100,1,'coin',1);s.purchase(o,1,'old-token')
        d=json.loads(self.path.read_text(encoding='utf-8'))
        d['receipts']['old-token']=d['receipts']['old-token']['lines'][0]
        self.path.write_text(json.dumps(d),encoding='utf-8');raw=self.path.read_bytes()
        loaded=self.store();self.assertFalse(loaded.purchase(o,1,'old-token'))
        self.assertEqual(raw,self.path.read_bytes())
    def test_cart_bounds_reject_empty_or_more_than_bundle_bound(self):
        s=self.store();entry=(Offer('g',100,1,'coin',0),1)
        for entries in ([],[entry]*(MAX_LINES+1),[(entry[0],False)],[(entry[0],1,2)]):
            with self.assertRaises(PurchaseError):s.purchase_cart(entries,'bad')
        self.assertFalse(self.path.exists())

    def test_schema252_purchase_receipts_load_without_rewriting_then_save_as_current(self):
        s=self.store();offer=Offer('old-order',100,1,'coin',1)
        s.purchase(offer,1,'old-token')
        document=json.loads(self.path.read_bytes());document['version']=252
        self.path.write_text(json.dumps(document),encoding='utf-8');raw=self.path.read_bytes()
        loaded=self.store()
        self.assertFalse(loaded.purchase(offer,1,'old-token'))
        self.assertEqual(self.path.read_bytes(),raw)
        loaded.commit_inventory(loaded.state.items,loaded.state.powers,loaded.state.ready_at)
        self.assertEqual(json.loads(self.path.read_bytes())['version'],VERSION)
        self.assertEqual(loaded.state.receipts,s.state.receipts)

    def test_pure_ranking_credits_roundtrip_without_items_and_allow_later_purchase(self):
        s=self.store();proposed=deepcopy(s.state);key=f'ranking.65.1000.{ACTOR}'
        receipt=dict(lines=[],ranking_credits=[
            dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=1),
            dict(money_type='MONEY_BANGYUAN',currency='bound_points',amount=MAX_MONEY)])
        proposed.wallets.update(bound_silver=1,bound_points=MAX_MONEY)
        proposed.receipts[key]=receipt
        s._commit(proposed)
        loaded=self.store()
        self.assertEqual(loaded.state.receipts[key],receipt)
        self.assertEqual(loaded._receipt_lines(receipt),[])
        self.assertEqual(loaded.state.wallets,dict(coin=100,bound_silver=1,bound_points=MAX_MONEY))
        self.assertFalse(loaded.state.items)
        with self.assertRaises(PurchaseError):loaded.purchase_cart([],key)
        self.assertTrue(loaded.purchase(Offer('later-order',100,1,'coin',1),1,'later-token'))
        self.assertEqual(self.store().state.receipts[key],receipt)
        self.assertEqual(loaded.state.wallets['coin'],99)

    def test_mixed_ranking_credit_cannot_be_retried_as_matching_purchase(self):
        s=self.store();proposed=deepcopy(s.state);key=f'ranking.65.1000.{ACTOR}'
        offer=Offer(key+'.0',100,3,'coin',0,flags=1)
        s._deliver(proposed,offer,1)
        proposed.wallets['bound_silver']=5000000
        proposed.receipts[key]=dict(lines=[dict(asdict(offer),quantity=1)],ranking_credits=[
            dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=5000000)])
        s._commit(proposed)
        loaded=self.store();raw=self.path.read_bytes();before=loaded.state
        self.assertEqual(loaded.state.items,proposed.items)
        self.assertEqual(loaded.state.wallets['bound_silver'],5000000)
        with patch.object(loaded,'_commit',side_effect=AssertionError('must not commit a retry')):
            with self.assertRaisesRegex(PurchaseError,'reused for another order'):
                loaded.purchase_cart([(offer,1)],key)
        self.assertIs(loaded.state,before)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_ranking_credit_rejects_unsupported_or_mismatched_currency(self):
        s=self.store();s._commit(s.state);before=s.state;raw=self.path.read_bytes()
        credit=dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=1)
        invalid=[dict(credit,money_type='MONEY_SHENFULING',currency='native_money_6'),
                 dict(credit,currency='bound_points'),dict(credit,money_type='MONEY_BANGYUAN'),
                 dict(credit,money_type=1),dict(credit,money_type=['MONEY_BANGYIN']),
                 dict(credit,currency=None),dict(credit,extra=1),
                 {k:v for k,v in credit.items() if k!='amount'},None]
        for bad in invalid:
            with self.subTest(credit=bad):
                proposed=deepcopy(s.state)
                proposed.receipts[f'ranking.65.1000.{ACTOR}']=dict(lines=[],ranking_credits=[bad])
                with self.assertRaises(PurchaseError):s._commit(proposed)
                self.assertIs(s.state,before)
                self.assertEqual(self.path.read_bytes(),raw)

    def test_ranking_credit_requires_positive_bounded_integer_amount(self):
        s=self.store()
        for amount in (0,-1,MAX_MONEY+1,False,True,1.0,'1',None):
            with self.subTest(amount=amount):
                proposed=deepcopy(s.state)
                proposed.receipts[f'ranking.65.1000.{ACTOR}']=dict(lines=[],ranking_credits=[
                    dict(money_type='MONEY_BANGYUAN',currency='bound_points',amount=amount)])
                with self.assertRaises(PurchaseError):s._commit(proposed)
        self.assertFalse(self.path.exists())

    def test_ranking_credit_list_is_nonempty_bounded_and_has_distinct_currencies(self):
        s=self.store();credit=dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=1)
        for credits in ([],None,{},(credit,),[credit,dict(credit,amount=2)],[credit]*3):
            with self.subTest(credits=credits):
                proposed=deepcopy(s.state)
                proposed.receipts[f'ranking.65.1000.{ACTOR}']=dict(lines=[],ranking_credits=credits)
                with self.assertRaises(PurchaseError):s._commit(proposed)
        self.assertFalse(self.path.exists())

    def test_ranking_credit_requires_canonical_ranking_token_for_this_actor(self):
        s=self.store()
        for key in ('gift.fake','ranking.',f'ranking.0.1000.{ACTOR}',f'ranking.65.0.{ACTOR}',
                    f'ranking.065.1000.{ACTOR}',f'ranking.65.01000.{ACTOR}',
                    f'ranking.65.1000.{ACTOR+1}',f'ranking.65.1000.{ACTOR}.0',
                    f'ranking:65:1000:{ACTOR}',f'rankingx65x1000x{ACTOR}'):
            with self.subTest(token=key):
                proposed=deepcopy(s.state)
                proposed.receipts[key]=dict(lines=[],ranking_credits=[
                    dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=1)])
                with self.assertRaisesRegex(PurchaseError,'ranking credit request token'):s._commit(proposed)
        self.assertFalse(self.path.exists())

    def test_empty_item_lines_are_only_allowed_with_valid_ranking_credits(self):
        s=self.store();credit=dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=1)
        line=dict(asdict(Offer('reward',100,1,'coin',0)),quantity=1)
        receipt=dict(lines=[line]*MAX_LINES,ranking_credits=[credit])
        self.assertEqual(len(s._receipt_lines(receipt)),MAX_LINES)
        invalid=[dict(lines=[]),dict(lines=[],credits=[credit]),dict(ranking_credits=[credit]),
                 dict(lines=[],ranking_credits=[credit],extra=1),
                 dict(lines=(),ranking_credits=[credit]),dict(lines=[line]*(MAX_LINES+1),ranking_credits=[credit]),
                 dict(lines=[{}],ranking_credits=[credit])]
        for receipt in invalid:
            with self.subTest(receipt_keys=receipt.keys()):
                proposed=deepcopy(s.state);proposed.receipts[f'ranking.65.1000.{ACTOR}']=receipt
                with self.assertRaises(PurchaseError):s._serialize(proposed)
        self.assertFalse(self.path.exists())

    def test_ranking_credit_write_failure_preserves_items_wallets_and_receipts(self):
        s=self.store();s._commit(s.state);before=s.state;raw=self.path.read_bytes()
        proposed=deepcopy(s.state);key=f'ranking.65.1000.{ACTOR}'
        offer=Offer(key+'.0',100,1,'coin',0)
        s._deliver(proposed,offer,1);proposed.wallets['bound_silver']=5000000
        proposed.receipts[key]=dict(lines=[dict(asdict(offer),quantity=1)],ranking_credits=[
            dict(money_type='MONEY_BANGYIN',currency='bound_silver',amount=5000000)])
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):s._commit(proposed)
        self.assertIs(s.state,before)
        self.assertEqual(self.path.read_bytes(),raw)
        loaded=self.store()
        self.assertFalse(loaded.state.items)
        self.assertEqual(loaded.state.wallets,{'coin':100})
        self.assertFalse(loaded.state.receipts)
        s._commit(proposed)
        self.assertEqual(self.store().state.receipts[key],proposed.receipts[key])

    def test_corrupt_ranking_credit_save_is_rejected_without_resetting_it(self):
        s=self.store();s._commit(s.state);document=json.loads(self.path.read_bytes())
        document['receipts'][f'ranking.65.1000.{ACTOR}']=dict(lines=[],ranking_credits=[
            dict(money_type='MONEY_SHENFULING',currency='native_money_6',amount=600)])
        self.path.write_text(json.dumps(document),encoding='utf-8');raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):self.store()
        self.assertEqual(self.path.read_bytes(),raw)

    def test_equipped_swap_and_unload_roundtrip_keep_wallets_receipts(self):
        starter=EquipmentItem(200,900,0,1000,container=1)
        s=self.store(initial_equipped=[starter]);s.purchase(Offer('fashion',200,1,'coin',7),1,'order')
        bought=s.state.items[0]
        s.commit_inventory([replace(starter,container=2,position=bought.position)],s.state.powers,{},
                           equipped=[replace(bought,container=1,position=0)])
        saved=self.store(initial_equipped=[starter])
        self.assertEqual(saved.state.equipped,[replace(bought,container=1,position=0)])
        self.assertEqual(saved.state.items,[replace(starter,container=2,position=0)])
        self.assertEqual(saved.state.wallets,{'coin':93});self.assertEqual(len(saved.state.receipts),1)
        # Ordinary bag saves and new purchases preserve worn items.
        saved.commit_inventory(saved.state.items,saved.state.powers,{})
        saved.purchase(Offer('potion',100,1,'coin',1),1,'other')
        self.assertEqual(saved.state.equipped,[replace(bought,container=1,position=0)])
        saved.commit_inventory([*saved.state.items,replace(bought,container=2,position=2)],saved.state.powers,{},equipped=[])
        self.assertEqual(self.store(initial_equipped=[starter]).state.equipped,[])
    def test_v2_purchase_save_migrates_without_losing_bought_fashion(self):
        s=self.store();s.purchase(Offer('fashion',200,1,'coin',10),1,'old-purchase')
        d=json.loads(self.path.read_text(encoding='utf-8'));d.pop('story_opening');d.pop('children');d.pop('social');d.pop('partners');d.pop('gift_cooldowns');d.pop('world_experience');d.pop('force_calendar');d.pop('actor_activity');d.pop('force_completion');d.pop('renown');d.pop('force_ordinary');d.pop('fitting_lottery');d.pop('fashion_encore');d.pop('weekly_calendar');d.pop('actor_experience');d.pop('daily_calendar');d.pop('welfare');d.pop('fashion_dyes');d.pop('membership');d.pop('monthly_welfare');d['version']=2;d.pop('equipped');d.pop('fashion_owned');d.pop('fashion_sets');d.pop('fashion_active');d.pop('gm_history');d.pop('shenbing');d.pop('shenbing_history');d.pop('cultivation');d.pop('cultivation_history')
        d.pop('travel');d.pop('identity');d.pop('installed_bags');d.pop('bag_expansion_history');d.pop('skill_books');d.pop('shenbing_runtime');d.pop('xinfa_fragments');self.path.write_text(json.dumps(d),encoding='utf-8');original=self.path.read_bytes()
        starter=EquipmentItem(200,999,0,1000,container=1)
        migrated=self.store(initial_equipped=[starter])
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(migrated.state.equipped,[starter]);self.assertEqual(len(migrated.state.items),1)
        self.assertEqual(migrated.state.wallets,{'coin':90})
        self.assertFalse(migrated.purchase(Offer('fashion',200,1,'coin',10),1,'old-purchase'))
        migrated.commit_inventory(migrated.state.items,migrated.state.powers,{})
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'],VERSION)
        self.assertEqual(self.store().state.equipped,[starter])
    def test_legacy_consumable_save_gets_starter_equipment_without_refill(self):
        legacy.save_state(self.path,ACTOR,[NormalItem(2220250,8,4,17)],{0:(100,280),1:(250,500)},
                          {},wall_now=1000.,mono_now=100.)
        starter=EquipmentItem(200,999,0,1000,container=1)
        migrated=self.store(initial_equipped=[starter])
        migrated.commit_inventory(migrated.state.items,migrated.state.powers,{})
        reloaded=self.store();self.assertEqual(reloaded.state.equipped,[starter])
        self.assertEqual(reloaded.state.items,[NormalItem(2220250,8,4,17)])
    def test_equip_atomic_replace_failure_preserves_bag_worn_wallet_and_file(self):
        s=self.store(initial_equipped=[EquipmentItem(200,999,0,1000,container=1)])
        s.purchase(Offer('gear',200,1,'coin',5),1,'order')
        before=s.state;raw=self.path.read_bytes()
        bought=s.state.items[0];old=s.state.equipped[0]
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):
                s.commit_inventory([replace(old,container=2,position=0)],s.state.powers,{},
                                   equipped=[replace(bought,container=1,position=0)])
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(s.state.wallets,{'coin':95})
    def test_equipment_policy_and_cross_container_guid_conflicts_rejected(self):
        s=self.store(initial_equipped=[EquipmentItem(200,999,0,1000,container=1)])
        for bag,worn in [([EquipmentItem(200,999,0,1000)],s.state.equipped),
                         ([],[NormalItem(100,111,1,0,container=1)]),
                         ([],[EquipmentItem(200,111,256,1000,container=1)]),
                         ([],[EquipmentItem(200,111,1,1001,container=1)]),
                         ([],[EquipmentItem(200,111,1,1000,container=2)]),
                         ([],[EquipmentItem(200,111,1,1000,container=1),EquipmentItem(200,112,1,1000,container=1)])]:
            before=s.state
            with self.assertRaises(PurchaseError):s.commit_inventory(bag,s.state.powers,{},equipped=worn)
            self.assertIs(s.state,before)
        with self.assertRaises(PurchaseError):
            self.store(initial_equipped=[EquipmentItem(200,i+1,i,1000,container=1) for i in range(65)])
    def test_purchase_guid_allocator_avoids_equipped_guids(self):
        blocked=0x7000000000100000
        s=self.store(initial_equipped=[EquipmentItem(200,blocked,0,1000,container=1)])
        s.purchase(Offer('goods',100,1,'coin',1),1,'order')
        self.assertEqual(s.state.items[0].guid,blocked+1)
    def test_fashion_collection_consumption_and_owned_save_together(self):
        starter=EquipmentItem(200,999,0,1000,container=1)
        s=self.store(initial_equipped=[starter]);s.purchase(Offer('fashion-material',100,1,'coin',7),1,'buy')
        self.assertEqual(len(s.state.items),1)
        s.commit_inventory([],s.state.powers,{},fashion_owned={12345:0,12346:2000000000})
        loaded=self.store()
        self.assertEqual(loaded.state.items,[]);self.assertEqual(loaded.state.fashion_owned,{12345:0,12346:2000000000})
        self.assertEqual(loaded.state.equipped,[starter]);self.assertEqual(loaded.state.wallets,{'coin':93})
        self.assertEqual(len(loaded.state.receipts),1)
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['fashion_owned'],{'12345':0,'12346':2000000000})
    def test_fashion_collection_write_failure_changes_neither_bag_nor_owned(self):
        s=self.store();s.purchase(Offer('material',100,1,'coin',1),1,'buy')
        before=s.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):s.commit_inventory([],s.state.powers,{},fashion_owned={12345:0})
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(s.state.fashion_owned,{});self.assertEqual(len(s.state.items),1)
    def test_v3_migration_preserves_equipment_and_starts_with_no_owned_fashion(self):
        starter=EquipmentItem(200,999,0,1000,container=1)
        s=self.store(initial_equipped=[starter]);s.purchase(Offer('material',100,1,'coin',7),1,'old-purchase')
        d=json.loads(self.path.read_text(encoding='utf-8'));d.pop('story_opening');d.pop('children');d.pop('social');d.pop('partners');d.pop('gift_cooldowns');d.pop('world_experience');d.pop('force_calendar');d.pop('actor_activity');d.pop('force_completion');d.pop('renown');d.pop('force_ordinary');d.pop('fitting_lottery');d.pop('fashion_encore');d.pop('weekly_calendar');d.pop('actor_experience');d.pop('daily_calendar');d.pop('welfare');d.pop('fashion_dyes');d.pop('membership');d.pop('monthly_welfare');d['version']=3;d.pop('fashion_owned');d.pop('fashion_sets');d.pop('fashion_active');d.pop('gm_history');d.pop('shenbing');d.pop('shenbing_history');d.pop('cultivation');d.pop('cultivation_history')
        d.pop('travel');d.pop('identity');d.pop('installed_bags');d.pop('bag_expansion_history');d.pop('skill_books');d.pop('shenbing_runtime');d.pop('xinfa_fragments');self.path.write_text(json.dumps(d),encoding='utf-8');old=self.path.read_bytes()
        migrated=self.store(initial_equipped=[])
        self.assertEqual(self.path.read_bytes(),old);self.assertEqual(migrated.state.equipped,[starter])
        self.assertEqual(migrated.state.fashion_owned,{})
        migrated.commit_inventory(migrated.state.items,migrated.state.powers,{},fashion_owned={12345:0})
        loaded=self.store();self.assertEqual(loaded.state.fashion_owned,{12345:0})
        self.assertEqual(loaded.state.wallets,{'coin':93});self.assertEqual(len(loaded.state.receipts),1)
    def test_ordinary_inventory_and_purchase_preserve_owned_then_explicit_clear(self):
        s=self.store();s.commit_inventory([],s.state.powers,{},fashion_owned={12345:0})
        s.purchase(Offer('goods',100,1,'coin',1),1,'buy')
        s.commit_inventory(s.state.items,s.state.powers,{})
        self.assertEqual(self.store().state.fashion_owned,{12345:0})
        s.commit_inventory(s.state.items,s.state.powers,{},fashion_owned={})
        self.assertEqual(self.store().state.fashion_owned,{})
    def test_owned_fashion_ids_and_expiries_require_exact_integer_bounds(self):
        s=self.store();before=s.state
        for bad in ({0:0},{-1:0},{2**31:0},{True:0},{'1':0},{1:-1},{1:2**31},{1:True},{1:0.0},[(1,0)]):
            with self.assertRaises(PurchaseError):s.commit_inventory([],s.state.powers,{},fashion_owned=bad)
            self.assertIs(s.state,before)
        s.commit_inventory([],s.state.powers,{},fashion_owned={2**31-1:2**31-1})
        self.assertEqual(self.store().state.fashion_owned,{2**31-1:2**31-1})
    def test_owned_fashion_count_boundary(self):
        s=self.store();owned={i:0 for i in range(1,20001)}
        s.commit_inventory([],s.state.powers,{},fashion_owned=owned)
        self.assertEqual(len(self.store().state.fashion_owned),20000)
        before=s.state;raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):s.commit_inventory([],s.state.powers,{},fashion_owned={**owned,20001:0})
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
    def test_owned_fashion_json_rejects_noncanonical_or_duplicate_keys(self):
        s=self.store();s.commit_inventory([],s.state.powers,{},fashion_owned={1:0})
        valid=self.path.read_text(encoding='utf-8')
        for key in ('01','-1','1.0','１','9'*100):
            d=json.loads(valid);d['fashion_owned']={key:0};self.path.write_text(json.dumps(d),encoding='utf-8')
            with self.assertRaises(PurchaseError):self.store()
        duplicate=valid.replace('"1": 0','"1": 0, "1": 1')
        self.path.write_text(duplicate,encoding='utf-8')
        with self.assertRaises(PurchaseError):self.store()
    def test_fashion_set_activation_and_restart_preserve_all_other_state(self):
        starter=EquipmentItem(200,999,0,1000,container=1)
        s=self.store(initial_equipped=[starter]);s.purchase(Offer('material',100,1,'coin',7),1,'buy')
        # Native sentinel/ID ownership semantics belong to the wardrobe handler.
        wire=build_set_wire([12345,-1]+[0]*33,name='look').hex()
        s.commit_inventory(s.state.items,s.state.powers,{},fashion_owned={12345:0},
                           fashion_sets={1:wire},fashion_active=1)
        loaded=self.store();self.assertEqual(loaded.state.fashion_sets,{1:wire});self.assertEqual(loaded.state.fashion_active,1)
        self.assertEqual(loaded.state.fashion_owned,{12345:0});self.assertEqual(loaded.state.equipped,[starter])
        self.assertEqual(loaded.state.wallets,{'coin':93});self.assertEqual(len(loaded.state.receipts),1)
        self.assertEqual(len(loaded.state.items),1)
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['fashion_sets'],{'1':wire})
    def test_inventory_and_purchase_preserve_sets_then_explicit_deactivate_clear(self):
        wire=build_set_wire(name='look').hex();s=self.store()
        s.commit_inventory([],s.state.powers,{},fashion_sets={30:wire},fashion_active=30)
        s.purchase(Offer('goods',100,1,'coin',1),1,'buy')
        s.commit_inventory(s.state.items,s.state.powers,{})
        loaded=self.store();self.assertEqual(loaded.state.fashion_sets,{30:wire});self.assertEqual(loaded.state.fashion_active,30)
        with self.assertRaises(PurchaseError):s.commit_inventory(s.state.items,s.state.powers,{},fashion_sets={})
        s.commit_inventory(s.state.items,s.state.powers,{},fashion_sets={},fashion_active=0)
        self.assertEqual(self.store().state.fashion_sets,{});self.assertEqual(self.store().state.fashion_active,0)
    def test_activation_requires_exact_integer_and_existing_saved_set(self):
        s=self.store();before=s.state
        for active in (1,30,-1,31,True,1.0,'1'):
            with self.assertRaises(PurchaseError):s.commit_inventory([],s.state.powers,{},fashion_active=active)
            self.assertIs(s.state,before)
        wire=build_set_wire().hex()
        for sets in ({0:wire},{31:wire},{True:wire},{'1':wire},[(1,wire)]):
            with self.assertRaises(PurchaseError):s.commit_inventory([],s.state.powers,{},fashion_sets=sets)
            self.assertIs(s.state,before)
    def test_sets_validate_canonical_hex_and_exact_native_layout(self):
        s=self.store();before=s.state;wire=build_set_wire(name='look')
        bad_count=bytearray(wire);struct.pack_into('>i',bad_count,len(wire)-8,9)
        name_length=struct.unpack_from('>I',wire,140)[0]
        no_name=bytearray(wire);no_name[144+name_length-1]=ord('X')
        for encoded in (wire.hex().upper(),wire.hex()[:-1],wire.hex()+'00','zz'*433,
                        wire.hex()[:10]+' '+wire.hex()[11:],bytes(bad_count).hex(),no_name.hex(),wire):
            with self.assertRaises(PurchaseError):s.commit_inventory([],s.state.powers,{},fashion_sets={1:encoded})
            self.assertIs(s.state,before)
        longest_name=build_set_wire(name=b'x'*31)
        largest=longest_name[:-8]+struct.pack('>i',8)+bytes(18*8)+longest_name[-4:]
        self.assertEqual(len(largest),608)
        s.commit_inventory([],s.state.powers,{},fashion_sets={1:largest.hex()},fashion_active=1)
        self.assertEqual(self.store().state.fashion_sets,{1:largest.hex()})
    def test_variable_native_name_lengths_and_utf8_roundtrip(self):
        s=self.store()
        self.assertEqual(len(build_set_wire()),433)
        for name in (b'',b'a',b'x'*31,'衣柜'):
            raw=name.encode('utf-8') if isinstance(name,str) else name
            wire=build_set_wire(name=name)
            self.assertEqual(len(wire),433+len(raw))
            s.commit_inventory([],s.state.powers,{},fashion_sets={1:wire.hex()},fashion_active=1)
            self.assertEqual(self.store().state.fashion_sets,{1:wire.hex()})
    def test_v4_owned_migrates_without_loss_and_sets_default_unselected(self):
        starter=EquipmentItem(200,999,0,1000,container=1)
        s=self.store(initial_equipped=[starter]);s.purchase(Offer('material',100,1,'coin',7),1,'buy')
        s.commit_inventory(s.state.items,s.state.powers,{},fashion_owned={12345:0})
        d=json.loads(self.path.read_text(encoding='utf-8'));d.pop('story_opening');d.pop('children');d.pop('social');d.pop('partners');d.pop('gift_cooldowns');d.pop('world_experience');d.pop('force_calendar');d.pop('actor_activity');d.pop('force_completion');d.pop('renown');d.pop('force_ordinary');d.pop('fitting_lottery');d.pop('fashion_encore');d.pop('weekly_calendar');d.pop('actor_experience');d.pop('daily_calendar');d.pop('welfare');d.pop('fashion_dyes');d.pop('membership');d.pop('monthly_welfare');d['version']=4;d.pop('fashion_sets');d.pop('fashion_active');d.pop('gm_history');d.pop('shenbing');d.pop('shenbing_history');d.pop('cultivation');d.pop('cultivation_history')
        d.pop('travel');d.pop('identity');d.pop('installed_bags');d.pop('bag_expansion_history');d.pop('skill_books');d.pop('shenbing_runtime');d.pop('xinfa_fragments');self.path.write_text(json.dumps(d),encoding='utf-8');raw=self.path.read_bytes()
        migrated=self.store();self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(migrated.state.fashion_owned,{12345:0});self.assertEqual(migrated.state.fashion_sets,{})
        self.assertEqual(migrated.state.fashion_active,0);self.assertEqual(migrated.state.equipped,[starter])
        self.assertEqual(migrated.state.wallets,{'coin':93});self.assertEqual(len(migrated.state.receipts),1)
        self.assertEqual(len(migrated.state.items),1)
        migrated.commit_inventory(migrated.state.items,migrated.state.powers,{})
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'],VERSION)
    def test_set_activation_write_failure_keeps_entire_old_snapshot(self):
        s=self.store();s.purchase(Offer('material',100,1,'coin',7),1,'buy')
        before=s.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):
                s.commit_inventory([],s.state.powers,{},fashion_owned={12345:0},
                    fashion_sets={1:build_set_wire(name='look').hex()},fashion_active=1)
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(s.state.fashion_sets,{});self.assertEqual(s.state.fashion_active,0)
        self.assertEqual(s.state.wallets,{'coin':93});self.assertEqual(len(s.state.items),1)
    def test_sets_json_rejects_noncanonical_keys_and_missing_active_target(self):
        s=self.store();s.commit_inventory([],s.state.powers,{},fashion_sets={1:build_set_wire().hex()},fashion_active=1)
        valid=self.path.read_text(encoding='utf-8')
        for key in ('01','0','31','１'):
            d=json.loads(valid);d['fashion_sets']={key:next(iter(d['fashion_sets'].values()))}
            self.path.write_text(json.dumps(d),encoding='utf-8')
            with self.assertRaises(PurchaseError):self.store()
        d=json.loads(valid);d['fashion_active']=2;self.path.write_text(json.dumps(d),encoding='utf-8')
        with self.assertRaises(PurchaseError):self.store()
if __name__=='__main__':unittest.main()
