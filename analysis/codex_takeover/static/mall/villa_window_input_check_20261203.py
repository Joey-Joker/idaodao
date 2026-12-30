"""核对隔离801摆放的原窗口左键、动作链与请求；输入来源另行记录。"""
import struct


def validate(hook, requests):
    rows = [row['payload'] for row in hook if row.get('type') == 'send']
    held, active, paired = {}, {}, []
    for index, row in enumerate(rows):
        if row.get('kind') != 'villa_physical_input':
            continue
        key = row['thread']
        event = struct.unpack_from('<iii', bytes.fromhex(row['event_raw']), 4)
        if row['phase'] == 'enter' and event == (1, 0, 1):
            held[key] = row['sequence']
        elif row['phase'] == 'enter' and event == (1, 1, 1) and key in held:
            active[key] = (held.pop(key), row['sequence'], index)
        elif row['phase'] == 'leave' and key in active and row['sequence'] == active[key][1]:
            down, up, start = active.pop(key)
            automatic = [item for item in rows[start:index] if
                item.get('kind') == 'villa_physical_chain' and item['thread'] == key
                and item['event'] == 'automatic_command']
            if ([item['phase'] for item in automatic] == ['enter', 'leave']
                    and automatic[-1]['result_al'] == 1 and row['result_al'] == 1):
                paired.append(dict(down=down, up=up, at_ms=row['at_ms']))
    chains = [row for row in rows if row.get('kind') == 'villa_physical_chain']
    executed = [row for row in chains if row['event'] == 'command_execute'
                and row['phase'] == 'leave' and row['result_al'] == 1]
    fused = [row for row in chains if row['event'] == 'fusion_dispatch' and row['phase'] == 'leave']
    if (not requests or len(paired) != len(requests) or len(executed) != len(requests)
            or len(fused) != len(requests) or any(row['error'] for row in requests)):
        raise ValueError('原左键配对、自动建造、执行、融合或成功请求数量不一致')
    for mouse, command, fusion, request in zip(paired, executed, fused, requests):
        if not mouse['at_ms'] <= fusion['at_ms'] <= command['at_ms']:
            raise ValueError('原左键与融合执行时序不一致')
        actions = [item['basic'] for item in fusion['actions'] if item['kind'] == 0]
        entities = request['decoded']['entities']
        if len(actions) != len(entities):
            raise ValueError('原融合创建行与网络请求数量不一致')
        for action, entity in zip(actions, entities):
            if (int(action['rid']), action['template'], int(action['parent']),
                    action['position'], action['quaternion']) != (
                    entity['rid'], entity['template'], entity['parent'],
                    entity['position'], entity['rotation']):
                raise ValueError('原融合创建行与网络请求实体不一致')
    return dict(left_pairs=paired, successful_requests=len(requests),
                action_request_matches=len(fused), input_source='requires_separate_attribution')
