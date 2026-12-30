"""原词缀773卡全量安装/卸下、持久化、属性及失败事务，使用临时角色。"""
from pathlib import Path
from unittest.mock import patch
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_simple_gift_rewards as fixtures
import affix_protocol as protocol
import native_affix as affix
from affix_catalog import resources
from native_cultivation import Cultivation
from native_items import NormalItem
from native_purchase_store import VERSION

ROOT=Path(__file__).resolve().parents[1]


def request(mid,body,*,tick=1,actor=fixtures.ACTOR):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,actor,mid)+body
def load(position,equip,slot,**kw):return request(0x45dd,struct.pack('>iiii',2,position,equip,slot),**kw)
def unload(equip,slot,**kw):return request(0x45e3,struct.pack('>ii',equip,slot),**kw)
def error(packets):return struct.unpack_from('>i',packets[-1],12)[0]
def snapshot(packets):
    raw=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x45e2)
    result,count=struct.unpack_from('>ii',raw,12);offset=20;rows={}
    for _ in range(count):
        equip,slots=struct.unpack_from('>ii',raw,offset);offset+=8
        rows[equip]=list(struct.unpack_from('>'+'i'*slots,raw,offset));offset+=slots*4
    if offset+2!=len(raw):raise AssertionError('Original query snapshot length')
    return result,rows,raw[-2:]


class AffixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.SimpleRewardsTests.setUpClass();cls.data=resources()
    def setUp(self):
        self.case=fixtures.SimpleRewardsTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def attach(self,tid=500010010,count=2,*,name='role',flags=0):
        mall,h=self.case.attach(tid,count,name=name,flags=flags)
        if not mall.store.path.exists():mall.persist()
        engine=Cultivation(mall,h.role,'affix-test',lambda *a,**kw:None,adapters={'affix':affix.adapter(h.role)})
        return mall,engine
    def test_original_774_rules_13_parts_3_slots_and_31_level_have_independent_evidence(self):
        from compression import zstd
        proof=json.loads((ROOT/'static/affix/assemble_lua_source_proof_20261112.json').read_bytes())
        with Path(proof['source']).open('rb')as f:
            f.seek(proof['frame_offset']);raw=zstd.ZstdDecompressor().decompress(f.read(proof['compressed_bytes']),max_length=65536)
        self.assertEqual(raw,(ROOT/proof['extracted']).read_bytes());self.assertIn(b'JianLianUnlockLevel = 31',raw)
        self.assertEqual(self.data['open_level'],31);self.assertEqual(len(self.data['mall_item_ids']),774)
        self.assertEqual(len(self.data['parts']),13);self.assertTrue(all(len(r['slot_names'])==3 for r in self.data['equipment']))
        self.assertEqual(sum(not self.data['items'][key]['isMaterialAffix']for key in self.data['mall_item_ids']),773)
    def test_native_packet_layout_exact_and_identity_truncation_rejected(self):
        packet=load(7,0,1);self.assertEqual(packet[28:],bytes.fromhex('00000002000000070000000000000001'))
        self.assertEqual(protocol.decode_request(packet,fixtures.ACTOR),dict(action='load',bag=2,position=7,equip=0,slot=1))
        for size in range(len(packet)):
            with self.subTest(size=size),self.assertRaises(ValueError):protocol.decode_request(packet[:size],fixtures.ACTOR)
        with self.assertRaises(ValueError):protocol.decode_request(packet,fixtures.ACTOR+1)
        self.assertEqual(protocol.info([(0,[500010010,0,0])])[12:],struct.pack('>iiiiiiiBB',0,1,0,3,500010010,0,0,0,0))
        with self.assertRaises(ValueError):protocol.info([(0,[1,2,3,4])])
    def test_every_773_original_wearable_card_bound_unbound_mount_reload_retry_unload(self):
        for key,row in self.data['items'].items():
            if key not in self.data['mall_item_ids']or row['isMaterialAffix']:continue
            for flags in(0,1):
                with self.subTest(item=key,flags=flags):
                    tid=int(key);name=f'{tid}-{flags}';mall,engine=self.attach(tid,name=name,flags=flags)
                    equip=row['AllowEquipPosArray'][0];slot=row['AllowPosArray'][0];packet=load(7,equip,slot)
                    before=copy.deepcopy(mall.store.state);reply=engine.handle_request(0x45dd,packet)
                    self.assertEqual(error(reply),0);self.assertEqual(snapshot(reply)[1][equip][slot],tid)
                    self.assertEqual(mall.store.state.cultivation['affix'],dict(slots={f'{equip}:{slot}':tid}))
                    self.assertEqual(mall.store.state.items[0].count,1);self.assertEqual(mall.store.state.wallets,before.wallets)
                    loaded,engine2=self.attach(tid,name=name,flags=flags);self.assertEqual(loaded.store.state,mall.store.state)
                    saved=loaded.store.path.read_bytes();self.assertEqual(error(engine2.handle_request(0x45dd,packet)),0)
                    self.assertEqual(loaded.store.path.read_bytes(),saved)
                    reply=engine2.handle_request(0x45e3,unload(equip,slot,tick=2));self.assertEqual(error(reply),0)
                    self.assertEqual(snapshot(reply)[1][equip][slot],0)
                    returned=loaded.store.state.items
                    self.assertEqual(sum(i.count for i in returned),2)
                    self.assertEqual(sum(i.count for i in returned if i.flags==1),2 if flags else 1)
                    self.assertEqual(loaded.store.state.cultivation['affix'],dict(slots={}))
    def test_each_declared_position_and_slot_gates_material_and_level_fail_without_mutation(self):
        mall,engine=self.attach();saved=mall.store.path.read_bytes()
        for equip,slot in((1,0),(0,1),(0,2),(-1,0),(13,0),(0,-1)):
            self.assertLess(error(engine.handle_request(0x45dd,load(7,equip,slot))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
        engine.role['level']=30
        self.assertLess(error(engine.handle_request(0x45dd,load(7,0,0))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
        engine.role['level']=31;self.assertEqual(error(engine.handle_request(0x45dd,load(7,0,0))),0)
        mall,engine=self.attach(530000001,name='material');saved=mall.store.path.read_bytes()
        self.assertLess(error(engine.handle_request(0x45dd,load(7,0,0))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_replacement_returns_old_card_bound_and_full_bag_disk_fail_preserve_all_state(self):
        mall,engine=self.attach();self.assertEqual(error(engine.handle_request(0x45dd,load(7,0,0))),0)
        state=copy.deepcopy(mall.store.state);state.items.append(NormalItem(500010020,100,2,8));mall.store._commit(state);mall._restore()
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')) as failed_write:
            self.assertLess(error(engine.handle_request(0x45dd,load(8,0,0,tick=2))),0)
        failed_write.assert_called_once()
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(error(engine.handle_request(0x45dd,load(8,0,0,tick=2))),0)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==500010010 and i.flags==1),1)
        state=copy.deepcopy(mall.store.state);used={i.position for i in state.items}
        state.items.extend(NormalItem(2002018,1000+i,9999,i)for i in range(32)if i not in used)
        mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes()
        self.assertLess(error(engine.handle_request(0x45e3,unload(0,0,tick=3))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_readonly_query_and_invalid_persisted_slots(self):
        mall,engine=self.attach();saved=mall.store.path.read_bytes()
        reply=engine.handle_request(0x45e1,request(0x45e1,b'\0'));status,rows,flags=snapshot(reply)
        self.assertEqual(status,0);self.assertEqual(set(rows),set(range(13)));self.assertTrue(all(r==[0,0,0]for r in rows.values()))
        self.assertEqual(mall.store.path.read_bytes(),saved)
        for state in(None,[],{'slots':{'1:0':500010010}},{'slots':{'0:2':500010010}},{'slots':{'0:0':530000001}}):
            with self.subTest(state=state),self.assertRaises(ValueError):affix.validate_saved(state)
    def test_original_wearable_attribute_ids_all_used_without_unresolved_or_duplicate_slot_keys(self):
        seen=set()
        for tid,row in self.data['items'].items():
            if row['isMaterialAffix']:continue
            equip=row['AllowEquipPosArray'][0];slot=row['AllowPosArray'][0]
            source=affix.attribute_sources(dict(slots={f'{equip}:{slot}':int(tid)}))[0]
            self.assertEqual(source['row_id'],row['iAffixAttrId']);self.assertFalse(source['unresolved_nonzero'])
            self.assertFalse(any(source['effects'].values()));seen.add(source['row_id'])
        self.assertEqual(len(seen),2831)
        ring=next(int(k)for k,r in self.data['items'].items()if r['AllowEquipPosArray']==[10,11]and not r['isMaterialAffix'])
        row=self.data['items'][str(ring)];slot=row['AllowPosArray'][0]
        sources=affix.attribute_sources(dict(slots={f'10:{slot}':ring,f'11:{slot}':ring}))
        self.assertNotEqual(sources[0]['source_key'],sources[1]['source_key'])
    def test_coordinator_mount_applies_primary_once_and_unload_restores_profile(self):
        import test_career_session_integration as career
        from gm_core import execute
        case=career.CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role);mall=case.session.active[2]
            execute(mall,dict(action='grant',template_id=500010010,count=1,bound=0),'a'*32)
            source=next(i for i in mall.store.state.items if i.template_id==500010010);before=copy.deepcopy(case.session.profile)
            reply=case.session.handle_request(0x45dd,load(source.position,0,0,actor=role['actor_id']))
            self.assertEqual(error(reply),0);self.assertEqual(case.session.profile['primary_cache'][0]-before['primary_cache'][0],4)
            self.assertIn(0x515,[career.op(p)for p in reply]);self.assertEqual(snapshot(reply)[1][0][0],500010010)
            reply=case.session.handle_request(0x45e3,unload(0,0,tick=2,actor=role['actor_id']))
            self.assertEqual(error(reply),0)
            for key in('primary_cache','primary','fight'):self.assertEqual(case.session.profile[key],before[key])
        finally:case.tearDown()
    def test_schema35_migrates_in_memory_then_commits_current_schema_without_losing_progress(self):
        mall,engine=self.attach();path=mall.store.path
        latest=json.loads(path.read_bytes())
        fields=('schema version actor_id bag_slots saved_at items powers cooldowns wallets receipts next_guid '
                'equipped fashion_owned fashion_sets fashion_active gm_history shenbing shenbing_history '
                'cultivation cultivation_history travel identity installed_bags bag_expansion_history skill_books '
                'shenbing_runtime xinfa_fragments fitting_lottery fashion_encore weekly_calendar actor_experience '
                'daily_calendar welfare fashion_dyes membership monthly_welfare')
        doc={key:latest[key] for key in fields.split()}
        self.assertEqual(doc['version'],VERSION);self.assertEqual(doc['cultivation'].pop('affix'),{})
        doc['version']=35;path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8');original=path.read_bytes()
        loaded,engine=self.attach();before=copy.deepcopy(loaded.store.state)
        self.assertEqual(path.read_bytes(),original);self.assertEqual(before.cultivation['affix'],{})
        self.assertEqual(error(engine.handle_request(0x45dd,load(7,0,0))),0)
        self.assertEqual(json.loads(path.read_bytes())['version'],VERSION)
        after=copy.deepcopy(loaded.store.state)
        after.items=before.items;after.cultivation['affix']=before.cultivation['affix'];after.cultivation_history=before.cultivation_history
        self.assertEqual(after,before)
        doc['cultivation']['affix']={};path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf8')
        with self.assertRaises(ValueError):self.attach()
    def test_full_104_slot_reported_role_copy_mount_unload_preserves_all_other_progress(self):
        from dataclasses import asdict
        path=self.case.root/'full.mall.json';path.write_bytes((ROOT/'role_inventory_281475032260659.mall.json').read_bytes())
        mall,engine=self.attach(name='full');state=copy.deepcopy(mall.store.state)
        self.assertEqual(state.bag_slots,104);self.assertEqual(len(state.installed_bags),4)
        occupied={i.position for i in state.items if i.container==2};position=next(i for i in range(104)if i not in occupied)
        state.items.append(NormalItem(500010010,state.next_guid,1,position));state.next_guid+=1
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        self.assertEqual(error(engine.handle_request(0x45dd,load(position,0,0))),0)
        self.assertEqual(error(engine.handle_request(0x45e3,unload(0,0,tick=2))),0)
        loaded,_=self.attach(name='full');actual=copy.deepcopy(mall.store.state)
        self.assertEqual({i.guid:asdict(i)for i in loaded.store.state.items},{i.guid:asdict(i)for i in actual.items})
        self.assertEqual(loaded.store.state.cultivation,actual.cultivation)
        actual.items=before.items;actual.next_guid=before.next_guid
        actual.cultivation['affix']=before.cultivation['affix'];actual.cultivation_history=before.cultivation_history
        self.assertEqual(actual,before)


if __name__=='__main__':unittest.main()
