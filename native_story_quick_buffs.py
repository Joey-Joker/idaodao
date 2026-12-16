"""剧情快捷效果按原组保存，随时限或所属任务结束。"""
from dataclasses import dataclass
from functools import lru_cache
from copy import copy, deepcopy

GROUP = 11023
RESTING_EMOTE = 8026
EMOTE_CATEGORY = 28
STORY_STEALTH = 1031
LITERATI_CREATION = 1155
LINGXI_TIP = 3017
MEDITATION = 2104001
QUEST_BUFFS = {
    3001: '137cffe210b6a0103d8d893a54560c9e9df90456f06d76c0386189c40767fd3d',
    3003: '02f5b663e0118d14a1240a82864458a5655325e083a2d1998f1e1ff08cab8956',
    LINGXI_TIP: '562d7d9295b17452e5bb0777a2b2ff2f79dc0cd92bd7a2f326bc98af0c2349c5',
}
EARLY_REMOVAL = frozenset((RESTING_EMOTE, STORY_STEALTH, LITERATI_CREATION, LINGXI_TIP))
BUFFS = frozenset((11080,12001,12002,12005,12006,12010,12014,18007,18009,18010,16100))
MARKERS = {11029: (11017,1,0,0,'8a75065bf29c92dddf8f7ab6b3c5967657ff32412824ecee79d93c643e7a609c'),
           2099: (2099,1,2099,0,'6409ebf9617997b78abd9741c96afe3a0edcd801f1e2b584f9b0735fc1e24dff'),
           240014: (240013,0,0,0,'f69555dbef12175d152a3c1b3ad1ae7b3bbb9356455014de03880b2229d74dca'),
           LITERATI_CREATION: (LITERATI_CREATION,1,0,1,'d2a0b064e946d72d0c92e734bad846db7c15f842b112ce4209a39137f8e9b6a8')}


def supported(arguments):
    if len(arguments) != 2 or any(type(arg) is not int for arg in arguments):
        return False
    buff, seconds = arguments
    if buff in QUEST_BUFFS:
        return seconds == 0
    return (buff in BUFFS | MARKERS.keys() | {RESTING_EMOTE, STORY_STEALTH}
            and 0 < seconds <= 0xffffffff // 1000)


@lru_cache(maxsize=None)
def definition(buff):
    from native_shared_buff_resources import definition as original
    row = original(buff)
    functions = row['functions']
    if buff in QUEST_BUFFS:
        if row['raw_sha256'] != QUEST_BUFFS[buff] or row['group'] != buff:
            raise ValueError('剧情灵犀原效果发生变化')
        return row
    if buff == RESTING_EMOTE:
        if row['raw_sha256'] != '11a43837e01040078ca2d5c91bba9056ea78e75c44de515958ba5f094034bfdf':
            raise ValueError('剧情快捷休闲躺原效果发生变化')
        return row
    if buff == STORY_STEALTH:
        if row['raw_sha256'] != 'd38a27ef7d22942b4b344aa423fd9bcbc673b0e78fa97773e3ae883878295fff':
            raise ValueError('剧情快捷潜行原效果发生变化')
        return row
    if buff in MARKERS:
        group, level, behavior, removable, digest = MARKERS[buff]
        if (row['raw_sha256'] != digest or (row['group'],row['level'],row['behavior']) != (group,level,behavior)
                or row['maxStack'] != 0 or row['categories'] != [0,0,0,0] or row['extra_categories']
                or row['flags']['removable'] != removable
                or len(functions) != 9 or any(not fn['null'] or fn['frames'] for fn in functions.values())):
            raise ValueError('剧情快捷原标记定义发生变化')
        return row
    def operations(name):
        return [(op['operation_name'], [a['value'] for a in op['arguments']])
                for frame in functions[name]['frames']
                if all(c['operation_name'] == 'None' for c in frame['conditions'])
                for op in frame['operations']]
    if (buff not in BUFFS or row['group'] != GROUP or row['maxStack'] != 1
            or row['level'] != 1 or row['extra_categories'] != [35]
            or row['flags']['removable'] != 0
            or operations('PersistFunc') != [('ModifyStatus',['StatusBind','1'])]
            or operations('SkillOutFunc') != [('BlockEvent',['All'])]):
        raise ValueError('剧情快捷原束缚定义与批准范围不符')
    return row


def record(qid, phase, index, arguments, at):
    if not supported(arguments):
        raise ValueError('剧情快捷效果或持续时间不符合本地规则')
    buff, seconds = arguments
    definition(buff)
    return dict(quest=qid, phase=phase, index=index, buff=buff, at=at, until=at+seconds if seconds else None)


def is_active(row, now):
    return (row is not None and 'removed_at' not in row and row['at'] <= now
            and (row['until'] is None or now < row['until']))


def story_stealth_active(store):
    row = store.state.story_quick.get('effects', {}).get('buffs', {}).get(str(STORY_STEALTH))
    return row is not None and is_active(row, store.wall_clock())


@dataclass(frozen=True)
class Projection:
    entry: object
    at: float
    before_serial: int
    serial: int
    published: object
    packets: tuple


class StoryBuffs:
    def __init__(self, story):
        self.story = story
        self.published = None

    def active(self, state=None, now=None):
        return self.active_records(state,now).get(str(GROUP))

    def active_records(self, state=None, now=None):
        store = self.story.quick.mall.store
        state = store.state if state is None else state
        now = store.wall_clock() if now is None else now
        return {group:row for group,row in state.story_quick.get('effects',{}).get('buffs',{}).items()
                if is_active(row, now)}

    def check_foreign(self, group=GROUP, state=None, now=None):
        from native_shared_buff_resources import members
        c = self.story.quick.c
        entry = c.active[0].entry_skills
        if entry is None:
            raise ValueError('剧情快捷Buff需要已加载的原Entry实例')
        if entry.state is not None:
            group_members = set(members(group))
            if any(row['id'] in group_members and row['until'] > entry.clock()
                   for row in entry.state['buffs'].get(str(entry.actor),{}).values()):
                raise ValueError('已有其它来源的同组Buff，整笔剧情操作未保存')
        bridge = self.story.bridge_effect
        if (bridge is not None and bridge[0] == c.npcs.scene
                and bridge[2] in set(members(group)) and self.story.quick.clock() < bridge[4]):
            raise ValueError('已有普通剧情的同组Buff，整笔剧情操作未保存')
        if group != GROUP and str(group) in self.active_records(state,now):
            raise ValueError('已有同组剧情标记，整笔剧情操作未保存')

    def prepare(self, state, now):
        from native_buff_protocol import build_buff_add, build_buff_remove
        c = self.story.quick.c
        if not c.scene_ready:
            raise ValueError('请等待场景加载后保存剧情Buff')
        entry = c.active[0].entry_skills
        if entry is None:
            raise ValueError('剧情快捷Buff需要已加载的原Entry实例')
        rows = self.active_records(state,now)
        old = self.published or {}
        serial = entry.serial
        packets = []
        published = {}
        for group,previous in sorted(old.items()):
            if previous['entry'] is entry and previous['record'] == rows.get(group):
                published[group] = previous
            else:
                packets.append(build_buff_remove(previous['entry'].actor,previous['record']['buff'],previous['serial']))
        for group,row in sorted(rows.items()):
            if group in published:
                continue
            definition(row['buff'])
            serial = (serial + 1) & 0xffffffff or 1
            quest_bound = row['until'] is None
            packets.append(build_buff_add(entry.actor,row['buff'],entry.actor,serial,
                0 if quest_bound else max(1,int((row['until']-now)*1000)),run_forever=quest_bound,
                statuses=((12,1),) if int(group)==GROUP else ()))
            published[group] = dict(entry=entry,record=deepcopy(row),serial=serial)
        return Projection(entry,now,entry.serial,serial,published or None,tuple(packets))

    def install(self, plan):
        # 阅历升级会刷新Entry；仍由当前实例分配序号，沿原截止重建展示。
        entry = self.story.quick.c.active[0].entry_skills
        store = self.story.quick.mall.store
        now = store.wall_clock()
        if entry is not plan.entry or entry.serial != plan.before_serial or now != plan.at:
            plan = self.prepare(store.state,now)
        entry.serial = plan.serial
        binding = (plan.published or {}).get(str(GROUP))
        if binding is not None and binding != (self.published or {}).get(str(GROUP)):
            entry.cancel('story_quick_bind')
        self.published = plan.published
        return list(plan.packets)

    def sync(self):
        c = self.story.quick.c
        if not c.scene_ready:
            return []
        store = self.story.quick.mall.store
        if self.published is None and not self.active_records():
            return []
        return self.install(self.prepare(store.state,store.wall_clock()))

    def leave_scene(self):
        from native_buff_protocol import build_buff_remove
        old = self.published or {}
        self.published = None
        return [build_buff_remove(previous['entry'].actor,previous['record']['buff'],previous['serial'])
                for group,previous in sorted(old.items())]


def prepare_skill_out(c, draft, spell):
    buffs = draft.story_quick.get('effects', {}).get('buffs', {})
    resting = buffs.get(str(RESTING_EMOTE))
    stealth = buffs.get(str(STORY_STEALTH))
    tip = buffs.get(str(LINGXI_TIP)) if spell == MEDITATION else None
    if resting is None and stealth is None and tip is None:
        return None
    service = c.calendar.story.quick_buffs
    now = service.story.quick.mall.store.wall_clock()
    breaking = [row for row in (stealth, tip) if is_active(row, now)]
    if is_active(resting, now):
        skills = c.active[0]
        entry = skills.entry_skills
        if entry is not None and spell in entry.rows:
            row = entry.row(spell)
        else:
            row = next((entry for entry in skills.resources['rows'] if entry['id'] == spell), None)
        from native_shenbing_advanced import entry_categories
        if row is not None and EMOTE_CATEGORY not in entry_categories(row):
            breaking.append(resting)
    if not breaking:
        return None
    for record in breaking:
        record['removed_at'] = int(now)
    return service, service.prepare(draft, now)


def publish_skill_out(prepared):
    if prepared is None:
        return []
    service, plan = prepared
    return service.install(plan)


def dismiss_creation(c, service, inner):
    from native_buff_protocol import decode_buff_remove_request
    from native_purchase_store import PurchaseError, transaction_lock

    try:
        buff, serial, _ = decode_buff_remove_request(inner)
    except ValueError:
        return None
    if buff != LITERATI_CREATION:
        return None
    key = str(buff)
    store = service.story.quick.mall.store
    try:
        with transaction_lock(store):
            published = (service.published or {}).get(key)
            if published is None:
                return None
            if (not c.scene_ready or int.from_bytes(inner[16:24], 'big') != store.actor
                    or published['entry'] is not c.active[0].entry_skills or serial != published['serial']):
                return []
            now = store.wall_clock()
            if service.active_records(store.state, now).get(key) != published['record']:
                return []
            store.assert_current_save()
            draft = deepcopy(store.state)
            draft.story_quick['effects']['buffs'][key]['removed_at'] = int(now)
            plan = service.prepare(draft, now)
            store._commit(draft)
    except (OSError, PurchaseError):
        return []
    return service.install(plan)


def handle_request(c, mid, inner):
    from native_buff_protocol import BUFF_REMOVE_REQUEST
    if mid not in (0x172,4,0xc,BUFF_REMOVE_REQUEST) or not c.active or c.calendar is None or c.calendar.story is None:
        return None
    service = c.calendar.story.quick_buffs
    if mid == BUFF_REMOVE_REQUEST:
        return dismiss_creation(c, service, inner)
    if service.active() is None:
        return None
    if int.from_bytes(inner[16:24],'big') != c.active[2].actor:
        return []
    if mid == 0x172:
        from skill_protocol import decode_cast_request
        from skill_support import build_cast_failure
        request = decode_cast_request(inner)
        return [build_cast_failure(request['spell_id'],request['request_flow'])]
    # 使用原解析器校验请求，只读副本不推进真实位置或地形采样。
    clone = copy(c.movement)
    clone.observe(mid,inner)
    return []
