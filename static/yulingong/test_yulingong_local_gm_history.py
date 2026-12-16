"""GM v7本地荣誉只读接线；不创建Coordinator、浏览器或角色存档。"""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
import gm_core as gm
import yulingong_history as history
from yulingong_catalog import campaign_nodes


class HistorySnapshotTests(unittest.TestCase):
    def test_real_empty_projection_and_remote_lists_are_read_only(self):
        state = NS(travel={})
        before = copy.deepcopy(state.__dict__)
        panel = history.panel_snapshot(state)
        self.assertEqual((panel['highest_level'], panel['highest_master_node_id']), (0, 0))
        for key in ('first_pass', 'unrecorded_cleared_nodes', 'final_best',
                    'rankings', 'world_first_pass'):
            self.assertEqual(panel[key], [])
        panel['rankings'].append({'fake': True})
        self.assertEqual(history.panel_snapshot(state)['rankings'], [])
        self.assertEqual(state.__dict__, before)

    def test_legacy_clear_keeps_unknown_date_and_final_score(self):
        state = NS(travel={'yulingong': {'cleared_nodes': [campaign_nodes(2)[1]],
            'local': {'final': {'102:343': dict(affixes=[], boss_value=0,
                                              highest_score=0, best_run=dict(
                                                  affixes=[], boss_value=0, score=0))}}}})
        before = copy.deepcopy(state.__dict__)
        panel = history.panel_snapshot(state)
        self.assertEqual((panel['highest_level'], panel['highest_master_node_id']),
                         (2, campaign_nodes(2)[1]))
        self.assertEqual(panel['first_pass'], [])
        self.assertEqual(panel['unrecorded_cleared_nodes'], [campaign_nodes(2)[1]])
        self.assertEqual(panel['final_best'], [dict(route_id=102, node_id=343, score=0, at=None)])
        self.assertEqual(state.__dict__, before)

    def test_gm_snapshot_delegates_exact_state_and_propagates_projection_errors(self):
        state = NS(items=[], equipped=[], installed_bags=[], bag_slots=32,
                   wallets={}, ready_at={}, travel={})
        mall = NS(store=NS(state=state), catalog=NS(),
                  items=NS(bag=NS(effect_handler=NS(powers={}))))
        role, profile = dict(actor_id=1, name='只读专项', level=1), dict(name='测试', skills=[], primary=[0]*6, fight=[0]*169)
        before = copy.deepcopy(state.__dict__)
        projection = Mock(wraps=history.panel_snapshot)
        with patch('gm_features.item_catalog', return_value={}), \
                patch('gm_features.supplement', side_effect=lambda *args: {'presets': {}}), \
                patch('yulingong_smelter.panel_snapshot', return_value={}), \
                patch.object(history, 'panel_snapshot', projection):
            result = gm.snapshot(mall, role, profile, True)
            self.assertEqual(result['yulingong_history']['policy'], 'local-yulingong-history-v1')
            self.assertEqual(result['gm_version'], 8)
            projection.assert_called_once_with(state)
            for key in ('yulingong_season', 'yulingong_final', 'yulingong_growth'):
                self.assertIn(key, result)
            projection.side_effect = OSError('history projection error')
            with self.assertRaisesRegex(OSError, 'history projection error'):
                gm.snapshot(mall, role, profile, False)
        self.assertEqual(state.__dict__, before)


class HistoryUIReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (CORE / 'gm_ui.js').read_bytes()
        cls.ui = cls.raw.decode('utf8').replace('\r\n', '\n')

    def function(self, name):
        match = re.search(r'^(?:async )?function ' + re.escape(name) + r'\([^\n]*',
                          self.ui, re.M)
        self.assertIsNotNone(match, name)
        return match.group() if match.group().endswith('}') else self.ui[
            match.start():self.ui.index('\n}', match.end()) + 2]

    def test_crlf_read_only_card_and_existing_controls_are_preserved(self):
        self.assertEqual(self.raw.count(b'\n'), self.raw.count(b'\r\n'))
        card = next(line for line in self.ui.splitlines()
                    if 'id="yulingong-history-controls"' in line)
        self.assertNotIn('<button', card)
        for label in ('本地荣誉', '首通时间', '终局最高纪录', '远端排行榜', '世界首通'):
            self.assertIn(label, card)
        control = self.function('historyControl')
        for call in ('submit(', 'api(', 'fetch(', 'randomUUID'):
            self.assertNotIn(call, control)
        for name in ('draw', 'controls'):
            for call in ('historyControl();', 'seasonControl();', 'finalControl();', 'growthControl();'):
                self.assertIn(call, self.function(name))

    def test_node_vm_exact_dates_unknown_dates_zero_scores_and_actor_isolation(self):
        state = NS(travel={'yulingong': {'cleared_nodes': [campaign_nodes(2)[1]],
            'local': {'history': history.initial()}}})
        records = state.travel['yulingong']['local']['history']
        records['first_pass'] = {'1': dict(route_id=1, at=0),
                                 '343': dict(route_id=102, at=None)}
        records['final_best'] = {'102:343': dict(score=0, at=0)}
        panel = history.panel_snapshot(state)
        snippets = '\n'.join(self.function(name) for name in ('historyTime', 'historyControl'))
        program = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const panel=__PANEL__,nodes=new Map();
const sandbox={state:{selected:{actor_id:'1',online:false,yulingong_history:panel}},actor:'1',
 $:id=>{if(!nodes.has(id))nodes.set(id,{textContent:'',innerHTML:''});return nodes.get(id)},
 esc:value=>String(value).replaceAll('<','&lt;')};
const context=vm.createContext(sandbox);vm.runInContext(__SNIPPETS__,context);
const draw=()=>vm.runInContext('historyControl()',context);
const node=id=>sandbox.$('yulingong-history-'+id);
draw();
assert.ok(node('summary').textContent.includes('最高已通难度 '+panel.highest_level));
assert.ok(node('summary').textContent.includes('大统领 '+panel.highest_master_node_id));
assert.match(node('first').innerHTML,/路线 1 · 节点 1/);
assert.ok(node('first').innerHTML.includes(new Date(0).toLocaleString('zh-CN')));
assert.match(node('first').innerHTML,/节点 343.*时间未知/);
for(const id of panel.unrecorded_cleared_nodes)assert.ok(node('first').innerHTML.includes('节点 '+id));
assert.match(node('first').innerHTML,/已通，首通时间未知/);
assert.match(node('final').innerHTML,/路线 102 · 节点 343.*0 分/);
for(const id of ['rankings','world'])assert.equal(node(id).textContent,'');
assert.equal(panel.rankings.length,0);assert.equal(panel.world_first_pass.length,0);
sandbox.actor='2';draw();
for(const id of ['summary','first','final','rankings','world'])assert.equal(node(id)[id==='first'||id==='final'?'innerHTML':'textContent'],'');
sandbox.state=null;draw();assert.match(node('rules').textContent,/等待所选角色/);
process.stdout.write('history read-only UI VM passed\n');
'''
        program = program.replace('__PANEL__', json.dumps(panel, ensure_ascii=False))
        program = program.replace('__SNIPPETS__', json.dumps(snippets, ensure_ascii=False))
        result = subprocess.run(['node', '-'], input=program, cwd=CORE, text=True,
                                encoding='utf8', capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('history read-only UI VM passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
