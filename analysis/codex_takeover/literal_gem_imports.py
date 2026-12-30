"""18种原脚本明确指定砭石ID的入库映射及完整原记录。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE = Path(__file__).resolve().parent / 'static/cultivation/original_script_gem_import18_20261206.json'
SOURCE_SHA256 = '238ab415b1aaa271bf0caec9bc01316392b08ecf87eb63316851c8fe61a567fe'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original script-gem import resources changed')
    rows = json.loads(raw)['items']
    for key, record in rows.items():
        item = record['item']
        if (item['dwStringID'] != int(key)
                or item['OtherEffect'] != f"ActorCollectAcupointGem({record['gem_id']})"
                or item['UseCondition'] != 'return JudgeActorFreeAcupointBag(1)'):
            raise ValueError('Original script-gem import contract changed: ' + key)
    return rows
