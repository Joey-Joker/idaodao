"""十二种时装礼包的原染色、永久称号、原衣柜和足迹消费链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules
from gm_core import execute
from native_items import EquipmentItem, NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from fashion_dye_catalog import basic_cost, material_counts
from fashion_dye_protocol import decode_dye, EMPTY_DYE
from fashion_protocol import build_set_wire, decode_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase87_essence_bundles as prior
from static import test_phase60_mixed_dye_bundles as dyes
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_native_fashion_advance import wardrobe_request
import wardrobe_title

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase90_dye_title_bundles_baseline_20261202.json'


def use_title(case,mall,gifts,raw,item,now,wall,title,*,failure=False):
    from achievement_state import ensure
    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    expected = deepcopy(before); expected.items.remove(item)
    ensure(expected)['titles'][str(title)] = int(wall)
    bound = int(bool(item.flags&1) or gifts.catalog['items'][str(item.template_id)]['binding'] in (1,2))
    offer = Offer(f'use.{item.template_id}.{bound}.0',item.template_id,1,'points',0,bound)
    expected.receipts['gift.'+gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=1)])
    expected.gift_ready_at = {k:end for k,end in before.gift_ready_at.items() if end > now}
    cooldown = gifts.catalog['items'][str(item.template_id)]['cooldown_ms']
    if cooldown:
        expected.gift_ready_at[item.template_id] = now+cooldown/1000
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase90 title save')) as failed:
            case.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        case.assertTrue(failed.called)
        case.assertEqual(mall.store.state,before); case.assertEqual(mall.store.path.read_bytes(),saved)
    replies = gifts.handle_request(0x3E80,raw)
    case.assertEqual(result(replies),0)
    case.assertEqual(mall.store.state,expected)
    case.assertIn(wardrobe_title.acquired(title),replies)
    case.assertIn(build_used(item.template_id,1,bound),replies)
    initial = next(p for p in replies if int.from_bytes(p[4:8],'big') == wardrobe_title.INITIAL)
    case.assertTrue(initial[33+title//8]&(1<<(title%8)))
    after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    case.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
    case.assertEqual(mall.store.state,after); case.assertEqual(mall.store.path.read_bytes(),saved)


class DyeBundleRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_all_flags_default_single_aggregate_rewards_money_wire_replay_and_cold = prior.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_every_parent_save_failure_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_wallet_exact_caps_and_one_over = prior.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_original_levels_batch_aggregate_bag_slots_and_exact_cooldowns = prior.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact24_additions_all3724_old_rules_and_original48_rows(self):
        expected = self.baseline['expected_rules']|self.baseline['original_title_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3748,2678))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(expected))
        for key,value in expected.items():
            self.assertEqual(self.rules['items'][key],value,key)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(self.baseline['original_rows']),48)
        for key,row in self.baseline['original_dye_consumers'].items():
            decoded = decode_dye(bytes.fromhex(row['wire']))
            self.assertEqual(material_counts(basic_cost(386,0,decoded,save=True)),{int(key):1})
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_strict_parent_scripts_every_item_lifetime_and_title_resource_integrity(self):
        from gift_simple_rules import compile_simple
        import charm_reward_items as titles
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
        read = Path.read_bytes
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies); changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode(); document = deepcopy(self.rules)
            for source in self.baseline['expected_rules']:
                del document['items'][source]
            with patch.object(Path,'read_bytes',lambda p:raw if p == path else read(p)):
                apply_simple_rules(document)
            for source,rule in self.baseline['expected_rules'].items():
                affected = source == key or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'],not affected,(key,source))
            if key in self.baseline['original_title_items']:
                with patch.object(Path,'read_bytes',lambda p:raw if p == path else read(p)):
                    with self.assertRaisesRegex(ValueError,'Unsupported original gender gift title effect'):
                        titles.apply_rules(deepcopy(self.rules))
        with patch.object(Path,'read_bytes',lambda p:b'{}' if p == titles.DYE_TITLES else read(p)):
            with self.assertRaisesRegex(ValueError,'Original dye bundle title definitions changed'):
                titles.apply_rules(deepcopy(self.rules))


class TitleRules(unittest.TestCase):
    setUpClass = classmethod(DyeBundleRules.setUpClass.__func__)
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect

    def test_all12_titles_both_flags_default_single_full_state_io_retry_wire_and_cold(self):
        for key,title in self.baseline['original_title_items'].items():
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(item=key,flags=flags,batch=batch):
                        label = f'title-{key}-{flags}-{batch}'
                        mall,gifts,_ = self.connect(int(key),flags=flags,label=label)
                        mall.persist(); item = next(i for i in mall.store.state.items if i.template_id == int(key))
                        raw = request(batch=batch,slot=item.position,actor=mall.actor,indices=(),amounts=())
                        use_title(self,mall,gifts,raw,item,self.mono[0],self.wall[0],title,failure=True)
                        expected = deepcopy(mall.store.state); expected.items.sort(key=lambda i:i.position)
                        saved = mall.store.path.read_bytes()
                        cold,handler,_ = self.connect(int(key),flags=flags,label=label)
                        self.assertEqual(cold.store.state,expected)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_all12_existing_titles_duplicate_batch_and_level_rejection_keep_items(self):
        from achievement_state import ensure
        for key,title in self.baseline['original_title_items'].items():
            for label,level,batch,owned in (('duplicate',150,1,True),('batch',150,2,False),('level',0,1,False)):
                mall,gifts,_ = self.connect(int(key),flags=0,label=key+label,level=level)
                state = deepcopy(mall.store.state)
                if owned:
                    ensure(state)['titles'][str(title)] = int(self.wall[0])-1
                mall.store._commit(state); mall._restore()
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)


class DyeBundleSessions(unittest.TestCase):
    enter = prior.EssenceBundleSessions.enter
    packet = prior.EssenceBundleSessions.packet
    cold = prior.EssenceBundleSessions.cold
    unchanged = prior.EssenceBundleSessions.unchanged
    open_source = prior.EssenceBundleSessions.open_source
    dye_error = dyes.MixedDyeBundleSessions.dye_error

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self):
        from static.test_native_fashion_advance import collect
        fixture,session,mall,_ = prior.EssenceBundleSessions.make_fixture(self)
        execute(mall,dict(action='grant',template_id=6018041,count=1,bound=1),'90'*16)
        item = next(i for i in mall.store.state.items if i.template_id == 6018041)
        fixture.tick += 1
        self.assertEqual(collect(session.handle_request,fixture.actor,item,fixture.tick)[0],0)
        self.assertEqual(mall.store.state.fashion_owned[386],0)
        session,mall = self.cold(fixture,session,mall)
        return fixture,session,mall,deepcopy(mall.store.state)

    def fashion_action(self,fixture,session,mall,action,body,*,failure=False):
        fixture.tick += 1; raw = wardrobe_request(fixture.actor,action,body,fixture.tick)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase90 wardrobe save')) as failed:
                if action == 1:
                    replies = session.handle_request(0x48A,raw)
                    ack = next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x48B and p[16] == action)
                    self.assertLess(struct.unpack_from('>i',ack,12)[0],0)
                else:
                    with self.assertRaises(OSError):
                        session.handle_request(0x48A,raw)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        replies = session.handle_request(0x48A,raw)
        ack = next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x48B and p[16] == action)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        self.assertEqual(mall.store.state.wallets,before.wallets)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x48A,raw); self.unchanged(mall,after,saved)

    def collect_wear(self,fixture,session,mall,*,failure=False):
        item, = [i for i in mall.store.state.items if str(i.template_id) in self.baseline['original_fashions']]
        self.assertIs(type(item),EquipmentItem)
        row = self.baseline['original_fashions'][str(item.template_id)]
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,900))
        self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,item.position,901),failure=failure)
        ids = [0]*35; ids[0] = 386; slot = row['allowed_set_slots'][0]; ids[slot] = row['fashion_id']
        self.fashion_action(fixture,session,mall,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',902),failure=failure)
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',1,903),failure=failure)
        self.assertEqual(mall.store.state.fashion_owned[row['fashion_id']],0)
        self.assertFalse(any(i.guid == item.guid for i in mall.store.state.items))
        self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'][16+slot],item.template_id)

    def dye_raw(self,fixture,tid,*,save=True,wire=None):
        row = self.baseline['original_dye_consumers'][str(tid)]
        body = struct.pack('>BiiiBB',5,1,386,0,0,int(save))
        return self.packet(fixture,0x48A,body+(bytes.fromhex(row['wire']) if wire is None else wire)+struct.pack('>i',fixture.tick+1))

    def apply_dye(self,fixture,session,mall,tid,*,save=True,failure=False):
        from achievement_events import record_changes
        from role_appearance_protocol import encode_avatar,decode_avatar
        row = self.baseline['original_dye_consumers'][str(tid)]; normalized = row['normalized']
        self.assertEqual(material_counts(basic_cost(386,0,decode_dye(bytes.fromhex(row['wire'])),save=save)),{tid:1})
        raw = self.dye_raw(fixture,tid,save=save)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before)
        record = deepcopy(before.fashion_dyes.get(386,dict(flag=0,current=EMPTY_DYE.hex(),saved=[None]*16)))
        index,cost = 0,1
        if save:
            if normalized in record['saved']:
                index = record['saved'].index(normalized)+1; cost = 0
            else:
                index = record['saved'].index(None)+1; record['saved'][index-1] = normalized
        if cost:
            item = min((i for i in before.items if i.template_id == tid),key=lambda i:(not bool(i.flags&1),i.position))
            expected.items = [replace(i,count=i.count-1) if i.guid == item.guid else i
                for i in before.items if i.guid != item.guid or i.count > 1]
        record.update(flag=1,current=normalized)
        record.setdefault('history',{})[sha256(raw).hexdigest()] = int.from_bytes(raw[-4:],'big')
        expected.fashion_dyes[386] = record
        outfit_wire = bytearray.fromhex(expected.fashion_sets[1]); outfit = decode_set_wire(outfit_wire)
        struct.pack_into('>i',outfit_wire,145+len(outfit['name']),index)
        expected.fashion_sets[1] = outfit_wire.hex()
        record_changes(before,expected,mall.store)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase90 dye save')) as failed:
                self.assertLess(self.dye_error(session.handle_request(0x48A,raw)),0)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        self.assertEqual(self.dye_error(session.handle_request(0x48A,raw)),0)
        self.assertEqual(mall.store.state,expected)
        self.assertEqual(prior.totals(mall.store.state.items)[tid],prior.totals(before.items)[tid]-cost)
        projection = project_role_fashion(mall.store.state,now=fixture.wall[0])
        self.assertEqual(projection['equip_dyes'],[(16,1,bytes.fromhex(normalized))])
        avatar = encode_avatar(projection['equipment'],dyes=projection['equip_dyes'])
        self.assertEqual(decode_avatar(avatar)['dyes'],projection['equip_dyes'])
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(self.dye_error(session.handle_request(0x48A,raw)),0); self.unchanged(mall,after,saved)
        return raw

    def title(self,fixture,session,mall,*,failure=False):
        item, = [i for i in mall.store.state.items if str(i.template_id) in self.baseline['original_title_items']]
        title = self.baseline['original_title_items'][str(item.template_id)]
        fixture.mono[0] += 1; fixture.tick += 1
        raw = request(tick=fixture.tick,slot=item.position,actor=fixture.actor,indices=(),amounts=())
        use_title(self,mall,session.gifts,raw,item,fixture.mono[0],fixture.wall[0],title,failure=failure)
        slots = [0]*8; slots[3] = title
        raw = self.packet(fixture,wardrobe_title.SELECT,struct.pack('>8H',*slots))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase90 title selection')) as failed:
                replies = session.handle_request(wardrobe_title.SELECT,raw)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        session.handle_request(wardrobe_title.SELECT,raw)
        self.assertEqual(wardrobe_title.selected(mall.store.state),slots)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(wardrobe_title.SELECT,raw); self.unchanged(mall,after,saved)

    def test_all12_sources_both_flags_every_direct_reward_dyes_io_retry_and_full_cold_state(self):
        fixture,session,mall,base = self.make_fixture()
        seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.open_source(fixture,session,mall,base,box,flags)
                    session,mall = self.cold(fixture,session,mall)
                    self.collect_wear(fixture,session,mall,failure=bool(flags))
                    self.title(fixture,session,mall,failure=bool(flags))
                    dye_replays = []
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid = grant['template_id']; seen.add(tid)
                        if str(tid) in self.baseline['original_dye_consumers']:
                            self.apply_dye(fixture,session,mall,tid,save=False,failure=bool(flags))
                            dye_replays.append(self.apply_dye(fixture,session,mall,tid,failure=bool(flags)))
                        elif str(tid) in self.baseline['original_title_items'] or str(tid) in self.baseline['original_fashions']:
                            continue
                        else:
                            before = deepcopy(mall.store.state); fixture.mono[0] += 1
                            raw = fixture.use(session,mall,tid)
                            if tid in (150021,2500055):
                                self.assertEqual(mall.store.state.wallets['xiuwei'],before.wallets['xiuwei']+500000)
                            else:
                                rule = session.gifts.catalog['items'][str(tid)]
                                self.assertEqual(rule['mode'],'native_footprint')
                                self.assertEqual(mall.store.state.footprints[rule['footprint']],int(fixture.wall[0])+604800)
                            self.assertEqual(prior.totals(mall.store.state.items)[tid],prior.totals(before.items)[tid]-1)
                            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                            session.handle_request(0x3E80,raw); self.unchanged(mall,after,saved)
                    session,mall = self.cold(fixture,session,mall)
                    after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    for raw in dye_replays:
                        self.assertEqual(self.dye_error(session.handle_request(0x48A,raw)),0)
                        self.unchanged(mall,after,saved)
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']))
        session.close()

    def test_actual_gold_blue_shortage_wrong_color_unowned_full_bag_bound_first(self):
        fixture,session,mall,base = self.make_fixture()
        for box,tid in ((1001845,2490153),(1801105,2490094)):
            self.open_source(fixture,session,mall,base,box,1)
            self.collect_wear(fixture,session,mall)
            opened = deepcopy(mall.store.state)
            for mode in ('shortage','unowned','wrong_color'):
                state = deepcopy(opened)
                if mode == 'shortage':
                    state.items = [i for i in state.items if i.template_id != tid]
                elif mode == 'unowned':
                    del state.fashion_owned[386]; state.fashion_sets = {}; state.fashion_active = 0
                mall.store._commit(state); mall._restore()
                wire = struct.pack('>Bi',2,7)+bytes(33) if mode == 'wrong_color' else None
                raw = self.dye_raw(fixture,tid,wire=wire)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(self.dye_error(session.handle_request(0x48A,raw)),0)
                self.unchanged(mall,before,saved)
            mall.store._commit(deepcopy(opened)); mall._restore()
            # 额外未绑定颜料是明确已有材料；实际礼包绑定产物必须优先扣。
            execute(mall,dict(action='grant',template_id=tid,count=3,bound=0),f'{box+900000000:032x}')
            state = deepcopy(mall.store.state)
            free = [p for p in range(state.bag_slots) if p not in {i.position for i in state.items}]
            for pos in free:
                guid = mall.store.allocate_guid(state,{i.guid for i in state.items})
                state.items.append(NormalItem(2002018,guid,9999,pos))
            mall.store._commit(state); mall._restore()
            self.assertEqual(len(mall.store.state.items),state.bag_slots)
            unbound = [i for i in state.items if i.template_id == tid and not i.flags&1]
            self.apply_dye(fixture,session,mall,tid,failure=True)
            self.assertTrue(all(i in mall.store.state.items for i in unbound))
            session,mall = self.cold(fixture,session,mall)
        session.close()
