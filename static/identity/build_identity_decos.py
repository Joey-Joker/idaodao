"""Original identity decorator IDs, parsed fixed stSkillDecoTable prefixes."""
from pathlib import Path
import sys,json,hashlib,struct,math
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];SHEN=HERE.parent/'shenbing'
sys.path.insert(0,str(CORE));sys.path.insert(0,str(SHEN))
from identity_catalog import IdentityCatalog
from parse_deco_binary_headers import Reader


def build():
    catalog=IdentityCatalog();wanted=set()
    for row in catalog.talents.values():
        if row.get('m_bIsValid')!='1':continue
        wanted.update(effect['param1'] for effect in catalog.effects(row) if effect['type']=='ITE_ADD_SPELL_DECO')
    inventory=json.loads((SHEN/'deco_binary_inventory.json').read_text(encoding='utf8'))
    enums=json.loads((SHEN/'deco_enums.json').read_text(encoding='utf8'));fields={v:k for k,v in enums.items() if k.startswith('DF_')}
    records=[];by_id={}
    for source in inventory['binary_records']:
        raw=(SHEN/source['slice_file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('original SkillDeco slice changed')
        for did in sorted(wanted):
            start=0
            while (start:=raw.find(struct.pack('<I',did),start))>=0:
                pos=start;start+=4
                if raw[pos-2:pos]!=b'\x1f\0':continue
                rd=Reader(raw,pos)
                row={'id':rd.number(),'group_id':rd.number(),'categories':rd.integers(),'priority':rd.number(),
                     'fields':rd.integers(),'type':rd.number(),'scope':rd.number(),
                     'level_group_ids':rd.strings(),'level_group_tip_ids':rd.strings(),'skill_categories':rd.integers()}
                if row['id']!=did or row['type'] not in range(4) or row['scope'] not in range(2) or any(i not in fields for i in row['fields']):raise ValueError('original identity SkillDeco prefix bounds')
                numbers=struct.unpack_from('<fffffif',raw,rd.offset)
                if not all(math.isfinite(n) for n in numbers):raise ValueError('original identity SkillDeco numeric prefix')
                row['numeric_prefix']=dict(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param','cast_group_param','select_method','select_range'),numbers))
                row['field_names']=[fields[i] for i in row['fields']]
                key=str(did)
                if key in by_id and by_id[key]!=row:raise ValueError('conflicting identity SkillDeco prefix '+key)
                by_id[key]=row
                records.append({'id':did,'source_resource':source['split_resource_name'],'source_offset':source['offset']+pos,
                    'source_slice_sha256':source['sha256'],'prefix_sha256':hashlib.sha256(raw[pos:rd.offset+28]).hexdigest()})
    result={'schema':'original-identity-skill-deco-prefix-v1','deco_ids':sorted(wanted),'definitions':by_id,'records':records,
            'missing':sorted(wanted-set(map(int,by_id))),
            'limits':'Original stSkillDecoTable fixed prefixes validate physical IDs only. Full statements and current loaded equivalence are not asserted.'}
    (HERE/'deco_resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result


if __name__=='__main__':
    result=build();print(json.dumps({'wanted':len(result['deco_ids']),'unique':len(result['definitions']),'records':len(result['records']),'missing':result['missing']}))
