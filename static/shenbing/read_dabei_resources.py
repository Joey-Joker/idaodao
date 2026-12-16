"""只读采集大悲赋原始技能：固定神兵14技能及名称/图标精确匹配项。"""
from pathlib import Path
import hashlib,importlib.util,json,struct,sys,types

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import read_shenbing_combat_resources as owner
from native_shenbing_catalog import ShenbingCatalog

def scan(rd,base,*,max_seconds=15):
    path=CORE/'static/shenbing/active_resource_reader.py'
    spec=importlib.util.spec_from_file_location('dabei_original_resource_decoder',path)
    decoder=importlib.util.module_from_spec(spec);spec.loader.exec_module(decoder)
    catalog=ShenbingCatalog()
    if '--peacock'in sys.argv:
        from native_shenbing_ground import ground_ranks
        plans=ground_ranks()
        exact=sorted({s for r in plans.values()for s in(r.root,r.damage_id,r.target_root)if s})
    else:exact=sorted({s for (sid,_),row in catalog.levels.items()if sid==14 for s in row['m_nSkillIdArray']})
    source=dict(name='catalog.json',sha256=hashlib.sha256((CORE/'static/shenbing/catalog.json').read_bytes()).hexdigest())
    decoder.load_request=lambda:dict(skill_ids=exact,source=source)
    full=decoder.read_active_resources(rd,base,max_seconds=15)
    strings={}
    def text(at,limit):
        if not at:return ''
        if at in strings:return strings[at]
        data=b''
        for off in range(0,limit,32):
            part=rd(at+off,min(32,limit-off));data+=part
            if b'\0'in part:
                value=data.split(b'\0',1)[0].decode('utf8');strings[at]=value;return value
        raise ValueError('原始技能字符串超过边界')
    matched=[]
    for row in full['rows']:
        raw=bytes.fromhex(row['raw_hex']);tips,decorative,name,icon=struct.unpack_from('<4Q',raw,0x1a8)
        matched.append(dict(id=row['id'],name=text(name,512),icon=text(icon,512),tips=text(tips,16384),decorative=text(decorative,16384)))
    from native_equipment_effects import resources as weapon_resources
    q=lambda at:struct.unpack('<Q',rd(at,8))[0]
    world=q(base+0x6ae5058);manager=q(world+0x190);buckets=q(manager+0x98)
    count=struct.unpack('<I',rd(manager+0xa0,4))[0]
    if not 1<=count<=1000000:raise ValueError('原始SkillData桶数越界')
    town=[]
    for rank,sid in (()if '--peacock'in sys.argv else weapon_resources()['rank_skills'].items()):
        node=q(buckets+(sid%count)*8);seen=set();pointer=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('原始镇派技能链边界异常')
            seen.add(node);key,p,nxt=struct.unpack('<I4xQQ',rd(node,24))
            if key==sid:pointer=p;break
            node=nxt
        if not pointer:raise ValueError('原始镇派技能不存在')
        fields=rd(pointer+0x1a8,32);tips,decorative,name,icon=struct.unpack('<4Q',fields)
        town.append(dict(id=sid,rank=int(rank),name=text(name,512),icon=text(icon,512),tips=text(tips,16384),decorative=text(decorative,16384)))
        if rd(pointer+0x1a8,32)!=fields:raise ValueError('原始镇派技能文本指针变化')
    return dict(search_boundary='原始神兵14各级明确关联技能及其回调依赖、20级镇派固定技能文本',matched=matched,definitions=full,town_texts=town)


def hashes():
    files=[Path(__file__),Path(owner.__file__),CORE/'static/shenbing/active_resource_reader.py',CORE/'static/shenbing/catalog.json',CORE/'static/equipment/weapon_effects.json',CORE/'native_equipment_effects.py',CORE/'static/combat/entry_buff_condition_reader.py',CORE/'static/combat/shared_buff_resources.json',owner.PROOF,CORE/'read_tiger_tail_skill_conditions.py']
    return {str(p.relative_to(CORE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in files}


def main():
    token=sys.argv[1];owner.validate_session(token)
    buffs='--buffs'in sys.argv[2:]
    late='--recast-late'in sys.argv[2:]
    recast='--recast'in sys.argv[2:]or late
    names='--names'in sys.argv[2:]
    peacock='--peacock'in sys.argv[2:]
    destination=Path(__file__).with_name(token+('_peacock_ten_hits.json'if peacock else'_dabei_named_buffs.json'if names else'_town_recast_late.json'if late else'_town_recast.json'if recast else'_dabei_buffs.json'if buffs else'_dabei_resources.json'))
    if destination.exists():raise FileExistsError(destination)
    namespace=dict(owner.run.__globals__)
    namespace.update(load_request=lambda:None,hashes=hashes,read_active_resources=scan,
        read_advanced_decos=lambda *a,**k:{'not_requested':True},read_skill_cd_bindings=lambda rd,base,ids:owner.read_skill_cd_bindings(rd,base,tuple(range(122501917,122501933))))
    if buffs:
        namespace.update(read_active_resources=lambda *a,**k:{'not_requested':True},read_advanced_decos=read_buffs,read_skill_cd_bindings=lambda *a,**k:{'not_requested':True})
    if recast:
        namespace.update(read_active_resources=scan_recast,read_skill_cd_bindings=lambda *a,**k:{'not_requested':True})
    if names:
        namespace.update(read_active_resources=lambda *a,**k:{'not_requested':True},read_advanced_decos=scan_buff_names,read_skill_cd_bindings=lambda *a,**k:{'not_requested':True})
    result=types.FunctionType(owner.run.__code__,namespace,'read_dabei')(token)
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(destination)


def read_buffs(rd,base,*,max_seconds=10):
    path=CORE/'static/combat/entry_buff_condition_reader.py'
    spec=importlib.util.spec_from_file_location('dabei_original_buff_decoder',path)
    decoder=importlib.util.module_from_spec(spec);spec.loader.exec_module(decoder)
    membership=CORE/'static/combat/shared_buff_resources.json'
    source=dict(path=membership.relative_to(CORE).as_posix(),sha256=hashlib.sha256(membership.read_bytes()).hexdigest())
    decoder.load_request=lambda:dict(exact_buff_ids=list(range(199001,199030)),buff_group_references=[],source=source)
    decoder.REQUEST_SHA=source['sha256'];out=decoder.read_entry_buffs(rd,base,max_seconds=10)
    for row in out['rows']:
        for field,limit in(('name',512),('description',4096)):
            at=int(row['string_pointers'][field],16);data=b''
            if not at:row[field+'_utf8']='';continue
            for offset in range(0,limit,32):
                part=rd(at+offset,32);data+=part
                if b'\0'in part:row[field+'_utf8']=data.split(b'\0',1)[0].decode('utf8');break
            else:raise ValueError('原始Buff名称/描述字符串越界')
    out['search_boundary']='原始199001施放限制及保留membership中199001..199029；仅名称和回调取证，编号相邻不证明归属'
    return out


def scan_recast(rd,base,*,max_seconds=15):
    groups=(2500522,)if '--recast-late'in sys.argv else(2500401,2500402,2500403)
    q=lambda at:struct.unpack('<Q',rd(at,8))[0]
    world=q(base+0x6ae5058);manager=q(world+0x190);buckets=q(manager+0x98)
    count=struct.unpack('<I',rd(manager+0xa0,4))[0]
    if not 1<=count<=1000000:raise ValueError('原始SkillData桶数越界')
    heads=b''.join(rd(buckets+i,min(65536,count*8-i))for i in range(0,count*8,65536));seen=set();ids=[]
    for head, in struct.iter_unpack('<Q',heads):
        node=head;chain=set()
        while node:
            if node in chain or len(chain)>=128 or len(seen)>100000:raise ValueError('原始技能链边界异常')
            chain.add(node)
            if node in seen:break
            seen.add(node);sid,pointer,nxt=struct.unpack('<I4xQQ',rd(node,24));node=nxt
            if not pointer:continue
            key,group=struct.unpack('<I4xI',rd(pointer,12))
            if group in groups:
                if key!=sid:raise ValueError('原始技能key与row不一致')
                ids.append(sid)
    for off in range(0,len(heads),65536):
        if rd(buckets+off,min(65536,len(heads)-off))!=heads[off:off+65536]:raise ValueError('技能桶头在采集中变化')
    path=CORE/'static/shenbing/active_resource_reader.py'
    spec=importlib.util.spec_from_file_location('town_recast_resource_decoder',path)
    decoder=importlib.util.module_from_spec(spec);spec.loader.exec_module(decoder)
    decoder.load_request=lambda:dict(skill_ids=sorted(ids),source={'sha256':hashlib.sha256((CORE/'static/equipment/weapon_effects.json').read_bytes()).hexdigest(),'name':'weapon_effects.json'})
    out=decoder.read_active_resources(rd,base,max_seconds=15)
    return dict(groups=groups,selected=ids,scanned=len(seen),definitions=out,
        cooldowns=owner.read_skill_cd_bindings(rd,base,ids))


def scan_buff_names(rd,base,*,max_seconds=10):
    q=lambda at:struct.unpack('<Q',rd(at,8))[0]
    world=q(base+0x6ae5058);manager=q(world+0x2f0);buckets=q(manager+0x98)
    count=struct.unpack('<I',rd(manager+0xa0,4))[0]
    if not 1<=count<=65536:raise ValueError('原始BuffData桶数越界')
    heads=b''.join(rd(buckets+i,min(65536,count*8-i))for i in range(0,count*8,65536));seen=set();matches=[];strings={}
    def text(at):
        if not at:return ''
        if at in strings:return strings[at]
        data=b''
        for off in range(0,512,32):
            part=rd(at+off,32);data+=part
            if b'\0'in part:
                out=data.split(b'\0',1)[0].decode('utf8');strings[at]=out;return out
        raise ValueError('Buff名字符串越界')
    for head, in struct.iter_unpack('<Q',heads):
        node=head;chain=set()
        while node:
            if node in chain or len(chain)>=128 or len(seen)>30000:raise ValueError('原始Buff链边界异常')
            chain.add(node)
            if node in seen:break
            seen.add(node);sid,pointer,nxt=struct.unpack('<I4xQQ',rd(node,24));node=nxt
            if not pointer:continue
            name=text(q(pointer+8));icon=text(q(pointer+24))
            if any(term in(name+' '+icon).lower()for term in('大悲','天地交征','dabeifu','dbf')):matches.append(dict(id=sid,name=name,icon=icon))
    for off in range(0,len(heads),65536):
        if rd(buckets+off,min(65536,len(heads)-off))!=heads[off:off+65536]:raise ValueError('Buff桶头在采集中变化')
    path=CORE/'static/combat/entry_buff_condition_reader.py'
    spec=importlib.util.spec_from_file_location('dabei_named_buff_decoder',path)
    decoder=importlib.util.module_from_spec(spec);spec.loader.exec_module(decoder)
    membership=CORE/'static/combat/shared_buff_resources.json'
    source=dict(path=membership.relative_to(CORE).as_posix(),sha256=hashlib.sha256(membership.read_bytes()).hexdigest())
    decoder.load_request=lambda:dict(exact_buff_ids=[r['id']for r in matches],buff_group_references=[],source=source)
    decoder.REQUEST_SHA=source['sha256'];out=decoder.read_entry_buffs(rd,base,max_seconds=10)
    return dict(search_boundary='当前原始BuffData名称/图标精确匹配大悲、天地交征、dabeifu、dbf；名称只选证据，不据此自动授予',scanned=len(seen),matches=matches,definitions=out)


if __name__=='__main__':main()
