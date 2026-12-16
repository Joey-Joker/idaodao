"""Owned7DCE original selection boxes and54DA shared item-limit sync.

Only guaranteed original selections are awarded. Approved local omission of
unavailable extra random5400..2 is explicit, never presented as recovered DROP.
Permanent2220157 is asserted inside the transaction, not consumed or cloned.
"""
import copy,hashlib,json,struct
from functools import lru_cache
from pathlib import Path
from native_items import NormalItem,response
from skill_protocol import request_body
import identity_cooking as cooking
import identity_cooking_protocol as wire
import identity_vitality_items as counts

CORE=Path(__file__).resolve().parent
PATH=CORE/'static/identity/cooking_box_resources.json'
POLICY='offline-original-selected-box-materials-no-missing-extras-v1'
COUNT_REQ=0x54d9;COUNT_SYNC=0x54da

@lru_cache(maxsize=1)
def resources():
    d=json.loads(PATH.read_bytes())
    if d.get('schema')!='original-cook-box-resources-v1'or d['policy'].get('id')!=POLICY or d['policy'].get('approved')is not True:
        raise ValueError('approved original cook-box resource policy required')
    for r in d['sources']:
        if hashlib.sha256((CORE/r['file']).read_bytes()).hexdigest()!=r['sha256']:raise ValueError('original cook-box resource source changed')
    if set(d['items'])!={'2220157','2220158','2220400','2220488'}:raise ValueError('exact four original selection boxes required')
    return d

def count_sync(rows):
    """Native3939760: I32≤256, then original39394A0 packed18-byte counters."""
    if not isinstance(rows,(list,tuple))or len(rows)>256:raise ValueError('native item-limit counter count')
    out=struct.pack('>i',len(rows))
    for r in rows:
        vals=[r['id'],r['last_update'],r['daily'],r['weekly'],r.get('monthly',0),r.get('free_num',0)]
        if any(type(v)is not int for v in vals):raise ValueError('native item-limit counter scalar')
        if(any(not 0<=v<2**32 for v in vals[:2])or any(not 0<=v<2**16 for v in vals[2:5])or not -2**31<=vals[5]<2**31):
            raise ValueError('native item-limit counter bounds')
        out+=struct.pack('>IIHHHi',*vals)
    return response(COUNT_SYNC,out)


def shared_counter_packet(identity,now):
    """同一角色的活力药、厨师盒与钥匙盒共用原限制编号及日/周计数。"""
    state=counts.validate_state(identity['activities'].get('vitality_items',{}));rows=[]
    limits=resources()['limits']
    for key,entry in sorted(state['counts'].items(),key=lambda r:int(r[0])):
        limit=limits.get(key)
        if limit is None:raise ValueError('shared item-limit original group missing')
        periods=counts.period_keys(now,limit)
        rows.append(dict(id=int(key),last_update=now,daily=entry['day_count']if entry['day_key']==periods['day']else 0,
            weekly=entry['week_count']if entry['week_key']==periods['week']else 0,monthly=0,free_num=0))
    return count_sync(rows)

class CookBoxes:
    def __init__(self,host):self.h=host;self.c=host.c
    def counter_packet(self,identity=None):
        return shared_counter_packet(self.h.state if identity is None else identity,int(self.h.clock()))
    def initial(self):return [self.counter_packet()]
    def _quote(self,command):
        self.h._ready();d=resources();box_id=command['box_id'];raw=d['items'].get(str(box_id));cfg=cooking.catalog().data['boxes'].get(str(box_id))
        if not raw or not cfg or raw.get('native_verified')is not True:raise ValueError('original selection box required')
        item=next((i for i in self.h.mall.store.state.items if i.container==2 and i.position==command['box_pos']),None)
        if type(item)is not NormalItem or item.template_id!=box_id:raise ValueError('original box must exist in selected bag slot')
        level=self.h.role['level']
        if level<raw['level_min']or raw['level_max']and level>raw['level_max']:raise ValueError('original box level requirement')
        if(raw['martial_art_demand']!=[-1]or raw['job_demand']or sorted(raw['sex_demand'])!=[1,2,3]
            or raw['use_condition']or raw['preprocess_type']or raw['skill_effect']or raw['other_effect']or raw['other_batch_effect']or raw['other_client_effect']):
            raise ValueError('original additional box conditions/effects unresolved')
        count=command['box_count'];selected=command['select_items'];allowed=[int(i)for i in cfg['iItemsID'].split(';')];amounts=[int(i)for i in cfg['iItemsNum'].split(';')]
        if(type(count)is not int or not 1<=count<=int(cfg['iBatchUseNumLimit'])or len(allowed)!=len(amounts)
            or len(selected)!=int(cfg['iSelectType'])or len(set(selected))!=len(selected)or any(i not in allowed for i in selected)):
            raise ValueError('original distinct selection count/material/batch bound')
        use=raw['use_num']
        if use not in(-1,1):raise ValueError('original box use count semantics unresolved')
        consume=count if use==1 else 0
        if consume>item.count:raise ValueError('original consumable box stock insufficient')
        bound={1:1,2:0,3:int(bool(item.flags&1))}.get(int(cfg['iBindType']))
        if bound is None:raise ValueError('original box bind type unsupported')
        drops=[int(v)for v in cfg.get('iDrops','').split(';')if v]
        missing=set(d['extra_drop_headers']['missing'])
        if any(v not in(5400,5401,5402)or v not in missing for v in drops):raise ValueError('extra original box DROP requires separately verified resolution')
        grants=[dict(template_id=i,amount=amounts[allowed.index(i)]*count,flags=bound)for i in selected]
        assertion=dict(container=2,slot=item.position,uid=item.guid,template_id=item.template_id,expected_amount=item.count,expected_flags=item.flags)
        new=copy.deepcopy(self.h.state);clock=self.h.clock();now=int(clock);now_ms=int(clock*1000);state=counts.validate_state(new['activities'].get('vitality_items',{}))
        if now_ms<state['last_ms']:raise ValueError('box item-limit clock reversed')
        lid=raw['count_limit_id']
        if lid:
            limit=d['limits'].get(str(lid))
            if not limit or not limit.get('native_verified'):raise ValueError('original box item-limit group required')
            periods=counts.period_keys(now,limit);entry=state['counts'].get(str(lid),dict(day_key='',week_key='',day_count=0,week_count=0))
            for label in('day','week'):
                key=periods[label]
                if entry[label+'_key']!=key:entry[label+'_key']=key;entry[label+'_count']=0
                cap=limit[label+'_limit']
                if cap>=0 and entry[label+'_count']+count>cap:raise ValueError('original shared box '+label+' limit')
                entry[label+'_count']+=count
            state['counts'][str(lid)]=entry
        state['last_ms']=now_ms;new['activities']['vitality_items']=counts.validate_state(state)
        return dict(identity=new,grants=grants,consumes=[dict(assertion,amount=consume)]if consume else[],
            item_assertions=[]if consume else[assertion],source_box=item,original_extra_drop_restored=False,extra_drop_ids=drops,
            policy=POLICY,limit_id=lid)
    def handle_request(self,mid,inner):
        if mid not in(wire.OPEN_BOX_REQ,COUNT_REQ):return None
        command=None
        try:
            body=request_body(mid,inner)
            if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:raise ValueError('box request owner mismatch')
            if mid==COUNT_REQ:
                if len(body)!=1:raise ValueError('native item-limit query body is one byte')
                from native_purchase_store import PurchaseError,purchase_save_guard,transaction_lock
                try:
                    with transaction_lock(self.h.mall.store),purchase_save_guard:
                        self.h.mall.store.assert_current_save()
                        return [self.counter_packet()]
                except (OSError,PurchaseError) as error:
                    self.h.emit('identity_cook_box_rejected',reason=str(error),mid=mid)
                    return []
            command=wire.parse_open_box_request(body)
            previous=self.h.tx.previous('cook_box',command,inner)
            if previous is not None:
                from native_purchase_store import purchase_save_guard,transaction_lock
                store=self.h.mall.store
                with transaction_lock(store),purchase_save_guard:
                    store.assert_current_save()
                    return [*previous,*self.h.mall.snapshot_packets(),self.counter_packet()]
            q=self._quote(command)
            if q['item_assertions']and not getattr(self.h.tx,'supports_item_assertions',False):raise ValueError('permanent box needs atomic source assertions')
            ack=response(wire.OPEN_BOX_RSP,wire.open_box_response(0,command['box_id'],command['box_pos'],command['box_count']))
            plan=self.h._plan(q['identity'],consumes=q['consumes'],item_assertions=q['item_assertions'],grants=q['grants'],response=[ack,self.counter_packet(q['identity'])])
            result=self.h._commit('cook_box',command,inner,plan)
            self.h.emit('identity_cook_box_opened',box=command['box_id'],count=command['box_count'],policy=POLICY,
                original_extra_drop_restored=False,omitted_extra_drops=q['extra_drop_ids'],original_limit_group=q['limit_id'])
            return result
        except (ValueError,OSError) as error:
            self.h.emit('identity_cook_box_rejected',reason=str(error),mid=mid)
            if mid==COUNT_REQ:return []
            command=command or dict(box_id=0,box_pos=0,box_count=0)
            return [response(wire.OPEN_BOX_RSP,wire.open_box_response(-1,command['box_id'],command['box_pos'],0))]
