"""持物面板的原配饰动作、姿态和释物。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path


ROOT, PANEL = 20182894, 400731
BUTTERFLIES, WINDMILL = 400934, 400986
RETURN, CLEAR = 20200826, 20200915
FOLD_UMBRELLA = 20200740
UMBRELLAS = frozenset({400803, 401373, 401375, 401377, 401379})
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_held_props_original.json'
SOURCE_SHA = 'c7cc8996e5810b13b1eaadefca14a219e3a405c2033e75b63ce7887cb04bc6b9'


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('原持物面板数据已改变')
    document = json.loads(raw)
    return {section: {int(key): value for key, value in rows.items()}
            for section, rows in document.items() if section != 'panel'}


@cache
def wardrobe_effects():
    source = original()
    return {(spell, buff): (source['garments'][spell], any(
                op['operation_name'] == 'ModifyProperty'
                for frame in source['buffs'][buff]['functions']['PersistFunc']['frames']
                for op in frame['operations']))
            for spell, buffs in source['effects'].items() for buff in buffs}


@cache
def _pose_statuses():
    from literal_skill_books import status_parameters

    return {buff: status_parameters(buff, definition)
            for buff, definition in original()['buffs'].items() if definition['behavior']}


def visible_pose_statuses(buff, anchor):
    if anchor == ROOT or buff in original()['effects'].get(anchor, ()):
        return _pose_statuses().get(buff)
    return None


def return_step(spell, function, values):
    return (spell == RETURN and function == 'LogicFunc'
            and values == ['EventSource', 'EventSource', str(CLEAR), '4500', '0'])
