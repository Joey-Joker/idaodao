"""Unified 65-dungeon right-side objective tracker (0x138B/0x1391/0x139F) & voiced story cues (0x138D).

Drives:
1. Native right-side Quest/Event Panel (`RegEventPanel`) with clickable `[PathMon,...]` / `[PathArea,...]`
   auto-pathing across 58/65 dungeons on entry, boss spawn, stage jump, boss defeat, and completion.
2. Strictly pure voiced Lua story dialogues (`AddNpcTalkTime` / `AddSelfTalkTime` via `0x138D`) across
   64/65 dungeons (214+ bosses with dubbed intro, battle taunt, and post-defeat resolution dialogues!).
3. Clean leave cleanup (`0x1392`) when exiting the dungeon.

Only activates for the 65 regular dungeon maps when TD_PVE_BOSS_AI=1; strictly skips Heart Sword,
Tianbofu, Shensi, Yulingong, Hunyuan, and story_places scenes so there is zero protocol conflict.
"""
from functools import lru_cache
from pathlib import Path
import json
import math

from intro_protocol import build_generic_event
from static.dungeons.designer_event_protocol import actor_membership, full_data, notify_section
import native_pve_boss_engine as pve_engine

HERE = Path(__file__).resolve().parent
STORY_CATALOG_PATH = HERE / 'static/combat/dungeon_story_catalog.json'

STORY_INTRO_TRIGGER_RANGE_CM = 4000.0


@lru_cache(maxsize=1)
def story_catalog():
    if not STORY_CATALOG_PATH.exists():
        return None
    return json.loads(STORY_CATALOG_PATH.read_bytes())


def is_regular_dungeon(runtime):
    if not pve_engine.enabled():
        return False
    if not getattr(runtime, 'instance', None) or getattr(runtime, 'mall', None) is None:
        return False
    ctx = getattr(runtime, 'context', None)
    if not ctx:
        return False
    if any(k in ctx for k in ('heart_sword', 'tianbofu_expedition', 'shensi', 'yulingong', 'hunyuan')):
        return False
    mid = ctx.get('map_id', 0)
    if mid in pve_engine.TIANBOFU_MAPS:
        return False
    cat = story_catalog()
    if not cat:
        return False
    return str(mid) in cat['maps']


def map_story(runtime):
    if not is_regular_dungeon(runtime):
        return None
    return story_catalog()['maps'].get(str(runtime.context['map_id']))


def reset_state(runtime):
    runtime._story_joined_event = None
    runtime._story_section = None
    runtime._story_played = set()
    runtime._story_dead_seen = None
    runtime._story_sync_sig = None


def _played_set(runtime):
    s = getattr(runtime, '_story_played', None)
    if s is None:
        s = set()
        runtime._story_played = s
    return s


def _event_counts(runtime, mstory, *, extra_dead=()):
    from native_dungeon_runtime import actor_id
    counts = [0] * 32
    dead = set(runtime.context.get('dead') or ())
    if extra_dead:
        dead.update(extra_dead)
    inst = runtime.instance
    for binfo in mstory.get('bosses', {}).values():
        slot = binfo.get('progress_slot')
        if slot and 1 <= slot <= 32:
            if actor_id(inst, binfo['boss_id']) in dead:
                counts[slot - 1] = int(binfo.get('progress_goal') or 1)
    return counts


def _sync_panel(runtime, mstory, section_id, *, force_join=False, extra_dead=()):
    eid = mstory.get('event_id')
    if not eid:
        return []
    created = int(runtime.context.get('created') or 0)
    actor = runtime.mall.actor
    counts = _event_counts(runtime, mstory, extra_dead=extra_dead)
    packets = [full_data(eid, created, event_ints=counts)]
    if force_join or getattr(runtime, '_story_joined_event', None) != eid:
        packets.append(actor_membership(actor, eid))
        runtime._story_joined_event = eid
    if section_id and (force_join or getattr(runtime, '_story_section', None) != int(section_id)):
        packets.append(notify_section(int(section_id), created))
        runtime._story_section = int(section_id)
    return packets


def _first_alive_row(runtime, *, extra_dead=()):
    from native_dungeon_runtime import actor_id
    dead = set(runtime.context.get('dead') or ())
    if extra_dead:
        dead.update(extra_dead)
    inst = runtime.instance
    for row in (runtime.rows or ()):
        if actor_id(inst, row['boss_id']) not in dead:
            return row
    return None


def _active_boss_id(runtime):
    if runtime.boss is not None and runtime.boss['hp'][0] > 0:
        return runtime.boss['row']['boss_id']
    row = _first_alive_row(runtime)
    if row is not None:
        return row['boss_id']
    if runtime.rows and 0 <= runtime.index < len(runtime.rows):
        return runtime.rows[runtime.index]['boss_id']
    return None


def on_scene_loaded(runtime):
    """Initialize native right-side objective tracker + chapter story notice on dungeon entry."""
    mstory = map_story(runtime)
    if not mstory:
        return []
    ctx = runtime.context
    runtime._story_dead_seen = set(ctx.get('dead') or ())
    runtime._story_sync_sig = None
    if ctx.get('phase') == 'complete':
        sec = mstory.get('complete_section_id')
    else:
        bid = _active_boss_id(runtime)
        binfo = mstory['bosses'].get(str(bid)) if bid is not None else None
        sec = binfo.get('section_id') if binfo else mstory.get('complete_section_id')
    packets = _sync_panel(runtime, mstory, sec, force_join=True)
    chapter = mstory.get('chapter_title') or mstory.get('name', '')
    entry_story = mstory.get('entry_story') or ''
    if entry_story:
        packets.extend(runtime._notice(f'【话本剧情 · {chapter}】{entry_story}'))
    runtime.emit('dungeon_story_panel_sync', map_id=ctx['map_id'], event_id=mstory.get('event_id'), section=sec)
    return packets


def on_boss_spawned(runtime, boss):
    """Switch right-side objective tracker to the newly spawned Boss (clickable auto-path)."""
    mstory = map_story(runtime)
    if not mstory or boss is None:
        return []
    bid = boss['row']['boss_id']
    binfo = mstory['bosses'].get(str(bid))
    if not binfo:
        return []
    sec = binfo.get('section_id')
    packets = _sync_panel(runtime, mstory, sec, force_join=False)
    target = binfo.get('panel_target') or f'击败{boss["row"]["name"]}'
    title = binfo.get('panel_title') or ''
    if title and title != target:
        packets.extend(runtime._notice(f'【当前目标 · {title}】{target}（可点击右侧任务栏自动寻路）'))
    return packets


def tick_story(runtime, boss, player_pos, now):
    """Fire the boss's original voiced pre-fight story dialogue once when player approaches or engages."""
    mstory = map_story(runtime)
    if not mstory or boss is None or boss['hp'][0] <= 0 or player_pos is None:
        return []
    eid = mstory.get('event_id')
    if not eid:
        return []
    bid = boss['row']['boss_id']
    key = (runtime.instance, bid, 'intro')
    played = _played_set(runtime)
    if key in played:
        return []
    if player_pos[3] != boss['physical'][3]:
        return []
    dist = math.dist(player_pos[:3], boss['physical'][:3])
    if not boss.get('aggro') and dist > STORY_INTRO_TRIGGER_RANGE_CM:
        return []
    played.add(key)
    binfo = mstory['bosses'].get(str(bid)) or {}
    packets = []
    # Ensure event instance is joined before dispatching 0x138D generic event
    if getattr(runtime, '_story_joined_event', None) != eid:
        packets.extend(_sync_panel(runtime, mstory, binfo.get('section_id'), force_join=True))
    func_id = binfo.get('intro_func')
    if func_id:
        packets.append(build_generic_event(0, eid, int(func_id)))
        runtime.emit('dungeon_story_dialogue', dialogue_kind='intro', map_id=runtime.context['map_id'],
                     boss_id=bid, event_id=eid, func_id=func_id)
    return packets


def on_boss_phase(runtime, boss, new_phase):
    """Play original voiced mid-fight/taunt dialogue when Boss enters Phase 2."""
    if new_phase < 2:
        return []
    mstory = map_story(runtime)
    if not mstory or boss is None:
        return []
    eid = mstory.get('event_id')
    if not eid:
        return []
    bid = boss['row']['boss_id']
    key = (runtime.instance, bid, 'mid')
    played = _played_set(runtime)
    if key in played:
        return []
    played.add(key)
    binfo = mstory['bosses'].get(str(bid)) or {}
    func_id = binfo.get('mid_func')
    if not func_id:
        return []
    packets = []
    if getattr(runtime, '_story_joined_event', None) != eid:
        packets.extend(_sync_panel(runtime, mstory, binfo.get('section_id'), force_join=True))
    packets.append(build_generic_event(0, eid, int(func_id)))
    runtime.emit('dungeon_story_dialogue', dialogue_kind='mid', map_id=runtime.context['map_id'],
                 boss_id=bid, event_id=eid, func_id=func_id)
    return packets


def on_boss_defeated(runtime, boss, *, final=False, notify_next=False):
    """Play post-defeat voiced story dialogue & advance right-side tracker to next Boss or completion.

    Idempotent per (instance, boss_id): safe to invoke both immediately on the kill frame
    and from the universal poll_replies() catch-all without duplicate packets or notices.
    """
    mstory = map_story(runtime)
    if not mstory or boss is None:
        return []
    bid = boss['row']['boss_id']
    played = _played_set(runtime)
    defeat_key = (runtime.instance, bid, 'defeated')
    if defeat_key in played:
        return []
    played.add(defeat_key)

    dead_seen = getattr(runtime, '_story_dead_seen', None)
    if dead_seen is not None and boss.get('actor') is not None:
        dead_seen.add(boss['actor'])

    eid = mstory.get('event_id')
    binfo = mstory['bosses'].get(str(bid)) or {}
    extra_dead = (boss['actor'],) if boss.get('actor') is not None else ()
    packets = []

    # 1. Play post-defeat voiced dialogue once
    if eid:
        outro_key = (runtime.instance, bid, 'outro')
        if outro_key not in played:
            played.add(outro_key)
            if getattr(runtime, '_story_joined_event', None) != eid:
                packets.extend(_sync_panel(runtime, mstory, binfo.get('section_id'), force_join=True, extra_dead=extra_dead))
            outro_func = binfo.get('outro_func')
            if outro_func:
                packets.append(build_generic_event(0, eid, int(outro_func)))
                runtime.emit('dungeon_story_dialogue', dialogue_kind='outro', map_id=runtime.context['map_id'],
                             boss_id=bid, event_id=eid, func_id=outro_func)

    # 2. Advance right-side tracker to completion or next alive Boss (so player can immediately auto-path!)
    is_complete = bool(final or runtime.context.get('phase') == 'complete')
    upcoming = None if is_complete else _first_alive_row(runtime, extra_dead=extra_dead)
    if is_complete or upcoming is None:
        sec = mstory.get('complete_section_id')
        packets.extend(_sync_panel(runtime, mstory, sec, force_join=False, extra_dead=extra_dead))
        complete_key = (runtime.instance, 'complete_notice')
        if complete_key not in played:
            played.add(complete_key)
            ctitle = mstory.get('complete_title') or '话本完成'
            cdesc = mstory.get('complete_desc') or '本场话本已通关。'
            packets.extend(runtime._notice(f'【{ctitle}】{cdesc}'))
            if notify_next:
                packets.extend(runtime._notice('本次话本已通关，奖励已保存。可用屏幕顶部“退出”返回入口。'))
        if eid and sec:
            runtime.emit('dungeon_story_panel_sync', map_id=runtime.context['map_id'], event_id=eid, section=int(sec))
    else:
        next_bid = upcoming['boss_id']
        next_info = mstory['bosses'].get(str(next_bid)) or {}
        next_sec = next_info.get('section_id')
        packets.extend(_sync_panel(runtime, mstory, next_sec, force_join=False, extra_dead=extra_dead))
        if notify_next:
            point = upcoming.get('position')
            if point:
                packets.extend(runtime._notice(
                    f'已击败{boss["row"]["name"]}。下一位：{upcoming["name"]}，约（{round(point["x"]/100)}，{round(point["y"]/100)}）（可点击右侧任务栏自动寻路）。'))
            else:
                packets.extend(runtime._notice(
                    f'已击败{boss["row"]["name"]}。下一位：{upcoming["name"]}（可点击右侧任务栏自动寻路）。'))
        if eid and next_sec:
            runtime.emit('dungeon_story_panel_sync', map_id=runtime.context['map_id'], event_id=eid, section=int(next_sec))
    return packets


def sync_progress(runtime):
    """Universal per-tick safety net catching boss kills from ANY combat/skill/mechanic path.

    Covers modern career skills, Peacock/Shenbing ground pulses, DoTs, GM kills, and custom
    multi-unit mechanics so right-side objective tracker and outro dialogues always stay in sync.
    """
    mstory = map_story(runtime)
    if not mstory:
        return []
    dead_seen = getattr(runtime, '_story_dead_seen', None)
    if dead_seen is None and getattr(runtime, '_story_joined_event', None) is None:
        return []

    ctx = runtime.context
    dead_tuple = tuple(ctx.get('dead') or ())
    boss = getattr(runtime, 'boss', None)
    boss_dead = bool(boss is not None and boss['hp'][0] <= 0)
    state_sig = (runtime.instance, ctx.get('phase'), dead_tuple, boss_dead)
    if not boss_dead and getattr(runtime, '_story_sync_sig', None) == state_sig:
        return []

    packets = []
    if dead_seen is None:
        dead_seen = set()
        runtime._story_dead_seen = dead_seen

    if boss_dead:
        packets.extend(on_boss_defeated(
            runtime, boss, final=(ctx.get('phase') == 'complete'), notify_next=True))

    dead_set = set(dead_tuple)
    newly_dead = dead_set - dead_seen
    if newly_dead:
        from native_dungeon_runtime import actor_id
        inst = runtime.instance
        is_complete = (ctx.get('phase') == 'complete')
        for row in (runtime.rows or ()):
            aid = actor_id(inst, row['boss_id'])
            if aid in newly_dead:
                packets.extend(on_boss_defeated(
                    runtime, {'actor': aid, 'row': row}, final=is_complete, notify_next=True))
        dead_seen.update(newly_dead)

    eid = mstory.get('event_id')
    if eid:
        if ctx.get('phase') == 'complete':
            target_sec = mstory.get('complete_section_id')
        else:
            upcoming = _first_alive_row(runtime)
            if upcoming is not None:
                target_sec = (mstory['bosses'].get(str(upcoming['boss_id'])) or {}).get('section_id')
            else:
                target_sec = mstory.get('complete_section_id')
        if target_sec and getattr(runtime, '_story_section', None) != int(target_sec):
            packets.extend(_sync_panel(runtime, mstory, int(target_sec), force_join=False))
            runtime.emit('dungeon_story_panel_sync', map_id=ctx['map_id'], event_id=eid, section=int(target_sec))

    if not boss_dead:
        runtime._story_sync_sig = state_sig
    return packets


def on_leave(runtime):
    """Cleanly remove right-side dungeon objective tracker on dungeon exit."""
    eid = getattr(runtime, '_story_joined_event', None)
    runtime._story_joined_event = None
    runtime._story_section = None
    runtime._story_dead_seen = None
    runtime._story_sync_sig = None
    if not eid:
        return []
    return [actor_membership(runtime.mall.actor, eid, leave=True)]
