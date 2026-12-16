"""原时装动作的穿着条件、状态和换装清理。"""
import copy

from fashion_mahjong_draw import JACKET as DRAW_JACKET, MARKER as DRAW_MARKER, ROOT as DRAW_ROOT

# 原宜裳名ShuXiuHuanZhuang、锦城套504及标识部位名称对应。
# 客户端被动spell的QS为空；此四件映射是明确的离线重建。
MARKERS={4590:400959,4591:400960,4592:400961,4593:400962}
ROOT=20200841
# 各穿戴标识只控制对应部位的换装状态。
PART_APPEARANCES={400959:400950,400960:400963,400961:400964,400962:400965}
CHANGE_ACTIONS={20200858,20200859,20200860}
# 衣柜3643..3646各绑定原被动20200863..20200866，按冠、袍、腕、履对应原穿戴标识。
YIPO_ROOT, YIPO_PANEL = 20200702, 400975
YIPO_ACTIONS = frozenset(range(20200867, 20200872))
WEAR_MARKERS = {ROOT: MARKERS, YIPO_ROOT: {3643: 400967, 3644: 400968, 3645: 400969, 3646: 400970}}
# 400975还授予场景互动「夺笋」，它不在原ShowTempSkill的五个换装按钮中。
YIPO_BAMBOO = 20200847
# 宜裳另两项动作会直接检查穿戴，不使用锦城的部位标识。
EQUIPPED_ACTIONS = {20200937: (4645, 401050), 20200939: (4660, 401052)}
YI_ROOT, YI_CHANGE = 20201464, 20201465
# 燃动天涯上衣1109的原被动20201463与401713的tunic_card表现对应。
OUTFIT_MODES = {DRAW_ROOT: (DRAW_JACKET, DRAW_MARKER), YI_ROOT: (1109, 401713)}


def mode_worn(profile, spell):
    fashion, _ = OUTFIT_MODES[spell]
    return spell in profile.get('_literal_book_skills', ()) and fashion in profile.get('_literal_fashion_equipped', ())


def validate_mode(controller, spell):
    if spell in OUTFIT_MODES and not mode_worn(controller.profile, spell):
        raise ValueError('original_cosmetic_requires_worn_jacket')


def prepare_mode(controller, spell, state, packets):
    validate_mode(controller, spell)
    _, marker = OUTFIT_MODES[spell]
    active = state['buffs'].get(str(controller.actor), {})
    if str(marker) not in active:
        controller.add_buff(state, controller.actor, marker, 0, packets,
                            lifetime='cosmetic-scene', literal_book=True)
        state['buffs'][str(controller.actor)][str(marker)].update(
            literal_book_source=spell, literal_book_anchor=spell)


def worn(profile,root):
    if root not in profile.get('_literal_book_skills',()):return {}
    return {fid:buff for fid,buff in WEAR_MARKERS[root].items()if fid in profile.get('_literal_fashion_equipped',())}


def prepare(controller,state,packets,root):
    """将实穿标识放入当次换装事务的草稿。"""
    active=state.get('buffs',{}).get(str(controller.actor),{})
    for fid,buff in worn(controller.profile,root).items():
        if str(buff)in active:continue
        controller.add_buff(state,controller.actor,buff,0,packets,lifetime='cosmetic-scene',literal_book=True)
        row=state['buffs'][str(controller.actor)][str(buff)]
        row.update(literal_book_source=root,literal_book_anchor=root,literal_fashion_source=fid)


def profile_changed(controller,profile):
    from native_buff_protocol import build_buff_remove
    from fashion_temporary_skills import changes,grants
    if controller.state is None:return []
    active=controller.state['buffs'].get(str(controller.actor),{})
    current=worn(profile,ROOT)
    removed={r['id']for r in active.values()
        if r.get('literal_book_anchor') == ROOT and 'literal_fashion_source' in r
        and current.get(r['literal_fashion_source'])!=r['id']}
    appearances={PART_APPEARANCES[marker] for marker in removed}
    equipped = profile.get('_literal_fashion_equipped', ())
    old = controller.profile
    yipo_changed = (tuple(equipped) != tuple(old.get('_literal_fashion_equipped', ()))
                    or profile.get('_literal_fashion_set') != old.get('_literal_fashion_set')
                    or profile['id'] != old['id']
                    or YIPO_ROOT not in profile.get('_literal_book_skills', ()))
    unavailable_actions = {spell: appearance for spell, (fashion, appearance) in EQUIPPED_ACTIONS.items()
                           if fashion not in equipped}
    unavailable_modes = {spell for spell in OUTFIT_MODES if not mode_worn(profile, spell)}
    if controller.profile['id'] != profile['id']:
        unavailable_modes.update((YI_ROOT, YI_CHANGE))
    elif YI_ROOT in unavailable_modes and mode_worn(controller.profile, YI_ROOT):
        unavailable_modes.add(YI_CHANGE)
    retired_modes = set()
    retire = []
    for key, row in active.items():
        anchor = row.get('literal_book_anchor')
        if anchor in unavailable_modes or anchor == YIPO_ROOT and yipo_changed:
            retired_modes.add(anchor)
            retire.append(key)
            continue
        if row['id'] in removed:
            retire.append(key)
            continue
        if anchor != ROOT or row['source'] != controller.actor:
            continue
        spell = row.get('literal_book_source')
        if (spell in CHANGE_ACTIONS and row['id'] in appearances
                or row['id'] == unavailable_actions.get(spell)):
            retire.append(key)
    previous = copy.deepcopy(controller.state) if removed or YIPO_ROOT in retired_modes else None
    packets=[]
    for key in retire:
        row = active.pop(key)
        if row['native']:packets.append(build_buff_remove(controller.actor,row['id'],row['serial']))
    if controller.pending:
        spell=controller.pending['plan']['spell']
        lost_grant = (previous is not None and spell in CHANGE_ACTIONS
                      and spell in grants(controller, previous, expired=True) and not controller.handles(spell))
        if (spell in unavailable_actions or spell in retired_modes or lost_grant
                or yipo_changed and spell in YIPO_ACTIONS):
            controller.cancel('fashion_changed')
    if previous is not None:
        packets.extend(changes(controller,previous,controller.state))
    return packets
