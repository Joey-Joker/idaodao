"""整组原NPC交付、实际地形交互、完整事务和冷登录回执。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,struct,unittest,xml.etree.ElementTree as ET
from unittest.mock import patch

from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original
from gift_targeted_npc_rules import compile_targeted
from native_item_lifetime import initial_fields,activate,rules as lifetimes
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,PurchaseStore
from native_world_npcs import WorldNpcs,npc_actor_id
from npc_terrain import TerrainBridge
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_phase49_original_fixed_bindings import result
from static.test_native_select_gifts import request

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase176_npc_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def targeted(actor,target,*,tick=1,batch=1,kind=1,container=2,action=3):
    size={0:4,1:8,2:16,3:8,4:4}[kind]
    body=struct.pack('>BBHB',action,container,7,kind)+target.to_bytes(size,'big')+struct.pack('>HHHi',batch,0,0,99)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,actor,0x3e80)+body


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=previous.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog();cls.original=resources()
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.manifest=cls.original['targeted_npc_worlds']['10012']

    def sample(self,world,x,y,z=1000.,layer=0):
        self.assertTrue(world.terrain.receive(dict(kind='npc_player_sample',scene=world.scene,actor=str(world.owner),map_id=world.map_id,
            position=[int(x),int(y),int(z/2),layer],physical_position=[x,y,z],z_factor=2)))

    def prepare_world(self,world,template):
        sent=[];world.terrain.bind(sent.append);world.reset();world.scene_ready(10012)
        point=next(p for p in world.by_actor.values()if p['template_id']==template)
        self.sample(world,point['x'],point['y']);world.poll_replies()
        payload=deepcopy(next(row['payload']for row in reversed(sent)if row['type']=='npc_height_query'));payload['kind']='npc_height_result'
        for entry in payload['points']:entry.update(ok=True,physical_z=1000.,wire_z=500,z_factor=2)
        self.assertTrue(world.terrain.receive(payload));packets=world.poll_replies()
        self.assertIn(point['actor'],world.visible);self.assertIs(world.interaction_point(point['actor']),point)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x58d and int.from_bytes(p[58:66],'big')==point['actor']for p in packets))
        return point

    def context(self,mall,gifts,rule):
        world=WorldNpcs(dict(actor_id=mall.actor),TerrainBridge(lambda:self.mono[0]),lambda *a,**k:None,
            manifest=self.manifest,functions=dict(npcs={}),clock=lambda:self.mono[0])
        point=self.prepare_world(world,rule['npc_gift_target'])
        context=SimpleNamespace(scene_ready=True,active=(None,None,mall),npcs=world)
        gifts.region_context=context
        return context,point

    def stable_reject(self,mall,gifts,raw):
        before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
        packets=gifts.handle_request(0x3e80,raw)
        self.assertLess(result(packets),0,self.events[-3:]);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        return packets

    def test_exact18_nonmall_all5458_old_rules_20_full_records_and18_original_npcs(self):
        b=self.baseline;keys=set(map(str,b['source_ids']));self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5476,1012))
        self.assertEqual((len(keys),len(b['targets']),len(b['deferred_npc_sources'])),(18,2,14))
        self.assertEqual(b['source_ids'],b['outside_direct_mall_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        old=read(OUT/'inventory_gift_resources_20261204.json.before');self.assertEqual((len(old['sources']),len(self.original['sources'])),(515,533))
        for field,values in old.items():
            if type(values)is dict:
                for k,v in values.items():self.assertEqual(self.original[field][k],v,(field,k))
            else:self.assertEqual(self.original[field],values)
        raw=read(OUT/'original_records.json');self.assertEqual(len(raw['records']),20)
        self.assertEqual(set(raw['records']),keys|set(b['targets']))
        self.assertTrue(all(len(v['row'])==233 for v in raw['records'].values()))
        evidence=self.original['targeted_npc_evidence'];self.assertEqual(len(evidence['original_npc_rows']),18)
        self.assertTrue(any(i['mnemonic']=='mov'and i['operands']=='edx, 3'for i in evidence['preprocess']['registration']))
        for tid,v in evidence['original_npc_rows'].items():
            attrs=dict(ET.fromstring(v['raw_utf8']).attrib);self.assertEqual(attrs,v['attributes'])
            self.assertEqual(sha256(v['raw_utf8'].encode()).hexdigest(),v['sha256'])
            definition=self.manifest['definitions'][tid]
            self.assertEqual((definition['id'],definition['name'],definition['avatar_id'],definition['level']),
                (int(attrs['dwNpcID']),attrs['szName'],int(attrs['iAvatarID']),int(attrs['nLevel'])))
            self.assertEqual((attrs['enumNpcType'],attrs['bFighting']),( 'ET_NPC','FALSE'))
        for k in b['deferred_npc_sources']:self.assertIn(k,self.rules['unsupported'])

    def test_strict_compilers_preserve_all_original_source_controls(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies
        bindings={int(k):v['binding']for k,v in self.policies.items()};life=lifetimes()
        for k in map(str,self.baseline['source_ids']):
            row=self.original['sources'][k]['row'];rule=self.rules['items'][k]
            self.assertEqual(compile_targeted(row,self.mall_catalog.items,bindings,audit['money_limits']),rule)
            self.assertEqual(compile_original(row,self.mall_catalog.items,audit,{},life),rule)
            for field,value in [('preprocess',0),('skill',101),('extra_type',1),('batch_max',2),('condition','return true')]:
                with self.assertRaises(ValueError):compile_targeted(dict(row,**{field:value}),self.mall_catalog.items,bindings,audit['money_limits'])
            with self.assertRaises(ValueError):compile_targeted(dict(row,other_effect=row['other_effect']+';UnknownEffect()'),self.mall_catalog.items,bindings,audit['money_limits'])
            with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,condition='return true'),self.mall_catalog.items,audit,{},life)

    def test_all18_two_levels_flags_default_single_atomic_retry_hot_and_cold(self):
        count=0
        for tid in self.baseline['source_ids']:
            rule=self.rules['items'][str(tid)]
            for level in(rule['min_level'],200):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{level}-{flags}-{batch}';mall,gifts,_=self.connect(tid,level=level,flags=flags,label=label)
                        context,point=self.context(mall,gifts,rule);raw=targeted(mall.actor,point['actor'],batch=batch)
                        mall.persist();before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                        want=previous.expected_gift(mall,gifts,rule,before.items[0],raw,1,rule['grants'],rule.get('wallet_grants',[]))
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase176 save'))as failed:self.assertLess(result(gifts.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                        self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(mall.store.state,want)
                        saved=mall.store.path.read_bytes();context.scene_ready=False;context.npcs.reset()
                        self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(want,saved))
                        cold,handler,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,want);self.assertEqual(result(handler.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
        self.assertEqual(count,144);print('PHASE176_ATOMIC_COLD',count)

    def test_all18_wrong_union_target_unseen_distance_layer_scene_death_pending_and_stale_reject(self):
        count=0
        for tid in self.baseline['source_ids']:
            rule=self.rules['items'][str(tid)];mall,gifts,_=self.connect(tid,label=f'target-{tid}');context,point=self.context(mall,gifts,rule)
            raw=targeted(mall.actor,point['actor'])
            for kind,target in[(0,0),(1,0),(1,mall.actor),(1,point['actor']+1),(2,0),(3,point['actor']),(4,0)]:
                self.stable_reject(mall,gifts,targeted(mall.actor,target,kind=kind));count+=1
            other=next(p for p in context.npcs.by_actor.values()if p['template_id']!=point['template_id'])
            self.prepare_world(context.npcs,other['template_id']);self.stable_reject(mall,gifts,targeted(mall.actor,other['actor']));count+=1
            point=self.prepare_world(context.npcs,rule['npc_gift_target'])
            context.npcs.visible.remove(point['actor']);self.stable_reject(mall,gifts,raw);count+=1;context.npcs.visible.add(point['actor'])
            for dx,dy,z,layer in[(300,0,1000.,0),(0,300,1000.,0),(0,0,1300.,0),(0,0,1000.,1)]:
                self.sample(context.npcs,point['x']+dx,point['y']+dy,z,layer);self.stable_reject(mall,gifts,raw);count+=1
            self.sample(context.npcs,point['x'],point['y']);self.mono[0]+=4
            self.stable_reject(mall,gifts,raw);count+=1;self.sample(context.npcs,point['x'],point['y'])
            context.scene_ready=False;self.stable_reject(mall,gifts,raw);count+=1;context.scene_ready=True
            powers=mall.store.state.powers[0];mall.store.state.powers[0]=(0,powers[1]);self.stable_reject(mall,gifts,raw);count+=1;mall.store.state.powers[0]=powers
            pending=mall.store.state.travel['pending'];mall.store.state.travel['pending']={'phase176':'transition'};self.stable_reject(mall,gifts,raw);count+=1;mall.store.state.travel['pending']=pending
            gifts.region_context=None;self.stable_reject(mall,gifts,raw);count+=1;gifts.region_context=context
            self.sample(context.npcs,point['x']+299,point['y']);self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0,self.events[-3:])
        self.assertEqual(count,324);print('PHASE176_TARGET_REJECTIONS',count)

    def test_all18_original_date_zero_and_explicit_exact_expiry(self):
        self.assertEqual(set(self.baseline['new_lifetimes']),{'2410007'})
        for tid in self.baseline['source_ids']:
            key=str(tid);rule=self.rules['items'][key]
            self.assertEqual(initial_fields(tid,self.wall[0]),(0,0))
            self.assertEqual(lifetimes()[key]['expire_type'],1)
            for flags in(0,1):
                mall,gifts,_=self.connect(tid,flags=flags,label=f'expiry-{tid}-{flags}');_,point=self.context(mall,gifts,rule)
                raw=targeted(mall.actor,point['actor']);draft=deepcopy(mall.store.state);item=replace(draft.items[0],expire_time=int(self.wall[0]));draft.items=[item];mall.store._commit(draft);mall._restore()
                self.stable_reject(mall,gifts,raw)
                with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,self.wall[0])
                self.wall[0]-=1;self.sample(gifts.region_context.npcs,point['x'],point['y'])
                self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0,self.events[-3:]);self.wall[0]+=1

    def test_all18_full_bag_batch_level_cooldown_and_all17_wallet_boundaries(self):
        wallet_cases=0
        for tid in self.baseline['source_ids']:
            rule=self.rules['items'][str(tid)];mall,gifts,_=self.connect(tid,count=2,label=f'controls-{tid}');_,point=self.context(mall,gifts,rule)
            for batch in(2,65535):self.stable_reject(mall,gifts,targeted(mall.actor,point['actor'],batch=batch))
            for action in(7,8):self.stable_reject(mall,gifts,targeted(mall.actor,point['actor'],action=action))
            gifts.role['level']=rule['min_level']-1;self.stable_reject(mall,gifts,targeted(mall.actor,point['actor']));gifts.role['level']=rule['min_level']
            original=deepcopy(mall.store.state)
            full,blocked,_=self.connect(tid,count=2,free=[],label=f'bag-{tid}');_,bag_point=self.context(full,blocked,rule)
            self.stable_reject(full,blocked,targeted(full.actor,bag_point['actor']))
            for grant in rule.get('wallet_grants',[]):
                currency=grant['currency'];cap=next(c['maximum']for c in rule['wallet_capacity_checks']if c['currency']==currency)
                for extra in(1,0):
                    draft=deepcopy(original);draft.wallets[currency]=cap-grant['count']+extra;mall.store._commit(draft);mall._restore();self.sample(gifts.region_context.npcs,point['x'],point['y'])
                    raw=targeted(mall.actor,point['actor'],tick=100+extra)
                    if extra:self.stable_reject(mall,gifts,raw)
                    else:self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0);self.assertEqual(mall.store.state.wallets[currency],cap)
                    wallet_cases+=1
            mall.store._commit(deepcopy(original));mall._restore();self.sample(gifts.region_context.npcs,point['x'],point['y'])
            self.assertEqual(result(gifts.handle_request(0x3e80,targeted(mall.actor,point['actor'],tick=300))),0)
            if rule['cooldown_ms']:self.stable_reject(mall,gifts,targeted(mall.actor,point['actor'],tick=301))
            self.mono[0]+=rule['cooldown_ms']/1000;self.sample(gifts.region_context.npcs,point['x'],point['y'])
            self.assertEqual(result(gifts.handle_request(0x3e80,targeted(mall.actor,point['actor'],tick=301))),0,self.events[-3:])
        self.assertEqual(wallet_cases,34);print('PHASE176_WALLET_BOUNDARIES',wallet_cases)

    def test_world_merge_preserves_every_old_npc_and_all18_measured_visibility(self):
        role=dict(actor_id=281475032260659)
        with patch('gift_targeted_npc_rules.worlds',return_value={}):before=WorldNpcs(role,None,lambda *a,**k:None,expanded=True).catalog
        after=WorldNpcs(role,None,lambda *a,**k:None,expanded=True).catalog
        for mid,(manifest,functions)in before.items():
            new_manifest,new_functions=after[mid];self.assertEqual(new_functions,functions)
            points={p['instance_id']:p for p in new_manifest['npcs']}
            for p in manifest['npcs']:self.assertEqual(points[p['instance_id']],p)
            for key,definition in manifest['definitions'].items():self.assertEqual(new_manifest['definitions'][key],definition)
        self.assertEqual(len(after[10012][0]['npcs'])-len(before[10012][0]['npcs']),18)
        for p in self.manifest['npcs']:
            world=WorldNpcs(role,TerrainBridge(lambda:self.mono[0]),lambda *a,**k:None,manifest=self.manifest,functions=dict(npcs={}),clock=lambda:self.mono[0])
            world.scene_ready(10012);point=world.by_actor[npc_actor_id(10012,p['instance_id'])]
            self.sample(world,point['x'],point['y']);world.poll_replies();self.assertNotIn(point['actor'],world.visible)
            self.prepare_world(world,p['template_id']);self.assertEqual((point['x'],point['y']),(p['position']['x'],p['position']['y']))

    def test_unrelated_gifts_still_reject_every_nonzero_target(self):
        for tid in(1000623,1001020):
            mall,gifts,_=self.connect(tid,label=f'prior-target-{tid}')
            for kind,target in((0,1),(1,281475032260659),(2,1),(3,1),(4,1)):
                self.stable_reject(mall,gifts,targeted(mall.actor,target,kind=kind))

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_all18_both_flags_default_single_original_npc_spawns_and_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        case.fresh=lambda:roles.create_career_handlers(roles.CANDIDATE,lambda *a,**kw:case.events.append((a,kw)),
            terrain=TerrainBridge(lambda:self.mono[0]),partner_record_projection=roles.partner_record_projection)[0]
        role=dict(case.session.roles.roles[0],career=5,level=130);save_roles(case.root/'offline_roles.json',[role])
        session=case.fresh();case.login(session);case.select(session,role);actor=role['actor_id'];store=session.active[2].store
        store.mono_clock=session.gifts.clock=lambda:self.mono[0];store.wall_clock=lambda:self.wall[0]
        session.npcs.clock=lambda:self.mono[0];session.npcs.terrain.clock=lambda:self.mono[0];session.scene_ready=True
        count=0;seen=set();replays=[];nonce=session.session_nonce
        for tid in self.baseline['source_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    self.mono[0]+=5;point=self.prepare_world(session.npcs,rule['npc_gift_target']);draft=deepcopy(store.state)
                    draft.items=[NormalItem(tid,5,1,7,flags=flags)];draft.wallets['bound_silver']=0;store._commit(draft);session.active[2]._restore()
                    raw=targeted(actor,point['actor'],tick=80000+count,batch=batch)
                    want=previous.expected_gift(session.active[2],session.gifts,rule,draft.items[0],raw,1,rule['grants'],rule.get('wallet_grants',[]))
                    self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                    seen.update(i.template_id for i in store.state.items);replays.append(raw);count+=1
        self.assertEqual(count,72);self.assertEqual(seen,set(map(int,self.baseline['targets'])))
        want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0]))):
            cold=case.fresh();cold.session_nonce=nonce;case.login(cold);case.select(cold,role)
        restored=cold.active[2].store
        for field in('items','wallets','receipts','gift_ready_at','next_guid'):self.assertEqual(getattr(restored.state,field),getattr(want,field))
        before,saved=deepcopy(restored.state),restored.path.read_bytes()
        self.assertFalse(cold.scene_ready)
        for raw in replays:self.assertEqual(result(cold.handle_request(0x3e80,raw)),0)
        self.assertEqual((restored.state,restored.path.read_bytes()),(before,saved))
        print('PHASE176_REAL_CAREER',count,'COLD_REPLAYS',len(replays))
