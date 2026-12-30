"""容量fixture来源续查；只核原表、producer与备份元数据，不创建技能状态。"""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TEMP = Path(tempfile.gettempdir()).resolve()
sys.path.insert(0, str(ROOT))
INPUTS, OPENED, WRITES, CHECKS = {}, set(), set(), []


def guard(event, args):
    if event != 'open':
        return
    path, mode, flags = args
    if not isinstance(path, (str, bytes, os.PathLike)):
        return
    path = Path(os.fsdecode(path)).resolve()
    writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    if writing:
        if not path.is_relative_to(TEMP):
            raise PermissionError('source audit only writes system temp: ' + str(path))
        WRITES.add(str(path))
    elif not path.is_relative_to(TEMP):
        name = path.name.lower()
        if ('offline_inventory' in name or 'offline_roles' in name
                or name == 'before_authorized_material_purchase.json'):
            raise PermissionError('formal or unproven role data excluded: ' + str(path))
        if path.is_relative_to(ROOT):
            OPENED.add(path)


def read(name):
    p = (ROOT / name).resolve()
    raw = p.read_bytes()
    INPUTS.setdefault(str(p), hashlib.sha256(raw).hexdigest())
    return raw


def document(name):
    return json.loads(read(name))


def check(label, condition):
    CHECKS.append(dict(label=label, passed=bool(condition)))
    if not condition:
        raise AssertionError(label)


def main():
    sys.addaudithook(guard)
    started = datetime.now().astimezone().isoformat()
    for name in ['career_session.py', 'native_children.py', 'native_gifts.py',
        'native_purchase_store.py', 'native_market.py', 'child_skill_books.py',
        'child_skill_progression.py', 'child_state.py', 'child_protocol.py',
        'child_adoption.py', 'child_care.py', 'child_lessons.py', 'gift_catalog.py',
        'static/items/read_gift_resources.js', 'static/gifts/build_fixed_catalog.py',
        'static/mall/child_skill_library_capacity_sources_20261126.py']:
        read(name)
    prior = document('static/mall/child_skill_books_replay_followup_20261126.json')
    legacy = document('static/companions/child_legacy_skill_book_source_20261126/evidence.json')
    manifest = document('static/companions/child_legacy_skill_book_source_20261126/manifest.json')
    manifest_checks = [dict(path=e['path'], expected=e['sha256'],
        actual=hashlib.sha256(read(e['path'])).hexdigest()) for e in manifest['files']]
    check('retained original evidence bundle identities', all(x['actual'] == x['expected'] for x in manifest_checks))
    from compression import zstd
    from static.companions.child_legacy_skill_book_source_20261126 import parse_member, compare_xml
    archive = legacy['archive']
    with Path(archive['path']).open('rb') as stream:
        check('original archive header', struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011))
        index = stream.read(11011 * 12)
        check('original archive index SHA', hashlib.sha256(index).hexdigest() == archive['index_sha256'])
        matches = [at for key, at in struct.iter_unpack('<QI', index) if key == int(archive['path_hash'], 16)]
        check('one exact ChildSkillTable member', matches == [archive['length_field_offset']])
        stream.seek(matches[0])
        length, = struct.unpack('<I', stream.read(4))
        frame = stream.read(length)
    check('original compressed member SHA', hashlib.sha256(frame).hexdigest() == archive['compressed_sha256'])
    raw = zstd.decompress(frame)
    check('original decoded member SHA', hashlib.sha256(raw).hexdigest() == archive['decompressed_sha256'])
    rows, footer = parse_member(raw)
    xml = read('static/companions/child_legacy_skill_book_source_20261126/ChildSkillTable.original.xml')
    check('all original member fields equal XML', compare_xml(rows, xml) == 1120)
    group_books, book_groups = defaultdict(set), defaultdict(set)
    for row in rows:
        f = row['fields']
        group_books[f['mShiMeiSkillLvGroupID']].add(f['mSkillBookItemId'])
        book_groups[f['mSkillBookItemId']].add(f['mShiMeiSkillLvGroupID'])
    items = document('static/gifts/item_gift_rows.json')['items']
    original_books, child_calls = {}, defaultdict(set)
    for key, row in items.items():
        for field in ('condition', 'other_effect', 'other_batch_effect', 'client_effect'):
            for function in re.findall(r'\b([A-Za-z_]\w*)\s*\(', row.get(field, '')):
                if re.search('child|shimei', function, re.I):
                    child_calls[function].add(int(key))
        groups = sorted(set(map(int, re.findall(r'LearnChildSkill\(\s*(\d+)\s*\)', row['other_effect']))))
        if groups:
            original_books[int(key)] = dict(item=int(key), name=row['name'], requested_groups=groups,
                original_effect=row['other_effect'], original_condition=row['condition'],
                original_rank_groups=sorted(book_groups[int(key)]))
    capture_checks = []
    for name in ('static/feature_resources/runtime_20261030_145219/items.jsonl',
                 'static/feature_resources/runtime_20261030_150404/items.jsonl'):
        events = [json.loads(line).get('payload', {}) for line in read(name).decode('utf-8').splitlines()]
        done = [e for e in events if e.get('kind') == 'gift_resource_done']
        captured = [r for e in events if e.get('kind') == 'gift_item_rows' for r in e['rows']]
        check(name + ' complete captured row count', len(done) == 1 and done[0]['errors'] == 0 and done[0]['matched'] == len(captured))
        found = {r['id']: r for r in captured if 'LearnChildSkill' in r.get('other_effect', '')}
        check(name + ' exact original learning scripts', set(found) == set(original_books) and
              all(found[k]['other_effect'] == items[str(k)]['other_effect'] for k in found))
        capture_checks.append(dict(path=name, completion=done[0], captured_rows=len(captured), learning_items=sorted(found)))
    from gift_catalog import load_catalog, reward_grants
    catalog = load_catalog()
    rules = {int(k): r for k, r in catalog['items'].items() if 'child_skill' in r}
    registered_groups = set()
    for key, rule in rules.items():
        groups = ([r['child_skill'] for r in rule['child_skill'].values()]
                  if isinstance(rule['child_skill'], dict) else [rule['child_skill']])
        registered_groups.update(groups)
        original_books[key]['current_consumer_groups'] = sorted(set(groups))
    # Missing legacy references must not manufacture empty entries in this index.
    ranked_books = {k for k, groups in book_groups.items() if groups}
    check('original table books exactly equal registered current learning books', ranked_books == set(rules))
    check('all original table groups accounted by current consumers', registered_groups == set(group_books))
    missing_books = sorted(set(original_books) - set(rules))
    check('only two legacy learning references lack current rank rows', missing_books == [1083303, 1083306])
    gift_producers, literal_producers, parent_edges = [], [], defaultdict(list)
    for key, rule in catalog['items'].items():
        all_grants = reward_grants(rule)
        for grant in all_grants:
            parent_edges[grant['template_id']].append((int(key), grant))
        grants = [g for g in all_grants if g['template_id'] in original_books]
        if grants:
            gift_producers.append(dict(source_item=int(key), mode=rule.get('mode', 'fixed'), grants=grants,
                status='current_declaration_not_new_runtime_success'))
    frontier, visited, ancestor_depths = set(original_books), set(), {}
    depth = 0
    while frontier:
        visited.update(frontier)
        following = set()
        for target in frontier:
            for parent, grant in parent_edges[target]:
                ancestor_depths.setdefault(parent, depth + 1)
                if parent not in visited:
                    following.add(parent)
        frontier = following
        depth += 1
    for key, row in items.items():
        grants = [(int(a), int(b)) for a, b in re.findall(r'AddGoods\(\s*(\d+)\s*,\s*(\d+)', row['other_effect']) if int(a) in original_books]
        if grants:
            literal_producers.append(dict(source_item=int(key), script=row['other_effect'], book_quantity=grants))
    mall = document('static/mall/catalog.json')
    market = document('static/market/market_catalog.json')
    combined = document('static/companions/child_combined_book_original_20261123.json')
    golden = document('static/companions/child_golden_exchange_original_20261119.json')
    shelves = {**market['shelves'], **combined['shelves'], **golden['shelves']}
    target_items = set(original_books) | set(ancestor_depths)
    market_producers = [dict(shelf_id=r['shelf_id'], item=r['item_id'],
        shops=r['source'].get('shop_ids', r.get('shop_ids')), costs=r['costs'],
        status='static_shelf_declaration_not_new_quote_or_purchase') for r in shelves.values() if r['item_id'] in target_items]
    mall_producers = [dict(product_id=r['id'], items=r['items'],
        status='static_product_declaration_not_new_checkout') for r in mall['products']
        if any(g['template_id'] in target_items for g in r['items'])]
    training = document('static/companions/child_suihan_training_books_original_20261120.json')
    check('ten Suihan books change attrs or powers rather than learn skills',
        len(training['books']) == 10 and all('LearnChildSkill' not in r['OtherEffect'] for r in training['books'].values()))
    backup_inventories, source_backups = [], []
    for directory in ('backups', 'deployment_backups'):
        proc = subprocess.run(['rg', '--files', directory], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        paths = sorted(p.replace(chr(92), '/') for p in proc.stdout.splitlines())
        candidates = [p for p in paths if p.lower().endswith(('.json', '.bak', '.save', '.json.bak')) and
            any(t in p.rsplit('/', 1)[-1].lower() for t in ('offline_', 'purchase', 'save', 'state', 'fixture', 'inventory'))]
        excluded = [p for p in candidates if 'offline_inventory' in p.rsplit('/', 1)[-1].lower() or 'offline_roles' in p.rsplit('/', 1)[-1].lower() or p.endswith('before_authorized_material_purchase.json')]
        backup_inventories.append(dict(root=directory, filenames_enumerated=len(paths),
            filenames_sha256=hashlib.sha256(('\n'.join(paths) + '\n').encode()).hexdigest(),
            candidate_names=candidates, role_copy_candidates_not_opened=excluded,
            inventory_is_names_only=True, ignores='rg --files uses configured ignore rules; ignored files not covered'))
        for p in paths:
            if p.rsplit('/', 1)[-1] in ('child_skill_books.py', 'child_skill_progression.py'):
                text = read(p).decode('utf-8-sig')
                source_backups.append(dict(path=p, sha256=INPUTS[str((ROOT / p).resolve())],
                    matching_lines=[dict(line=i, text=line.strip()) for i, line in enumerate(text.splitlines(), 1)
                        if any(t in line for t in ("skills['entries']", "children['skills']['entries']"))]))
    historical_reports = ['static/mall/child_skill_books_learning_recheck_20261126_career.json',
        'static/mall/child_skill_books_learning_recheck_20261126_rules_rejections.json',
        'static/mall/blue_child_books_purchase_20261126_final_source082c.json']
    temp_candidates = {}
    for name, report in [('static/mall/child_skill_books_replay_followup_20261126.json', prior['runtime'])] + [(n, document(n)) for n in historical_reports]:
        for value in report['write_destinations']:
            p = Path(value)
            if p.is_relative_to(TEMP) and p.name in ('offline_inventory.mall.json', 'offline_roles.json'):
                temp_candidates[str(p)] = dict(path=str(p), referenced_by=name, exists=p.exists(),
                    provenance='prior isolated test write ledger; cleanup/existence check only', content_opened=False)
    for path in sorted(OPENED):
        if path.is_file() and path.suffix in ('.py', '.json', '.js', '.jsonl', '.xml', '.bin'):
            if str(path) not in INPUTS:
                read(path)
    after = {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in INPUTS}
    drift = {name: dict(before=sha, after=after[name]) for name, sha in INPUTS.items() if after[name] != sha}
    check('recorded evidence inputs stable during this static audit', not drift)
    prior_drift = [dict(path=n, prior=h, current=INPUTS[str((ROOT / n).resolve())])
        for n, h in prior['runtime']['source_hashes_after'].items() if str((ROOT / n).resolve()) in INPUTS and INPUTS[str((ROOT / n).resolve())] != h]
    report = dict(schema='child-skill-library-capacity-provenance-20261126-v1',
        started_at=started, finished_at=datetime.now().astimezone().isoformat(),
        status='no_legal_capacity_fixture_found_in_recorded_sources',
        conclusion='完整原成员1120等级行只有29组且映射16本当前书；原物品脚本另有两本缺失等级组的旧书。已核产出不新增组，未找到可经业务接口构造99/100条的来源。容量两项不执行、不计通过。',
        checks=CHECKS, runtime_tests_run=0, old_eight_book_regression_rerun=False,
        capacity_99_to_100_executed=False, capacity_100_refusal_atomicity_executed=False,
        production_edited=False, role_store_instantiated=False, skills_entries_manually_built=False,
        formal_role_data_opened=False, formal_role_backups_opened=False,
        original_skill_member=dict(archive=archive, compressed_frame_rechecked=True, full_member_rows=len(rows),
            distinct_groups=len(group_books), distinct_book_ids=len(ranked_books), footer=footer,
            book_groups={str(k): sorted(v) for k, v in sorted(book_groups.items()) if v}, manifest_checks=manifest_checks),
        original_item_sources=dict(item_rows=len(items), capture_checks=capture_checks,
            extraction_filter='非空原OtherEffect必进入read_gift_resources.js的采集分支；本轮核对两份完成事件errors=0的保留采集，不执行客户端采集。',
            books=list(original_books.values()), child_function_inventory={k: sorted(v) for k, v in sorted(child_calls.items())}),
        producer_search=dict(current_compiled_items=len(catalog['items']), registered_learning_items=len(rules),
            registered_distinct_groups=len(registered_groups), gifts=gift_producers, literal_original_gifts=literal_producers,
            transitive_gift_ancestors=[dict(item=k, minimum_depth=v) for k, v in sorted(ancestor_depths.items())],
            market_shelves=market_producers, mall_products=mall_producers,
            producer_entries_are_static_not_successful_runtime_consumption=True,
            legacy_items_held=[1083303, 1083306], unrelated_suihan_books=list(training['books']),
            other_writers='现行learn拒同组并append首rank；upgrade原位替换等级；migrate仅复制/补request_ids；技能页consumer仅配置已学组。'),
        backup_search=dict(inventories=backup_inventories, historical_learning_sources=source_backups,
            proven_temp_store_references=list(temp_candidates.values()), no_role_file_content_read=True,
            limits='正式/来源未明的存档副本只列文件名，不读内容，不能据此断言其技能数量。既有隔离测试的写入台账用于判断可核来源，未扫描整个系统Temp。'),
        source_hashes_before=INPUTS, source_hashes_after=after, recorded_inputs_stable=not drift,
        source_capture_note='显式入口在调查开始采集；动态load_catalog依赖在本次实际读取后登记并终检，不能把这些依赖的登记前时段冒称稳定。',
        differences_from_prior_runtime=prior_drift,
        remaining=['缺少可证明获得/迁移来源的99或100条隔离存档，或足以扩展当前29组的权威技能组与合法producer。',
            '100条库拒绝原子性还需要一个与库内组不重复的合法待学书，避免先命中已学拒绝而误算满库验证。',
            '这些结论限定当前原表成员、两份保留物品采集、当前消费者与列出的备份根；不外推全部历史版本。'],
        writes_system_temp_only=sorted(WRITES))
    target = Path(tempfile.mkdtemp(prefix='child_skill_capacity_sources_')) / 'report.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    print(json.dumps(dict(checks=len(CHECKS), all_passed=all(x['passed'] for x in CHECKS),
        original_books=len(original_books), rank_groups=len(group_books), registered_books=len(rules),
        gift_producers=len(gift_producers), market_shelves=len(market_producers), mall_products=len(mall_producers),
        source_backup_files=len(source_backups), prior_temp_store_references=len(temp_candidates),
        prior_temp_store_files_present=sum(r['exists'] for r in temp_candidates.values()),
        recorded_inputs=len(INPUTS), inputs_stable=not drift, prior_runtime_identity_differences=prior_drift), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()

