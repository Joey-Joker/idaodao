"""普通势力任务8个原Area：只读已保存MapConfig绑定与原AreaCfg。"""
from pathlib import Path
from decimal import Decimal
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
ROOT = HERE.parents[3]
WANTED = {10001: (80424, 80407, 80408, 80409),
          10002: (80348, 80338, 80339), 10011: (80542,)}


def main():
    sources = json.loads((STATIC / 'identity/fishing_region_sources.json').read_text('utf-8'))
    bindings = json.loads((STATIC / 'dungeons/all_map_asset_bindings.json').read_text('utf-8'))
    extra = json.loads((HERE / 'resources_force_area_extra_sources.json').read_text('utf-8'))
    maps = {}
    for mid, wanted in WANTED.items():
        source, = [s for s in sources['rows'] if s['map_id'] == mid
                   and s['path'].endswith('AreaCfg.xml') and len(s['path'].split('\\')) == 5]
        binding, = [b for b in bindings['rows'] if b['map_id'] == mid]
        assert binding['status'] == 'exact_original_path_hash_match'
        assert source['path'] == 'Data\\Server\\' + binding['root_dir'] + '\\' + binding['config_subdir'] + '\\AreaCfg.xml'
        path = STATIC / 'identity' / source['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256']
        tree = ET.fromstring(path.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
        basic_path = HERE / f'tables_force_area_map{mid}_RegionBasic.xml'
        basic_tree = ET.fromstring(basic_path.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
        trigger_tree = ET.fromstring((HERE / f'tables_force_area_map{mid}_RegionTrigger.xml').read_bytes().replace(b'[XlsProp]', b'XlsProp'))
        rows = []
        selected = ET.Element('ResAreaCfg', tree.attrib)
        container = ET.SubElement(selected, 'm_vecArea')
        for aid in wanted:
            instances = [n for n in tree.iter() if n.attrib.get('AreaID') == str(aid)]
            assert instances, (mid, aid)
            basics = [dict(n.attrib) for n in basic_tree.iter() if n.attrib.get('ID') == str(aid)]
            triggers = [dict(n.attrib) for n in trigger_tree.iter() if n.attrib.get('ID') == str(aid)]
            for node in instances:
                a = dict(node.attrib)
                assert a['TemplateFlag'] == 'None'
                assert a['TemplateOffsetX'] == a['TemplateOffsetY'] == '0'
                assert a['AlignedLayer'] == '0'
                n = lambda key: int(Decimal(a[key]))
                row = dict(map_id=mid, area_id=aid, instance_id=n('InstanceID'),
                           shape=a['AreaType'], x=n('PosX'), y=n('PosY'), z=n('PosZ'),
                           radius=n('LRange'), half_x=n('LHeight'), half_y=n('LWidth'),
                           group_plane=n('AlignedLayer'), raw=a,
                           region_basic=basics, region_trigger=triggers,
                           transform=dict(template_flag='None', template_offset_xy=[0, 0],
                                          public_base_map_offset_xy=[0, 0], rotation='none in original contains'),
                           plane_bypass='not independently resolved; irrelevant when current_plane=group_plane=0')
                if row['shape'] == 'AREA_SHAPE_RECTANGLE':
                    x, y, hx, hy = row['x'], row['y'], row['half_x'], row['half_y']
                    row['derived_axis_aligned_vertices_xy'] = [[x-hx, y-hy], [x+hx, y-hy], [x+hx, y+hy], [x-hx, y+hy]]
                rows.append(row)
                ET.SubElement(container, 'm_vecArea', a)
        assert {r['area_id'] for r in rows} == set(wanted)
        raw_name = f'tables_force_area_map{mid}_selected.xml'
        ET.ElementTree(selected).write(HERE / raw_name, encoding='utf-8', xml_declaration=True)
        maps[str(mid)] = dict(map_id=mid, areas=rows, source=source,
                             current_map_binding={k: binding[k] for k in ('map_id', 'root_dir', 'config_subdir', 'status', 'original_designer_path', 'source', 'sha256')},
                             region_config_sources=[s for s in extra['rows'] if s['map_id'] == mid],
                             selected_xml=raw_name)
    catalog = dict(schema='original-ordinary-force-area-geometry-v1', maps=maps,
                   quest_areas={'45001': dict(map_id=10001, accept=80424, targets=[80407, 80408, 80409]),
                                '45227': dict(map_id=10002, accept=80348, targets=[80338, 80339]),
                                '45115': dict(map_id=10011, accept=80542, targets=[])},
                   native=dict(entry='1F76B90: AreaID lookup,1F76C11->1F78E00',
                               group_plane='1F759AB row+2C(AlignedLayer)->new group+4',
                               scalar='OneArea reflection3087DE1..30881AC: XY, dimensions signed i32; fractional XML truncates toward zero',
                               geometry='Union of all matching AreaID instances; float32 subtract/multiply/add; circle radius_squared > distance_squared, rectangle inclusive half-extents',
                               dimensions='LRange radius; LHeight half_x; LWidth half_y. No divide-by2.',
                               height='Contains reads XY only, not PosZ/EnableRH/RegionHeight',
                               planes='If group+90 bypass or self absent, gate bypassed. Otherwise current<=0 requires group0; current>0 requires nonzero equal group, or original27AD790(-1) override. Do not treat group0 as always valid in positive plane.'),
                   mapconfig_source=bindings['map_config_source'],
                   limitations=['Base public maps only; no dynamic template offset inferred.',
                                'Boundary geometry is not a Quest acceptance/completion transaction.',
                                'No Force UI marker radius, NPC distance or guessed polygon is used.'],
                   no_runtime_access=True)
    (HERE / 'resources_force_area_catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('3个精确MapConfig绑定、8 Area/8实例目录已生成。')


if __name__ == '__main__':
    main()
