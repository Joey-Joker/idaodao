from collections import Counter
from copy import copy, deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from fashion_protocol import build_set_wire, decode_set_wire
from fashion_dye_protocol import EMPTY_DYE, decode_dye
from fashion_dye_catalog import basic_cost, material_counts
from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_items import EquipmentItem, NormalItem, build_used
from native_purchase_store import Offer
from role_fashion_projection import project_role_fashion
from static import test_phase87_essence_bundles as fixed
from static import test_phase95_family_title_bundles as family
from static import test_phase99_affix_fashion_bundles as affix
from static import test_phase110_downloader_bundle as downloader
from static import test_phase111_victory_charm as victory
from static.test_native_fashion_advance import wardrobe_request
from static.test_native_market import error as market_error
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import serialized_appearance_catalog as serialized
from native_equipment_catalog import EquipmentCatalog

ROOT=Path(__file__).resolve().parents[1]
BASELINE=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase112_batch_baseline_20261202.json'
BOX,ITEM,FASHION=88603,8101788,3629


def batch_rules_wire(self):
    from money_protocol import build_money_sync
    import gift_cooldowns
    for key,rule in self.baseline['expected_rules'].items():
        for flags in (0,1):
            for batch in ((0,1,rule['batch_max']) if rule['batch_max']>1 else (0,1)):
                with self.subTest(source=key,flags=flags,batch=batch):
                    quantity=batch or 1;label=f'{key}-{flags}-{batch}'
                    mall,gifts,_=self.connect(int(key),flags=flags,label=label,count=quantity)
                    mall.money_template=build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                        weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],
                        accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                    before=deepcopy(mall.store.state);wire=bytearray(mall.money())
                    raw=request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=())
                    replies=gifts.handle_request(0x3E80,raw)
                    self.assertEqual(result(replies),0,self.events[-2:])
                    self.assertEqual(fixed.totals(mall.store.state.items),Counter({g['template_id']:g['count']*quantity for g in rule['grants']}))
                    self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in mall.store.state.items))
                    wallets=dict(before.wallets)
                    for grant in rule['wallet_grants']:
                        currency=grant['currency'];wallets[currency]=wallets.get(currency,0)+grant['count']*quantity
                        struct.pack_into('>Q',wire,20+{'bound_silver':1,'bound_points':2}[currency]*8,wallets[currency])
                    self.assertEqual(mall.store.state.wallets,wallets)
                    money=[p for p in replies if int.from_bytes(p[4:8],'big')==0x6CD]
                    self.assertEqual(money,[bytes(wire)] if rule['wallet_grants'] else [])
                    self.assertIn(build_used(int(key),quantity,1),replies)
                    cooldowns={} if not rule['cooldown_ms'] else dict.fromkeys(
                        gift_cooldowns.SHARED_SOURCES.get(int(key),(int(key),)),self.mono[0]+rule['cooldown_ms']/1000)
                    self.assertEqual(mall.store.state.gift_ready_at,cooldowns)
                    for name,value in vars(before).items():
                        if name not in {'items','wallets','receipts','gift_ready_at','next_guid'}:
                            self.assertEqual(getattr(mall.store.state,name),value,name)
                    after,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertEqual(mall.store.state,after);self.assertEqual(mall.store.path.read_bytes(),saved)
                    cold,handler,_=self.connect(int(key),flags=flags,label=label,count=quantity)
                    after.items.sort(key=lambda i:i.position)
                    self.assertEqual(cold.store.state,after)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                    self.assertEqual(cold.store.path.read_bytes(),saved)


class LotusRules(unittest.TestCase):
    setUp=fixed.EssenceBundleRules.setUp
    connect=fixed.EssenceBundleRules.connect
    setUpClass=classmethod(victory.VictoryRules.setUpClass.__func__)
    test_both_bindings_default_single_full_money_hot_cold=batch_rules_wire
    test_source_io_retry=fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_wallet_exact_cap_and_one_over=family.FamilyTitleRules.test_every_source_both_wallet_exact_caps_and_one_over
    test_strict_script_all_source_and_reward_lifetimes=fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        victory.VictoryRules.setUpClass.__func__(cls)
        cls.baseline=json.loads(BASELINE.read_bytes())

    def test_twelve_original_parents_all3829_existing_rules_and24_original_records(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3841,2615))
        expected=self.baseline['expected_rules']
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(expected))
        for key,rule in expected.items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,digest in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        self.assertEqual(len(self.baseline['original_rows']),24)
        self.assertTrue(all(len(v['row'])==233 for v in self.baseline['original_rows'].values()))
        self.assertEqual(self.baseline['original_shop_count'],14343)
        self.assertEqual(self.baseline['original_books']['88086']['learns'],[900187])

    def test_level29_30_batch_and_exact_bag_then_same_clock_second_box_zero_cooldown(self):
        rule=self.rules['items'][str(BOX)]
        self.assertEqual(rule['cooldown_ms'],0)
        for label,level,batch in [('level',29,1),('batch',150,2)]:
            mall,gifts,_=self.connect(BOX,label=label,level=level);mall.persist()
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
            self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        slots=sum((g['count']+max(1,self.mall_catalog.policies[g['template_id']].stack_limit)-1)//max(1,self.mall_catalog.policies[g['template_id']].stack_limit) for g in rule['grants'])
        for free in (slots-2,slots-1):
            mall,gifts,_=self.connect(BOX,label=f'bag{free}',level=30,free=[i for i in range(32) if i!=7][:free]);mall.persist()
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            code=result(gifts.handle_request(0x3E80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
            if free==slots-1:self.assertEqual(code,0)
            else:
                self.assertLess(code,0);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        mall,gifts,_=self.connect(BOX,label='zero-cd')
        state=deepcopy(mall.store.state)
        state.items.append(NormalItem(BOX,mall.store.allocate_guid(state,{i.guid for i in state.items}),1,8,flags=1))
        mall.store._commit(state);mall._restore()
        for tick,slot in ((1,7),(2,8)):
            self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=tick,slot=slot,actor=mall.actor,indices=(),amounts=()))),0)
        self.assertEqual(fixed.totals(mall.store.state.items)[ITEM],2)

    def test_equipment_loader_only_one_exact_original_row_and_digest_enforced(self):
        current=EquipmentCatalog();load=serialized.load_items
        with patch.object(serialized,'load_items',side_effect=lambda source,sha,**kw:{} if source==serialized.LOTUS_GIFT_SOURCE else load(source,sha,**kw)):
            prior=EquipmentCatalog()
        self.assertEqual(current._items,prior._items)
        self.assertEqual(set(current._legacy_items)-set(prior._legacy_items),{str(ITEM)})
        for key,row in prior._legacy_items.items():self.assertEqual(current._legacy_items[key],row,key)
        self.assertEqual(current.row(ITEM),self.baseline['original_equipment'][str(ITEM)])
        self.assertEqual((current.quality(ITEM),current.row(ITEM)['positions']),(4,[21,40]))
        read=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}' if p==serialized.LOTUS_GIFT_SOURCE else read(p)):
            with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()


class LotusSessions(unittest.TestCase):
    enter=downloader.DownloaderSessions.enter
    cold=downloader.DownloaderSessions.cold
    packet=family.FamilyTitleSessions.packet
    unchanged=family.FamilyTitleSessions.unchanged
    use_request=family.FamilyTitleSessions.use_request
    use_token=family.FamilyTitleSessions.use_token
    recover_receipt=family.FamilyTitleSessions.recover_receipt
    move_raw=victory.VictorySessions.move_raw
    move=victory.VictorySessions.move
    recover=victory.VictorySessions.recover
    advance=affix.AffixFashionSessions.advance
    material=affix.AffixFashionSessions.material
    affix_plan=affix.AffixFashionSessions.affix_plan
    assert_plan=affix.AffixFashionSessions.assert_plan
    ack=affix.AffixFashionSessions.ack
    error=affix.AffixFashionSessions.error
    draw=affix.AffixFashionSessions.draw
    confirm=affix.AffixFashionSessions.confirm
    replay_affix=affix.AffixFashionSessions.replay_affix
    spend=affix.AffixFashionSessions.spend

    @classmethod
    def setUpClass(cls):cls.baseline=json.loads(BASELINE.read_bytes())

    def make_fixture(self,*,family=True):
        f,s,m,_=family_items_make(self,family=family)
        execute(m,dict(action='grant',template_id=500010020,count=1,bound=0),'112a'*8)
        dye=self.baseline['original_dye_consumers']['2490091']
        execute(m,dict(action='grant',template_id=dye['fashion']['item_id'],count=1,bound=1),'112b'*8)
        item=next(i for i in m.store.state.items if i.template_id==dye['fashion']['item_id'])
        self.wardrobe(f,s,m,1,struct.pack('>BHi',2,item.position,112),item=item,fashion=350)
        execute(m,dict(action='grant',template_id=2460109,count=1,bound=1),'112c'*8)
        self.learn(f,s,m,2460109)
        return f,s,m,deepcopy(m.store.state)

    def source(self,f,s,m,flags):
        before=deepcopy(m.store.state)
        f.tick+=1;execute(m,dict(action='grant',template_id=BOX,count=1,bound=flags),f'{f.tick:032x}')
        self.advance(f);raw=f.use(s,m,BOX)
        self.assertEqual(fixed.totals(m.store.state.items)-fixed.totals(before.items),Counter({g['template_id']:g['count'] for g in self.baseline['expected_rules'][str(BOX)]['grants']}))
        self.assertEqual(m.store.state.wallets,dict(before.wallets,bound_silver=before.wallets['bound_silver']+2000000))
        self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in m.store.state.items if i.template_id in self.baseline['direct_reward_ids']))
        return next(i for i in m.store.state.items if i.template_id==ITEM),(s.gifts.nonce,raw)

    def wardrobe(self,f,s,m,action,body,*,item=None,fashion=FASHION):
        f.tick+=1;raw=wardrobe_request(f.actor,action,body,f.tick)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        if action==1:expected.items.remove(item);expected.fashion_owned[fashion]=0
        elif action==2:expected.fashion_sets[body[0]]=body[1:-4].hex()
        else:expected.fashion_active=body[0]
        record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 wardrobe')) as failed:
            if action==1:
                ack=next(p for p in s.handle_request(0x48A,raw) if int.from_bytes(p[4:8],'big')==0x48B and p[16]==action)
                self.assertLess(struct.unpack_from('>i',ack,12)[0],0)
            else:
                with self.assertRaises(OSError):s.handle_request(0x48A,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        packets=s.handle_request(0x48A,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48B and p[16]==action)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x48A,raw);self.unchanged(m,expected,saved)

    def outfit(self,f,s,m,item,slot=5):
        self.wardrobe(f,s,m,1,struct.pack('>BHi',2,item.position,112),item=item)
        self.wardrobe(f,s,m,3,struct.pack('>Bi',0,112))
        ids=[0]*35;ids[0]=350;ids[slot]=FASHION
        self.wardrobe(f,s,m,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',112))
        self.wardrobe(f,s,m,3,struct.pack('>Bi',1,112))
        self.assertIn(FASHION,s.profile['_literal_fashion_equipped'])
        self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][16+slot],ITEM)

    def learn(self,f,s,m,tid):
        from native_items import decode_use
        from literal_skill_books import material
        item=next(i for i in m.store.state.items if i.template_id==tid)
        raw=self.use_request(f,item,1);req=decode_use(raw)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item)
        if item.count>1:expected.items.append(replace(item,count=item.count-1))
        progress=deepcopy(before.skill_books.get('literal',dict(items=[],receipts={})))
        progress['items']=sorted(set(progress['items'])|{tid})
        token=sha256(s.skill_books.nonce.encode()+b'\0'+raw).hexdigest()
        progress['receipts'][token]=dict(template_id=tid,guid=item.guid,bound=item.flags&1,callback=req['callback'])
        expected.skill_books['literal']=progress
        record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 learn')) as failed:
            with self.assertRaises(OSError):s.handle_request(0x3E80,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=s.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(m.store.state,expected)
        self.assertTrue(set(material()['books'][tid]['learns'])<=set(s.profile['_literal_book_skills']))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x187 for p in replies))
        saved=m.store.path.read_bytes();s.handle_request(0x3E80,raw);self.unchanged(m,expected,saved)
        return s.skill_books.nonce,raw

    def action(self,s,*,held=False,skill=900187):
        sys.path[:0]=[str(ROOT/'static/combat'),str(ROOT/'static/learning')]
        import audit_normal_skill_routes as audit
        from native_roles import Roles
        audit.fixture.RuntimeTests.setUpClass()
        # This profile is composed from the actual saved wardrobe and learned books.
        route=audit.RouteCase(dict(s.profile,_description_semantics_enabled=True))
        self.addCleanup(route.close);e=route.skills.entry_skills
        route.c.role=dict(actor_id=e.actor,career=e.profile['id'])
        route.c.roles=Roles(ROOT/'player_speed_candidate.dat',Path(route.f.tmp.name)/'roles.json',route.emit,lambda *a:None,lambda *a:True,lambda *a:[])
        if held:
            self.assertIn(FASHION,s.profile['_literal_fashion_equipped'])
            route.route(20182894,1);route.drain();self.assertTrue(e.last_result['accepted'],route.events[-5:])
            self.assertIn('400731',e.state['buffs'][str(e.actor)])
            self.assertTrue(e.handles(20182913))
            route.clock.advance(1.01);route.route(20182913,2);route.drain()
            self.assertTrue(e.last_result['accepted'],route.events[-5:])
            buff=e.state['buffs'][str(e.actor)]['400726']
            self.assertEqual((buff['literal_book_source'],buff['literal_book_anchor']),(20182913,20182894))
            self.assertIn(bytes.fromhex(buff['literal_native_add']),route.outputs)
            route.clock.advance(3);route.route(20182906,3);route.drain()
            self.assertTrue(e.last_result['accepted'],route.events[-5:])
            self.assertNotIn('400726',e.state['buffs'].get(str(e.actor),{}))
        else:
            self.assertIn(skill,s.profile['_literal_book_skills'])
            if skill==20201591:
                from native_fashion_spatial_cast import SpatialCast
                from npc_terrain import TerrainBridge
                terrain=TerrainBridge(clock=route.clock);sent=[];terrain.bind(sent.append)
                route.r.terrain=terrain
                route.c.instance_id=route.store.state.travel['instance']['id']
                route.c._handle_request=lambda mid,raw,**kw:route.r.accepted(route.skills.handle_request(mid,raw,**kw) or [])
                spatial=SpatialCast(route.c,terrain,route.emit,clock=route.clock)
                x,y,z,layer=route.f.terrain.point
                self.assertTrue(terrain.activate(route.c.npcs.scene,e.actor,route.c.npcs.map_id))
                sample=dict(kind='npc_player_sample',scene=route.c.npcs.scene,actor=str(e.actor),map_id=route.c.npcs.map_id,
                    position=[x,y,z//2,layer],physical_position=[x,y,z],z_factor=2,placement_sequence=1,
                    native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='explicit dry-ground test fixture',nodes=0,bytes=10),
                        battle=dict(known=True,value=False,actor_state=0,reason='explicit nonbattle test fixture',bytes=298)))
                self.assertTrue(terrain.receive(sample))
                raw=audit.fixture.request(skill,1)
                self.assertEqual(spatial.handle(0x172,raw),[]);self.assertIsNotNone(spatial.pending)
                query=next(v['payload'] for v in reversed(sent) if v['type']=='fashion_placement_query')
                self.assertTrue(terrain.receive(dict(sample,placement_sequence=2)))
                # Explicit controlled native-space response; no live-client observation is claimed.
                self.assertTrue(terrain.receive(dict(query,kind='fashion_placement_result',known=True,cylinder_ok=True,summon_ok=None,sample_sequence=2)))
                route.outputs.extend(spatial.poll());route.drain()
                self.assertIn('401990',e.state['buffs'].get(str(e.actor),{}))
                self.assertTrue(e.handles(20201625))
            else:
                route.route(skill,1);route.drain()
            self.assertTrue(e.last_result['accepted'],route.events[-5:])
        route.close()

    def test_both_flags_three_bodies_actual_physical_wardrobe_and_saved_lotus_held_action(self):
        for gender in range(3):
            f,s,m,_=self.make_fixture(family=False);s.close()
            f.role['model']=(struct.pack('>I',gender)+bytes.fromhex(f.role['model'])[4:]).hex();s,m=self.enter(f)
            base=deepcopy(m.store.state)
            for flags in (0,1):
                with self.subTest(gender=gender,flags=flags):
                    m.store._commit(deepcopy(base));m._restore()
                    item,opening=self.source(f,s,m,flags);moves=[]
                    for container in (1,8):
                        for position in (21,40):
                            item,receipt=self.move(f,s,m,item,(container,position));moves.append(receipt)
                            self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][position],ITEM)
                            free=next(p for p in range(m.store.state.bag_slots) if p not in {i.position for i in m.store.state.items})
                            item,receipt=self.move(f,s,m,item,(2,free));moves.append(receipt)
                    self.outfit(f,s,m,item)
                    s,m=self.cold(f,s,m);self.action(s,held=True)
                    self.wardrobe(f,s,m,3,struct.pack('>Bi',0,112))
                    ids=[0]*35;ids[0]=350;ids[24]=FASHION
                    self.wardrobe(f,s,m,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',112))
                    self.wardrobe(f,s,m,3,struct.pack('>Bi',1,112))
                    s,m=self.cold(f,s,m);self.recover(s,m,[opening],moves)
                    self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][40],ITEM)
            s.close()

    def buy(self,f,s,m,raw=None):
        from weekly_calendar_events import record
        s.handle_request(0x37DE,self.packet(f,0x37DE,struct.pack('>BQI',1,0,4014)))
        self.assertIn(4014,s.market.opened)
        raw=raw or self.packet(f,0x37DE,struct.pack('>BQIiI',2,0,4014,3515,1))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        offer,_=s.market.quote(s.market.catalog['shelves']['3515'])
        token=next(i for i in expected.items if i.template_id==2400020)
        expected.items.remove(token);expected.items.append(replace(token,count=token.count-30))
        m.store._deliver(expected,offer,1)
        expected.receipts['market:'+s.market.nonce+':'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=1)])
        record(expected,7094,1,f.role['level'],f.wall[0]);record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 buy')) as failed:
            with self.assertRaises(OSError):s.handle_request(0x37DE,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(market_error(s.handle_request(0x37DE,raw)),0)
        self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x37DE,raw);self.unchanged(m,expected,saved)
        return s.market.nonce,raw

    def pills(self,f,s,m):
        item=next(i for i in m.store.state.items if i.template_id==150020);self.assertEqual(item.count,20)
        self.advance(f);raw=self.use_request(f,item,20)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item);expected.wallets['xiuwei']+=2000000
        offer=Offer('use.150020.1.0',150020,1,'points',0,1)
        expected.receipts['gift.'+s.gifts.nonce+'.'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=20)])
        expected.gift_ready_at={tid:end for tid,end in before.gift_ready_at.items() if end>f.mono[0]};expected.gift_ready_at[150020]=f.mono[0]+.05
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 pills')) as failed:
            self.assertLess(result(s.handle_request(0x3E80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(s.handle_request(0x3E80,raw)),0);self.assertEqual(m.store.state,expected)
        self.assertIn(build_used(150020,20,1),s.handle_request(0x3E80,raw));self.unchanged(m,expected,m.store.path.read_bytes())
        return s.gifts.nonce,raw

    def gem(self,f,s,m,*,importing=False):
        from jingmai_gems import import_item_quote,upgrade_quote
        from native_items import decode_use,build_result
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        item=next(i for i in before.items if i.template_id==140103)
        role=dict(s.cultivation.role,inventory=[asdict(i) for i in before.items])
        if importing:
            mid=0x3E80;raw=self.use_request(f,item,1);req=decode_use(raw)
            command=dict(action='import_gem',template_id=140103,guid=item.guid,callback=req['callback'])
            plan=import_item_quote(role,before.cultivation['jingmai'],140103,flags=item.flags,guid=item.guid)
            replies=[plan['response'],build_used(140103,1,1),build_result(3,0,140103,req['callback'])]
        else:
            target=before.cultivation['jingmai']['gems'][0]
            command=dict(action='gem_upgrade',position=target['position'],gems=[],items=[dict(slot=item.position,count=1)])
            plan=upgrade_quote(role,before.cultivation['jingmai'],command,f.wall[0])
            mid=0x45A7;raw=self.packet(f,mid,struct.pack('>5H',target['position'],0,1,item.position,1))
            command['mid']=mid
            replies=[plan['response']] if isinstance(plan.get('response'),bytes) else list(plan.get('response',[]))
        expected=deepcopy(before);expected.cultivation['jingmai']=plan['progress']
        expected.items.remove(item);expected.items.append(replace(item,count=item.count-1))
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0jingmai\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='jingmai',command=command,response=[p.hex() for p in replies])
        record_changes(before,expected,m.store)
        _,expected.powers=s.prepare_identity_profile(expected)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 gem')) as failed:s.handle_request(mid,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        packets=s.handle_request(mid,raw);self.assertEqual(m.store.state,expected)
        for p in [*replies,*plan.get('notifications',[])]:self.assertIn(p,packets)
        saved=m.store.path.read_bytes();s.handle_request(mid,raw);self.unchanged(m,expected,saved)
        return s.cultivation.nonce,mid,raw

    def test_both_actual_source_flags_all_eight_reward_consumers_io_retry_hot_cold(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture()
            item,opening=self.source(f,s,m,flags);s,m=self.cold(f,s,m)
            self.outfit(f,s,m,item)
            dye=[]
            dye.append(self.apply_dye(f,s,m,2490091,save=False,failure=True))
            dye.append(self.apply_dye(f,s,m,2490091,failure=True))
            self.assertEqual(fixed.totals(m.store.state.items)[2490091],40)
            pill=self.pills(f,s,m);self.spend(f,s,m,failure=True)
            self.advance(f);token=next(i for i in m.store.state.items if i.template_id==3000008)
            family_receipt=(s.session_nonce,self.use_token(f,s,m,token,4,failure=True))
            for action in ('jinggong','zhuomo'):
                self.advance(f);material=next(i for i in m.store.state.items if i.template_id==10701026)
                self.material(f,s,m,material,action,2,failure=True)
            self.assertEqual(fixed.totals(m.store.state.items)[10701026],196)
            gems=[self.gem(f,s,m,importing=True),self.gem(f,s,m)]
            self.assertEqual(fixed.totals(m.store.state.items)[140103],3)
            buy=self.buy(f,s,m);self.assertEqual(fixed.totals(m.store.state.items)[2400020],70)
            book=self.learn(f,s,m,88086)
            history=[]
            for index in range(15):
                pending,receipt,forced=self.draw(f,s,m,failure=True);history.append(receipt);self.assertEqual(forced,0)
                if index==0:s,m=self.cold(f,s,m)
                history.append(self.confirm(f,s,m,pending,failure=True))
            self.assertEqual(fixed.totals(m.store.state.items)[150241],0)
            self.assertEqual(m.store.state.cultivation['affix']['luck']['1:2'],15)
            s,m=self.cold(f,s,m);self.replay_affix(s,m,history);self.recover(s,m,[opening,pill],[])
            self.recover_receipt(f,s,m,*family_receipt)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            old=copy(s.market);old.nonce=buy[0];old.opened={4014}
            self.assertEqual(market_error(old.handle_request(0x37DE,buy[1])),0)
            old=copy(s.skill_books);old.nonce=book[0]
            self.assertEqual(result(old.handle_request(0x3E80,book[1])),0)
            for nonce,mid,raw in gems:
                old=copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
            for raw in dye:s.handle_request(0x48A,raw)
            self.unchanged(m,before,saved);self.action(s);self.action(s,held=True)
            self.assertEqual(fixed.totals(m.store.state.items)[150020],0)
            self.assertEqual(fixed.totals(m.store.state.items)[3000008],0)
            self.assertEqual(m.store.state.wallets['xiuwei'],1999999)
            s.close()


    def dye_error(self, packets):
        ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == 5]
        return struct.unpack_from('>i', ack, 12)[0]

    def dye_raw(self,fixture,tid,*,save=True,wire=None):
        row = self.baseline['original_dye_consumers'][str(tid)]
        body = struct.pack('>BiiiBB',5,1,350,0,0,int(save))
        return self.packet(fixture,0x48A,body+(bytes.fromhex(row['wire']) if wire is None else wire)+struct.pack('>i',fixture.tick+1))

    def apply_dye(self,fixture,session,mall,tid,*,save=True,failure=False):
        from achievement_events import record_changes
        from role_appearance_protocol import encode_avatar,decode_avatar
        row = self.baseline['original_dye_consumers'][str(tid)]; normalized = row['normalized']
        self.assertEqual(material_counts(basic_cost(350,0,decode_dye(bytes.fromhex(row['wire'])),save=save)),{tid:5})
        raw = self.dye_raw(fixture,tid,save=save)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before)
        record = deepcopy(before.fashion_dyes.get(350,dict(flag=0,current=EMPTY_DYE.hex(),saved=[None]*16)))
        index,cost = 0,5
        if save:
            if normalized in record['saved']:
                index = record['saved'].index(normalized)+1; cost = 0
            else:
                index = record['saved'].index(None)+1; record['saved'][index-1] = normalized
        if cost:
            item = min((i for i in before.items if i.template_id == tid),key=lambda i:(not bool(i.flags&1),i.position))
            expected.items = [replace(i,count=i.count-cost) if i.guid == item.guid else i
                for i in before.items if i.guid != item.guid or i.count > cost]
        record.update(flag=1,current=normalized)
        record.setdefault('history',{})[sha256(raw).hexdigest()] = int.from_bytes(raw[-4:],'big')
        expected.fashion_dyes[350] = record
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
        self.assertEqual(fixed.totals(mall.store.state.items)[tid],fixed.totals(before.items)[tid]-cost)
        projection = project_role_fashion(mall.store.state,now=fixture.wall[0])
        self.assertEqual(projection['equip_dyes'],[(16,1,bytes.fromhex(normalized))])
        avatar = encode_avatar(projection['equipment'],dyes=projection['equip_dyes'])
        self.assertEqual(decode_avatar(avatar)['dyes'],projection['equip_dyes'])
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(self.dye_error(session.handle_request(0x48A,raw)),0); self.unchanged(mall,after,saved)
        return raw

family_items_make=family.FamilyTitleSessions.make_fixture
