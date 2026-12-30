"""Original power milestones required by the three Dangjian voucher shelves."""

from functools import cache
import json
from pathlib import Path

from achievement_protocol import build_requirement_refresh

SOURCE = Path(__file__).resolve().parent / 'static/mall/dangjian_gongli_achievement_source_20261118.json'
SHELF_ACHIEVEMENTS = {11153: 7740, 11154: 7741, 11155: 7742}


@cache
def rules():
    data = json.loads(SOURCE.read_bytes())
    if data['schema'] != 'mall-dangjian-gongli-achievement-original-v1':
        raise ValueError('Invalid original power achievement resource')
    definitions = data['definitions']
    requirements = data['requirements']
    result = {}
    for achievement in SHELF_ACHIEVEMENTS.values():
        row = definitions[str(achievement)]['row']
        requirement_id = row['dwAchvReqId1']
        req = requirements[str(requirement_id)]
        if (row['dwAchvId'] != achievement or row['iAchvReqParam1'] != 1 or row['eCareerType'] != -1
            or any(row[f'dwAchvReqId{i}'] for i in range(2, 17)) or row['strLuaVisableCond']
            or row['dwAchvPoint'] or row['eAchvItemRewardType'] or row['eAchvCondType']
            or any(row[f'eAchvRewardType{i}'] for i in range(1, 6))
            or req['dwAchvReqId'] != requirement_id or req['iAchvReqParam1'] <= 0
            or (req['eTimeType'], req['eCountType'], req['eAchvReqType']) != (0, 2, 168)
            or req['achvReqCondition'] or any(req[f'iAchvReqParam{i}'] for i in range(2, 7))):
            raise ValueError('Unsupported power achievement requirement')
        result[achievement] = (requirement_id, req['iAchvReqParam1'])
    return result


def validate_completed(completed):
    if type(completed) is not dict or any(
        type(aid) is not int or aid not in rules() or type(stamp) is not int or not 0 < stamp < 2**32
        for aid, stamp in completed.items()
    ):
        raise ValueError('Invalid power achievement completion record')


def refresh_packets(completed, gongli):
    if gongli is None:
        return []
    ids = [rid for aid, (rid, required) in rules().items() if gongli >= required and aid not in completed]
    return [build_requirement_refresh(ids)] if ids else []
