"""只在临时存档副本回放当前角色的分离和淬炼；真实角色只读。"""
from pathlib import Path
from types import SimpleNamespace
import hashlib,json,struct,sys,tempfile

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_mall import Mall
from native_item_effects import ItemEffects
from native_items import Inventory
from native_cultivation import Cultivation
from career_profiles import load_profiles
from native_growth_profile import compose_profile
import native_zhenpai as z


def main():
    actor=281475032260660;source=CORE/f'role_inventory_{actor}.mall.json';raw=source.read_bytes()
    role=next(r for r in json.loads((CORE/'offline_roles.json').read_bytes())['roles']if r['actor_id']==actor)
    base=load_profiles(role['level'])[role['career']];events=[];profiles=[]
    with tempfile.TemporaryDirectory(prefix='town_role_copy_')as tmp:
        saved=Path(tmp)/'role.mall.json';saved.write_bytes(raw)
        effect=ItemEffects(actor,powers={0:(100,100),1:(100,100)})
        items=SimpleNamespace(actor=actor,bag=Inventory([],(),effect),equipment=(),save_path=Path(tmp)/'role.json',
            transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(items,'town-copy',lambda *a,**k:None)
        def prepare(progress,*,equipped):
            profile=compose_profile(base,mall.store.state,cultivation=progress,equipped=equipped)
            profiles.append(profile);return profile,mall.store.state.powers
        engine=Cultivation(mall,role,'town-copy',lambda *a,**k:events.append(dict(event=a[0],**k)),
            adapters={'zhenpai':z.adapter(role)},prepare_profile=prepare)
        legacy=[r for r in mall.store.state.items if r.template_id in (6101505,6102505)]
        if len(legacy)!=2:raise ValueError('当前角色未持有待验证的镇派主副武器')
        body=struct.pack('>i',2)+b''.join(struct.pack('>ii',r.container,r.position)for r in legacy)
        def request(mid,body,seq):return struct.pack('>IIQQI',28+len(body),mid,seq,actor,mid)+body
        separation=request(0x45e7,body,1);reply=engine.handle_request(0x45e7,separation)
        if len(events)!=1 or events[0]['event']!='cultivation_committed':raise ValueError(events)
        if 2500400 not in profiles[-1]['skills']:raise ValueError('镇派技能未激活')
        count=lambda:sum(r.count for r in mall.store.state.items if r.template_id==180932)
        before=count();reply=engine.handle_request(0x45eb,request(0x45eb,bytes(4),2))
        if struct.unpack_from('>i',reply[-1],12)[0]or count()!=before-3:raise ValueError('原始三个材料的消耗不一致')
        snapshot=saved.read_bytes();engine.handle_request(0x45e7,separation)
        if snapshot!=saved.read_bytes():raise ValueError('迟到分离请求重复扣费')
        result=dict(source_sha256=hashlib.sha256(raw).hexdigest(),real_save_written=False,actor=actor,
            separated=[r.template_id for r in legacy],progress=mall.store.state.cultivation['zhenpai'],material_before=before,material_after=count(),
            town_skill=profiles[-1]['_equipment_town'],fashions=sorted(mall.store.state.fashion_owned),events=events)
        (Path(__file__).parent/'role_copy_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        print({k:v for k,v in result.items()if k not in ('events','fashions')})


if __name__=='__main__':main()
