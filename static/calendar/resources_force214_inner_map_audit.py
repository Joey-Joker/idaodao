"""核对已按精确Cache路径提取的214内场，不访问游戏或存档。"""
from pathlib import Path
import collections
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(HERE.parent / 'dungeons'))
from build_all_map_asset_bindings import original_path_hash
from extract_single_longshoushan import xml

MEMBERS = {
    'DesignerStats': 96744619,
    'MonsterPointConfig': 96581323,
    'EntityPointConfig': 34192014,
    'AreaCfg': 176399759,
    'SeqPathFlock': 78111188,
    'SeqPathPoint': 78146882,
    'MonsterFlockConfig': 40035434,
    'EntityFlockConfig': 307799161,
}


def source(path):
    raw = path.read_bytes()
    return dict(file=str(path.relative_to(BASE)).replace('\\', '/'),
                bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def main():
    package = ROOT / 'Cache/otherbin.sfc'
    with package.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 244186)
        index = stream.read(244186 * 12)
    assert hashlib.sha256(index).hexdigest() == '2db0930785527d863638f8b59db47de7561002cb669eac2c55b95a5854e74ca4'
    keys = dict(struct.iter_unpack('<QI', index))
    members, trees = [], {}
    for name, offset in MEMBERS.items():
        original = f'Data\\Server\\level_001JH\\planes_500412\\{name}.xml'
        key = original_path_hash(original)
        assert keys[key] == offset
        path = HERE / f'resources_force214_{name}_{offset + 4}.bin'
        trees[name] = xml(path.read_bytes())
        members.append(dict(original_path=original, path_hash=f'{key:016x}',
                            archive_offset=offset, frame=offset + 4, **source(path)))
    points = {name: [dict(node.attrib) for node in trees[name].iter('PointCfg') if node.get('TypeId')]
              for name in ('MonsterPointConfig', 'EntityPointConfig')}
    areas = [dict(node.attrib) for node in trees['AreaCfg'].iter('m_vecArea') if node.get('AreaID')]
    path_points = [dict(node.attrib) for node in trees['SeqPathPoint'].iter('m_vecPoint') if node.get('FlockID')]
    path_groups = [dict(node.attrib) for node in trees['SeqPathFlock'].iter('m_vecFlock') if node.get('ID')]
    flocks = {name: [dict(node.attrib) for node in trees[name].iter('FlockCfg') if node.get('ID')]
              for name in ('MonsterFlockConfig', 'EntityFlockConfig')}
    designer = [dict(node.attrib) for node in trees['DesignerStats'].iter('DesignerItem')]
    assert len(designer) == 114 and len(points['MonsterPointConfig']) == 49 and len(points['EntityPointConfig']) == 35
    assert len(areas) == 2 and len(path_points) == 28 and len(path_groups) == 14
    assert len(flocks['MonsterFlockConfig']) == 4 and len(flocks['EntityFlockConfig']) == 5
    lookup = {(node['ObjectType'], node['InstanceID']): node for node in designer}
    assert len(lookup) == len(designer)
    joined = []
    for kind, rows in [('MonsterPoint', points['MonsterPointConfig']), ('EntityPoint', points['EntityPointConfig']),
                       ('Area', areas), ('PathPoint', path_points)]:
        for row in rows:
            original = lookup[(kind, row['InstanceID'])]
            assert (row['PosX'], row['PosY']) == (original['PosX'], original['PosY'])
            if 'TypeId' in row:
                assert row['TypeId'] == original['NPCID']
            joined.append(dict(kind=kind, instance_id=int(row['InstanceID']), original_map_id=original['MapID']))
    assert len(joined) == 114
    assert {row['PlaneID'] for rows in [path_groups, *flocks.values()] for row in rows} == {'500412'}
    for point_name, flock_name in [('MonsterPointConfig', 'MonsterFlockConfig'), ('EntityPointConfig', 'EntityFlockConfig')]:
        assert {r['FlockID'] for r in points[point_name]} - {'0'} <= {r['ID'] for r in flocks[flock_name]}
    assert {r['PathID'] for r in points['MonsterPointConfig']} - {'0'} == {r['ID'] for r in path_groups}
    assert {r['FlockID'] for r in path_points} == {r['ID'] for r in path_groups}
    npc_definitions = []
    for template in (31120069, 31120070, 31120071):
        path, = HERE.glob(f'resources_force214_npc{template}_*.xml')
        node = xml(path.read_bytes())
        assert node.get('dwNpcID') == str(template) and node.get('bFighting') == '1'
        npc_definitions.append(dict(source=source(path), original_tablebin_offset=int(path.stem.rsplit('_', 1)[1]),
                                    raw=dict(node.attrib), spell_ids=[int(r.get('v')) for r in node.findall('./astFightSpellArray/astFightSpellArray')],
                                    events=[dict(tag=r.tag, attributes=dict(r.attrib)) for r in node if 'Event' in r.tag]))
    contract = json.loads((HERE / 'resources_force214_transfer_contract.json').read_text('utf-8'))
    summary = dict(entity_points=35, herb_corpse_points=3, salt_points=32, combat_npc_candidate_points=49,
                   npc_templates=dict(collections.Counter(r['TypeId'] for r in points['MonsterPointConfig'])),
                   designer_joins=114, areas=2, path_groups=14, path_points=28, npc_flocks=4, entity_flocks=5)
    out = dict(schema='original-force214-inner-map-static-audit-v1',
               scope='Exact known package path hashes and selected original NPC XML offsets only; no archive-content scan, process/UI/save access or business edits.',
               decision='Recovered the original plane500412 source bundle and all target/NPC/entity/area/path placements. Its original PlaneID association is explicit in23 group rows, and PlaneTable maps500412 to10212. The actual MapConfig10212 root/subdir row and client terrain loading remain unverified.',
               task_id=214, plane_id=500412, map_id=10212,
               original_plane=contract['original_plane'], original_entry_transfer=contract['original_entry_transfer'],
               summary=summary, exact_package_members=members,
               archive_index=dict(file='Cache/otherbin.sfc', entries=244186, index_sha256=hashlib.sha256(index).hexdigest()),
               binding_evidence=dict(root='level_001JH', subdir='planes_500412',
                                     package_path_hash_matches=8, explicit_PlaneID_rows=23,
                                     original_group_PlaneID=500412, original_PlaneTable_mapID=10212,
                                     designer_map_id_values=sorted({r['MapID'] for r in designer}),
                                     caution='Designer MapID10001 is retained original authoring data; do not overwrite it or use it alone as proof of runtime map10212. Group PlaneID plus original PlaneTable independently establish source-bundle association, not full native MapConfig loading.'),
               points=points, areas=areas, path_groups=path_groups, path_points=path_points,
               npc_flocks=flocks['MonsterFlockConfig'], entity_flocks=flocks['EntityFlockConfig'],
               designer=designer, designer_crosscheck=joined, npc_definitions=npc_definitions,
               entity_goal_definitions=contract['entities'],
               spawn_policy_boundary='Points are candidates. NPC and salt flocks use E_FCT_RATIO_RESPLENISH and explicit parameters; no original replenish/selection executor is recovered here. Do not equate49NPC/32salt candidates with simultaneous spawn counts or invent random sampling.',
               combat_boundary='Three original NPCs are fighting1, levels85, spell IDs1601/3051/1122. Raw HP/attack/AdjustAttr preserved. Existing wolf209 tool-schema proof says AdjustAttr is automatic-fill input; effective combat attributes and skill runtime semantics are not newly established by this extraction.',
               bounded_search=dict(saved_MapConfig_snapshots='10/84 selected rows omit10212; not an all-table absence result.',
                                   existing_original_table_inventory='resource_tables.json inventory has no MapConfigTable source.',
                                   original_tablebin_exact_queries={'<MapConfigTable>': -1, 'm_dwMapId="10212"': -1},
                                   exact_otherbin_keys_absent=['Data\\Table\\MapConfig.xml', 'Data\\Table\\MapConfig.bin', 'Data\\Table\\MapConfig',
                                                             'Data\\Server\\level_001JH\\planes_500412\\MapScript.xml', 'Data\\Server\\level_001JH\\planes_500412\\RegionConfig.xml',
                                                             'Data\\Server\\level_001JH\\planes_500412\\MapEvent.xml', 'Data\\Server\\level_001JH\\planes_500412\\EventConfig.xml'],
                                   meaning='Only these exact saved paths/queries were exhausted; other carriers or extensions were not enumerated.'),
               unresolved=['Native MapConfig10212 row and original client world/terrain asset load binding.',
                           'Transfer175 original Z/layer/heading absent; no inferred terrain value supplied.',
                           'Original NPC/Entity ratio replenishment/respawn and shared hate/path scheduling executor.',
                           'Effective NPC combat attributes/skills; source candidate placement is not working combat.',
                           'TransferActorExitPlane trailing zeros and exact return destination unchanged from prior contract.'],
               sources=[source(HERE / 'resources_force214_transfer_contract.json'),
                        source(HERE.parent / 'dungeons/build_all_map_asset_bindings.py'),
                        source(HERE.parent / 'dungeons/map_config_scene_consumers_native.txt')])
    (HERE / 'resources_force214_inner_map_audit.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print('PASS', summary, 'all group/placement references resolved; no runtime loading claimed')


if __name__ == '__main__':
    main()
