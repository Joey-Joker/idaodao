"""Build ShenSi encounters from the retained Expedition and map tables."""
import hashlib
import json
import mmap
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
SEASON = 2
MAP_DESIGNERS = {
    761000: (10011, 'otherbin_designer_12188403.bin'),
    761001: (10010, 'otherbin_designer_169804213.bin'),
    761003: (10012, 'otherbin_designer_310222288.bin'),
    761004: (10013, 'otherbin_designer_324715008.bin'),
    761005: (10011, 'otherbin_designer_12188403.bin'),
    761006: (10030, 'otherbin_designer_100688496.bin'),
    761007: (10009, 'otherbin_designer_251256312.bin'),
    761008: (10009, 'otherbin_designer_10135505.bin'),
}


def table_rows(data, offset):
    end = data.find(b'</NewObj>', offset)
    if end < 0:
        raise ValueError('ShenSi table is incomplete')
    block = data[offset:end + len(b'</NewObj>')]
    rows = []
    for match in re.finditer(rb'<mItems\s+([^>]*)>', block):
        attrs = dict((key.decode(), value.decode()) for key, value in
                     re.findall(rb'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"', match[1]))
        rows.append(attrs)
    return block, rows


def xml(raw):
    sys.path.insert(0, str(BASE / 'static/dungeons'))
    from extract_single_longshoushan import xml as parse_xml
    return parse_xml(raw)


def main():
    candidates = json.loads((BASE / 'static/calendar/resources_monster_exp_table_candidates.json').read_text('utf8'))
    binary = BASE.parents[1] / 'analysis/server_build/out/tablebin_decomp.bin'
    level_tables = sorted((row for row in candidates
                           if row['header'].startswith('<NewObj ObjName="Data.Table.Expedition.ExpeditionLevelTable"')),
                          key=lambda row: row['offset'], reverse=True)
    season_tables = sorted((row for row in candidates
                            if row['header'].startswith('<NewObj ObjName="Data.Table.Expedition.ExpeditionSeasonTable"')),
                           key=lambda row: row['offset'], reverse=True)
    spawn_tables = sorted((row for row in candidates
                           if row['header'].startswith('<NewObj ObjName="Data.Table.Expedition.ExpeditionSpawnTable"')),
                          key=lambda row: row['offset'], reverse=True)
    with binary.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        level_candidates = [(table, *table_rows(data, table['offset'])) for table in level_tables]
        season_candidates = [(table, *table_rows(data, table['offset'])) for table in season_tables]
        spawn_candidates = [(table, *table_rows(data, table['offset'])) for table in spawn_tables]
        levels = next((sorted((row for row in rows if row.get('nSeason') == str(SEASON)),
                               key=lambda row: int(row['nLevel']))
                       for _, _, rows in level_candidates
                       if len([row for row in rows if row.get('nSeason') == str(SEASON)]) == 180), [])
        level_table, levels_block, _ = next((entry for entry in level_candidates
                                             if len([row for row in entry[2] if row.get('nSeason') == str(SEASON)]) == 180),
                                            (None, b'', []))
        season_table, seasons_block, season_rows = next((entry for entry in season_candidates
                                                          if len([row for row in entry[2] if row.get('nSeasonId') == str(SEASON)]) == 1),
                                                         (None, b'', []))
        spawn_table, spawn_block, spawn_rows = next((entry for entry in spawn_candidates
                                                      if len(entry[2]) > 5000), (None, b'', []))
        seasons = [row for row in season_rows if row.get('nSeasonId') == str(SEASON)]
        if (len(levels) != 180 or [int(row['nLevel']) for row in levels] != list(range(1, 181))
                or len(seasons) != 1 or spawn_table is None):
            raise ValueError('Original ShenSi season 2 tables are incomplete or conflicting')
        if (levels[0]['nMapId'], levels[0]['nEnterX'], levels[0]['nEnterY']) != ('761000', '204684', '139335'):
            raise ValueError('Original ShenSi season 2 first level changed')

        spawn_by_id = {}
        for row in spawn_rows:
            if not {'nId', 'nInstId', 'nNpcTid'} <= row.keys():
                continue
            key = int(row['nId'])
            if key in spawn_by_id and spawn_by_id[key] != row:
                raise ValueError('Conflicting ShenSi spawn table rows')
            spawn_by_id[key] = row

        active_ids = {int(raw_id) for level in levels for raw_id in level['mNpcInstIds'].split(';')}
        missing_spawns = active_ids - spawn_by_id.keys()
        if missing_spawns:
            raise ValueError('Original ShenSi spawn rows are missing: ' + str(sorted(missing_spawns)[:8]))

        map_positions = {}
        position_sources = {}
        for map_id, (source_map_id, filename) in MAP_DESIGNERS.items():
            path = BASE / 'static/npc' / filename
            points = {}
            root = xml(path.read_bytes())
            for item in root.iter('DesignerItem'):
                if item.get('MapID') != str(source_map_id) or item.get('ObjectType') != 'MonsterPoint':
                    continue
                instance_id = item.get('InstanceID')
                if not instance_id or not item.get('PosX') or not item.get('PosY'):
                    continue
                point = dict(x=round(float(item.get('PosX'))), y=round(float(item.get('PosY'))), layer=0)
                key = int(instance_id)
                if key in points and points[key] != point:
                    raise ValueError(f'Conflicting ShenSi MonsterPoint {source_map_id}:{key}')
                points[key] = point
            map_positions[str(map_id)] = points
            position_sources[str(map_id)] = dict(path=path.relative_to(BASE).as_posix(), map_id=source_map_id,
                                                   sha256=hashlib.sha256(path.read_bytes()).hexdigest())

        needed_npcs = {int(spawn_by_id[key]['nNpcTid']) for key in active_ids}
        npc_index = json.loads((BASE / 'static/npc/npc_xml_definitions.json').read_text('utf8'))['rows']
        npc_offsets = {int(row['attributes']['dwNpcID']): int(row['source_offset']) for row in npc_index
                       if int(row['attributes']['dwNpcID']) in needed_npcs}
        if needed_npcs != npc_offsets.keys():
            raise ValueError('Original ShenSi NPC definitions are incomplete')
        definitions = {}
        for npc_id, offset in npc_offsets.items():
            end = data.find(b'</mNpcProperty>', offset, offset + 100000)
            if end < 0:
                raise ValueError('ShenSi NPC definition is incomplete: ' + str(npc_id))
            node = xml(bytes(data[offset:end + len(b'</mNpcProperty>')]))
            if int(node.get('dwNpcID', '0')) != npc_id:
                raise ValueError('ShenSi NPC definition identity changed: ' + str(npc_id))
            definitions[str(npc_id)] = dict(attributes=node.attrib,
                skills=[int(item.get('v')) for item in node.iter('astFightSpellArray') if item.get('v')])

        level_spawns = {}
        for level in levels:
            map_id = level['nMapId']
            positions = map_positions[map_id]
            rows = []
            for raw_id in level['mNpcInstIds'].split(';'):
                instance_id = int(raw_id)
                spawn = spawn_by_id[instance_id]
                position_id = int(spawn['nInstId'])
                if position_id not in positions:
                    raise ValueError(f'ShenSi position missing for level {level["nLevel"]}, instance {position_id}')
                npc_id = int(spawn['nNpcTid'])
                attrs = definitions[str(npc_id)]['attributes']
                rows.append(dict(level_id=int(level['nLevel']), boss_id=position_id,
                    template_id=npc_id, name=attrs['szName'], position=positions[position_id]))
            level_spawns[str(level['nLevel'])] = rows

    result = dict(season=seasons[0], levels=levels, level_spawns=level_spawns,
                  definitions=definitions, position_sources=position_sources,
                  sources=[dict(path='analysis/server_build/out/tablebin_decomp.bin',
                                level_table_offset=level_table['offset'],
                                level_table_sha256=hashlib.sha256(levels_block).hexdigest(),
                                season_table_offset=season_table['offset'],
                                season_table_sha256=hashlib.sha256(seasons_block).hexdigest(),
                                spawn_table_offset=spawn_table['offset'],
                                spawn_table_sha256=hashlib.sha256(spawn_block).hexdigest())])
    (HERE / 'runtime.json').write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    print('season', SEASON, 'levels', len(levels), 'battle groups', len(level_spawns),
          'npc templates', len(definitions), 'maps', sorted(map(int, map_positions)))


if __name__ == '__main__':
    main()
