"""原词缀单次洗练、保底、确认、重登和失败事务；只使用临时存档。"""
from dataclasses import asdict,replace
from pathlib import Path
from unittest.mock import patch
import copy,hashlib,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_affix_assembly as base
import affix_protocol as p
import native_affix_refine as refine
from affix_refine_catalog import resources
from native_items import NormalItem
from native_purchase_store import PurchaseError,VERSION

ROOT=Path(__file__).resolve().parents[1]


def request(position=7,*,tick=1,actor=base.fixtures.ACTOR,bag=2):
    return base.request(0x4342,struct.pack('>BH',bag,position),tick=tick,actor=actor)


def confirm(position=7,replace=True,*,tick=2):
    return base.request(0x4344,struct.pack('>BHB',2,position,int(replace)),tick=tick)


def result(reply,mid=0x4343):
    return next(packet for packet in reversed(reply)if int.from_bytes(packet[4:8],'big')==mid)


def error(reply,mid=0x4343):return struct.unpack_from('>i',result(reply,mid),12)[0]
def candidate(mall):return next(i for i in mall.store.state.items if getattr(i,'subtype',0)==15)


class Tickets:
    def __init__(self,*values):self.values=iter(values)
    def randrange(self,limit):
        value=next(self.values)
        if not 0<=value<limit:raise AssertionError((value,limit))
        return value


class RefineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):base.AffixTests.setUpClass();cls.data=base.resources();cls.refine=resources()
    def setUp(self):
        self.case=base.AffixTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def attach(self,tid=500010020,count=1,*,name='role',materials=10,luck=0,flags=0):
        mall,engine=self.case.attach(tid,count,name=name,flags=flags)
        if not mall.store.state.cultivation_history:
            state=copy.deepcopy(mall.store.state);row=self.data['items'][str(tid)];stage=self.refine['stages'][row['QualityLv']]
            if materials:state.items.append(NormalItem(stage['material_id'],6,materials,8,flags=1))
            state.cultivation['affix']=dict(slots={},luck={f'{stage["priority"]}:{stage["level"]}':luck})
            mall.store._commit(state);mall._restore()
        return mall,engine
    def test_native_single_confirm_and_five_by_twenty_luck_layout_and_bad_packets(self):
        self.assertEqual(request()[28:].hex(),'020007')
        self.assertEqual(confirm()[28:].hex(),'02000701')
        self.assertEqual(p.decode_request(request(),base.fixtures.ACTOR),dict(action='refine',bag=2,position=7))
        raw=p.refine_result(500010030,0x7000000000000005,{'1:1':5,'2:11':220})
        self.assertEqual(len(raw),428);self.assertEqual(raw[12:28].hex(),'000000001dcd8c2e7000000000000005')
        values=struct.unpack('>100i',raw[28:]);self.assertEqual((values[21],values[51],sum(values)),(5,220,225))
        self.assertEqual(p.confirm_result(True)[12:].hex(),'0000000001')
        self.assertEqual(len(p.luck_result({})),412)
        for raw in(request()[:-1],request()+b'\0',confirm()[:-1],confirm()[:-1]+b'\2'):
            with self.assertRaises(ValueError):p.decode_request(raw,base.fixtures.ACTOR)
        with self.assertRaises(ValueError):p.decode_request(request(),base.fixtures.ACTOR+1)
    def test_original_9_to_1_variant_interval_and_zero_weight_variant_are_real_draws(self):
        for ticket,target in((8,500010010),(9,500010011)):
            mall,engine=self.attach(500010010,name=str(ticket))
            with patch('native_affix_refine.random.Random',return_value=Tickets(0,0,ticket)):
                reply=engine.handle_request(0x4342,request())
            self.assertEqual(error(reply),0);self.assertEqual(candidate(mall).affix_card['reward_tid'],target)
        mall,engine=self.attach(500010030,name='zero')
        with patch('native_affix_refine.random.Random',return_value=Tickets(335,0,9)):
            self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(candidate(mall).affix_card['reward_tid'],500010030)
    def test_unchanged_or_lower_draw_increments_luck_and_improvement_clears_it_before_confirmation(self):
        mall,engine=self.attach(500010030,luck=7)
        with patch('native_affix_refine.random.Random',return_value=Tickets(999,0,9)):
            self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(self.data['items'][str(candidate(mall).affix_card['reward_tid'])]['QualityLv'],4)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:3'],0)
        self.assertEqual(error(engine.handle_request(0x4344,confirm(replace=False)),0x4345),0)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:3'],0)
        self.assertEqual(next(i for i in mall.store.state.items if i.guid==5).template_id,500010030)
        mall,engine=self.attach(500010020,name='lower',luck=4)
        with patch('native_affix_refine.random.Random',return_value=Tickets(0,0,0)):
            self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:2'],5)
    def test_stacked_unbound_source_splits_one_bound_candidate_using_freed_material_slot(self):
        mall,engine=self.attach(count=2,materials=1)
        state=copy.deepcopy(mall.store.state);used={i.position for i in state.items}
        state.items.extend(NormalItem(2002018,1000+i,1,i)for i in range(32)if i not in used)
        mall.store._commit(state);mall._restore();before=copy.deepcopy(state.wallets)
        self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        active=candidate(mall);old=next(i for i in mall.store.state.items if i.guid==5)
        self.assertEqual((old.count,old.flags,old.subtype),(1,0,0))
        self.assertEqual((active.count,active.flags,active.position),(1,1,8))
        self.assertNotEqual(active.guid,old.guid);self.assertEqual(active.affix_card['cost_tid'],150241)
        self.assertFalse(any(i.template_id==150241 for i in mall.store.state.items))
        self.assertEqual(len(mall.store.state.items),32);self.assertEqual(mall.store.state.wallets,before)
    def test_full_bag_without_a_freed_slot_and_missing_material_preserve_file_and_state(self):
        for tid,amount in(('full',2),('empty',0)):
            mall,engine=self.attach(count=2,name=tid,materials=amount)
            state=copy.deepcopy(mall.store.state);used={i.position for i in state.items}
            state.items.extend(NormalItem(2002018,1000+i,1,i)for i in range(32)if i not in used)
            mall.store._commit(state);mall._restore();before=copy.deepcopy(state);raw=mall.store.path.read_bytes()
            self.assertLess(error(engine.handle_request(0x4342,request())),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),raw)
    def test_grade10_only_accumulates_then_next_full_luck_draw_guarantees_one_higher(self):
        mall,engine=self.attach(500010100,materials=2,luck=199)
        reply=engine.handle_request(0x4342,request());self.assertEqual(error(reply),0)
        self.assertEqual(struct.unpack_from('>i',result(reply),16)[0],0)
        self.assertFalse(any(getattr(i,'subtype',0)==15 for i in mall.store.state.items))
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['2:10'],200)
        self.assertEqual(error(engine.handle_request(0x4342,request(tick=2))),0)
        self.assertEqual(self.data['items'][str(candidate(mall).affix_card['reward_tid'])]['QualityLv'],11)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['2:10'],0)
        self.assertFalse(any(i.template_id==150242 for i in mall.store.state.items))
    def test_actor_level_filters_candidates_and_prevents_luck_without_original_level(self):
        mall,engine=self.attach(500010040)
        engine.role['level']=80
        with patch('native_affix_refine.random.Random',return_value=Tickets(0,0,9)):
            self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(self.data['items'][str(candidate(mall).affix_card['reward_tid'])]['QualityLv'],3)
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:4'],0)
        mall,engine=self.attach(500010030,name='gated',luck=40);engine.role['level']=80
        raw=mall.store.path.read_bytes();self.assertLess(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),raw)
    def test_pending_cold_login_query_retry_and_confirmation_preserve_exact_guid(self):
        mall,engine=self.attach();engine.initial();packet=request();self.assertEqual(error(engine.handle_request(0x4342,packet)),0)
        active=candidate(mall);raw=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertEqual(error(engine.handle_request(0x4342,packet)),0)
        self.assertEqual(mall.store.path.read_bytes(),raw)
        cold,engine=self.attach();self.assertEqual(cold.store.state,state)
        login=result(engine.initial());self.assertEqual(struct.unpack_from('>Q',login,20)[0],active.guid)
        query=base.request(0x4346,bytes(4),tick=9)
        self.assertEqual(len(result(engine.handle_request(0x4346,query),0x4347)),412)
        self.assertEqual(cold.store.path.read_bytes(),raw)
        query=base.request(0x437b,bytes(4),tick=10)
        repeated=result(engine.handle_request(0x437b,query),0x437c)
        self.assertEqual(len(repeated),27);self.assertEqual(repeated[12:],bytes(15))
        self.assertEqual(candidate(cold),active);self.assertEqual(cold.store.path.read_bytes(),raw)
        self.assertEqual(error(engine.handle_request(0x4344,confirm(active.position)),0x4345),0)
        item=next(i for i in cold.store.state.items if i.guid==active.guid)
        self.assertEqual((item.template_id,item.subtype,item.affix_card),(active.affix_card['reward_tid'],0,None))
    def test_late_old_draw_and_confirm_return_current_candidate_without_replaying_old_one(self):
        mall,engine=self.attach(500010010,materials=3,luck=5)
        first=request()
        with patch('native_affix_refine.random.Random',return_value=Tickets(0,0)):
            self.assertEqual(error(engine.handle_request(0x4342,first)),0)
        first_confirm=confirm()
        self.assertEqual(error(engine.handle_request(0x4344,first_confirm),0x4345),0)
        state=copy.deepcopy(mall.store.state);state.cultivation['affix']['luck']['1:2']=15
        mall.store._commit(state);mall._restore()
        with patch('native_affix_refine.random.Random',return_value=Tickets(0,0)):
            self.assertEqual(error(engine.handle_request(0x4342,request(tick=3))),0)
        target=candidate(mall).affix_card['reward_tid'];self.assertEqual(target,500010030)
        raw=mall.store.path.read_bytes()
        for mid,old in((0x4342,first),(0x4344,first_confirm)):
            reply=engine.handle_request(mid,old)
            self.assertEqual(struct.unpack_from('>i',result(reply),16)[0],target)
            self.assertFalse(any(int.from_bytes(x[4:8],'big')==0x4345 for x in reply))
            self.assertEqual(mall.store.path.read_bytes(),raw)
    def test_disk_failure_leaves_everything_uncommitted_and_exact_retry_draws_same_result(self):
        mall,engine=self.attach();before=copy.deepcopy(mall.store.state);raw=mall.store.path.read_bytes();plans=[];original=refine.quote
        def capture(*args):
            plan=original(*args);plans.append(plan['response']);return plan
        with patch('native_affix_refine.quote',side_effect=capture):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
                self.assertLess(error(engine.handle_request(0x4342,request())),0)
            self.assertEqual(mall.store.path.read_bytes(),raw);self.assertEqual(mall.store.state,before)
            self.assertEqual(error(engine.handle_request(0x4342,request())),0)
        self.assertEqual(plans[0],plans[1])

    def test_late_upgrade_ack_is_followed_by_current_single_candidate(self):
        import test_affix_upgrade as upgrade
        mall,engine=self.case.attach(500011020,1,name='late-upgrade');state=copy.deepcopy(mall.store.state)
        state.items.extend([NormalItem(530000001,6,1,8,flags=1),NormalItem(500010010,7,1,9),NormalItem(150241,8,2,10)])
        state.wallets['bound_silver']=100000;state.cultivation['affix']=dict(slots={},luck={'1:1':5})
        mall.store._commit(state);mall._restore();first=upgrade.request()
        self.assertEqual(upgrade.error(engine.handle_request(0x45db,first)),0)
        with patch('native_affix_refine.random.Random',return_value=Tickets(0,0)):
            self.assertEqual(error(engine.handle_request(0x4342,request(9,tick=2))),0)
        active=candidate(mall);raw=mall.store.path.read_bytes();reply=engine.handle_request(0x45db,first)
        self.assertTrue(any(int.from_bytes(packet[4:8],'big')==0x45dc for packet in reply))
        self.assertEqual(int.from_bytes(reply[-1][4:8],'big'),0x4343)
        self.assertEqual(struct.unpack_from('>Q',reply[-1],20)[0],active.guid)
        self.assertEqual(mall.store.path.read_bytes(),raw)
    def test_schema37_rejects_luck_and_bad_luck_caps_or_source_type_do_not_consume(self):
        from cultivation_state import migrate_progress
        mall,_=self.attach()
        with self.assertRaisesRegex(ValueError,'schema38'):migrate_progress(mall.store.state.cultivation,37)
        mall,engine=self.attach(name='bad')
        for value in(16,-1,True):
            state=copy.deepcopy(mall.store.state);state.cultivation['affix']['luck']['1:2']=value
            with self.assertRaises(PurchaseError):mall.store._commit(state)
        raw=mall.store.path.read_bytes()
        self.assertLess(error(engine.handle_request(0x4342,request(bag=1))),0)
        self.assertEqual(mall.store.path.read_bytes(),raw)
        for tid in(500011010,500010120,530000001):
            mall,engine=self.case.attach(tid,1,name='forbidden'+str(tid));raw=mall.store.path.read_bytes()
            self.assertLess(error(engine.handle_request(0x4342,request())),0)
            self.assertEqual(mall.store.path.read_bytes(),raw)

    def test_full104_real_role_copy_refines_confirms_and_preserves_every_other_system(self):
        original=ROOT/'role_inventory_281475032260659.mall.json';source_hash=hashlib.sha256(original.read_bytes()).hexdigest()
        path=self.case.case.root/'full.mall.json';path.write_bytes(original.read_bytes())
        mall,engine=self.case.attach(name='full');state=copy.deepcopy(mall.store.state)
        self.assertEqual((state.bag_slots,len(state.installed_bags)),(104,4))
        used={i.position for i in state.items};slots=[i for i in range(104)if i not in used][:2];first_guid=state.next_guid
        state.items.extend([NormalItem(500010020,first_guid,2,slots[0]),NormalItem(150241,first_guid+1,2,slots[1],flags=1)])
        state.next_guid+=2;state.cultivation['affix']=dict(slots=state.cultivation['affix'].get('slots',{}),luck={'1:2':15})
        mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
        self.assertEqual(error(engine.handle_request(0x4342,request(slots[0]))),0)
        active=candidate(mall);self.assertEqual(error(engine.handle_request(0x4344,confirm(active.position)),0x4345),0)
        loaded,_=self.case.attach(name='full');after=loaded.store.state
        self.assertEqual(next(i.count for i in after.items if i.guid==first_guid),1)
        self.assertEqual(next(i.count for i in after.items if i.guid==first_guid+1),1)
        self.assertEqual(next(i.template_id for i in after.items if i.guid==active.guid),active.affix_card['reward_tid'])
        a,b=asdict(after),asdict(before)
        for field,value in b.items():
            if field not in('items','next_guid','cultivation','cultivation_history'):self.assertEqual(a[field],value,field)
        self.assertEqual({k:v for k,v in a['cultivation'].items()if k!='affix'},{k:v for k,v in b['cultivation'].items()if k!='affix'})
        previous_guids={i.guid for i in before.items if i.guid not in(first_guid,first_guid+1)}
        self.assertEqual({i.guid:asdict(i)for i in after.items if i.guid in previous_guids},{i.guid:asdict(i)for i in before.items if i.guid in previous_guids})
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),source_hash)

    def test_coordinator_draw_transfer_confirm_and_mount_apply_original_primary_once(self):
        import test_career_session_integration as career
        from gm_core import execute
        from additional_attributes import rows
        case=career.CareerSessionTests();case.setUp()
        try:
            from native_role_store import save_roles
            role=dict(case.session.roles.roles[0],level=130)
            save_roles(case.root/'offline_roles.json',[role])
            case.session.close();case.session=case.fresh();case.login(case.session)
            case.select(case.session,role);mall=case.session.active[2]
            self.assertEqual(case.session.role['level'],130)
            execute(mall,dict(action='grant',template_id=500010010,count=2,bound=0),'b'*32)
            execute(mall,dict(action='grant',template_id=150241,count=3,bound=1),'c'*32)
            source=next(i for i in mall.store.state.items if i.template_id==500010010)
            state=copy.deepcopy(mall.store.state);state.cultivation['affix']=dict(slots={},luck={'1:1':5})
            mall.store._commit(state);mall._restore();profile=copy.deepcopy(case.session.profile)
            draw=request(source.position,actor=role['actor_id'])
            with patch('native_affix_refine.random.Random',return_value=Tickets(0,0)):
                self.assertEqual(error(case.session.handle_request(0x4342,draw)),0)
            active=candidate(mall);used={i.position for i in mall.store.state.items};slot=next(i for i in range(mall.store.state.bag_slots)if i not in used)
            body=struct.pack('>BBHBHHi',1,2,active.position,2,slot,1,77)
            reply=case.session.handle_request(0x3e80,base.request(0x3e80,body,tick=2,actor=role['actor_id']))
            self.assertEqual(struct.unpack_from('>i',result(reply,0x3e81),13)[0],0)
            self.assertEqual(candidate(mall).position,slot)
            choice=base.request(0x4344,struct.pack('>BHB',2,slot,1),tick=3,actor=role['actor_id'])
            self.assertEqual(error(case.session.handle_request(0x4344,choice),0x4345),0)
            self.assertEqual(case.session.profile['primary_cache'],profile['primary_cache'])
            self.assertEqual(base.error(case.session.handle_request(0x45dd,base.load(slot,0,0,tick=4,actor=role['actor_id']))),0)
            expected=struct.unpack_from('<i',bytes.fromhex(rows()[1001021]['raw']),84)[0]
            self.assertEqual(case.session.profile['primary_cache'][0]-profile['primary_cache'][0],expected)
            raw=mall.store.path.read_bytes();before=copy.deepcopy(case.session.profile)
            late=case.session.handle_request(0x4342,draw)
            self.assertFalse(any(int.from_bytes(x[4:8],'big')==0x4343 for x in late))
            self.assertEqual(mall.store.path.read_bytes(),raw)
            self.assertEqual(case.session.profile['primary_cache'],before['primary_cache'])
        finally:case.tearDown()
    def test_every_2150_ordinary_card_real_pity_draw_confirm_and_reload(self):
        original=json.loads((ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_item_rules.json').read_bytes())['items']
        self.assertEqual(len(original),2150)
        for key,row in original.items():
            with self.subTest(template=key):
                stage=self.refine['stages'][row['QualityLv']]
                mall,engine=self.attach(int(key),name=key,materials=1,luck=stage['luck_limit'])
                wallets=copy.deepcopy(mall.store.state.wallets)
                self.assertEqual(error(engine.handle_request(0x4342,request())),0)
                active=candidate(mall);target=active.affix_card['reward_tid']
                self.assertEqual(self.data['items'][str(target)]['QualityLv'],row['QualityLv']+1)
                self.assertEqual((active.count,active.flags),(1,1))
                self.assertEqual(mall.store.state.cultivation['affix']['luck'][f'{stage["priority"]}:{stage["level"]}'],0)
                self.assertEqual(error(engine.handle_request(0x4344,confirm(active.position)),0x4345),0)
                self.assertEqual(mall.store.state.wallets,wallets)
                self.assertEqual(len(mall.store.state.items),1)
                cold,_=self.case.attach(int(key),name=key)
                self.assertEqual(cold.store.state,mall.store.state)

    def test_all_132_part_grade_profiles_normal_draw_at_both_ticket_boundaries(self):
        original=json.loads((ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_item_rules.json').read_bytes())['items'];profiles={}
        for key,row in original.items():profiles.setdefault((tuple(row['AllowEquipPosArray']),row['QualityLv']),int(key))
        self.assertEqual(len(profiles),132)
        class Boundary:
            def __init__(self,last):self.last=last
            def randrange(self,limit):return limit-1 if self.last else 0
        for (parts,grade),tid in profiles.items():
            for last in(False,True):
                with self.subTest(parts=parts,grade=grade,last=last):
                    mall,engine=self.attach(tid,name=f'normal-{tid}-{last}',materials=3)
                    stage=self.refine['stages'][grade];wallets=copy.deepcopy(mall.store.state.wallets)
                    with patch('native_affix_refine.random.Random',return_value=Boundary(last)):
                        reply=engine.handle_request(0x4342,request())
                    self.assertEqual(error(reply),0)
                    self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id==stage['material_id']),2)
                    self.assertEqual(mall.store.state.wallets,wallets)
                    lucky=mall.store.state.cultivation['affix']['luck'][f'{stage["priority"]}:{grade}']
                    if grade>9:
                        self.assertEqual(lucky,1);self.assertEqual(struct.unpack_from('>i',result(reply),16)[0],0)
                    else:
                        active=candidate(mall);target=self.data['items'][str(active.affix_card['reward_tid'])]
                        self.assertEqual(target['AllowEquipPosArray'],list(parts));self.assertEqual(target['AllowPosArray'],[0])
                        self.assertIn(target['QualityLv'],[o['level']for o in stage['outcomes']])
                        self.assertEqual(lucky,0 if target['QualityLv']>grade else 1)
                        self.assertEqual(error(engine.handle_request(0x4344,confirm(active.position,replace=False)),0x4345),0)
                        self.assertEqual(next(i.template_id for i in mall.store.state.items if i.guid==5),tid)
