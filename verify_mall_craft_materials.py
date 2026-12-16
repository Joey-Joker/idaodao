"""商城制造材料→原产物→洞见容器/升级/批注，全部写入受限临时存档。"""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from dataclasses import asdict
import copy,hashlib,json,random,struct,tempfile
import native_inventory_store as store_io
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,Offer
from native_identity import Identity
from native_weekly_calendar import WeeklyCalendar
from identity_craft_catalog import catalog as craft_catalog,CATALOG_PATH
from native_cultivation import Cultivation
from cultivation_adapters import adapters
from native_growth_profile import compose_profile
from progression_state import scaled_powers
from career_profiles import load_profiles
import native_canpian as canpian
import xinfa_fragment_item as fragment
import xinfa_catalog
from verify_mall_growth_materials import ACTOR,ROLE,NOW,packet,totals

HERE=Path(__file__).resolve().parent
DEST=HERE/'static/mall/craft_material_verification_20261112.json'

def run():
    catalog=MallCatalog();craft=craft_catalog();base=load_profiles(200)[5]
    wanted={550001,550002,550011,550012,560003,560004,450011001,450011002,*range(450012001,450012007)}
    remaining=set(wanted);recipes=[]
    while remaining:
        rid=max(craft.supported_recipe_ids(),key=lambda k:len({m['template_id']for m in craft.material_requirements(k)}&remaining))
        hit={m['template_id']for m in craft.material_requirements(rid)}&remaining
        assert hit;remaining-=hit;recipes.append(rid)
    materials={m['template_id']for rid in recipes for m in craft.material_requirements(rid)}
    assert len(recipes)==10 and len(materials)==15
    sources=[Path(__file__),CATALOG_PATH,fragment.RESOURCE_PATH,fragment.TEMPLATE_PATH,*[HERE/name for name in (
        'verify_mall_growth_materials.py','native_identity.py','identity_transaction.py','identity_crafting.py','identity_craft_catalog.py',
        'identity_craft_protocol.py','native_purchase_store.py','native_inventory_store.py','native_mall.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json',
        'native_cultivation.py','cultivation_adapters.py','native_canpian.py','canpian_protocol.py','canpian_random_policy.py',
        'xinfa_fragment_item.py','xinfa_catalog.py','xinfa_attributes.py','native_growth_profile.py','native_weekly_calendar.py',
        'static/mall/item_catalog.json','static/xinfa/catalog.json')]]
    for source in craft.data['sources'].values():
        path=CATALOG_PATH.parent/source['file'];assert hashlib.sha256(path.read_bytes()).hexdigest()==source['sha256'];sources.append(path)
    hashes={p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}
    writes=set();writer=store_io.atomic_replace;cases=[];fragment_proofs={}
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary craft inventory write')
        writes.add(str(dest));return writer(source,target)
    with tempfile.TemporaryDirectory(prefix='tianya_craft_material_verification_')as temp,patch.object(store_io,'atomic_replace',side_effect=guarded):
        root=Path(temp)
        for rid in recipes:
            products=craft.products(rid);required=craft.material_requirements(rid);ticket=0
            for index,product in enumerate(products):
                for bound in (0,1):
                    owner=NS(actor=ACTOR,save_path=root/f'{rid}-{index}-{bound}.json',bag=NS(items={},
                        effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
                    mall=Mall(owner,'craft-materials',lambda *a,**kw:None,catalog=catalog)
                    mall.store.wall_clock=lambda:NOW;mall.store.mono_clock=lambda:100.
                    role=dict(ROLE,model='00000000')
                    coordinator=NS(active=[None,owner,mall],role=role,session_nonce='craft-materials',scene_ready=True)
                    coordinator.calendar=NS(weekly=WeeklyCalendar(mall,role,'a'*32,lambda *a,**kw:None,clock=lambda:NOW))
                    events=[];host=Identity(coordinator,lambda k,**v:events.append((k,v)),clock=lambda:NOW,rng=random.Random(0))
                    state=copy.deepcopy(mall.store.state);state.items=[]
                    state.wallets.update(silver=10**9,bound_silver=10**9,xiuwei=10**9)
                    for m in required:mall.store._deliver(state,Offer('fixture.'+str(m['template_id']),m['template_id'],m['amount']+1,'points',0,bound),1)
                    mall.store._deliver(state,Offer('fixture.sentinel',2002018,9,'points',0,1),1)
                    mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                    positions={i.template_id:i.position for i in state.items}
                    body=struct.pack('>ii',rid,len(required))+b''.join(struct.pack('>iii',1,positions[m['template_id']],m['amount'])for m in required)+struct.pack('>ii',0,bound)
                    raw=packet(0x45cf,body)
                    with patch.object(host.rng,'randrange',return_value=ticket)as draw:
                        replies=host.handle_request(0x45cf,raw);assert draw.call_args.args==(sum(p['weight']for p in products),)
                    ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45d0)
                    assert ack[16:20]==bytes(4),(rid,index,events)
                    expected=totals(before);expected.subtract({m['template_id']:m['amount']for m in required});expected[product['template_id']]+=product['amount']
                    assert totals(mall.store.state)==expected
                    made=[i for i in mall.store.state.items if i.template_id==product['template_id']]
                    assert sum(i.count for i in made)==product['amount'] and all(i.flags==bound for i in made)
                    money_type=int(craft.raw_recipe(rid)['nMoneyType']);currency={0:'silver',1:'bound_silver'}[money_type]
                    assert mall.store.state.wallets[currency]==before.wallets[currency]-int(craft.raw_recipe(rid)['nMoneyCost'])
                    assert mall.store.state.identity['craft']['completed'][str(rid)]==before.identity['craft']['completed'].get(str(rid),0)+1
                    is_fragment=catalog.items[str(product['template_id'])]['ext_param_type']==27
                    if is_fragment:
                        item=made[0];fragment.validate_item(item.template_id,item.xinfa_fragment);assert item.subtype==13
                        group=canpian._catalog()['groups'][item.template_id]
                        heart,part=next((int(r['m_nID']),part)for r in xinfa_catalog.rows('XinFaTable')for part in (1,2)if int(r.get('m_nCanpianGroupID'+str(part),'0'))==group)
                        state=copy.deepcopy(mall.store.state)
                        state.cultivation['xinfa']=dict(bag={'0':dict(id=heart,exp=0,level=0,cycle=0,primary=[0]*8)},pages={'0':{'0':0}},page=0,page_names=['心法一'])
                        mall.store._commit(state);mall._restore()
                        def prepare(progress,**kwargs):
                            profile=compose_profile(base,mall.store.state,cultivation=progress,**kwargs)
                            return profile,scaled_powers(mall.store.state.powers,profile)
                        engine=Cultivation(mall,ROLE,'crafted-fragment',lambda k,**v:events.append((k,v)),adapters=adapters(ROLE),clock=lambda:NOW,prepare_profile=prepare)
                        reply=engine.handle_request(0x4360,packet(0x4360,struct.pack('>i',item.position)))
                        assert next(p for p in reply if int.from_bytes(p[4:8],'big')==0x4361)[20:24]==bytes(4),(item.template_id,events)
                        owned=next(i for i in mall.store.state.xinfa_fragments if i.guid==item.guid);assert owned.container==9
                        reply=engine.handle_request(0x4366,packet(0x4366,struct.pack('>iQ',owned.position,100)))
                        assert next(p for p in reply if int.from_bytes(p[4:8],'big')==0x4367)[16:20]==bytes(4),(item.template_id,events)
                        owned=next(i for i in mall.store.state.xinfa_fragments if i.guid==item.guid);assert owned.xinfa_fragment['exp']==100
                        reply=engine.handle_request(0x4362,packet(0x4362,struct.pack('>ii',part-1,owned.position)))
                        assert next(p for p in reply if int.from_bytes(p[4:8],'big')==0x4363)[20:24]==bytes(4),(item.template_id,events)
                        assert mall.store.state.cultivation['xinfa']['canpian']['pages'][0][part-1]==owned.position
                        fragment_proofs[str(item.template_id)]=dict(template_id=item.template_id,heart_id=heart,canpian_position=part-1,
                            validation='crafted_original_subtype13_container9_upgrade100_mount_profile_reload_pass')
                    loaded=PurchaseStore(mall.store.path,ACTOR,catalog.policies,wall_clock=lambda:NOW,mono_clock=lambda:100.)
                    expected_state=copy.deepcopy(mall.store.state);expected_state.items.sort(key=lambda i:(i.container,i.position))
                    assert loaded.state==expected_state
                    mall.store.state=loaded.state;mall._restore();host=Identity(coordinator,lambda *a,**kw:None,clock=lambda:NOW)
                    saved=mall.store.path.read_bytes()
                    with patch.object(host.rng,'randrange',side_effect=AssertionError('committed craft must not redraw')):host.handle_request(0x45cf,raw)
                    assert mall.store.path.read_bytes()==saved
                    mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes()
                    with patch.object(host.rng,'randrange',return_value=ticket),patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                        try:host.handle_request(0x45cf,raw)
                        except OSError:pass
                        else:raise AssertionError('Craft disk failure did not propagate')
                    assert mall.store.state==before and mall.store.path.read_bytes()==saved
                    for material in required:
                        missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id!=material['template_id']]
                        mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes()
                        with patch.object(host.rng,'randrange',return_value=ticket):reply=host.handle_request(0x45cf,raw)
                        assert next(p for p in reply if int.from_bytes(p[4:8],'big')==0x45d0)[16:20]!=bytes(4)
                        assert mall.store.state==missing and mall.store.path.read_bytes()==saved
                    cases.append(dict(system='identity_craft',action='manufacture',value=dict(recipe_id=rid),bound=bound,
                        materials=[dict(template_id=m['template_id'],count=m['amount'])for m in required],
                        products=products,selected_product=product,ticket=ticket,source=craft.recipe(rid)['source'],
                        validation='original_materials_money_all_products_payload_optional_fragment_chain_reload_replay_disk_failure_shortage_pass'))
                ticket+=product['weight']
    assert len(cases)==54 and len(fragment_proofs)==18
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    from identity_crafting import POLICY
    result=dict(schema='mall-material-transaction-verification-v1',fixture_only=True,real_role_written=False,
        materials=dict(identity_craft=sorted(materials)),cases=cases,fragment_proofs=fragment_proofs,source_hashes=hashes,policy=POLICY,
        inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)),
        scope='10 recipes, all27 positive-weight product entries,2 binding modes. Original base-product offline policy; original random affixes/traits and game-window visuals remain unverified.')
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(materials=len(materials),previously_pending=14,cases=len(cases),fragment_products=len(fragment_proofs),destinations=len(writes)),ensure_ascii=False))

if __name__=='__main__':run()
