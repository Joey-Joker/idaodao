import hashlib
from dataclasses import replace
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import native_ranking_reward_catalog as catalog_module


class RankingRewardCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rank_cfg_blob = ROOT.parent / 'server_build' / 'out' / 'tablebin_decomp.bin'
        cls.catalog = catalog_module.load_catalog(rank_cfg_path=cls.rank_cfg_blob)
        cls.resources = ROOT / 'static' / 'gifts'

    def test_source_resources_match_recorded_identities_and_inventory(self):
        reward_path = self.resources / catalog_module.RANK_REWARD_FILE
        show_path = self.resources / catalog_module.RANK_REWARD_SHOW_FILE
        self.assertEqual(hashlib.sha256(reward_path.read_bytes()).hexdigest(),
                         '562e8535ef8acd0cf7e8ab8687b4cd80591bc47b53c64fbd479d603f3c9379dd')
        self.assertEqual(hashlib.sha256(show_path.read_bytes()).hexdigest(),
                         '11fe06f3034bab616d9de992f49201235eeaa6e02b3b2e9875c263519e734982')
        self.assertEqual(len(self.catalog.rules), 297)
        self.assertEqual(len({rule.rank_type for rule in self.catalog.rules}), 82)
        self.assertEqual(sum(rule.enabled is False for rule in self.catalog.rules), 6)
        self.assertEqual(sum(rule.enabled is True for rule in self.catalog.rules), 291)
        self.assertEqual(sum(rule.enabled is None for rule in self.catalog.rules), 0)
        self.assertEqual(sum(len(rule.displays) for rule in self.catalog.rules), 87)
        self.assertEqual(sum(bool(rule.displays) for rule in self.catalog.rules), 83)
        show_path = self.resources / catalog_module.RANK_REWARD_SHOW_FILE
        show_root = ElementTree.fromstring(
            show_path.read_text(encoding='utf-8').replace('[XlsProp]', 'XlsProp'))
        show_rows = tuple(row.attrib for row in show_root.iter('m_Items')
                          if 'nRewardId' in row.attrib)
        reward_ids = {rule.reward_id for rule in self.catalog.rules}
        self.assertEqual(len(show_rows), 87)
        self.assertEqual(len({int(row['nRewardId']) for row in show_rows}), 83)
        self.assertTrue({int(row['nRewardId']) for row in show_rows} <= reward_ids)
        self.assertEqual(len(self.catalog.rank_configs), 249)
        self.assertEqual(sum(config.has_reward is True
                             for config in self.catalog.rank_configs.values()), 117)
        self.assertEqual(sum(config.has_reward is False
                             for config in self.catalog.rank_configs.values()), 2)
        self.assertEqual(sum(config.has_reward is None
                             for config in self.catalog.rank_configs.values()), 130)
        self.assertEqual(sum(config.reward_group_id is not None
                             for config in self.catalog.rank_configs.values()), 118)
        self.assertIs(self.catalog.rank_configs[151].block_reward_send, True)
        self.assertIsNone(self.catalog.rank_configs[158].block_reward_send)

    def test_rank_cfg_is_read_from_the_original_offset_and_length(self):
        path = self.rank_cfg_blob
        with path.open('rb') as stream:
            stream.seek(catalog_module.RANK_CFG_OFFSET)
            raw = stream.read(catalog_module.RANK_CFG_LENGTH)
        self.assertEqual(len(raw), 106374)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '811fa4e3cd9be9432801a79e937d7aa76396f7c47ba1f5dc930f15ba0443af53')
        self.assertTrue(self.catalog.rank_configs[158].has_reward)
        self.assertEqual(self.catalog.rank_configs[158].reward_group_id, 32)

    def test_default_config_source_uses_shared_xml_catalog_attributes(self):
        shared = ModuleType('native_ranking_catalog')
        attributes = {'iRankType': '158', 'iRankTypeName': 'RANKING_BOARD_HIGHEST_GONGLI',
                      'bHasReward': 'TRUE', 'iRewardGroupID': '32'}
        shared.catalog = lambda: {158: attributes}
        with patch.dict(sys.modules, {'native_ranking_catalog': shared}):
            loaded = catalog_module.load_catalog(resource_dir=self.resources)
        self.assertEqual(len(loaded.rank_configs), 1)
        self.assertEqual(loaded.rank_configs[158].native_name, 'RANKING_BOARD_HIGHEST_GONGLI')
        self.assertEqual(loaded.rank_configs[158].reward_group_id, 32)

    def test_exact_rank_and_level_ranges_select_the_item_and_show_row(self):
        resolution = self.catalog.resolve(158, 1, 1)
        self.assertEqual(resolution.status, 'matched_claim_mode_unknown')
        self.assertEqual(resolution.rule.reward_id, 4220)
        self.assertEqual(resolution.rule.rewards, (catalog_module.RewardItem(20201127, 1, True),))
        self.assertEqual(len(resolution.rule.displays), 1)
        display, = resolution.rule.displays
        self.assertEqual((display.page_name, display.subpage_name, display.reward_name),
                         ('功力榜', '总榜奖励', '第1名'))
        self.assertEqual(self.catalog.resolve(158, 2, 1).rule.reward_id, 4221)
        self.assertEqual(self.catalog.resolve(39, 1, 49).status, 'no_matching_rule')
        money = self.catalog.resolve(39, 1, 50)
        self.assertEqual(money.status, 'matched_claim_mode_unknown')
        self.assertEqual(money.rule.rewards[0], catalog_module.RewardMoney('MONEY_SHENFULING', 600))

    def test_off_rules_are_not_selected(self):
        for disabled in (rule for rule in self.catalog.rules if rule.enabled is False):
            isolated = replace(self.catalog, rules=(disabled,))
            result = isolated.resolve(disabled.rank_type, disabled.rank_from, disabled.level_from)
            self.assertEqual(result.status, 'disabled')
            self.assertEqual(result.rule.reward_id, disabled.reward_id)

    def test_overlapping_rules_are_reported_without_selecting_one(self):
        rule, = (rule for rule in self.catalog.rules if rule.reward_id == 4220)
        duplicate = replace(rule, reward_id=999999)
        conflicted = replace(self.catalog, rules=(rule, duplicate))
        result = conflicted.resolve(rule.rank_type, rule.rank_from, rule.level_from)
        self.assertEqual(result.status, 'ambiguous_rules')
        self.assertEqual(result.candidates, (4220, 999999))
        self.assertIsNone(result.rule)

    def test_all_resource_interval_intersections_have_no_hidden_conflicts(self):
        by_type = {}
        for rule in self.catalog.rules:
            by_type.setdefault(rule.rank_type, []).append(rule)
        for rank_type, rules in by_type.items():
            ranks = {rule.rank_from for rule in rules}
            levels = {rule.level_from for rule in rules}
            for rank in ranks:
                for level in levels:
                    with self.subTest(rank_type=rank_type, rank=rank, level=level):
                        self.assertNotEqual(
                            self.catalog.resolve(rank_type, rank, level).status,
                            'ambiguous_rules')

    def test_every_rule_includes_each_rank_and_level_boundary(self):
        for rule in self.catalog.rules:
            config = self.catalog.rank_configs[rule.rank_type]
            for rank in (rule.rank_from, rule.rank_to):
                for level in (rule.level_from, rule.level_to):
                    with self.subTest(reward=rule.reward_id, rank=rank, level=level):
                        result = self.catalog.resolve(rule.rank_type, rank, level)
                        if config.has_reward is None:
                            self.assertEqual(result.status, 'rank_type_reward_unspecified')
                            self.assertIsNone(result.rule)
                        else:
                            self.assertIs(result.rule, rule)
                            expected = ('disabled' if rule.enabled is False else
                                        'unsupported_rule' if rule.issues else
                                        'matched_claim_mode_unknown')
                            self.assertEqual(result.status, expected)

    def test_every_isolated_rule_excludes_values_outside_its_ranges(self):
        for rule in self.catalog.rules:
            config = self.catalog.rank_configs[rule.rank_type]
            if config.has_reward is not True:
                continue
            isolated = replace(self.catalog, rules=(rule,))
            outside = ((rule.rank_from - 1, rule.level_from),
                       (rule.rank_to + 1, rule.level_from),
                       (rule.rank_from, rule.level_from - 1),
                       (rule.rank_from, rule.level_to + 1))
            for rank, level in outside:
                with self.subTest(reward=rule.reward_id, rank=rank, level=level):
                    result = isolated.resolve(rule.rank_type, rank, level)
                    self.assertEqual(result.status, 'invalid_query' if min(rank, level) < 1
                                     else 'no_matching_rule')
                    self.assertIsNone(result.rule)

    def test_unrecognized_binding_values_remain_unsupported(self):
        for rule in (rule for rule in self.catalog.rules
                     if any(issue.startswith('unknown_item_binding_slot_') for issue in rule.issues)):
            result = replace(self.catalog, rules=(rule,)).resolve(
                rule.rank_type, rule.rank_from, rule.level_from)
            self.assertEqual(result.status, 'unsupported_rule')
            self.assertTrue(any(issue.startswith('unknown_item_binding_slot_')
                                for issue in result.rule.issues))

    def test_manual_claim_mode_is_not_inferred_from_resource_fields(self):
        self.assertTrue(all(rule.manual_claim is None for rule in self.catalog.rules))
        blocked = next(rule for rule in self.catalog.rules if rule.rank_type == 151)
        self.assertIs(self.catalog.rank_configs[151].block_reward_send, True)
        self.assertIsNone(blocked.manual_claim)
        for filename, container in ((catalog_module.RANK_REWARD_FILE, 'RankRewardTable'),
                                    (catalog_module.RANK_REWARD_SHOW_FILE, 'RankRewardShowTable')):
            source = (self.resources / filename).read_text(encoding='utf-8')
            rows = ElementTree.fromstring(source.replace('[XlsProp]', 'XlsProp')).find(container)
            self.assertTrue(all(not ({'manual', 'claim'} & {key.lower() for key in row.attrib})
                                for row in rows.iter('m_Items')))
        cfg_path = ROOT.parent / 'server_build' / 'out' / 'tablebin_decomp.bin'
        with cfg_path.open('rb') as stream:
            stream.seek(catalog_module.RANK_CFG_OFFSET)
            raw = stream.read(catalog_module.RANK_CFG_LENGTH)
        cfg = ElementTree.fromstring(raw.decode('utf-8').replace('[XlsProp]', 'XlsProp'))
        self.assertTrue(all(not ({'manual', 'claim'} & {key.lower() for key in row.attrib})
                            for row in cfg.iter('m_Items')))

    def test_rank_config_and_invalid_query_gates(self):
        config = next(config for config in self.catalog.rank_configs.values()
                      if config.has_reward is False)
        self.assertEqual(self.catalog.resolve(config.rank_type, 1, 1).status,
                         'rank_type_has_no_reward')
        unspecified = next(config for config in self.catalog.rank_configs.values()
                           if config.has_reward is None)
        self.assertEqual(self.catalog.resolve(unspecified.rank_type, 1, 1).status,
                         'rank_type_reward_unspecified')
        self.assertEqual(self.catalog.resolve(0x7fffffff, 1, 1).status, 'unknown_rank_type')
        self.assertEqual(self.catalog.resolve(158, 0, 1).status, 'invalid_query')
        self.assertEqual(self.catalog.resolve('158', 1, 1).status, 'invalid_query')

    def test_runtime_catalog_loader_is_cached(self):
        catalog_module.catalog.cache_clear()
        sentinel = object()
        try:
            with patch.object(catalog_module, 'load_catalog', return_value=sentinel) as loader:
                self.assertIs(catalog_module.catalog(), sentinel)
                self.assertIs(catalog_module.catalog(), sentinel)
                loader.assert_called_once_with()
        finally:
            catalog_module.catalog.cache_clear()


if __name__ == '__main__':
    unittest.main()
