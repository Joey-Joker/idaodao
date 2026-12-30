"""洞见同一临时 Store 的原子提交、重试、重登与失败回滚。"""
import copy,sys,tempfile,unittest
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_items import NormalItem,response,build_update
from native_purchase_store import PurchaseStore,PurchaseError
from native_mall_catalog import MallCatalog
from native_cultivation import Cultivation
import native_canpian as adapter
import xinfa_fragment_item as fragment
from static.equipment_growth import canpian_uniform_candidate as candidate

ACTOR=281475032260659


class CanpianStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'role.json';self.events=[]
        self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.mall=SimpleNamespace(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:response(99,bytes(4)))
        self.mall.snapshot_packets=lambda:[build_update(self.mall.store.state.items)]
        self.role=dict(actor_id=ACTOR,career=5,level=130)
        self.engine=Cultivation(self.mall,self.role,'canpian-same-store',lambda *a,**kw:self.events.append((a,kw)),
            adapters={'xinfa':SimpleNamespace(REQUESTS=adapter.REQUESTS,initial=adapter.initial)},clock=lambda:1000)
        seed=copy.deepcopy(self.store.state)
        seed.cultivation['xinfa']=dict(page_names=['心法一'],page=0,bag={'0':dict(id=401,level=10,cycle=1)},pages={'0':{'0':0}})
        seed.items=[self.item(container=2,position=0)];seed.wallets.update(xiuwei=100000000,bound_silver=100000000)
        self.store._commit(seed)

    def item(self,tid=450021001,container=9,position=0,guid=700):
        return NormalItem(tid,guid,1,position,container=container,flags=1,subtype=13,xinfa_fragment=fragment.initial(tid))

    def execute(self,command,token,quote=adapter.quote):return self.engine.execute('xinfa',command,token,quote)

    def enter(self):self.execute(dict(mid=0x4360,bag_pos=0),b'import')

    def test_same_guid_import_mount_partial_upgrade_reload_and_dedup(self):
        before=copy.deepcopy(self.store.state);self.enter()
        self.assertEqual(self.store.state.items,[]);self.assertEqual(self.store.state.xinfa_fragments[0].guid,700)
        command=dict(mid=0x4362,canpian_pos=0,cont_pos=0);self.execute(command,b'mount')
        self.execute(dict(mid=0x4366,cont_pos=0,xiuwei=100),b'upgrade')
        self.assertEqual(self.store.state.xinfa_fragments[0].xinfa_fragment['exp'],100)
        self.assertEqual(self.store.state.wallets['xiuwei'],before.wallets['xiuwei']-100)
        self.assertEqual(self.store.state.wallets['bound_silver'],before.wallets['bound_silver']-20)
        saved=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        self.execute(dict(mid=0x4366,cont_pos=0,xiuwei=100),b'upgrade',lambda *args:(_ for _ in()).throw(AssertionError('retry must not requote')))
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.store.state,state)
        self.mall.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(self.mall.store.state,state)
        self.execute(dict(mid=0x4366,cont_pos=0,xiuwei=100),b'upgrade',None)
        self.assertEqual(self.path.read_bytes(),saved)

    def test_query_does_not_write_or_insert_default_canpian(self):
        raw=self.path.read_bytes();self.execute(dict(mid=0x435e,reserved=0),b'info')
        self.assertEqual(self.path.read_bytes(),raw);self.assertNotIn('canpian',self.store.state.cultivation['xinfa'])

    def test_insufficient_funds_and_disk_error_preserve_every_original_resource(self):
        self.enter();seed=copy.deepcopy(self.store.state);seed.wallets['bound_silver']=19;self.store._commit(seed)
        old=self.store.state;raw=self.path.read_bytes();command=dict(mid=0x4366,cont_pos=0,xiuwei=100)
        with self.assertRaises(PurchaseError):self.execute(command,b'low-money')
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        seed=copy.deepcopy(old);seed.wallets['bound_silver']=20;self.store._commit(seed)
        old=self.store.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('temporary disk failure')):
            with self.assertRaises(OSError):self.execute(command,b'io-error')
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        self.execute(command,b'io-error');self.assertEqual(self.store.state.wallets['bound_silver'],0)

    def test_recycle_refunds_actual_package_once_and_reloads_after_physical_removal(self):
        self.enter();command=dict(mid=0x436c,positions=[dict(container=9,position=0)])
        before=copy.deepcopy(self.store.state);self.execute(command,b'recycle')
        self.assertEqual(self.store.state.xinfa_fragments,[])
        self.assertEqual([(r.template_id,r.count,r.flags)for r in self.store.state.items],[(18020010,10,1)])
        self.assertEqual(self.store.state.wallets,before.wallets)
        raw=self.path.read_bytes();self.execute(command,b'recycle',None);self.assertEqual(self.path.read_bytes(),raw)
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.store.state)

    def test_full_bag_recycle_rolls_back_deleted_container_and_reward(self):
        self.enter();seed=copy.deepcopy(self.store.state)
        seed.items=[NormalItem(520051,1000+i,1,i)for i in range(seed.bag_slots)];self.store._commit(seed)
        old=self.store.state;raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):self.execute(dict(mid=0x436c,positions=[dict(container=9,position=0)]),b'full')
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)

    def test_explicitly_disabled_random_and_approved_reset_same_store(self):
        seed=copy.deepcopy(self.store.state);seed.items=[NormalItem(450031001,990,1,4,flags=1)]
        item=self.item(450023001);c=adapter._catalog()
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450023001'and r['nLevel']=='5')
        item.xinfa_fragment.update(prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[72]);seed.xinfa_fragments=[item]
        self.store._commit(seed);command=dict(mid=0x4368,cont_pos=0,attr_pos=0,cost_items=[dict(position=4,count=1)])
        old=self.store.state;raw=self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'显式禁用'):self.execute(command,b'reset',lambda *args:adapter.quote(*args,draw=None))
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        def review(role,progress,command,now):return candidate.quote(role,progress,command,now,server_seed=bytes(32))
        self.execute(command,b'reset-review',review)
        self.assertEqual(self.store.state.items,[]);self.assertEqual(self.store.state.wallets['bound_silver'],97000000)
        self.assertEqual(self.store.state.xinfa_fragments[0].xinfa_fragment['sub_attr_ids'],[84])
        raw=self.path.read_bytes();self.execute(command,b'reset-review',None);self.assertEqual(self.path.read_bytes(),raw)

    def test_full_bag_recycling_bag_item_frees_its_real_slot_for_reward(self):
        seed=copy.deepcopy(self.store.state)
        seed.items=[self.item(container=2,position=0),*[NormalItem(520051,1000+i,1,i)for i in range(1,seed.bag_slots)]]
        self.store._commit(seed)
        self.execute(dict(mid=0x436c,positions=[dict(container=2,position=0)]),b'full-bag-source')
        reward=next(r for r in self.store.state.items if r.template_id==18020010)
        self.assertEqual((reward.position,reward.count),(0,10));self.assertEqual(len(self.store.state.items),seed.bag_slots)
        self.assertNotIn(700,[r.guid for r in self.store.state.items])

    def test_explicitly_disabled_random_unlock_never_charges_or_writes_receipt(self):
        self.enter();c=adapter._catalog()
        amount=sum(int(c['levels'][('ITEM_QUALITY_3',n)]['nExpLimit'])for n in range(1,5))
        old=self.store.state;raw=self.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'显式禁用'):
            self.execute(dict(mid=0x4366,cont_pos=0,xiuwei=amount),b'random-unlock',lambda *args:adapter.quote(*args,draw=None))
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)

    def test_stale_expected_transfer_rejects_without_overwriting_new_item(self):
        command=dict(mid=0x4360,bag_pos=0)
        old_plan=adapter.quote(dict(inventory=[asdict(r)for r in self.store.state.items],xinfa_fragments=[]),
            self.store.state.cultivation['xinfa'],command,1000)
        seed=copy.deepcopy(self.store.state);seed.items=[self.item(container=2,position=0,guid=901)];self.store._commit(seed)
        old=self.store.state;raw=self.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError,'source inventory changed'):
            self.execute(command,b'stale-plan',lambda *args:old_plan)
        self.assertIs(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)

    def test_recycling_saved_other_page_reference_clears_it_atomically_and_reloads(self):
        self.enter();seed=copy.deepcopy(self.store.state)
        seed.cultivation['xinfa'].update(page_names=['心法一','心法二'],canpian=dict(pages=[[-1]*10,[0]+[-1]*9],teji_unlock_fail_times=0))
        self.store._commit(seed)
        self.execute(dict(mid=0x436c,positions=[dict(container=9,position=0)]),b'other-page')
        self.assertEqual(self.store.state.cultivation['xinfa']['canpian']['pages'],[[-1]*10,[-1]*10])
        self.assertEqual(self.store.state.xinfa_fragments,[])
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.store.state)

    def test_production_random_upgrade_and_replay_reload_never_draw_again(self):
        seed=copy.deepcopy(self.store.state);seed.items=[];seed.xinfa_fragments=[self.item(450023001)]
        self.store._commit(seed);command=dict(mid=0x4366,cont_pos=0,xiuwei=75000000)
        self.execute(command,b'approved-full-upgrade')
        self.assertEqual(self.store.state.wallets['xiuwei'],25000000)
        self.assertEqual(self.store.state.wallets['bound_silver'],14310000)
        payload=self.store.state.xinfa_fragments[0].xinfa_fragment
        self.assertEqual(len(payload['sub_attr_ids']),4);self.assertEqual(len(payload['teji_attr_ids']),1)
        raw=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        with patch('canpian_random_policy.Draw.__call__',side_effect=AssertionError('replay must not draw')):
            self.execute(command,b'approved-full-upgrade')
            self.mall.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
            self.execute(command,b'approved-full-upgrade')
        self.assertEqual(self.mall.store.state,state);self.assertEqual(self.path.read_bytes(),raw)

    def test_production_reset_replay_cannot_charge_or_reroll(self):
        seed=copy.deepcopy(self.store.state);seed.items=[NormalItem(450031001,990,2,4,flags=1)]
        item=self.item(450023001);c=adapter._catalog()
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450023001'and r['nLevel']=='5')
        item.xinfa_fragment.update(prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[72]);seed.xinfa_fragments=[item]
        self.store._commit(seed);command=dict(mid=0x4368,cont_pos=0,attr_pos=0,cost_items=[dict(position=4,count=1)])
        self.execute(command,b'approved-reset')
        self.assertEqual(self.store.state.items[0].count,1)
        self.assertEqual(self.store.state.wallets['bound_silver'],97000000)
        raw=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        with patch('canpian_random_policy.Draw.__call__',side_effect=AssertionError('replay must not draw')):
            self.execute(command,b'approved-reset')
        self.assertEqual(self.store.state,state);self.assertEqual(self.path.read_bytes(),raw)


if __name__=='__main__':unittest.main()
