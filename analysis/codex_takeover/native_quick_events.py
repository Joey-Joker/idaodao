"""见闻道具：按原职业分表一次结算，事件、剧情、奖励与回执同档提交。"""
from collections import Counter
from copy import deepcopy
from functools import cache
import hashlib
import json
from pathlib import Path
import re
import struct

SAVE_VERSION = 284
RESOURCE_PATH = Path(__file__).parent / 'static/gifts/offline_quick_events_20261207.json'
RESOURCE_SHA256 = '0f57ae0cc8b9cd47d5d6bab65e40b6a5de72f83b87c454413f6c8bb97d6ce21a'
CHARACTER_EVENT_SOURCES = (10517314, 10517315)
# PlotTable_jianwen 为这几段陆栖梧见闻分别定义了原完成剧情标记。
WIDE_EVENT_PLOTS = {410268: '3322', 410269: '3323', 410271: '3324', 410272: '3325'}
# QuestTable_jhjw_ycrw 中八项无目标的门派大轻功任务，提交只开启对应见闻。
FLIGHT_QUESTS = {
    0: (13845, '3090'), 7: (13846, '3091'), 4: (13847, '3092'), 3: (13848, '3093'),
    2: (13849, '3094'), 5: (13850, '3095'), 8: (13852, '3130'), 9: (13853, '3265'),
}
FLIGHT_PLOTS = dict(FLIGHT_QUESTS.values())


@cache
def jianwen_names():
    from xml.etree.ElementTree import fromstring
    table = RESOURCE_PATH.parents[1] / 'charm/EventConfigTable.xml'
    xml = fromstring(table.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    return {int(row.attrib['EventID']): row.attrib['EventName'] for row in xml.iter('m_Items')
            if row.get('EEventResourceType') == 'eERT_JIANWEN'}


@cache
def resources():
    raw = RESOURCE_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('见闻快捷原资源SHA不符')
    return json.loads(raw)


def supported_source_ids():
    return (*resources()['supported_source_ids'], *CHARACTER_EVENT_SOURCES)


def apply_rules(doc):
    original = json.loads((Path(__file__).parent/'static/gifts/item_gift_rows.json').read_bytes())['items']
    for source in supported_source_ids():
        key = str(source)
        entry = resources()['sources'][key]
        if original[key] != entry['row'] or key in doc['items']:
            raise ValueError('见闻快捷原道具变化或覆盖已有规则：'+key)
        doc['items'][key] = deepcopy(entry['expected_rule'])
        doc['unsupported'].pop(key, None)


def completed_events(progress, opening=None):
    from native_school_events import committed_path, finished
    done = {event for record in progress.get('groups', {}).values()
            for row in resources()['groups'][str(resources()['sources'][str(record['source'])]['group'])][str(record['career'])]
            for event in row['events']}
    done.update(finished(progress))
    if 'transfers' in progress:
        from career_transfer_story import school_progress
        for career in progress['transfers']:
            done.update(school_progress(int(career))[1])
    if opening:
        from story_places import LINGYUN, QINGLIAN, SNOW_FLIGHT
        # 三段门派见闻同时用于巴蜀前置。场景结束、任务尚未提交时不能算已发奖。
        committed = committed_path(opening)
        done.update(scene.event for scene in (LINGYUN, QINGLIAN, SNOW_FLIGHT) if scene.quest in committed)
    return frozenset(done)


def completed_quests(progress):
    done = set(progress.get('school_flight', ()))
    for imported in progress.get('transfers', {}).values():
        done.update(imported)
    done.update(call['arguments'][0] for record in progress.get('groups', {}).values()
                for call in resources()['sources'][str(record['source'])]['calls']
                if call['function'] == 'SetQuestComplete' and call['career'] in (None, record['career']))
    return frozenset(done)


def prepare_school_flight(state, role):
    from achievement_events import record
    from skill_protocol import response

    if role['level'] < 50 or role['career'] not in FLIGHT_QUESTS:
        return []
    qid, plot = FLIGHT_QUESTS[role['career']]
    progress = state.quick_events
    if qid in completed_quests(progress):
        return []
    prior = combined_plots(state).get(plot, 0)
    progress.setdefault('groups', {})
    progress.setdefault('school_flight', []).append(qid)
    record(state, 6, (qid,))
    return [] if prior else [response(0x4F6C, struct.pack('>ii', int(plot), 1))]


def plot_values(progress):
    result = {}
    for record in sorted(progress.get('groups', {}).values(), key=lambda row:row['order']):
        entry = resources()['sources'][str(record['source'])]
        for row in resources()['groups'][str(entry['group'])][str(record['career'])]:
            result.update(row['plots'])
        for call in entry['calls']:
            if call['function'] == 'SetPlotStatus' and call['career'] in (None, record['career']):
                result[str(call['arguments'][0])] = call['arguments'][1]
    return result


def combined_plots(state):
    from native_school_events import story_plots
    result = dict(state.story_quick.get('effects', {}).get('plots', {}))
    result.update(plot_values(state.quick_events))
    if 'transfers' in state.quick_events:
        from career_transfer_story import school_progress
        for career in state.quick_events['transfers']:
            result.update((str(plot), 2) for plot in school_progress(int(career))[2])
    for plot, status in story_plots(state).items():
        result[plot] = max(status, result.get(plot, 0))
    for qid in state.quick_events.get('school_flight', ()):
        plot = FLIGHT_PLOTS[qid]
        result[plot] = max(1, result.get(plot, 0))
    return result


def projection(state):
    from native_purchase_store import PurchaseError
    from skill_protocol import response
    done = completed_events(state.quick_events, state.story_opening)
    active = set(state.story_quick.get('effects', {}).get('events', ())) - done
    records = sorted([(event, 1) for event in active] + [(event, 2) for event in done])
    plots = combined_plots(state)
    legacy = []
    for event, status in records:
        if 0 < event < 65536:
            legacy.append((event, status))
        elif status != 2 or event not in WIDE_EVENT_PLOTS or plots.get(WIDE_EVENT_PLOTS[event]) != 2:
            raise PurchaseError('见闻事件缺少对应的原客户端剧情完成标记')
    if len(legacy) > 1024:
        raise PurchaseError('见闻事件超出原客户端同步范围')
    packets = []
    if legacy or state.quick_events.get('groups'):
        packets.append(response(0x1196, struct.pack('>H', len(legacy)) + b''.join(struct.pack('>HB', *r) for r in legacy)))
    packets.extend(response(0x4F6C, struct.pack('>ii', int(key), value))
                   for key, value in sorted(plots.items(), key=lambda pair:int(pair[0])))
    return packets


def event_rewards(row):
    data = resources()
    for rid in row['rewards']:
        for eid in data['configs'][str(rid)]:
            yield data['elements'][str(eid)]


def prepare_item(gifts, state, rule, token):
    from native_purchase_store import PurchaseError
    from native_story_quick import all_completed, advance_ordinary
    entry = resources()['sources'][str(rule['quick_events'])]
    if rule['quick_events'] not in supported_source_ids():
        raise PurchaseError('见闻原事件编号尚未闭合')
    notices = entry['notices']
    context = gifts.region_context
    if context is None or not context.scene_ready or state.travel['pending']:
        raise PurchaseError(notices[0])
    if context.travel.deadline is not None or state.story_quick.get('effects', {}).get('transfers'):
        raise PurchaseError(notices[0])
    if state.travel['instance'] is not None:
        raise PurchaseError(notices[1])
    progress = state.quick_events or dict(groups={})
    gid = str(entry['group'])
    if gid in progress['groups']:
        raise PurchaseError('本组见闻已经结算，道具未消耗。')
    completed = completed_events(progress, state.story_opening)
    if entry['prerequisite_any_events'] and not completed.intersection(entry['prerequisite_any_events']):
        raise PurchaseError(notices[2])
    now = int(gifts.mall.store.wall_clock())
    if entry['prerequisite_quest'] is not None and entry['prerequisite_quest'] not in all_completed(state, gifts.role['level'], now):
        raise PurchaseError(notices[-1])
    career = gifts.role['career']
    grants = []
    wallets = Counter()
    for row in resources()['groups'][gid][str(career)]:
        # 原人物见闻按门派把相同事件和奖励安排在不同组。
        if completed.issuperset(row['events']):
            continue
        for reward in event_rewards(row):
            if reward['enRewardType'] == 12:
                tid = reward['iTypeId']
                grants.append(dict(template_id=tid, count=reward['iCount'], bound=bool(reward['bBound']),
                                   binding=resources()['policies'][str(tid)]['binding']))
            else:
                wallets['bound_silver' if reward['enRewardType'] == 1 else 'xiuwei'] += reward['iCount']
    for call in entry['calls']:
        if call['function'] == 'AddGoods' and call['career'] in (None, career):
            tid, count, bound = call['arguments']
            grants.append(dict(template_id=tid, count=count, bound=bound,
                               binding=resources()['policies'][str(tid)]['binding']))
    # 原表重复物品合并为一行，数量和每行绑定分别保留；不合并不同绑定。
    amounts = Counter()
    for grant in grants:
        amounts[grant['template_id'], grant['bound'], grant['binding']] += grant['count']
    grants = [dict(template_id=tid, bound=bound, binding=binding, count=count)
              for (tid, bound, binding), count in amounts.items()]
    progress['groups'][gid] = dict(source=rule['quick_events'], career=career, at=now, token=token, order=len(progress['groups']))
    state.quick_events = progress
    advance_ordinary(state, gifts.role, now)
    projected = projection(state)
    if (rule['quick_events'] in CHARACTER_EVENT_SOURCES and not completed.issuperset(WIDE_EVENT_PLOTS)
            and completed_events(progress).issuperset(WIDE_EVENT_PLOTS)):
        from native_system_chat import build_system_chat
        names = jianwen_names()
        chapters = '、'.join(f'《{names[event]}》' for event in WIDE_EVENT_PLOTS)
        projected.append(build_system_chat(f'已完成见闻{chapters}。', server_time=now))
    return dict(rule, grants=grants, wallet_grants=[dict(currency=k, count=v) for k, v in wallets.items()]), projected


def validate(progress):
    if progress == {}:
        return
    if (type(progress) is not dict or set(progress) - {'groups', 'mail', 'school_flight', 'school_steps', 'transfers'}
            or type(progress.get('groups')) is not dict):
        raise ValueError('见闻快捷进度结构无效')
    if 'transfers' in progress:
        from career_transfer_story import validate_transfers
        validate_transfers(progress['transfers'])
    if 'school_steps' in progress:
        from native_school_events import validate_steps
        validate_steps(progress['school_steps'])
    if 'school_flight' in progress:
        quests = progress['school_flight']
        if (type(quests) is not list or not 1 <= len(quests) <= len(FLIGHT_PLOTS)
                or any(type(qid) is not int or qid not in FLIGHT_PLOTS for qid in quests)
                or len(quests) != len(set(quests))):
            raise ValueError('门派大轻功任务提交记录无效')
    for gid, record in progress['groups'].items():
        if (type(gid) is not str or gid not in resources()['groups'] or type(record) is not dict
                or set(record) != {'source', 'career', 'at', 'token', 'order'}
                or type(record['source']) is not int or record['source'] not in supported_source_ids()
                or str(resources()['sources'][str(record['source'])]['group']) != gid
                or type(record['career']) is not int or not 0 <= record['career'] < 14
                or type(record['at']) is not int or not 0 < record['at'] < 2**31
                or type(record['order']) is not int
                or type(record['token']) is not str or not 1 <= len(record['token']) <= 256):
            raise ValueError('见闻快捷来源、职业或结算凭据无效')
    tokens = [row['token'] for row in progress['groups'].values()]
    if len(tokens) != len(set(tokens)):
        raise ValueError('见闻快捷结算凭据重复')
    if sorted(row['order'] for row in progress['groups'].values()) != list(range(len(progress['groups']))):
        raise ValueError('见闻快捷结算顺序无效')
    mailbox = progress.get('mail', {})
    if type(mailbox) is not dict:
        raise ValueError('见闻奖励邮件结构无效')
    for key, record in mailbox.items():
        if (type(key) is not str or re.fullmatch('[0-9a-f]{32}', key) is None
                or type(record) is not dict or set(record) != {'source','sent','read_at','items','taken','claimed'}
                or type(record['source']) is not int or record['source'] not in supported_source_ids()
                or str(resources()['sources'][str(record['source'])]['group']) not in progress['groups']
                or type(record['sent']) is not int or not 0 < record['sent'] < 2**31
                or type(record['read_at']) is not int or record['read_at'] and not record['sent'] <= record['read_at'] < 2**31
                or type(record['items']) is not list or not 1 <= len(record['items']) <= 14
                or type(record['taken']) is not int or not 0 <= record['taken'] < 1 << len(record['items'])
                or type(record['claimed']) is not bool or record['claimed'] != (record['taken'] == (1 << len(record['items']))-1)):
            raise ValueError('见闻奖励邮件来源或领取状态无效')
        for item in record['items']:
            if (type(item) is not list or len(item) != 3 or any(type(n) is not int for n in item)
                    or str(item[0]) not in resources()['policies'] or not 0 < item[1] <= 65535 or item[2] not in (0,1)):
                raise ValueError('见闻奖励邮件附件无效')


def deliver_reward(store, state, offer, quantity, source, now):
    from native_purchase_store import PurchaseError
    store._offer(offer)
    items, guid = list(state.items), state.next_guid
    try:
        store._deliver(state, offer, quantity)
        return
    except PurchaseError as error:
        if str(error) != 'Bag is full':
            raise
    state.items, state.next_guid = items, guid
    mailbox = state.quick_events.setdefault('mail', {})
    remaining = offer.pack_count * quantity
    parts = []
    while remaining:
        count = min(remaining, store.policies[offer.template_id].stack_limit)
        parts.append([offer.template_id, count, offer.flags])
        remaining -= count
    seed = f'{source}:{offer.product_id}:{offer.template_id}:{len(mailbox)}'
    for offset in range(0, len(parts), 14):
        key = hashlib.sha256(f'{seed}:{offset}'.encode()).hexdigest()[:32]
        if key in mailbox:
            raise PurchaseError('见闻奖励邮件来源冲突')
        mailbox[key] = dict(source=source, sent=now, read_at=0, items=parts[offset:offset+14], taken=0, claimed=False)


def mail_rows(store):
    from native_items import NormalItem, EquipmentItem
    from native_item_lifetime import initial_fields
    for key, record in store.state.quick_events.get('mail', {}).items():
        mid = (0x7B << 48) | (int(key[:12], 16) & ~15)
        attachments = []
        for i, (tid, count, flags) in enumerate(record['items']):
            policy = store.policies[tid]
            expiry, duration = initial_fields(tid, record['sent'])
            item = (NormalItem(tid, mid+i, count, i, flags=flags, expire_time=expiry, expire_duration=duration)
                    if policy.kind == 'normal' else EquipmentItem(tid, mid+i, i, policy.durability, flags=flags,
                                                                expire_time=expiry, expire_duration=duration))
            attachments.append(None if record['taken'] & (1 << i) else item)
        yield dict(record, id=mid, sender='见闻奖励', title='快捷见闻奖励',
                   text='背包与临时背包空间不足，原见闻奖励已随本次结算保存，请领取附件。',
                   expires=2**31-1, quick_event_mail=key, exact_attachments=tuple(attachments),
                   attachments=tuple((tid, count) for tid, count, flags in record['items']))


def update_mail(store, state, row, now, claim, slot):
    from native_purchase_store import Offer
    record = state.quick_events['mail'][row['quick_event_mail']]
    selected = ((1 << len(record['items']))-1 if slot is None else 1 << slot) & ~record['taken'] if claim else 0
    for i, (tid, count, flags) in enumerate(record['items']):
        if selected & (1 << i):
            offer = Offer('quick.event.mail.'+row['quick_event_mail'], tid, count, 'points', 0, flags)
            store._offer(offer)
            store._deliver(state, offer, 1, mail_sent=record['sent'])
    record['taken'] |= selected
    record['claimed'] = record['taken'] == (1 << len(record['items']))-1
    record['read_at'] = record['read_at'] or max(now, record['sent'])
    return record, bool(selected)
