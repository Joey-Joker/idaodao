"""只读两份原周目标XML和既有运行快照，核对默认目标与静态条件。"""
from pathlib import Path
import hashlib
import html
import json
import mmap
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OPEN_ROW = re.compile(rb'<m_Items\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')
ATTR = re.compile(r'([A-Za-z0-9_]+)="([^"]*)"')


def main():
    catalog_path = HERE / 'resources_weekly_catalog.json'
    catalog = json.loads(catalog_path.read_text('utf-8'))
    goals = [r for r in catalog['goals'].values() if r['iSGuhong']]
    proofs = []
    source_rows = []
    inventory_path = HERE / 'resources_weekly_default_source_inventory.json'
    inventory = json.loads(inventory_path.read_text('utf-8'))
    survey = []
    with (ROOT / 'analysis/server_build/out/tablebin_decomp.bin').open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        for source in inventory['medal_roots']:
            if source['tag'] not in ('MedalChallengeNewplayerTable', 'MedalChallengeGroupNewPlayerTable', 'MedalWeeklyBaseCfgTable'):
                continue
            begin = source['offset']
            head_end = mm.find(b'>', begin) + 1
            if mm[begin:head_end].rstrip().endswith(b'/>'):
                survey.append(dict(**source, self_closing_split_root=True))
                continue
            close = ('</' + source['tag'] + '>').encode()
            end = mm.find(close, head_end) + len(close)
            raw = mm[begin:end]
            types = sorted(set(v.decode() for v in re.findall(rb'iMedalType="([^"]+)"', raw)))
            survey.append(dict(**source, self_closing_split_root=False, bytes=len(raw),
                               sha256=hashlib.sha256(raw).hexdigest(), medal_types=types,
                               challenge_period_types=sorted(set(v.decode() for v in re.findall(rb'enChallengePeriodType="([^"]+)"', raw))),
                               default_field_occurrences=raw.count(b'IsWeeklyDefault')))
            if b'MEDALCHALLENGE_WEEKLY' not in raw:
                continue
            rows = {}
            for match in OPEN_ROW.finditer(raw):
                attrs = {k: html.unescape(v) for k, v in ATTR.findall(match.group().decode('utf-8'))}
                if attrs.get('iMedalType') == 'MEDALCHALLENGE_WEEKLY':
                    rows[int(attrs['iID'])] = attrs
            assert len(rows) == 143
            assert {k for k, r in rows.items() if r.get('IsWeeklyDefault') == 'TRUE'} == set(catalog['original_default_ids'])
            statistic_differences = []
            for row in goals:
                a = rows[row['iId']]
                assert int(a['iSGuhong']) == row['iSGuhong']
                assert (a.get('IsWeeklyDefault') == 'TRUE') == row['IsWeeklyDefault']
                for key in ('iWeekly_level_min', 'iWeekly_level_max', 'iSttReqValue', 'iGroupId', 'iLevel'):
                    assert int(a[key]) == row[key]
                for key in ('szBeginTime', 'szEndTime'):
                    assert a.get(key, '') == row[key]
                old_stats = [int(v) for v in a['iRelatedStt'].split(';') if v]
                if old_stats != row['iRelatedSttArray']:
                    statistic_differences.append(dict(goal_id=row['iId'], xml=old_stats, runtime=row['iRelatedSttArray']))
            proofs.append(dict(root_offset=begin, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                               weekly_rows=143, gated_rows_checked=len(goals), explicit_default_ids=sorted(catalog['original_default_ids']),
                               statistic_differences=statistic_differences))
            source_rows.append(rows)
    assert len(proofs) == 2
    inventory['medal_type_survey'] = survey
    inventory_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding='utf-8')
    result = dict(schema='original-weekly-default-resource-audit-v1',
                  source_catalog=dict(file=catalog_path.name, sha256=hashlib.sha256(catalog_path.read_bytes()).hexdigest()),
                  original_table_checks=proofs, explicit_default_ids=sorted(catalog['original_default_ids']),
                  xml_missing_default_value=False, reflection_evidence='resources_weekly_default_reflection_code.txt',
                  default_condition_fields=('iWeekly_level_min', 'iWeekly_level_max', 'szBeginTime', 'szEndTime', 'iRewardReqLevel', 'iRewardReqChallenge'),
                  gated_goals={str(r['iId']): dict(runtime=r, original_xml_rows=[rows[r['iId']] for rows in source_rows],
                      condition_window='expired2015' if r['szBeginTime'].startswith('2015') else 'future2030' if r['szBeginTime'].startswith('2030') else 'unbounded',
                      assignment='original default candidate; actual server grant algorithm not recovered' if r['IsWeeklyDefault'] else 'requires explicit assignment; not granted by resource flag') for r in goals},
                  allocation_algorithm='not established from retained resources/client filtering',
                  local_policy_candidate='grant exactly original IsWeeklyDefault=true set while preserving original date/level/claim/weekly reset checks',
                  safeguards=['Default means configured candidate here; does not mean completed, claimed, or already present in original 2019.',
                              'Other 46 gated rows are not automatically assigned by this audit.',
                              'Goal20831/20631 require sea-government ambush or encirclement, not arbitrary ordinary Force NPC quest completion.'])
    (HERE / 'resources_weekly_default_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(original_table_versions=len(proofs), checked_rows=len(goals)*len(proofs),
                          statistic_differences=[p['statistic_differences'] for p in proofs],
                          default_ids=result['explicit_default_ids']), ensure_ascii=False))


if __name__ == '__main__':
    main()
