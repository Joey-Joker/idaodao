"""整理原名望资源与wire证据，不包含未恢复的服务端发奖算法。"""
from pathlib import Path
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
from resources_verify_jhfame import FIELDS

OFFSETS = {
    'FameResetTable': 11759247,
    'FameSpeedExpTable': 602726036,
    'FameLevelTable': 632404974,
    'FameExpTable': 780170194,
    'FameDiffValueFactorTable': 1140299918,
    'RenownBaseValueFactorTable': 1263094424,
    'RenownRankingTable': 1513121343,
    'RenownBaseValueTable': 1806472002,
}


def typed(value):
    if re.fullmatch(r'-?\d+', value):
        return int(value)
    if re.fullmatch(r'-?\d+\.\d+', value):
        return float(value)
    return value


def main():
    tables = {}
    for name, offset in OFFSETS.items():
        path = HERE / ('tables_jhfame_' + name + '.xml')
        raw = path.read_bytes()
        obj = ET.fromstring(raw.decode('utf-8').replace('[XlsProp]', 'XlsProp'))
        rows = [dict(node.attrib) for node in obj.iter()
                if node.tag.startswith('m_') and 'IsStaticArray' not in node.attrib]
        tables[name] = {
            'path': str(path.relative_to(ROOT)),
            'sha256': hashlib.sha256(raw).hexdigest(),
            'source': 'analysis/server_build/out/tablebin_decomp.bin',
            'source_newobj_offset': offset,
            'obj_name': obj.attrib['ObjName'],
            'rows': [{key: typed(value) for key, value in row.items()} for row in rows],
            'raw_rows': rows,
        }
    manager_offsets = [0x44, 0x48, 0x4c, 0x50, 0x10, 0x14,
                       None, 0x1c, 0x20, None, 0x18, 0x3c, 0x40]
    fields = [{'name': n, 'body_offset': o, 'size': s,
               'wire_type': 'u8' if s == 1 else 'u32be',
               'manager_offset': manager_offsets[i]}
              for i, (n, o, s) in enumerate(FIELDS)]
    evidence_paths = [
        'resources_jhfame_type8_code.txt',
        'resources_jhfame_type8_labels.json',
        'resources_jhfame_getter_code.txt',
        'resources_jhfame_handler_full.txt',
        'resources_jhfame_sync_codec.txt',
        'resources_jhfame_sync_verification.json',
        'resources_verify_jhfame.py',
    ]
    contract = {
        'schema': 'original-jhfame-mingwang-contract-v1',
        'reward': {
            'quest_field': 'nJHFameReward', 'quest_native_offset': 0x18c,
            'common_reward_type': 8, 'enum': 'CONT_SLOT_MINGWANG',
            'label': '名望', 'personal_balance_field': 'dwFame_cur_value',
            'producer': '0x245197A..0x245199B',
            'exclusion': 'nGangReward +0x184 produces CommonReward16 帮派贡献; it is a different reward.',
        },
        'sync': {
            'mid': 0x48a9, 'name': 'RENOWN_MSGID_SYNC_INFO_RSP',
            'body_bytes': 49, 'body_struct_pack': '>9IB3I',
            'decoder': '0x3C47620', 'encoder': '0x3C47510',
            'registration': '0x1D57CAB..0x1D57CBA',
            'handler': '0x1D21E70', 'consumer': '0x2B48D10',
            'manager_global': '0x67F0A30', 'fields': fields,
            'wrapper_note': '49 bytes is the generated RENOWN actor-sync payload; normal native packet framing is separate. Handler packet+4 skips the native union selector, not a field in this payload.',
            'consumer_effects': [
                '2B48D43..2B48EF8 compares current fame and raises UI_GENERAL_RENOWN_VALUE_ADD/DEL for signed difference after initial cache.',
                '2B48EF8..2B48F38 stores current/period fame and prestige/level/exp fields.',
                '2B48F50 calls 2B489E0: OnGrowFame, OnGrowFameLevel, EVENT_RENOWN_INFO_UPDATE.',
                'bFame_exceed_daily_limit == 1 produces UI_RENOWN_GAIN_REACH_LIMIT.',
            ],
        },
        'ui': {'getter': 'GetMingWangInfoData', 'binding': '0x6420690',
               'function': '0x2B4C6D0', 'manager_data': 'manager+8'},
        'tables': tables,
        'implementation_contract': {
            'supported': 'Persist personal name-value independently and synchronize actual dwFame_cur_value through 48A9. Preserve all other existing fields of the same sync.',
            'not_equivalent_to': ['Force 1/2/3 points', '帮派贡献 type16', '帮派资金 type41', '个人银两/碎银', '0F3D 活跃'],
            'server_rules_not_recovered': [
                'Whether Quest nJHFameReward increments only current fame or also period fame / fame exp.',
                'How a server applies daily cap, period rollover, ranking, maintenance and title/level changes for a Quest reward.',
                'The initial authoritative full Renown sync state for this offline role.',
            ],
            'level_note': 'FameLevelTable has levels1..16, weekly rank fields on14..16 and maintenance factors. A field named need350 alone does not establish automatic level from a +400 Quest reward. 2B4B130 is client display calculation from already supplied level and current fame, not a server award consumer.',
        },
        'evidence': [{'path': str((HERE / name).relative_to(ROOT)),
                      'sha256': hashlib.sha256((HERE / name).read_bytes()).hexdigest()}
                     for name in evidence_paths],
        'scope': 'Read saved native code and original table stream only; no process, UI, user-save or shared-source writes.',
    }
    out = HERE / 'resources_jhfame_contract.json'
    out.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('名望contract已生成：8原表，13同步字段，levels=%d' % len(tables['FameLevelTable']['rows']))


if __name__ == '__main__':
    main()
