"""第九轮：只读审查成就 type16/条件391。"""

from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


def check(label, condition, details):
    if not condition:
        raise AssertionError(f'{label}: {details}')
    return label


def main():
    catalog = json.loads((ROOT / 'static/achievements/catalog.json').read_text(encoding='utf-8'))
    runtime = json.loads((ROOT / 'static/careers/career_runtime_profiles.json').read_text(encoding='utf-8'))

    passed = []
    requirement = catalog['requirements']['391']
    passed.append(check('catalog-391',
                        requirement['eAchvReqType'] == 16
                        and requirement['iAchvReqParam1'] == 0
                        and requirement['strDesc'] == '学习所有技能',
                        repr(requirement)))

    links = []
    for achievement_id, row in catalog['definitions'].items():
        for slot in range(1, 17):
            if row.get(f'dwAchvReqId{slot}') == 391:
                links.append((achievement_id, slot))
    passed.append(check('catalog-link', links == [('729', 1)], repr(links)))

    progress = source('achievement_progress.py')
    passed.append(check('condition-hook', 'kind == 16:' not in progress,
                        'achievement_progress.py has no type16 evaluator'))

    ledger = source('skill_book_state.py')
    passed.append(check('ledger-shape',
                        "set(original)!={'career','unlocks','receipt'}" in ledger,
                        'original skill-book ledger fields changed'))

    transaction = source('native_skill_books.py')
    commit_at = transaction.index('_commit_learning(store,before,proposed)')
    event_at = transaction.index("self.emit('skill_book_learned'")
    passed.append(check('learning-transaction',
                        commit_at < event_at and 'learned=pair' in transaction
                        and "proposed.skill_books=dict(progress,career=career,unlocks=pair,receipt=" in transaction,
                        'no authoritative skill-book commit/event ordering'))

    skill_counts = {career: len(profile['skills']) for career, profile in runtime['profiles'].items()}
    slot_counts = {career: len(profile['main_slots']) for career, profile in runtime['profiles'].items()}
    passed.append(check('full-set-vs-bar',
                        all(skill_counts[career] > slot_counts[career] for career in runtime['profiles']),
                        f'skills={skill_counts}, main_slots={slot_counts}'))

    transfer = source('career_transfer_store.py')
    passed.append(check('career-transfer-state',
                        all(token in transfer for token in ("'before'", "'after'", "'pending'", "'returning'", "'at'")),
                        'career transfer journal does not expose the expected career/model state'))

    achievement_state = source('achievement_state.py')
    achievement_protocol = source('achievement_protocol.py')
    passed.append(check('claim-chain',
                        all(token in achievement_state for token in ('completed', 'counters', 'claimed_levels'))
                        and 'def decode_completion' in achievement_protocol
                        and 'def build_achievement_complete' in achievement_protocol,
                        'achievement completion/claim state or protocol is absent'))

    print(f'PASS {len(passed)}/8')
    print(f'condition391=eAchvReqType16, description=学习所有技能, definition_links={links}')
    print(f'career_skill_counts={skill_counts}')
    print(f'career_skillbar_counts={slot_counts}')
    print('decision=no production wiring; no authoritative full-learning persistence/event found')


if __name__ == '__main__':
    main()
