"""将已逐项核对的例行公事原始场景证据转为现有机关目录。"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    path = HERE / 'resources_force_collect263_audit.json'
    audit = json.loads(path.read_text('utf-8'))
    for source in audit['sources']:
        raw = (HERE.parent / source['file']).read_bytes()
        assert len(raw) == source['bytes'] and hashlib.sha256(raw).hexdigest() == source['sha256']
    raw_area, = audit['accept_area']['instances']
    area = dict(map_id=audit['map_id'], area_id=audit['accept_area']['area_id'],
                instance_id=int(raw_area['InstanceID']), shape=raw_area['AreaType'],
                x=int(raw_area['PosX']), y=int(raw_area['PosY']), z=int(raw_area['PosZ']),
                radius=int(raw_area['LRange']), half_x=int(raw_area['LWidth']), half_y=int(raw_area['LHeight']),
                group_plane=int(raw_area['AlignedLayer']), raw=raw_area)
    for entity in audit['entities']:
        points = []
        for point in entity['points']:
            row = dict(point)
            row['entity_id'] = row.pop('template_id')
            row['plane'] = row.pop('aligned_layer')
            points.append(row)
        data = dict(schema=f'original-force-task263-entity{entity["entity_id"]}-v1',
                    task_id=audit['task_id'], quest_id=audit['quest_id'], map_id=audit['map_id'],
                    entity_id=entity['entity_id'], points=points, entity_raw=entity['raw'],
                    flocks_raw=entity['flocks_raw'], quest_raw=audit['quest_raw'], force_task_raw=audit['force_raw'],
                    qiaoduan=audit['raw_resource_stages'], dialog=audit['dialog_chains'],
                    conditions=dict(referenced_qiaoduan_id=entity['stage_id']) if entity['is_goal'] else {},
                    requests=audit['requests'], accept_area=area, sources=audit['sources'],
                    audit_source=dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()),
                    placement_policy='offline owned view of original task-referenced point anchors; no server population algorithm claim')
        target = HERE / f'resources_force_entity_{entity["entity_id"]}_catalog.json'
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf-8')
        print(entity['entity_id'], len(points))


if __name__ == '__main__':
    main()
