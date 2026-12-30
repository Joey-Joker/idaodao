"""原事件窗口捕获的队友离渊；有效期读取和接收者提交均沿原事务。"""
from dataclasses import dataclass
from contextlib import contextmanager,nullcontext
import copy,hashlib,math,pickle

ROOT=18106001
_SEAL=object()
_PEER_FIELDS={'scope','position','hp','generation','sources','published_at','lease_token','team_id'}


def _hash(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass
class Snapshot:
    seal:object
    window:object
    team:tuple
    mark:object
    signature:str
    installed_store:object=None
    history:object=None
    history_rows:object=None
    history_signature:object=None

    def __deepcopy__(self,memo):return self


def _mark(window):
    from native_raid_team import RaidTeam
    team=getattr(window.owner.c,'team',None)
    if type(team)is not RaidTeam:return None
    with team.registry.lock:
        return copy.deepcopy(getattr(team.registry,'_wanxiang_mark_claims',{}).get(team.team_id))


def capture(window):
    team=copy.deepcopy(window.team);mark=_mark(window)
    from native_azhu_team_history import capture as capture_history
    return Snapshot(_SEAL,window,team,mark,_hash((team,mark)),history=capture_history(window))


def validate(snapshot):
    if(type(snapshot)is not Snapshot or snapshot.seal is not _SEAL
       or _hash((snapshot.team,snapshot.mark))!=snapshot.signature
       or snapshot.window.team!=snapshot.team or _mark(snapshot.window)!=snapshot.mark):
        raise ValueError('历史队友来源捕获或原队伍印记已改变')
    from native_azhu_team_history import validate as validate_history
    validate_history(snapshot)
    return True


def admit(snapshot):
    validate(snapshot)
    if snapshot.mark is not None:raise ValueError('历史队友沁染印记尚须原发布生命周期批次')
    for peer in snapshot.team[2]:
        other=[key for key,value in peer.items()if key not in _PEER_FIELDS and value]
        if other:raise ValueError('历史队友交付尚须原生命周期批次: '+','.join(sorted(other)))
        if any(source['root']!=ROOT for source in peer['sources']):
            raise ValueError('历史队友来源目前仅接通原离渊，其他来源须原生命周期批次')
    return True


def peers(snapshot,view,scope,position):
    admit(snapshot)
    if view.window is not snapshot.window or tuple(scope)!=view.scope:
        raise ValueError('历史队友读取与原事件窗口不符')
    result=[]
    from native_azhu_team_history import peers as history_peers
    for peer in history_peers(snapshot,view.at):
        ps=peer['scope']
        if(ps[1]!=scope[1]or ps[3]!=scope[3]or peer['position'][3]!=position[3]
           or not 0<=view.at-peer['published_at']<=1):continue
        result.append(copy.deepcopy(peer))
    return tuple(result)


def sources(snapshot,view,context,root):
    admit(snapshot);result=[];position=context['position'];scope=context['scope']
    if view.window is not snapshot.window or tuple(scope)!=view.scope:
        raise ValueError('历史阵法读取与原事件窗口不符')
    from native_azhu_team_history import peers as history_peers
    for peer in history_peers(snapshot,view.at):
        ps=peer['scope']
        if(ps[1]!=scope[1]or ps[3]!=scope[3]or peer['hp'][0]<=0
           or not 0<=view.at-peer['published_at']<=1):continue
        for source in peer['sources']:
            center=source['position']
            if(source['root']!=root or not source['created']<=view.at<source['until']
               or center[3]!=position[3]or math.dist(center[:3],position[:3])>source['radius']):continue
            result.append(dict(source,actor=peer['scope'][0],lease_token=peer['lease_token'],
                scope=tuple(peer['scope']),team_id=peer['team_id']))
    return tuple(result)


def fingerprint(snapshot):
    validate(snapshot)
    return _hash((snapshot.signature,snapshot.history_signature))


@contextmanager
def commit_guard(snapshot):
    """原Registry发布锁覆盖接收方一次Store，禁止写盘与安装之间撤销来源。"""
    from native_raid_team import RaidTeam
    w=snapshot.window;team=getattr(w.owner.c,'team',None)
    with team.registry.lock if type(team)is RaidTeam else nullcontext():
        w.validate()
        yield


def install(snapshot,draft):
    validate(snapshot);w=snapshot.window
    if(snapshot.installed_store is not None or w.owner.store.state is not draft or draft is w.before_store
       or w.final.token not in getattr(w.entry,'_career_action_installed',{})):
        raise ValueError('历史队友读取须在原同一Store/ActionOwner完成后安装一次')
    # 离渊只授予接收方免伤，不消耗源方HP或阵法，不另建源方写入。
    snapshot.installed_store=draft
