"""茶戏原四技能及本地父姿态关联清理；不授予动作书或临时技能。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json

ROOT=20201813
FIRST=20201814
SECOND=20201815
STOP=20201826
POSE=402240
VARIANTS=(402237,402238,402239)
PARENT='literal_tea_parent_serial'
SOURCE=Path(__file__).resolve().parent/'static/mall/fashion_resources/cylinder_self_action_closures_20261112_v2.json'
SHA='9d4af3b6050baddc820ed731b5c80fc12f3b5e3ecd657c912c9f416d7bea174a'
BEHAVIORS=SOURCE.with_name('tea_original_behavior_facts_20261112.json')
BEHAVIOR_SHA='fcd5c06fe56c7d491539fee258f7aba6588133abf5ebcff423042376560c27a8'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books,buff_material
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('Original tea source changed')
    if hashlib.sha256(BEHAVIORS.read_bytes()).hexdigest()!=BEHAVIOR_SHA:
        raise ValueError('Original tea behavior source changed')
    data=json.loads(raw);actual=books()
    if actual['books'][2020338]!=data['books']['2020338']:raise ValueError('Original tea book changed')
    for sid in(ROOT,FIRST,SECOND,STOP):
        if actual['rows'][sid]!=data['raw_rows'][str(sid)]:raise ValueError('Original tea skill changed')
    for bid in(*VARIANTS,POSE):
        if buff_material()[bid]!=data['raw_buffs'][str(bid)]:raise ValueError('Original tea Buff changed')
    return data


def supported(row):
    if row['id']not in(ROOT,FIRST,SECOND,STOP):return False
    original=material()['raw_rows'][str(row['id'])]
    return all(row[k]==original[k]for k in('functions','selection','words','behaviorID','costMP','cdLength','subSkills'))


def interrupt(row,name,values):
    # 原自身InterruptSkill由付款成功后的install_entry.cancel承担，失败不取消旧动作。
    if row['id']!=STOP or not supported(row)or name!='LogicFunc'or values!=['EventSource']:
        raise ValueError('Original tea self interruption changed')


def _parent(controller,rows):
    row=rows.get(str(POSE))
    if(row is not None and row.get('literal_book_source')==ROOT
       and row.get('literal_book_anchor')==ROOT and row['source']==controller.actor):return row
    return None


def reconcile(controller,state,packets):
    """LOCAL：父240消失或换代时，只撤其自产子姿态，原BuffOut没有此回调。"""
    from native_buff_protocol import build_buff_remove
    rows=state.get('buffs',{}).get(str(controller.actor),{});parent=_parent(controller,rows)
    for bid in VARIANTS:
        row=rows.get(str(bid))
        if row is None or PARENT not in row:continue
        if parent is not None and row[PARENT]==parent['serial']:continue
        del rows[str(bid)]
        if row['native']:packets.append(build_buff_remove(controller.actor,bid,row['serial']))


def bind(controller,state,buff,packets):
    rows=state['buffs'][str(controller.actor)]
    if buff in VARIANTS:
        parent=_parent(controller,rows)
        if parent is not None:rows[str(buff)][PARENT]=parent['serial']
    reconcile(controller,state,packets)
