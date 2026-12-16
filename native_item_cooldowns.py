"""Verified current-item cooldown mapping, from runtime_20261029_084929.

Native item lookup1b27460 reads template-ID type2 CD and configured group type0
CDs; return-to-UI scale0.001 proves millisecond wire units. Current override
SkillItemCDTable has only33350001/2, so no registered item is redirected to a skill.
"""
from cooldown_protocol import CooldownRow, build_cooldown_instance

ITEM_CD = {
    9002043: dict(skill_id=330068, individual_ms=180000, groups=((1988,180000,1.0),)),
    2002017: dict(skill_id=330061, individual_ms=180000, groups=((101,180000,1.0),)),
    9002038: dict(skill_id=330062, individual_ms=180000, groups=((101,180000,1.0),)),
    9002039: dict(skill_id=330063, individual_ms=180000, groups=((101,180000,1.0),)),
    9002040: dict(skill_id=330064, individual_ms=180000, groups=((101,180000,1.0),)),
    9002041: dict(skill_id=330066, individual_ms=180000, groups=((1988,180000,1.0),)),
    9002042: dict(skill_id=330067, individual_ms=180000, groups=((1988,180000,1.0),)),
    2220250: dict(skill_id=332009, individual_ms=180000, groups=((101,180000,1.0),)),
    2002018: dict(skill_id=330065, individual_ms=180000, groups=((1988,180000,1.0),)),
    9554005: dict(skill_id=330051, individual_ms=300000, groups=((1983,300000,1.0),)),
    9554006: dict(skill_id=330052, individual_ms=300000, groups=((1999,300000,1.0),)),
    2490231: dict(skill_id=0, individual_ms=1800000, groups=()),
    2490232: dict(skill_id=0, individual_ms=200, groups=()),
}


def shared_item_ids(template_id):
    groups = {group for group, _, _ in ITEM_CD[template_id]['groups']}
    return tuple(tid for tid, row in ITEM_CD.items()
                 if tid == template_id or any(group in groups for group, _, _ in row['groups']))


def build_item_cooldown(template_id, remaining_ms=None):
    config=ITEM_CD[template_id]
    duration=config['individual_ms']
    remaining=duration if remaining_ms is None else remaining_ms
    if not isinstance(remaining,int) or not 0<=remaining<=duration:
        raise ValueError('remaining cooldown outside current resource bounds')
    rows=[CooldownRow(2,template_id,remaining,duration)]
    for group,group_duration,factor in config['groups']:
        if factor!=1:
            raise ValueError('only captured unit weighting is implemented')
        rows.append(CooldownRow(0,group,min(group_duration,remaining),group_duration))
    return [build_cooldown_instance(rows)]


def build_restore_cooldown(skill_id,cooldown_ms):
    """Adapter for ItemEffects.cooldown_builder(skill_id,cooldown_ms)."""
    matches=[item_id for item_id,c in ITEM_CD.items() if c['skill_id'] and c['skill_id']==skill_id]
    if len(matches)!=1 or ITEM_CD[matches[0]]['individual_ms']!=cooldown_ms:
        raise ValueError('restore callback does not match captured item config')
    return build_item_cooldown(matches[0])


if __name__=='__main__':
    from cooldown_protocol import decode_cooldown
    from native_item_effects import make_inventory
    import struct
    for item_id,config in ITEM_CD.items():
        actor,rows=decode_cooldown(build_item_cooldown(item_id)[0])
        duration=config['individual_ms']
        expected=[CooldownRow(2,item_id,duration,duration)]
        expected.extend(CooldownRow(0,group,min(group_duration,duration),group_duration)
                        for group,group_duration,_ in config['groups'])
        assert actor is None and rows==expected
        if config['skill_id']:
            assert build_restore_cooldown(config['skill_id'],duration)==build_item_cooldown(item_id)
    bag=make_inventory(1,powers={0:(100,280),1:(100,500)},cooldown_builder=build_restore_cooldown)
    body=struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,77)
    request=struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body
    packets=bag.handle_request(0x3e80,request)
    assert [struct.unpack_from('>I',p,4)[0] for p in packets]==[0x3e82,0xda3,0x4269,0x3e84,0x3e81]
    assert bag.items[(2,0)].count==4 and bag.effect_handler.powers[0]==(280,280)
    print('current item/group CD mapping and complete restore response chain passed')
