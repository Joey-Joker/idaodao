"""Permanent collection and shop unlock achievements."""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path

from achievement_protocol import (BATCH_COMPLETE_REQ, MAX_REFRESH, build_achievement_complete,
                                  build_batch_complete, build_charm_sync, build_requirement_refresh, decode_completion)
from gongli_achievements import rules as gongli_rules
from gift_weighted_rules import TAMBOURINE_GIFT
from mall_period_policy import LOCAL_TIME

SOURCE = Path(__file__).resolve().parent / 'static/mall/wardrobe_charm_claim_sources_20261118.json'
TANGYUN_ACHIEVEMENT = 26400
TANGYUN_SOURCE = SOURCE.with_name('tangyun_wardrobe_source_20261118.json')
BALLOON_REWARD = 26568
BALLOON_SOURCE = SOURCE.with_name('summer_balloon_achievement_source_20261119.json')
FOUR_SEASONS_REWARD = 26356
FOUR_SEASONS_SOURCE = SOURCE.with_name('four_seasons_achievement_source_20261119.json')
LINGGU_ACHIEVEMENT = 36973
LINGGU_ACHIEVEMENT_SOURCE = SOURCE.with_name('linggu_coin_achievement_36973_source_20261119.json')
STAR_ACHIEVEMENT_SOURCE = SOURCE.with_name('yanxing_yanyue_achievement_furniture_source_20261120.json')
LINGGU_OPEN_AT = datetime(2023, 9, 20, tzinfo=LOCAL_TIME).timestamp()
REJECTED = -120008


@lru_cache(maxsize=1)
def rules():
    source = json.loads(SOURCE.read_bytes())
    if source['schema'] != 'mall-wardrobe-charm-claim-source-v1':
        raise ValueError('Unsupported wardrobe achievement rules')
    definitions = {int(aid): rule for aid, rule in source['rules'].items()}
    tangyun = json.loads(TANGYUN_SOURCE.read_bytes())
    reward = tangyun['definitions'][str(TANGYUN_ACHIEVEMENT)]['row']
    requirements = [definitions[aid]['requirements'][0] for aid in range(26391, 26396)]
    if (tangyun['schema'] != 'mall-tangyun-wardrobe-original-v1' or
        reward['eAchvRewardType1'] != 1 or reward['eAchvItemRewardType'] != 1 or
        [reward['dwAchvReqId'+str(i)] for i in range(1, 6)] != [rid for rid, _ in requirements] or
        reward['iAchvRewardParamA1'] != 2020042 or reward['iAchvRewardParamB1'] != 1):
        raise ValueError('Unsupported 唐韵 wardrobe reward')
    definitions[TANGYUN_ACHIEVEMENT] = dict(requirements=requirements, charm=0, visibility_career=None,
         item=reward['iAchvRewardParamA1'])
    for path, schema, final, kind, req_type, flags in (
        (BALLOON_SOURCE, 'mall-summer-balloon-achievement-original-v1', BALLOON_REWARD, 'book', 5, 0),
        (FOUR_SEASONS_SOURCE, 'mall-four-seasons-achievement-original-v1', FOUR_SEASONS_REWARD, 'fashion', 187, 1),
    ):
        original = json.loads(path.read_bytes())
        if original['schema'] != schema:
            raise ValueError('Unsupported collection achievement source')
        for aid, metadata in original['definitions'].items():
            row = metadata['row']
            terms = [(row[f'dwAchvReqId{i}'], row[f'iAchvReqParam{i}']) for i in range(1, 17)
                     if row[f'dwAchvReqId{i}']]
            requirements = [original['requirements'][str(rid)] for rid, _ in terms]
            aid = int(aid)
            if aid != row['dwAchvId'] or row['eAchvCondType'] != 0 or row['eCareerType'] != -1:
                raise ValueError('Invalid collection achievement conditions')
            if aid == final:
                if (row['eAchvRewardType1'], row['iAchvRewardParamB1'], row['eAchvItemRewardType']) != (1, 1, 1) or any(
                        req['eAchvReqType'] != 14 or req['achvReqCondition'] for req in requirements):
                    raise ValueError('Invalid collection achievement item reward')
                definitions[aid] = dict(requirements=terms, charm=0, visibility_career=None,
                                        item=row['iAchvRewardParamA1'], item_flags=flags, requirement_kind='achievement')
            else:
                if row['eAchvRewardType1'] != 10 or row['eAchvItemRewardType'] != 0 or any(
                        req['eAchvReqType'] != req_type or req['achvReqCondition'] or count != 1
                        for (_, count), req in zip(terms, requirements)):
                    raise ValueError('Invalid collection achievement charm reward')
                definition = dict(requirements=[(req['dwAchvReqId'], req['iAchvReqParam1']) for req in requirements],
                                  charm=row['iAchvRewardParamA1'], visibility_career=None)
                if kind == 'book':
                    definition['requirement_kind'] = kind
                definitions[aid] = definition
    linggu = json.loads(LINGGU_ACHIEVEMENT_SOURCE.read_bytes())
    row, requirement = linggu['achievement'], linggu['requirement']
    if (linggu['schema'] != 'original-linggu-coin-shelf-achievement-v1'
            or (row['dwAchvId'], row['eCareerType'], row['eAchvCondType']) != (LINGGU_ACHIEVEMENT, -1, 0)
            or (row['dwAchvReqId1'], row['iAchvReqParam1']) != (14270, 100)
            or any(row[f'dwAchvReqId{i}'] for i in range(2, 17))
            or any(row[f'eAchvRewardType{i}'] for i in range(1, 6))
            or row['strLuaVisableCond'] or row['dwAchvPoint'] or row['eAchvItemRewardType']
            or (requirement['dwAchvReqId'], requirement['eTimeType'], requirement['eCountType']) != (14270, 0, 0)
            or (requirement['eAchvReqType'], requirement['iAchvReqParam1']) != (5, TAMBOURINE_GIFT)
            or any(requirement[f'iAchvReqParam{i}'] for i in range(2, 7)) or requirement['achvReqCondition']):
        raise ValueError('Invalid original Linggu shop achievement')
    definitions[LINGGU_ACHIEVEMENT] = dict(requirements=[(14270, 100)], charm=0, visibility_career=None,
                                         requirement_kind='gift_use', gift_template=TAMBOURINE_GIFT,
                                         available_at=LINGGU_OPEN_AT)
    star = json.loads(STAR_ACHIEVEMENT_SOURCE.read_bytes())
    if star['schema'] != 'original-yanxing-yanyue-achievements-v1':
        raise ValueError('Invalid star and moon achievement source')
    for aid, book, skill, requirement_id, reward in (
        (7749, 2020078, 20201281, 26989, (1, 182612, 1)),
        (7750, 2020079, 20201284, 26990, (1, 182613, 1)),
        (26735, 2020078, 20201281, 26989, (10, 20, 0)),
    ):
        row = star['achievements'][str(aid)]['row']
        req = star['requirements'][str(requirement_id)]
        if ((row['dwAchvId'], row['eAchvCondType'], row['eCareerType'], row['eAchvItemRewardType']) != (aid, 0, -1, 0)
            or (row['dwAchvReqId1'], row['iAchvReqParam1']) != (requirement_id, 1)
            or any(row[f'dwAchvReqId{i}'] for i in range(2, 17))
            or (row['eAchvRewardType1'], row['iAchvRewardParamA1'], row['iAchvRewardParamB1']) != reward
            or any(row[f'eAchvRewardType{i}'] for i in range(2, 6))
            or (req['eAchvReqType'], req['iAchvReqParam1']) != (425, skill)):
            raise ValueError('Original star and moon achievement changed')
        definition = dict(requirements=[(requirement_id, book)], charm=0, visibility_career=None,
                          requirement_kind='book')
        if reward[0] == 1:
            definition['item'] = reward[1]
        else:
            definition['charm'] = reward[1]
        definitions[aid] = definition
    return definitions


def validate_completed(completed):
    definitions = rules()
    if type(completed) is not dict or len(completed) > len(definitions):
        raise ValueError('Invalid wardrobe achievement completion map')
    for aid, stamp in completed.items():
        if type(aid) is not int or aid not in definitions or type(stamp) is not int or not 0 < stamp < 2**32:
            raise ValueError('Invalid wardrobe achievement completion record')


def charm_total(completed):
    definitions = rules()
    return sum(definitions[aid]['charm'] for aid in completed)


def role_charm(state):
    from achievement_catalog import catalog
    from achievement_progress import completed
    definitions = catalog()['definitions']
    return sum(a for aid in completed(state) for kind, a, b in definitions[str(aid)]['rewards'] if kind == 10) + state.wallets.get('family_salary_charm', 0)


def eligible(rule, state, career, *, completed=None, now=None):
    visibility = rule['visibility_career']
    if visibility is not None and visibility != career:
        return False
    kind = rule.get('requirement_kind')
    if kind == 'book':
        learned = state.skill_books.get('literal', {}).get('items', ())
        return all(book in learned for _, book in rule['requirements'])
    if kind == 'achievement':
        rows = state.wardrobe_achievements if completed is None else completed
        return all(aid in rows for _, aid in rule['requirements'])
    if kind == 'gift_use':
        if now is None or now < rule['available_at']:
            return False
        _, required = rule['requirements'][0]
        prefix = f"use.{rule['gift_template']}."
        # The first grant on each committed opening records the source batch.
        # Counting it once excludes retries, purchases, and extra reward lines.
        uses = 0
        for token, receipt in state.receipts.items():
            if not token.startswith('gift.'):
                continue
            line = receipt['lines'][0] if 'lines' in receipt else receipt
            if line['product_id'].startswith(prefix):
                uses += line['quantity']
                if uses >= required:
                    return True
        return False
    return all(state.fashion_owned.get(fid) == 0 for _, fid in rule['requirements'])


def refresh_packets(state, career, *, collected=None, gift_used=None, now=None):
    requirements = sorted({rid for aid, rule in rules().items()
                           if aid not in state.wardrobe_achievements
                           and (collected is None or 'requirement_kind' not in rule
                                and any(fid == collected for _, fid in rule['requirements']))
                           and (gift_used is None or rule.get('gift_template') == gift_used)
                           and eligible(rule, state, career, now=now)
                           for rid, _ in rule['requirements']})
    return [build_requirement_refresh(requirements[i:i + MAX_REFRESH])
            for i in range(0, len(requirements), MAX_REFRESH)]


def book_refresh_packets(state, career, learned_book):
    requirements = {rid for aid, rule in rules().items()
                    if aid not in state.wardrobe_achievements
                    and rule.get('requirement_kind') == 'book'
                    and any(book == learned_book for _, book in rule['requirements'])
                    and eligible(rule, state, career)
                    for rid, _ in rule['requirements']}
    # 原动作收藏原子条件与住宅物件成就分别使用不同的请求 ID。
    if learned_book == 2020078:
        requirements.add(26979)
    elif learned_book == 2020079:
        requirements.add(26978)
    return [build_requirement_refresh(sorted(requirements))] if requirements else []


def handle_completion(mall, role, emit, mid, inner, *, gongli=None):
    from native_achievements import handle_completion as complete
    return complete(mall,role,emit,mid,inner,gongli=gongli)
