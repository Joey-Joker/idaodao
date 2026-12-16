"""云华玉净职业6原限制、开盒及完整衣柜流程；仅系统临时角色。"""
from copy import copy, deepcopy
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog, parse_fixed
from native_fashion import Fashion
from native_gifts import Gifts
from native_items import EquipmentItem, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static.test_phase49_original_fixed_bindings import ACTOR, request, result

ROOT = Path(__file__).resolve().parents[1]
BOX = 1001540
TARGETS = [8101633, 8101634, 8101635, 8101636]


def fashion_request(body, tick):
    return struct.pack('>IIIIQI', 28+len(body), 0x48A, 0, tick, ACTOR, 0x48A) + body


def fashion_result(packets):
    ack = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B)
    return struct.unpack_from('>i', ack, 12)[0]


class RestrictedCareerGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.rules = load_catalog()
        cls.baseline = json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase50_restricted_career_baseline_20261130.json').read_bytes())

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase50_restricted_career_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.mono = [100.]

    def connect(self, *, career=6, flags=0, label='role', count=1, level=1, free=None):
        catalog = copy(self.mall_catalog)
        catalog.policies = {tid:self.mall_catalog.policies[tid] for tid in [BOX,2002018,*TARGETS]}
        items = [NormalItem(BOX,5,count,7,flags=flags)]
        if free is not None:
            items += [NormalItem(2002018,100+slot,9999,slot) for slot in range(32) if slot not in {7,*free}]
        bag = NS(items={(i.container,i.position):i for i in items},
                 effect_handler=NS(powers={0:(100,280),1:(100,500)}, ready_at={}, clock=lambda:self.mono[0]))
        owner = NS(actor=ACTOR, save_path=self.root/(label+'.json'), bag=bag, transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore', side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:1000,**kw)):
            mall = Mall(owner,'phase50',lambda *a,**kw:None,catalog=catalog)
        role = dict(actor_id=ACTOR,career=career,level=level,model=bytes(4).hex())
        return mall, Gifts(mall,role,'phase50-session',lambda *a,**kw:None,catalog=self.rules,clock=lambda:self.mono[0]), role

    def test_rule_preserves_original_career_script_rewards_and_binding(self):
        source = self.baseline['original_rows'][str(BOX)]['row']
        self.assertEqual(source['szMartialArtDemandArray'],[6])
        rule = self.rules['items'][str(BOX)]
        self.assertEqual(rule['mode'],'native_career')
        self.assertEqual(set(rule['career_grants']),{6})
        self.assertEqual(rule['script'],source['OtherEffect'])
        self.assertEqual((rule['min_level'],rule['max_level'],rule['binding'],rule['cooldown_ms']),(1,0,0,200))
        grants = parse_fixed(source['OtherEffect'])
        for grant in grants: grant['binding'] = self.baseline['original_rows'][str(grant['template_id'])]['binding']
        self.assertEqual(rule['career_grants'][6],grants)
        self.assertNotIn(str(BOX),self.rules['unsupported'])

    def test_only_original_career_can_open_for_both_source_bindings(self):
        for career in range(14):
            for flags in (0,1):
                with self.subTest(career=career,flags=flags):
                    mall,gifts,_ = self.connect(career=career,flags=flags,label=f'{career}-{flags}')
                    mall.persist(); saved=mall.store.path.read_bytes(); state=deepcopy(mall.store.state)
                    error=result(gifts.handle_request(0x3E80,request()))
                    if career==6:
                        self.assertEqual(error,0)
                        self.assertEqual({i.template_id for i in mall.store.state.items},set(TARGETS))
                        self.assertTrue(all(type(i)is EquipmentItem and i.flags==flags for i in mall.store.state.items))
                    else:
                        self.assertLess(error,0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        self.assertEqual(mall.store.state,state)

    def test_failed_save_rolls_back_then_exact_request_retries_and_replays_cold(self):
        for flags in (0,1):
            mall,gifts,_=self.connect(flags=flags,label=str(flags));mall.persist()
            saved=mall.store.path.read_bytes(); state=deepcopy(mall.store.state); raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase50 disk failure')):
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            saved=mall.store.path.read_bytes(); self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            cold,handler,_=self.connect(flags=flags,label=str(flags))
            self.assertEqual(cold.store.state.items,mall.store.state.items)
            self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_four_rewards_require_four_slots_including_last_source_slot(self):
        for free,success in [([0,1],False),([0,1,3],True)]:
            mall,gifts,_=self.connect(label=str(len(free)),free=free);mall.persist()
            state=deepcopy(mall.store.state); saved=mall.store.path.read_bytes()
            error=result(gifts.handle_request(0x3E80,request()))
            if success:
                self.assertEqual(error,0)
                self.assertEqual({i.template_id for i in mall.store.state.items if type(i)is EquipmentItem},set(TARGETS))
            else:
                self.assertLess(error,0);self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_original_level_batch_and_exact_cooldown_boundaries(self):
        for name,level,batch in [('level',0,1),('batch',1,2)]:
            mall,gifts,_=self.connect(label=name,level=level,count=2);mall.persist()
            state=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
            self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)
        mall,gifts,_=self.connect(count=2)
        self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
        self.mono[0]=100.199; saved=mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.mono[0]=100.2
        self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2))),0)
        self.assertEqual(len(mall.store.state.items),8)

    def test_open_collect_save_equip_project_cold_login_and_replay(self):
        for flags in (0,1):
            mall,gifts,role=self.connect(flags=flags,label=str(flags))
            opening=request(); self.assertEqual(result(gifts.handle_request(0x3E80,opening)),0)
            fashion=Fashion(mall,role,lambda *a,**kw:None)
            for tick,item in enumerate(list(mall.store.state.items),10):
                raw=fashion_request(struct.pack('>BBHi',1,2,item.position,17),tick)
                self.assertEqual(fashion_result(fashion.handle_request(0x48A,raw)),0)
                saved=mall.store.path.read_bytes()
                self.assertEqual(fashion_result(fashion.handle_request(0x48A,raw)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertFalse(mall.store.state.items)
            self.assertEqual(mall.store.state.fashion_owned,{fid:0 for fid in range(3547,3551)})
            ids=[0]*35
            for fid in range(3547,3551):ids[fashion.definitions[fid]['allowed_set_slots'][0]]=fid
            wire=build_set_wire(ids,name='云华玉净')
            saving=fashion_request(bytes([2,1])+wire+struct.pack('>i',23),50)
            equipping=fashion_request(struct.pack('>BBi',3,1,24),51)
            self.assertEqual(fashion_result(fashion.handle_request(0x48A,saving)),0)
            self.assertEqual(fashion_result(fashion.handle_request(0x48A,equipping)),0)
            expected=dict(zip([16,18,19,22],TARGETS))
            projection=project_role_fashion(mall.store.state,now=1000)['equipment']
            self.assertEqual({slot:projection[slot] for slot in expected},expected)
            saved=mall.store.path.read_bytes();cold,handler,cold_role=self.connect(flags=flags,label=str(flags))
            self.assertEqual(cold.store.state.fashion_owned,mall.store.state.fashion_owned)
            self.assertEqual(cold.store.state.fashion_sets,mall.store.state.fashion_sets)
            cold_fashion=Fashion(cold,cold_role,lambda *a,**kw:None)
            self.assertEqual(fashion_result(cold_fashion.handle_request(0x48A,equipping)),0)
            self.assertEqual(result(handler.handle_request(0x3E80,opening)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.assertEqual(project_role_fashion(cold.store.state,now=1000),project_role_fashion(mall.store.state,now=1000))


if __name__=='__main__':unittest.main()
