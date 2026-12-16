"""Task 8: validate Conglong's conditional 2622 skill against isolated entry cases."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from career_profiles import load_profiles
from static.test_story_conglong_2622_skill_source import SID, probe_case, source_rows
from native_offline_learning import decorate_profile

HANDOFF = ROOT / 'static/story_task8_conglong2622_handoff_20261127.json'
INPUTS = (
    'career_profiles.py',
    'career_session.py',
    'native_gameplay.py',
    'native_growth_profile.py',
    'native_offline_learning.py',
    'story_opening.py',
    'static/careers/career_runtime_profiles.json',
    'static/careers/career_skill_profiles.json',
    'static/story_modern_careers_route_source_audit.json',
    'static/test_story_conglong_2622_skill_source.py',
)


def snapshots():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


def check_case(observed, *, missing):
    identity = [{'group': SID, 'rank': 1, 'skill': SID}]
    assert observed['initial'] == {'profile': True, 'groups': True, 'spells': True, 'wire': identity}
    assert observed['initial_187_root_counts'] == [1]
    expected = {'profile': not missing, 'groups': not missing, 'spells': not missing,
                'wire': [] if missing else identity}
    assert observed['before_commit'] == expected
    assert observed['commit_results'] == [[2601, 0]]
    assert observed['after_commit'] == expected
    assert observed['after_duplicate'] == expected
    assert observed['duplicate_commit_results'] == [[2601, -1]]
    assert observed['duplicate_kept_store_bytes'] is True
    assert observed['cold_store_kept_progress'] is True
    assert observed['cold_login'] == {'profile': True, 'groups': True, 'spells': True, 'wire': identity}
    assert observed['cold_187_root_counts'] == [1]
    assert observed['cold_quest'] == 25331
    assert observed['standard_base_profile_retained_root'] is True
    assert observed['quest_2601_completed'] is True
    assert observed['quest_2622_accepted_or_completed'] is False


def main():
    assert not HANDOFF.exists(), HANDOFF
    before = snapshots()
    rows = source_rows()
    original = rows['2622']
    assert original['attributes']['enCareer'] == 'CONGLONG'
    assert original['completed_prerequisites'] == [2601]
    assert original['attributes']['otherCondition'] == 'return not CheckSpellHasLearn(11117001)'
    assert (original['attributes']['bAutoAccept'], original['attributes']['bAutoCommit']) == ('true', 'true')
    assert original['requests'] == [] and original['children'] == []
    assert [(r['dwItemReward'], r['enumItemType'], r['nCareer'], r['nItemRewardCount'])
            for r in original['skill_rewards']] == [(str(SID), 'QUEST_REWARD_ITEM_SKILL', 'CONGLONG', '0')]
    assert rows['2601']['completed_prerequisites'] == [27]
    assert SID not in [int(r['dwItemReward']) for r in rows['2601']['skill_rewards']]

    base = load_profiles(1)[10]
    assert SID in base['skills']
    assert SID in decorate_profile(base)['skills']
    absent = dict(base)
    absent['skills'] = [skill for skill in base['skills'] if skill != SID]
    assert SID not in decorate_profile(absent)['skills']

    normal = probe_case(False)
    controlled_missing = probe_case(True)
    check_case(normal, missing=False)
    check_case(controlled_missing, missing=True)
    after = snapshots()
    assert after == before, 'shared verification inputs drifted during run'

    handoff = {
        'schema': 'story-task8-conglong2622-isolated-v1',
        'date': '2026-11-27',
        'status': 'verified_no_production_patch',
        'scope': 'normal fresh career-10 pregrant and controlled in-memory missing-root comparison at isolated 2601 checkpoint',
        'source_evidence': {
            'reused_ranges': 'static/story_modern_careers_route_source_audit.json',
            'quests': {key: {field: row[field] for field in ('offset', 'end_offset', 'sha256')}
                       for key, row in rows.items()},
            '2622_condition': original['attributes']['otherCondition'],
            '2622_auto_accept_commit': [original['attributes']['bAutoAccept'], original['attributes']['bAutoCommit']],
            '2622_skill_reward': original['skill_rewards'],
        },
        'results': {'normal_pregrant': normal, 'controlled_missing_root': controlled_missing},
        'conclusion': 'Normal level-1 Conglong profile already contains skill 11117001 and its entry wire packet. Committing 2601 succeeds without a 2622 repair; the controlled in-memory missing-root case remains missing during that live session, while a cold login rebuilds the root from the base profile. The conditional 2622 server behavior is not implemented, but no normal-entry defect was reproduced; leave production unchanged.',
        'validation': {
            'command': 'E:/Python315/python.exe -B static/test_story_task8_conglong2622_isolated_20261127.py',
            'cases': 2,
            'isolated_store_only': True,
            'real_save_access': False,
            'game_started_or_injected': False,
            'production_files_written': [],
            'input_sha256': before,
            'input_sha256_unchanged_after_run': True,
        },
        'next_checkpoint': 'If normal career-10 entry can be shown to lack 11117001 without editing the runtime profile, capture that create/select path and then test conditional 2622 acceptance/commit as a separately authorized production candidate.',
    }
    HANDOFF.write_text(json.dumps(handoff, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps({'status': handoff['status'], 'handoff': str(HANDOFF),
                      'normal_entry_root': normal['initial'],
                      'controlled_missing_live': controlled_missing['after_commit'],
                      'cold_login_root': controlled_missing['cold_login']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
