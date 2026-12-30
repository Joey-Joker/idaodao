"""商城可达神兵/精工材料的真实处理器事务验证；只写系统临时角色档。"""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,hashlib,json,struct,tempfile
import native_inventory_store as store_io
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,Offer
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog,DEFAULT_CATALOG
from shenbing_state import default_progress
from native_cultivation import Cultivation
from cultivation_adapters import adapters
from native_longzhu import normalize
import native_equipment_growth as growth
from native_growth_profile import compose_profile
from progression_state import scaled_powers
from career_profiles import load_profiles
import xinfa_catalog as xinfa
from native_xinfa import quote as xinfa_quote
import native_zhenpai as zhenpai

HERE=Path(__file__).resolve().parent
ACTOR=281475032260659
ROLE=dict(actor_id=ACTOR,career=5,level=200)
NOW=1700000100.
DEST=HERE/'static/mall/growth_material_verification_20261112.json'

def packet(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body
def totals(state):return Counter({tid:sum(i.count for i in state.items if i.template_id==tid)for tid in {i.template_id for i in state.items}})

def run():
    catalog=MallCatalog();shen=ShenbingCatalog();base=load_profiles(200)[5]
    usage=json.loads((HERE/'static/mall/usage_audit_20261111.json').read_bytes())
    reachable={r['id']for r in usage['item_details']}
    shen_ids={tid for rows in (shen.levels,shen.child_levels)for row in rows.values()
        for tid,num in zip(row['dwCostItemIdArray'],row['m_nCostItemNumArray'])if num>0 and tid in reachable}
    growth_rows={r['nItemID']:r for r in growth.resources()['EquipMaterialTable']if r['nItemID']in reachable}
    assert len(shen_ids)==69 and len(growth_rows)==14,(len(shen_ids),len(growth_rows))
    sources=[Path(__file__),DEFAULT_CATALOG,growth.SOURCE,HERE/'static/mall/catalog.json',HERE/'static/mall/item_catalog.json',
        *[HERE/name for name in ('native_shenbing.py','native_shenbing_catalog.py','native_shenbing_profile.py',
        'native_shenbing_fx.py','native_shenbing_runtime_support.py','native_shenbing_rewards.py',
        'native_equipment_growth.py','native_longzhu.py','native_cultivation.py','cultivation_adapters.py',
        'native_purchase_store.py','native_inventory_store.py','native_mall.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json',
        'native_growth_profile.py','equipment_growth_protocol.py','shenbing_protocol.py','shenbing_state.py')]]
    sources.extend(HERE/name for name in ('xinfa_catalog.py','native_xinfa.py','xinfa_protocol.py','xinfa_exchange.py',
        'static/xinfa/catalog.json','native_zhenpai.py','zhenpai_protocol.py','static/zhenpai/catalog.json'))
    hashes={p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}
    writes=set();writer=store_io.atomic_replace;cases=[];covered=set()
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary inventory write: '+str(dest))
        writes.add(str(dest));return writer(source,target)
    with tempfile.TemporaryDirectory(prefix='tianya_material_verification_')as temp,patch.object(store_io,'atomic_replace',side_effect=guarded):
        root=Path(temp)
        def attach(name):
            owner=NS(actor=ACTOR,save_path=root/(name+'.json'),bag=NS(items={},
                effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
            mall=Mall(owner,name,lambda *a,**kw:None,catalog=catalog)
            mall.store.wall_clock=lambda:NOW;mall.store.mono_clock=lambda:100.
            return mall
        def seed(mall,materials,progress=None,*,bound=1):
            state=copy.deepcopy(mall.store.state)
            state.items=[];state.wallets.update(silver=10**9,bound_silver=10**9,shenbing_soul=10**9)
            if progress is not None:state.shenbing=copy.deepcopy(progress)
            for material in [*materials,dict(template_id=2002018,count=8)]:
                offer=Offer('fixture.'+str(material['template_id']),material['template_id'],material['count']+1,'points',0,bound)
                mall.store._deliver(state,offer,1)
            mall.store._commit(state);mall._restore();return copy.deepcopy(state)
        def prepare(mall,progress,**kwargs):
            view=compose_profile(base,mall.store.state,**kwargs,**progress)
            return view,scaled_powers(mall.store.state.powers,view)
        def reload(mall):
            loaded=PurchaseStore(mall.store.path,ACTOR,catalog.policies,wall_clock=lambda:NOW,mono_clock=lambda:100.)
            expected=copy.deepcopy(mall.store.state);expected.items.sort(key=lambda i:(i.container,i.position))
            assert loaded.state==expected,[(k,str(v)[:350],str(getattr(loaded.state,k))[:350])for k,v in vars(expected).items()if v!=getattr(loaded.state,k)]
        operations=[]
        for sid in sorted(shen.shenbing):operations.append(('activate_shenbing',sid,default_progress()))
        operations.extend([
            ('levelup_shenbing',1,dict(rows={1:dict(level=0,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)),
            ('levelup_zhiliao',101,dict(rows={1:dict(level=0,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)),
            ('levelup_shenbing',6,dict(rows={6:dict(level=19,zhiliao={z:dict(level=20,timestamp=0)for z in shen.shenbing[6]['m_nZhiliaoIdArray']},zhuhun=1)},qls_enabled=0,last_toggle=0))])
        mids=dict(activate_shenbing=0x76c1,levelup_shenbing=0x76c5,levelup_zhiliao=0x76c7)
        for index,(action,value,progress)in enumerate(operations):
            plan=shen.quote(ROLE,progress,dict(action=action,value=value),NOW)
            if not any(g['template_id']in shen_ids for g in plan['materials']):continue
            tids={g['template_id']for g in plan['materials']};covered.update(tids)
            for bound in (0,1):
                mall=attach(f'shen-{index}-{bound}');before=seed(mall,plan['materials'],progress,bound=bound)
                events=[];h=Shenbing(mall,ROLE,'materials',lambda k,**v:events.append((k,v)),catalog=shen,wall_clock=lambda:NOW,
                    prepare_profile=lambda p:prepare(mall,dict(shenbing=p)))
                mid=mids[action];raw=packet(mid,struct.pack('>i',value))
                replies=h.handle_request(mid,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==mid+1)
                assert int.from_bytes(ack[12:16],'big',signed=True)==0,(action,value,events)
                expected=totals(before);expected.subtract({g['template_id']:g['count']for g in plan['materials']})
                assert totals(mall.store.state)==expected
                assert mall.store.state.shenbing==plan['target']
                assert mall.store.state.wallets['bound_silver']==before.wallets['bound_silver']-min(before.wallets['bound_silver'],plan['costs']['silver_total'])
                assert mall.store.state.wallets['shenbing_soul']==before.wallets['shenbing_soul']-plan['costs']['shenbing_soul']
                assert mall.store.state.equipped==before.equipped and mall.store.state.installed_bags==before.installed_bags
                reload(mall);saved=mall.store.path.read_bytes();h.handle_request(mid,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:h.handle_request(mid,raw)
                    except OSError:pass
                    else:raise AssertionError('Disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                for tid in tids:
                    missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id!=tid]
                    mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes()
                    replies=h.handle_request(mid,raw)
                    assert int.from_bytes(replies[0][12:16],'big',signed=True)!=0
                    assert mall.store.state==missing and mall.store.path.read_bytes()==saved
                cases.append(dict(system='shenbing',action=action,value=value,source=plan['source'],materials=plan['materials'],bound=bound,
                    result='consume_profile_reload_replay_disk_failure_each_missing_material_pass'))
        assert covered==shen_ids,(sorted(shen_ids-covered),sorted(covered-shen_ids))
        print('verified Shenbing transaction paths',len(cases),flush=True)
        for tid,row in sorted(growth_rows.items()):
            for action,mid in (('jinggong',0x4330),('zhuomo',0x4336)):
                params=growth.resources()['EquipEnhanceParam'][0]
                slot=next(p for p in row['nPosArray']if p in params['nEnhancePosArray'if action=='jinggong'else'nJiangXinPosArray'])
                mall=attach(f'growth-{tid}-{action}');seed(mall,[dict(template_id=tid,count=1)])
                state=copy.deepcopy(mall.store.state);state.cultivation['longzhu']=normalize({},5);mall.store._commit(state);mall._restore()
                before=copy.deepcopy(state);item=next(i for i in state.items if i.template_id==tid)
                role=dict(ROLE,inventory=[asdict(i)for i in state.items]);command=dict(action=action,slot=slot,material_container=2,material_position=item.position,count=1)
                expected=growth.quote(role,state.cultivation['longzhu'],command,NOW)
                h=Cultivation(mall,ROLE,'material-growth',lambda *a,**kw:None,adapters=adapters(ROLE),clock=lambda:NOW,
                    prepare_profile=lambda p,**kw:prepare(mall,dict(cultivation=p),**kw))
                raw=packet(mid,struct.pack('>HBHH',slot,2,item.position,1));replies=h.handle_request(mid,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==mid+1)
                assert ack[12:16]==bytes(4),(tid,action,ack.hex())
                assert totals(mall.store.state)[tid]==totals(before)[tid]-expected['consumes'][0]['count']
                assert mall.store.state.cultivation['longzhu']==expected['progress']
                assert mall.store.state.wallets['bound_silver']==before.wallets['bound_silver']-expected['costs']['silver_total']
                reload(mall);saved=mall.store.path.read_bytes();h.handle_request(mid,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:h.handle_request(mid,raw)
                    except OSError:pass
                    else:raise AssertionError('Growth disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                cases.append(dict(system='equipment_growth',action=action,template_id=tid,slot=slot,result=expected['growth_result'],
                    validation='consume_profile_reload_replay_disk_failure_pass'))
        for cycle,node in ((1,0),(3,5)):
            source=xinfa.yanxi_rows(1001,cycle)[node]
            materials=[dict(template_id=tid,count=num)for tid,num in zip(xinfa.array(source,'m_nCostItemID'),xinfa.array(source,'m_nCostItemNum'))]
            for bound in (0,1):
                mall=attach(f'xinfa-{cycle}-{node}-{bound}');seed(mall,materials,bound=bound)
                state=copy.deepcopy(mall.store.state)
                row=dict(id=1001,source_id=510,source_position=0,cycle=cycle,bitmap=[0]*(max(xinfa.yanxi_rows(1001,cycle))+1))
                state.cultivation['xinfa']=dict(bag={'0':dict(id=510,exp=0,level=0,cycle=0,primary=[0]*8)},
                    new_bag={'0':row},pages_new={'0':{'0':0}},pages={},page=0)
                mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                command=dict(mid=0x4572,position=0,node=node)
                expected=xinfa_quote(ROLE,state.cultivation['xinfa'],command,NOW)
                h=Cultivation(mall,ROLE,'xinfa-materials',lambda *a,**kw:None,adapters=adapters(ROLE),clock=lambda:NOW,
                    prepare_profile=lambda p,**kw:prepare(mall,dict(cultivation=p),**kw))
                raw=packet(0x4572,struct.pack('>iB',0,node));replies=h.handle_request(0x4572,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x4573)
                assert ack[12:16]==bytes(4),(cycle,node,ack.hex())
                expected_totals=totals(before);expected_totals.subtract({g['template_id']:g['count']for g in materials})
                assert totals(mall.store.state)==expected_totals
                assert mall.store.state.cultivation['xinfa']==expected['progress']
                assert mall.store.state.wallets['silver']==before.wallets['silver']-expected['costs']['silver']
                reload(mall);saved=mall.store.path.read_bytes();h.handle_request(0x4572,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:h.handle_request(0x4572,raw)
                    except OSError:pass
                    else:raise AssertionError('Xinfa disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                for material in materials:
                    missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id!=material['template_id']]
                    mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes()
                    replies=h.handle_request(0x4572,raw)
                    assert next(p for p in replies if int.from_bytes(p[4:8],'big')==0x4573)[12:16]!=bytes(4)
                    assert mall.store.state==missing and mall.store.path.read_bytes()==saved
                cases.append(dict(system='xinfa',action='yanxi',value=dict(xinfa_id=1001,cycle=cycle,node=node),bound=bound,materials=materials,
                    source=dict(table='XinFa2YanxiTable',xinfa_id=1001,cycle=cycle,node=node),
                    validation='consume_profile_reload_replay_disk_failure_each_missing_material_pass'))
        potential={}
        for source in xinfa.rows('XinFaExchangeTable'):
            tid=xinfa.integer(source,'m_nItemID')
            if tid in (150261,16339,150245,16340,16342):potential.setdefault(tid,source)
        assert set(potential)=={150261,16339,150245,16340,16342}
        for tid,source in potential.items():
            sid=xinfa.integer(source,'m_nXinFaID');unit=xinfa.integer(source,'m_nItemNum');value=xinfa.integer(source,'m_nValue')
            assert unit==1 and source['m_bTupoLimitType']=='E_ITEM_USE_TUPO_LIMIT_TYPE_BOTH'
            for bound in (0,1):
                mall=attach(f'potential-{tid}-{bound}');seed(mall,[dict(template_id=tid,count=3)],bound=bound)
                state=copy.deepcopy(mall.store.state)
                state.cultivation['xinfa']=dict(bag={'0':dict(id=sid,exp=0,level=0,cycle=0,primary=[0]*8,peiyang_value=7)},pages={},page=0)
                mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                item=next(i for i in state.items if i.template_id==tid)
                command=dict(mid=0x459f,position=0,item_id=tid,items=[dict(position=item.position,count=2)],sheet_id=0,sheets=[],materials=[])
                expected=xinfa_quote(dict(ROLE,inventory=[asdict(i)for i in state.items]),state.cultivation['xinfa'],command,NOW)
                assert expected['consumes']==[dict(guid=item.guid,count=2)]
                h=Cultivation(mall,ROLE,'xinfa-potential',lambda *a,**kw:None,adapters=adapters(ROLE),clock=lambda:NOW,
                    prepare_profile=lambda p,**kw:prepare(mall,dict(cultivation=p),**kw))
                raw=packet(0x459f,struct.pack('>Hi',0,tid)+struct.pack('>iHi',1,2,item.position)+struct.pack('>iii',0,0,0))
                replies=h.handle_request(0x459f,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45a0)
                assert ack[12:16]==bytes(4),(tid,ack.hex())
                assert next(i for i in mall.store.state.items if i.guid==item.guid).count==item.count-2
                assert mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value']==7+2*value
                assert mall.store.state.cultivation['xinfa']==expected['progress'] and mall.store.state.wallets==before.wallets
                reload(mall);saved=mall.store.path.read_bytes();h.handle_request(0x459f,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:h.handle_request(0x459f,raw)
                    except OSError:pass
                    else:raise AssertionError('Xinfa potential disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                invalid=packet(0x459f,struct.pack('>Hi',0,tid)+struct.pack('>iHi',1,item.count+1,item.position)+struct.pack('>iii',0,0,0))
                replies=h.handle_request(0x459f,invalid)
                assert next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45a0)[12:16]!=bytes(4)
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                cases.append(dict(system='xinfa',action='potential_exchange',value=dict(xinfa_id=sid,unit=unit,value=value),bound=bound,
                    materials=[dict(template_id=tid,count=2)],source=dict(table='XinFaExchangeTable',xinfa_id=sid,template_id=tid),
                    validation='selected_guid_value_profile_reload_replay_disk_failure_overcount_pass'))
        for action,mid in (('upgrade',0x45eb),('awaken',0x45ed)):
            progress=dict(slots={}if action=='upgrade'else{'0':dict(group=zhenpai.base(5,0,1)['group'],level=1,cuixing=False)})
            command=dict(action=action,position=0);expected=zhenpai.quote(ROLE,progress,command,NOW)
            for bound in (0,1):
                mall=attach(f'zhenpai-{action}-{bound}');seed(mall,expected['materials'],bound=bound)
                state=copy.deepcopy(mall.store.state);state.cultivation['zhenpai']=copy.deepcopy(progress)
                mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                h=Cultivation(mall,ROLE,'zhenpai-materials',lambda *a,**kw:None,adapters=adapters(ROLE),clock=lambda:NOW,
                    prepare_profile=lambda p,**kw:prepare(mall,dict(cultivation=p),**kw))
                raw=packet(mid,struct.pack('>i',0));replies=h.handle_request(mid,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==mid+1)
                assert ack[12:16]==bytes(4),(action,ack.hex())
                expected_totals=totals(before);expected_totals.subtract({g['template_id']:g['count']for g in expected['materials']})
                assert totals(mall.store.state)==expected_totals
                assert mall.store.state.cultivation['zhenpai']==expected['progress']
                assert mall.store.state.wallets['bound_silver']==before.wallets['bound_silver']-expected['costs']['silver_total']
                assert all(mall.store.state.fashion_owned[fid]==0 for fid in expected['fashion_grants'])
                reload(mall);saved=mall.store.path.read_bytes();h.handle_request(mid,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:h.handle_request(mid,raw)
                    except OSError:pass
                    else:raise AssertionError('Zhenpai disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved
                missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id not in {g['template_id']for g in expected['materials']}]
                mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes();replies=h.handle_request(mid,raw)
                assert next(p for p in replies if int.from_bytes(p[4:8],'big')==mid+1)[12:16]!=bytes(4)
                assert mall.store.state==missing and mall.store.path.read_bytes()==saved
                cases.append(dict(system='zhenpai',action=action,value=dict(career=5,position=0,level=1),bound=bound,
                    materials=expected['materials'],fashion_grants=expected['fashion_grants'],source=dict(table='ZhenPaiBaseTable',career=5,position=0,level=1),
                    validation='consume_profile_fashion_reload_replay_disk_failure_missing_material_pass'))
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    result=dict(schema='mall-growth-material-transaction-verification-v1',fixture_only=True,real_role_written=False,
        inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)),
        materials=dict(shenbing=sorted(shen_ids),equipment_growth=sorted(growth_rows),xinfa=[151301,151302],
            xinfa_potential=sorted(potential),zhenpai=[180932,581001]),cases=cases,source_hashes=hashes,
        scope='Each material has a tested original cost path. Does not claim every target level or game-window effect was tested.')
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(materials={k:len(v)for k,v in result['materials'].items()},cases=len(cases),destinations=len(writes),report=str(DEST)),ensure_ascii=False))

if __name__=='__main__':run()
