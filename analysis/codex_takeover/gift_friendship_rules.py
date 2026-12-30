"""好友道具与敬师牌共用双角色事务，各自按原条件和次数发奖。"""
from copy import deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re
import mentor_gift

from native_items import build_result,build_used
from native_purchase_store import (FamilySavePending,MAX_RECEIPTS,Offer,PurchaseError,
    commit_family_saves,purchase_save_guard,transaction_lock)

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_friendship_items_20261208.json'
SOURCE_SHA256='26d81ebd61025cea3610eb0b4015b4623a8cdf26412e2e13a68354a64b052a1f'
SOURCE_IDS=(10601001,10601009,10601010,10601011,40103309,40103312)


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Frozen friendship items changed')
    return json.loads(raw)


def apply_rules(doc):
    from gift_catalog import compile_row
    from native_identity_cook_boxes import resources as shared_limits
    data=resources();rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    bindings={int(k):v['binding']for k,v in data['policies'].items()}
    limit=data['limits']['105']
    if limit!=shared_limits()['limits']['105']:raise ValueError('Original friendship limit105 changed')
    for tid in SOURCE_IDS:
        key=str(tid);row=data['sources'][key];policy=data['policies'][key]
        match=re.fullmatch(r'AddFriendlyValueByGift\((\d+)\);?',row['other_effect'])
        if(rows[key]!=row or match is None or row['condition']!='return CheckTargetIsFriend()'
            or row['preprocess']!=2 or row['skill']or row['batch_max']!=1 or policy['count_limit_id']!=105):
            raise ValueError('Original friendship source changed:'+key)
        rule=compile_row(dict(row,condition='',preprocess=0,other_effect=f'AddGoods({tid},1)'),data['items'],bindings)
        rule.update(grants=[],script=row['other_effect'],condition=row['condition'],preprocess=2,batch_max=1,
            friendship_amount=int(match[1]),item_use_limit=limit)
        doc['items'][key]=rule;doc['unsupported'].pop(key,None)
    mentor_gift.register(doc,rows[str(mentor_gift.TOKEN)])


def use(gifts,row,source,request,token):
    from native_raid_team import RaidTeam,TeamRejected
    from native_system_chat import build_system_chat
    mall=gifts.mall;store=mall.store;context=gifts.region_context
    try:
        if context is None or type(context.team)is not RaidTeam or not context.scene_ready:
            if source.template_id==mentor_gift.TOKEN:raise PurchaseError(mentor_gift.TARGET_NOTICE)
            raise PurchaseError('请在场景就绪后选中在线好友使用。')
        with context.social.lock,transaction_lock(store):
            team=context.team;team._publish()
            with team.registry.lock,purchase_save_guard:
                return _commit(gifts,row,source,request,token,team)
    except (PurchaseError,TeamRejected)as error:message=str(error)
    except OSError as error:
        gifts.emit('friendship_item_save_failed',actor=store.actor,reason=str(error))
        message='敬师牌暂时无法保存，道具已保留。' if source.template_id==mentor_gift.TOKEN else '好友道具暂时无法保存，道具已保留。'
    gifts.emit('gift_use_rejected',actor=store.actor,template_id=source.template_id,reason=message)
    return [build_system_chat(message,server_time=int(store.wall_clock())),
        build_result(request['action'],-120008,source.template_id,request['callback'])]


def _commit(gifts,row,source,request,token,team):
    import identity_vitality_items as counts
    from native_identity_cook_boxes import shared_counter_packet
    from native_item_lifetime import activate
    from native_personal_friends import list_update
    from native_raid_team import MAX_OUTBOX
    from role_appearance_store import store_path
    mall=gifts.mall;store=mall.store;registry=team.registry
    store.assert_current_save()
    previous=store.state.receipts.get(token)
    if previous is not None:return gifts._receipt_reply(request,previous)
    target=int.from_bytes(request['target'],'big')
    mentor=source.template_id==mentor_gift.TOKEN
    if(request['action']!=3 or request['container']!=2 or request['target_type']!=1
        or request['batch']not in(0,1)or request['reward']or request['slots']or request['amounts']
        or not target or target==store.actor):
        raise PurchaseError(mentor_gift.TARGET_NOTICE if mentor else '请选中好友后单个使用同心道具。')
    own=registry.social_peer(store.actor);peer=registry.social_peer(target)
    if own is None or own.lease is not team.lease or own.social_store is not store or peer is None or peer.departing:
        raise PurchaseError(mentor_gift.TARGET_NOTICE if mentor else '请选中在线好友使用。')
    recipient=peer.social_store;root=store.path.resolve().parent
    if(store.path.resolve()!=store_path(root,store.actor)
        or recipient.path.resolve()!=store_path(root,target)):
        raise PurchaseError('双方须使用同一组角色存档。')
    recipient.assert_current_save()
    source_key=f'{target:016x}';target_key=f'{store.actor:016x}'
    if not mentor and (source_key not in store.state.social['personal_friends']
        or target_key not in recipient.state.social['personal_friends']):raise PurchaseError('请选中好友使用！')
    if source not in store.state.items:raise PurchaseError('道具所在格子已发生变化，请重新选择。')
    level=gifts.role['level']
    if level<row['min_level']or(row['max_level']and level>row['max_level']):raise PurchaseError('角色等级不足。')
    now=store.wall_clock();mono=gifts.clock()
    try:activate(source,now)
    except ValueError as error:
        if mentor and str(error)=='item_expired':raise PurchaseError('敬师牌已过期。')from error
        if mentor and str(error)=='legacy_calendar_birth_time_missing':raise PurchaseError('这枚敬师牌没有有效期记录，无法使用。')from error
        raise PurchaseError(str(error))from error
    if mono<store.state.gift_ready_at.get(source.template_id,0):
        raise PurchaseError('敬师牌尚在冷却中。' if mentor else '同心道具尚在冷却中。')
    if len(store.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('道具使用回执已满。')
    if not mentor and len(peer.outbox)>=MAX_OUTBOX:raise PurchaseError('好友暂时无法接收消息，请稍后重试。')
    draft,destination=deepcopy(store.state),deepcopy(recipient.state)
    draft.items.remove(source)
    if source.count>1:draft.items.append(replace(source,count=source.count-1))
    if mentor:
        mentor_gift.grant(gifts.region_context,store,draft,recipient,destination,now)
    else:
        for state,key in((draft,source_key),(destination,target_key)):
            score=state.social['personal_friends'][key]+row['friendship_amount']
            if score>2**31-1:raise PurchaseError('好友度已达存储上限，道具未消耗。')
            state.social['personal_friends'][key]=score
    if 'item_use_limit'in row:
        count=counts.validate_state(draft.identity['activities'].get('vitality_items',{}));now_ms=int(now*1000)
        if now_ms<count['last_ms']:raise PurchaseError('gift_item_use_limit_clock_reversed')
        limit=row['item_use_limit'];lid=str(limit['id']);periods=counts.period_keys(int(now),limit)
        entry=count['counts'].get(lid,dict(day_key='',week_key='',day_count=0,week_count=0))
        for label in('day','week'):
            if entry[label+'_key']!=periods[label]:entry[label+'_key']=periods[label];entry[label+'_count']=0
            if limit[label+'_limit']>=0 and entry[label+'_count']+1>limit[label+'_limit']:
                raise PurchaseError('gift_item_use_'+label+'_limit')
            entry[label+'_count']+=1
        count['counts'][lid]=entry;count['last_ms']=now_ms
        draft.identity['activities']['vitality_items']=counts.validate_state(count)
    social_plan=None;visuals=[]
    if 'social_item_skill'in row:
        if gifts.region_context.social_item_effects is None:raise PurchaseError('道具技能效果服务未就绪，道具未消耗。')
        social=gifts.region_context.social_item_effects
        visuals=[social.apply(draft,row,token,recipient=destination,own=own,peer=peer)]
        social_plan=social.prepare(draft)
    bound=int(bool(source.flags&1)or row['binding']in(1,2))
    marker=Offer(f'use.{source.template_id}.{bound}.0',source.template_id,1,'points',0,bound)
    draft.receipts[token]={'lines':[dict(asdict(marker),quantity=1)]}
    draft.gift_ready_at[source.template_id]=mono+row['cooldown_ms']/1000
    packets=mall.snapshot_packets(draft)
    if not mentor:
        if len(peer.outbox)+1+len(visuals)>MAX_OUTBOX:raise PurchaseError('好友暂时无法接收消息，请稍后重试。')
        packets.append(list_update([(target,peer.member['name'],draft.social['personal_friends'][source_key],True)],changed=True))
        target_update=list_update([(store.actor,own.member['name'],destination.social['personal_friends'][target_key],True)],changed=True)
    packets.extend([
        *([shared_counter_packet(draft.identity,int(now))]if 'item_use_limit'in row else[]),
        *visuals,
        build_used(source.template_id,1,bound),build_result(3,0,source.template_id,request['callback'])])
    try:commit_family_saves(root,[(store,draft),(recipient,destination)])
    except FamilySavePending:
        gifts.emit('friendship_item_save_recovery_pending',actor=store.actor,target=target)
    if mentor:
        # 师父所在会话的 Mall.poll_replies 会同步刚入账的礼盒。
        mall._restore()
        gifts.emit('mentor_gift_used',actor=store.actor,target=target,template_id=source.template_id)
        return packets
    if social_plan is not None:packets[-2:-2]=social.install(social_plan)
    registry._deliver([(peer.lease,[target_update,*visuals])])
    published=registry.personal_friends.published
    published.setdefault(own.lease,{})[source_key]=(draft.social['personal_friends'][source_key],True)
    published.setdefault(peer.lease,{})[target_key]=(destination.social['personal_friends'][target_key],True)
    mall._restore()
    gifts.emit('friendship_item_used',actor=store.actor,target=target,template_id=source.template_id,amount=row['friendship_amount'])
    return packets
