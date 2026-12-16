"""Build focused, read-only original-source evidence for ActivityConfig 2854."""
import argparse
import hashlib
import importlib.util
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ROOT = PROJECT.parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))

from compression import zstd
from static.world_mobs.probe_original_sources import path_hash

TABLE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
TABLEBIN = ROOT / 'SFC/TableBin.sfc'
NEXT = HERE / 'next_public_sources.json'
CLIENT_EXE = ROOT / 'XVersion/WuXia_Client_dx12.exe'
CLIENT_DUMP = ROOT / 'analysis/protect/out/client_text_nr2.bin'
CLIENT_MAP = CLIENT_DUMP.with_suffix('.map.json')
CACHE_NAMES = [f'tables_ActivityConfigTable_{i}.xml' for i in range(4)]
OUTPUT = HERE / 'activity2854_evidence.json'
NATIVE = None


def native():
    global NATIVE
    if NATIVE is None:
        spec = importlib.util.spec_from_file_location(
            'activity2854_native', PROJECT / 'static/current_listen_static.py')
        NATIVE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(NATIVE)
    return NATIVE


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def file_identity(path):
    with Path(path).open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=Path(path).as_posix(), size=Path(path).stat().st_size,
                sha256=digest)


def parse_xml_row(raw, item_id='2854'):
    clean = re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw)
    tree = ET.fromstring(clean)
    return [dict(attributes=dict(node.attrib), xml=ET.tostring(node, encoding='unicode'))
            for node in tree.iter('m_Items') if node.get('ID') == item_id]


def parse_date_arrays(row_bytes):
    clean = re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', row_bytes)
    root = ET.fromstring(clean)
    arrays = {}
    for name in ('StartTimeArray', 'EndTimeArray'):
        node = root.find(name)
        values = [int(item.attrib['v']) for item in node.findall(name)]
        count = int(node.attrib['ArrayCount'])
        if count != len(values):
            raise ValueError(f'{name} ArrayCount={count} but contains {len(values)} values')
        arrays[name] = dict(array_count=count, values=values)
    return arrays


def archive_table(path, archive, index):
    key = path_hash(path)
    offset = index[key]
    with archive.open('rb') as stream:
        stream.seek(offset)
        compressed_size, = struct.unpack('<I', stream.read(4))
        compressed = stream.read(compressed_size)
    decoded = zstd.decompress(compressed)
    marker = b'<m_Items ID="2854" '
    row_start = decoded.find(marker)
    if row_start < 0:
        raise ValueError(f'2854 not found in selected original resource: {path}')
    row_end = decoded.find(b'</m_Items>', row_start) + len(b'</m_Items>')
    row = decoded[row_start:row_end]
    return dict(path=path, path_hash=f'{key:016x}', archive_offset=offset,
                compressed_bytes=compressed_size, decoded_bytes=len(decoded),
                decoded_sha256=sha256(decoded), row_offset=row_start,
                row_length=len(row), row_sha256=sha256(row), row_bytes=row.hex())


def evidence_range(identifier, address, size, description, decode=True):
    n = native()
    raw = n.rd(address, size)
    if len(raw) != size:
        raise ValueError(f'incomplete native evidence range {address:#x}+{size:#x}')
    for region in n.MAP['regions']:
        if region['va'] <= address and address + size <= region['va'] + region['size']:
            source = 'historical_client_text'
            source_offset = region['off'] + address - region['va']
            source_path = n.DUMP_PATH
            break
    else:
        source = 'current_disk_client'
        source_offset = n.PE.get_offset_from_rva(address - n.IB)
        source_path = n.EXE_PATH
    result = dict(id=identifier, source=source, source_path=source_path.as_posix(),
                  source_offset=source_offset, va=hex(address), size=size,
                  sha256=sha256(raw), description=description, bytes=raw.hex())
    if decode:
        result['instructions'] = [dict(
            va=hex(ins.address), bytes=ins.bytes.hex(),
            instruction=ins.mnemonic + (' ' + ins.op_str if ins.op_str else ''))
            for ins in n.MD.disasm(raw, address)]
    return result


def collect_evidence():
    prior_raw = NEXT.read_bytes()
    prior = json.loads(prior_raw)
    activity_sources = [row for row in prior['activities']
                        if row['attributes']['ID'] == '2854']
    if len(activity_sources) != 2:
        raise ValueError('expected exactly two source slices for ActivityConfig 2854')

    table_rows = []
    with TABLE.open('rb') as stream:
        for source in activity_sources:
            offset, length = source['offset'], source['length']
            stream.seek(offset)
            raw = stream.read(length)
            if sha256(raw) != source['sha256'] or raw.decode('utf-8') != source['xml']:
                raise ValueError(f"tablebin source slice mismatch at {offset}")
            date_arrays = parse_date_arrays(raw)
            for field, array_name in (('StartTime', 'StartTimeArray'),
                                      ('EndTime', 'EndTimeArray')):
                if [int(value) for value in source['attributes'][field].split(';')] != date_arrays[array_name]['values']:
                    raise ValueError(f'{field} attribute differs from {array_name} source values')
            table_rows.append(dict(offset=offset, length=length,
                                   sha256=sha256(raw), bytes=raw.hex(),
                                   attributes=source['attributes'],
                                   date_arrays=date_arrays))

    quest = next(row for row in prior['quests'] if row['quest'] == 41605)
    with TABLE.open('rb') as stream:
        stream.seek(quest['offset'])
        quest_raw = stream.read(quest['length'])
    if sha256(quest_raw) != quest['sha256']:
        raise ValueError('41605 source slice no longer matches its evidence manifest')
    request = quest['requests'][0]
    if (request['enumGoal'], int(request['dwGoalParam1'])) != ('QRT_ACTIVITY_START', 2854):
        raise ValueError('41605 activity goal signature changed')

    archive = TABLEBIN
    with archive.open('rb') as stream:
        magic, version, count = struct.unpack('<III', stream.read(12))
        if (magic, version) != (0x1a434653, 4):
            raise ValueError('unexpected TableBin SFC header')
        index_raw = stream.read(count * 12)
        if len(index_raw) != count * 12:
            raise ValueError('truncated TableBin SFC path index')
        index = dict(struct.iter_unpack('<QI', index_raw))
    normal_path = r'Data\Table\ActivityConfig\ActivityConfigTable.xml'
    test_path = r'Data\Table\Contest_Test\ActivityConfigTable.xml'
    archive_rows = [archive_table(normal_path, archive, index),
                    archive_table(test_path, archive, index)]
    if [row['row_sha256'] for row in archive_rows] != [row['sha256'] for row in table_rows]:
        raise ValueError('original TableBin rows do not match the retained tablebin slices')

    caches = []
    for name in CACHE_NAMES:
        path = PROJECT / 'static/calendar' / name
        raw = path.read_bytes()
        matches = parse_xml_row(raw)
        caches.append(dict(path=path.as_posix(), bytes=len(raw), sha256=sha256(raw),
                           matching_row_count=len(matches),
                           matching_rows=[dict(attributes=row['attributes'],
                                               row_sha256=sha256(row['xml'].encode('utf-8')))
                                          for row in matches]))

    addendum_path = PROJECT / 'static/calendar/resources_force_disabled_schedule_addendum.json'
    addendum_raw = addendum_path.read_bytes()
    addendum = json.loads(addendum_raw)
    evidence_ranges = [
        evidence_range('load_formal_and_test_tables', 0x1ca7bc8, 0x5b,
                       'Resource identities Data.Table.ActivityConfig.ActivityConfigTable and Data.Table.Contest_Test.ActivityConfigTable; assigned to distinct table slots.'),
        evidence_range('formal_and_test_member_offsets', 0x1cc390f, 0x50,
                       'm_pActivityConfigTable property offset in the client table holder.'),
        evidence_range('test_member_offset', 0x1cc39d3, 0x50,
                       'm_pActivityConfigTableTest property offset in the client table holder.'),
        evidence_range('table_variant_selector', 0x1e6a761, 0x60,
                       'A client flag chooses the test-table slot or the formal-table slot before iterating rows.'),
        evidence_range('formal_table_identity_parser', 0x1fb65ca, 0x55,
                       'ActivityConfigTable and nested m_Items row deserialization.'),
        evidence_range('activity_type_and_date_array_fields', 0x1fb6846, 0x205,
                       'Deserializer reads Type, StartTimeArray and EndTimeArray with their fixed array-member offsets.'),
        evidence_range('date_array_projection', 0x1e6a111, 0x10e,
                       'Native date conversion reads array item offsets 0, 0x10, 0x20, 0x40, 0x50, and conditionally 0x60; it does not read 0x30.'),
        evidence_range('activity_goal_enum_registration', 0x4d2769e, 0x33,
                       'Registers QRT_ACTIVITY_START with numeric goal value 0x84.'),
        evidence_range('single_activity_id_condition', 0x2172fb0, 0xbd,
                       'One integer condition parameter is converted, passed as the activity ID to the runtime IsActivityOpen predicate, and returned as a boolean result.'),
        evidence_range('runtime_is_activity_open', 0x2f7c5e0, 0xb0,
                       'Looks up an activity runtime record and compares adjusted current time against inclusive start/end integer bounds.'),
    ]

    n = native()
    sources = dict(
        prior_public_sources=dict(path=NEXT.as_posix(), bytes=len(prior_raw),
                                  sha256=sha256(prior_raw)),
        original_tablebin=dict(path=TABLE.as_posix(), size=TABLE.stat().st_size,
                               hash_scope='Exact retained row slices are hashed below; the 2.5 GB concatenated file is not rehashed.'),
        tablebin_sfc=file_identity(TABLEBIN),
        tablebin_sfc_index=dict(entries=count, sha256=sha256(index_raw)),
        current_disk_client=file_identity(CLIENT_EXE),
        historical_client_text=file_identity(CLIENT_DUMP),
        historical_client_map=file_identity(CLIENT_MAP),
        unrelated_force_addendum=dict(path=addendum_path.as_posix(),
                                      bytes=len(addendum_raw), sha256=sha256(addendum_raw),
                                      scope=addendum.get('scope'),
                                      disabled_task_ids=[int(task_id) for task_id in addendum.get('disabled_tasks', {})],
                                      relevance='This addendum is about ForceTaskTable distribution; it does not provide ActivityConfig 2854 open-state or date-parser evidence.'))

    date_variants = []
    for index, row in enumerate(table_rows):
        attrs = row['attributes']
        start = row['date_arrays']['StartTimeArray']['values']
        end = row['date_arrays']['EndTimeArray']['values']
        start_date = tuple(start[:3])
        end_date = tuple(end[:3])
        reference_date = (2026, 11, 25)
        date_variants.append(dict(
            source_row_sha256=row['sha256'],
            start_time_source=attrs['StartTime'], end_time_source=attrs['EndTime'],
            source_arrays=row['date_arrays'],
            native_projection=dict(
                field_order='Start/End array positions are 1-based in this description.',
                year=start[0], month=start[1], day=start[2],
                ignored_position_4=start[3], hour=start[4], minute=start[5],
                second=start[6] if len(start) >= 7 else 0,
                end=dict(year=end[0], month=end[1], day=end[2],
                         ignored_position_4=end[3], hour=end[4], minute=end[5],
                         second=end[6] if len(end) >= 7 else 0),
                component_date_comparison=dict(
                    reference_date='2026-11-25',
                    start_date_components_precede_reference_date=start_date < reference_date,
                    end_date_components_follow_reference_date=end_date > reference_date,
                    effective_timestamp_conversion_resolved=False)),
            carrier=archive_rows[index]))

    output = dict(
        schema='wanxiang-63-activity-2854-original-evidence', version=1,
        generated_on='2026-11-25', target=dict(quest_id=41605, title='天涯未远',
            predecessor=41604, successor=41701, goal_enum=request['enumGoal'],
            goal_enum_value=0x84, goal_activity_id=2854,
            goal_source_offset=quest['offset'], goal_source_length=quest['length'],
            goal_source_sha256=quest['sha256'], goal_source_excerpt=request),
        sources=sources,
        original_activity_rows=[dict(row=row, carrier=archive_rows[i])
                                for i, row in enumerate(table_rows)],
        retained_cache_rows=caches,
        date_variants=date_variants,
        table_loading=dict(
            formal_original_path=normal_path,
            test_original_path=test_path,
            loader_evidence='The native loader constructs both named original resources into separate table slots. The client selection excerpt selects the test slot when its flag is set and the formal slot otherwise; the observed flag value for the live session was not captured.',
            formal_slot_offset=0xd58, test_slot_offset=0xd60,
            selector_flag_storage='byte at *(pointer stored in 0x67f0dc8) + 0x29',
            selector_flag_true='test table',
            selector_flag_false='formal table'),
        date_array_parser=dict(
            native_evidence_ids=['activity_type_and_date_array_fields', 'date_array_projection'],
            serialized_array_contract='Each original ActivityConfig row stores StartTimeArray and EndTimeArray as nested v items; ArrayCount equals the observed item count. Both original 2854 rows have StartTimeArray count 7 and EndTimeArray count 6.',
            exact_projection={
                'array_position_1': 'year; converted to tm_year = value - 1900',
                'array_position_2': 'month; converted to zero-based tm_mon = value - 1',
                'array_position_3': 'day of month; copied to tm_mday',
                'array_position_4': 'not read by this native conversion routine; semantic label beyond that is unknown',
                'array_position_5': 'hour; copied to tm_hour',
                'array_position_6': 'minute; copied to tm_min',
                'array_position_7': 'second when the array count is at least 7; otherwise tm_sec is set to 0'},
            conversion_boundary='The native routine passes the resulting tm-like fields to an indirect conversion slot and subtracts 0x7080 (28800) from its return. The indirect slot identity and timezone contract are not established by the available static import map.'),
        activity_start_semantics=dict(
            direct_native_observation='The goal-shaped one-integer condition body passes its integer argument to the client runtime IsActivityOpen(id) routine. That routine finds an ID-keyed runtime interval, obtains adjusted current time (local time source plus manager offset), and returns true exactly when start <= now <= end; missing records and times outside the closed interval return false.',
            predicate_address='0x2f7c5e0', parameter_activity_id=2854,
            runtime_interval_fields={'start': 'record + 0x24', 'end': 'record + 0x28'},
            current_time_adjustment='manager field +0xf8 plus the returned time-source value',
            static_date_arrays_are_not_the_predicate_input=True,
            enum_binding_boundary='QRT_ACTIVITY_START is registered as enum 0x84; the one-integer body and IsActivityOpen call are present. The native registration-to-handler dispatch table was not recovered, so the association between that body and enum 0x84 remains an explicit static-linkage inference.',
            state_source_boundary='The producer and current contents of the runtime interval record for ID 2854 are not present in the retained artifacts. The task goal cannot be marked true from ActivityConfig dates alone.'),
        evidence_ranges=evidence_ranges,
        conclusion=dict(
            implementation_contract='Evaluate QRT_ACTIVITY_START by the authoritative runtime activity-open state for activity ID 2854. The client predicate is an ID-keyed runtime interval check using a closed interval. Keep the goal unresolved unless the runtime record or a server-authoritative open-state result is available.',
            current_date='2026-11-25',
            configured_start_date_components_precede_current_date=True,
            configured_end_date_components_follow_current_date=True,
            effective_timestamp_conversion_resolved=False,
            can_prove_goal_true_from_available_evidence=False,
            precise_missing_evidence=['Live selector flag value for formal versus Contest_Test table.',
                                      'Runtime interval record for activity ID 2854 (or its authoritative server response) at evaluation time.',
                                      'Exact native dispatch-table edge binding enum 0x84 to the recovered one-integer predicate body.']),
        verification_history=[
            'Initial focused build compared the retained request parameter as an integer; its JSON representation is a string. The source value was normalized numerically and then checked against the exact quest-row slice.',
            'The installed compression.zstd API exposes module-level decompress rather than ZstdDecompressor.decompress(max_output_size=...). The first archive read stopped on that unsupported keyword; the extractor now uses the repository’s established zstd.decompress helper.',
            'The force addendum stores disabled task rows in an ID-keyed object. Its task IDs are now read from object keys rather than treated as row dictionaries.',
        ],
        investigation_boundaries=[
            'No game process, UI, save, or server session was read or changed; no restart or live gameplay test was performed.',
            'Static native evidence came from the saved client-text dump and the current executable; the dump is historical and is not claimed byte-identical to a live process.',
            'The connected REA native provider was unavailable in this session; the investigation used the existing read-only PE/Capstone helper and retained original bytes.',
            'Indirect date-conversion callback names were not resolved; position 4 is reported only as unused by the observed conversion routine, not assigned a weekday or other label.'])
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    evidence = collect_evidence()
    if not args.verify_only:
        OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n',
                          encoding='utf-8')
    print(json.dumps(dict(output=OUTPUT.as_posix(),
                          can_prove_goal_true=evidence['conclusion']['can_prove_goal_true_from_available_evidence'],
                          source_variants=len(evidence['original_activity_rows']),
                          exact_native_ranges=len(evidence['evidence_ranges'])),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
