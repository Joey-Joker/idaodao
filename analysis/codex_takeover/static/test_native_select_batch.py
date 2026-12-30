"""Actual native action3 batch-eight self-choice packets, temporary stores."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_select_gifts as fixtures
from native_items import NormalItem,decode_use
from native_purchase_store import PurchaseError,MAX_LINES

SPLIT=bytes.fromhex('0000003700003e8000000000000052be00010000034fa03300003e80030200000000000000000800000002000000010001000700000000')
SINGLE=bytes.fromhex('0000003300003e8000000000000054c600010000034fa03300003e800302000000000000000008000000010000000800000000')

class SelectBatchTests(fixtures.NativeSelectGiftsTests):
    def setUp(self):
        super().setUp()
        self.mall.items.bag.items={(2,0):NormalItem(fixtures.BOX,5,8,0,flags=1)};self.mall.persist()
    def packet(self,**kwargs):return fixtures.request(slot=0,**kwargs)
    def test_exact_55_byte_split_packet_persists_and_retries_eight(self):
        self.assertEqual(len(SPLIT),55);decoded=decode_use(SPLIT)
        self.assertEqual((decoded['action'],decoded['batch'],decoded['slots'],decoded['amounts']),(3,8,[0,1],[1,7]))
        wallets=dict(self.mall.store.state.wallets)
        result=self.handler.handle_request(0x3e80,SPLIT)
        self.assertEqual(fixtures.error(result),0)
        self.assertEqual((self.total(fixtures.BOX),self.total(45002601),self.total(45002701)),(0,1,7))
        self.assertEqual(struct.unpack_from('>iiB',result[-2],12),(fixtures.BOX,8,1))
        receipt=list(self.mall.store.state.receipts.values())[-1]['lines']
        self.assertEqual([(r['pack_count'],r['quantity']) for r in receipt],[(1,1),(1,7)])
        self.assertEqual(self.mall.store.state.wallets,wallets);self.assertEqual(self.mall.consume(),0)
        event=self.events[-1][1]
        self.assertEqual(event['consumed'],8);self.assertEqual(event['remaining'],0)
        self.assertEqual([s['quantity'] for s in event['selections']],[1,7])
        self.assertEqual([r['count'] for r in event['rewards']],[1,7])
        state=copy.deepcopy(self.mall.store.state);saved=self.mall.store.path.read_bytes()
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,SPLIT)),0)
        loaded=self.attach();handler=self.handler_for(loaded)
        retry=handler.handle_request(0x3e80,SPLIT)
        self.assertEqual(struct.unpack_from('>iiB',retry[-2],12),(fixtures.BOX,8,1))
        self.assertEqual(loaded.store.state,state);self.assertEqual(loaded.store.path.read_bytes(),saved)
    def test_exact_51_byte_eight_of_one_choice(self):
        self.assertEqual(len(SINGLE),51);decoded=decode_use(SINGLE)
        self.assertEqual((decoded['batch'],decoded['slots'],decoded['amounts']),(8,[0],[8]))
        result=self.handler.handle_request(0x3e80,SINGLE)
        self.assertEqual(fixtures.error(result),0)
        self.assertEqual((self.total(fixtures.BOX),self.total(45002601),self.total(45002701)),(0,8,0))
        self.assertEqual(list(self.mall.store.state.receipts.values())[-1]['lines'][0]['quantity'],8)
        self.assertEqual(self.attach().store.state,self.mall.store.state)
    def test_zero_placeholder_and_remaining_source_are_exact(self):
        self.mall.items.bag.items[(2,0)]=NormalItem(fixtures.BOX,5,9,0,flags=1);self.mall.persist()
        packet=self.packet(batch=8,indices=(0,1),amounts=(0,8))
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,packet)),0)
        self.assertEqual((self.total(fixtures.BOX),self.total(45002601),self.total(45002701)),(1,0,8))
        self.assertEqual(len(list(self.mall.store.state.receipts.values())[-1]['lines']),1)
    def test_original_batch_max_and_owned_stack_limit_are_enforced(self):
        self.handler.catalog['items'][str(fixtures.BOX)]['batch_max']=7;self.stable_reject(SINGLE)
        self.handler.catalog['items'][str(fixtures.BOX)]['batch_max']=999
        self.mall.items.bag.items[(2,0)]=NormalItem(fixtures.BOX,5,7,0,flags=1);self.stable_reject(SINGLE)
    def test_invalid_sum_duplicate_out_of_range_and_action7_or8_rejected(self):
        packets=[self.packet(tick=1,batch=8,indices=(0,1),amounts=(1,6)),
                 self.packet(tick=2,batch=8,indices=(0,1),amounts=(1,8)),
                 self.packet(tick=3,batch=8,indices=(0,0),amounts=(1,7)),
                 self.packet(tick=4,batch=8,indices=(0,2),amounts=(8,0)),
                 self.packet(tick=5,batch=8,indices=(),amounts=()),
                 self.packet(tick=6,batch=8,indices=(0,),amounts=(0,)),
                 self.packet(tick=7,action=7,batch=8,indices=(0,),amounts=(8,)),
                 self.packet(tick=8,action=8,batch=8,indices=(0,),amounts=(8,))]
        for packet in packets:
            with self.subTest(packet=packet.hex()):self.stable_reject(packet)
    def test_full_bag_split_partial_delivery_rolls_back_source_and_all_rewards(self):
        # Consuming all eight boxes frees one cell, but two distinct rewards
        # need two cells. Neither the first delivered line nor source may stick.
        self.mall.items.bag.items={(2,i):NormalItem(2002018,100+i,9999,i) for i in range(32) if i!=0}
        self.mall.items.bag.items[(2,0)]=NormalItem(fixtures.BOX,5,8,0,flags=1)
        self.stable_reject(SPLIT)
    def test_disk_failure_never_changes_live_or_persisted_batch(self):
        saved=self.mall.store.path.read_bytes();state=copy.deepcopy(self.mall.store.state);live=dict(self.mall.items.bag.items)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            io_failed = self.handler.handle_request(0x3e80,SPLIT)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.mall.store.state,state);self.assertEqual(self.mall.items.bag.items,live)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertFalse(any(e=='gift_opened' for e,_ in self.events))
    def test_second_delivery_failure_is_atomic_and_retry_can_succeed(self):
        original=self.mall.store._deliver;calls=[];before=self.mall.store.path.read_bytes()
        def failing(state,offer,quantity,*,fragment_reward=None):
            calls.append(quantity)
            if len(calls)==2:raise PurchaseError('injected second delivery failure')
            return original(state,offer,quantity,fragment_reward=fragment_reward)
        with patch.object(self.mall.store,'_deliver',side_effect=failing):
            self.assertLess(fixtures.error(self.handler.handle_request(0x3e80,SPLIT)),0)
        self.assertEqual(calls,[1,7]);self.assertEqual(before,self.mall.store.path.read_bytes());self.assertEqual(self.total(fixtures.BOX),8)
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,SPLIT)),0)
        self.assertEqual((self.total(45002601),self.total(45002701)),(1,7))
    def test_pack_count_remains_native_and_receipt_quantity_carries_box_count(self):
        choice=self.handler.catalog['items'][str(fixtures.BOX)]['choices'][0]
        choice['grants'][0]['count']=3
        self.assertEqual(fixtures.error(self.handler.handle_request(0x3e80,SINGLE)),0)
        self.assertEqual(self.total(45002601),24)
        line=list(self.mall.store.state.receipts.values())[-1]['lines'][0]
        self.assertEqual((line['pack_count'],line['quantity']),(3,8))
    def test_reward_line_limit_rejects_complete_plan_without_source_consumption(self):
        self.handler.catalog['items'][str(fixtures.BOX)]['choices'][0]['grants']*=MAX_LINES+1
        self.stable_reject(SINGLE)

def load_tests(loader,standard_tests,pattern):
    return unittest.TestSuite(SelectBatchTests(name) for name in SelectBatchTests.__dict__ if name.startswith('test_'))

if __name__=='__main__':unittest.main()
