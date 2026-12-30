"""Original combat equipment and legacy physical appearance wear gates.

No inventory mutation, implicit destination choice, packet send or process use.
The caller owns instance binding, transaction, state/combat and cooldown gates.
"""
from pathlib import Path
from functools import lru_cache
import copy,json,struct

PATH=Path(__file__).resolve().parent/'static/equipment/catalog.json'
LEGACY_PATH=PATH.with_name('legacy_timed_appearances.json')

class EquipmentError(ValueError):
    def __init__(self,message,code=None):
        super().__init__(message);self.code=code

def integer(value,low,high,label):
    if type(value) is not int or not low<=value<=high:raise EquipmentError('Invalid '+label)
    return value

class EquipmentCatalog:
    def __init__(self,path=PATH):
        doc=json.loads(Path(path).read_text(encoding='utf-8'))
        if doc.get('schema')!='original-equipment-resources' or doc.get('version')!=1:
            raise EquipmentError('Unsupported Equipment catalog')
        self.source_sha256=doc['source_sha256'];self.source=doc['source'];self.table=copy.deepcopy(doc['table'])
        self._items=doc['items']
        legacy=json.loads(LEGACY_PATH.read_bytes())
        if legacy['schema']!='original-legacy-appearance-resources' or legacy['version']!=1:raise EquipmentError('Unsupported legacy appearance catalog')
        self._legacy_items=legacy['items'];self.legacy_source_sha256=legacy['source_sha256']
        if self._items.keys()&self._legacy_items.keys():raise EquipmentError('Duplicate combat/appearance template')
        for key,row in [*self._items.items(),*self._legacy_items.items()]:
            if key!=str(row['id']) or row['template_id']!=row['id']:raise EquipmentError('Equipment ID mismatch')
            appearance=key in self._legacy_items;low,high=(16,50)if appearance else(0,15)
            if not row['allowed_slots'] or any(type(v)is not int or not low<=v<=high for v in row['allowed_slots']):raise EquipmentError('Invalid original equipment positions')
            if row['allowed_slots']!=[v for v in row['positions']if low<=v<=high]:raise EquipmentError('Equipment position mapping mismatch')
            if row['binding'] not in (0,1,2):raise EquipmentError('Unknown Equipment binding enum')
            raw=bytes.fromhex(row['raw_hex']);equip_type=struct.unpack_from('<I',raw,0x548)[0]
            if appearance and (row.get('legacy_appearance')is not True or any(raw[0x2f0:0x3c8]) or
                any(row[k]for k in('property1','property2','property3','set_id','expire_type2','expire_duration2'))or
                row['expire_type']!=3 or row['expire_duration']<=0 or row['outside_avatar']!=0):raise EquipmentError('Unhandled legacy appearance effect')
            if equip_type not in (0,1,2) or row.get('equip_type')!=equip_type:raise EquipmentError('Equipment type/raw mismatch')
            # Original sender routes shared first-position 13/14 to container1.
            containers=[1] if row['positions'][0] in (13,14) else {0:[1,8],1:[1],2:[8]}[equip_type]
            if row.get('allowed_containers')!=containers:raise EquipmentError('Equipment container mapping mismatch')
        from serialized_appearance_catalog import load_items,SOURCE,SOURCE_SHA256,CLOUD_SOURCE,CLOUD_SOURCE_SHA256
        from serialized_appearance_catalog import (FIXED_GIFT_SOURCE,FIXED_GIFT_SOURCE_SHA256,
                                                   FIXED_GIFT_TIMED_SOURCE,FIXED_GIFT_TIMED_SOURCE_SHA256,
                                                   BERRY_GIFT_SOURCE,BERRY_GIFT_SOURCE_SHA256,
                                                   VICTORY_GIFT_SOURCE,VICTORY_GIFT_SOURCE_SHA256,
                                                   LOTUS_GIFT_SOURCE,LOTUS_GIFT_SOURCE_SHA256,
                                                   REWARD_GIFT_TIMED_SOURCE,REWARD_GIFT_TIMED_SOURCE_SHA256,
                                                   FEEDBACK_GIFT_SOURCE,FEEDBACK_GIFT_SOURCE_SHA256,
                                                   BATCH_GIFT_SOURCE,BATCH_GIFT_SOURCE_SHA256,
                                                   LEGACY_REWARD_SOURCE,LEGACY_REWARD_SOURCE_SHA256,
                                                   CONTINUED_GIFT_PERMANENT_SOURCE,CONTINUED_GIFT_PERMANENT_SOURCE_SHA256,
                                                   CONTINUED_GIFT_TIMED_SOURCE,CONTINUED_GIFT_TIMED_SOURCE_SHA256,
                                                   REWARD_CHAIN_SOURCE,REWARD_CHAIN_SOURCE_SHA256,
                                                   REWARD_CONSUMER_PERMANENT_SOURCE,REWARD_CONSUMER_PERMANENT_SOURCE_SHA256,
                                                   REWARD_CONSUMER_TIMED_SOURCE,REWARD_CONSUMER_TIMED_SOURCE_SHA256,
                                                   REGISTERED_REWARD_USE_SOURCE,REGISTERED_REWARD_USE_SHA256,
                                                   REGISTERED_REWARD_GET_SOURCE,REGISTERED_REWARD_GET_SHA256,
                                                   REGISTERED_REWARD_PERMANENT_SOURCE,REGISTERED_REWARD_PERMANENT_SHA256)
        self._legacy_sources={key:self.legacy_source_sha256 for key in self._legacy_items}
        for source,sha,expire_type in ((SOURCE,SOURCE_SHA256,3),(CLOUD_SOURCE,CLOUD_SOURCE_SHA256,0),
                                     (FIXED_GIFT_SOURCE,FIXED_GIFT_SOURCE_SHA256,0),
                                     (FIXED_GIFT_TIMED_SOURCE,FIXED_GIFT_TIMED_SOURCE_SHA256,3),
                                     (BERRY_GIFT_SOURCE,BERRY_GIFT_SOURCE_SHA256,0),
                                     (VICTORY_GIFT_SOURCE,VICTORY_GIFT_SOURCE_SHA256,0),
                                     (LOTUS_GIFT_SOURCE,LOTUS_GIFT_SOURCE_SHA256,0),
                                     (REWARD_GIFT_TIMED_SOURCE,REWARD_GIFT_TIMED_SOURCE_SHA256,3),
                                     (FEEDBACK_GIFT_SOURCE,FEEDBACK_GIFT_SOURCE_SHA256,0),
                                     (BATCH_GIFT_SOURCE,BATCH_GIFT_SOURCE_SHA256,0),
                                     (LEGACY_REWARD_SOURCE,LEGACY_REWARD_SOURCE_SHA256,0),
                                     (CONTINUED_GIFT_PERMANENT_SOURCE,CONTINUED_GIFT_PERMANENT_SOURCE_SHA256,0),
                                     (CONTINUED_GIFT_TIMED_SOURCE,CONTINUED_GIFT_TIMED_SOURCE_SHA256,3),
                                     (REWARD_CHAIN_SOURCE,REWARD_CHAIN_SOURCE_SHA256,0),
                                     (REWARD_CONSUMER_PERMANENT_SOURCE,REWARD_CONSUMER_PERMANENT_SOURCE_SHA256,0),
                                     (REWARD_CONSUMER_TIMED_SOURCE,REWARD_CONSUMER_TIMED_SOURCE_SHA256,3),
                                     (REGISTERED_REWARD_USE_SOURCE,REGISTERED_REWARD_USE_SHA256,3),
                                     (REGISTERED_REWARD_GET_SOURCE,REGISTERED_REWARD_GET_SHA256,2),
                                     (REGISTERED_REWARD_PERMANENT_SOURCE,REGISTERED_REWARD_PERMANENT_SHA256,0)):
            decoded=load_items(source,sha,expire_type=expire_type)
            if decoded.keys()&(self._items.keys()|self._legacy_items.keys()):raise EquipmentError('Duplicate serialized appearance template')
            self._legacy_sources.update({key:sha for key in decoded})
            self._legacy_items.update(decoded)
        from serialized_mount_equipment import load_items as load_mounts
        from native_mount_speed_resources import PHYSICAL_SHA256
        mounts=load_mounts()
        if mounts.keys()&(self._items.keys()|self._legacy_items.keys()):raise EquipmentError('Duplicate physical mount template')
        self._legacy_sources.update({key:PHYSICAL_SHA256 for key in mounts})
        self._legacy_items.update(mounts)

    def row(self,template_id):
        key=str(integer(template_id,1,2**32-1,'equipment template ID'))
        row=self._items.get(key)or self._legacy_items.get(key)
        if row is None:raise EquipmentError('未找到此装备的原始普通装备配置',-117009)
        return copy.deepcopy(row)

    def positions(self,template_id):
        """All explicit native destinations; no first-position auto choice."""
        return list(self.row(template_id)['allowed_slots'])

    def quality(self,template_id):
        # 原Item基类enumQuality，反射4b4d2cd；装备成就1f0ccc9精确比较。
        row=self.row(template_id)
        if 'serialized_resource_offset' in row:return row['quality']
        return struct.unpack_from('<i',bytes.fromhex(row['raw_hex']),0x10)[0]

    def allowed_containers(self,template_id):
        """Native PVE1/PVP8 domains; untyped items preserve requested domain."""
        return list(self.row(template_id)['allowed_containers'])

    def require_eligible(self,template_id,slot,*,level,career,sex=None,job=None,container=None):
        """Validate a requested slot and original wear conditions.

        career is the already recovered native actor-career enum0..13.
        sex, when required, is Equipment SexDemand1 male/2 female/3 loli,
        NOT actor-model gender0..2. It may be omitted for a universal row.
        Unknown nonempty scripts or temporal requirements remain rejected.
        nSTR/nSPI/etc are equipment bonuses, not inferred actor requirements.
        Optional container validates the independently stored PVE1/PVP8
        domain. Omitting it preserves compatibility for pure wear queries.
        """
        row=self.row(template_id);integer(slot,0,50,'equipment destination')
        integer(level,1,255,'role level');integer(career,0,13,'role career')
        if slot not in row['allowed_slots']:raise EquipmentError('装备与目标部位不匹配',-117010)
        if container is not None:
            integer(container,0,255,'equipment container')
            if container not in row['allowed_containers']:raise EquipmentError('装备与目标PVE/PVP装备栏不匹配')
        if level<row['level_min'] or row['level_max'] and level>row['level_max']:
            raise EquipmentError('角色等级不满足装备需求',-117013)
        for field in ('martial_art_demand','equip_careers'):
            demand=row[field]
            if demand and -1 not in demand and career not in demand:raise EquipmentError('当前门派不满足装备需求',-117014)
        sex_demand=row['sex_demand']
        if sex is not None:integer(sex,1,3,'Equipment SexDemand enum')
        if sex_demand and set(sex_demand)!={1,2,3}:
            if sex is None:raise EquipmentError('此装备需要已确认的角色性别信息')
            if sex not in sex_demand:raise EquipmentError('角色性别不满足装备需求',-117011)
        if row['job_demand']:
            if job is None:raise EquipmentError('此装备需要已确认的江湖身份信息')
            integer(job,0,2**31-1,'role identity')
            if -1 not in row['job_demand'] and job not in row['job_demand']:raise EquipmentError('角色江湖身份不满足装备需求',-117012)
        if row['use_condition'] or any(row['condition_types']):raise EquipmentError('此装备还有尚未恢复的原始使用条件')
        if row['preprocess_type'] or row['extra_effect_type']:raise EquipmentError('此装备还有尚未恢复的原始预处理')
        if (row['expire_type']or row['expire_type2'])and not row.get('legacy_appearance'):raise EquipmentError('此装备的时效规则尚未核验')
        if row['count_limit_id']:raise EquipmentError('此装备的数量限制规则尚未核验')
        return dict(template_id=template_id,position=slot,binding=row['binding'],
            bind_on_equip=row['binding']==1,allowed_slots=list(row['allowed_slots']),
            equip_type=row['equip_type'],allowed_containers=list(row['allowed_containers']),
            name=row['name'],source_sha256=self._legacy_sources[str(template_id)] if row.get('legacy_appearance')else self.source_sha256)

    def flags_after_equip(self,template_id,flags):
        """Audited BIND_USE transition only; preserve every other instance bit.

        BIND_GET items are expected bound by their acquisition transaction;
        this pure operation does not reconstruct a past acquisition.
        """
        integer(flags,0,255,'equipment instance flags')
        return flags|1 if self.row(template_id)['binding']==1 else flags

    def name_conflicts(self,template_id,equipped,*,exclude_position=None):
        """Read-only same-name query, not an invented universal wear ban.

        Resource table has no proven unique-name gate. Policy must be supplied
        only when its native rule is established; separate paired slots remain
        separate valid destinations.
        """
        row=self.row(template_id)
        if type(equipped) not in (list,tuple):raise EquipmentError('Invalid equipped records')
        if exclude_position is not None:integer(exclude_position,0,50,'excluded equipment position')
        result=[]
        for item in equipped:
            if type(item) is dict:
                container=item.get('container');position=item.get('position');tid=item.get('template_id')
            else:
                container=getattr(item,'container',None);position=getattr(item,'position',None);tid=getattr(item,'template_id',None)
            if container!=1 or position==exclude_position:continue
            integer(position,0,50,'equipped position')
            other=self.row(tid)
            if other['name']==row['name']:result.append(dict(position=position,template_id=tid,name=other['name']))
        return result

@lru_cache(maxsize=1)
def catalog():
    """Shared read-only catalog instance; public rows are defensive copies."""
    return EquipmentCatalog()

def physical_slots():
    return tuple(sorted({*range(16),*(slot for row in catalog()._legacy_items.values()for slot in row['allowed_slots'])}))

def legacy_appearance_ids():return frozenset(map(int,catalog()._legacy_items))
