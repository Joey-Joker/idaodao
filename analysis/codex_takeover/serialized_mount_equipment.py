"""原实体坐骑和马具的装备资格；移动属性由原骑乘事务单独消费。"""
from pathlib import Path
import hashlib, json
from equipment_attributes import fixed_fields

SOURCE = Path(__file__).resolve().parent / 'static/movement/physical_mount_equipment38_20261206.json'

def resources():
    from native_mount_speed_resources import PHYSICAL_SHA256
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PHYSICAL_SHA256:
        raise ValueError('原实体坐骑资源已改变')
    return json.loads(raw)

def load_items():
    data = resources()
    items = {}
    for key, row in data['equipment'].items():
        movement = data['movement'][key]
        if (key != str(row['dwStringID']) or row['szPositionArray'] not in ([29], [30])
                or row['bIsAvatarOutSide'] or row['eEquipType'] != 0
                or row['m_nCategoryArray'] != movement['categories']
                or [row['Property1'], row['Property2'], row['Property3']] != [movement['attributes'][0]['id'], 0, 0]
                or any(any(c) for c in movement['conditions'])
                or (row['enumExpireType'], row['nExpireDuration']) not in ((0, 0), (3, 604800), (3, 2592000))
                or any(row[f] for f in ('dwSetID', 'enumPreProcessType', 'eExtraEffectType', 'dwCountLimitID',
                    'enumExpireType2', 'nExpireDuration2', 'ExpireCronArray', 'ExpireCron2Array',
                    'OtherEffect', 'OtherBatchEffect', 'OtherClientEffect', 'dwSkillEffect', 'dwQuestID',
                    'nSpellIDArray', 'nDecoIDArray', 'nCondSpellIDArray', 'nCondTypeArray', 'nCondParamArray', 'UseCondition'))
                or any(row[f['name']] for f in fixed_fields())):
            raise ValueError('实体坐骑存在未恢复的装备效果: ' + key)
        items[key] = dict(id=row['dwStringID'], template_id=row['dwStringID'], name=row['szName'],
            legacy_appearance=True, physical_mount=True, level_min=row['nLimitLVMin'], level_max=row['nLimitLVMax'],
            binding=row['enumBinding'], quality=row['enumQuality'], positions=row['szPositionArray'],
            allowed_slots=row['szPositionArray'], allowed_containers=[1, 8],
            martial_art_demand=row['szMartialArtDemandArray'], job_demand=row['JobDemandArray'],
            sex_demand=row['enumSexDemandArray'], equip_careers=row['szEquipCareerArray'],
            condition_types=row['nCondTypeArray'], use_condition=row['UseCondition'], use_condition_fail_tip=row['UseConditionFailTip'],
            preprocess_type=row['enumPreProcessType'], extra_effect_type=row['eExtraEffectType'],
            expire_type=row['enumExpireType'], expire_duration=row['nExpireDuration'], expire_type2=row['enumExpireType2'],
            expire_duration2=row['nExpireDuration2'], count_limit_id=row['dwCountLimitID'], property1=row['Property1'],
            property2=row['Property2'], property3=row['Property3'], set_id=row['dwSetID'], equip_type=row['eEquipType'],
            outside_avatar=int(row['bIsAvatarOutSide']), durability=row['nDurableValue'],
            avatars={'avatar_' + suffix: row['szAvatar3D_' + suffix] for suffix in ('b', 'c', 'd', 'z')},
            serialized_resource_offset=row['_offset'], serialized_resource_size=row['_size'])
    return items
