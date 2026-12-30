"""原装备表中恢复的外装，保留序列化记录中的模型和部位。"""
import hashlib,json
from pathlib import Path
from equipment_attributes import fixed_fields

SOURCE=Path(__file__).resolve().parent/'static/equipment/timed_weapon_resources_20261112/timed_weapon_56_decoded.json'
SOURCE_SHA256='b096c2472170294434ebfeec39d4e3c4ed948196f0e4f53388f9f462a0acde64'
CLOUD_SOURCE=SOURCE.with_name('permanent_cloud_appearances.json')
CLOUD_SOURCE_SHA256='a425fee8b96c8d6b8a9b4b5e972b9c91833b587b85af6135cb3e7ecc9d920d24'
FIXED_GIFT_SOURCE=SOURCE.with_name('fixed_gift_permanent_appearances_20261130.json')
FIXED_GIFT_SOURCE_SHA256='7c76f10085c0994ebb554fe150ff20b948254e1ef74bc1507accd80d251aaf8b'
FIXED_GIFT_TIMED_SOURCE=SOURCE.with_name('fixed_gift_timed_appearances_20261130.json')
FIXED_GIFT_TIMED_SOURCE_SHA256='420098c18c114904502fdeec905ff60688afdcba9527a1dcc3f701129b63495b'
BERRY_GIFT_SOURCE=SOURCE.with_name('berry_gift_permanent_appearance_20261202.json')
BERRY_GIFT_SOURCE_SHA256='95236cb6541b482d95d2d20fe14055072950a272e3f4bd39086dcc669bccaedd'
VICTORY_GIFT_SOURCE=SOURCE.with_name('victory_charm_permanent_appearance_20261202.json')
VICTORY_GIFT_SOURCE_SHA256='efdd2128069a8deaec471d0e750317f8390636ad2b55998ff6d86601974962eb'
LOTUS_GIFT_SOURCE=SOURCE.with_name('lotus_permanent_appearance_20261202.json')
LOTUS_GIFT_SOURCE_SHA256='a23051d6f58cdf4c2c265ba89c3455c69eb191e1dc344f433f5174d7c664023e'
REWARD_GIFT_TIMED_SOURCE=SOURCE.with_name('reward_gift_timed_appearances_20261203.json')
REWARD_GIFT_TIMED_SOURCE_SHA256='2772849b66664f40dfe5c3877659d15d6b38a380e92ba1e42bae0bd0ab54758c'
FEEDBACK_GIFT_SOURCE=SOURCE.with_name('feedback_gift_permanent_appearances_20261203.json')
FEEDBACK_GIFT_SOURCE_SHA256='ab7af99224763c6cf7cf31b68fddc9db5a3060590fb0beb8a82c278aaa9a4209'
BATCH_GIFT_SOURCE=SOURCE.with_name('batch_gift_permanent_appearances_20261203.json')
BATCH_GIFT_SOURCE_SHA256='682f0d8dd29bee10ac709b8444beccc7fff14f3074a7a3348aed09770a284c7f'
LEGACY_REWARD_SOURCE=SOURCE.with_name('legacy_reward_permanent_appearances_20261203.json')
LEGACY_REWARD_SOURCE_SHA256='7fa9a7e934a6d5d11deb1a890001ead23627c6d1b5a2d88eb605600061af197d'

CONTINUED_GIFT_PERMANENT_SOURCE=SOURCE.with_name('continued_gift_permanent_appearances_20261203.json')
CONTINUED_GIFT_PERMANENT_SOURCE_SHA256='255a695130baa1f8f11ed7211043a6ce1c99efe927dbc4eb13f079def77d46c4'
CONTINUED_GIFT_TIMED_SOURCE=SOURCE.with_name('continued_gift_timed_appearances_20261203.json')
CONTINUED_GIFT_TIMED_SOURCE_SHA256='245e21930639c0c21adf365589f25ffa5a446390a65926e9420543dfc459d176'
REWARD_CHAIN_SOURCE=SOURCE.with_name('reward_chain_permanent_appearances_20261206.json')
REWARD_CHAIN_SOURCE_SHA256='562a448d3b3ce16afb21900f395c739d7e1853590d1c28577918dbb692b8b634'


REWARD_CONSUMER_PERMANENT_SOURCE=SOURCE.with_name('reward_consumer_permanent_appearances_20261206.json')
REWARD_CONSUMER_PERMANENT_SOURCE_SHA256='d1e15117f25d39764a062633fb5ec9cf5256258f542976faa02f341599b57ea0'
REWARD_CONSUMER_TIMED_SOURCE=SOURCE.with_name('reward_consumer_timed_appearances_20261206.json')
REWARD_CONSUMER_TIMED_SOURCE_SHA256='4efe19e5729c8c49d73cf3dfdae49ded76f83fa2806db270d0237dbb2013e0b4'

REGISTERED_REWARD_USE_SOURCE=SOURCE.with_name('registered_reward_use79_20261206.json')
REGISTERED_REWARD_USE_SHA256='e94e540eb9c2cbd769ec153346779aa52741a7a40ffe4855d803fdc82776dbf7'
REGISTERED_REWARD_GET_SOURCE=SOURCE.with_name('registered_reward_get4_20261206.json')
REGISTERED_REWARD_GET_SHA256='6f7148aad2dd12a698c7b73029b9b1365d3533a0063b695716c279327cb59092'

REGISTERED_REWARD_PERMANENT_SOURCE=SOURCE.with_name('registered_reward_permanent2158_20261206.json')
REGISTERED_REWARD_PERMANENT_SHA256='1e9598175622663b8a0f73992259197edd1ca39373b24b4ed5cf5de73829d745'


def load_items(source=SOURCE, source_sha=SOURCE_SHA256, *, expire_type=3):
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source_sha:
        raise ValueError('Serialized appearance resource changed')
    items={}
    for key,row in json.loads(raw).items():
        if (key!=str(row['dwStringID'])or row['szTypeTips']not in(('外装','T10外装','套装','尾部')if source==REGISTERED_REWARD_PERMANENT_SOURCE else ('外装','套装')if source in (CONTINUED_GIFT_TIMED_SOURCE,REGISTERED_REWARD_GET_SOURCE) else(('',)if source==FEEDBACK_GIFT_SOURCE else('外装',)))or row['bIsAvatarOutSide']or row['eEquipType']!=0
            or row['enumExpireType']!=expire_type
            or (row['nExpireDuration']<=0 if expire_type else row['nExpireDuration']!=0)
            or not row['szPositionArray']
            or any(not 16<=p<=50 for p in row['szPositionArray'])
            or any(row[f]for f in ('Property1','Property2','Property3','dwSetID','enumPreProcessType','eExtraEffectType',
                'dwCountLimitID','enumExpireType2','nExpireDuration2','ExpireCronArray','ExpireCron2Array',
                'OtherEffect','OtherBatchEffect','OtherClientEffect','dwSkillEffect','dwQuestID',
                'nSpellIDArray','nDecoIDArray','nCondSpellIDArray','nCondTypeArray','nCondParamArray','UseCondition'))
            or any(row[f['name']]for f in fixed_fields())):
            raise ValueError('Unsupported serialized appearance effect: '+key)
        items[key]=dict(id=row['dwStringID'],template_id=row['dwStringID'],name=row['szName'],legacy_appearance=True,
            level_min=row['nLimitLVMin'],level_max=row['nLimitLVMax'],binding=row['enumBinding'],quality=row['enumQuality'],
            positions=row['szPositionArray'],allowed_slots=row['szPositionArray'],allowed_containers=[1,8],
            martial_art_demand=row['szMartialArtDemandArray'],job_demand=row['JobDemandArray'],sex_demand=row['enumSexDemandArray'],
            equip_careers=row['szEquipCareerArray'],condition_types=row['nCondTypeArray'],
            use_condition=row['UseCondition'],use_condition_fail_tip=row['UseConditionFailTip'],
            preprocess_type=row['enumPreProcessType'],extra_effect_type=row['eExtraEffectType'],
            expire_type=row['enumExpireType'],expire_duration=row['nExpireDuration'],
            expire_type2=row['enumExpireType2'],expire_duration2=row['nExpireDuration2'],count_limit_id=row['dwCountLimitID'],
            property1=row['Property1'],property2=row['Property2'],property3=row['Property3'],set_id=row['dwSetID'],
            equip_type=row['eEquipType'],outside_avatar=int(row['bIsAvatarOutSide']),durability=row['nDurableValue'],
            avatars={'avatar_'+suffix:row['szAvatar3D_'+suffix]for suffix in ('b','c','d','z')},
            serialized_resource_offset=row['_offset'],serialized_resource_size=row['_size'])
    return items
