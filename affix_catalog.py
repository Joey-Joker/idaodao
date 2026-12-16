"""原商城词缀及完整后续升级配置、品质材料、物品限制和13部位定义。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,re,struct

ROOT=Path(__file__).resolve().parent
RULES=ROOT/'static/affix/b2b2d469b48241db822b6f408d4bb77e_item_rules.json'
UI=ROOT/'static/affix/b2b2d469b48241db822b6f408d4bb77e_assemble_config.json'
LUA=ROOT/'static/dungeons/event_chain/common_logic/Common_93186995.lua'
UPGRADE_RULES=ROOT/'static/affix/6d2f68035bf141a1adf3f19b898ac37f_wash_item_rules.json'
UPGRADE_POLICIES=ROOT/'static/affix/2c0ffc0eb77f4df09ddf92e2c8b497b7_upgrade_item_policies.json'
REFINE_POLICIES=tuple(ROOT/f'static/affix/6d2f68035bf141a1adf3f19b898ac37f_refine_policies_batch{n}.json'for n in range(4))


@lru_cache(maxsize=1)
def resources():
    base=json.loads(RULES.read_bytes());data=json.loads(UPGRADE_RULES.read_bytes());ui=json.loads(UI.read_bytes())
    extra=json.loads(UPGRADE_POLICIES.read_bytes())
    refinement=[json.loads(p.read_bytes())for p in REFINE_POLICIES]
    for source in(base,data,ui,extra,*refinement):
        if not(source['read_only']and source['stable']and source['capture_complete']):raise ValueError('Incomplete original affix resource capture')
        if source.get('missing_items'):raise ValueError('Missing original affix item policies')
    if data['missing_items']or extra['missing_items']:raise ValueError('Missing original affix item rules')
    if any(data['items'][key]!=row for key,row in base['items'].items()):raise ValueError('Original affix item snapshots disagree')
    original=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    proof=json.loads((ROOT/'static/affix/assemble_lua_source_proof_20261112.json').read_bytes())
    if not proof['exact_bytes_match']or hashlib.sha256(LUA.read_bytes()).hexdigest()!=proof['decompressed_sha256']:
        raise ValueError('Original affix Lua source changed')
    if len({source['exe_sha256']for source in(base,data,ui,extra,*refinement)})!=1:raise ValueError('Original affix executable snapshots disagree')
    match=re.search(r'^JianLianUnlockLevel\s*=\s*(\d+)\s*$',LUA.read_text(encoding='utf8'),re.M)
    if match is None:raise ValueError('Original affix opening level missing')
    parts={r['equip_position']:r for r in ui['equipment']}
    if len(parts)!=len(ui['equipment'])or set(parts)!=set(range(13)):raise ValueError('Original affix equipment configuration')
    lifetime=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
    policies={**original['item_policies'],**extra['item_policies']}
    for source in refinement:policies.update(source['item_policies'])
    for key,row in data['items'].items():
        policy=policies[key]
        if row['ItemId']!=int(key)or items[key]['ext_param_type']!=34 or policy['binding']!=1 or any(policy[f]for f in lifetime):
            raise ValueError('Unsupported original affix item lifecycle: '+key)
        if any(p not in parts for p in row['AllowEquipPosArray']):raise ValueError('Original affix target part')
        if any(not 0<=s<len(parts[p]['slot_names'])for p in row['AllowEquipPosArray']for s in row['AllowPosArray']):
            raise ValueError('Original affix target slot')
        if row['OutputItem']and str(row['OutputItem'])not in data['items']:raise ValueError('Original affix next template missing')
        if row['CostItemArray']or row['CostItemNumArray']:raise ValueError('Unrecovered additional affix upgrade costs')
    from additional_attributes import rows
    attributes=rows();scores={}
    for key,row in data['items'].items():
        scores[int(key)]=struct.unpack_from('<i',bytes.fromhex(attributes[row['iAffixAttrId']]['raw']),0x24)[0]
    # The original extra donor is an ordinary BIND_GET material, not a wearable
    # ext34 card. Its complete scalar row is retained in the original vector.
    material=json.loads((ROOT/'static/affix/affix_item_cfg_scalars_20261111.json').read_bytes())['items']['1801608']
    policy=policies['1801608']
    if material['isMaterialAffix']!=1 or material['OutputItem']or policy['binding']!=2 or any(policy[f]for f in lifetime):
        raise ValueError('Unrecovered original affix fragment donor')
    scores[1801608]=struct.unpack_from('<i',bytes.fromhex(attributes[material['iAffixAttrId']]['raw']),0x24)[0]
    if any(value<=0 for value in scores.values()):raise ValueError('Original affix quality score must be positive')
    item_rows={key:items[key]for key in data['items']}
    return dict(items=data['items'],equipment=ui['equipment'],parts=parts,open_level=int(match[1]),item_rows=item_rows,
                mall_item_ids=set(base['items']),quality_scores=scores,material_ids={1801608,530000001})
