"""剑舞原头饰条件和双人圆柱查询的固定资源。"""
import struct

ROOT = 20182663
CYLINDER = ('240', '200', '0.2', '0')

# EquipmentTable_Retail 18585个已解码装备的m_nCategoryArray（原结构+0x1A0）。
# 明确覆盖战斗头饰位置3和时装头饰位置16。原表SHA见equipment_decoding_verification。
CATEGORY_24 = frozenset((
    7003001, 7003002, 7003003, 7003004, 7003005, 7003006, 7003007, 7003008, 7003009,
    7003010, 7003011, 7003012, 7003013, 7003090, 7003091, 7003094, 7003095, 7003096,
    7003097, 7003098, 7003099, 7003100, 7003101, 7003102, 7003103, 7003104, 7003105,
    7003106, 7003107, 7003108, 7003142, 7003170, 7003171, 7003174, 7003175, 7003176,
    7003177, 7103003, 7103007, 7103011, 7503181, 7503194, 8101342, 8101346, 8101350,
    8101354, 8101358, 8101362, 8101366, 8101370, 8101374, 8101603, 8101607, 8101611,
    8101615, 8101619, 8101633, 8102143, 8102144, 8103651, 8103652, 8106510, 8106522,
    8108411, 8108424, 8109153, 8109165, 8109741,
))


def heads(equipped, projection, now):
    # 主玩家查所有物理装备页，远端玩家查ActorInfo的已选择装备。
    owned = tuple(sorted({item.template_id for item in equipped
                          if item.container in (1, 8) and item.position == 3
                          and (not item.expire_time or item.expire_time > now)}))
    return owned, projection[3], projection[16]


def equipped(name, values, context):
    remote = values[-1] == 'EventTarget'
    owned, visible, surface = (context['owned_duet_target']['heads'] if remote
                               else context['equipment']['heads'])
    templates = (surface,) if values[0] == 'SurfaceHead' else (visible,) if remote else owned
    if name == 'IsWearingEquip':
        return any(templates)
    if values[1:3] != ['Category', '24']:
        raise ValueError('Original sword dance headwear predicate changed')
    return any(template in CATEGORY_24 for template in templates)


def target_point(context):
    # 和原QS传入的物理坐标一样舍入float32，保留原Z。
    return list(struct.unpack('<3f', struct.pack('<3f', *context['position'][:3])))
