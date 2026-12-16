"""原称号世界公告；保存成功后向真实在线连接发布一次。"""
from contextlib import contextmanager
import re,struct
from native_items import response
from native_system_chat import _plain_rtf

NOTICE_TYPE=33
WORLD_CHANNEL=2


def build_world_notice(text,*,server_time):
    if type(server_time)is not int or not -2**31<=server_time<2**31:
        raise ValueError('signed server timestamp')
    return response(0x1343,struct.pack('>iiIQ',1,NOTICE_TYPE,WORLD_CHANNEL,0)
                    +_plain_rtf(text)+struct.pack('>ii',server_time,0))


@contextmanager
def publication(gifts,row,proposed):
    from title_item_catalog import resources
    from native_purchase_store import PurchaseError
    title_id=row.get('charm_unlock',{}).get('title')
    title=resources()['actor_titles'][str(title_id)]['definition']if title_id is not None else None
    if title is None or title['enNoticeChannel']!=1:
        yield None
        return
    context=gifts.title_notice_context
    if context is None:
        raise PurchaseError('称号世界公告缺少真实角色会话。')
    parameters={'1':gifts.role['name'],'2':title['szName']}
    text=re.sub(r'#\(([12])\)#',lambda match:parameters[match[1]],title['szNoticeStr'])
    packet=build_world_notice(text,server_time=int(gifts.mall.store.wall_clock()))
    from native_solo_team import SoloTeam
    from native_raid_team import RaidTeam,MAX_OUTBOX,TeamRejected
    team=context.team
    if type(team)is SoloTeam:
        yield packet
        return
    if type(team)is not RaidTeam:
        raise PurchaseError('称号世界公告会话尚未就绪。')
    registry=team.registry
    # 先取得在线表锁，再取得调用方的角色存档锁；排队失败不能消耗道具。
    with registry.lock:
        try:source=registry._peer(team.lease,owner=True)
        except TeamRejected as error:raise PurchaseError(str(error))from error
        if not source.ready or source.departing or team.lease.actor!=gifts.mall.actor:
            raise PurchaseError('称号世界公告角色尚未进入场景。')
        targets=[peer for peer in registry.peers.values()if peer is not source
                 and peer.ready and not peer.departing and peer.connection.fileno()>=0]
        if any(len(peer.outbox)>=MAX_OUTBOX for peer in targets):
            raise PurchaseError('称号世界公告接收队列已满。')
        yield packet
        # Store._commit installs this exact draft; a concurrent receipt replay does not.
        if gifts.mall.store.state is proposed:
            for peer in targets:peer.outbox.append(packet)
