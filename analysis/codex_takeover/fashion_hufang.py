"""呼芳临时动作的原SkillLogical及BuffLogical定义。"""
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import struct

ROOT = 20162017
SOW = 20162018
THANKS = 300034
FLOWERS = 300035
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/hufang_original_rows.json'
SOURCE_SHA = '2fc153c147c8219e94b92752bb1830d7be76964cf59cb0203c5eed0f757e2a09'


@lru_cache(maxsize=1)
def _source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original Hufang resource rows changed')
    return json.loads(raw)


def _functions(fields):
    return {name: dict(null=value is None, frames=[] if value is None else copy.deepcopy(value['frames']))
            for name, value in fields.items() if name.endswith('Func')}


def cast_time_ms():
    return _source()['root']['fields']['m_fCastLength']


def includes(origin, direction, point):
    """用原圆形参数判定同层玩家的物理中心点。"""
    fields = _source()['root']['fields']
    offset = fields['m_fSelectDistanceOffset']
    dx = point[0] - origin[0] - offset * math.cos(direction)
    dy = point[1] - origin[1] - offset * math.sin(direction)
    return (origin[3] == point[3] and abs(point[2] - origin[2]) <= fields['m_nSelectHeight']
            and math.hypot(dx, dy) <= fields['m_fSelectRange'] + 1e-9)


def sow_row():
    fields = _source()['seed']['fields']
    words = [0] * 32
    words[0], words[2], words[10] = fields['m_nSkillID'], fields['m_nLevelGroup'], fields['m_nLevel']
    words[11:15] = [fields[f'm_nCategory{i}'] for i in range(1, 5)]
    words[21] = fields['m_eCastType']
    words[23] = struct.unpack('<I', struct.pack('<f', fields['m_fCastLength']))[0]
    return dict(id=fields['m_nSkillID'], group_at8=fields['m_nLevelGroup'], byte_at28=fields['m_nLevel'],
                words=words, additional_categories=list(fields['m_nCategoryArray']),
                costMP=fields['m_nCostMP'], cdLength=fields['m_fCDLength'],
                behaviorID=fields['m_nBehaviorID'], subSkills=dict(values=list(fields['m_kSubSkillsArray'])),
                selection=dict(cooperatorType=fields['m_eCooperatorType'], refPoint=fields['m_eSelectRefPoint'],
                               method=fields['m_eSelectMethod'], connectivity=fields['m_eSelectConnectivity'],
                               modelType=fields['m_eSelectModelType'], range=fields['m_fSelectRange'],
                               identity=fields['m_eSelectIdentity'], distanceMin=fields['m_nNeedsDistanceMin'],
                               distanceMax=fields['m_nNeedsDistanceMax']),
                functions=_functions(fields), literal_book_source=True)


def sow_cooldown():
    fields = _source()['seed']['fields']
    # 原1B069CD为无子技能的基项直接写入本技能ID。
    return dict(id=SOW, cd_id=SOW, native_cd_ms=int(fields['m_fCDLength']),
                groups=[dict(id=group, duration_ms=ms, factor=factor)
                        for group, ms, factor in zip(fields['m_nGCDGroupIDArray'], fields['m_fGCDLengthArray'],
                                                     fields['m_fGCDFactorArray'], strict=True)],
                source='Original SkillLogical base row, native 1B069CD')


def flowers_definition():
    fields = _source()['plant']['fields']
    categories = [fields[f'Category{i}'] for i in range(1, 5)]
    extras = list(fields['CategoryArray'])
    return dict(id=FLOWERS, group=fields['Group'], behavior=fields['dwBehaviorID'], level=fields['Level'],
                maxStack=fields['MaxStack'], param=fields['Param'], categories=categories,
                all_categories=list(dict.fromkeys(categories + extras)), extra_categories=extras,
                extra_categories_captured=True, functions=_functions(fields),
                flags=dict(show=fields['bShow'], showSource=fields['bShowTipBuffSrc'], debuff=fields['bDebuff'],
                           removable=fields['bRemovable'], highlight=fields['bHighLight']))
