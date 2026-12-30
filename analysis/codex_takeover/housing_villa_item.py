"""别业背包家具来源及独立的subtype14风水扩展。"""
import struct

import housing_villa_catalog as catalog


SUBTYPE = 14
SAVE_VERSION = 275


def source_fields(source):
    extension = source[2] if len(source) >= 3 else None
    return (source[0], source[1], {'fs_value': extension} if extension is not None else None,
            source[3] if len(source) == 4 else 0)


def validate_source(source):
    if (type(source) is not list or len(source) not in (2, 3, 4)
            or any(type(value) is not int for value in source[:2])
            or not 0 <= source[1] <= 255
            or len(source) == 3 and (type(source[2]) is not int or not 0 <= source[2] <= 255)
            or len(source) == 4 and (source[2] is not None and
                (type(source[2]) is not int or not 0 <= source[2] <= 255)
                or type(source[3]) is not int or not -2**31 <= source[3] < 2**31 or source[3] == 0)):
        raise ValueError('别业背包家具来源属性无效')


def validate_item(item):
    data = item.villa_furniture
    if (type(data) is not dict or data.keys() != {'fs_value'}
            or type(data['fs_value']) is not int or not 0 <= data['fs_value'] <= 255
            or item.template_id not in catalog.bag_furniture()
            or item.fish_weight or item.pet_pro is not None or item.xinfa_fragment is not None
            or item.affix_card is not None or item.house_deed is not None):
        raise ValueError('别业家具物品风水扩展无效')


def encode(data):
    return struct.pack('>i', data['fs_value'])
