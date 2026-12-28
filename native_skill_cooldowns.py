"""Original skill CD type1, with captured derived cdID; no inferred aliases.

4269->1D1BA10->1A34F30 type1 writes actorCD+48. Native1A35110 merges it
to display cache+20. UI191E24E->1A35800 translates spell through World+22A8
node+0C before querying that cache. No spell arithmetic/groupID substitution.
"""
import copy,json
from functools import lru_cache
from pathlib import Path
from cooldown_protocol import CooldownRow,build_cooldown_instance

BINDINGS_PATH=Path(__file__).resolve().parent/'static/combat/skill_cd_bindings.json'

SOURCES={'setter':0x1A34F30,'type1_branch':0x1A34F8D,
    'display_merge':0x1A354F0,'ui_lookup':0x1A35800,
    'slot_lookup':0x191E24E,'binding_builder':0x1B06900,
    'base_binding':0x1B069CD,'subskill_binding':0x1B06C3D}


@lru_cache(maxsize=1)
def _bindings():
    data=json.loads(BINDINGS_PATH.read_text(encoding='utf8'))
    if data.get('schema')!='original-skill-cd-bindings' or data.get('version')!=1 or data.get('missing_required'):
        raise ValueError('unsupported/incomplete captured skill CD catalog')
    rows={}
    for row in data['rows']:
        for key,low in (('id',1),('cd_id',1),('native_cd_ms',0)):
            v=row.get(key)
            if type(v) is not int or not low<=v<2**31:
                raise ValueError('captured skill CD field '+key)
        if row['id'] in rows:raise ValueError('duplicate captured skill CD binding')
        rows[row['id']]=row
    return rows


def binding(skill_id):
    """Detached exact cached binding, orNone if that original ID was not read.

    For a shortcut's CD display use the entrance/request spell, not a damage
    leaf or automatically chosen visual child. UnknownIDs never alias by math.
    """
    if type(skill_id) is not int or not 0<skill_id<2**31:
        raise ValueError('original skill ID required')
    row=_bindings().get(skill_id)
    if row is None:
        from native_equipment_effects import resources as weapon_resources
        row=weapon_resources()['cooldowns'].get(str(skill_id))
    if row is None:
        from literal_skill_books import material as book_material
        row=book_material()['cooldowns'].get(skill_id)
    if row is None:
        from fashion_multi_interact import TEETERBOARD_MODES,teeterboard_source
        if skill_id in TEETERBOARD_MODES:row=teeterboard_source()[skill_id]['cooldown']
    if row is None:
        from fashion_xiangsi import LEAN,TRANSFER,binding as xiangsi_cooldown
        if skill_id in (LEAN,TRANSFER):row=xiangsi_cooldown(skill_id)
    if row is None:
        from fashion_hufang import SOW,sow_cooldown
        if skill_id==SOW:row=sow_cooldown()
    if row is None:
        from fashion_holding_hands import RELEASE,release_row
        if skill_id==RELEASE:
            # Original 1B069CD assigns the base skill's own ID.
            row=dict(id=RELEASE,cd_id=RELEASE,native_cd_ms=int(release_row()['cdLength']),
                     groups=[dict(id=0,duration_ms=0,factor=0)])
    if row is None:
        from fashion_paired_flight import DISABLE,disable_cooldown
        if skill_id==DISABLE:row=disable_cooldown()
    if row is None:
        from fashion_cliff_sit import STAND,original as cliff_sit_original
        if skill_id==STAND:row=cliff_sit_original()['cooldown']
    if row is None:
        from fashion_carry import RELEASE,material
        if skill_id==RELEASE:
            row=dict(id=RELEASE,cd_id=RELEASE,native_cd_ms=int(material()['release_row']['cdLength']),
                     groups=[dict(id=0,duration_ms=0,factor=0)])
    if row is None:
        from native_fybattle_cast_plan import cooldown as fybattle_cooldown
        row=fybattle_cooldown(skill_id)
    return copy.deepcopy(row)


# 已提交追击对应的 BuffBehavior 替换与 SkillLogical 组、时长、系数。
RECAST_GCD_ROWS = {
    16102001: (16102501, ((0, 360, 0), (5, 1500, 1))),                # 无痕剑意·武曲二段
    15307001: (15307101, ((0, 800, 0), (5, 1200, 0), (9, 600, 0))),  # 天龙扑月
    13103001: (13104001, ((0, 0, 1), (9, 0, 1))),                    # 神掌八打
    11131001: (11131002, ((0, 600, 0), (9, 200, 0))),                # 从龙格挡反击
    11150702: (11150703, ((0, 800, 1), (9, 800, 1))),             # 掠瑶台第二式
    11151101: (11151201, ((0, 0, 1), (9, 0, 1))),                 # 沐火归灵·宇
    11151301: (11151302, ((0, 0, 0), (9, 0, 0))),                    # 韶华尽·闪身
    12121001: (12121101, ((0, 1000, 1), (9, 500, 1))),              # 解意孤霜·斩击
}


def effective_gcd_groups(row, captured):
    """Read the three original parallel vectors after selected knack modifiers."""
    fields = []
    changes = row.get('effective_knack_gcd', {})
    for source, modifier, column in (
        ('gcdGroups', 'gcd_groups', 'id'),
        ('gcdLengths', 'gcd_lengths', 'duration_ms'),
        ('gcdFactors', 'gcd_factors', 'factor'),
    ):
        values = (row[source]['values'] if source in row else
                  [group[column] for group in captured])
        change = changes.get(modifier)
        if change:
            if change['operation'] == 2:
                values = change['operands']
            elif change['operation'] == 0 and not any(change['operands']):
                pass  # 和光武曲 18108101 三项增量均为零。
            else:
                raise ValueError(f"未解析的公共调息诀要 {change['row_id']}")
        fields.append(values)
    return [dict(id=g, duration_ms=ms, factor=factor)
            for g, ms, factor in zip(*fields, strict=True)]


def build_skill_cooldown(binding, *, remaining_ms=None, total_ms=None):
    """Incremental4269 type1 on exact captured derived cdID, milliseconds.

    binding is one row from read_skill_cd_bindings. Default total is native
    FullSkill-derived duration; caller may supply its committed effective
    duration (e.g. its authoritative accepted-cast policy). Never extends or
    starts a cooldown on a rejected/retransmitted cast. No GCD rows inferred.
    total0/remaining0 explicitly clears this one CD, not all player cooldowns.
    """
    if not isinstance(binding,dict):raise ValueError('captured skill CD binding required')
    for name in ('id','cd_id'):
        value=binding.get(name)
        if type(value) is not int or not 0<value<2**31:
            raise ValueError('valid captured '+name+' required')
    configured=binding.get('native_cd_ms')
    if type(configured) is not int or not 0<=configured<2**32:
        raise ValueError('native configured CD duration')
    total=configured if total_ms is None else total_ms
    remaining=total if remaining_ms is None else remaining_ms
    if type(total) is not int or not 0<=total<2**32:
        raise ValueError('authoritative total milliseconds')
    if type(remaining) is not int or not 0<=remaining<=total:
        raise ValueError('authoritative remaining milliseconds')
    cd_id=binding['cd_id']
    rows=[CooldownRow(1,cd_id,remaining,total)]
    from native_career_max_ranks import CAREER_MAX_RANK,live_enabled
    if live_enabled():
        info=CAREER_MAX_RANK.get(cd_id)
        if info is not None and info[1]!=cd_id:
            rows.append(CooldownRow(1,info[1],remaining,total))
    return build_cooldown_instance(rows)
