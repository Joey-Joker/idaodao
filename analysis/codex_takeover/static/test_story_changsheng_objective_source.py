"""长生本门原目标参数及两处区域层门槛的定点source回归。"""
import unittest

from static import probe_story_changsheng_objective_source as probe


class ChangshengObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = probe.audit()

    def test_four_original_rows_and_eight_target_parameters(self):
        a = self.audit
        self.assertEqual(a['scope']['parents'], [28,3420,3421,25111])
        self.assertEqual(a['source']['read_bytes'], 61036)
        self.assertEqual(a['summary']['requests'], 8)
        self.assertEqual(a['summary']['core_target_differences'], 0)
        self.assertEqual(a['summary']['direct_kill_objectives'], 0)
        self.assertEqual(a['summary']['request_kinds'], {'QRT_ENTER_AREA':3,'QRT_COMPLETE_EVENT':2,'QRT_WAIT':1,'QRT_NPC_TALK':2})

    def test_original_npcs_and_wait_seconds(self):
        a = self.audit
        self.assertEqual(a['summary']['npc_parameter_differences'], 0)
        talks = [r for r in a['objectives'] if r['source_target']['kind']=='QRT_NPC_TALK']
        self.assertEqual([(r['source_target']['target'],r['current_target']['instance']) for r in talks],
                         [(20130116,122),(20130027,4)])
        self.assertEqual(a['runtime_contract']['wait_seconds']['seconds'],15)
        self.assertEqual({e['event'] for e in a['runtime_contract']['scene_links']},{18941,18942})
        self.assertEqual({(s['quest'],s['plane'],s['event']) for s in a['runtime_contract']['current_scenes'].values()},
                         {(17954,620521,18941),(17956,620522,18942)})

    def test_acceptance_prerequisites_and_exclusions(self):
        a = self.audit
        for qid, previous in zip(probe.PARENTS, (10,28,3420,3421), strict=True):
            p = a['parents'][str(qid)]
            self.assertEqual(p['prerequisites'][probe.FORWARD[0]],[previous])
            self.assertTrue(all(not p['prerequisites'][f] for f in probe.FORWARD[1:]))
            self.assertEqual(p['acceptance']['enCareer'],'CHANGSHENG' if qid in (28,25111) else 'ANY_MARTIALART')
            for key in ('nMinLevel','nLevel','nMaxLevel','dwAcceptNpcID','dwCommitNpcID','dwMapIdConditon','dwAreaIdCondition'):
                self.assertEqual(p['acceptance'][key],'0')
            self.assertEqual((p['acceptance']['bAutoAccept'],p['acceptance']['bAutoCommit']),('true','true'))
        bridge = a['parents']['25111']
        self.assertEqual(set(bridge['blocked_if_committed']),{25091,25092,25100,25101,25102,25103,25104,25105,25106,25108,25109,25110,25112})
        self.assertEqual(bridge['blocked_if_accepted'],[25093,25094,25095,25096,25098])
        prefix = {10,*a['scope']['stage_order']}
        self.assertFalse(prefix & set(bridge['blocked_if_committed']))
        self.assertFalse(prefix & set(bridge['blocked_if_accepted']))
        self.assertEqual(a['parents']['28']['acceptance']['acceptEvent'],'TranferActor(1094)')

    def test_draft_preserves_original_area_and_rejects_other_layer(self):
        for gate in self.audit['area_gate_probe']:
            with self.subTest(stage=gate['stage']):
                self.assertTrue(gate['draft_at_original_center'])
                self.assertFalse(gate['draft_at_other_layer'])
                self.assertTrue(gate['outside_rejected'])
        diff = self.audit['integration_draft']['diff']
        if diff:
            self.assertEqual([line for line in diff.splitlines() if line.startswith('-') and not line.startswith('---')],
                             ['-            "layer": 1','-            "layer": 1'])
            self.assertEqual([line for line in diff.splitlines() if line.startswith('+') and not line.startswith('+++')],
                             ['+            "layer": 0','+            "layer": 0'])


class ChangshengAreaLayerContractTests(unittest.TestCase):
    def check_original_layer(self, stage):
        a = probe.audit()
        row, = [r for r in a['objectives'] if r['stage']==stage]
        area = row['original_area']
        layer = int(area['AlignedLayer'])
        self.assertTrue(probe.original_area_gate(row['current_target'],area,layer),
                        f"stage{stage}: 原map{row['source_target']['target']}/Area{area['AreaID']} "
                        f"AlignedLayer={layer}圆心被当前layer={row['current_target']['layer']}门槛拒绝")

    def test_17953_original_area_80012_layer(self):
        self.check_original_layer(17953)

    def test_17955_original_area_80007_layer(self):
        self.check_original_layer(17955)

    def test_original_areas_bridge_layer_persistence_and_duplicate(self):
        import copy

        from career_session import create_career_handlers
        from native_purchase_store import PurchaseStore
        from npc_terrain import TerrainBridge
        import quest_protocol as quest
        from static import test_career_session_integration as fixture
        from static import test_story_opening as opening
        from static.world_mobs.test_world_mob_runtime import Clock
        from story_opening import PAID, SCHOOL_PATHS

        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.addCleanup(lambda: flow.session.close())
        flow.session.close()
        clock = Clock()
        messages = []
        terrain = TerrainBridge(clock)
        terrain.bind(messages.append)
        flow.session = flow.fixture.session = create_career_handlers(
            fixture.CANDIDATE,
            lambda *args, **kwargs: flow.fixture.events.append((args, kwargs)),
            terrain=terrain, partner_record_projection=fixture.partner_record_projection)[0]
        flow.fixture.login(flow.session)
        story, _x, _y = flow.start_school_area(12, 17953)
        world = flow.session.npcs
        world.clock = flow.session.calendar.force_quick.clock = clock
        self.assertTrue(flow.store.path.is_relative_to(flow.fixture.root))
        self.assertEqual((flow.session.role['career'], flow.session.role['level']), (12, 1))
        self.assertTrue(flow.session.scene_ready)
        self.assertEqual((world.map_id, flow.session.travel.location['map_id']), (10091, 10091))
        self.assertIsNone(flow.store.state.travel['instance'])
        self.assertIsNone(flow.store.state.travel['pending'])
        areas = {int(a.attrib['AreaID']): a.attrib for a in probe.element(
            (probe.ROOT / probe.AREA_FILES[10091]).read_bytes()).find('m_vecArea')}

        for stage, area_id in ((17953, 80012), (17955, 80007)):
            with self.subTest(stage=stage, area=area_id):
                # 独立检查点仅定位待测桥段；前序奖励凭据按既有存档契约保留。
                if stage != 17953:
                    state = copy.deepcopy(flow.store.state)
                    path = SCHOOL_PATHS[12]
                    state.story_opening.update(quest=stage, bits=0, since=int(clock()),
                        receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in PAID])
                    flow.store._commit(state)
                area = areas[area_id]
                self.assertEqual(area['AlignedLayer'], '0')
                x, y, z = (int(area[key]) for key in ('PosX', 'PosY', 'PosZ'))
                before = copy.deepcopy(flow.store.state)
                saved = flow.store.path.read_bytes()

                for layer in (1, 0):
                    sample = dict(terrain.context, kind='npc_player_sample',
                        position=[x, y, z // 2, layer], physical_position=[x, y, z], z_factor=2)
                    self.assertFalse(terrain.receive(dict(sample, map_id=10034)))
                    self.assertTrue(terrain.receive(sample))
                    self.assertEqual(world._refresh_native_position(), sample)
                    self.assertEqual(world.position, (x, y, z // 2, layer))
                    self.assertEqual(world.physical_position, (x, y, z))
                    self.assertEqual(world.map_id, 10091)
                    self.assertIsNone(flow.store.state.travel['instance'])
                    self.assertIsNone(flow.store.state.travel['pending'])
                    packets = story.poll()
                    if layer == 1:
                        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
                        self.assertEqual(flow.store.state.story_opening, before.story_opening)
                        self.assertEqual(flow.store.path.read_bytes(), saved)
                    else:
                        self.assertEqual(packets, [quest.build_events([(1, (stage, 0, 1, None))])])
                        self.assertEqual((flow.store.state.story_opening['quest'],
                                          flow.store.state.story_opening['bits']), (stage, 1))
                        self.assertNotEqual(flow.store.path.read_bytes(), saved)
                    self.assertEqual(flow.store.state.wallets, before.wallets)
                    self.assertEqual(flow.store.state.actor_experience, before.actor_experience)
                    self.assertEqual(flow.store.state.receipts, before.receipts)
                    self.assertEqual(flow.store.state.story_opening['receipt'], before.story_opening['receipt'])

                committed = flow.store.path.read_bytes()
                self.assertTrue(terrain.receive(sample))
                self.assertEqual(story.poll(), [])
                self.assertEqual(story.poll(), [])
                self.assertEqual(flow.store.path.read_bytes(), committed)
                restored = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
                expected = copy.deepcopy(before.story_opening)
                expected['bits'] = 1
                self.assertEqual(restored.story_opening, expected)
                self.assertEqual(restored.wallets, before.wallets)
                self.assertEqual(restored.actor_experience, before.actor_experience)
                self.assertEqual(restored.receipts, before.receipts)
                self.assertEqual(restored.powers, before.powers)
                self.assertEqual(flow.store.path.read_bytes(), committed)


if __name__ == '__main__':
    unittest.main()
