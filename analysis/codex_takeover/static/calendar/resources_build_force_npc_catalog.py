"""封存普通势力任务NPC的原地图点、怪群及任务引用；不生成运行时NPC。"""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
WANTED = {10001: (10101037, 31120000, 31120064, 31120020), 10002: (31120132, 31120199, 31120178, 31120129, 31120130, 31120187, 31120159, 31120160, 2430018, 2430020, 2430022, 31120220, 31120164, 31120158, 31120133, 31120134, 31120123),
          10011: (31120139, 31120140, 31120143, 31120138, 31120168, 2430023, 2430019, 2430021, 31120166, 31120193, 31120194, 31120221, 10105911,
                  31120200, 31120201, 31120202, 31120203, 31120204, 31120205)}


def main():
    inventory = json.loads((STATIC / 'world_mobs/source_inventory.json').read_text('utf-8'))
    bindings = json.loads((STATIC / 'dungeons/all_map_asset_bindings.json').read_text('utf-8'))
    extras = json.loads((HERE / 'resources_force_npc_extra_sources.json').read_text('utf-8'))
    tasks = json.loads((HERE / 'resources_force_minimal_contract.json').read_text('utf-8'))
    metadata = json.loads((HERE / 'resources_npc_metadata_catalog.json').read_text('utf-8'))
    maps = {}
    checks = []
    for mid, ids in WANTED.items():
        binding, = [r for r in bindings['rows'] if r['map_id'] == mid]
        assert binding['status'] == 'exact_original_path_hash_match'
        point_source, = [r for r in inventory['rows'] if r['map_id'] == mid and r['name'] == 'MonsterPointConfig.xml']
        designer_source, = [r for r in inventory['rows'] if r['map_id'] == mid and r['name'] == 'DesignerStats.xml']
        parsed = {}
        for name, source in [('point', point_source), ('designer', designer_source)]:
            path = STATIC / 'world_mobs' / source['file']
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == source['sha256']
            assert source['original_path'] == 'Data\\Server\\' + binding['root_dir'] + '\\' + binding['config_subdir'] + '\\' + source['name']
            parsed[name] = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        points = []
        selected = ET.Element('ResRespawnPointCfg', parsed['point'].attrib)
        for n in parsed['point'].iter():
            a = dict(n.attrib)
            if int(a.get('TypeId', '0')) not in ids:
                continue
            npc_id, instance = int(a['TypeId']), int(a['InstanceID'])
            designers = [dict(d.attrib) for d in parsed['designer'].iter()
                         if d.attrib.get('InstanceID') == str(instance)
                         and d.attrib.get('NPCID') == str(npc_id)]
            assert len(designers) == 1, (mid, npc_id, instance, designers)
            d = designers[0]
            assert (int(d['PosX']), int(d['PosY'])) == (int(a['PosX']), int(a['PosY']))
            assert int(d['MapID']) == mid
            assert str(npc_id) in metadata['definitions']
            row = dict(map_id=mid, npc_id=npc_id, instance_id=instance,
                       x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']),
                       direction_raw=int(a['Direction']), flock_id=int(a['FlockID']),
                       auto_respawn=int(a['AutoRespawn']), ignore_auto_respawn=a['IgnoreAutoRespawn'] == 'true',
                       plane=int(a['AlignedLayer']), raw=a, designer_raw=d,
                       activation_contract='original automatic placement' if a['AutoRespawn'] == '1' and a['IgnoreAutoRespawn'] == 'false'
                       else 'requires explicit activation; original server allocation/lifecycle not recovered')
            points.append(row)
            ET.SubElement(selected, 'PointCfg', a)
            checks.append(dict(map_id=mid, npc_id=npc_id, instance_id=instance, designer_point_xy_match=True))
        assert {r['npc_id'] for r in points} == set(ids)
        points.sort(key=lambda r: r['instance_id'])
        selected_name = f'tables_force_npc_map{mid}_selected_points.xml'
        ET.ElementTree(selected).write(HERE / selected_name, encoding='utf-8', xml_declaration=True)
        flocks = {}
        for source in extras['rows']:
            if source['map_id'] != mid or not source['path'].endswith('MonsterFlockConfig.xml'):
                continue
            raw = (HERE / source['file']).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == source['sha256']
            tree = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            for n in tree.iter():
                fid = n.attrib.get('ID')
                if fid not in ('21138', '21139'):
                    continue
                flocks[fid] = dict(flock_id=int(fid), raw=dict(n.attrib), source=source,
                                   instance_ids=[p['instance_id'] for p in points if p['flock_id'] == int(fid)],
                                   selection='not recovered; no original count/random selection asserted')
        maps[str(mid)] = dict(map_id=mid, current_map_binding=binding, point_source=point_source,
                             designer_source=designer_source, points=points, flocks=flocks,
                             selected_points_xml=selected_name)
    refs = {}
    for task in tasks['selected_tasks']:
        f, q = task['force_task'], task['quest']
        qid = q['attributes']['dwQuestID']
        refs[qid] = dict(force_task_id=int(f['iForceTaskId']), force_task_raw=f,
                         quest_attributes=q['attributes'], requests=q['requests'],
                         referenced_main_instance_ids=[int(v) for v in f.get('iMonsterPoint', '').split(';') if v],
                         referenced_flock_ids=[int(v) for v in f.get('iMonsterFlock', '').split(';') if v],
                         source=q['source'])
    assert len(checks) == 58
    assert [len(maps['10011']['flocks'][str(f)]['instance_ids']) for f in (21138, 21139)] == [10, 10]
    doc = dict(schema='original-ordinary-force-npc-placement-v1', maps=maps, quest_refs=refs,
               metadata_catalog='resources_npc_metadata_catalog.json',
               original_server_selection_recovered=False,
               limits=['Point/Designer exact joins prove original candidate positions, not server selection or activation.',
                       'direction_raw retains original Direction; no radians or native heading conversion asserted.',
                       'Conditional main NPCs and both flocks have AutoRespawn=0/IgnoreAutoRespawn=true.',
                       'Quest45115 requests NPC types 31120140/31120143, not a particular candidate InstanceID.'])
    (HERE / 'resources_force_npc_placement_catalog.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    (HERE / 'resources_force_npc_placement_verification.json').write_text(json.dumps(dict(checks=checks, source_hash_checks=9,
         counts={str(mid): len(row['points']) for mid, row in maps.items()},flock_point_counts={'21138': 10, '21139': 10}), ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(points=len(checks), npc_types=len({r['npc_id'] for world in maps.values() for r in world['points']}),
                          exact_designer_joins=len(checks), flocks=2), ensure_ascii=False))


if __name__ == '__main__':
    main()
