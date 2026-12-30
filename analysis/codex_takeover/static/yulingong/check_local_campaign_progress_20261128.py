"""目录门禁可达性检查；仅内存假定通关，不执行战斗、Coordinator或存档提交。"""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from yulingong_affixes import admitted
from yulingong_catalog import challenge_node, node_at, resources
from yulingong_state import INITIAL_STAMINA, MAX_STAMINA, RECOVER_INTERVAL, ensure_local, initial, refreshed


def main():
    sources = ['yulingong_catalog.py', 'yulingong_state.py', 'yulingong_affixes.py',
               'native_yulingong.py', 'static/yulingong/runtime.json']
    before = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
    catalog = resources()
    route = 1
    slots = [(camp, pos, node_at(route, camp, pos))
             for camp in range(1, 7) for pos in range(1, 6)
             if node_at(route, camp, pos) is not None]
    empty_open = [int(node['Id']) for camp, pos, node in slots
                  if challenge_node(route, camp, pos, [])]
    assert empty_open == [1, 5, 9, 13, 17], empty_open
    cleared, sequence, total = [], [], 0
    for camp, pos, node in slots:
        node_id = int(node['Id'])
        selected = challenge_node(route, camp, pos, cleared)
        assert selected and int(selected[0]['Id']) == node_id, (camp, pos, cleared)
        assert not any(challenge_node(2, c, p, cleared)
                       for c in range(1, 7) for p in range(1, 6)), cleared
        if camp == 6:
            prerequisites = [int(node_at(route, c, 4)['Id']) for c in range(1, 6)]
        elif pos > 1:
            prerequisites = [int(node_at(route, camp, pos - 1)['Id'])]
        else:
            prerequisites = []
        for prerequisite in prerequisites:
            assert challenge_node(route, camp, pos,
                                  [n for n in cleared if n != prerequisite]) is None
        total += int(node['Tili'])
        sequence.append(dict(step=len(sequence) + 1, camp=camp, node_pos=pos,
                             node_id=node_id, title=node['strNodeTitle'],
                             plane_id=int(node['PlaneId']), locked=node['Locked'],
                             configured_cnt=int(node['Cnt']), prerequisites=prerequisites,
                             stamina=int(node['Tili']), cumulative_stamina=total))
        cleared.append(node_id)  # 只为下一次门禁检查假定本关已通，不代表实战。
    assert cleared == list(range(1, 22)) and total == 455, (cleared, total)
    next_open = [int(node_at(2, c, p)['Id']) for c in range(1, 7) for p in range(1, 6)
                 if challenge_node(2, c, p, cleared)]
    assert next_open == [22, 26, 30, 34, 38], next_open
    assert not challenge_node(2, 1, 1, cleared[:-1])

    all_slots = [(int(r), c, p, int(node_at(int(r), c, p)['Id']))
                 for r in catalog['level_nodes'] for c in range(1, 7) for p in range(1, 6)
                 if node_at(int(r), c, p) is not None]
    reached = set()
    while True:
        newly = {n for r, c, p, n in all_slots
                 if n not in reached and challenge_node(r, c, p, reached)}
        if not newly:
            break
        reached.update(newly)
    unreachable = [dict(route=r, camp=c, node_pos=p, node_id=n)
                   for r, c, p, n in all_slots if not challenge_node(r, c, p, reached)]
    assert not unreachable, unreachable

    draft = SimpleNamespace(travel={'yulingong': initial(1000)})
    ensure_local(draft.travel)
    for expected in range(1, 101):
        info = admitted(draft, 21, False)
        assert info['attempts'] == expected
        assert challenge_node(1, 6, 5, cleared[:-1])
    assert admitted(draft, 21, True)['attempts'] == 100
    draft.travel['yulingong']['local']['nodes']['21']['attempts'] = 2**31 - 1
    try:
        admitted(draft, 21, False)
    except ValueError as error:
        count_boundary = str(error)
    else:
        raise AssertionError('int32次数上限未拒绝')

    stamina = INITIAL_STAMINA
    first_shortfall = None
    for step in sequence:
        if stamina < step['stamina']:
            first_shortfall = dict(step=step['step'], node_id=step['node_id'],
                                   available=stamina, required=step['stamina'])
            break
        stamina -= step['stamina']
    deficit = total - INITIAL_STAMINA
    recovery_seconds = deficit * RECOVER_INTERVAL
    assert total <= MAX_STAMINA
    assert refreshed(initial(1000), 1000 + recovery_seconds)['stamina'] == total
    next_entry_cost = int(node_at(2, 1, 1)['Tili'])
    after = {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
    assert before == after, '检查期间源码变化，请按新基准重跑此纯目录检查'
    report = dict(verification='catalog_and_pure_functions_only', combat_tested=False,
                  coordinator_tested=False, production_writes=False,
                  assumption='仅在内存为已获准节点加入假定通关标记，以验证后继门禁；未运行战斗或提交角色存档',
                  required_role_level=120, first_route_initially_open=empty_open,
                  first_route_sequence=sequence, first_route_node_count=len(sequence),
                  next_route_unlocked=next_open, single_stamina=total, double_stamina=2 * total,
                  initial_stamina=INITIAL_STAMINA, max_stamina=MAX_STAMINA,
                  first_shortfall_without_recovery=first_shortfall, deficit=deficit,
                  recovery_interval_seconds=RECOVER_INTERVAL,
                  minimum_elapsed_recovery_seconds=recovery_seconds,
                  next_route_first_entry_stamina=next_entry_cost,
                  total_through_next_route_first_entry=total + next_entry_cost,
                  all_declared_route_count=len(catalog['level_nodes']),
                  all_declared_slot_count=len(all_slots), unique_reached_nodes=len(reached),
                  unreachable_slots=unreachable,
                  count_check=dict(node_id=21, configured_cnt=int(node_at(1, 6, 5)['Cnt']),
                                   successful_pure_admissions=100, training_does_not_increment=True,
                                   int32_boundary_error=count_boundary),
                  source_sha256=before, source_changed=[])
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + chr(10)
    if len(sys.argv) > 1:
        output = Path(sys.argv[1])
        with output.open('x', encoding='utf8') as target:
            target.write(encoded)
        print(str(output.resolve()))
    else:
        print(encoded, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
