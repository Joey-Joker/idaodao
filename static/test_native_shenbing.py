"""Real resource quotes, pure native packets and temporary-only role saves."""
from pathlib import Path
import copy,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from native_purchase_store import PurchaseStore,ItemPolicy,Offer
from native_items import NormalItem,EquipmentItem,build_update,response
from money_protocol import build_money_sync
from shenbing_state import default_progress,result_from_packet,MAX_HISTORY
from shenbing_protocol import build_activate_response
from native_shenbing_rewards import ShenbingRewards

ACTOR=0x1000000001234
ROLE=dict(actor_id=ACTOR,level=110,career=0)
MATERIAL=1082001
POLICIES={MATERIAL:ItemPolicy('normal',9999,allowed_flags=(0,1)),
          100:ItemPolicy('normal',9999),200:ItemPolicy('equipment',1,500)}
WALLETS=dict(points=111,bound_points=222,score=333,silver=100000,bound_silver=30000,
             tiankui=444,shenbing_soul=100)


def req(mid,value,*,tick=1,actor=ACTOR):
    return struct.pack('>IIIIQIi',32,mid,0,tick,actor,mid,value)


def error(packet):return struct.unpack_from('>i',packet,12)[0]


class TestMall:
    def __init__(self,path,*,wallets=None,items=(),policies=None):
        self.actor=ACTOR;self.restore_count=0
        self.store=PurchaseStore(path,ACTOR,POLICIES if policies is None else policies,initial_items=items,
            initial_equipped=[EquipmentItem(200,99,0,500,container=1)],
            initial_wallets=WALLETS if wallets is None else wallets,
            wall_clock=lambda:1000.,mono_clock=lambda:100.)
        self._restore()
    def _restore(self):
        self.live_items=copy.deepcopy(self.store.state.items)
        self.live_powers=copy.deepcopy(self.store.state.powers);self.restore_count+=1
    def snapshot(self):return build_update(self.store.state.items)
    def snapshot_packets(self):return [self.snapshot()]
    def money(self):
        values=[0]*38
        for key,index in (('silver',0),('bound_silver',1),('bound_points',2),('score',3),('shenbing_soul',13)):
            values[index]=self.store.state.wallets.get(key,0)
        return build_money_sync(self.actor,values)


class ShenbingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=ShenbingCatalog()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'role.mall.json';self.events=[]
    def tearDown(self):self.temp.cleanup()
    def emit(self,event,**values):self.events.append((event,values))
    def handler(self,*,mall=None,**kwargs):
        mall=mall or TestMall(self.path,items=[NormalItem(MATERIAL,10,12,0),NormalItem(MATERIAL,11,6,1,flags=1),NormalItem(100,12,9,2)])
        return Shenbing(mall,ROLE,'session',self.emit,catalog=self.catalog,wall_clock=lambda:1000.,**kwargs)
    def activate(self,handler):
        packets=handler.handle_request(0x76c1,req(0x76c1,1))
        self.assertEqual(error(packets[3]),0)
        return packets

    def test_initial_lists_inactive_chapters_as_wire_zero_without_granting_them(self):
        from shenbing_protocol import build_shenbing_data,ShenbingState,ZhiliaoState
        h=self.handler();self.activate(h)
        expected=build_shenbing_data(ACTOR,[ShenbingState(1,0,tuple(
            ZhiliaoState(zid,0) for zid in self.catalog.shenbing[1]['m_nZhiliaoIdArray']))])
        self.assertEqual(h.initial(),expected)
        self.assertEqual(h.mall.store.state.shenbing['rows'][1]['zhiliao'],{})

    def test_real_activation_then_chapter_costs_commit_once_and_keep_bag_identity(self):
        handler=self.handler();mall=handler.mall;before=copy.deepcopy(mall.store.state)
        quote=self.catalog.quote(ROLE,default_progress(),dict(action='activate_shenbing',value=1),1000.)
        self.assertEqual(quote['costs'],dict(silver_total=0,shenbing_soul=15))
        with patch.object(mall.store,'_commit',wraps=mall.store._commit) as commit:self.activate(handler);self.assertEqual(commit.call_count,1)
        quote=self.catalog.quote(ROLE,mall.store.state.shenbing,dict(action='levelup_zhiliao',value=101),1000.)
        self.assertEqual(quote['costs'],dict(silver_total=50000,shenbing_soul=5))
        self.assertEqual(quote['materials'],[dict(template_id=MATERIAL,count=10)])
        with patch.object(mall.store,'_commit',wraps=mall.store._commit) as commit:
            packets=handler.handle_request(0x76c7,req(0x76c7,101,tick=2));self.assertEqual(commit.call_count,1)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3e82,0x6cd,0x76c9,0x76c8])
        self.assertEqual(error(packets[3]),0)
        self.assertEqual(mall.store.state.wallets,dict(WALLETS,bound_silver=0,silver=80000,shenbing_soul=80))
        self.assertEqual(sorted(mall.store.state.items,key=lambda i:i.position),[NormalItem(MATERIAL,10,8,0),NormalItem(100,12,9,2)])
        self.assertEqual(mall.store.state.equipped,before.equipped)
        self.assertEqual(mall.store.state.powers,before.powers)
        self.assertEqual(mall.store.state.shenbing['rows'][1]['zhiliao'],{101:dict(level=1,timestamp=0)})
        self.assertEqual(len(mall.store.state.shenbing_history),2)

    def test_retry_after_restart_replays_ack_and_current_snapshot_without_recharging(self):
        handler=self.handler();self.activate(handler)
        request=req(0x76c7,101,tick=2);packets=handler.handle_request(0x76c7,request)
        # A later unrelated grant must appear in the absolute retry snapshot.
        handler.mall.store.purchase(Offer('later',100,1,'points',1),1,'shopping')
        raw=self.path.read_bytes();restarted=self.handler()
        with patch.object(restarted.catalog,'quote',side_effect=AssertionError('quote on retry')):
            retried=restarted.handle_request(0x76c7,request)
        self.assertEqual(retried[3],packets[3]);self.assertEqual(retried[0],restarted.mall.snapshot())
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(restarted.initial(),retried[2])
        self.assertEqual(len(restarted.mall.store.state.shenbing_history),2)

    def test_different_full_header_is_not_deduplicated_as_previous_command(self):
        handler=self.handler();self.activate(handler);raw=self.path.read_bytes()
        repeated_action=handler.handle_request(0x76c1,req(0x76c1,1,tick=99))
        self.assertNotEqual(error(repeated_action[0]),0)
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(len(handler.mall.store.state.shenbing_history),1)

    def test_insufficient_soul_and_silver_do_not_write_or_change_live_state(self):
        for currency,amount,action,value in [('shenbing_soul',14,0x76c1,1),('silver',0,0x76c7,101)]:
            with self.subTest(currency=currency):
                self.path.unlink(missing_ok=True)
                wallets=dict(WALLETS,**{currency:amount})
                if action==0x76c7:wallets['bound_silver']=49999
                handler=self.handler(mall=TestMall(self.path,wallets=wallets))
                if action==0x76c7:self.activate(handler)
                handler.mall.store.commit_inventory(handler.mall.store.state.items,handler.mall.store.state.powers,{})
                before=handler.mall.store.state;raw=self.path.read_bytes();live=copy.deepcopy(handler.mall.live_items)
                packets=handler.handle_request(action,req(action,value,tick=3))
                self.assertNotEqual(error(packets[0]),0);self.assertIs(handler.mall.store.state,before)
                self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(handler.mall.live_items,live)

    def test_insufficient_or_extended_material_does_not_keep_partial_deductions(self):
        for items in ([],[NormalItem(MATERIAL,10,9,0)],
                      [NormalItem(MATERIAL,10,100,0,subtype=1)]):
            with self.subTest(items=items):
                self.path.unlink(missing_ok=True)
                handler=self.handler(mall=TestMall(self.path,items=items));self.activate(handler)
                before=handler.mall.store.state;raw=self.path.read_bytes()
                packets=handler.handle_request(0x76c7,req(0x76c7,101,tick=3))
                self.assertNotEqual(error(packets[0]),0)
                self.assertIs(handler.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(handler.mall.live_items,before.items)

    def test_replace_failure_keeps_old_file_state_live_resources_and_callbacks(self):
        changed=[];handler=self.handler(on_change=lambda p:changed.append(p))
        self.activate(handler);changed.clear()
        before=handler.mall.store.state;raw=self.path.read_bytes();restores=handler.mall.restore_count
        with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):handler.handle_request(0x76c7,req(0x76c7,101,tick=3))
        self.assertIs(handler.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(handler.mall.restore_count,restores);self.assertEqual(changed,[])

    def test_missing_soul_wallet_is_initialized_once_without_resetting_other_features(self):
        wallets=dict(WALLETS);wallets.pop('shenbing_soul');mall=TestMall(self.path,wallets=wallets)
        proposed=copy.deepcopy(mall.store.state);proposed.gm_history={'gm':dict(command={'a':[1]},result={'nested':{'x':True}})}
        proposed.fashion_owned={123:0};mall.store._commit(proposed);before=copy.deepcopy(mall.store.state)
        with patch.object(mall.store,'_commit',wraps=mall.store._commit) as commit:
            self.handler(mall=mall);self.handler(mall=mall);self.assertEqual(commit.call_count,1)
        self.assertEqual(mall.store.state.wallets,dict(wallets,shenbing_soul=0))
        for field in ('items','equipped','powers','fashion_owned','gm_history','receipts'):
            self.assertEqual(getattr(mall.store.state,field),getattr(before,field))

    def test_callbacks_prepare_before_commit_apply_after_commit_and_failure_still_success(self):
        calls=[];holder={}
        def prepare(progress):
            self.assertFalse(holder['handler'].mall.store.state.shenbing['rows'])
            calls.append('prepare');progress['rows'][1]['zhuhun']=1
            return {'test':1},{0:(999,1000),1:(300,500)}
        def post(profile):
            calls.append('post');self.assertEqual(profile,{'test':1})
            self.assertIn(1,holder['handler'].mall.store.state.shenbing['rows'])
            raise RuntimeError('UI sync failed')
        def change(progress):
            calls.append('change');progress['rows'].clear()
            return [response(0x123,b'')]
        holder['handler']=self.handler(prepare_profile=prepare,post_commit=post,on_change=change)
        packets=self.activate(holder['handler'])
        self.assertEqual(calls,['prepare','post','change']);self.assertEqual(packets[-1],response(0x123,b''))
        state=holder['handler'].mall.store.state
        self.assertEqual(state.powers,{0:(999,1000),1:(300,500)})
        self.assertEqual(state.shenbing['rows'][1]['zhuhun'],0)
        self.assertTrue(any(name=='shenbing_sync_callback_error' for name,_ in self.events))

    def test_unsupported_features_invalid_owner_and_role_requirement_never_succeed(self):
        handler=self.handler();handler.mall.store.commit_inventory(handler.mall.store.state.items,handler.mall.store.state.powers,{})
        before=handler.mall.store.state;raw=self.path.read_bytes()
        for mid,value in ((0x76ca,1),(0x76cc,1),(0x76c1,999999)):
            packets=handler.handle_request(mid,req(mid,value));self.assertNotEqual(error(packets[0]),0)
        self.assertEqual(handler.handle_request(0x76c1,req(0x76c1,1,actor=ACTOR+1)),[])
        self.assertEqual(handler.handle_request(0x76c1,req(0x76c3,101)),[])
        self.assertIsNone(handler.handle_request(0x123,b''))
        self.assertIs(handler.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)

    def test_history_capacity_rejects_without_discarding_paid_receipts(self):
        handler=self.handler();proposed=copy.deepcopy(handler.mall.store.state)
        command=dict(action='activate_shenbing',value=1)
        entry=dict(command=command,result=result_from_packet(command,build_activate_response(1,error=0)))
        proposed.shenbing_history={str(i):copy.deepcopy(entry) for i in range(MAX_HISTORY)}
        handler.mall.store._commit(proposed);before=handler.mall.store.state;raw=self.path.read_bytes()
        packets=handler.handle_request(0x76c1,req(0x76c1,1))
        self.assertNotEqual(error(packets[0]),0);self.assertIs(handler.mall.store.state,before)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_unverified_fx_upgrade_row_rejects_before_charging(self):
        for sid in (13,):
            with self.subTest(shenbing=sid):
                self.path.unlink(missing_ok=True);handler=self.handler()
                handler.catalog=ShenbingCatalog(copy.deepcopy(self.catalog.data))
                handler.catalog.levels[(13,16)]['m_nFxItemId']=1088014
                proposed=copy.deepcopy(handler.mall.store.state)
                proposed.shenbing['rows'][sid]=dict(level=15,zhuhun=0,zhiliao={
                    zid:dict(level=16,timestamp=0) for zid in self.catalog.shenbing[sid]['m_nZhiliaoIdArray']})
                handler.mall.store._commit(proposed);handler.mall._restore()
                request=dict(action='levelup_shenbing',value=sid)
                plan=self.catalog.quote(ROLE,proposed.shenbing,request,1000.)
                self.assertTrue(plan['granted_flags']['m_nFxItemId'])
                before=handler.mall.store.state;raw=self.path.read_bytes()
                with patch.object(handler,'_charge',side_effect=AssertionError('charge before reward support')):
                    packets=handler.handle_request(0x76c5,req(0x76c5,sid,tick=3))
                self.assertNotEqual(error(packets[0]),0);self.assertIs(handler.mall.store.state,before)
                self.assertEqual(self.path.read_bytes(),raw);self.assertFalse(before.shenbing_history)
                self.assertIn('Unverified ShenBing FX contract',self.events[-1][1]['reason'])

    def test_upgrade_preserves_other_feature_state_and_independent_receipt_ledgers(self):
        from fashion_protocol import build_set_wire
        handler=self.handler();store=handler.mall.store
        store.purchase(Offer('mall-gift-or-market',100,1,'points',1),1,'other-feature')
        proposed=copy.deepcopy(store.state)
        proposed.fashion_owned={201:0};proposed.fashion_sets={3:build_set_wire().hex()};proposed.fashion_active=3
        proposed.gm_history={'gm-v2':dict(command={'action':'grant_batch','items':[{'template_id':100,'count':1}]},
            result={'nested':{'wallets':dict(proposed.wallets),'details':[True,1,'keep']}})}
        proposed.ready_at={2220250:105.};proposed.powers={0:(120,280),1:(250,500)}
        store._commit(proposed);handler.mall._restore();before=copy.deepcopy(store.state)
        self.activate(handler)
        restored=self.handler().mall.store.state
        for field in ('items','equipped','fashion_owned','fashion_sets','fashion_active','gm_history','receipts','ready_at','powers','next_guid'):
            self.assertEqual(getattr(restored,field),getattr(before,field))
        self.assertEqual(restored.wallets,dict(before.wallets,shenbing_soul=before.wallets['shenbing_soul']-15))

    def reward_handler(self,*,items=None,policies=None,**kwargs):
        policies=policies or dict(POLICIES)|{1082002:ItemPolicy('normal',9999,allowed_flags=(0,1)),
                                          6100193:ItemPolicy('equipment',1,0,allowed_flags=(0,1))}
        mall=TestMall(self.path,items=[NormalItem(1082002,700,5,0)] if items is None else items,policies=policies)
        handler=self.handler(mall=mall,**kwargs);proposed=copy.deepcopy(mall.store.state)
        proposed.shenbing['rows'][1]=dict(level=15,zhuhun=0,zhiliao={
            zid:dict(level=16,timestamp=0) for zid in self.catalog.shenbing[1]['m_nZhiliaoIdArray']})
        mall.store._commit(proposed);mall._restore();return handler

    def test_real_reward_catalog_has48_exact_bound_permanent_equipment_grants(self):
        rewards=ShenbingRewards()
        self.assertEqual(len(rewards.rows),48)
        for key in rewards.rows:
            grants=rewards.quote(int(key));self.assertEqual(len(grants),1)
            grant=grants[0];self.assertEqual((grant['count'],grant['flags']),(1,1))
            self.assertEqual(rewards.items[str(grant['template_id'])]['kind'],'equipment')
        self.assertEqual(rewards.quote(41013),[dict(template_id=6100193,count=1,flags=1)])

    def test_real_reward_upgrade_charges_and_grants_in_one_commit_then_replays_without_duplicate(self):
        handler=self.reward_handler();store=handler.mall.store;before=copy.deepcopy(store.state)
        with patch.object(store,'_commit',wraps=store._commit) as commit:
            packets=handler.handle_request(0x76c5,req(0x76c5,1,tick=16));self.assertEqual(commit.call_count,1)
        self.assertEqual(error(packets[3]),0);self.assertEqual(store.state.shenbing['rows'][1]['level'],16)
        self.assertEqual(store.state.wallets,before.wallets)
        self.assertEqual(store.state.items,[EquipmentItem(6100193,before.next_guid,0,0,flags=1)])
        self.assertEqual(len(store.state.shenbing_history),1)
        raw=self.path.read_bytes();restarted=self.handler(mall=TestMall(self.path,policies=store.policies))
        with patch.object(restarted.catalog,'quote',side_effect=AssertionError('quote replay')):
            repeated=restarted.handle_request(0x76c5,req(0x76c5,1,tick=16))
        self.assertEqual(repeated[3],packets[3]);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(restarted.mall.store.state.items,store.state.items)
        self.assertEqual(self.events[-1][1]['rewards'],[dict(template_id=6100193,count=1,flags=1)])

    def test_reward_full_bag_and_mismatched_template_roll_back_material_cost_and_progress(self):
        full=[NormalItem(1082002,700,6,0)]+[NormalItem(100,800+i,1,i) for i in range(1,32)]
        correct=dict(POLICIES)|{1082002:ItemPolicy('normal',9999,allowed_flags=(0,1)),
                               6100193:ItemPolicy('equipment',1,0,allowed_flags=(0,1))}
        for reason,items,policies in [('full',full,correct),('wrong-kind',None,dict(correct)|{6100193:ItemPolicy('normal',99,allowed_flags=(0,1))}),
                                     ('missing-template',None,{k:v for k,v in correct.items() if k!=6100193})]:
            with self.subTest(reason=reason):
                self.path.unlink(missing_ok=True);handler=self.reward_handler(items=items,policies=policies)
                before=handler.mall.store.state;raw=self.path.read_bytes();live=copy.deepcopy(handler.mall.live_items)
                packets=handler.handle_request(0x76c5,req(0x76c5,1,tick=16))
                self.assertNotEqual(error(packets[0]),0);self.assertIs(handler.mall.store.state,before)
                self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(handler.mall.live_items,live)
                self.assertFalse(before.shenbing_history)

    def test_reward_upgrade_replace_failure_and_profile_rejection_do_not_charge_or_grant(self):
        from native_purchase_store import PurchaseError
        for stage in ('replace','prepare'):
            with self.subTest(stage=stage):
                self.path.unlink(missing_ok=True)
                kwargs={'prepare_profile':lambda progress:(_ for _ in ()).throw(PurchaseError('unsupported combat passive'))} if stage=='prepare' else {}
                handler=self.reward_handler(**kwargs);before=handler.mall.store.state;raw=self.path.read_bytes()
                if stage=='replace':
                    with patch('native_purchase_store.os.replace',side_effect=OSError('blocked')):
                        with self.assertRaises(OSError):handler.handle_request(0x76c5,req(0x76c5,1,tick=16))
                else:
                    packets=handler.handle_request(0x76c5,req(0x76c5,1,tick=16));self.assertNotEqual(error(packets[0]),0)
                self.assertIs(handler.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(handler.mall.live_items,before.items);self.assertFalse(before.shenbing_history)


if __name__=='__main__':unittest.main()
