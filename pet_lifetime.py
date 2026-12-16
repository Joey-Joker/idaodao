"""原bit5/frozen_time年龄表示的本地携带时钟，保留旧0锚点已经流逝的时间。"""
from identity_hunting_pet_catalog import row as pet_resource

CARRY_MASK=32
POLICY='offline-original-pet-frozen-age-clock-v1'

def elapsed(pet,now):
    if type(now)is not int or not 0<=now<2**31:raise ValueError('pet lifetime clock')
    if now<pet['birth_time']or now<pet['frozen_time']:raise ValueError('pet lifetime clock rollback')
    reference=pet['frozen_time']if not pet['status_mask']&CARRY_MASK and pet['frozen_time']else now
    if reference<pet['birth_time']:raise ValueError('pet frozen age before birth')
    return reference-pet['birth_time']

def require_alive(pet,now):
    age=elapsed(pet,now)
    if age>=int(pet_resource(pet['type_id'])['original']['iLifeTime']):raise ValueError('pet not alive')
    return age

def pause(pet,now):
    elapsed(pet,now)
    if pet['status_mask']&CARRY_MASK or not pet['frozen_time']:pet['frozen_time']=now
    pet['status_mask']&=~CARRY_MASK

def resume(pet,now):
    age=require_alive(pet,now)
    pet['birth_time']=now-age;pet['frozen_time']=0;pet['status_mask']|=CARRY_MASK

def extend(pet,now,seconds):
    age=require_alive(pet,now)
    if age<seconds:raise ValueError('pet lifetime already full for this item')
    pet['birth_time']+=seconds
