"""从原 SFC 精确索引提取等级制作配方，不读取或修改角色存档。"""

from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

from housing_villa_catalog import level_materials
from static.mall.decode_common_reward_ptt_20261112 import path_hash


SOURCE = Path(r'D:\天涯明月刀\SFC\TableBin.sfc')
MEMBER = 'Data/Table/Villa/FurnitureCreateTable_All.xml'
OUTPUT = Path(__file__).with_name('villa_level_craft_original_recipes_20261202.json')


def main():
    with SOURCE.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a'
        version, count = struct.unpack_from('<II', header, 4)
        assert version == 4
        index = stream.read(count * 12)
        matches = [(n, offset) for n, (key, offset) in enumerate(struct.iter_unpack('<QI', index))
                   if key == path_hash(MEMBER)]
        (ordinal, offset), = matches
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        compressed = stream.read(size)
        assert len(compressed) == size
    assert sha256(index).hexdigest() == '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
    assert sha256(compressed).hexdigest() == '014fa4365ddb577ee8cb190bfed3b732a3cad5ccb0fb3e8970f417894ce1fe3d'
    decoded = zstd.ZstdDecompressor().decompress(compressed, max_length=4 * 1024 * 1024)
    assert sha256(decoded).hexdigest() == '10b92e9fbf39a31ece731132cd0ace2cb1e6c941d924b200bb93bde3270ccf2d'
    root = ET.fromstring(decoded.replace(b'[XlsProp]', b'XlsProp'))
    rows = {}
    for element in root.findall('.//mFurnitureCreateCfgs[@iEntityId]'):
        tid = int(element.attrib['iEntityId'])
        if tid not in level_materials():
            continue
        assert tid not in rows
        attributes = dict(element.attrib)
        assert attributes['iFurnitureMoney'] == '0'
        assert attributes['bIsRare'] == 'FALSE'
        materials = [int(v) for v in attributes.get('iMaterialId', '').split(';') if v]
        amounts = [int(v) for v in attributes.get('iMaterialNum', '').split(';') if v]
        assert len(materials) == len(amounts)
        for field, values in (('iMaterialIdArray', materials), ('iMaterialNumArray', amounts)):
            array = element.find(field)
            if array is None:
                assert not values
            else:
                assert int(array.attrib['ArrayCount']) == len(values)
                assert [int(row.attrib['v']) for row in array] == values
        rows[tid] = dict(fee=int(attributes['iYinPiao']), materials=list(zip(materials, amounts)),
                         original_attributes=attributes)
    assert set(rows) == set(level_materials()) and len(rows) == 175
    report = dict(schema='original-villa-level-furniture-recipes-v1',
                  source=dict(archive=str(SOURCE), member=MEMBER, ordinal=ordinal, offset=offset,
                              index_sha256=sha256(index).hexdigest(), compressed_bytes=len(compressed),
                              compressed_sha256=sha256(compressed).hexdigest(), decoded_bytes=len(decoded),
                              decoded_sha256=sha256(decoded).hexdigest()),
                  selection='visible E_UNLOCK_VILLA_LEVEL + E_GET_MANUFACTURE + no iBindEntityId',
                  count=len(rows), recipes={str(tid): rows[tid] for tid in sorted(rows)},
                  scope=dict(offline_only=True, production_role_saves_modified=False,
                             grants_unlocks=False, server_unlock_level_semantics_verified=False))
    OUTPUT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(json.dumps(dict(path=str(OUTPUT), sha256=sha256(OUTPUT.read_bytes()).hexdigest(),
                          count=len(rows), samples={tid: rows[tid] for tid in (801, 815, 951, 651)}),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
