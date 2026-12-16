"""商城可达兑换物的原货架事务验证；库存写入限系统临时目录。"""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from collections import Counter
import copy,hashlib,json,struct,tempfile
import native_inventory_store as store_io
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_market import Market
from native_purchase_store import PurchaseStore,Offer
from native_items import NormalItem

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/pending_market_material_candidates_20261112.json'
DEST=HERE/'static/mall/market_material_verification_20261112.json'
ACTOR=281475032260659;NOW=1700000100.

def packet(body,flow):return struct.pack('>IIQQI',28+len(body),0x37de,flow,ACTOR,0x37de)+body
def totals(state):return Counter({tid:sum(i.count for i in state.items if i.template_id==tid)for tid in {i.template_id for i in state.items}})
def error(packets):return int.from_bytes(next(p for p in reversed(packets)if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==2)[-4:],'big',signed=True)

def run():
    candidates=json.loads(SOURCE.read_bytes())['materials'];assert len(candidates)==5
    catalog=MallCatalog();original=json.loads((HERE/'static/mall/original_resource_audit_20261111.json').read_bytes())['item_policies']
    sources=[Path(__file__),SOURCE,*[HERE/name for name in ('native_market.py','market_protocol.py','npc_protocol.py',
        'native_mall.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json','native_purchase_store.py','native_items.py','native_inventory_store.py',
        'native_item_lifetime.py','static/mall/item_lifetimes.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
        'static/market/market_catalog.json','identity_supply_catalog.py','identity_tools.py','weekly_calendar_events.py')]]
    hashes={p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}
    writes=set();writer=store_io.atomic_replace;cases=[]
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary market inventory write')
        writes.add(str(dest));return writer(source,target)
    with tempfile.TemporaryDirectory(prefix='tianya_market_material_verification_')as temp,patch.object(store_io,'atomic_replace',side_effect=guarded):
        for key,candidate in candidates.items():
            tid=int(key);policy=original[key]
            assert policy['kind']=='normal'and not any(policy[k]for k in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'))
            for consumer in candidate['consumers']:
                sid=consumer['shelf'];shop=consumer['shops'][0]
                for bound,quantity in [(flag,q)for flag in (0,1)for q in (1,3)]+([('mixed',1)]if consumer is candidate['consumers'][0]else[]):
                    owner=NS(actor=ACTOR,save_path=Path(temp)/f'{tid}-{sid}-{bound}-{quantity}.json',bag=NS(items={},
                        effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
                    mall=Mall(owner,'market-materials',lambda *a,**kw:None,catalog=catalog)
                    mall.store.wall_clock=lambda:NOW;mall.store.mono_clock=lambda:100.
                    market=Market(mall,'market-materials',lambda *a,**kw:None,role=dict(level=200))
                    offer=market.offers[sid];source=market.catalog['shelves'][str(sid)]['source']
                    assert market.allowed_shop(shop)and sid in market.catalog['shops'][str(shop)]['shelf_ids']
                    assert (offer.currency,offer.template_id,offer.pack_count,offer.unit_price)==('item.'+key,consumer['target'],consumer['count'],consumer['cost'])
                    cost=offer.unit_price*quantity;state=copy.deepcopy(mall.store.state);state.items=[]
                    mall.store._deliver(state,Offer('fixture.exchange',tid,cost+1,'points',0,1 if bound=='mixed'else bound),1)
                    if bound=='mixed':mall.store._deliver(state,Offer('fixture.unbound',tid,cost+2,'points',0,0),1)
                    mall.store._deliver(state,Offer('fixture.sentinel',2002018,9,'points',0,1),1)
                    mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                    opened=market.handle_request(0x37de,packet(struct.pack('>BQI',1,0,shop),1))
                    assert opened and sid in [s.shelf_id for s in market.stocks(shop)]
                    raw=packet(struct.pack('>BQIiI',2,0,shop,sid,quantity),2)
                    assert error(market.handle_request(0x37de,raw))==0
                    after=mall.store.state;expected=totals(before);expected[tid]-=cost;expected[offer.template_id]+=quantity*offer.pack_count
                    assert totals(after)==expected
                    delivered=[i for i in after.items if i.template_id==offer.template_id]
                    assert delivered and all(i.flags==offer.flags for i in delivered)
                    if bound=='mixed':
                        assert sum(i.count for i in after.items if i.template_id==tid and i.flags&1)==1
                        assert sum(i.count for i in after.items if i.template_id==tid and not i.flags&1)==cost+2
                    stable=copy.deepcopy(after);stable.items=before.items;stable.receipts=before.receipts;stable.next_guid=before.next_guid
                    assert stable==before
                    loaded=PurchaseStore(mall.store.path,ACTOR,catalog.policies,wall_clock=lambda:NOW,mono_clock=lambda:100.)
                    expected_state=copy.deepcopy(after);expected_state.items.sort(key=lambda i:(i.container,i.position));assert loaded.state==expected_state
                    mall.store.state=loaded.state;mall._restore();saved=mall.store.path.read_bytes()
                    market=Market(mall,'market-materials',lambda *a,**kw:None,role=dict(level=200));market.opened.add(shop)
                    assert error(market.handle_request(0x37de,raw))==0 and mall.store.path.read_bytes()==saved
                    mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes();bag=dict(mall.items.bag.items)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                        try:market.handle_request(0x37de,raw)
                        except OSError:pass
                        else:raise AssertionError('Market disk failure did not propagate')
                    assert mall.store.state==before and mall.store.path.read_bytes()==saved and mall.items.bag.items==bag
                    missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id!=tid]
                    mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes()
                    assert error(market.handle_request(0x37de,raw))!=0 and mall.store.state==missing and mall.store.path.read_bytes()==saved
                    cases.append(dict(system='market_exchange',action='exchange',value=dict(shop_id=shop,shelf_id=sid,quantity=quantity),bound=bound,
                        materials=[dict(template_id=tid,count=cost)],products=[dict(template_id=offer.template_id,count=offer.pack_count*quantity)],source=source,
                        validation='original_market_open_buy_material_cost_binding_payload_reload_replay_full_state_disk_failure_shortage_pass'))
            print('verified exchange material',tid,flush=True)
    assert len(cases)==57
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    result=dict(schema='mall-material-transaction-verification-v1',fixture_only=True,real_role_written=False,materials=dict(market_exchange=sorted(map(int,candidates))),
        cases=cases,source_hashes=hashes,inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)),
        scope='5 original material currencies,13 original shelves,1/3 quantities,0/1 binding plus5 mixed-binding cases; target delivery verified, target subsequent use remains separately classified.')
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(materials=5,shelves=13,cases=len(cases),destinations=len(writes))))

if __name__=='__main__':run()
