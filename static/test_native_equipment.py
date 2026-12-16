"""Actual ordinary equip requests against temporary authoritative saves."""
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
import native_equipment
from native_cultivation import Cultivation
from native_purchase_store import ItemPolicy,VERSION
from native_items import EquipmentItem,NormalItem
from career_profiles import load_profiles
from native_growth_profile import compose_profile

class EquipmentTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall
        for tid,dur in ((6003084,1800),(6003083,1800),(6005040,1500),(6006040,1500),(6004040,1500),(6008102,2000),(6701001,1000),(6702001,1000)):
            self.mall.store.policies[tid]=ItemPolicy('equipment',1,dur,allowed_flags=(0,1))
            self.case.catalog.policies[tid]=self.mall.store.policies[tid]
        s=copy.deepcopy(self.mall.store.state)
        s.items.append(EquipmentItem(6003084,999,27,1800,flags=1))
        s.equipped=[EquipmentItem(6701001,901,0,1000,container=1),EquipmentItem(6702001,902,1,1000,container=1)]
        self.mall.store._commit(s);self.mall._restore()
        self.base=load_profiles(130)[5];self.events=[]
        def prepare(progress,*,equipped):
            profile=compose_profile(self.base,self.mall.store.state,cultivation=progress,equipped=equipped)
            from progression_state import scaled_powers
            return profile,scaled_powers(self.mall.store.state.powers,profile)
        self.engine=Cultivation(self.mall,dict(fixtures.ROLE,level=130),'equip-connection',lambda *a,**k:self.events.append((a,k)),
            adapters={'equipment':native_equipment},prepare_profile=prepare)
    def tearDown(self):self.case.tearDown()
    def request(self,src=2,slot=27,dst=1,target=3,count=0,flow=1):
        body=struct.pack('>BBHBHHi',1,src,slot,dst,target,count,0)
        return struct.pack('>IIQQI',28+len(body),0x3e80,flow,self.mall.actor,0x3e80)+body
    def send(self,**kw):return self.engine.handle_request(0x3e80,self.request(**kw))
    def error(self,packets):return struct.unpack_from('>i',packets[-1],13)[0]
    def historical_document(self,version):
        current=json.loads(self.mall.store.path.read_text())
        fields=('schema version actor_id bag_slots saved_at items powers cooldowns wallets receipts next_guid '
                'equipped fashion_owned fashion_sets fashion_active gm_history shenbing shenbing_history '
                'cultivation cultivation_history travel')
        doc={key:current[key] for key in fields.split()}
        doc['version']=version
        excluded={'fusion','zhenpai','affix'}
        if version<12:excluded.add('equipment')
        doc['cultivation']={key:value for key,value in doc['cultivation'].items()
                            if key not in excluded}
        return doc
    def test_expanded_bag_slot49_supports_real_wear_and_unwear_transaction(self):
        from dataclasses import replace
        self.mall.store.policies[9554009]=ItemPolicy('normal',1,allowed_flags=(0,1))
        self.case.catalog.policies[9554009]=self.mall.store.policies[9554009]
        s=copy.deepcopy(self.mall.store.state)
        s.installed_bags=[NormalItem(9554009,8100,1,0,container=3,flags=1)];s.bag_slots=50
        s.items=[replace(i,position=49) if i.guid==999 else i for i in s.items]
        self.mall.store._commit(s);self.mall._restore()
        self.assertEqual(self.error(self.send(slot=49)),0)
        self.assertEqual(next(i.position for i in self.mall.store.state.equipped if i.guid==999),3)
        self.assertEqual(self.error(self.send(src=1,slot=3,dst=2,target=49,flow=2)),0)
        self.assertEqual(next(i.position for i in self.mall.store.state.items if i.guid==999),49)
        loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.bag_slots,50);self.assertEqual(loaded.installed_bags,s.installed_bags)
    def test_real_pve_wear_attributes_retry_and_restart(self):
        before=compose_profile(self.base,self.mall.store.state);wallet=copy.deepcopy(self.mall.store.state.wallets)
        reply=self.send();self.assertEqual(self.error(reply),0)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in reply[-3:]],[0x3e82,0x3e83,0x3e81])
        self.assertEqual(next(i for i in self.mall.store.state.equipped if i.guid==999).position,3)
        after=compose_profile(self.base,self.mall.store.state)
        self.assertNotEqual(before['fight'],after['fight']);self.assertEqual(wallet,self.mall.store.state.wallets)
        raw=self.mall.store.path.read_bytes();self.send();self.assertEqual(raw,self.mall.store.path.read_bytes())
        loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.equipped,self.mall.store.state.equipped)
        self.assertEqual(loaded.cultivation_history,self.mall.store.state.cultivation_history)
    def test_achievement_color_tracks_real_wear_unwear_and_reload(self):
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        row=catalog()['definitions']['716'];role=dict(fixtures.ROLE,level=130)
        self.assertFalse(Conditions(self.mall.store.state,role).eligible(row,0))
        self.assertEqual(self.error(self.send()),0)
        self.assertTrue(Conditions(self.mall.store.state,role).eligible(row,0))
        self.assertTrue(Conditions(self.case.make_mall().store.state,role).eligible(row,0))
        self.assertEqual(self.error(self.send(src=1,slot=3,dst=2,target=27,flow=2)),0)
        self.assertFalse(Conditions(self.mall.store.state,role).eligible(row,0))
    def test_unequip_reverts_attributes_and_preserves_identity(self):
        before=compose_profile(self.base,self.mall.store.state);self.send()
        self.assertEqual(self.error(self.send(src=1,slot=3,dst=2,target=27,flow=2)),0)
        self.assertEqual(compose_profile(self.base,self.mall.store.state)['fight'],before['fight'])
        self.assertEqual(next(i for i in self.mall.store.state.items if i.guid==999),EquipmentItem(6003084,999,27,1800,flags=1))
    def test_full_bag_swap_uses_freed_source_slot(self):
        s=copy.deepcopy(self.mall.store.state);s.equipped.append(EquipmentItem(6003084,998,3,1800,container=1,flags=1))
        used={i.position for i in s.items};s.items.extend(NormalItem(100,2000+i,1,i) for i in range(32) if i not in used)
        self.mall.store._commit(s);self.mall._restore()
        self.assertEqual(self.error(self.send()),0)
        self.assertEqual(len(self.mall.store.state.items),32)
        self.assertEqual(next(i for i in self.mall.store.state.items if i.guid==998).position,27)
        self.assertEqual(next(i for i in self.mall.store.state.equipped if i.guid==999).position,3)
    def test_current_pvp_and_pve_pieces_apply_original_primary_stats_once(self):
        before=compose_profile(self.base,self.mall.store.state)
        s=copy.deepcopy(self.mall.store.state)
        for tid,guid,pos in ((6005040,1002,13),(6006040,1003,23),(6004040,1004,26)):
            s.items.append(EquipmentItem(tid,guid,pos,1500,flags=1))
        self.mall.store._commit(s);self.mall._restore()
        for flow,(src,container,dst) in enumerate(((27,1,3),(13,8,6),(23,8,5),(26,8,4)),40):
            self.assertEqual(self.error(self.send(slot=src,dst=container,target=dst,flow=flow)),0)
        after=compose_profile(self.base,self.mall.store.state)
        self.assertEqual([a-b for a,b in zip(after['primary'],before['primary'])],[11,26,13,13,13,0])
        self.assertEqual(len(self.mall.store.state.equipped),6)
        reloaded=compose_profile(self.base,self.case.make_mall().store.state)
        for key in ('primary','primary_cache','fight','powers','_ratings','deco_ids'):
            self.assertEqual(reloaded[key],after[key])
    def test_current_single_set_piece_can_wear_without_fabricating_set_bonus(self):
        s=copy.deepcopy(self.mall.store.state);s.items.append(EquipmentItem(6008102,1005,29,2000,flags=1))
        self.mall.store._commit(s);self.mall._restore()
        self.assertEqual(self.error(self.send(slot=29,target=8,flow=90)),0)
        profile=compose_profile(self.base,self.mall.store.state)
        self.assertEqual(next(i for i in self.mall.store.state.equipped if i.guid==1005).position,8)
        self.assertFalse(any('equipment_set' in str(row['source_key']) for row in profile['_growth_sources']))
    def test_bad_slot_count_level_and_foreign_actor_do_not_mutate(self):
        saved=self.mall.store.path.read_bytes()
        for kw,code in (({'target':4},-117010),({'slot':32},-117003),({'count':2},-117006),({'target':16},-117010),({'target':20},-117010),({'target':51},-117003)):
            self.assertEqual(self.error(self.send(**kw)),code);self.assertEqual(saved,self.mall.store.path.read_bytes())
        self.engine.role['level']=1
        self.assertEqual(self.error(self.send()),-117013)
        p=bytearray(self.request());p[16:24]=(self.mall.actor+1).to_bytes(8,'big')
        self.assertEqual(self.engine.handle_request(0x3e80,bytes(p)),[]);self.assertEqual(saved,self.mall.store.path.read_bytes())
    def test_io_failure_does_not_publish_success_or_change_live_state(self):
        saved=self.mall.store.path.read_bytes();old=self.mall.store.state
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.send()
        self.assertIs(old,self.mall.store.state);self.assertEqual(saved,self.mall.store.path.read_bytes())
    def test_incompatible_bag_swap_cannot_put_consumable_in_equipment(self):
        self.send();saved=self.mall.store.path.read_bytes()
        self.assertEqual(self.error(self.send(src=1,slot=3,dst=2,target=17,flow=2)),-117008)
        self.assertEqual(saved,self.mall.store.path.read_bytes())
    def test_lingshi_remains_in_independent_container_through_ordinary_wear(self):
        import native_lingshi
        self.engine.adapters['lingshi']=native_lingshi
        policy=ItemPolicy('equipment',1,0,allowed_flags=(0,1))
        self.mall.store.policies[4020501]=policy;self.case.catalog.policies[4020501]=policy
        extension={'main_attr':8102012,'refine':0,'identified':1,'lingli':10,'refining':0,'entries':[{'id':1012,'refine':0},{'id':1022,'refine':0}]}
        s=copy.deepcopy(self.mall.store.state);s.items.append(EquipmentItem(4020501,1200,23,0,flags=1,lingshi=extension))
        self.mall.store._commit(s);self.mall._restore()
        self.assertEqual(self.error(self.send(slot=23,dst=52,target=0,flow=80)),0)
        ling=next(i for i in self.mall.store.state.equipped if i.guid==1200)
        self.assertEqual(ling.container,52);self.assertEqual(ling.lingshi,extension)
        self.assertEqual(self.error(self.send(flow=81)),0)
        self.assertIn(ling,self.mall.store.state.equipped)
        self.assertEqual(self.error(self.send(src=52,slot=0,dst=2,target=23,flow=82)),0)
        self.assertEqual(next(i for i in self.mall.store.state.items if i.guid==1200).lingshi,extension)
    def test_original_binding_and_martial_requirements(self):
        from dataclasses import asdict
        from native_equipment_catalog import EquipmentError
        role=dict(fixtures.ROLE,level=130,inventory=[asdict(EquipmentItem(6003250,500,27,1800))],equipped=[])
        cmd=dict(action=1,source=2,source_slot=27,destination=1,destination_slot=3,count=0,callback=0)
        plan=native_equipment.quote(role,{},cmd,0)
        self.assertEqual(plan['equipment_move']['flags'],{'500':1})
        role['inventory']=[asdict(EquipmentItem(6201001,500,27,1000))]
        with self.assertRaises(EquipmentError) as error:native_equipment.quote(role,{},dict(cmd,destination_slot=0),0)
        self.assertEqual(error.exception.code,-117014)
    def test_equipment_migration_is_readonly_and_preserves_all_prior_state(self):
        doc=self.historical_document(11)
        self.mall.store.path.write_text(json.dumps(doc));raw=self.mall.store.path.read_bytes()
        loaded=self.case.make_mall().store
        self.assertEqual(raw,loaded.path.read_bytes());self.assertEqual(loaded.state.cultivation['equipment'],{})
        loaded._commit(loaded.state);self.assertEqual(json.loads(loaded.path.read_text())['version'],VERSION)
    def sort_request(self,merges=(),swaps=(),flow=20):
        body=struct.pack('>BBI',5,2,len(merges))+b''.join(struct.pack('>HHH',*v) for v in merges)
        body+=struct.pack('>I',len(swaps))+b''.join(struct.pack('>HH',*v) for v in swaps)+bytes(4)
        return struct.pack('>IIQQI',28+len(body),0x3e80,flow,self.mall.actor,0x3e80)+body
    def test_bag_sort_commits_merges_swaps_once_and_retains_equipment(self):
        s=copy.deepcopy(self.mall.store.state);s.items.append(NormalItem(2220250,1001,3,18))
        self.mall.store._commit(s);self.mall._restore();gear=copy.deepcopy(s.equipped)
        raw=self.sort_request(merges=[(18,17,3)],swaps=[(17,31),(27,0)])
        self.assertEqual(self.error(self.engine.handle_request(0x3e80,raw)),0)
        state=self.mall.store.state
        self.assertEqual(next(i for i in state.items if i.position==31).count,7)
        self.assertEqual(next(i for i in state.items if i.position==0).guid,999)
        self.assertEqual(state.equipped,gear)
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x3e80,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.case.make_mall().store.state.items,state.items)
    def test_equipment_sort_into_food_region_never_moves_or_loses_items(self):
        saved=self.mall.store.path.read_bytes()
        reply=self.engine.handle_request(0x3e80,self.sort_request(swaps=[(27,32)]))
        self.assertEqual(self.error(reply),-117003);self.assertEqual(saved,self.mall.store.path.read_bytes())
    def test_real_food_auto_sort_partition_commit_retry_restart_and_disk_failure(self):
        source=next(i for i in self.mall.store.state.items if i.template_id==2220250)
        before=copy.deepcopy(self.mall.store.state);raw=self.sort_request(swaps=[(source.position,32)],flow=801)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            self.assertEqual(self.error(self.engine.handle_request(0x3e80,raw)),-117003)
        self.assertEqual(self.mall.store.state,before)
        self.assertEqual(self.error(self.engine.handle_request(0x3e80,raw)),0)
        moved=next(i for i in self.mall.store.state.items if i.guid==source.guid)
        self.assertEqual(moved.position,32);self.assertEqual(moved.count,source.count)
        self.assertEqual(self.mall.store.state.wallets,before.wallets)
        self.assertEqual(self.mall.store.state.equipped,before.equipped)
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x3e80,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.case.make_mall().store.state.items,self.mall.store.state.items)
    def switch(self,selected,flow=100):
        raw=struct.pack('>IIQQIB',29,0x496,flow,self.mall.actor,0x496,selected)
        return self.engine.handle_request(0x496,raw)
    def seed_pve_pvp_pair(self):
        from native_equipment_catalog import catalog
        dur=catalog().row(6004001)['durability']
        policy=ItemPolicy('equipment',1,dur,allowed_flags=(0,1))
        self.mall.store.policies[6004001]=policy;self.case.catalog.policies[6004001]=policy
        s=copy.deepcopy(self.mall.store.state)
        s.items.extend([EquipmentItem(6004001,1500,24,dur,flags=1),EquipmentItem(6004040,1501,26,1500,flags=1)])
        self.mall.store._commit(s);self.mall._restore()
    def test_pvp_page_wear_switch_fallback_restart_and_appearance(self):
        from role_fashion_projection import project_role_appearance
        self.seed_pve_pvp_pair()
        self.assertEqual(self.error(self.send(slot=24,target=4,flow=101)),0)
        pve=compose_profile(self.base,self.mall.store.state)
        self.assertEqual(self.error(self.send(slot=26,dst=8,target=4,flow=102)),0)
        unchanged=compose_profile(self.base,self.mall.store.state)
        self.assertEqual(unchanged['fight'],pve['fight'])
        reply=self.switch(8,103);self.assertEqual(reply[-1][-5:],bytes(4)+b'\x08')
        pvp=compose_profile(self.base,self.mall.store.state)
        self.assertNotEqual(pvp['fight'],pve['fight'])
        self.assertEqual([(i.container,i.position) for i in self.mall.store.state.equipped if i.position==4],[(1,4),(8,4)])
        loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.cultivation['equipment'],{'active_container':8})
        self.assertEqual(compose_profile(self.base,loaded)['fight'],pvp['fight'])
        projection=project_role_appearance(fixtures.ROLE,loaded)
        self.assertEqual(projection['equipment'][4],6004040)
        self.assertEqual(projection['equipment'][0],6701001) #native empty-slot fallback
        self.assertEqual(native_equipment.initial(self.mall.actor,loaded.cultivation['equipment'])[-1][-1],8)
        self.switch(1,104)
        self.assertEqual(compose_profile(self.base,self.mall.store.state)['fight'],pve['fight'])
        self.assertEqual(self.switch(8,103)[-1][-5:],bytes(4)+b'\x01') #delayed retry cannot undo104
        self.assertEqual(self.mall.store.state.cultivation['equipment']['active_container'],1)
    def test_pvp_wrong_domain_invalid_mode_and_disk_failure_are_atomic(self):
        self.seed_pve_pvp_pair();saved=self.mall.store.path.read_bytes()
        self.assertNotEqual(self.error(self.send(slot=26,dst=1,target=4,flow=110)),0)
        self.assertNotEqual(self.error(self.send(slot=24,dst=8,target=4,flow=111)),0)
        self.assertNotEqual(int.from_bytes(self.switch(2,112)[-1][12:16],'big',signed=True),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            self.assertEqual(self.switch(8,113),[struct.pack('>IIIiB',17,0x497,0x497,-120008,8)])
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.mall.store.state.cultivation['equipment'],{})
    def test_pvp_unequip_and_old_wear_retry_never_restore_stale_gear(self):
        from native_items import build_update
        self.seed_pve_pvp_pair()
        raw=self.request(slot=26,dst=8,target=4,flow=120)
        self.assertEqual(self.error(self.engine.handle_request(0x3e80,raw)),0)
        self.assertEqual(self.error(self.send(src=8,slot=4,dst=2,target=26,flow=121)),0)
        saved=self.mall.store.path.read_bytes();reply=self.engine.handle_request(0x3e80,raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x3e83 for p in reply))
        worn=[i for i in self.mall.store.state.equipped if i.container in (1,8)]
        occupied={(i.container,i.position) for i in worn}
        from native_equipment_catalog import physical_slots
        expected=build_update(worn,clear=[(c,p) for c in (1,8) for p in physical_slots() if (c,p) not in occupied])
        self.assertIn(expected,reply)
        self.assertEqual(next(i for i in self.mall.store.state.items if i.guid==1501).position,26)
    def test_v12_equipment_store_open_is_readonly_and_does_not_drop_other_systems(self):
        doc=self.historical_document(12)
        self.mall.store.path.write_text(json.dumps(doc));saved=self.mall.store.path.read_bytes()
        loaded=self.case.make_mall().store
        self.assertEqual(loaded.path.read_bytes(),saved);self.assertEqual(loaded.state,self.mall.store.state)

if __name__=='__main__':unittest.main()
