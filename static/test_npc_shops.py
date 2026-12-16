"""NPC purchases use one durable bag/wallet transaction with native replies."""
import json,struct,sys,tempfile,types,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import EquipmentItem
from native_npc_shops import NpcShops
from money_protocol import build_money_sync

OWNER=0x10000034fa033;NPC=0x2000000000123;SHOP=3023
ROOT=Path(__file__).resolve().parent/'npc'
def req(action,*values,sequence=1):
    body=(struct.pack('>BQI',1,*values) if action==1 else struct.pack('>BQIiI',2,*values))
    return struct.pack('>IIQQI',28+len(body),0x37de,sequence,OWNER,0x37de)+body
def error(packet):return int.from_bytes(packet[-4:],'big',signed=True)

class ShopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies=MallCatalog().policies
        cls.catalog=json.loads((ROOT/'npc_shop_catalog.json').read_text('utf-8'))
        cls.functions=json.loads((ROOT/'npc_service_functions.json').read_text('utf-8'))
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'save.mall.json'
        self.world=types.SimpleNamespace(scene='scene',functions=self.functions,out=False)
        self.world.interaction_point=lambda actor:dict(template_id=10108085) if actor==NPC and not self.world.out else None
        self.make()
    def tearDown(self):self.tmp.cleanup()
    def make(self,initial_items=()):
        mall=Mall.__new__(Mall);mall.actor=OWNER;mall.money_template=build_money_sync(OWNER,(0,)*38)
        mall.store=PurchaseStore(self.path,OWNER,self.policies,initial_items=initial_items,
                                initial_wallets=dict(points=1000000,bound_points=1000000,score=1000000))
        effect=types.SimpleNamespace(powers={},ready_at={})
        mall.items=types.SimpleNamespace(bag=types.SimpleNamespace(effect_handler=effect,items={}),equipment=(),transfers=types.SimpleNamespace())
        mall._restore();self.mall=mall
        self.handler=NpcShops(self.world,mall,'testsession',lambda *a,**kw:None,catalog=self.catalog)
        eligible=[s for s in self.catalog['shops'][str(SHOP)]['shelf_ids'] if s in self.handler.offers]
        self.shelf=min(eligible,key=lambda s:self.handler.offers[s].unit_price)
    def open(self):return self.handler.handle_request(0x37de,req(1,NPC,SHOP))
    def buy(self,sequence=2,count=2):return self.handler.handle_request(0x37de,req(2,NPC,SHOP,self.shelf,count,sequence=sequence))
    def test_commit_wallet_items_absolute_sync_and_retry_once(self):
        self.open();offer=self.handler.offers[self.shelf]
        before=self.mall.store.state.wallets[offer.currency]
        result=self.buy();self.assertEqual(error(result[-1]),0)
        self.assertEqual(self.mall.store.state.wallets[offer.currency],before-2*offer.unit_price)
        items=list(self.mall.store.state.items);self.assertTrue(items)
        self.assertEqual(len(self.mall.store.state.receipts),1)
        self.buy();self.assertEqual(self.mall.store.state.items,items);self.assertEqual(len(self.mall.store.state.receipts),1)
        balance=self.mall.store.state.wallets[offer.currency];self.make()
        self.assertEqual(self.mall.store.state.wallets[offer.currency],balance)
        self.assertEqual(self.mall.store.state.items,items)
        money=self.mall.money();self.assertEqual(int.from_bytes(money[28:36],'big'),self.mall.store.state.wallets['bound_silver'])
        self.assertEqual(int.from_bytes(money[36:44],'big'),1000000)
    def test_out_of_range_wrong_binding_and_scene_change_cannot_buy(self):
        self.world.out=True;self.assertNotEqual(int.from_bytes(self.open()[0][25:29],'big',signed=True),0)
        self.world.out=False;self.open();self.world.scene='changed'
        self.assertNotEqual(error(self.buy()[0]),0);self.assertEqual(self.mall.store.state.items,[])
        self.assertEqual(self.mall.store.state.receipts,{})
        result=self.handler.handle_request(0x37de,req(1,NPC,3014))
        self.assertNotEqual(int.from_bytes(result[0][25:29],'big',signed=True),0)
    def test_full_bag_failure_leaves_wallet_and_receipts_unchanged(self):
        self.path.unlink()
        tid=next(t for t,p in self.policies.items() if p.kind=='equipment');p=self.policies[tid]
        self.make([EquipmentItem(tid,0x7000000000200000+i,i,p.durability) for i in range(32)])
        self.open();wallets=dict(self.mall.store.state.wallets)
        self.assertNotEqual(error(self.buy()[0]),0)
        self.assertEqual(self.mall.store.state.wallets,wallets);self.assertEqual(self.mall.store.state.receipts,{})
        self.assertEqual(len(self.mall.store.state.items),32)
    def test_conditional_or_barter_shelves_are_not_offered(self):
        self.assertNotIn(3135,self.handler.offers)
        for shelf,offer in self.handler.offers.items():
            source=self.catalog['shelves'][str(shelf)]
            self.assertFalse(source['condition_blockers']);self.assertIn(offer.currency,('silver','bound_silver','bound_points'))
    def test_forged_owner_is_rejected_before_state_changes(self):
        packet=bytearray(req(1,NPC,SHOP));packet[16:24]=(OWNER+1).to_bytes(8,'big')
        with self.assertRaises(ValueError):self.handler.handle_request(0x37de,bytes(packet))
        self.assertIsNone(self.handler.opened)
    def test_global_rid_zero_shop_does_not_disconnect_or_mutate(self):
        self.assertEqual(self.handler.handle_request(0x37de,req(1,0,422)),[])
        self.assertEqual(self.mall.store.state.items,[]);self.assertEqual(self.mall.store.state.receipts,{})

if __name__=='__main__':unittest.main()
