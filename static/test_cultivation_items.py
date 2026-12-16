"""Actual original-book/gem item requests through the shared transaction path."""
from pathlib import Path
import copy,struct,sys,tempfile,unittest
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_items import NormalItem,Inventory
from native_item_effects import ItemEffects
from native_mall_catalog import MallCatalog
from native_mall import Mall
from native_cultivation import Cultivation
from cultivation_adapters import adapters
from native_growth_profile import lingshi_power,compose_profile
from career_profiles import load_profiles

ACTOR=281475032260659
def use(position,flow=1):
    body=b'\x03'+struct.pack('>BHB',2,position,0)+bytes(4)+struct.pack('>HHHi',0,0,0,3)
    return struct.pack('>IIQQI',28+len(body),0x3e80,flow,ACTOR,0x3e80)+body

class CultivationItemTests(unittest.TestCase):
    def test_condition_manager_initializes_once_before_meridian_eligibility_refresh(self):
        mids=lambda packets:[int.from_bytes(p[4:8],'big') for p in packets]
        first=mids(self.engine.initial());again=mids(self.engine.initial())
        self.assertLess(first.index(0x1d6b),first.index(0x4589))
        self.assertLess(first.index(0x4589),first.index(0x1d79))
        self.assertNotIn(0x1d6b,again)
        self.assertNotIn(0x1d6b,mids(self.engine._sync('jingmai')))
        after_first=copy.deepcopy(self.mall.store.state)
        self.assertEqual(after_first.achievements['login_days'],1)
        self.assertEqual(self.mall.store.state,after_first)
        self.engine.begin_client_login()
        self.assertIn(0x1d6b,mids(self.engine.initial()))
        self.assertEqual(self.mall.store.state,after_first)
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        effect=ItemEffects(ACTOR,powers={0:(100,280),1:(100,500)})
        sources=[NormalItem(6304,88,1,0,flags=1),NormalItem(6304,89,1,1),NormalItem(110101,90,1,2),NormalItem(140101,91,1,3),NormalItem(45000101,92,1,4,flags=1),NormalItem(3333001,93,3,5,flags=1)]
        items=SimpleNamespace(actor=ACTOR,bag=Inventory(sources,(),effect),equipment=(),save_path=self.root/'legacy.json',transfers=SimpleNamespace(stack_limits={}))
        self.mall=Mall(items,'test',lambda *a,**kw:None,catalog=self.catalog)
        self.role=dict(actor_id=ACTOR,name='测试',level=130,career=5)
        self.engine=Cultivation(self.mall,self.role,'real-item-nonce',lambda *a,**kw:None,adapters=adapters(),lingshi_power=lambda ids:lingshi_power(load_profiles(130)[5],ids))
    def tearDown(self):self.temp.cleanup()
    def test_clicked_book_consumed_once_and_duplicates_do_not_consume_another_stack(self):
        request=use(0);packets=self.engine.handle_request(0x3e80,request)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x459a for p in packets))
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['id'],501)
        self.assertNotIn(88,{i.guid for i in self.mall.store.state.items});self.assertIn(89,{i.guid for i in self.mall.store.state.items})
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x3e80,request)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        denied=self.engine.handle_request(0x3e80,use(1,2))
        result=next(p for p in denied if int.from_bytes(p[4:8],'big')==0x3e81)
        self.assertNotEqual(struct.unpack_from('>i',result,13)[0],0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_gem_conversion_then_exact_stone_mother_cultivation(self):
        self.engine.handle_request(0x3e80,use(2,3))
        gem=self.mall.store.state.cultivation['jingmai']['gems'][0]
        self.assertEqual((gem['group'],gem['level'],gem['exp']),(10101,1,600))
        #45A7 target16,gemCount16,itemCount16,itemSlot16,itemCount16.
        body=struct.pack('>HHHHH',0,0,1,3,1)
        request=struct.pack('>IIQQI',28+len(body),0x45a7,4,ACTOR,0x45a7)+body
        packets=self.engine.handle_request(0x45a7,request)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x45a8 for p in packets))
        gem=self.mall.store.state.cultivation['jingmai']['gems'][0]
        self.assertEqual((gem['level'],gem['exp']),(2,1600))
        self.assertNotIn(91,{i.guid for i in self.mall.store.state.items})
    def test_meridian_slot_unlock_then_gem_place_is_saved_and_keeps_heart_slots(self):
        state=copy.deepcopy(self.mall.store.state)
        state.cultivation['jingmai']={'nodes':[dict(channel=3,position=0,level=1)],'unlocked_locks':[200],'unlocked_slots':[1]}
        state.cultivation['xinfa']={'unlocked_slots':[1]}
        self.mall.store._commit(state)
        before=copy.deepcopy(self.mall.store.state)
        def request(mid,body,flow):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body
        raw=request(0x458a,struct.pack('>i',245),31)
        replies=self.engine.handle_request(0x458a,raw)
        ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x458b)
        self.assertEqual(struct.unpack_from('>ii',ack,12),(0,245))
        self.assertEqual(self.mall.store.state.cultivation['jingmai']['unlocked_locks'],[200,245])
        self.assertEqual(self.mall.store.state.cultivation['xinfa'],before.cultivation['xinfa'])
        self.assertEqual(self.mall.store.state.wallets,before.wallets)
        self.assertEqual(self.mall.store.state.items,before.items)
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x458a,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.engine.handle_request(0x3e80,use(2,32))
        placed=self.engine.handle_request(0x458e,request(0x458e,struct.pack('>BHBB',0,0,3,1),33))
        mids=[int.from_bytes(p[4:8],'big') for p in placed]
        self.assertNotIn(0x4589,mids) # Preserve native old/new attachment comparison.
        self.assertLess(mids.index(0x4598),mids.index(0x458f))
        self.assertEqual(placed[mids.index(0x4598)][-4:],bytes(4))
        gem=self.mall.store.state.cultivation['jingmai']['gems'][0]
        self.assertEqual(gem['attachments'][0],[3,1])
        from native_purchase_store import PurchaseStore
        loaded=PurchaseStore(self.mall.store.path,ACTOR,self.catalog.policies).state
        self.assertEqual(loaded.cultivation,self.mall.store.state.cultivation)
        for name in ('shenbing','equipped','fashion_owned','fashion_sets','receipts'):
            self.assertEqual(getattr(loaded,name),getattr(before,name))
    def test_current_heart_breakthrough_uses_full_nodes_without_legacy_level_gate(self):
        self.engine.handle_request(0x3e80,use(0,20))
        state=copy.deepcopy(self.mall.store.state);state.wallets['xiuwei']=100000;self.mall.store._commit(state)
        import native_xinfa
        initial_exp=self.mall.store.state.cultivation['xinfa']['bag']['0']['exp']
        self.engine.execute('xinfa',dict(mid=0x459d,position=0,exp=1),b'ordinary-upgrade',native_xinfa.quote)
        self.assertNotEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['exp'],initial_exp)
        self.assertNotIn('21087',self.mall.store.state.achievements.get('counters',{}))
        for node in (0,2,6,4,8):
            command=dict(action='upgrade',type=1,channel=0,position=node,cost_bag=0,cost_position=0,mid=0x458c)
            self.engine.execute('xinfa',command,('node'+str(node)).encode(),native_xinfa.quote)
        self.assertNotIn('21087',self.mall.store.state.achievements.get('counters',{}))
        self.engine.execute('xinfa',dict(mid=0x45af,position=0,slot=0,source=0),b'attach',native_xinfa.quote)
        wallet=self.mall.store.state.wallets['xiuwei']
        row=self.mall.store.state.cultivation['xinfa']['bag']['0']
        self.assertEqual((row['level'],row['exp']),(0,1))
        before=compose_profile(load_profiles(130)[5],self.mall.store.state)
        raw=struct.pack('>IIQQI',30,0x45a1,21,ACTOR,0x45a1)+struct.pack('>H',0)
        before_failure=copy.deepcopy(self.mall.store.state);saved=self.mall.store.path.read_bytes()
        from unittest.mock import patch
        with patch.object(self.mall.store,'_commit',side_effect=OSError('isolated xinfa breakthrough write failure')):
            failed=self.engine.handle_request(0x45a1,raw)
        failure=next(packet for packet in failed if int.from_bytes(packet[4:8],'big')==0x45a2)
        self.assertNotEqual(struct.unpack_from('>i',failure,12)[0],0)
        self.assertEqual(self.mall.store.state,before_failure)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertNotIn('21087',self.mall.store.state.achievements.get('counters',{}))
        packets=self.engine.handle_request(0x45a1,raw)
        ops=[int.from_bytes(packet[4:8],'big') for packet in packets]
        self.assertNotIn(0x45ac,ops) # Full INFO would erase the old cycle before the delta.
        self.assertLess(ops.index(0x459a),ops.index(0x45a2))
        notify=packets[ops.index(0x459a)]
        self.assertEqual(struct.unpack_from('>i',notify,len(notify)-4)[0],0) # Update, not new-book acquisition.
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'],1)
        row=self.mall.store.state.cultivation['xinfa']['bag']['0']
        self.assertEqual((row['level'],row['cycle'],row['exp']),(0,1,1))
        self.assertEqual(self.mall.store.state.wallets['xiuwei'],wallet)
        after=compose_profile(load_profiles(130)[5],self.mall.store.state)
        self.assertEqual(after['primary'],before['primary'])
        self.assertEqual(after['fight'],before['fight'])
        from native_achievements import Achievements
        from achievement_protocol import build_requirement_value
        client=SimpleNamespace(active=[None,None,self.mall],scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),role=dict(career=5,level=130),
            profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169},
            social=SimpleNamespace(family_for=lambda actor:None,achievement_family_context=lambda:(0,(False,False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        synced=Achievements(client,lambda *a,**kw:None).sync(force=True)
        self.assertIn(build_requirement_value(21087,1),synced)
        ready=next(packet for packet in synced if int.from_bytes(packet[4:8],'big')==0x1d79)
        count,=struct.unpack_from('>i',ready,12)
        self.assertIn(21087,struct.unpack_from(f'>{count}I',ready,16))
        saved=self.mall.store.path.read_bytes()
        self.engine.handle_request(0x45a1,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'],1)
        from native_purchase_store import PurchaseStore
        loaded=PurchaseStore(self.mall.store.path,ACTOR,self.catalog.policies)
        self.assertEqual(loaded.state.achievements['counters']['21087'],1)
    def test_modern_xinfa_breakthrough_records_original_requirement_once(self):
        from xinfa_catalog import yanxi_rows
        state=copy.deepcopy(self.mall.store.state)
        row=dict(id=1001,source_id=510,source_position=0,cw_ids=[501],cw_efficiency=[1],
                 nx_attrs=[3331],nx_qualities=[3],nx_candidates=[[]],bitmap=[1]*(max(yanxi_rows(1001,1))+1),
                 cycle=1,instance_uid='123')
        state.cultivation['xinfa']=dict(bag={},new_bag={'0':row},pages={},pages_new={},page=0)
        self.mall.store._commit(state)
        raw=struct.pack('>IIQQI',32,0x4574,22,ACTOR,0x4574)+struct.pack('>i',0)
        packets=self.engine.handle_request(0x4574,raw)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['new_bag']['0']['cycle'],2)
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'],1)
        saved=self.mall.store.path.read_bytes()
        self.engine.handle_request(0x4574,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'],1)
    def test_bound_chess_import_consumes_once_and_persists_native_bag(self):
        request=use(4,5);packets=self.engine.handle_request(0x3e80,request)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x19fc for p in packets))
        self.assertEqual(self.mall.store.state.cultivation['jingwei']['bag'],{'101':1})
        self.assertNotIn(92,{i.guid for i in self.mall.store.state.items})
        before=self.mall.store.path.read_bytes();self.engine.handle_request(0x3e80,request)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        profile=compose_profile(load_profiles(130)[5],self.mall.store.state)
        def chess_request(mid,values,flow):
            body=struct.pack('>'+'i'*len(values),*values)
            return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body
        # The original slot table makes top-left defensive, top-middle attack.
        rejected=self.engine.handle_request(0x19ff,chess_request(0x19ff,[1,0,0,0,101,0,0,0],10))
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(struct.unpack_from('>i',rejected[0],12)[0],-120008)
        self.engine.handle_request(0x19ff,chess_request(0x19ff,[1,1,0,0,101,0,0,0],11))
        grown=compose_profile(load_profiles(130)[5],self.mall.store.state)
        self.assertEqual([b-a for a,b in zip(profile['primary'],grown['primary'])],[3,0,0,0,3,0])
        self.assertEqual(self.mall.store.state.cultivation['jingwei']['boards'][0]['slots'][1],101)
        self.engine.handle_request(0x1a01,chess_request(0x1a01,[1,1,0],12))
        restored=compose_profile(load_profiles(130)[5],self.mall.store.state)
        self.assertEqual(restored['primary'],profile['primary'])
        self.assertEqual(self.mall.store.state.cultivation['jingwei']['bag'],{'101':1})
    def test_green_forge_commits_materials_money_extension_and_actual_sid(self):
        state=copy.deepcopy(self.mall.store.state);state.wallets['bound_silver']=250000;self.mall.store._commit(state)
        body=bytes.fromhex('01010000000001')
        request=struct.pack('>IIQQI',35,0x206c,6,ACTOR,0x206c)+body
        packets=self.engine.handle_request(0x206c,request)
        created=[i for i in self.mall.store.state.items if getattr(i,'lingshi',None)]
        self.assertEqual(len(created),1);self.assertGreater(created[0].lingshi['lingli'],0)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],0)
        self.assertNotIn(93,{i.guid for i in self.mall.store.state.items})
        ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x206d)
        self.assertEqual(struct.unpack_from('>iiQ',ack,12),(0,1,created[0].guid))
        self.assertEqual(self.mall.store.state.achievements['counters']['27301'],1)
        before=self.mall.store.path.read_bytes();self.engine.handle_request(0x206c,request)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(self.mall.store.state.achievements['counters']['27301'],1)
        # The native right-click sender equips Lingshi into container52.
        equipbody=b'\x01'+struct.pack('>BHBHHi',2,created[0].position,52,0,1,9)
        equip=struct.pack('>IIQQI',41,0x3e80,7,ACTOR,0x3e80)+equipbody
        replies=self.engine.handle_request(0x3e80,equip)
        worn=next(i for i in self.mall.store.state.equipped if i.guid==created[0].guid)
        self.assertEqual((worn.container,worn.position),(52,0))
        self.assertFalse(any(i.guid==worn.guid for i in self.mall.store.state.items))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x3e82 for p in replies))
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x3e80,equip)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        # Native unload returns the same GUID/ext to a free ordinary bag slot.
        body=b'\x01'+struct.pack('>BHBHHi',52,0,2,created[0].position,1,10)
        remove=struct.pack('>IIQQI',41,0x3e80,8,ACTOR,0x3e80)+body
        self.engine.handle_request(0x3e80,remove)
        returned=next(i for i in self.mall.store.state.items if i.guid==worn.guid)
        self.assertEqual(returned.lingshi,created[0].lingshi)
        self.assertFalse(self.mall.store.state.equipped)

    def test_purple_evolve_records_achievement_in_atomic_transaction(self):
        from unittest.mock import patch
        from native_items import EquipmentItem
        from native_lingshi_catalog import RandomStream,tables
        from native_lingshi_gold import _draw_entries,_ext

        template_id=4020503
        template=next(row for row in tables()['LingshiTable'] if int(row['iItemId'])==template_id)
        state=copy.deepcopy(self.mall.store.state)
        for index,position in enumerate(range(10,14)):
            ext=_ext(template_id,identified=1)
            ext['entries']=_draw_entries(template,RandomStream(f'achievement-evolve-{index}'.encode()),'iDefaultWeight')
            state.items.append(EquipmentItem(template_id,1001+index,position,self.catalog.policies[template_id].durability,flags=1,lingshi=ext))
        self.mall.store._commit(state)
        body=struct.pack('>6i',1,4,10,11,12,13)
        request=struct.pack('>IIQQI',28+len(body),0x206e,71,ACTOR,0x206e)+body
        before=self.mall.store.path.read_bytes()
        with patch.object(self.mall.store,'_commit',side_effect=OSError('isolated evolve disk failure')):
            failed=self.engine.handle_request(0x206e,request)
        error=next(p for p in failed if int.from_bytes(p[4:8],'big')==0x206f)
        self.assertLess(struct.unpack_from('>i',error,12)[0],0)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertNotIn('27304',self.mall.store.state.achievements.get('counters',{}))

        replies=self.engine.handle_request(0x206e,request)
        result=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x206f)
        self.assertEqual(struct.unpack_from('>i',result,12)[0],0)
        self.assertEqual(self.mall.store.state.achievements['counters']['27304'],1)
        self.assertEqual(sum(item.template_id==template_id for item in self.mall.store.state.items),0)
        self.assertEqual(sum(getattr(item,'lingshi',None) is not None for item in self.mall.store.state.items),1)
        saved=self.mall.store.path.read_bytes()
        self.engine.handle_request(0x206e,request)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.mall.store.state.achievements['counters']['27304'],1)

if __name__=='__main__':unittest.main()
