"""原洗练等级、材料和客户端235C880/235CA10的完整候选筛选。"""
from functools import lru_cache
from pathlib import Path
import json, math, struct

ROOT=Path(__file__).resolve().parent
TABLES=ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_tables.json'
POOLS=ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_pools.json'


@lru_cache(maxsize=1)
def resources():
    from affix_catalog import resources as cards
    data=cards();tables=json.loads(TABLES.read_bytes());pools=json.loads(POOLS.read_bytes())
    for source in(tables,pools):
        if not(source['read_only']and source['stable']and source['capture_complete']):raise ValueError('Incomplete original refine tables')
    materials={struct.unpack_from('<i',bytes.fromhex(r['raw_hex']))[0]:r['integer_vectors']['0x8']
               for r in tables['tables']['ResetAffixItemTable']['rows']}
    stages={}
    for r in tables['tables']['ResetAffixLevelTable']['rows']:
        raw=bytes.fromhex(r['raw_hex']);level,priority=struct.unpack_from('<ii',raw);v=r['integer_vectors']
        if len(materials[priority])!=1 or len(v['0x58'])!=1 or len(v['0x8'])!=len(v['0x20'])or len(v['0x8'])!=len(v['0x38']):
            raise ValueError('Original refine arrays disagree')
        stages[level]=dict(level=level,priority=priority,material_id=materials[priority][0],material_count=v['0x58'][0],
            outcomes=[dict(level=a,weight=b,luck=c)for a,b,c in zip(v['0x8'],v['0x20'],v['0x38'])],
            luck_limit=struct.unpack_from('<i',raw,0x50)[0],item_level=struct.unpack_from('<i',raw,0x70)[0],
            item_quality=struct.unpack_from('<i',raw,0x74)[0],player_level=struct.unpack_from('<i',raw,0x78)[0])
    if set(stages)!=set(range(1,13)):raise ValueError('Original refine stages incomplete')
    scalar=json.loads((ROOT/'static/affix/affix_item_cfg_scalars_20261111.json').read_bytes())['items'];by_attr={}
    # Native4811580 walks the original vector and returns its first match.
    for r in scalar.values():by_attr.setdefault(r['iAffixAttrId'],r['ItemId'])
    prefixes=[]
    for r in pools['rows']:
        raw=bytes.fromhex(r['raw_hex']);kind=struct.unpack_from('<i',raw,0x5c)[0]
        if raw[0x104]or kind not in(0,2,4):continue
        grade=struct.unpack_from('<i',raw,0x70)[0];chance=struct.unpack_from('<f',raw,0x78)[0]
        if not math.isfinite(chance)or chance<=0:raise ValueError('Invalid original refine prefix weight')
        ids,weights=r['iEquipAdditionIDArray'],r['nResetWeightArray']
        if len(ids)!=len(weights)or any(w<0 for w in weights)or not sum(weights):raise ValueError('Invalid original refine variant weights')
        choices=[dict(template_id=by_attr[tid],weight=w)for tid,w in zip(ids,weights)if w]
        equip=struct.unpack_from('<i',raw,0x58)[0]
        for choice in choices:
            card=data['items'][str(choice['template_id'])]
            if card['QualityLv']!=grade or equip not in card['AllowEquipPosArray']or 0 not in card['AllowPosArray']:
                raise ValueError('Original refine target card/slot mismatch')
        prefixes.append(dict(id=r['id'],grade=grade,equip=equip,min_level=struct.unpack_from('<i',raw,0x64)[0],
                             min_quality=struct.unpack_from('<i',raw,0xf8)[0],weight=chance.as_integer_ratio(),choices=choices))
    return dict(stages=stages,prefixes=prefixes)


def candidates(card,actor_level):
    data=resources();source=data['stages'][card['QualityLv']];grades={o['level']for o in source['outcomes']};out={}
    for r in data['prefixes']:
        if (r['grade']in grades and r['equip']in card['AllowEquipPosArray']and r['min_level']<=source['item_level']
            and r['min_quality']<=source['item_quality']and actor_level>=data['stages'][r['grade']]['player_level']):
            out.setdefault(r['grade'],[]).append(r)
    return out


def choose(rows,randbelow,*,fractional=False):
    if fractional:
        denominator=max(r['weight'][1]for r in rows)
        weights=[r['weight'][0]*(denominator//r['weight'][1])for r in rows]
    else:weights=[r['weight']for r in rows]
    ticket=randbelow(sum(weights))
    for row,weight in zip(rows,weights):
        if ticket<weight:return row
        ticket-=weight
    raise AssertionError('Refine ticket escaped original weight intervals')
