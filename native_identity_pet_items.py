"""原口粮/续命丹的自有宠物事务；与扣物品、时钟及原响应同一次保存。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json
from native_items import NormalItem
import identity_pet_item_protocol as protocol
import identity_hunting_pet_protocol as wire
from identity_pet_management_protocol import info_sync
import pet_lifetime
import vitality_state

SOURCE=Path(__file__).resolve().parent/'static/identity/pet_item_native_audit_20261112.json'

@lru_cache(maxsize=1)
def rules():
    root=SOURCE.parents[2];data=json.loads(SOURCE.read_bytes())
    if data['schema']!='original-pet-consumable-audit-v1'or data['read_only']is not True:raise ValueError('original pet item evidence')
    for name,digest in data['sources'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('original pet item source changed: '+name)
    return data['rules']

class PetItems:
    def __init__(self,pets):self.pets=pets;self.h=pets.h
    def handle_request(self,mid,inner):
        if mid!=0x48db or len(inner)<29 or inner[28]not in(10,11):return None
        try:command=protocol.decode_request(mid,inner,self.h.mall.actor)
        except ValueError as error:
            self.h.emit('identity_pet_item_rejected',phase='protocol',reason=str(error));return []
        try:
            self.pets._scope();operation=command['action'];key=str(command['rid'])
            previous=self.h.tx.previous(operation,command,inner)
            if previous is not None:
                self.h.mall.store.assert_current_save()
                row=self.pets.state['owned'].get(key)
                if row is None:raise ValueError('pet not owned')
                return [protocol.reply(command['tag'],command['rid']),info_sync(row),*self.h.mall.snapshot_packets()]
            rule=rules()[str(command['tag'])]
            if command['template_id']!=rule['template_id']or command['count']!=rule['max_per_request']:
                raise ValueError('original single pet item required')
            if self.h.role['level']<rule['level_min']:raise ValueError('pet item level')
            stocks=[i for i in self.h.mall.store.state.items if type(i)is NormalItem and i.container==2 and i.subtype==0 and i.template_id==command['template_id']and i.count>0]
            if not stocks:raise ValueError('pet item lacking')
            item=min(stocks,key=lambda i:(not bool(i.flags&1),i.position))
            advance,state,_=self.pets._advance();row=state['owned'].get(key)
            if row is None:raise ValueError('pet not owned')
            from achievement_progress import pet_life_stages
            stages=pet_life_stages(self.pets._identity(state))
            now=int(self.h.clock());pet_lifetime.require_alive(row,now)
            if rule['mode']=='vitality':
                value=vitality_state.advance(row['vitality'],now,[])
                if value['current']>=value['maximum']:raise ValueError('pet vitality full')
                value['current']=min(value['maximum'],value['current']+rule['type_param'])
                if value['current']==value['maximum']:value['next_restore']=2**32-1
                row['vitality']=value
            else:pet_lifetime.extend(row,now,rule['type_param'])
            consumed=dict(container=item.container,slot=item.position,uid=item.guid,template_id=item.template_id,
                expected_amount=item.count,expected_flags=item.flags,amount=1)
            packets=[*advance,protocol.reply(command['tag'],command['rid']),info_sync(row)]
            plan=self.h._plan(self.pets._identity(state),response=packets,consumes=[consumed],pet_life_stages=stages)
            out=self.h._commit(operation,command,inner,plan)
            self.h.emit('identity_pet_item_used',pet=key,template_id=item.template_id,amount=1,clock_policy=pet_lifetime.POLICY)
            return out
        except (ValueError,OSError) as error:
            self.h.emit('identity_pet_item_rejected',phase='use',reason=str(error))
            return [protocol.reply(command['tag'],command['rid'],error=-120008)]
