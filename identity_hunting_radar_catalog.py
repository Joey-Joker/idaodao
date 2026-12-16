"""Pinned original radar definition validation. No process or gameplay APIs."""
import copy
import hashlib
import json
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE / 'static/identity/hunting_radar_behavior_catalog.json'
SOURCES = {
    'static/identity/activity_resources_20261101_151239.json':
        '4405af7e879461764e5fe7bc7f72e2f11a64d54765e3c426e6eca398e2fedd3e',
    'static/identity/activity_resources_20261101_150849.json':
        'a10d62f65dd9edf759c7528fe37e702c4a071aa18323cd3f0e55cb4750c0de9c',
    'static/identity/activity_resources_20261101_142136.json':
        '38b226ed1738f1b155e98235668fc21f9786027d560e40b34ae8d4599df15cb5',
    'static/identity/skill_resources_20261101_074707.json':
        '41f9460c09b2ed39ca1ae15d446e6057dd4084527bb3bb8f5b439cdedcbacdda',
    'static/identity/resource_tables/Anonymous.IdentityTalentTable_1575789174.xml':
        '645baebf6ec23f5bbb3aaea7a23232abaaffae67b3defa87e57be736ce1a16ee',
}


def validate_catalog(catalog, source_bytes):
    """Validate recorded original sources and return an independent definition.

    The authority flag means this definition is proven. It does not authorize
    any player to cast, skip cooldown, receive a talent, or use Radar_All.
    """
    def require(condition, label):
        if not condition:
            raise ValueError('hunter radar catalog: ' + label)

    require(type(catalog) is dict and type(source_bytes) is dict, 'input types')
    for path, digest in SOURCES.items():
        require(type(source_bytes.get(path)) is bytes, 'source bytes ' + path)
        require(hashlib.sha256(source_bytes[path]).hexdigest() == digest,
                'source SHA ' + path)
    c = catalog
    require(c.get('schema') == 'original-hunter-radar-evidence-catalog-v2'
            and c.get('read_only_evidence') is True
            and c.get('native_radar_state_verified') is True
            and c.get('can_authorize_910033_behavior') is True, 'verified v2 definition')
    for record, keys in ((c['behavior'], ('id', 'element_count', 'hash_key', 'element_index')),
                         (c['buff'], ('id', 'group', 'definition_level', 'behavior_id', 'param', 'range_native_units')),
                         (c['skill'], ('id', 'buff_lifetime_ms', 'cost_mp', 'cooldown_ms', 'precast_notice_id'))):
        require(all(type(record[key]) is int for key in keys), 'integer metadata types')
    paths = list(SOURCES)
    for record, path, key in ((c['source'], paths[0], 'sha256'),
                              (c['historical_sources'][0], paths[1], 'sha256'),
                              (c['buff'], paths[2], 'source_sha256'),
                              (c['skill'], paths[3], 'source_sha256'),
                              (c['capability_index'], paths[4], 'sha256')):
        require(record.get('file', record.get('source')) == path
                and record.get(key) == SOURCES[path], 'catalog source binding')
    require(len(c['historical_sources']) == 1, 'history source count')
    current = json.loads(source_bytes[paths[0]])
    require(current['read_only'] is True and current['method'] == 'ReadProcessMemory'
            and current['request']['map_id'] == c['source']['map_id'] == 10011
            and current['session'] == c['source']['session']
            and current['exe_sha256'] == c['source']['exe_sha256'], 'owned capture scope')
    radar = current['snapshot']['hunting_radar']
    require(radar['schema'] == c['source']['reader_schema']
            == 'original-hunter-radar-behavior-v2' and radar['missing'] is False
            and radar['behavior_id'] == c['behavior']['id'] == 1113
            and radar['state_category'] == 44, 'actual1113 v2 scope')

    def raw(record, size):
        data = bytes.fromhex(record['raw'])
        require(len(data) == size and hashlib.sha256(data).hexdigest()
                == record['raw_sha256'], 'raw size/SHA')
        return data

    element = raw(radar['element'], 0x78)
    require(struct.unpack_from('<I', element, 0x20)[0] == 1113
            and radar['element']['index'] == c['behavior']['element_index'] == 51
            and radar['element_count'] == c['behavior']['element_count'] == 8958
            and radar['hash_chain'][0]['key'] == c['behavior']['hash_key'] == 1113
            and radar['element']['raw_sha256'] == c['behavior']['raw_sha256']
            and element[0x28:].split(b'\0', 1)[0].decode('utf8')
            == c['behavior']['name_from_element_ssostring'], 'element join')
    require(len(radar['cases']) == len(c['behavior']['cases']) == 1, 'unique case')
    case, definition = radar['cases'][0], c['behavior']['cases'][0]
    require(type(definition['sex']) is int, 'case sex type')
    case_raw = raw(case, 0xb0)
    require(case['sex'] == definition['sex'] == struct.unpack_from('<I', case_raw)[0] == 0
            and case['size_flags'] == list(case_raw[4:7]) == [1, 1, 1]
            and all(definition[key] is True for key in ('size_small', 'size_median', 'size_large'))
            and case['redo_add_when_add_layer_raw'] == case_raw[7] == 0
            and definition['redo_add_when_add_layer'] is False
            and case['raw_sha256'] == definition['raw_sha256'], 'sex/size/redo case')
    require(set(case['sections']) == {'add', 'persist', 'remove'}, 'all three phases')
    for phase in ('add', 'remove'):
        require(case['sections'][phase]['groups'] == []
                and case['sections'][phase]['meta_raw'] == ''
                and definition[phase] == {'pointer_count': 0, 'meta_count': 0}, 'empty ' + phase)
    section = case['sections']['persist']
    require(section['offset'] == 0x40 and section['meta_raw']
            == definition['persist']['meta_raw'] == '2c000100'
            and len(section['groups']) == 1
            and type(definition['persist']['pointer_count']) is int
            and type(definition['persist']['meta_count']) is int
            and definition['persist']['pointer_count'] == definition['persist']['meta_count'] == 1,
            'persist metadata')
    group = section['groups'][0]
    require(group['type'] == definition['persist']['category'] == 44
            and group['reserved'] == 0 and group['count'] == 1
            and len(group['pointers']) == len(group['states']) == 1, 'state category count')
    state = group['states'][0]
    raw(state, 0x28)
    require(state['state'] == definition['persist']['state'] == 'Radar'
            and state['recognized_radar_state'] is True
            and definition['persist']['radar_all'] is False
            and state['raw_sha256'] == definition['persist']['state_raw_sha256'], 'Radar not All')
    old = json.loads(source_bytes[paths[1]])['snapshot']['hunting_radar']
    require(old['schema'] == 'original-hunter-radar-behavior-v1'
            and old['element']['raw'] == radar['element']['raw']
            and old['cases'][0]['raw'] == case['raw'], 'same historical original case')

    rows = json.loads(source_bytes[paths[2]])['snapshot']['life_skill_effects']['extra_exact_buff_rows']
    matches = [row for row in rows if row['id'] == 100015]
    require(len(matches) == 1, 'exact Buff100015')
    buff = matches[0]
    buff_raw = raw(buff, 0xc0)
    require(struct.unpack_from('<I', buff_raw)[0] == c['buff']['id'] == 100015
            and struct.unpack_from('<I', buff_raw, 0x20)[0] == c['buff']['behavior_id'] == 1113
            and struct.unpack_from('<I', buff_raw, 0x70)[0] == c['buff']['group'] == 100015
            and struct.unpack_from('<i', buff_raw, 0xa8)[0]
            == c['buff']['param'] == c['buff']['range_native_units'] == 5000
            and c['buff']['definition_level'] == buff['level'] == 0
            and c['buff']['raw_sha256'] == buff['raw_sha256']
            and c['buff']['name'] == buff['name']
            and c['buff']['description'] == buff['description'], 'original Buff/range join')
    require(len(buff['functions']) == 9 and all(item['pointer'] == '0x0'
            and item['frames'] == [] for item in buff['functions'].values()), 'empty Buff callbacks')
    rows = json.loads(source_bytes[paths[3]])['snapshot']['rows']
    matches = [row for row in rows if row['id'] == 910033]
    require(len(matches) == 1, 'exact Skill910033')
    skill = matches[0]
    skill_raw = raw(skill, 0x1a4)
    require(c['skill']['id'] == skill['id'] == skill['group_at8'] == 910033
            and c['skill']['raw_sha256'] == skill['raw_sha256']
            and struct.unpack_from('<I', skill_raw, 0xf4)[0] == c['skill']['cost_mp'] == 0
            and struct.unpack_from('<f', skill_raw, 0x12c)[0]
            == c['skill']['cooldown_ms'] == 3600000, 'skill raw metadata')
    frames = skill['functions']['Logic']['frames']
    require(len(frames) == 1 and frames[0]['conditions'] == []
            and len(frames[0]['operations']) == 1, 'original skill Logic shape')
    operation = frames[0]['operations'][0]
    arguments = [arg['value'] for arg in operation['arguments']]
    require(operation['operation_name'] == c['skill']['logic_operation'] == 'AddBuff'
            and arguments == c['skill']['logic_arguments']
            == ['EventSource', 'EventSource', '100015', '600000', '1', '0', '1', 'None']
            and c['skill']['buff_lifetime_ms'] == 600000, 'original AddBuff arguments')
    precast = skill['functions']['PreCast']['frames']
    require(len(precast) == 1 and precast[0]['conditions'] == []
            and len(precast[0]['operations']) == 1
            and precast[0]['operations'][0]['operation_name'] == 'ErrorMsg'
            and [arg['value'] for arg in precast[0]['operations'][0]['arguments']] == ['9008']
            and c['skill']['precast_notice_id'] == 9008, 'original notice metadata')
    require(c['capability_index']['c63_override'] is False
            and c['capability_index']['runtime_categories'] == {'42': [0, 2, 3], '43': [1]},
            'native capability policy')
    table = ET.fromstring(source_bytes[paths[4]].replace(b'[XlsProp]', b'XlsProp'))
    for index, name, talent, row_id in ((42, 'ITAE_HUNTING_ERCHONG', 17, 6047),
                                      (43, 'ITAE_HUNTING_MUMING', 30, 6096)):
        found = [dict(row.attrib) for row in table.iter('m_Items')
                 if name in (row.get('enAttrEffect1'), row.get('enAttrEffect2'))]
        require(len(found) == 1, 'unique capability source')
        original = found[0]
        expected = dict(name=name, identity_id=7, talent_id=talent,
                        required_level=1, original_row_id=row_id)
        require(c['capability_index'][str(index)] == expected
                and original['enIdentityType'] == 'IDENTITY_TYPE_LIE_HU'
                and int(original['iTalentID']) == talent
                and int(original['iTalentLevel']) == 1 and int(original['iID']) == row_id,
                'learned talent capability join')
    return copy.deepcopy(c)


def load_catalog():
    return validate_catalog(json.loads(CATALOG.read_text(encoding='utf-8')),
                            {path: (HERE / path).read_bytes() for path in SOURCES})


def case_applies(native_sex, native_size):
    """Verified default sex0 case/all three sizes, not a role-gender conversion."""
    if (type(native_sex) is not int or not 0 <= native_sex < 2**32
            or type(native_size) is not int or native_size not in (0, 1, 2)):
        raise ValueError('native radar sex/size domain')
    return True
