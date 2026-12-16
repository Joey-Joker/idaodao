"""Use one existing book on a temporary copy of yuan1;never touch real saves."""
from pathlib import Path
from types import SimpleNamespace
import copy,hashlib,json,struct,sys,tempfile,time
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_items import Inventory
from native_item_effects import ItemEffects
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_all_dungeon_rewards import item_policies
from native_skill_books import SkillBooks
from native_growth_profile import compose_profile
from native_purchase_store import PurchaseStore,VERSION
from career_profiles import load_profiles
from skill_protocol import decode_learn_all

ACTOR=281475032260659


def main():
    originals={p:hashlib.sha256(p.read_bytes()).hexdigest()for p in CORE.glob('role_inventory_*.mall.json')}
    source=CORE/f'role_inventory_{ACTOR}.mall.json';raw=source.read_bytes();doc=json.loads(raw)
    roles=json.loads((CORE/'offline_roles.json').read_bytes())
    role=next(r for r in roles['roles']if r['actor_id']==ACTOR)
    catalog=MallCatalog();catalog.policies=item_policies(catalog.policies)
    base=load_profiles(role['level'])[role['career']]
    with tempfile.TemporaryDirectory(prefix='qinggong-book-real-copy-')as folder:
        root=Path(folder);copy_path=root/f'role_inventory_{ACTOR}.mall.json';copy_path.write_bytes(raw)
        effect=ItemEffects(ACTOR,powers={0:(1,1),1:(1,1)})
        items=SimpleNamespace(actor=ACTOR,bag=Inventory([],(),effect),equipment=(),
            save_path=root/f'role_inventory_{ACTOR}.json',transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(items,'real-copy-book',lambda *a,**k:None,catalog=catalog)
        before=copy.deepcopy(mall.store.state);current=[compose_profile(base,before)]
        def publish(profile):current[0]=profile;return []
        handler=SkillBooks(mall,role,'real-copy-book',lambda *a,**k:None,
            prepare_profile=lambda state:compose_profile(base,state),post_commit=publish,profile_provider=lambda:current[0])
        book=next(i for i in before.items if i.template_id==2490080)
        body=b'\x03'+struct.pack('>BHB',2,book.position,0)+bytes(4)+struct.pack('>HHHi',0,0,0,3)
        request=struct.pack('>IIQQI',28+len(body),0x3e80,1,ACTOR,0x3e80)+body
        reply=handler.handle_request(0x3e80,request)
        result=next(p for p in reply if int.from_bytes(p[4:8],'big')==0x3e81)
        assert struct.unpack_from('>i',result,13)[0]==0
        _,entries=decode_learn_all(next(p for p in reply if int.from_bytes(p[4:8],'big')==0x187))
        assert{1200000,1109460}<={e.skill_id for e in entries}
        after=mall.store.state
        for field in vars(before):
            if field not in('items','skill_books'):assert getattr(before,field)==getattr(after,field),field
        assert sum(i.count for i in before.items if i.template_id==2490080)-sum(i.count for i in after.items if i.template_id==2490080)==1
        assert after.items==[i for i in before.items if i.guid!=book.guid]
        saved=copy_path.read_bytes();handler.handle_request(0x3e80,request);assert copy_path.read_bytes()==saved
        restored=PurchaseStore(copy_path,ACTOR,catalog.policies)
        assert restored.state==after
        assert{1200000,1109460}<=set(compose_profile(base,restored.state)['skills'])
        report=dict(schema='real-current-save-copy-book-verification-v1',created=time.time(),
            source_actor=ACTOR,source_sha256=hashlib.sha256(raw).hexdigest(),source_schema=doc['version'],
            target_schema=VERSION,career=role['career'],level=role['level'],book_source_slot=book.position,
            consumed_in_temporary_copy=1,learned=[1200000,1109460],replay_no_second_debit=True,reload_preserves_learning=True,
            unrelated_state_fields_preserved=list(k for k in vars(before)if k not in('items','skill_books')),
            real_store_written=False,game_input=False,live_ui_verified=False,flight_verified=False)
    assert originals=={p:hashlib.sha256(p.read_bytes()).hexdigest()for p in originals}
    report['all_real_inventory_bytes_unchanged']=True
    target=CORE/'static/movement/CURRENT_BOOK_COPY_QA_20261103.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'report':str(target),'passed':True,'source_schema':doc['version'],'current_schema':VERSION,
                      'real_saves_unchanged':True,'flight_verified':False},ensure_ascii=False))


if __name__=='__main__':main()
