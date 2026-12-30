"""原称号收藏、佩戴及按获得时间计算的有效状态。"""

from dataclasses import replace
import struct
import time

from skill_protocol import request_body, response

TITLE = 997
MOUNTS = frozenset(range(6416, 6421))
ACQUIRED = 0xC1D
SELECT = 0xC1E
INITIAL = 0xC1F
REMOVED = 0xC20
SELECTED = 0xC21
SLOTS = 8
TITLE_COUNT = 0x460


def owns_title(owned):
    return all(owned.get(fid) == 0 for fid in MOUNTS)


def selection(slot):
    return struct.pack('>8H', *(TITLE if i == slot else 0 for i in range(SLOTS)))


def acquired(title=TITLE, *, state=None):
    from title_item_catalog import resources
    data=resources()
    stamp=state.achievements['titles'][str(title)]if state is not None and str(title)in(data['title_lifetimes'].keys()|data['title_calendars'].keys())else 0
    return response(ACQUIRED, struct.pack('>HI', title, stamp))


def expired(state, now):
    from title_item_catalog import resources
    from weekly_calendar_state import week_start
    data=resources();durations=data['title_lifetimes'];calendars=data['title_calendars']
    # 保留原获得时间作历史；拥有位与佩戴槽统一按同一截止时刻投影。
    return {(int(key),stamp)for key,stamp in state.achievements.get('titles',{}).items()
            if (key in durations and stamp+durations[key]<=now)
            or (key in calendars and week_start(stamp)+7*86400<=now)}


def owned(state, *, now=None):
    if now is None:now=time.time()
    return ({int(key)for key in state.achievements.get('titles',{})}-{tid for tid,_ in expired(state,now)}
            |({TITLE}if owns_title(state.fashion_owned)else set()))


def selected(state, *, now=None):
    titles=owned(state,now=now)
    slots = list(state.achievements.get('selected_titles', [0] * SLOTS))
    if state.wardrobe_title_slot is not None and TITLE not in slots:
        slots[state.wardrobe_title_slot] = TITLE
    return [tid if tid in titles else 0 for tid in slots]


def login_notice(state, now):
    from gift_offline_title_effect_rules import title_definitions
    from native_system_chat import build_system_chat

    definitions = title_definitions()
    names = [row['szName'] for tid in selected(state, now=now)
             if (row := definitions.get(str(tid))) and row['strLoginImg']]
    if not names:
        return []
    equipped = '、'.join(f'「{name}」' for name in names)
    return [build_system_chat(f'少侠执锋入江湖，已佩戴{equipped}。', server_time=int(now))]


def initial(state, *, now=None):
    from title_item_catalog import resources
    if now is None:now=time.time()
    titles = owned(state,now=now)
    if not titles and not state.achievements.get('titles'):
        return []
    bits = bytearray(TITLE_COUNT // 8)
    for title in titles:
        bits[title // 8] |= 1 << (title % 8)
    # The client builds the selected title text from its own TitleTable.
    selected_text = struct.pack('>I', 1) + b'\0'
    stamps=[0]*TITLE_COUNT
    data=resources();timed=data['title_lifetimes'].keys()|data['title_calendars'].keys()
    for title in titles:
        if str(title)in timed:stamps[title]=state.achievements['titles'][str(title)]
    return [response(INITIAL, struct.pack('>8H', *selected(state,now=now)) + selected_text
                     + bits + struct.pack('>'+str(TITLE_COUNT)+'I',*stamps) + struct.pack('>I', 0))]


def actor_wire(state, *, now=None):
    from title_item_catalog import resources
    from title_actor_protocol import encode
    slots=selected(state,now=now);definitions=resources()['actor_titles']
    text=''.join(definitions[str(tid)]['definition']['szName']for tid in slots if tid)
    return encode(slots,text)


def actor_sync(state, actor, *, now=None):
    from title_actor_protocol import update
    return update(actor,actor_wire(state,now=now))


def expiry_packets(state, now, removed, *, actor=None):
    return [*(response(REMOVED,struct.pack('>H',tid))for tid,_ in sorted(removed)),
            *([actor_sync(state,actor,now=now)]if actor is not None else[]),
            response(SELECTED,bytes(1)+struct.pack('>8H',*selected(state,now=now))),*initial(state,now=now)]


def validate_slot(slot, owned):
    if slot is not None and (type(slot) is not int or not 0 <= slot < SLOTS or not owns_title(owned)):
        raise ValueError('Invalid equipped wardrobe title')


def handle_select(mall, inner, emit, *, profile_hooks=None):
    from native_purchase_store import transaction_lock

    now=mall.store.wall_clock()
    try:
        body = request_body(SELECT, inner)
        if len(body) != 2 * SLOTS or int.from_bytes(inner[16:24], 'big') != mall.actor:
            raise ValueError('Invalid title selection request')
        slots = struct.unpack('>8H', body)
        if any(tid and tid not in owned(mall.store.state,now=now) for tid in slots) or len([tid for tid in slots if tid]) != len({tid for tid in slots if tid}):
            raise ValueError('Unverified title selection')
    except ValueError as error:
        emit('wardrobe_title_rejected', actor=mall.actor, reason=str(error))
        return []
    dst = slots.index(TITLE) if TITLE in slots else None
    store = mall.store
    profile=None
    with transaction_lock(store):
        state = store.state
        if not owned(state,now=now):
            return []
        try:
            store.assert_current_save()
            if list(slots) != selected(state,now=now):
                from copy import deepcopy
                from achievement_state import ensure
                draft=deepcopy(state)
                draft.wardrobe_title_slot=dst if owns_title(state.fashion_owned) else None
                ensure(draft)['selected_titles']=list(slots)
                from native_title_attributes import references
                if references(draft,now)!=references(state,now):
                    if profile_hooks is None:raise ValueError('佩戴称号属性缺少真实角色回调')
                    profile=profile_hooks[0](draft)
                store._commit(draft)
        except (ValueError, OSError) as error:
            emit('wardrobe_title_rejected', actor=mall.actor, reason=str(error))
            return []
        # A non-acquisition selection updates the client title without a second grant notice.
        return [response(SELECTED, bytes(1) + struct.pack('>8H', *selected(store.state,now=now))),
                *(profile_hooks[1](profile)if profile is not None else[])]
