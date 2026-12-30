"""Native self-choice requests against temporary durable inventory, never saves."""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem,decode_use
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

ACTOR=281475032260659
ROLE=dict(actor_id=ACTOR,name='select-test',career=5,level=130)
BOX=45110005
DATE_BOX=3000789

def request(tick=1,slot=7,actor=ACTOR,action=3,batch=1,reward=0,indices=(0,),amounts=(1,),container=2,callback=99):
    assert len(indices)==len(amounts)
    body=struct.pack('>BBHBIHHH',action,container,slot,0,0,batch,reward,len(indices))
    body+=struct.pack('>'+str(len(indices))+'H',*indices)+struct.pack('>'+str(len(amounts))+'H',*amounts)
    body+=struct.pack('>i',callback)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,actor,0x3e80)+body

def error(packets):return struct.unpack_from('>i',packets[-1],13)[0]
def op(packet):return int.from_bytes(packet[4:8],'big')

class NativeSelectGiftsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog();cls.rules=load_catalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.now=[100.];self.events=[]
        self.mall=self.attach([NormalItem(BOX,5,3,7,flags=1)]);self.handler=self.handler_for(self.mall)
    def tearDown(self):self.tmp.cleanup()
    def attach(self,initial=()):
        effect=SimpleNamespace(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.now[0])
        bag=SimpleNamespace(items={(i.container,i.position):i for i in initial},effect_handler=effect)
        items=SimpleNamespace(actor=ACTOR,save_path=self.root/'role.json',bag=bag,transfers=SimpleNamespace(stack_limits={}))
        factory=lambda *a,**kw:PurchaseStore(*a,**kw,wall_clock=lambda:1700000000.+self.now[0])
        with patch('native_mall.PurchaseStore',side_effect=factory):
            return Mall(items,'select-session',lambda *a,**kw:None,catalog=self.catalog)
    def handler_for(self,mall):
        return Gifts(mall,dict(ROLE),'select-session',lambda event,**kw:self.events.append((event,kw)),
                     catalog=copy.deepcopy(self.rules),clock=lambda:self.now[0])
    def total(self,tid):return sum(i.count for i in self.mall.store.state.items if i.template_id==tid)
    def stable_reject(self,packet):
        self.mall.persist();state=copy.deepcopy(self.mall.store.state);before=self.mall.store.path.read_bytes()
        result=self.handler.handle_request(0x3e80,packet)
        self.assertLess(error(result),0);self.assertEqual(state,self.mall.store.state)
        self.assertEqual(before,self.mall.store.path.read_bytes());return result
    def test_real_box_both_zero_based_options_persist(self):
        for tick,index,target in ((1,0,45002601),(2,1,45002701)):
            self.now[0]+=1
            result=self.handler.handle_request(0x3e80,request(tick,indices=(index,)))
            self.assertEqual(error(result),0);self.assertEqual([op(p) for p in result], [0x6f5,0x3e82,0x3e84,0x3e81])
            self.assertEqual(self.total(target),1)
            self.assertTrue(all(i.flags==1 for i in self.mall.store.state.items if i.template_id==target))
            self.assertEqual(struct.unpack_from('>iiB',result[-2],12),(BOX,1,1))
        restored=self.attach().store.state
        self.assertEqual(sum(i.count for i in restored.items if i.template_id==BOX),1)
        self.assertEqual({i.template_id for i in restored.items},{BOX,45002601,45002701})
        self.assertEqual(self.events[-1][1]['selected_index'],1)
    def test_empty_arrays_do_not_silently_award_first(self):
        self.stable_reject(request(indices=(),amounts=()))
    def test_zero_placeholders_are_allowed_and_do_not_award(self):
        result=self.handler.handle_request(0x3e80,request(indices=(0,1),amounts=(0,1)))
        self.assertEqual(error(result),0);self.assertEqual(self.total(45002601),0);self.assertEqual(self.total(45002701),1)
    def test_invalid_index_even_zero_placeholder_is_rejected(self):
        self.stable_reject(request(indices=(0,2),amounts=(1,0)))
    def test_duplicate_indices_and_zero_or_multiple_selection_rejected(self):
        for tick,indices,amounts in ((1,(0,0),(1,0)),(2,(0,1),(0,0)),(3,(0,1),(1,1)),(4,(0,),(2,))):
            with self.subTest(tick=tick):self.stable_reject(request(tick,indices=indices,amounts=amounts))
    def test_conflicting_old_reward_field_is_rejected(self):
        self.stable_reject(request(reward=1))
    def test_action7_action8_or_mismatched_batch_rejected(self):
        for tick,action,batch in ((1,7,1),(2,8,1),(3,3,2)):
            with self.subTest(action=action,batch=batch):self.stable_reject(request(tick,action=action,batch=batch))
    def test_batch_zero_single_selection_is_compatible(self):
        self.assertEqual(error(self.handler.handle_request(0x3e80,request(batch=0))),0)
        self.assertEqual(self.total(BOX),2)
    def test_original_level_gate_retained(self):
        self.handler.role['level']=129;self.stable_reject(request())
    def test_original_cooldown_gate_retained(self):
        self.handler.handle_request(0x3e80,request())
        self.stable_reject(request(2,indices=(1,)))
        self.now[0]+=.201
        self.assertEqual(error(self.handler.handle_request(0x3e80,request(2,indices=(1,)))),0)
    def test_duplicate_after_consumption_and_reopen_does_not_grant_again(self):
        self.mall.items.bag.items={(2,7):NormalItem(BOX,5,1,7,flags=1)};self.mall.persist()
        packet=request(indices=(1,));self.handler.handle_request(0x3e80,packet)
        before=self.mall.store.path.read_bytes();first=copy.deepcopy(self.mall.store.state)
        repeated=self.handler.handle_request(0x3e80,packet)
        self.assertEqual(error(repeated),0);self.assertEqual(self.mall.store.state,first)
        self.assertEqual(before,self.mall.store.path.read_bytes())
        loaded=self.attach();handler=self.handler_for(loaded);result=handler.handle_request(0x3e80,packet)
        self.assertEqual(error(result),0);self.assertEqual(loaded.store.state,first)
        self.assertEqual(struct.unpack_from('>iiB',result[-2],12),(BOX,1,1))
    def test_distinct_sequence_can_choose_different_option(self):
        first=request();self.handler.handle_request(0x3e80,first);self.now[0]+=1
        self.handler.handle_request(0x3e80,request(2,indices=(1,)))
        self.assertEqual((self.total(BOX),self.total(45002601),self.total(45002701)),(1,1,1))
    def test_retry_sends_current_snapshot_after_inventory_move(self):
        packet=request();self.handler.handle_request(0x3e80,packet)
        reward=next(i for i in self.mall.store.state.items if i.template_id==45002601)
        from dataclasses import replace
        del self.mall.items.bag.items[(2,reward.position)]
        self.mall.items.bag.items[(2,20)]=replace(reward,position=20);self.mall.persist()
        before=self.mall.store.path.read_bytes();result=self.handler.handle_request(0x3e80,packet)
        self.assertEqual(result[:-2],self.mall.snapshot_packets());self.assertEqual(before,self.mall.store.path.read_bytes())
    def test_explicit_reward_binding_does_not_inherit_box_bind(self):
        rule=self.handler.catalog['items'][str(BOX)]
        rule['choices'][0]['grants'][0].update(bound=False,binding=0)
        self.handler.handle_request(0x3e80,request())
        self.assertEqual(next(i for i in self.mall.store.state.items if i.template_id==45002601).flags,0)
    def test_disk_failure_keeps_source_rewards_wallet_and_receipts(self):
        self.mall.persist();before=self.mall.store.path.read_bytes();state=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            io_failed = self.handler.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(before,self.mall.store.path.read_bytes());self.assertEqual(state,self.mall.store.state)
        self.assertEqual(self.mall.items.bag.items[(2,7)].count,3)
        self.assertFalse(any(event=='gift_opened' for event,_ in self.events))
    def test_full_bag_never_consumes_stack_or_partially_delivers(self):
        from original_bag_layout import ORDINARY_SLOTS
        rows=[NormalItem(2002018,100+i,9999,i) for i in range(ORDINARY_SLOTS) if i!=7]
        self.mall.items.bag.items={(2,i.position):i for i in [*rows,NormalItem(BOX,5,2,7,flags=1)]}
        self.stable_reject(request())
    def test_multiple_reward_lines_commit_together_or_not_at_all(self):
        from original_bag_layout import ORDINARY_SLOTS
        self.handler.catalog['items'][str(BOX)]['choices'][0]['grants'].append(
            dict(template_id=45002701,count=1,bound=True,binding=0))
        rows=[NormalItem(2002018,100+i,9999,i) for i in range(ORDINARY_SLOTS) if i!=7]
        self.mall.items.bag.items={(2,i.position):i for i in [*rows,NormalItem(BOX,5,1,7,flags=1)]}
        self.stable_reject(request())
    def test_wallet_and_mall_consumption_unchanged(self):
        before=dict(self.mall.store.state.wallets);consumed=self.mall.consume()
        self.handler.handle_request(0x3e80,request())
        self.assertEqual(self.mall.store.state.wallets,before);self.assertEqual(self.mall.consume(),consumed)
    def test_legacy_nonmulti_uses_zero_based_reward_field(self):
        self.handler.catalog['items'][str(BOX)]['multi_select']=0
        self.assertEqual(error(self.handler.handle_request(0x3e80,request(reward=1,indices=(),amounts=()))),0)
        self.assertEqual((self.total(45002601),self.total(45002701)),(0,1))
    def test_foreign_actor_and_oversize_arrays_fail_before_state_change(self):
        with self.assertRaisesRegex(ValueError,'foreign'):self.handler.handle_request(0x3e80,request(actor=ACTOR+1))
        with self.assertRaisesRegex(ValueError,'array count'):self.handler.handle_request(0x3e80,request(indices=tuple(range(21)),amounts=(1,)+(0,)*20))
        self.assertEqual(self.total(BOX),3)
    def test_default_catalog_removed_supported_self_choice_from_unsupported(self):
        self.assertEqual(self.rules['items'][str(BOX)]['mode'],'native_select')
        self.assertNotIn(str(BOX),self.rules['unsupported'])
        self.assertEqual(len([r for r in self.rules['items'].values() if r.get('mode')=='native_select']),438)

    def test_DATE_selection_allows_unset_deadline_and_obeys_explicit_deadline(self):
        row=self.rules['items'][str(DATE_BOX)]
        self.assertEqual(row['date_cutoff_policy'],'explicit_instance_deadline_or_unset_local')
        date_output=self.rules['items']['18040608']
        self.assertEqual(date_output['date_cutoff_policy'],
                         'explicit_instance_deadline_or_unset_local')
        self.mall=self.attach([NormalItem(18040608,5,1,7,flags=1)])
        self.handler=self.handler_for(self.mall)
        target=date_output['choices'][0]['grants'][0]['template_id']
        result=self.handler.handle_request(0x3e80,request(tick=1))
        self.assertEqual(error(result),0)
        granted=next(i for i in self.mall.store.state.items if i.template_id==target)
        self.assertEqual((granted.expire_time,granted.expire_duration),(0,0))
        with tempfile.TemporaryDirectory() as expired_root:
            self.root=Path(expired_root)
            self.mall=self.attach([NormalItem(DATE_BOX,5,1,7,flags=1,expire_time=1699999999)])
            self.handler=self.handler_for(self.mall)
            self.stable_reject(request(tick=2))
        with tempfile.TemporaryDirectory() as live_root:
            self.root=Path(live_root)
            self.mall=self.attach([NormalItem(DATE_BOX,5,1,7,flags=1,expire_time=1700000200)])
            self.handler=self.handler_for(self.mall)
            result=self.handler.handle_request(0x3e80,request(tick=3))
            self.assertEqual(error(result),0)
            self.assertFalse(any(i.template_id==DATE_BOX for i in self.mall.store.state.items))

    def test_every_supported_original_choice_opens_reloads_and_retries(self):
        from collections import Counter
        rules={key:row for key,row in self.rules['items'].items() if row.get('mode')=='native_select'}
        self.assertEqual(len(rules),438)
        checked=0
        for key,row in rules.items():
            for choice in row['choices']:
                with self.subTest(template_id=key,index=choice['index']),tempfile.TemporaryDirectory() as tmp:
                    self.root=Path(tmp)
                    mall=self.attach([NormalItem(row['id'],5,1,7,flags=1)])
                    role=dict(ROLE,level=max(1,row['min_level']))
                    handler=Gifts(mall,role,'select-session',lambda *a,**kw:None,
                        catalog={'items':{key:row},'unsupported':{}},clock=lambda:100.)
                    handler.randbelow=lambda n:self.fail('self-choice must not draw')
                    packet=request(indices=(choice['index'],))
                    result=handler.handle_request(0x3e80,packet)
                    self.assertEqual(error(result),0)
                    expected=Counter()
                    for grant in choice['grants']:expected[(grant['template_id'],int(grant['bound']))]+=grant['count']
                    actual=Counter()
                    for item in mall.store.state.items:actual[(item.template_id,item.flags)]+=getattr(item,'count',1)
                    self.assertEqual(actual,expected)
                    saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                    loaded=self.attach();self.assertEqual(loaded.store.state,state)
                    retry=Gifts(loaded,role,'select-session',lambda *a,**kw:None,
                        catalog={'items':{key:row},'unsupported':{}},clock=lambda:100.)
                    self.assertEqual(error(retry.handle_request(0x3e80,packet)),0)
                    self.assertEqual(saved,loaded.store.path.read_bytes())
                    self.assertEqual(loaded.store.state,state)
                    self.assertEqual(loaded.consume(),0)
                    checked+=1
        self.assertGreater(checked,1000)

if __name__=='__main__':unittest.main()
