"""The original normal-item house fields and subtype 2 extension."""
import struct


SUBTYPE = 2
HOUSE_BY_DEED = {
    574101: 1007, 574102: 1008, 574103: 1009, 574104: 1011, 574105: 1010, 574106: 1014,
    574201: 1004, 574202: 1005, 574203: 1006, 574204: 1013,
    574301: 1001, 574302: 1002, 574303: 1003, 574304: 1012,
}


def validate_item(item):
    data = item.house_deed
    if type(data) is not dict or data.keys() != {'house_tid', 'fs_level', 'created_at', 'forbid_seconds'}:
        raise ValueError('Invalid house deed fields')
    if any(type(value) is not int for value in data.values()):
        raise ValueError('Invalid house deed field type')
    if HOUSE_BY_DEED.get(item.template_id) != data['house_tid']:
        raise ValueError('House deed template and house type disagree')
    if not 0 <= data['fs_level'] <= 6 or any(not 0 <= data[field] < 2**31 for field in ('created_at', 'forbid_seconds')):
        raise ValueError('House deed Feng Shui level or time is out of bounds')
    if item.count != 1 or item.use_count or item.fish_weight:
        raise ValueError('House deeds must be individual original items')


def extension(data):
    return struct.pack('>ii', data['created_at'], data['forbid_seconds'])
