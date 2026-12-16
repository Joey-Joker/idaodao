"""保留活动日历原始配置字段，并汇总入口、日期与奖励引用。"""
from pathlib import Path
import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent

def rows(name, tag, key):
    raw = (HERE / name).read_text(encoding='utf8')
    # Weekly XML contains raw '<' inside quoted descriptions; extract tags
    # respecting quotes rather than altering the original evidence file.
    pattern = r'<' + tag + r'\b(?:[^">]|"[^"]*")*>'
    result = []
    for match in re.finditer(pattern, raw):
        row = {k: html.unescape(v) for k, v in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"', match[0])}
        if key in row:
            result.append(row)
    return result

def main():
    gameplay = rows('tables_RecommendedGamePlayCfg_0.xml', 'm_Items', 'iID')
    messages = rows('tables_MessageInformTable_0.xml', 'm_Items', 'iId')
    goals = rows('tables_MedalChallenge_WeeklyTable.xml', 'm_Items', 'iID')
    rewards = rows('tables_MedalLevelWeeklyCfgTable_0.xml', 'mItems', 'iID')
    indices = {row['iId']: row for row in messages}
    for row in gameplay:
        refs = [row[k] for k in row if k.startswith('iMessageInformIdx')]
        row['message_schedule'] = [indices[key] for key in refs if key in indices]
        row['missing_message_schedule_ids'] = [key for key in refs if key not in indices]
    names = ('tables_RecommendedGamePlayCfg_0.xml', 'tables_MessageInformTable_0.xml',
             'tables_MedalChallenge_WeeklyTable.xml', 'tables_MedalLevelWeeklyCfgTable_0.xml',
             'tables_MedalWeeklyBaseCfgTable_0.xml')
    document = dict(schema='original-calendar-static-catalog-v1',
        evidence_type='saved packaged XML; not a live runtime capture',
        sources={name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in names},
        gameplay=gameplay, weekly_goals=goals, weekly_level_rewards=rewards,
        notes=[
            'Display flags are original fields, not a claim that all these rows are shown by the live client.',
            'iFixedItemId with CONT_SLOT_* is a display slot reference, not necessarily an item template ID.',
            'GeneralActivityCalendarTable is the 2026 Spring Festival poster, not the main activity calendar.',
            'Weekly progress requires actual statistics and task completion; an empty state must not grant rewards.',
        ])
    (HERE / 'resources_catalog.json').write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf8')
    print('gameplay', len(gameplay), 'weekly_goals', len(goals), 'weekly_level_rewards', len(rewards))
    for row in gameplay:
        if row.get('bActivityInWeekTab') == 'TRUE':
            print(row['iID'], row['strName'], [(v.get('szLabel'), v.get('szTime1'), v.get('szTime2')) for v in row['message_schedule']])

if __name__ == '__main__':
    main()
