"""Two actual default-UI batch8 submissions, using an isolated current save."""
from pathlib import Path
from types import SimpleNamespace
import copy,hashlib,json,struct,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_all_dungeon_rewards import item_policies
from native_items import Inventory,decode_use
from native_inventory_transfer import BagTransfers
from native_gifts import Gifts

ACTOR=281475032260659
CASES=[
 ('split1and7','0000003700003e8000000000000052be00010000034fa03300003e80030200000000000000000800000002000000010001000700000000',{45002601:1,45002701:7}),
 ('single_option8','0000003300003e8000000000000054c600010000034fa03300003e800302000000000000000008000000010000000800000000',{45002601:8}),
]
def main():
    original=ROOT/f'role_inventory_{ACTOR}.mall.json';raw=original.read_bytes()
    results=[];catalog=MallCatalog();catalog.policies=item_policies(catalog.policies)
    for name,hex_data,expected in CASES:
        with tempfile.TemporaryDirectory(prefix='tianya-real-batch-')as folder:
            target=Path(folder)/'role.mall.json';target.write_bytes(raw)
            def attach():
                effect=SimpleNamespace(powers={0:(280,280),1:(500,500)},ready_at={},clock=time.monotonic)
                bag=Inventory(effect_handler=effect)
                owner=SimpleNamespace(actor=ACTOR,bag=bag,save_path=Path(folder)/'role.json',equipment=(),
                    transfers=BagTransfers(bag,bag_slots=32,stack_limits={},zero_means_all=True))
                return Mall(owner,'batch-live-replay',lambda *a,**kw:None,catalog=catalog)
            mall=attach();initial=copy.deepcopy(mall.store.state);events=[]
            before_counts={tid:sum(getattr(i,'count',1)for i in initial.items if i.template_id==tid)for tid in expected}
            source=next(i for i in initial.items if i.template_id==45110005)
            if source.position!=0 or source.count<8:raise ValueError('Reported live source slot/count changed; do not synthesize a replay save')
            handler=Gifts(mall,dict(level=130),'batch-live-replay',lambda e,**kw:events.append(dict(kind=e,**kw)))
            request=bytes.fromhex(hex_data);decoded=decode_use(request)
            packets=handler.handle_request(0x3e80,request)
            assert int.from_bytes(packets[-1][13:17],'big',signed=True)==0,(name,events)
            after=mall.store.state
            remaining=sum(i.count for i in after.items if i.template_id==45110005)
            assert remaining==source.count-8
            gains={tid:sum(i.count for i in after.items if i.template_id==tid)-before_counts[tid]for tid in expected}
            assert gains==expected,(gains,expected)
            assert struct.unpack_from('>iiB',packets[-2],12)==(45110005,8,1)
            for field in('bag_slots','installed_bags','equipped','wallets','fashion_owned','fashion_sets',
                         'fashion_active','gm_history','shenbing','shenbing_history','cultivation',
                         'cultivation_history','travel','identity'):
                assert getattr(initial,field)==getattr(after,field),field
            loaded=attach();canonical=lambda xs:sorted(xs,key=lambda i:(i.container,i.position,i.guid))
            assert canonical(loaded.store.state.items)==canonical(after.items)
            file_after=target.read_bytes()
            retry=Gifts(loaded,dict(level=130),'batch-live-replay',lambda *a,**kw:None).handle_request(0x3e80,request)
            assert int.from_bytes(retry[-1][13:17],'big',signed=True)==0
            assert struct.unpack_from('>iiB',retry[-2],12)==(45110005,8,1)
            assert target.read_bytes()==file_after
            results.append(dict(name=name,request_hex=hex_data,decoded={k:v.hex()if isinstance(v,bytes)else v for k,v in decoded.items()},
                source_before=source.count,source_after=remaining,gains=gains,persistent_reload=True,retry_no_redelivery=True,events=events))
    assert original.read_bytes()==raw
    out=dict(schema='reported-ui-selfselect-batch8-replay-v1',temporary_copy_only=True,real_save_unchanged=True,
        source=str(original),source_sha256=hashlib.sha256(raw).hexdigest(),results=results)
    dest=ROOT/'static/gifts/reported_select_batch_replay.json'
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(dest),cases=len(results),passed=True,real_save_unchanged=True),ensure_ascii=False))
if __name__=='__main__':main()
