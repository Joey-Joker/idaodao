"""Replay the reported user's exact saved items in a temporary copy only."""
from pathlib import Path
from types import SimpleNamespace
import copy,hashlib,json,struct,sys,tempfile,time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_inventory_transfer import BagTransfers
from native_items import Inventory
from native_bag_expansion import BagExpansion
from native_gifts import Gifts
from native_all_dungeon_rewards import item_policies

ACTOR=281475032260659
SOURCE=ROOT/f'role_inventory_{ACTOR}.mall.json'
def packet(slot,seq,choice=None):
    body=struct.pack('>BBHBIHHH',3,2,slot,0,0,1,0,0 if choice is None else 1)
    if choice is not None:body+=struct.pack('>HH',choice,1)
    body+=struct.pack('>i',123)
    return struct.pack('>IIQQI',28+len(body),0x3e80,seq,ACTOR,0x3e80)+body

def main():
    raw=SOURCE.read_bytes();before=json.loads(raw);source_hash=hashlib.sha256(raw).hexdigest()
    events=[];nonce='b'*32
    with tempfile.TemporaryDirectory(prefix='tianya-reported-items-') as folder:
        path=Path(folder)/'role.mall.json';path.write_bytes(raw)
        catalog=MallCatalog();catalog.policies=item_policies(catalog.policies)
        # Mall's save suffix transformation needs role.json -> role.mall.json.
        def attach():
            effect=SimpleNamespace(powers={0:(280,280),1:(500,500)},ready_at={},clock=time.monotonic)
            bag=Inventory(effect_handler=effect)
            owner=SimpleNamespace(actor=ACTOR,bag=bag,save_path=Path(folder)/'role.json',equipment=(),
                transfers=BagTransfers(bag,bag_slots=32,stack_limits={},zero_means_all=True))
            return Mall(owner,nonce,lambda e,**kw:events.append(dict(kind=e,**kw)),catalog=catalog)
        mall=attach();initial=copy.deepcopy(mall.store.state);role=dict(level=130)
        bags=BagExpansion(mall,role,nonce,lambda e,**kw:events.append(dict(kind=e,**kw)))
        gifts=Gifts(mall,role,nonce,lambda e,**kw:events.append(dict(kind=e,**kw)),clock=lambda:100.)
        def source(tid):return next(i for i in mall.store.state.items if i.template_id==tid)
        def accepted(packets):
            assert packets and int.from_bytes(packets[-1][13:17],'big',signed=True)==0
        bag=source(9554009);accepted(bags.handle_request(0x3e80,packet(bag.position,1)))
        assert mall.store.state.bag_slots==50 and mall.store.state.installed_bags[0].guid==bag.guid
        box=source(45110104);accepted(gifts.handle_request(0x3e80,packet(box.position,2)))
        assert source(45110104).count==box.count-1 and source(45110005).count==4
        for seq,index in ((3,0),(4,1)):
            # Respect the source's original per-item cooldown between clicks.
            gifts.ready_at.clear()
            accepted(gifts.handle_request(0x3e80,packet(source(45110005).position,seq,index)))
        assert source(45110005).count==2
        assert source(45002601).count>=1 and source(45002701).count>=1
        after=copy.deepcopy(mall.store.state)
        for field in ('wallets','equipped','fashion_owned','fashion_sets','fashion_active','gm_history',
                      'shenbing','shenbing_history','cultivation','cultivation_history','travel','identity'):
            assert getattr(after,field)==getattr(initial,field),field
        loaded=attach().store.state
        canonical=lambda items:sorted(items,key=lambda i:(i.container,i.position,i.guid))
        assert canonical(loaded.items)==canonical(after.items)
        assert canonical(loaded.installed_bags)==canonical(after.installed_bags) and loaded.bag_slots==50
        replay_before=path.read_bytes()
        accepted(gifts.handle_request(0x3e80,packet(box.position,2)))
        assert path.read_bytes()==replay_before
        result=dict(schema='reported-save-bag-gift-replay-v1',temporary_copy_only=True,source=str(SOURCE),
            source_sha256=source_hash,original_file_unchanged=SOURCE.read_bytes()==raw,
            source_bag_guid=str(bag.guid),ordinary_before=initial.bag_slots,ordinary_after=after.bag_slots,
            mother_before=box.count,mother_after=source(45110104).count,
            self_choice_remaining=source(45110005).count,selected_templates=[45002601,45002701],
            reloaded=True,retry_no_redelivery=True,unrelated_state_preserved=True,events=events)
        assert result['original_file_unchanged']
    dest=ROOT/'static/items/reported_save_bag_gift_replay.json'
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in result.items()if k!='events'},ensure_ascii=False))

if __name__=='__main__':main()
