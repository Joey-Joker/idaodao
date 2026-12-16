"""按既有精确偏移核对两门初始父奖励；只写本专项审计，不创建Store。"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import time
import unittest

from static.audit_story_career_modern_bridge import HEADER, TAG_END, attrs


ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / 'static/story_tangmen_shenwei_route_source_audit.json'
REWARDS = ROOT / 'static/story_quest_rewards.json'
OUTPUT = ROOT / 'static/story_tangmen_shenwei_reward_source_audit.json'
SCALARS = {'silver': 'nMoneyReward', 'experience': 'nExpReward', 'exp_max_level': 'nExpMaxLevel'}
KINDS = {'QUEST_REWARD_ITEM_ITEM': 'item', 'QUEST_REWARD_ITEM_EQUIP': 'equip',
         'QUEST_REWARD_ITEM_SKILL': 'skill'}
CAREERS = {'ANY_MARTIALART': None, 'TANGMEN': 4, 'BADAO': 2}
BLOCKS = ('regularItemReward', 'selectItemReward', 'carryItems', 'giveItems',
          'giveQuestItems', 'takeItems', 'BuffReward', 'carryBuffs', 'giveBuffs')
BOUNDARIES = (10, 5414, 5415, 5412, 5413, 5402)
SCHOOL_GROUPS = {4: (901, 902, 903), 2: (71, 72, 73)}


def snapshot(path, raw):
    return dict(path=str(path), size=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def read_source():
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    scopes = {}
    for route in prior['routes']:
        career = route['career']
        order = route['source_parent_order']
        school_ids = [qid for qid in order if qid in (12, 14)
                      or prior['source']['quests'][str(qid)]['group_id'] in SCHOOL_GROUPS[career]]
        source_ids = {int(qid) for qid, row in prior['source']['quests'].items()
                      if row['group_id'] in SCHOOL_GROUPS[career]}
        assert set(school_ids[1:]) == source_ids
        scopes[str(career)] = dict(name=route['name'], parents=school_ids)
    ids = list(dict.fromkeys(qid for scope in scopes.values() for qid in scope['parents']))
    ids.extend(qid for qid in BOUNDARIES if qid not in ids)
    source_path = Path(prior['source']['table'])
    before = source_path.stat()
    assert (before.st_size, before.st_mtime_ns) == (prior['source']['size'], prior['source']['mtime_ns'])
    rows = {}
    with source_path.open('rb') as stream:
        for qid in ids:
            evidence = prior['source']['quests'][str(qid)]
            start, end = evidence['offset'], evidence['end_offset']
            stream.seek(start)
            raw = stream.read(end - start)
            digest = hashlib.sha256(raw).hexdigest()
            assert digest == evidence['sha256'], qid
            header = attrs(HEADER.match(raw)[0])
            assert int(header['dwQuestID']) == qid
            blocks = {}
            for tag in BLOCKS:
                name = tag.encode()
                block_pattern = rb'<' + name + rb'\s+IsStaticArray=' + TAG_END + rb'.*?</' + name + rb'>'
                matches = list(re.finditer(block_pattern, raw, re.S))
                assert len(matches) == 1, (qid, tag, len(matches))
                match = matches[0]
                container = attrs(re.match(rb'<' + name + rb'\s+' + TAG_END, match[0])[0])
                slots = []
                leaf_rows = []
                for leaf in re.finditer(rb'<' + name + rb'\s+' + TAG_END, match[0]):
                    values = attrs(leaf[0])
                    if 'IsStaticArray' in values:
                        continue
                    slot_index = len(leaf_rows)
                    leaf_rows.append(values)
                    identity = int(values['dwItemReward'] if 'dwItemReward' in values else values['m_nBuffID'])
                    if identity:
                        slots.append(dict(slot=slot_index,
                                          attributes=values, offset=start + match.start() + leaf.start(),
                                          end_offset=start + match.start() + leaf.end(),
                                          sha256=hashlib.sha256(leaf[0]).hexdigest()))
                assert len(leaf_rows) == int(container['ArrayCount']), (qid, tag)
                blocks[tag] = dict(declared_count=int(container['ArrayCount']), parsed_count=len(leaf_rows),
                                   inactive_count=len(leaf_rows) - len(slots), active_slots=slots,
                                   offset=start + match.start(), end_offset=start + match.end(),
                                   sha256=hashlib.sha256(match[0]).hexdigest())
            goods = []
            for slot in blocks['regularItemReward']['active_slots']:
                item = slot['attributes']
                goods.append(dict(career=CAREERS[item['nCareer']], kind=KINDS[item['enumItemType']],
                                  id=int(item['dwItemReward']), count=int(item['nItemRewardCount']),
                                  bound={'true': True, 'false': False}[item['bBinding']]))
            normalized = {key: int(header[field]) for key, field in SCALARS.items()}
            normalized['goods'] = goods
            reward_fields = {key: value for key, value in header.items()
                             if 'Reward' in key or key in ('nExpMaxLevel', 'giveExp', 'giveMoney')}
            rows[str(qid)] = dict(quest=qid, name=evidence['name'], group_id=evidence['group_id'],
                                 scope='boundary' if qid in BOUNDARIES else 'school',
                                 offset=start, end_offset=end, sha256=digest,
                                 reward_fields=reward_fields, reward_blocks=blocks, normalized=normalized)
    after = source_path.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    assert PRIOR.read_bytes() == prior_raw
    return dict(table=str(source_path), size=before.st_size, mtime_ns=before.st_mtime_ns,
                method='仅seek/read既有审计的67个父任务[offset,end_offset)，复用原attrs/HEADER解析器；无全表搜索。',
                offset_convention='zero-based raw bytes; exclusive end_offset',
                bytes_read=sum(row['end_offset'] - row['offset'] for row in rows.values()),
                prior_audit=snapshot(PRIOR, prior_raw), scopes=scopes, boundary_parents=list(BOUNDARIES), quests=rows)


def build_audit():
    source = read_source()
    reward_raw = REWARDS.read_bytes()
    rewards = json.loads(reward_raw)
    comparisons = {}
    differences = []
    for qid, row in source['quests'].items():
        current = rewards.get(qid)
        fields = {key: dict(source=value, current=current.get(key) if current is not None else None)
                  for key, value in row['normalized'].items() if current is None or current.get(key) != value}
        extra = sorted(set(current) - row['normalized'].keys()) if current is not None else []
        if extra:
            fields['extra_catalog_fields'] = extra
        comparison = dict(quest=int(qid), scope=row['scope'], expected=row['normalized'],
                          current=current, exact=not fields, differences=fields)
        comparisons[qid] = comparison
        if fields:
            differences.append(comparison)
    summaries = []
    for career, scope in source['scopes'].items():
        selected = [source['quests'][str(qid)] for qid in scope['parents']]
        summaries.append(dict(career=int(career), name=scope['name'], parents=len(selected),
                              goods=sum(len(row['normalized']['goods']) for row in selected),
                              goods_by_kind=dict(Counter(item['kind'] for row in selected for item in row['normalized']['goods'])),
                              silver=sum(row['normalized']['silver'] for row in selected),
                              experience_before_level_cap=sum(row['normalized']['experience'] for row in selected),
                              exp_max_levels=sorted({row['normalized']['exp_max_level'] for row in selected}),
                              differences=sum(not comparisons[str(row['quest'])]['exact'] for row in selected)))
    assert REWARDS.read_bytes() == reward_raw
    return dict(schema='tangmen-shenwei-reward-source-audit/v1',
                generated_at_local=datetime.now().astimezone().isoformat(timespec='seconds'),
                workspace=str(ROOT), source=source, catalog_snapshot=snapshot(REWARDS, reward_raw),
                parser_snapshot=snapshot(ROOT / 'static/audit_story_career_modern_bridge.py',
                                         (ROOT / 'static/audit_story_career_modern_bridge.py').read_bytes()),
                method=dict(goods='regularItemReward按原槽位顺序完整映射职业/类型/ID/数量/绑定；保留count0技能，不按数量过滤。',
                            select='selectItemReward逐槽核对；本次全部无非零ID。',
                            other_arrays='carry/give/take Items及Buff数组另存原证据，不混入交付goods。',
                            scalar_mapping=SCALARS, career_mapping=CAREERS, kind_mapping=KINDS),
                summaries=summaries, comparisons=comparisons, differences=differences,
                limits=['这是原表与共享奖励目录的定点比对；未验证真实发奖事务或创建临时Store。',
                        '唐门27020、神威1935的giveBuffs属于原接取效果数组，非regularItemReward遗漏。',
                        '既有PAID/receipt及奖励锁完全保留；本专项不改生产、不补发存档奖励。'],
                written_files=[str(OUTPUT), str(Path(__file__).resolve())], validation=dict(status='pending'))


class TangmenShenweiRewardSourceProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(OUTPUT.read_text('utf8'))
        cls.source = read_source()
        cls.rewards = json.loads(REWARDS.read_text('utf8'))

    def test_exact_source_ranges_and_audit_are_current(self):
        self.assertEqual(self.audit['source'], self.source)
        self.assertEqual(len(self.source['quests']), 67)
        self.assertLess(self.source['bytes_read'], 1000000)

    def test_tangmen_all_parent_reward_fields(self):
        ids = self.source['scopes']['4']['parents']
        self.assertEqual(len(ids), 29)
        for qid in ids:
            with self.subTest(quest=qid):
                self.assertEqual(self.source['quests'][str(qid)]['normalized'], self.rewards[str(qid)])

    def test_shenwei_all_parent_reward_fields(self):
        ids = self.source['scopes']['2']['parents']
        self.assertEqual(len(ids), 32)
        for qid in ids:
            with self.subTest(quest=qid):
                self.assertEqual(self.source['quests'][str(qid)]['normalized'], self.rewards[str(qid)])

    def test_known_jiuhua_and_hangzhou_boundary_rewards(self):
        for qid in BOUNDARIES:
            with self.subTest(quest=qid):
                self.assertEqual(self.source['quests'][str(qid)]['normalized'], self.rewards[str(qid)])

    def test_all_goods_slots_and_zero_count_skills_are_preserved(self):
        skills = 0
        for qid, row in self.source['quests'].items():
            for name, block in row['reward_blocks'].items():
                self.assertEqual(block['declared_count'], block['parsed_count'], (qid, name))
                self.assertEqual(block['parsed_count'], block['inactive_count'] + len(block['active_slots']))
            self.assertFalse(row['reward_blocks']['selectItemReward']['active_slots'], qid)
            self.assertEqual(len(row['normalized']['goods']), len(row['reward_blocks']['regularItemReward']['active_slots']))
            for good in row['normalized']['goods']:
                if good['kind'] == 'skill':
                    self.assertEqual(good['count'], 0)
                    self.assertIn(good, self.rewards[qid]['goods'])
                    skills += 1
        self.assertGreater(skills, 0)

    def test_report_differences_match_actual_catalog(self):
        expected = []
        for qid, row in self.source['quests'].items():
            comparison = self.audit['comparisons'][qid]
            self.assertEqual(comparison['expected'], row['normalized'])
            self.assertEqual(comparison['current'], self.rewards.get(qid))
            if row['normalized'] != self.rewards.get(qid):
                expected.append(int(qid))
        self.assertEqual([d['quest'] for d in self.audit['differences']], expected)
        self.assertEqual(expected, [])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    if args.write:
        OUTPUT.write_text(json.dumps(build_audit(), ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TangmenShenweiRewardSourceProbe)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if args.write:
        report = json.loads(OUTPUT.read_text('utf8'))
        report['validation'] = dict(status='passed' if result.wasSuccessful() else 'failed',
                                    tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                                    elapsed_seconds=round(time.perf_counter() - started, 6),
                                    command='E:/Python315/python.exe -B -m static.probe_story_tangmen_shenwei_reward_sources --write')
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
        print(json.dumps(dict(output=str(OUTPUT), summaries=report['summaries'],
                              differences=report['differences'], validation=report['validation']), ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
