"""旧逐件装备上限原算法证据；不接入新共享部位成长。"""
import struct

def legacy_item_caps(value_level,explicit_enhance_max,attr_ids):
    from native_fumo import resources as fumo_resources
    from native_equipment_growth import resources as growth_resources
    def fp(v):return struct.unpack('<f',struct.pack('<f',float(v)))[0]
    #234D60F读旧虚函数+80；≤0时234D624..646采用此二次式。
    base=explicit_enhance_max
    if base<=0:base=int(fp(fp(fp(fp(value_level)*fp(.005))-fp(.25))*fp(value_level)))+5
    attrs={r['nID']:r for r in fumo_resources()['EquipFumoAttrTable']}
    bonus=sum(attrs[aid]['nAddEnhanceLevelMax']for aid in attr_ids)
    enhance=base+bonus
    ratio=growth_resources()['EquipEnhanceParam'][0]['nJiangXinLevelRate']
    #235AF70..AFCE：旧JiangXinMax不是直接+bonus，而是先取加成后的EnhanceMax。
    jiangxin=int(fp(fp(enhance)*fp(fp(ratio)/fp(100))))
    return dict(legacy_enhance_base=base,fumo_bonus=bonus,legacy_enhance_max=enhance,
        legacy_jiangxin_max=jiangxin,jiangxin_level_rate=ratio,
        scope='original-legacy-per-item-only; not new shared-slot actor-level cap')
