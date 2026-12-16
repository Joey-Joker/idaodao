"""原2200定身：先准备准确Buff实例，Store回执后安装。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
from native_buff_protocol import build_buff_add,build_buff_remove

BUFF=2200
CORE=Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def resources():
    data=json.loads((CORE/'static/dungeons/heart_sword/guard_bind.json').read_bytes())
    fragment=data['fragment'];raw=(CORE/fragment['path']).read_bytes()
    if (data['schema']!='heart-sword-bind-source-v1' or len(raw)!=fragment['bytes']
        or hashlib.sha256(raw).hexdigest()!=fragment['sha256'] or data['row']['sha256']!=fragment['sha256']):
        raise ValueError('原心剑定身资源变化')
    return data


def definition():
    data=resources();f=data['row']['fields'];functions={}
    for key in('PersistFunc','SkillOutFunc'):
        functions[key]=dict(null=False,frames=[dict(
            conditions=[dict(operation_name=c['mName'],arguments=[dict(value=a['mValue'])for a in c['mParams']])for c in cmd['mCondition']],
            operations=[dict(operation_name=c['mName'],arguments=[dict(value=a['mValue'])for a in c['mParams']])for c in cmd['mAction']])
            for cmd in f[key]['commands']])
    return dict(id=f['dwBuffID'],group=f['Group'],behavior=f['dwBehaviorID'],param=f['Param'],
        categories=[f[f'Category{i}']for i in range(1,5)],all_categories=list(f['CategoryArray']),
        extra_categories=list(f['CategoryArray']),extra_categories_captured=True,
        max_stack=f['MaxStack'],functions=functions,raw_sha256=data['row']['sha256'],
        native_status_parameters=((12,1),))


@lru_cache(maxsize=2)
def martial_definition(buff):
    raw=(CORE/'static/dungeons/heart_sword/guard_martial_controls.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='05e059b599162c4b5a81aaaa81af046b2a06ab4dadd693dafa8c51f488cdb7bd':
        raise ValueError('苍梧原1001/1002控制定义变化')
    row=json.loads(raw)[str(buff)];row['native_status_parameters']=((12,1),)
    return row


def current(runtime):
    from native_dungeon_heart_sword import HeartSword
    mechanic=runtime.document_mechanics
    return mechanic.bind if type(mechanic)is HeartSword else None


def clear_martial_controls(entry,action,state,context,packets):
    owner=getattr(entry,'_dungeon_control_owner',None)
    if owner is None:return False
    binding=current(owner)
    if binding is None:return False
    launch=binding.m.launch;cleared=False
    from native_player_combat_control import _covers
    for q in launch.controls():
        if q['entry']is not entry or q['scope']!=context['scope']or not launch._bound(q):continue
        kind={'lease':'knockup','suppression':'suppression','restraint':'bind','knockdown':'knockdown','hitdown':'bind'}[q['slot']]
        if not _covers(action,kind):continue
        rows=state['buffs'].get(str(entry.actor),{})
        for buff,owned in q['rows'].items():
            row=rows.get(str(buff))
            if row is None or row['serial']!=owned['serial']:continue
            rows.pop(str(buff));packets.append(build_buff_remove(entry.actor,buff,row['serial']));cleared=True
    return cleared


class HeartSwordBind:
    def __init__(self,mechanic):
        self.m=mechanic;self.r=mechanic.r;self.lease=None;self.serial=0x48530000

    def prepare(self,source,milliseconds):
        r=self.r;now=r.clock();scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
        entry=getattr(r.c.active[0],'entry_skills',None);packets=[]
        if entry is not None:
            clone=copy.copy(entry);clone.scope=scope;state=entry.fresh_state(scope)
            clone.add_buff(state,r.mall.actor,BUFF,milliseconds,packets,source=source,at=now,
                native_statuses=((12,1),))
            if clone.serial==entry.serial:return None
            row=state['buffs'][str(r.mall.actor)][str(BUFF)]
            serial=clone.serial
        else:
            state=None;serial=(self.serial+1)&0xffffffff
            row=dict(id=BUFF,serial=serial,until=now+milliseconds/1000,source=source,native=True)
            packets.append(build_buff_add(r.mall.actor,BUFF,source,serial,milliseconds,statuses=((12,1),)))
        return dict(entry=entry,state=state,scope=scope,row=copy.deepcopy(row),serial=serial,packets=packets,
            milliseconds=milliseconds)

    def install(self,proposal):
        if proposal is None:return []
        entry=proposal['entry']
        proposal['row']['until']=self.r.clock()+proposal['milliseconds']/1000
        if entry is not None:
            proposal['state']['buffs'][str(self.r.mall.actor)][str(BUFF)]['until']=proposal['row']['until']
            entry.scope=proposal['scope'];entry.state=proposal['state'];entry.serial=proposal['serial']
            entry.state['version']+=1;entry.cancel('heart_sword_original_bind')
        self.serial=proposal['serial'];self.lease=proposal
        self.sync()
        return proposal['packets']

    def sync(self):
        active=[]
        if self._bound():active.append((self.lease['row']['until'],self.lease['row']['source'],'万夫长定身'))
        launch=self.m.launch
        if launch.bound():
            active.extend((row['until'],q['source'],{1001:'苍梧精锐击倒',1002:'苍梧精锐定身',1004:'苍梧精锐击飞',1005:'苍梧精锐压制',1051:'玄堂长老击落定身'}[buff])
                for q in launch.controls()for buff,row in q['rows'].items()if launch._present(q,buff,row))
        control=self.r.document_control
        if active:control.stagger_until,control.actor,control.label=max(active)
        else:control.stagger_until=0;control.actor=None

    def bound(self):return self._bound()or self.m.launch.bound()

    def _bound(self):
        q=self.lease
        if q is None or self.r.clock()>=q['row']['until']or not self.m.active()or self.m.mode!='guards':return False
        source=self.m.nodes.get(q['row']['source'])
        if source is None or source['hp'][0]<=0:return False
        entry=q['entry']
        if entry is None:return True
        if entry.scope!=q['scope']or entry.state is None:return False
        row=entry.state['buffs'].get(str(self.r.mall.actor),{}).get(str(BUFF))
        return row is not None and row['serial']==q['serial']and self.r.clock()<row['until']

    def reject_cast(self,skill):
        reason=self.m.launch.reject_cast(skill)
        if reason is not None:return reason
        if not self._bound():return None
        entry=self.lease['entry']
        rows=entry.rows if entry is not None else {}
        row=rows.get(skill)or next((r for r in self.r.c.profile.get('resources',{}).get('rows',())if r['id']==skill),None)
        if row is not None:
            from native_shenbing_advanced import entry_categories
            if entry_categories(row,fixed=True)[0]==9:return None
        return '万夫长定身：原Buff2200限制移动和普通技能'

    def clear(self):
        q=self.lease
        if q is None:return []
        self.lease=None;entry=q['entry'];remove=entry is None
        if entry is not None and entry.scope==q['scope']and entry.state is not None:
            rows=entry.state['buffs'].get(str(self.r.mall.actor),{});row=rows.get(str(BUFF))
            if row is not None and row['serial']==q['serial']:
                rows.pop(str(BUFF));entry.state['version']+=1;remove=row['native']
        self.sync()
        return [build_buff_remove(self.r.mall.actor,BUFF,q['serial'])]if remove else []

    def poll(self):return []if self._bound()else self.clear()
