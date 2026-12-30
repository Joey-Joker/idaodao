"""Original AtlasCfg89 normalized definitions, not a settlement algorithm.

No automatic region discovery/achievement/weather approval, material spending,
recipe learning, item grants, proficiency or collection rewards are applied.
"""
from pathlib import Path
from functools import lru_cache
from copy import deepcopy
import hashlib,re,xml.etree.ElementTree as ET

SOURCE=Path(__file__).resolve().parent/'static/identity/performance_hunting_resources/Data.Table.Craft.AtlasCfgTable_90135921.xml'

def _ints(element,tag):
    result=[int(v.attrib['v']) for parent in element if parent.tag==tag for v in parent if 'v' in v.attrib]
    return result

@lru_cache(maxsize=1)
def _catalog():
    raw=SOURCE.read_bytes();tree=ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));out={}
    for element in tree.iter('m_vInfo'):
        if 'm_nAtlasID' not in element.attrib:continue
        r=dict(element.attrib);key=int(r['m_nAtlasID'])
        if key in out:raise ValueError('duplicate original atlas ID')
        items=_ints(element,'m_nCostItemIDArray');amounts=_ints(element,'m_nCostItemNumArray')
        if len(items)!=len(amounts):raise ValueError('original atlas material count')
        material=[dict(template_id=tid,amount=num) for tid,num in zip(items,amounts) if tid or num]
        if any(x['template_id']<=0 or x['amount']<=0 for x in material):raise ValueError('original atlas material definition')
        out[key]={'atlas_id':key,'name':r['m_strName'],'map_id':int(r['m_nMapID']),
            'regions':_ints(element,'m_nRegionArray'),'actor_level':int(r.get('m_nActorLevel',0)),
            'craft_skill_type':1,'craft_skill_level':int(r.get('m_nSkillLevel',0)),
            'conditions':[dict(id=int(r.get('m_nCondID'+str(i),0)),param=int(r.get('m_nCondParam'+str(i),0)),
                label=r.get('m_strCondLabel'+str(i),''),name=r.get('m_strCondName'+str(i),'')) for i in range(1,5)],
            'cast_time_ms':int(r['m_nSinging']),'cast_skill_id':int(r['m_nSingingSkill']),
            'materials':material,'recipe_id':int(r['m_nRecipeID']),'item_id':int(r['m_nItemID']),
            'item_bound':r.get('m_bItemBound')=='TRUE','extra_item_ids':_ints(element,'m_nExtItemIDArray'),
            'original':r}
    if len(out)!=89:raise ValueError('original AtlasCfg89 rows')
    return {'rows':out,'source':{'path':str(SOURCE),'sha256':hashlib.sha256(raw).hexdigest()},
        'runtime_equivalence_verified':False,
        'native':{'table_world_offset':'0x8e8','lookup':'0x48d2ec0',
            'skill_level_actor_level_materials_conditions_AND':'0x2f084a5..0x2f084bb',
            'four_resource_conditions_AND':'0x1e16394,0x1e167d5..0x1e167ed,0x1e17699',
            'general_condition_call':'0x67efaa8->0x1f0bd50','map_region_gate':'0x2f08210'},
        'unproved':['m_nExp/m_nExpCondition domain and full progress calculation',
            'perfect quality/RNG composition including ITAE_ATLAS_PERFECT',
            'server completion versus client animation stage timing',
            'condition9 evaluation domain must be restored, not guessed from labels',
            'item-resource validation/collection-on-use and one-time reward ledger']}

def catalog():return deepcopy(_catalog())

def atlas(atlas_id):
    if type(atlas_id) is not int or atlas_id not in _catalog()['rows']:raise ValueError('unknown original atlas')
    return deepcopy(_catalog()['rows'][atlas_id])

def for_map(map_id):
    if type(map_id) is not int:raise ValueError('atlas map ID')
    return [deepcopy(r) for key,r in sorted(_catalog()['rows'].items()) if r['map_id']==map_id]

def geometric_gate(atlas_id,map_id,region_id):
    """Exact native2F08210 membership once trusted original region is known.

    This does NOT convert a radius/coordinate estimate to a region. Native
    1DA23F0 queries the map's region resource; caller supplies its actual ID.
    """
    row=atlas(atlas_id)
    if type(map_id) is not int or type(region_id) is not int:raise ValueError('atlas map/region integer')
    regions=row['regions']
    return map_id==row['map_id'] and (not regions or regions[0]==0 or region_id in regions)
