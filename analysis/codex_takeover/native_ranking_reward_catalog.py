"""Exact resource catalog for ranking rewards; it does not grant or settle rewards."""
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent
RANK_REWARD_FILE = 'Data_Table_Rank_RankRewardTable.xml'
RANK_REWARD_SHOW_FILE = 'Data_Table_Rank_RankRewardShowTable.xml'
RANK_CFG_OFFSET = 1731821958
RANK_CFG_LENGTH = 106374


@dataclass(frozen=True)
class RewardItem:
    template_id: int
    quantity: int
    bound: bool | None


@dataclass(frozen=True)
class RewardMoney:
    money_type: str
    quantity: int


@dataclass(frozen=True)
class RewardDisplay:
    page_id: int
    page_name: str
    subpage_id: int
    subpage_name: str
    reward_name: str
    reward_desc: str


@dataclass(frozen=True)
class RewardRule:
    reward_id: int
    rank_type: int
    enabled: bool | None
    rank_from: int
    rank_to: int
    level_from: int
    level_to: int
    rank_name: str
    rewards: tuple[RewardItem | RewardMoney, ...]
    displays: tuple[RewardDisplay, ...]
    manual_claim: bool | None
    issues: tuple[str, ...]


@dataclass(frozen=True)
class RankConfig:
    rank_type: int
    native_name: str
    has_reward: bool | None
    reward_group_id: int | None
    block_reward_send: bool | None


@dataclass(frozen=True)
class Resolution:
    status: str
    rule: RewardRule | None = None
    candidates: tuple[int, ...] = ()


@dataclass(frozen=True)
class RewardCatalog:
    rules: tuple[RewardRule, ...]
    rank_configs: Mapping[int, RankConfig]

    def resolve(self, rank_type: int, rank: int, actor_level: int) -> Resolution:
        if type(rank_type) is not int or type(rank) is not int or type(actor_level) is not int:
            return Resolution('invalid_query')
        if rank < 1 or actor_level < 1:
            return Resolution('invalid_query')
        config = self.rank_configs.get(rank_type)
        if config is None:
            return Resolution('unknown_rank_type')
        if config.has_reward is False:
            return Resolution('rank_type_has_no_reward')
        if config.has_reward is None:
            return Resolution('rank_type_reward_unspecified')
        matches = tuple(rule for rule in self.rules
                        if rule.rank_type == rank_type
                        and rule.rank_from <= rank <= rule.rank_to
                        and rule.level_from <= actor_level <= rule.level_to)
        if not matches:
            return Resolution('no_matching_rule')
        if len(matches) != 1:
            return Resolution('ambiguous_rules', candidates=tuple(rule.reward_id for rule in matches))
        rule, = matches
        if rule.enabled is False:
            return Resolution('disabled', rule)
        if rule.enabled is None:
            return Resolution('unknown_switch', rule)
        if rule.issues:
            return Resolution('unsupported_rule', rule)
        return Resolution('matched_claim_mode_unknown', rule)


def _xml_rows(path, container):
    source = path.read_text(encoding='utf-8').replace('[XlsProp]', 'XlsProp')
    root = ElementTree.fromstring(source)
    table = root.find(container)
    if table is None:
        raise ValueError(f'Missing {container} in {path.name}')
    return tuple(row.attrib for row in table.iter('m_Items') if row.get('iId') or row.get('nRewardId'))


def _integer(row, key):
    value = row.get(key)
    if value is None or not value.isascii() or not value.isdecimal():
        raise ValueError(f'Invalid {key}: {value!r}')
    return int(value)


def _rank_config_rows(rows):
    configs = {}
    for rank_type, attributes in rows:
        if type(rank_type) is not int or _integer(attributes, 'iRankType') != rank_type:
            raise ValueError(f'RankCfgTable key does not match its rank type: {rank_type!r}')
        has_reward = attributes.get('bHasReward')
        if has_reward not in (None, 'TRUE', 'FALSE'):
            raise ValueError(f'Unknown bHasReward value for rank type {rank_type}: {has_reward}')
        block_send = attributes.get('bBlockRewardSend')
        if block_send not in (None, 'TRUE', 'FALSE'):
            raise ValueError(f'Unknown bBlockRewardSend value for rank type {rank_type}: {block_send}')
        group_ids = {attributes[key] for key in ('iRewardGroupID', 'iRewardGroupId')
                     if key in attributes}
        if len(group_ids) > 1:
            raise ValueError(f'Conflicting reward group IDs for rank type {rank_type}')
        group_id = int(next(iter(group_ids))) if group_ids else None
        if rank_type in configs:
            raise ValueError(f'Duplicate RankCfgTable rank type {rank_type}')
        configs[rank_type] = RankConfig(rank_type, attributes['iRankTypeName'],
                                        None if has_reward is None else has_reward == 'TRUE', group_id,
                                        None if block_send is None else block_send == 'TRUE')
    return MappingProxyType(configs)


def _rank_configs(path=None):
    if path is None:
        from native_ranking_catalog import catalog as rank_catalog

        return _rank_config_rows(rank_catalog().items())
    with path.open('rb') as stream:
        stream.seek(RANK_CFG_OFFSET)
        source = stream.read(RANK_CFG_LENGTH)
    if len(source) != RANK_CFG_LENGTH:
        raise ValueError('Truncated original RankCfgTable resource')
    root = ElementTree.fromstring(source.decode('utf-8').replace('[XlsProp]', 'XlsProp'))
    return _rank_config_rows(((_integer(row.attrib, 'iRankType'), row.attrib)
                              for row in root.iter('m_Items')
                              if 'iRankType' in row.attrib))


def _reward_slots(row):
    rewards = []
    issues = []
    for slot in range(1, 6):
        kind_key = f'eRewardType{slot}'
        keys = (kind_key, f'eRewardMoneyType{slot}', f'iItemId{slot}',
                f'iItemCount{slot}', f'bItemBound{slot}')
        if not any(key in row for key in keys):
            continue
        kind = row.get(kind_key)
        if kind == 'RANK_REWARD_ITEM':
            template = row.get(f'iItemId{slot}')
            quantity = row.get(f'iItemCount{slot}')
            bound = row.get(f'bItemBound{slot}')
            if template is None or quantity is None:
                issues.append(f'incomplete_item_slot_{slot}')
                continue
            if not template.isascii() or not template.isdecimal() or int(template) < 1:
                issues.append(f'invalid_item_id_slot_{slot}')
                continue
            if not quantity.isascii() or not quantity.isdecimal() or int(quantity) < 1:
                issues.append(f'invalid_item_count_slot_{slot}')
                continue
            if bound not in ('TRUE', 'FALSE'):
                issues.append(f'unknown_item_binding_slot_{slot}:{bound}')
                binding = None
            else:
                binding = bound == 'TRUE'
            rewards.append(RewardItem(int(template), int(quantity), binding))
        elif kind == 'RANK_REWARD_MONEY':
            money_type = row.get(f'eRewardMoneyType{slot}')
            quantity = row.get(f'iItemCount{slot}')
            if not money_type or quantity is None or not quantity.isascii() or not quantity.isdecimal():
                issues.append(f'incomplete_money_slot_{slot}')
                continue
            rewards.append(RewardMoney(money_type, int(quantity)))
        else:
            issues.append(f'unknown_reward_type_slot_{slot}:{kind}')
    if not rewards and not issues:
        issues.append('no_reward_slots')
    return tuple(rewards), tuple(issues)


def load_catalog(resource_dir: Path | None = None, rank_cfg_path: Path | None = None) -> RewardCatalog:
    resource_dir = Path(resource_dir) if resource_dir is not None else ROOT / 'static' / 'gifts'
    rank_cfg_path = Path(rank_cfg_path) if rank_cfg_path is not None else None
    show_rows = _xml_rows(resource_dir / RANK_REWARD_SHOW_FILE, 'RankRewardShowTable')
    displays = {}
    for row in show_rows:
        reward_id = _integer(row, 'nRewardId')
        displays.setdefault(reward_id, []).append(RewardDisplay(
            _integer(row, 'nPageId'), row['szPageName'],
            _integer(row, 'nSubPageId'), row['szSubPageName'],
            row['szRewardName'], row['szRewardDesc']))

    rules = []
    seen_ids = set()
    for row in _xml_rows(resource_dir / RANK_REWARD_FILE, 'RankRewardTable'):
        reward_id = _integer(row, 'iId')
        if reward_id in seen_ids:
            raise ValueError(f'Duplicate ranking reward ID {reward_id}')
        seen_ids.add(reward_id)
        switch = row['iRankRewardSwitch']
        enabled = {'RANK_REWARD_SWITCH_ON': True,
                   'RANK_REWARD_SWITCH_OFF': False}.get(switch)
        rewards, issues = _reward_slots(row)
        if enabled is None:
            issues += (f'unknown_reward_switch:{switch}',)
        rules.append(RewardRule(
            reward_id, _integer(row, 'iRankType'), enabled,
            _integer(row, 'iFromRankId'), _integer(row, 'iToRankId'),
            _integer(row, 'iFromActorLevel'), _integer(row, 'iToActorLevel'),
            row['szRankName'], rewards, tuple(displays.get(reward_id, ())),
            None, issues))
    return RewardCatalog(tuple(rules), _rank_configs(rank_cfg_path))


@lru_cache(maxsize=1)
def catalog() -> RewardCatalog:
    return load_catalog()
