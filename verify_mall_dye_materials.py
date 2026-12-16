"""23种商城染料的原请求、费用、颜色/外观投影与隔离原子事务核实。"""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,hashlib,json,struct,tempfile
import native_inventory_store as store_io
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,Offer
from native_fashion import Fashion
from fashion_protocol import build_set_wire
from fashion_dye_catalog import SOURCE as DYE_SOURCE,basic_cost,material_counts
from fashion_dye_protocol import decode_dye
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar,decode_avatar
from verify_mall_growth_materials import ACTOR,NOW,packet,totals

HERE=Path(__file__).resolve().parent
CANDIDATES=HERE/'static/mall/dye_material_candidates_20261112.json'
DEST=HERE/'static/mall/dye_material_verification_20261112.json'

def run():
    document=json.loads(CANDIDATES.read_bytes());rows=document['candidates']
    assert len(rows)==23 and document['not_matched']=={}
    catalog=MallCatalog();definitions=json.loads((HERE/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
    sources=[Path(__file__),CANDIDATES,DYE_SOURCE,*[HERE/name for name in (
        'verify_mall_growth_materials.py','native_mall.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json','native_purchase_store.py','native_inventory_store.py',
        'native_fashion.py','native_fashion_dye.py','fashion_dye_catalog.py','fashion_dye_protocol.py','fashion_dye_state.py',
        'fashion_protocol.py','fashion_expiry.py','role_fashion_projection.py','role_appearance_protocol.py','timed_fashion_catalog.py',
        'static/mall/timed_fashion_aliases.json','static/mall/fashion_resources/fashion_catalog.json','static/mall/item_catalog.json')]]
    hashes={p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sources}
    writes=set();writer=store_io.atomic_replace;cases=[]
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary dye inventory write')
        writes.add(str(dest));return writer(source,target)
    with tempfile.TemporaryDirectory(prefix='tianya_dye_material_verification_')as temp,patch.object(store_io,'atomic_replace',side_effect=guarded):
        root=Path(temp)
        for key,row in rows.items():
            tid=int(key);fid=row['fashion_id'];gender=row['gender'];wire=bytes.fromhex(row['wire']);dye=decode_dye(wire)
            for bound in (0,1):
                save=bound;cost=material_counts(basic_cost(fid,gender,dye,save=bool(save)))
                assert tid in cost and cost[tid]>0
                owner=NS(actor=ACTOR,save_path=root/f'{tid}-{bound}.json',bag=NS(items={},
                    effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
                mall=Mall(owner,'dye-materials',lambda *a,**kw:None,catalog=catalog)
                mall.store.wall_clock=lambda:NOW;mall.store.mono_clock=lambda:100.
                state=copy.deepcopy(mall.store.state);state.items=[]
                for material,num in cost.items():mall.store._deliver(state,Offer('fixture.'+str(material),material,num+1,'points',0,bound),1)
                mall.store._deliver(state,Offer('fixture.sentinel',2002018,9,'points',0,1),1)
                state.fashion_owned={fid:0};ids=[0]*35
                slot=definitions[str(fid)]['allowed_set_slots'][0];ids[slot]=fid
                state.fashion_sets={1:build_set_wire(ids).hex()};state.fashion_active=1
                mall.store._commit(state);mall._restore();before=copy.deepcopy(state)
                role=dict(actor_id=ACTOR,level=200,career=5,model=gender.to_bytes(4,'big').hex())
                events=[];fashion=Fashion(mall,role,lambda k,**kw:events.append((k,kw)))
                body=struct.pack('>BiiiBB',5,1,fid,0,0,save)+wire+struct.pack('>i',123)
                raw=packet(0x48a,body);replies=fashion.handle_request(0x48a,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48b)
                assert ack[12:16]==bytes(4),(tid,events,ack.hex())
                expected=totals(before);expected.subtract(cost);assert totals(mall.store.state)==expected
                assert mall.store.state.wallets==before.wallets and mall.store.state.fashion_owned==before.fashion_owned
                current=decode_dye(bytes.fromhex(mall.store.state.fashion_dyes[fid]['current']))
                assert current['type']==dye['type']
                if dye['type']==1:
                    assert current['bits']==dye['bits']
                    for index in range(4):
                        if dye['bits']&(1<<index):assert current['values'][index]==dye['values'][index]
                else:assert current['wire']==wire
                if save:assert mall.store.state.fashion_dyes[fid]['saved'][0]==current['wire'].hex()
                projection=project_role_fashion(mall.store.state,now=NOW)
                assert projection['equip_dyes']
                avatar=encode_avatar(projection['equipment'],dyes=projection['equip_dyes'])
                assert decode_avatar(avatar)['dyes']==projection['equip_dyes']
                loaded=PurchaseStore(mall.store.path,ACTOR,catalog.policies,wall_clock=lambda:NOW,mono_clock=lambda:100.)
                expected_state=copy.deepcopy(mall.store.state);expected_state.items.sort(key=lambda i:(i.container,i.position))
                assert loaded.state==expected_state
                mall.store.state=loaded.state;mall._restore();fashion=Fashion(mall,role,lambda *a,**kw:None)
                saved=mall.store.path.read_bytes();fashion.handle_request(0x48a,raw);assert mall.store.path.read_bytes()==saved
                mall.store._commit(before);mall._restore();saved=mall.store.path.read_bytes();bag=dict(mall.items.bag.items)
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    try:fashion.handle_request(0x48a,raw)
                    except OSError:pass
                    else:raise AssertionError('Dye disk failure did not propagate')
                assert mall.store.state==before and mall.store.path.read_bytes()==saved and mall.items.bag.items==bag
                missing=copy.deepcopy(before);missing.items=[i for i in missing.items if i.template_id!=tid]
                mall.store._commit(missing);mall._restore();saved=mall.store.path.read_bytes()
                replies=fashion.handle_request(0x48a,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48b)
                assert ack[12:16]!=bytes(4)
                assert mall.store.state==missing and mall.store.path.read_bytes()==saved
                cases.append(dict(system='fashion_dye',action='dye',value=dict(fashion_id=fid,gender=gender,type=dye['type'],save=save),bound=bound,
                    materials=[dict(template_id=k,count=v)for k,v in cost.items()],source=dict(table='original_dye_catalog',fashion_id=fid,wire=wire.hex()),
                    validation='original_cost_color_avatar_saved_slot_reload_replay_disk_failure_shortage_pass'))
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    result=dict(schema='mall-material-transaction-verification-v1',fixture_only=True,real_role_written=False,materials=dict(fashion_dye=sorted(map(int,rows))),
        cases=cases,source_hashes=hashes,inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)),
        scope='Each material is tested with an original supported wardrobe/color combination; game-window appearance is not certified.')
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(materials=23,cases=len(cases),destinations=len(writes),report=str(DEST)),ensure_ascii=False))

if __name__=='__main__':run()
