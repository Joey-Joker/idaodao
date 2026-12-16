"""好友技能道具：原动作毫秒时效与消耗同存，场景只投影剩余时间。"""
from copy import copy,deepcopy
from math import hypot
from weakref import WeakValueDictionary

from gift_social_skill_rules import FRIEND_IDS,plan,resources,statuses
from native_buff_protocol import build_buff_add,build_buff_remove
from native_purchase_store import PurchaseError
from skill_protocol import build_cast_visual_probe

SECTION='offline_social_item_effects'
SERVICES=WeakValueDictionary()


def validate_state(value):
    if(type(value)is not dict or set(value)!={'version','last_ms','rows'} or type(value['version'])is not int
        or value['version']!=1 or type(value['last_ms'])is not int or not 0<=value['last_ms']<2**63-10001
        or type(value['rows'])is not dict or len(value['rows'])>4):
        raise ValueError('好友道具技能时效账本无效')
    for group,row in value['rows'].items():
        if(type(row)is not dict or set(row)!={'item','skill','source','model','at','start','until','token','kind','buff'}
            or any(type(row[k])is not int for k in('item','skill','source','model','at','start','until','buff'))
            or row['item']not in resources()['source_ids'] or row['model']not in range(3)
            or not 0<row['source']<2**64 or not 0<row['at']<=value['last_ms']
            or type(row['token'])is not str or not row['token'].startswith('gift.') or len(row['token'])>512):
            raise ValueError('好友道具技能来源无效')
        original=plan(row['item'],row['model'])
        event=(row['kind'],row['start']-row['at'],row['buff'],row['until']-row['start'])
        if(row['skill']!=original['skill'] or event not in original['events']
            or group!=str(resources()['buffs'][str(row['buff'])]['row']['fields']['Group'])):
            raise ValueError('好友道具技能时效不符原动作')
    return value


def saved(state):
    return validate_state(state.identity['activities'].get(SECTION,dict(version=1,last_ms=0,rows={})))


class SocialItemEffects:
    def __init__(self,session):
        self.session=session;self.published={}
        SERVICES[id(session.active[2].store)]=self

    def active(self,state=None):
        store=self.session.active[2].store;now=int(store.wall_clock()*1000)
        return {g:r for g,r in saved(store.state if state is None else state)['rows'].items()if r['start']<=now<r['until']}

    def _check_foreign(self,state,groups,now):
        c=self.session;entry=c.active[0].entry_skills
        if entry.state is not None and any(b['group']in groups and b['until']>entry.clock()
                for b in entry.state['buffs'].get(str(entry.actor),{}).values()):
            raise PurchaseError('已有其它来源的同组Buff，道具未消耗。')
        story=state.story_quick.get('effects',{}).get('buffs',{})
        if any(str(g)in story and story[str(g)]['until']*1000>now for g in groups):
            raise PurchaseError('已有剧情来源的同组Buff，道具未消耗。')
        if c.calendar is not None and c.calendar.story is not None:
            bridge=c.calendar.story.bridge_effect
            if bridge is not None and bridge[0]==c.npcs.scene and c.calendar.story.quick.clock()<bridge[4]:
                from native_shared_buff_resources import members
                if any(bridge[2]in members(g)for g in groups):
                    raise PurchaseError('已有剧情桥段的同组Buff，道具未消耗。')
        from native_consumable_buffs import snapshot
        from native_shared_buff_resources import definition
        if any(definition(b)['group']in groups for b in snapshot(state,now/1000)):
            raise PurchaseError('已有消耗品来源的同组Buff，道具未消耗。')

    def _quote(self,state,original,kind,tid,model,source,token,now):
        value=deepcopy(saved(state))
        if now<value['last_ms']:raise PurchaseError('好友道具时钟早于最近保存，道具未消耗。')
        events=[event for event in original['events']if event[0]==kind]
        groups={resources()['buffs'][str(b)]['row']['fields']['Group']for _,_,b,_ in events}
        self._check_foreign(state,groups,now)
        value['rows']={g:r for g,r in value['rows'].items()if r['until']>now}
        for _,offset,buff,duration in events:
            group=resources()['buffs'][str(buff)]['row']['fields']['Group']
            value['rows'][str(group)]=dict(item=tid,skill=original['skill'],source=source,model=model,
                at=now,start=now+offset,until=now+offset+duration,token=token,kind=kind,buff=buff)
        value['last_ms']=now
        state.identity['activities'][SECTION]=validate_state(value)

    def apply(self,state,rule,token,*,recipient=None,own=None,peer=None):
        c=self.session;store=c.active[2].store;tid=rule['id']
        if not c.scene_ready or state.travel['pending']is not None or state.powers[0][0]<=0:
            raise PurchaseError('角色尚未进入可用场景，道具未消耗。')
        model=int.from_bytes(bytes.fromhex(c.role['model'])[:4],'big')
        if model not in range(3):raise PurchaseError('当前角色体型不支持此道具。')
        original=plan(tid,model)
        if original['battle_gate']:
            travel=c.travel
            sample=(travel.terrain.player_sample(c.npcs.scene,store.actor,travel.location['map_id'])
                if travel is not None and travel.deadline is None and travel.terrain is not None else None)
            battle=None if sample is None else sample.get('native_status',{}).get('battle')
            if battle is None or battle.get('known')is not True:raise PurchaseError('暂时无法确认角色是否处于战斗，道具未消耗。')
            if battle['value']:raise PurchaseError('战斗中无法使用此道具。')
        target=None;target_service=None
        if tid in FRIEND_IDS:
            from native_raid_team import _pet_show_scope,_pet_show_visible
            if not _pet_show_visible(own,peer,_pet_show_scope(own)):
                raise PurchaseError('请与选中的好友处于同一可见场景。')
            distance=hypot(own.member['x']-peer.member['x'],own.member['y']-peer.member['y'])
            if distance<original['distance_min']or original['distance_max']and distance>original['distance_max']:
                raise PurchaseError('选中的好友超出原技能距离，道具未消耗。')
            target=peer.lease.actor
            target_service=SERVICES.get(id(peer.social_store))
            if target_service is None:raise PurchaseError('好友技能效果服务尚未就绪，道具未消耗。')
        now=int(store.wall_clock()*1000)
        self._quote(state,original,'EventSource',tid,model,store.actor,token,now)
        if target_service is not None:
            target_service._quote(recipient,original,'EventTarget',tid,model,store.actor,token,now)
        return build_cast_visual_probe(original['skill'],store.actor,0,routine=0x101,target=target)

    def prepare(self,state):
        entry=self.session.active[0].entry_skills;now=int(self.session.active[2].store.wall_clock()*1000)
        active=self.active(state);published={};packets=[];serial=entry.serial
        for group,(record,old_serial,old_entry)in sorted(self.published.items()):
            if active.get(group)==record and old_entry is entry:published[group]=(record,old_serial,entry)
            else:packets.append(build_buff_remove(old_entry.actor,record['buff'],old_serial))
        for group,row in sorted(active.items()):
            if group in published:continue
            serial=(serial+1)&0xffffffff or 1
            packets.append(build_buff_add(entry.actor,row['buff'],row['source'],serial,row['until']-now,
                statuses=statuses(row['buff'])))
            published[group]=(deepcopy(row),serial,entry)
        return dict(entry=entry,before_serial=entry.serial,at=now,serial=serial,published=published,packets=packets)

    def install(self,projection):
        c=self.session;entry=c.active[0].entry_skills;store=c.active[2].store
        if(entry is not projection['entry']or entry.serial!=projection['before_serial']
            or int(store.wall_clock()*1000)!=projection['at']):
            projection=self.prepare(store.state)
        projection['entry'].serial=projection['serial'];self.published=projection['published']
        return projection['packets']

    def sync(self):
        if not self.session.scene_ready:return []
        entry=self.session.active[0].entry_skills;active=self.active()
        if active=={g:r[0]for g,r in self.published.items()}and all(r[2]is entry for r in self.published.values()):return []
        return self.install(self.prepare(self.session.active[2].store.state))

    def leave_scene(self):
        packets=[build_buff_remove(entry.actor,row['buff'],serial)for row,serial,entry in self.published.values()]
        self.published={}
        return packets

    def guard_request(self,mid,inner):
        if mid not in(4,0xc)or not any(statuses(row['buff'])for row in self.active().values()):return None
        if int.from_bytes(inner[16:24],'big')!=self.session.active[2].actor:return []
        copy(self.session.movement).observe(mid,inner)
        return []
