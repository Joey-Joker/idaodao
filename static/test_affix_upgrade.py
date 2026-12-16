"""完整原词缀升级链：品质计分、原费用、真实新产物及失败不扣款。"""
from pathlib import Path
from unittest.mock import patch
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_affix_assembly as base
from native_items import NormalItem
from native_cultivation import Cultivation
import native_affix as affix
import affix_protocol as p
from affix_catalog import resources

ROOT=Path(__file__).resolve().parents[1]


def request(position=7,donors=((8,1),),*,tick=1,actor=base.fixtures.ACTOR,bag=2):
    body=struct.pack('>iii',bag,position,len(donors))+b''.join(struct.pack('>ii',*r)for r in donors)
    return base.request(0x45db,body,tick=tick,actor=actor)
def error(packets):return struct.unpack_from('>i',packets[-1],20)[0]


class UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):base.AffixTests.setUpClass();cls.data=resources()
    def setUp(self):
        self.case=base.AffixTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def attach(self,tid=500011020,*,name='role',donor_tid=530000001,donor_count=1,source_flags=0):
        mall,engine=self.case.attach(tid,1,name=name,flags=source_flags)
        if not mall.store.state.cultivation_history:
            state=copy.deepcopy(mall.store.state);state.items.append(NormalItem(donor_tid,6,donor_count,8,flags=1))
            fee=self.data['items'][str(tid)]['iCostMoney'];state.wallets.update(bound_silver=fee+7,silver=33)
            mall.store._commit(state);mall._restore()
        return mall,engine
    def test_original_quality_field_and_complete_472_output_policies(self):
        from additional_attributes import rows
        self.assertEqual(len(self.data['items']),3166);self.assertEqual(self.data['quality_scores'][530000001],200)
        self.assertEqual(self.data['quality_scores'][1801608],20)
        for key,row in self.data['items'].items():
            raw=bytes.fromhex(rows()[row['iAffixAttrId']]['raw'])
            self.assertEqual(self.data['quality_scores'][int(key)],struct.unpack_from('<i',raw,36)[0])
            if row['OutputItem']:self.assertIn(str(row['OutputItem']),self.data['items'])
        policy=json.loads((ROOT/'static/affix/2c0ffc0eb77f4df09ddf92e2c8b497b7_upgrade_item_policies.json').read_bytes())
        self.assertEqual(len(policy['item_policies']),472);self.assertFalse(policy['missing_items'])
        self.assertTrue(all(r['binding']==1 for r in policy['item_policies'].values()))
    def test_native_upgrade_cost_list_identity_and_corrupt_counts(self):
        packet=request(donors=((8,2),(9,3)))
        self.assertEqual(packet[28:],bytes.fromhex('00000002000000070000000200000008000000020000000900000003'))
        command=p.decode_request(packet,base.fixtures.ACTOR)
        self.assertEqual(command['donors'],[dict(position=8,count=2),dict(position=9,count=3)])
        self.assertEqual(p.upgrade_result(2,7)[12:],bytes.fromhex('000000020000000700000000'))
        for body in(packet[:-1],packet+b'\0',request(donors=((8,1),(8,1))),request(donors=((8,0),)),request(donors=tuple((i,1)for i in range(21)))):
            with self.subTest(length=len(body)),self.assertRaises(ValueError):p.decode_request(body,base.fixtures.ACTOR)
        with self.assertRaises(ValueError):p.decode_request(packet,base.fixtures.ACTOR+1)
    def test_every_991_recipe_either_commits_exact_original_output_or_preserves_original_unmet_gate(self):
        successes=refusals=0
        for key,row in self.data['items'].items():
            if not row['OutputItem']:continue
            with self.subTest(item=key):
                amount=min(row['iCondMaxItemNum'],(row['iCondQuality']+199)//200)
                mall,engine=self.attach(int(key),name=key,donor_count=amount)
                before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes();packet=request(donors=((8,amount),))
                reply=engine.handle_request(0x45db,packet)
                if amount*200<row['iCondQuality']:
                    refusals+=1;self.assertLess(error(reply),0);self.assertEqual(mall.store.path.read_bytes(),saved);continue
                successes+=1;self.assertEqual(error(reply),0);self.assertEqual(mall.store.state.wallets['bound_silver'],7)
                self.assertEqual(mall.store.state.wallets['silver'],33)
                self.assertEqual(mall.store.state.cultivation['affix'],before.cultivation['affix'])
                self.assertEqual(len(mall.store.state.items),1);output=mall.store.state.items[0]
                self.assertEqual((output.template_id,output.count,output.flags),(row['OutputItem'],1,1))
                cold,engine=self.case.attach(int(key),1,name=key);self.assertEqual(cold.store.state,mall.store.state)
                saved=cold.store.path.read_bytes();self.assertEqual(error(engine.handle_request(0x45db,packet)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)
                target=self.data['items'][str(output.template_id)];equip=target['AllowEquipPosArray'][0];slot=target['AllowPosArray'][0]
                reply=engine.handle_request(0x45dd,base.load(output.position,equip,slot,tick=2))
                self.assertEqual(base.error(reply),0);self.assertEqual(base.snapshot(reply)[1][equip][slot],output.template_id)
                self.assertEqual(base.error(engine.handle_request(0x45e3,base.unload(equip,slot,tick=3))),0)
        self.assertEqual((successes,refusals),(967,24))
    def test_fragment_and_plain_card_donors_use_exact_quality_not_item_level_or_grade(self):
        for donor,quantity in((1801608,1),(500011030,4)):
            mall,engine=self.attach(name=str(donor),donor_tid=donor,donor_count=quantity)
            before=copy.deepcopy(mall.store.state)
            self.assertEqual(error(engine.handle_request(0x45db,request(donors=((8,quantity),)))),0)
            self.assertEqual([i.template_id for i in mall.store.state.items],[500011030])
            self.assertEqual(mall.store.state.wallets['bound_silver'],before.wallets['bound_silver']-100000)
        mall,engine=self.attach(500011010,name='low-quality',donor_tid=500010010,donor_count=6)
        saved=mall.store.path.read_bytes();self.assertLess(error(engine.handle_request(0x45db,request(donors=((8,6),)))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_silver_fallback_30_unit_cap_and_6_donor_slots_are_real_business_bounds(self):
        row=next(r for r in self.data['items'].values()if r['OutputItem']and r['iCondMaxItemNum']==30)
        mall,engine=self.attach(row['ItemId'],name='30',donor_count=30)
        state=copy.deepcopy(mall.store.state);state.wallets.update(bound_silver=17,silver=row['iCostMoney']-17+9)
        mall.store._commit(state);mall._restore()
        self.assertEqual(error(engine.handle_request(0x45db,request(donors=((8,30),)))),0)
        self.assertEqual((mall.store.state.wallets['bound_silver'],mall.store.state.wallets['silver']),(0,9))
        mall,engine=self.attach(name='slots',donor_count=7);state=copy.deepcopy(mall.store.state)
        state.items=[i for i in state.items if i.position!=8]
        state.items.extend(NormalItem(530000001,100+i,1,8+i,flags=1)for i in range(7));mall.store._commit(state);mall._restore()
        saved=mall.store.path.read_bytes();self.assertLess(error(engine.handle_request(0x45db,request(donors=tuple((8+i,1)for i in range(7))))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_full_bag_disk_no_money_self_donor_and_over_cap_never_consume(self):
        for problem in('bag','disk','money','self','cap'):
            mall,engine=self.attach(name=problem,donor_count=8);state=copy.deepcopy(mall.store.state)
            source=next(i for i in state.items if i.position==7);state.items.remove(source)
            state.items.append(NormalItem(source.template_id,source.guid,2,7))
            if problem=='bag':state.items.extend(NormalItem(2002018,100+i,9999,i)for i in range(32)if i not in(7,8))
            if problem=='money':state.wallets.update(bound_silver=0,silver=99999)
            mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes();before=copy.deepcopy(state)
            packet=request(donors=((7,1),)if problem=='self'else((8,7),)if problem=='cap'else((8,1),))
            if problem=='disk':
                with patch('native_purchase_store.os.replace',side_effect=OSError('disk blocked')):
                    with self.assertRaises(OSError):engine.handle_request(0x45db,packet)
            else:self.assertLess(error(engine.handle_request(0x45db,packet)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,before)
    def test_all_24_highest_native_gated_outputs_remain_wearable_if_already_owned(self):
        targets={r['OutputItem']for r in self.data['items'].values()if r['OutputItem']and r['iCondQuality']>200*r['iCondMaxItemNum']}
        self.assertEqual(len(targets),24)
        for tid in targets:
            mall,engine=self.case.attach(tid,1,name='terminal'+str(tid))
            row=self.data['items'][str(tid)];part=row['AllowEquipPosArray'][0];slot=row['AllowPosArray'][0]
            self.assertEqual(base.error(engine.handle_request(0x45dd,base.load(7,part,slot))),0)
            self.assertEqual(base.error(engine.handle_request(0x45e3,base.unload(part,slot,tick=2))),0)
    def test_coordinator_upgrade_new_card_can_mount_and_updates_real_profile(self):
        import test_career_session_integration as career
        from gm_core import execute
        case=career.CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role);mall=case.session.active[2]
            for tid in(500011010,530000001):execute(mall,dict(action='grant',template_id=tid,count=1,bound=0),hex(tid)[2:].ljust(32,'0'))
            src=next(i for i in mall.store.state.items if i.template_id==500011010);donor=next(i for i in mall.store.state.items if i.template_id==530000001)
            reply=case.session.handle_request(0x45db,request(src.position,((donor.position,1),),actor=role['actor_id']))
            self.assertEqual(error(reply),0);target=next(i for i in mall.store.state.items if i.template_id==500011020)
            before=copy.deepcopy(case.session.profile)
            reply=case.session.handle_request(0x45dd,base.load(target.position,0,1,tick=2,actor=role['actor_id']))
            self.assertEqual(base.error(reply),0);self.assertEqual(case.session.profile['primary_cache'][0]-before['primary_cache'][0],10)
        finally:case.tearDown()
    def test_upgrade_stacked_source_merges_reward_into_existing_bound_stack(self):
        mall,engine=self.attach();state=copy.deepcopy(mall.store.state)
        state.items=[NormalItem(i.template_id,i.guid,2,i.position,flags=i.flags)if i.position==7 else i for i in state.items]
        state.items.append(NormalItem(500011030,33,3,9,flags=1));mall.store._commit(state);mall._restore()
        reply=engine.handle_request(0x45db,request());self.assertEqual(error(reply),0)
        self.assertEqual([(i.guid,i.count)for i in mall.store.state.items if i.template_id==500011030],[(33,4)])
        self.assertEqual(next(i.count for i in mall.store.state.items if i.position==7),1)
        saved=mall.store.path.read_bytes();self.assertEqual(error(engine.handle_request(0x45db,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_full_104_slot_role_copy_upgrade_and_cold_reload_preserve_other_progress(self):
        from dataclasses import asdict
        path=self.case.case.root/'full.mall.json';path.write_bytes((ROOT/'role_inventory_281475032260659.mall.json').read_bytes())
        mall,engine=self.case.attach(name='full');state=copy.deepcopy(mall.store.state)
        self.assertEqual(state.bag_slots,104);self.assertEqual(len(state.installed_bags),4)
        used={i.position for i in state.items};slots=[i for i in range(104)if i not in used][:2]
        for tid,slot in zip((500011020,530000001),slots):
            state.items.append(NormalItem(tid,state.next_guid,1,slot));state.next_guid+=1
        state.wallets['bound_silver']=state.wallets.get('bound_silver',0)+100000
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        reply=engine.handle_request(0x45db,request(slots[0],((slots[1],1),)));self.assertEqual(error(reply),0)
        after=copy.deepcopy(mall.store.state);self.assertEqual(after.wallets['bound_silver'],before.wallets['bound_silver']-100000)
        def quantities(items):
            from collections import Counter
            result=Counter()
            for i in items:result[i.template_id,i.flags]+=getattr(i,'count',1)
            return result
        expected=quantities(before.items);expected[500011020,0]-=1;expected[530000001,0]-=1;expected[500011030,1]+=1
        self.assertEqual(quantities(after.items),+expected)
        cold,_=self.case.attach(name='full')
        self.assertEqual({i.guid:asdict(i)for i in cold.store.state.items},{i.guid:asdict(i)for i in after.items})
        self.assertEqual(cold.store.state.cultivation_history,after.cultivation_history)
        after.items=before.items;after.wallets=before.wallets;after.next_guid=before.next_guid
        after.cultivation_history=before.cultivation_history;self.assertEqual(after,before)
    def test_late_old_upgrade_retry_keeps_newer_upgrade_mount_and_reused_source_slot(self):
        mall,engine=self.attach(500011010,name='late',donor_count=3)
        state=copy.deepcopy(mall.store.state);state.wallets['bound_silver']=100007
        mall.store._commit(state);mall._restore();first=request()
        self.assertEqual(error(engine.handle_request(0x45db,first)),0)
        item=next(i for i in mall.store.state.items if i.template_id==500011020)
        self.assertEqual(error(engine.handle_request(0x45db,request(item.position,tick=2))),0)
        item=next(i for i in mall.store.state.items if i.template_id==500011030)
        self.assertEqual(base.error(engine.handle_request(0x45dd,base.load(item.position,0,1,tick=3))),0)
        state=copy.deepcopy(mall.store.state);state.items.append(NormalItem(2002018,999,5,7))
        mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes();before=copy.deepcopy(mall.store.state)
        reply=engine.handle_request(0x45db,first);self.assertEqual(error(reply),0)
        self.assertEqual(base.snapshot(reply)[1][0][1],500011030)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)


if __name__=='__main__':unittest.main()
