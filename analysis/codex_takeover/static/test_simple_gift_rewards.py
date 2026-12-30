"""商城固定物品与货币：真实目录、批量、重送和原子失败。"""
import copy,json,secrets,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog
from gift_simple_rules import compile_simple
from money_protocol import BOUND_POINTS,STORE_SCORE
from native_gifts import Gifts
from native_items import NormalItem,EquipmentItem
from native_item_lifetime import initial_fields
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,PurchaseStore

ACTOR=281475032260659
ROOT=Path(__file__).resolve().parent.parent

def request(batch=1,tick=1,slot=7,target_type=0,target=None,reward=0,indices=(),amounts=()):
    if target is None:target=bytes({0:4,1:8,2:16,3:8,4:4}[target_type])
    if len(target)!={0:4,1:8,2:16,3:8,4:4}[target_type]:raise ValueError('target length does not match target type')
    if len(indices)!=len(amounts):raise ValueError('selection arrays differ in length')
    body=struct.pack('>BBHB',3,2,slot,target_type)+target+struct.pack('>HHH',batch,reward,len(indices))
    if indices:body+=struct.pack('>'+str(len(indices))+'H',*indices)+struct.pack('>'+str(len(amounts))+'H',*amounts)
    body+=struct.pack('>i',77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body

def consumable_context(mall,row,now):
    from native_consumable_buffs import ConsumableBuffs
    region=row.get('consumable_region')
    map_id=region['map_id'] if region else 1
    area=region['areas'][0] if region else None
    point=(area['x'],area['y']) if area else (0,0)
    class Terrain:
        def player_sample(self,scene,actor,requested_map):
            if requested_map!=map_id:return None
            return {'position':(*point,0,0),'physical_position':point}
    entry=NS(state=None,actor=ACTOR,serial=0,clock=lambda:now)
    session=NS(active=[NS(entry_skills=entry),None,mall],scene_ready=True,instance_id=0,profile={},
        travel=NS(deadline=None,location={'map_id':map_id},terrain=Terrain()),npcs=NS(scene=None))
    session.prepare_fybattle_profile=lambda state:(dict(powers={0:100,1:100},fight=[]),[])
    session.install_fybattle_profile=lambda profile:setattr(session,'profile',profile)
    return ConsumableBuffs(session)

class SimpleRewardsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog();cls.gifts=load_catalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.now=100.
    def attach(self,tid,count=4,name='role',flags=1,career=5,level=200,randbelow=None,wallets=None,equipped=()):
        from threading import RLock
        row=self.gifts['items'].get(str(tid),{})
        context_checks=row.get('context_checks',[])
        region=next((check for check in context_checks if check['kind']=='region'),None)
        if region:
            from gift_context_rules import resources as context_resources
            area=context_resources()['regions'][f"{region['map_id']}:{region['area_id']}"][0]
            map_id=region['map_id'];point=(area['x'],area['y'])
        else:
            map_id=1;point=(0,0)
        class Terrain:
            def player_sample(self,scene,actor,requested_map):
                if requested_map!=map_id:return None
                return {'position':(*point,0,0),'physical_position':point}
        terrain=Terrain()
        class Lease:pass
        owner_lease,peer_lease=Lease(),Lease()
        def peer(lease,gender,x,y):
            return NS(lease=lease,ready=True,member={'gender':gender,'map_id':map_id,'x':x,'y':y,
                'instance':0,'layer':0,'instance_opened_at':0},scene='simple-gift',
                connection=NS(fileno=lambda:1))
        owner_peer=peer(owner_lease,0,*point);other_peer=peer(peer_lease,1,point[0]+1,point[1]+1)
        team_id=1
        registry=NS(lock=RLock(),rooms={team_id:NS(members=(owner_lease,peer_lease))})
        registry._peer=lambda lease,owner=False: owner_peer if lease is owner_lease else other_peer
        team=NS(registry=registry,lease=owner_lease,_publish=lambda:None,
                own_membership=lambda:(team_id,1),member_actor_ids=(ACTOR,ACTOR+1))
        npc_target=row.get('npc_gift_target')
        target_actor=0x0102030405060708
        npcs=NS(scene=None,terrain=terrain,interaction_point=lambda actor:
            {'template_id':npc_target} if npc_target and actor==target_actor else None)
        context=NS(active=[None,None,None],scene_ready=True,instance_id=0,team=team,
            travel=NS(deadline=None,terrain=terrain,location={'map_id':map_id}),npcs=npcs)
        effect=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.now)
        expiry,duration=initial_fields(tid,1700000000.+self.now)
        bag_items={(2,7):NormalItem(tid,5,count,7,flags=flags,expire_time=expiry,expire_duration=duration)}
        if 'finite_cost_item' in row:
            cost=row['finite_cost_item'];amount=row['finite_cost_counts'][0]
            bag_items[(2,8)]=NormalItem(cost,6,amount,8,flags=self.catalog.policies[cost].allowed_flags[0])
        full_bag=any(check['kind']=='free_bag' and check['value'] is False for check in context_checks)
        if full_bag:
            bag_items={(2,pos):NormalItem(2002018,100+pos,1,pos) for pos in range(32) if pos!=7}|bag_items
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),
                 bag=NS(items=bag_items,effect_handler=effect),
                 equipment=equipped,transfers=NS(stack_limits={}))
        factory=lambda *a,**kw:PurchaseStore(*a,**kw,wall_clock=lambda:1700000000.+self.now)
        with patch('native_mall.PurchaseStore',side_effect=factory):
            mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog,wallets=wallets)
        context.active[2]=mall
        model='00000000'+'00'*12
        role=dict(actor_id=ACTOR,career=career,level=level,sex=1,model=model)
        handler=Gifts(mall,role,'test',lambda *a,**kw:None,
                      catalog=self.gifts,clock=lambda:self.now,island_profit_limit=lambda:900000,
                      randbelow=secrets.randbelow if randbelow is None else randbelow,
                      power_inputs=lambda:dict(average=50000,highest_gongli=1000000,highest_zhanli=1000000),
                      region_context=context,
                      consumable_buffs=consumable_context(mall,row,self.now) if 'consumable_buffs' in row else None)
        return mall,handler
    def test_every_new_rule_commits_exact_rewards_reload_and_retry(self):
        from threading import RLock
        from gift_inventory_rules import resources as inventory
        from gift_region_skills import RegionItemSkills, resources as lanterns
        from native_entry_skills import EntrySkills
        from static.test_career_session_integration import PROFILES
        rules=[r for r in self.gifts['items'].values()if r.get('mode')=='native_simple_rewards']
        self.assertGreaterEqual(len(rules),129)
        self.assertTrue({1001653,1001806,1001808,2460222}<={r['id']for r in rules})
        self.assertIn(2490013,{r['id']for r in rules})
        for tid, amount, maximum in ((1001333, 2000000, 1), (1801027, 1500000, 1),
                                     (18010050, 500000, 999), (20200997, 5000000, 1)):
            rule = self.gifts['items'][str(tid)]
            self.assertEqual(rule['wallet_grants'], [dict(currency='bound_silver', count=amount)])
            self.assertEqual(rule['batch_max'], maximum)
        for row in rules:
            with self.subTest(item=row['id']):
                count=min(4,self.catalog.policies[row['id']].stack_limit)
                batch=min(3,row['batch_max'],count);mall,h=self.attach(row['id'],count,name=str(row['id']))
                if 'family_contribution' in row or row.get('family_xiuwei'):
                    social=NS(mall=mall,lock=RLock(),family_for=lambda actor:dict(id=1))
                    h.family_item_context=NS(social=social,player_combat=None,active=[NS(entry_skills=None)],role=h.role)
                if row.get('power_gate',{}).get('use_charm'):
                    h.charm_power_inputs=lambda:dict(average=50000,highest_gongli=1000000,charm=6000,average_charm=5000)
                if 'required_region' in row:
                    region=row['required_region']
                    context=h.region_context
                    context.travel.location['map_id']=region['map_id']
                    if 'item_skill' in row:
                        area=lanterns()['regions'][str(region['area_id'])][0]
                        context.active[0]=NS(entry_skills=EntrySkills(ACTOR,PROFILES[h.role['career']],clock=h.clock))
                        manager=NS(clock=h.clock,cooldowns={},shared_group_records={},shared_group_sources={})
                        h.region_skills=RegionItemSkills(context,manager,mall,h.clock)
                    else:
                        area=inventory()['region_areas'][f"{region['map_id']}:{region['area_id']}"][0]
                    context.travel.terrain.player_sample=lambda scene,actor,mid:dict(
                        position=(area['x'],area['y'],area['z'],0),native_status=dict(battle=dict(known=True,value=False)))
                initial_wallets=dict(mall.store.state.wallets)
                npc_target=row.get('npc_gift_target')
                packet=request(batch,target_type=1,target=(0x0102030405060708).to_bytes(8,'big')) if npc_target else request(batch)
                replies=h.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                expected={row['id']:count-batch}
                for g in row['grants']:expected[g['template_id']]=expected.get(g['template_id'],0)+g['count']*batch
                expected={k:v for k,v in expected.items()if v}
                loaded,_=self.attach(row['id'],count,name=str(row['id']))
                actual={}
                for item in loaded.store.state.items:
                    if not (row['id']==10501034 and item.template_id==2002018):
                        actual[item.template_id]=actual.get(item.template_id,0)+getattr(item,'count',1)
                self.assertEqual(actual,expected)
                for grant in row['wallet_grants']:
                    expected_money=initial_wallets.get(grant['currency'],0)+sum(g['count']*batch for g in row['wallet_grants']if g['currency']==grant['currency'])
                    self.assertEqual(loaded.store.state.wallets[grant['currency']],expected_money)
                    if grant['currency']=='xiuwei':
                        wire=next(p for p in replies if int.from_bytes(p[4:8],'big')==0xd39)
                        self.assertEqual(struct.unpack_from('>Q',wire,12)[0],expected_money)
                    else:
                        wire=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x6cd)
                        currency=grant['currency']
                        if currency.startswith('native_money_'):
                            index=int(currency.removeprefix('native_money_'))
                        else:
                            index={'silver':0,'bound_silver':1,'bound_points':BOUND_POINTS,'score':STORE_SCORE,
                                   'dangjian':5,'tiankui':9,'shenbing_soul':13,'qingmei_tokens':15,'martial_tokens':17,
                                   'langwen_smelt_points':19,'villa_shells':21,'partner_tokens':23}[currency]
                        self.assertEqual(struct.unpack_from('>Q',wire,20+index*8)[0],expected_money)
                if 'island_profit' in row:
                    profit={2490845:10000,9100506:10000,40103330:14000,40102076:14000,9110408:500000}[row['id']]*batch
                    self.assertEqual(loaded.store.state.island_profit,dict(total=profit,weekly=profit,updated=1700000100))
                before=mall.store.path.read_bytes()
                retry=h.handle_request(0x3e80,packet)
                self.assertEqual(mall.store.path.read_bytes(),before)
                if any(g['currency']=='xiuwei'for g in row['wallet_grants']):
                    wire=next(p for p in retry if int.from_bytes(p[4:8],'big')==0xd39)
                    self.assertEqual(struct.unpack_from('>Q',wire,12)[0],mall.store.state.wallets['xiuwei'])
    def test_phase284_pending_simple_routes_open_cold_reload_and_replay_as_one_batch(self):
        ids=json.loads((ROOT/'phase284_simple_gift_routes_20261209/acceptance.json').read_bytes())['scope']['source_ids']
        self.assertEqual(len(ids),20)
        for tick,key in enumerate(ids,1):
            row=self.gifts['items'][key]
            with self.subTest(source=key):
                mall,handler=self.attach(int(key),1,name=key)
                events=[];handler.emit=lambda event,**kwargs:events.append((event,kwargs))
                npc_target=row.get('npc_gift_target')
                packet=request(tick=tick,target_type=1,target=(0x0102030405060708).to_bytes(8,'big')) if npc_target else request(tick=tick)
                replies=handler.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0,events[-1:])
                self.assertFalse(any(item.template_id==int(key) for item in mall.store.state.items))
                self.assertEqual(len(mall.store.state.receipts),1)
                expected={}
                for grant in row['grants']:
                    expected[grant['template_id']]=expected.get(grant['template_id'],0)+grant['count']
                actual={}
                for item in mall.store.state.items:
                    if not (int(key)==10501034 and item.template_id==2002018):
                        actual[item.template_id]=actual.get(item.template_id,0)+getattr(item,'count',1)
                self.assertEqual(actual,expected)
                saved=mall.store.path.read_bytes()
                self.assertEqual(struct.unpack_from('>i',handler.handle_request(0x3e80,packet)[-1],13)[0],0)
                self.assertEqual(saved,mall.store.path.read_bytes())
                reloaded,_=self.attach(int(key),1,name=key)
                live=copy.deepcopy(mall.store.state);cold=copy.deepcopy(reloaded.store.state)
                live.items.sort(key=lambda item:(item.container,item.position,item.guid))
                cold.items.sort(key=lambda item:(item.container,item.position,item.guid))
                self.assertEqual(cold,live)
    def test_phase285_other_registered_runtime_routes_as_one_batch(self):
        classification=json.loads((ROOT/'phase284_simple_gift_routes_20261209/classification_before.json').read_bytes())
        modes=classification['runtime_registered_by_mode']
        excluded={'native_simple_rewards','local_story_quick_eligibility','offline_original_quick_events'}
        ids=[(mode,key) for mode,keys in modes.items() if mode not in excluded for key in keys]
        self.assertEqual(len(ids),47)
        for tick,(mode,key) in enumerate(ids,1):
            row=self.gifts['items'][key]
            with self.subTest(mode=mode,source=key):
                career=(row.get('program_careers') or [v['career'] for v in row.get('career_variants',[]) ] or [5])[0]
                level=max(1,row.get('min_level',1))
                if row.get('level_variants'):
                    level=row['level_variants'][0]['min_level']
                equipped=()
                if row.get('offline_equipped_policy'):
                    career=1
                    equipped=(EquipmentItem(6009022,9,2,self.catalog.policies[6009022].durability,container=1,flags=1),)
                flags=self.catalog.policies[int(key)].allowed_flags[0]
                wallets=dict(points=0,bound_points=0,score=0)
                mall,handler=self.attach(int(key),1,name=f'phase285-{key}',flags=flags,
                    career=career,level=level,randbelow=lambda upper:0,wallets=wallets,equipped=equipped)
                events=[];handler.emit=lambda event,**kwargs:events.append((event,kwargs))
                indices=amounts=()
                if mode=='native_select' and row.get('multi_select')==1:
                    chosen=row['choose_num'];indices=tuple(range(chosen));amounts=(1,)*chosen
                packet=request(tick=tick,indices=indices,amounts=amounts)
                replies=handler.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0,events[-1:])
                self.assertEqual(len(mall.store.state.receipts),1)
                opened=[payload for event,payload in events if event=='gift_opened' and payload['template_id']==int(key)]
                self.assertEqual(len(opened),1)
                if mode=='native_finite_use_rewards':
                    source=next(item for item in mall.store.state.items if item.template_id==int(key))
                    self.assertEqual(source.use_count,row['finite_uses']-1)
                else:
                    self.assertFalse(any(item.template_id==int(key) for item in mall.store.state.items))
                saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                self.assertEqual(struct.unpack_from('>i',handler.handle_request(0x3e80,packet)[-1],13)[0],0)
                self.assertEqual(state,mall.store.state);self.assertEqual(saved,mall.store.path.read_bytes())
                reloaded,_=self.attach(int(key),1,name=f'phase285-{key}',flags=flags,
                    career=career,level=level,randbelow=lambda upper:0,wallets=wallets,equipped=equipped)
                live=copy.deepcopy(mall.store.state);cold=copy.deepcopy(reloaded.store.state)
                live.items.sort(key=lambda item:(item.container,item.position,item.guid))
                cold.items.sort(key=lambda item:(item.container,item.position,item.guid))
                self.assertEqual(cold,live)
    def test_nine_recovered_boxes_keep_original_unbound_reward_semantics(self):
        ids=(1801439,1801646,2490862,2490273,3000127,2490255,2490670,2490241,2490669)
        for tid in ids:
            with self.subTest(item=tid):
                rule=self.gifts['items'][str(tid)]
                self.assertEqual(rule['binding'],0)
                mall,h=self.attach(tid,1,name=str(tid),flags=0)
                replies=h.handle_request(0x3e80,request())
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                expected={g['template_id']:int(g['binding']==2)for g in rule['grants']}
                self.assertEqual({i.template_id:i.flags for i in mall.store.state.items},expected)
                loaded,_=self.attach(tid,1,name=str(tid),flags=0)
                self.assertEqual({i.template_id:i.flags for i in loaded.store.state.items},expected)

    def test_original_additional_currency_gift_limits_rollback_and_wire(self):
        from gift_simple_rules import VILLA_SHELLS_LIMIT_NOTICE
        from money_protocol import build_money_sync

        cases=((182446,'villa_shells',21,300000,500,3),
               (1801040,'martial_tokens',17,100000,100,1),
               (1801434,'villa_shells',21,300000,100,1),
               (2490979,'partner_tokens',23,100000,10,1))
        for tid,currency,index,cap,amount,batch in cases:
            with self.subTest(template=tid):
                mall,handler=self.attach(tid,batch+1,name=f'additional-{tid}')
                request_body=request(batch)
                proposed=copy.deepcopy(mall.store.state)
                proposed.wallets[currency]=cap-amount*batch+1
                mall.store._commit(proposed)
                saved=mall.store.path.read_bytes()
                failed=handler.handle_request(0x3e80,request_body)
                self.assertEqual(struct.unpack_from('>i',failed[-1],13)[0],-120008)
                if tid==182446:
                    self.assertIn(VILLA_SHELLS_LIMIT_NOTICE.encode(),failed[0])
                self.assertEqual(mall.store.path.read_bytes(),saved)

                proposed=copy.deepcopy(mall.store.state)
                proposed.wallets[currency]-=1
                mall.store._commit(proposed)
                saved=mall.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace',side_effect=OSError('currency write failed')):
                    io_failed = handler.handle_request(0x3e80,request_body)
                    self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                    self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.assertEqual(mall.store.state.wallets[currency],cap-amount*batch)

                mall.money_template=build_money_sync(ACTOR,tuple(range(38)),negative=tuple(range(38,76)),
                    weekly=[(i,1,2,3,4,5) for i in range(38)])
                expected=bytearray(mall.money())
                struct.pack_into('>Q',expected,20+index*8,cap)
                result=handler.handle_request(0x3e80,request_body)
                self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                self.assertIn(bytes(expected),result)
                self.assertEqual(mall.store.state.wallets[currency],cap)
                self.assertEqual(mall.store.state.items[0].count,1)
                saved=mall.store.path.read_bytes()
                self.assertIn(bytes(expected),handler.handle_request(0x3e80,request_body))
                self.assertEqual(mall.store.path.read_bytes(),saved)
                cold,_=self.attach(tid,batch+1,name=f'additional-{tid}')
                self.assertEqual(cold.store.state.wallets[currency],cap)
                self.assertEqual(cold.store.state.items[0].count,1)

    def test_original_outer_gifts_deliver_usable_villa_shells(self):
        for gift,tid,quantity,amount in ((88646,1801434,5,100),(88648,182446,1,500),(88657,182446,1,500)):
            with self.subTest(gift=gift):
                mall,handler=self.attach(gift,1,name=f'shell-source-{gift}')
                packets=handler.handle_request(0x3e80,request())
                self.assertEqual(struct.unpack_from('>i',packets[-1],13)[0],0)
                reward=next(i for i in mall.store.state.items if i.template_id==tid)
                self.assertEqual(reward.count,quantity)
                packets=handler.handle_request(0x3e80,request(tick=2,slot=reward.position))
                self.assertEqual(struct.unpack_from('>i',packets[-1],13)[0],0)
                self.assertEqual(mall.store.state.wallets['villa_shells'],amount)
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==tid),quantity-1)
    def test_original_money19_grants_sync_exact_slot_and_preserve_other_money_metadata(self):
        from money_protocol import build_money_sync
        for tid,amount in((1001653,300),(1001806,1000),(1001808,100),(2460222,500)):
            for flags in(0,1):
                with self.subTest(item=tid,source_flags=flags):
                    name=f'money19-{tid}-{flags}';mall,h=self.attach(tid,1,name=name,flags=flags)
                    proposed=copy.deepcopy(mall.store.state);proposed.wallets['langwen_smelt_points']=17
                    mall.store._commit(proposed)
                    mall.money_template=build_money_sync(ACTOR,list(range(38)),negative=list(range(100,138)),
                        weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],
                        accumulated=[(i,i+6,i+7,i+8,i+9)for i in range(38)])
                    expected=bytearray(mall.money());struct.pack_into('>Q',expected,20+19*8,17+amount)
                    bound=sum(g['count']for g in self.gifts['items'][str(tid)]['wallet_grants']if g['currency']=='bound_silver')
                    if bound:struct.pack_into('>Q',expected,20+8,bound)
                    result=h.handle_request(0x3e80,request())
                    self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                    self.assertEqual(next(p for p in result if int.from_bytes(p[4:8],'big')==0x6cd),bytes(expected))
                    loaded,h2=self.attach(tid,1,name=name,flags=flags)
                    self.assertEqual(loaded.store.state.wallets['langwen_smelt_points'],17+amount)
                    before=loaded.store.path.read_bytes();self.assertEqual(struct.unpack_from('>i',h2.handle_request(0x3e80,request())[-1],13)[0],0)
                    self.assertEqual(loaded.store.path.read_bytes(),before)
    def test_money19_overflow_full_bag_and_failed_save_do_not_partially_grant_bundle(self):
        for kind in('points_overflow','silver_capacity','full_bag','disk'):
            with self.subTest(failure=kind):
                mall,h=self.attach(1001653,1,name=kind);proposed=copy.deepcopy(mall.store.state)
                if kind=='points_overflow':proposed.wallets['langwen_smelt_points']=MAX_MONEY-299
                if kind=='silver_capacity':proposed.wallets['bound_silver']=500000000000-35000000+1
                if kind=='full_bag':
                    proposed.items.extend(NormalItem(2002018,100+slot,9999,slot)for slot in range(32)if slot!=7)
                mall.store._commit(proposed);mall._restore();before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                if kind=='disk':
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
                        io_failed = h.handle_request(0x3e80,request())
                        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                        self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                else:self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
                self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
    def test_unconditional_batch_money_checks_complete_original_bound_silver_capacity(self):
        rule=self.gifts['items']['1001913'];self.assertNotIn('condition',rule)
        self.assertEqual(rule['wallet_capacity_checks'][0]['maximum'],500000000000)
        total=sum(g['count']for g in rule['wallet_grants']if g['currency']=='bound_silver')*3
        for over in(0,1):
            mall,h=self.attach(1001913,4,name=f'batch-cap-{over}')
            proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=500000000000-total+over
            mall.store._commit(proposed);before=mall.store.path.read_bytes()
            ret=struct.unpack_from('>i',h.handle_request(0x3e80,request(batch=3))[-1],13)[0]
            if over:self.assertLess(ret,0);self.assertEqual(mall.store.path.read_bytes(),before)
            else:self.assertEqual(ret,0);self.assertEqual(mall.store.state.wallets['bound_silver'],500000000000)
    def test_original_money19_ten_million_capacity_checks_complete_batch_before_consumption(self):
        for tid,amount,batch in((1001653,300,1),(1001806,1000,1),(1001808,100,3),(2460222,500,3)):
            row=self.gifts['items'][str(tid)]
            limit=next(c for c in row['wallet_capacity_checks']if c['currency']=='langwen_smelt_points')
            self.assertEqual(limit['maximum'],10000000)
            for over in(0,1):
                with self.subTest(item=tid,over=over):
                    mall,h=self.attach(tid,batch,name=f'money19-cap-{tid}-{over}')
                    proposed=copy.deepcopy(mall.store.state);proposed.wallets['langwen_smelt_points']=10000000-amount*batch+over
                    mall.store._commit(proposed);before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                    ret=struct.unpack_from('>i',h.handle_request(0x3e80,request(batch=batch))[-1],13)[0]
                    if over:
                        self.assertLess(ret,0);self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
                    else:self.assertEqual(ret,0);self.assertEqual(mall.store.state.wallets['langwen_smelt_points'],10000000)
    def test_money19_bundle_on_complete_reported_role_copy_preserves_104_slots_and_other_progress(self):
        fixture=Path(__file__).parent/'items/reported_discard_input_20261111.json'
        (self.root/'complete.mall.json').write_bytes(fixture.read_bytes())
        mall,h=self.attach(1001653,1,name='complete');proposed=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in proposed.items}
        slot=next(pos for pos in range(proposed.bag_slots)if(2,pos)not in occupied)
        proposed.items.append(NormalItem(1001653,proposed.next_guid,1,slot,flags=1));proposed.next_guid+=1
        mall.store._commit(proposed);mall._restore();before=copy.deepcopy(mall.store.state)
        self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request(slot=slot))[-1],13)[0],0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets['langwen_smelt_points'],before.wallets.get('langwen_smelt_points',0)+300)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+35000000)
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        after.items=before.items;after.wallets=before.wallets;after.receipts=before.receipts;after.next_guid=before.next_guid
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,1001653:self.now+self.gifts['items']['1001653']['cooldown_ms']/1000})
        after.gift_ready_at=before.gift_ready_at
        self.assertEqual(after,before)
    def test_money19_bundle_coordinator_route_uses_same_wallet_and_store(self):
        sys.path.insert(0,str(Path(__file__).parent))
        from test_career_session_integration import CareerSessionTests
        from gm_core import execute
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role)
            mall=case.session.active[2]
            execute(mall,dict(action='grant',template_id=1001653,count=1,bound=1),'8'*32)
            source=next(i for i in mall.store.state.items if i.template_id==1001653)
            body=struct.pack('>BBHBIHHHi',3,2,source.position,0,0,1,0,0,77)
            packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,role['actor_id'],0x3e80)+body
            before=mall.store.state.wallets.get('langwen_smelt_points',0)
            reply=case.session.handle_request(0x3e80,packet)
            self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
            self.assertEqual(mall.store.state.wallets['langwen_smelt_points'],before+300)
            self.assertFalse(any(i.template_id==1001653 for i in mall.store.state.items))
        finally:case.tearDown()
    def test_original_bind_get_typo_repair_keeps_all_rewards_bound(self):
        rows=[r for r in self.gifts['items'].values()if r.get('binding_token_repair')]
        self.assertEqual(len(rows),63)
        for row in rows:
            with self.subTest(item=row['id']):
                self.assertEqual(row['binding'],2)
                mall,h=self.attach(row['id'],1,name=str(row['id']),flags=0)
                self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
                self.assertTrue(mall.store.state.items)
                self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
    def test_numeric_bind_get_boxes_bind_every_reward_from_either_source_flag(self):
        expected={1801519:{8103254:1},1801566:{8103855:1},1801680:{8101648:1},1801681:{8101752:1,8101753:1,8101754:1,8101755:1,20182874:1},
                  1801682:{8103097:1},1801683:{6100730:1},3000475:{8103958:1},
                  1801685:{8105850:1},1801686:{8105851:1},3000463:{8105751:1},3000464:{8105750:1},
                  18031393:{18031387:5},18031394:{18031387:50},18031395:{18031387:100},
                  18031417:{18031388:5},18031418:{18031388:50},18031419:{18031388:100},
                  2491135:{8106673:1,8106674:1,8106675:1,8106676:1,8106677:1,2020136:1},
                  2491181:{8106771:1,8106772:1,8106773:1,8106774:1,8106775:1,2020144:1}}
        rules={r['id']:r for r in self.gifts['items'].values()
               if r.get('binding_token_normalization')=='numeric_bind_get_2_to_true'}
        cases=[(tid,0,items) for tid,items in expected.items()]
        cases.extend(((1801727,0,{8101832:1}),(1801727,1,{8101830:1})))
        self.assertEqual(set(rules),{tid for tid,_,_ in cases})
        policies=json.loads((Path(__file__).resolve().parents[1]/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        for tid,draw,items in cases:
            for flags in(0,1):
                with self.subTest(item=tid,flags=flags,draw=draw):
                    self.assertEqual(rules[tid]['binding'],policies[str(tid)]['binding'])
                    name=f'enum-{tid}-{flags}-{draw}'
                    mall,h=self.attach(tid,1,name=name,flags=flags,randbelow=lambda n:draw)
                    reply=h.handle_request(0x3e80,request())
                    self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                    self.assertEqual({i.template_id:getattr(i,'count',1)for i in mall.store.state.items},items)
                    self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
                    loaded,_=self.attach(tid,1,name=name,flags=flags)
                    self.assertEqual(loaded.store.state.items,mall.store.state.items)
    def test_currency_disk_failure_overflow_and_overuse_keep_source(self):
        mall,h=self.attach(1001913);mall.persist();before=mall.store.path.read_bytes()
        for batch in (5,1000):
            self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(batch))[-1],13)[0],0)
            self.assertEqual(mall.store.path.read_bytes(),before)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed = h.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertEqual(mall.items.bag.items[(2,7)].count,4)
        proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=MAX_MONEY;mall.store._commit(proposed)
        before=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
    def test_bound_silver_gifts_record_weekly_progress_atomically_once(self):
        for tid,batch in ((1001913,2),(1002392,1)):
            with self.subTest(template=tid):
                name=f'weekly-{tid}';mall,h=self.attach(tid,4,name=name)
                h.role['level']=7
                mall.persist();before=mall.store.path.read_bytes()
                initial=copy.deepcopy(mall.store.state)
                packet=request(batch)
                with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
                    failed=h.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',failed[-1],13)[0],-120008)
                self.assertEqual(mall.store.path.read_bytes(),before)
                self.assertEqual(mall.store.state,initial)
                replies=h.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                credited=mall.store.state.wallets['bound_silver']-initial.wallets.get('bound_silver',0)
                self.assertGreater(credited,0)
                self.assertEqual(mall.store.state.weekly_calendar['statistics'].get('4294',0),credited)
                committed=mall.store.path.read_bytes()
                h.handle_request(0x3e80,packet)
                self.assertEqual(mall.store.path.read_bytes(),committed)
                loaded,h2=self.attach(tid,4,name=name)
                h2.role['level']=7
                self.assertEqual(loaded.store.state.weekly_calendar,mall.store.state.weekly_calendar)
                self.assertEqual(loaded.store.state.wallets,mall.store.state.wallets)
                self.assertEqual({(i.container,i.position):i for i in loaded.store.state.items},
                                 {(i.container,i.position):i for i in mall.store.state.items})
                h2.handle_request(0x3e80,packet)
                self.assertEqual(loaded.store.path.read_bytes(),committed)
                self.now+=self.gifts['items'][str(tid)]['cooldown_ms']/1000+1
                replies=h2.handle_request(0x3e80,request(1,tick=2))
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                total=loaded.store.state.wallets['bound_silver']-initial.wallets.get('bound_silver',0)
                self.assertGreater(total,credited)
                self.assertEqual(loaded.store.state.weekly_calendar['statistics']['4294'],total)

    def test_bound_silver_weekly_wire_limit_preserves_full_gift_money(self):
        from weekly_calendar_events import prepare
        from weekly_calendar_state import MAX_COUNTER
        for tid,batch,previous,old_week in ((18050110,20,0,False),
                                            (1001913,1,MAX_COUNTER-50000,False),
                                            (1001913,1,MAX_COUNTER,True)):
            with self.subTest(template=tid,previous=previous,old_week=old_week):
                mall,h=self.attach(tid,batch,name=f'weekly-limit-{tid}-{old_week}')
                h.role['level']=7
                state=copy.deepcopy(mall.store.state)
                now=mall.store.wall_clock()
                prepare(state,7,now-7*86400 if old_week else now)
                state.weekly_calendar['statistics']['4294']=previous
                mall.store._commit(state)
                replies=h.handle_request(0x3e80,request(batch))
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                amount=sum(g['count']for g in self.gifts['items'][str(tid)]['wallet_grants']
                           if g['currency']=='bound_silver')*batch
                self.assertEqual(mall.store.state.wallets['bound_silver'],amount)
                self.assertEqual(mall.store.state.weekly_calendar['statistics']['4294'],
                                 min(MAX_COUNTER,amount+(0 if old_week else previous)))

    def test_compiler_does_not_drop_unknown_effect_or_condition(self):
        row=json.loads((Path(__file__).parent/'gifts/item_gift_rows.json').read_bytes())['items']['1001913']
        for change in (dict(other_effect=row['other_effect']+'ItemGiftDropReward(1)'),
                       dict(other_effect='LuaAddActorMoney(37,100)'),dict(condition='return HasVIP()'),
                       dict(other_effect='AddGoods(1001913,1,ture)'),
                       dict(other_effect='LuaAddActorMoney(1,100,2)'),
                       dict(other_effect='AddGoods(1001913,1,0)'),
                       dict(other_effect='AddGoods(1001913,1);LuaAddActorMoney(1,100*GetItemBatchUseCount())')):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.catalog.items,{1001913:0})
    def test_mixed_currency_and_item_reward_full_bag_is_atomic(self):
        mall,h=self.attach(3000391)
        for slot in range(32):
            if slot!=7:mall.items.bag.items[(2,slot)]=NormalItem(2002018,100+slot,9999,slot)
        mall.persist();before=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertEqual(mall.items.bag.items[(2,7)].count,4)

    def test_original_currency_condition_checks_complete_reward_before_consumption(self):
        ids={1001332,1001333,1400040,2490274,2490569,2490626,2490627,2490735,
             2490658,2490659,2491407,2491408,2491409,
             1801105,1801107,1801323,2490579,2490582,2490649,2490651,
             1801106,2490580,2490581,2490650,1801322,1801324,2490679}
        rows=[r for r in self.gifts['items'].values()if r['id']in ids and r.get('condition')and r.get('wallet_capacity_checks')and any(g['currency']=='bound_silver'for g in r['wallet_grants'])]
        self.assertEqual({r['id']for r in rows},ids)
        for row in rows:
            total=sum(g['count']for g in row['wallet_grants']if g['currency']=='bound_silver')
            check=row['wallet_capacity_checks'][0]
            self.assertEqual(check['maximum'],500000000000)
            for delta in (0,1):
                with self.subTest(item=row['id'],over_capacity=delta):
                    mall,h=self.attach(row['id'],1,name=f'capacity-{row["id"]}-{delta}')
                    proposed=copy.deepcopy(mall.store.state)
                    proposed.wallets['bound_silver']=check['maximum']-max(total,check['required'])+delta
                    mall.store._commit(proposed);before=mall.store.path.read_bytes()
                    result=h.handle_request(0x3e80,request())
                    if delta:
                        self.assertLess(struct.unpack_from('>i',result[-1],13)[0],0)
                        if row['id'] in (1001332,1001333):self.assertIn('无法获得更多碎银。'.encode(),b''.join(result))
                        self.assertEqual(mall.store.path.read_bytes(),before)
                        self.assertEqual(mall.items.bag.items[(2,7)].count,1)
                    else:
                        self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                        self.assertEqual(mall.store.state.wallets['bound_silver'],check['maximum']-max(total,check['required'])+total)
        self.assertEqual(next(r for r in rows if r['id']==2490627)['wallet_capacity_checks'][0]['required'],10000000)

if __name__=='__main__':unittest.main()
