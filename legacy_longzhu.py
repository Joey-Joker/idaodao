"""Pure original legacy Longzhu catalog and approved local feeding plans.

No Store, packet, combat, clock or filesystem writes. The explicit ready_groups
argument comes from complete parent consumers, never just a deco display list.
"""
import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parent / 'static/longzhu/catalog.json'
CATALOG_SHA256 = '40f6e896d72985a01990f71c790176e36edaea313993854a377c8cdf20364c4f'
COMMCFG_SHA256 = '128740a4a87f77136aebeb3d10f8a1f7f7247fe7d9231545eff9b4e77adf5acb'
MATERIAL_IDS = (180901, 180902, 180903, 180904)
STATE_FIELD = 'legacy'
SAVE_VERSION = 283


class LegacyLongzhuError(ValueError):
    pass


def integer(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise LegacyLongzhuError('Invalid ' + label)
    return value


class LegacyLongzhuCatalog:
    def __init__(self, path=PATH):
        path = Path(path)
        raw = path.read_bytes()
        cfg_raw = path.with_name('commcfg.json').read_bytes()
        if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
            raise LegacyLongzhuError('Original Longzhu catalog SHA mismatch')
        if hashlib.sha256(cfg_raw).hexdigest() != COMMCFG_SHA256:
            raise LegacyLongzhuError('Original Longzhu CommCfg SHA mismatch')
        document = json.loads(raw)
        self.tables = document['tables']
        self.comm = json.loads(cfg_raw)['fields']
        self.by_id = {row['iId']: row for row in self.tables['EquipTeJiTable']}
        self.materials = {row['iItem_id']: row for row in self.tables['TeJiItemTable']}
        self.behaviors = {row['mID']: row for row in self.tables['EquipTeJiBehaviorDecoTable']}
        # These two explicit filters define the96, not bNewTeJi alone.
        group_ids = self.by_id[701]['iFilterGroupIDArray']
        if len(group_ids) != 96 or group_ids != self.by_id[1001]['iFilterGroupIDArray']:
            raise LegacyLongzhuError('Incomplete original legacy target filters')
        self.by_group = {
            group: sorted((row for row in self.by_id.values() if row['iGroup_id'] == group),
                          key=lambda row: row['iLevel'])
            for group in group_ids
        }
        self.by_slot = {}
        for group, rows in self.by_group.items():
            if [row['iLevel'] for row in rows] != list(range(10)):
                raise LegacyLongzhuError('Incomplete original legacy group levels')
            first = rows[0]
            self.by_slot[first['nCareer'], first['nEquipPos']] = group
        self.source_sha256 = document['source_sha256']

    def groups(self, career=None):
        if career is None:
            return tuple(sorted(self.by_group))
        integer(career, 0, 13, 'career')
        return tuple(sorted(group for (owner, _), group in self.by_slot.items() if owner == career))

    def row(self, current):
        integer(current, 1, 2**31 - 1, 'legacy Longzhu ID')
        row = self.by_id.get(current)
        if row is None or row['iGroup_id'] not in self.by_group:
            raise LegacyLongzhuError('Unknown original legacy Longzhu ID')
        return copy.deepcopy(row)

    def material(self, template_id):
        integer(template_id, 1, 2**31 - 1, 'Longzhu material ID')
        mapping = self.materials.get(template_id)
        if mapping is None:
            raise LegacyLongzhuError('不是原旧珑铸材料')
        return dict(mapping=copy.deepcopy(mapping),
                    feed=copy.deepcopy(self.by_id[mapping['nTeji1ID']]))

    def normalize(self, progress):
        if type(progress) is not dict:
            raise LegacyLongzhuError('Invalid legacy Longzhu progress')
        if not progress:
            return dict(groups=[], selected=[])
        if set(progress) != {'groups', 'selected'}:
            raise LegacyLongzhuError('Invalid legacy Longzhu state fields')
        if type(progress['groups']) is not list or type(progress['selected']) is not list:
            raise LegacyLongzhuError('Invalid legacy Longzhu state lists')
        groups = {}
        for record in progress['groups']:
            if type(record) is not dict or set(record) != {'group', 'current', 'exp'}:
                raise LegacyLongzhuError('Invalid legacy Longzhu group record')
            group = integer(record['group'], 1, 2**31 - 1, 'legacy group')
            if group not in self.by_group or group in groups:
                raise LegacyLongzhuError('Unknown or duplicate legacy Longzhu group')
            row = self.row(record['current'])
            if row['iGroup_id'] != group:
                raise LegacyLongzhuError('Legacy Longzhu group/current mismatch')
            exp = integer(record['exp'], 0, max(0, row['iExp'] - 1), 'legacy experience')
            groups[group] = dict(group=group, current=row['iId'], exp=exp)
        selections = {}
        for record in progress['selected']:
            if type(record) is not dict or set(record) != {'career', 'position', 'mode'}:
                raise LegacyLongzhuError('Invalid legacy Longzhu selection')
            career = integer(record['career'], 0, 13, 'selection career')
            position = integer(record['position'], 0, 12, 'selection position')
            key = career, position
            if key not in self.by_slot or key in selections:
                raise LegacyLongzhuError('Unknown or duplicate legacy Longzhu selection')
            if record['mode'] not in ('legacy', 'heart'):
                raise LegacyLongzhuError('Invalid legacy Longzhu mode')
            selections[key] = dict(career=career, position=position, mode=record['mode'])
        return dict(
            groups=[groups[key] for key in sorted(groups)
                    if groups[key]['current'] != key or groups[key]['exp']],
            selected=[selections[key] for key in sorted(selections)
                      if selections[key]['mode'] == 'legacy'])

    def records(self, progress, career):
        value = self.normalize(progress)
        saved = {row['group']: row for row in value['groups']}
        result = []
        for group in self.groups(career):
            first = self.by_group[group][0]
            record = saved.get(group, dict(group=group, current=first['iId'], exp=0))
            result.append(dict(position=first['nEquipPos'], **record))
        return sorted(result, key=lambda row: row['position'])

    def selected_mode(self, progress, career, position):
        integer(career, 0, 13, 'career')
        integer(position, 0, 12, 'Longzhu position')
        value = self.normalize(progress)
        return 'legacy' if any(row['career'] == career and row['position'] == position
                               for row in value['selected']) else 'heart'

    @staticmethod
    def _require_ready(row, ready_groups):
        if row['iLevel'] and row['iGroup_id'] not in ready_groups:
            raise LegacyLongzhuError('该旧珑铸组的完整战斗效果尚未接通，暂不消耗')

    def effects(self, progress, career, *, ready_groups):
        value = self.normalize(progress)
        selected = {row['position'] for row in value['selected'] if row['career'] == career}
        result = []
        for record in self.records(value, career):
            row = self.by_id[record['current']]
            if record['position'] not in selected or not row['iLevel']:
                continue
            self._require_ready(row, ready_groups)
            result.append(dict(
                position=record['position'], group=row['iGroup_id'], current=row['iId'],
                level=row['iLevel'], attr_ids=list(row['iAttrIDArray']),
                # Logical groups: parent must expand ALL original physical rows.
                deco_ids=list(row['iDecoIDArray']),
                behavior_decorators=[copy.deepcopy(self.behaviors[key])
                                     for key in row['iBehaviorDecoIDArray']],
                skill_group_ids=[key for key in (row['decorateSkillGroupId'],
                                                  row['decorateSkillGroupId2']) if key]))
        return result

    def quote_select(self, role, progress, command, now=None, *, ready_groups=()):
        career = integer(role['career'], 0, 13, 'career')
        position = integer(command['slot'], 0, 12, 'Longzhu position')
        if (career, position) not in self.by_slot:
            raise LegacyLongzhuError('此职业部位没有原旧珑铸组')
        mode = command['mode']
        if mode not in ('heart', 'legacy'):
            raise LegacyLongzhuError('Invalid legacy Longzhu mode')
        value = self.normalize(progress)
        if mode == 'legacy':
            record = next(row for row in self.records(value, career) if row['position'] == position)
            row = self.by_id[record['current']]
            if integer(role['level'], 1, 255, 'role level') < row['iUnlockActorLevel']:
                raise LegacyLongzhuError('角色等级不足以使用此旧珑铸')
            self._require_ready(row, ready_groups)
        value['selected'] = [row for row in value['selected']
                             if (row['career'], row['position']) != (career, position)]
        if mode == 'legacy':
            value['selected'].append(dict(career=career, position=position, mode=mode))
        return dict(progress=self.normalize(value), costs={}, consumes=[], materials=[])

    def quote_feed(self, role, progress, command, now=None, *, ready_groups):
        career = integer(role['career'], 0, 13, 'career')
        level = integer(role['level'], 1, 255, 'role level')
        position = integer(command['slot'], 0, 12, 'Longzhu position')
        group = self.by_slot.get((career, position))
        if group is None:
            raise LegacyLongzhuError('此职业部位没有原旧珑铸组')
        value = self.normalize(progress)
        if self.selected_mode(value, career, position) != 'legacy':
            raise LegacyLongzhuError('请先明确选择此部位的旧珑铸')
        requested = integer(command['count'], 1, 65535, 'Longzhu material count')
        container = integer(command['material_container'], 0, 255, 'material container')
        bag_position = integer(command['material_position'], 0, 65535, 'material position')
        if container != 2:
            raise LegacyLongzhuError('珑铸材料须在普通背包')
        inventory = role['inventory']
        if type(inventory) is not list:
            raise LegacyLongzhuError('Missing authoritative Longzhu inventory')
        matches = [item for item in inventory
                   if item['container'] == container and item['position'] == bag_position]
        if len(matches) != 1:
            raise LegacyLongzhuError('指定的旧珑铸材料不存在或位置重复')
        item = matches[0]
        integer(item['subtype'], 0, 0, 'Longzhu material subtype')
        integer(item['flags'], 0, 1, 'Longzhu material flags')
        guid = integer(item['guid'], 1, 2**64 - 1, 'Longzhu material GUID')
        available = integer(item['count'], 1, 65535, 'Longzhu material stack')
        if requested > available:
            raise LegacyLongzhuError('指定材料堆叠数量不足')
        if item['expire_time'] and (now is None or item['expire_time'] <= now):
            raise LegacyLongzhuError('指定的旧珑铸材料已到期或缺少权威时钟')
        feed = self.material(item['template_id'])['feed']
        saved = {row['group']: row for row in value['groups']}
        record = copy.deepcopy(saved.get(group, dict(group=group, current=group, exp=0)))
        remaining, silver, steps = requested, 0, []
        stop_reason = 'requested_count'
        while remaining:
            row = self.by_id[record['current']]
            if row['iLevel'] == 9:
                stop_reason = 'complete'
                break
            if not (group in feed['iFilterGroupIDArray'] and
                    feed['iFeedLevelMin'] <= row['iLevel'] < feed['iFeedLevel'] and
                    feed['iFeedExp'] > 0):
                stop_reason = 'material_boundary'
                break
            target = self.by_group[group][row['iLevel'] + 1]
            # Also gate partial feed: no sale toward an incomplete effect.
            self._require_ready(target, ready_groups)
            if level < target['iUnlockActorLevel']:
                stop_reason = 'actor_level'
                break
            before = record['exp']
            missing = row['iExp'] - before
            units = min(remaining, (missing + feed['iFeedExp'] - 1) // feed['iFeedExp'])
            earned = units * feed['iFeedExp']
            complete = earned >= missing
            fee = row['iCost_money'] if complete else 0
            record['current'] = target['iId'] if complete else row['iId']
            record['exp'] = 0 if complete else before + earned
            steps.append(dict(current=row['iId'], target=record['current'],
                              exp_before=before, exp_after=record['exp'], count=units,
                              gained_exp=min(earned, missing),
                              discarded_exp=max(0, earned - missing), silver=fee))
            silver += fee
            remaining -= units
        consumed = requested - remaining
        if not consumed:
            reasons = {'complete': '该旧珑铸组已满级',
                       'material_boundary': '原材料不适用于当前旧珑铸组或等级',
                       'actor_level': '角色等级不足以升级此旧珑铸'}
            raise LegacyLongzhuError(reasons[stop_reason])
        final = self.by_id[record['current']]
        if final['iLevel'] == 9:
            stop_reason = 'complete'
        elif not (feed['iFeedLevelMin'] <= final['iLevel'] < feed['iFeedLevel']):
            stop_reason = 'material_boundary'
        saved[group] = record
        value['groups'] = list(saved.values())
        return dict(progress=self.normalize(value), costs={'silver_total': silver},
                    consumes=[dict(guid=guid, count=consumed)], materials=[], steps=steps,
                    consumed_count=consumed, requested_count=requested,
                    stop_reason=stop_reason)


@lru_cache(maxsize=1)
def catalog():
    return LegacyLongzhuCatalog()


def normalize(progress):
    return catalog().normalize(progress)


def records(progress, career):
    return catalog().records(progress, career)


def selected_mode(progress, career, position):
    return catalog().selected_mode(progress, career, position)


def quote_feed(role, progress, command, now=None, *, ready_groups):
    return catalog().quote_feed(role, progress, command, now, ready_groups=ready_groups)


def quote_select(role, progress, command, now=None, *, ready_groups=()):
    return catalog().quote_select(role, progress, command, now, ready_groups=ready_groups)


def effects(progress, career, *, ready_groups):
    return catalog().effects(progress, career, ready_groups=ready_groups)
