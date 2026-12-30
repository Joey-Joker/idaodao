"""只读解析原NpcDropTableClient_Retail；暂不接入任何开箱规则。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'static/mall'))
from decode_common_reward_ptt_20261112 import Reader, path_hash

HERE = Path(__file__).resolve().parent
SOURCE = Path(r'D:\天涯明月刀\SFC\TableBin.sfc')
NAME = 'Cache\\Data\\Table\\NpcDropTable\\NpcDropTableClient_Retail.bin'
SCHEMAS = {
    'group': [('m_nId','i32'),('m_eGroupType','i32'),('m_fPosibility','f32'),('m_enDispatchMode','i32'),
              ('m_fDispatchParam1','f32'),('m_fDispatchParam2','f32'),('m_bBound','bool'),
              ('m_iBoundSvrLevel','i32'),('m_iBoundSealLevel','i32'),('m_ePracticePlayType','i32'),
              ('m_vecNpcDropParcels','parcel'),('m_iActivityArray','vector'),('is_limitplay','i32'),
              ('m_training_nodrop','bool'),('m_bNeedCheckPickCondion','bool')],
    'parcel': [('m_nId','i32'),('m_eDurationType','i32'),('m_fPosibility','f32'),('m_nEntityID','i32'),
               ('m_bBound','bool'),('m_enParcelType','i32'),('m_nItemGroupListId','i32'),
               ('m_vecNpcDropItemGroups','item_group')],
    'item_group': [('m_nId','i32'),('m_fPosibility','f32'),('m_bBound','bool'),('m_nRound','i32'),
                  ('m_nItemListId','i32'),('m_iBoundSvrLevel','i32'),('m_iBoundSealLevel','i32'),
                  ('m_bPracticePlayDeco','bool'),('m_nDropCtrlId','i32'),('m_iMinSvrLevel','i32'),
                  ('m_iMaxSvrLevel','i32'),('m_vecNpcDropItems','item')],
    'item': [('m_nId','i32'),('m_enType','i32'),('m_nItemId','i32'),('m_enMoneyType','i32'),
             ('m_nCount','i32'),('m_nExtCount','i32'),('m_bBound','bool'),('m_nWeight','i32'),
             ('m_nIndepDropCtrlId','i32'),('m_nValueLevelMin','i32'),('m_nValueLevelMax','i32'),
             ('m_eEquipPosition','i32'),('m_eEquipType','i32')],
}
OFFSETS = {
    'group': {'m_nId':(0x20,'i'),'m_eGroupType':(0x24,'i'),'m_fPosibility':(0x28,'f'),
              'm_enDispatchMode':(0x2c,'i'),'m_fDispatchParam1':(0x30,'f'),'m_fDispatchParam2':(0x34,'f'),
              'm_bBound':(0x38,'B'),'m_iBoundSvrLevel':(0x3c,'i'),'m_iBoundSealLevel':(0x40,'i'),
              'm_ePracticePlayType':(0x44,'i'),'is_limitplay':(0x78,'i'),
              'm_training_nodrop':(0x7d,'B'),'m_bNeedCheckPickCondion':(0x7c,'B')},
    'parcel': {'m_nId':(0x20,'i'),'m_eDurationType':(0x24,'i'),'m_fPosibility':(0x28,'f'),
               'm_nEntityID':(0x2c,'i'),'m_bBound':(0x34,'B'),'m_enParcelType':(0x30,'i'),
               'm_nItemGroupListId':(0x38,'i')},
    'item_group': {'m_nId':(0x20,'i'),'m_fPosibility':(0x24,'f'),'m_bBound':(0x2c,'B'),
                  'm_nRound':(0x28,'i'),'m_nItemListId':(0x30,'i'),'m_iBoundSvrLevel':(0x34,'i'),
                  'm_iBoundSealLevel':(0x38,'i'),'m_bPracticePlayDeco':(0x58,'B'),
                  'm_nDropCtrlId':(0x5c,'i'),'m_iMinSvrLevel':(0x60,'i'),'m_iMaxSvrLevel':(0x64,'i')},
    'item': {'m_nId':(0x20,'i'),'m_enType':(0x24,'i'),'m_nItemId':(0x28,'i'),
             'm_enMoneyType':(0x2c,'i'),'m_nCount':(0x30,'i'),'m_nExtCount':(0x34,'i'),
             'm_bBound':(0x38,'B'),'m_nWeight':(0x3c,'i'),'m_nIndepDropCtrlId':(0x40,'i'),
             'm_nValueLevelMin':(0x44,'i'),'m_nValueLevelMax':(0x48,'i'),
             'm_eEquipPosition':(0x4c,'i'),'m_eEquipType':(0x50,'i')},
}
CHILDREN = {'group':('m_vecNpcDropParcels','parcels','parcel'),
            'parcel':('m_vecNpcDropItemGroups','item_groups','item_group'),
            'item_group':('m_vecNpcDropItems','items','item')}


def node(reader, kind):
    fields = SCHEMAS[kind]
    offset = reader.pos
    count = reader.number('<H')
    if count != len(fields):
        raise ValueError(f'{kind} at {offset}: {count} fields, expected {len(fields)}')
    row = {}
    for name, field in fields:
        if field in SCHEMAS:
            row[name] = [node(reader,field) for _ in range(reader.number('<I'))]
        elif field == 'f32':
            row[name] = reader.number('<f')
        else:
            row[name] = reader.field(field)
    return row


def compare_snapshot(decoded, old, kind, counts):
    raw = bytes.fromhex(old['raw_hex'])
    counts['nodes'] += 1
    for name,(offset,fmt) in OFFSETS[kind].items():
        packed = struct.pack('<'+fmt,decoded[name])
        assert packed == raw[offset:offset+len(packed)], (kind,decoded['m_nId'],name)
        counts['scalar_fields'] += 1
    if kind == 'group':
        start,end = struct.unpack_from('<QQ',raw,0x60)
        assert end-start == len(decoded['m_iActivityArray'])*4
        counts['activity_array_lengths'] += 1
    if kind in CHILDREN:
        field,old_field,child_kind = CHILDREN[kind]
        assert len(decoded[field]) == len(old[old_field]), (kind,decoded['m_nId'],field)
        counts['nested_array_lengths'] += 1
        for child,old_child in zip(decoded[field],old[old_field]):
            compare_snapshot(child,old_child,child_kind,counts)


def main():
    with SOURCE.open('rb') as source:
        header = source.read(12)
        assert header[:4] == b'SFC\x1a' and struct.unpack_from('<I',header,4)[0] == 4
        index = struct.iter_unpack('<QI',source.read(struct.unpack_from('<I',header,8)[0]*12))
        offsets = [offset for hashed,offset in index if hashed == path_hash(NAME)]
        assert len(offsets) == 1
        source.seek(offsets[0])
        compressed = source.read(struct.unpack('<I',source.read(4))[0])
    encoded = zstd.ZstdDecompressor().decompress(compressed,max_length=64*1024*1024)
    prefix = b'\x0cNpcDropTable'
    assert encoded.startswith(prefix)
    ciphertext = encoded[len(prefix)+384:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    expected = (prefix*2)[:16]
    first = AES.new(key,AES.MODE_ECB).decrypt(ciphertext[:16])
    iv = bytes(a^b for a,b in zip(first,expected))
    assert iv == b'362545152NpcDrop'
    padded = AES.new(key,AES.MODE_CBC,iv).decrypt(ciphertext)
    padding = padded[-1]
    assert 1 <= padding <= 16 and padded[-padding:] == bytes([padding])*padding
    plain = padded[:-padding]
    reader = Reader(plain)
    assert reader.qname() == 'NpcDropTable' and reader.qname() == 'NpcDropTable'
    assert reader.number('<H') == 1
    groups = [node(reader,'group') for _ in range(reader.number('<I'))]
    assert reader.qname() == 'QSSplitTableBase'
    assert reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.NpcDropTable.NpcDropTableClient_Retail'
    flags = reader.number('<I')
    assert reader.pos == len(plain)
    assert len({group['m_nId'] for group in groups}) == len(groups)
    audit = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['npc_drop_client']
    assert [group['m_nId'] for group in groups] == audit['ids']
    by_id = {group['m_nId']:group for group in groups}
    counts = dict(nodes=0,scalar_fields=0,activity_array_lengths=0,nested_array_lengths=0)
    for old in audit['matches']:
        compare_snapshot(by_id[old['id']],old,'group',counts)
    target = next(group for group in groups if group['m_nId'] == 401)
    (HERE/'NpcDropTableClient_Retail_rows.json').write_text(json.dumps(groups,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (HERE/'pool401_decoded.json').write_text(json.dumps(target,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    report = dict(schema='original-npc-drop-client-decoding-progress-v1',logical_path=NAME,name_hash=hex(path_hash(NAME)),
        offset=offsets[0],groups=len(groups),all_runtime_group_ids_equal=True,read_to_eof=True,gameobj_flags=flags,
        original_snapshot_pools=len(audit['matches']),snapshot_comparisons=counts,
        iv=iv.decode(),iv_method='从已知两次QName前缀推得，26包相同；尚未独立复算类型散列。',
        signature_status='384字节签名边界，尚未独立公钥验签',runtime_enabled=False,
        compressed_sha256=hashlib.sha256(compressed).hexdigest(),plain_sha256=hashlib.sha256(plain).hexdigest(),
        decoded_rows_sha256=hashlib.sha256((HERE/'NpcDropTableClient_Retail_rows.json').read_bytes()).hexdigest(),
        pool401_sha256=hashlib.sha256((HERE/'pool401_decoded.json').read_bytes()).hexdigest(),
        source_hashes={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in
                      [Path(__file__),HERE/'schema_native.txt',ROOT/'static/mall/original_resource_audit_20261111.json',
                       ROOT/'static/mall/decode_common_reward_ptt_20261112.py']})
    (HERE/'decoding_progress.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(groups=len(groups),pool401_parcels=len(target['m_vecNpcDropParcels']),read_to_eof=True,
                         snapshot_comparisons=counts)))


if __name__ == '__main__':
    main()
