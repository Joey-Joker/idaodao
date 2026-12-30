"""Offline original-placement and conservative eligibility regression checks."""
from pathlib import Path
import contextlib,hashlib,io,json,math,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from native_world_mob_catalog import WorldMobCatalog,xml

class MobTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=WorldMobCatalog()

    def test_exact_full_mapconfig_wilderness_selection(self):
        self.assertEqual(len(self.catalog.map_ids()),51)
        self.assertTrue({10001,10002,10011,10004,10009,10010,10013}<=set(self.catalog.map_ids()))
        self.assertEqual(self.catalog.coverage['mapconfig_total_rows'],1487)
        self.assertEqual(len(self.catalog.coverage['wild_maps']),73)
        self.assertEqual(len(self.catalog.coverage['missing_monster_point_sources']),22)
        self.assertIsNone(self.catalog.map(10940))
        self.assertIsNone(self.catalog.map(99999))
        with self.assertRaises(ValueError):self.catalog.map(True)

    def test_current_jiangnan_original_guard_and_timer(self):
        scene=self.catalog.map(10011)
        point=next(p for p in scene['points'] if p['point_id']==888)
        self.assertEqual((point['template_id'],point['x'],point['y'],point['z']), (20105028,199558,217536,4939))
        self.assertEqual(point['respawn_seconds'],15)
        self.assertEqual(point['heading_degrees'],62)
        self.assertAlmostEqual(point['heading_radians'],math.radians(62))
        d=scene['definitions'][point['definition_key']]
        self.assertEqual((d['name'],d['camp'],d['nature'],d['hp'],d['level']),('松江分舵守卫',9,3,112,24))
        self.assertTrue(d['native_verified']);self.assertTrue(d['spawn_allowed'])
        self.assertEqual(d['native_definition']['attribute_template_id'],0)

    def test_all_fixed_points_exactly_match_original_source(self):
        total=0
        for mid in self.catalog.map_ids():
            scene=self.catalog.map(mid);source=HERE/scene['source']['file'];raw=source.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),scene['source']['sha256'])
            original_rows=[p.attrib for p in xml(raw).iter('PointCfg') if 'TypeId' in p.attrib]
            self.assertEqual(len(original_rows),scene['source_point_count'])
            original={int(p['InstanceID']):p for p in original_rows}
            for p in scene['points']:
                total+=1;a=original[p['point_id']]
                self.assertEqual(sum(int(r['InstanceID'])==p['point_id'] for r in original_rows),1)
                self.assertEqual(p['original_placement'],a)
                self.assertEqual((p['x'],p['y'],p['z']),tuple(int(a[k]) for k in ('PosX','PosY','PosZ')))
                self.assertEqual(p['template_id'],int(a['TypeId']))
                self.assertEqual(p['heading_degrees'],float(a['Direction']))
                self.assertEqual(a['AutoRespawn'],'1');self.assertEqual(a['IgnoreAutoRespawn'],'false')
                self.assertEqual(a['FlockID'],'0');self.assertEqual(a['mIsEntity'],'false')
            self.assertEqual(len(scene['points'])+len(scene['excluded']),scene['source_point_count'])
        self.assertEqual(total,550)

    def test_only_exact_verified_nonhidden_native_templates_are_spawnable(self):
        ready=0
        for mid in self.catalog.map_ids():
            scene=self.catalog.map(mid)
            for p in scene['points']:
                d=scene['definitions'][p['definition_key']]
                if d['spawn_allowed']:
                    ready+=1;self.assertTrue(d['native_verified'])
                    self.assertEqual(d['native_definition']['hide_condition'],'')
                    self.assertEqual(d['native_definition']['selectable'],1)
                else:self.assertFalse(d['native_verified'])
        self.assertEqual(ready,530)
        for tid in (10108065,10108067,10108069):
            scene=self.catalog.map(10001)
            self.assertNotIn(tid,{p['template_id'] for p in scene['points']})
            d=next(d for d in scene['definitions'].values() if d['template_id']==tid)
            self.assertTrue(d['native_verified']);self.assertFalse(d['spawn_allowed'])

    def test_both_native_evidence_batches_remain_independently_hashed(self):
        doc=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
        sources=doc['native_validation_sources']
        self.assertEqual([s['captured_count'] for s in sources],[45,35])
        self.assertEqual(len({s['sha256'] for s in sources}),2)
        for source in sources:
            self.assertEqual(hashlib.sha256(Path(source['path']).read_bytes()).hexdigest(),source['sha256'])
        for scene in doc['maps'].values():
            for d in scene['definitions'].values():
                if not d['native_verified']:
                    self.assertFalse(d['spawn_allowed'])
                    self.assertNotIn('native_definition',d)
                    continue
                self.assertIn(d['native_verification_source'],sources)
                self.assertEqual(len(bytes.fromhex(d['native_definition']['raw_hex'])),0x288)

    def test_npc_definition_and_hostility_resources_are_preserved(self):
        for mid in self.catalog.map_ids():
            scene=self.catalog.map(mid)
            for p in scene['points']:
                d=scene['definitions'][p['definition_key']];a=d['attributes']
                self.assertEqual(d['original_definition']['attributes'],a)
                self.assertEqual(int(a['dwNpcID']),p['template_id'])
                self.assertEqual(a['dwNpcIDName'].strip(),p['original_placement']['C_BaseInstanceName'].strip())
                self.assertEqual(int(a.get('nTmplID',0)),0)
                self.assertEqual(d['hp'],int(a['nMAX_HP']))
                self.assertGreater(d['hp'],0)
                self.assertIn(a['enumNpcType'],('ET_NORMAL','ET_ELITE'))
                self.assertIn(a['bFighting'].upper(),('TRUE','1'))
                self.assertIn(d['camp'],(9,11))

    def test_numeric_fighting_true_is_combat_but_task_wolf_spawn_rules_still_apply(self):
        from native_world_mob_catalog import build
        captured={}
        with patch('native_world_mob_catalog.atomic_json',side_effect=lambda p,d:captured.__setitem__(Path(p).name,d)),contextlib.redirect_stdout(io.StringIO()):
            build()
        rebuilt=captured['catalog.json']
        self.assertEqual(rebuilt,json.loads((HERE/'catalog.json').read_text('utf-8')))
        scene=rebuilt['maps']['10001']
        wolves=[r for r in scene['excluded'] if r['template_id']==31120021]
        self.assertEqual({r['point_id'] for r in wolves},{2054,2055,2056,2058,2059,2060,2061,2062,2063,2064,2065,2066})
        self.assertTrue(all(set(r['reasons'])=={'not_unconditional_auto_spawn','spawn_area_distribution'} for r in wolves))
        self.assertNotIn(31120021,{r['template_id'] for r in scene['points']})
        numeric=rebuilt['maps']['10003']
        unverified=[r for r in numeric['definitions'].values() if r['template_id']==20117001]
        self.assertEqual(len(unverified),1)
        self.assertEqual(unverified[0]['attributes']['bFighting'],'1')
        self.assertFalse(unverified[0]['native_verified'])
        self.assertFalse(unverified[0]['spawn_allowed'])
        self.assertEqual(captured['native_definition_request.json']['ids'],[20117001])

    def test_service_and_trigger_points_are_not_repurposed(self):
        scene=self.catalog.map(10001)
        self.assertNotIn(112,{p['point_id'] for p in scene['points']}) # 包子铺老板 is ET_NORMAL.
        self.assertNotIn(951,{p['point_id'] for p in scene['points']})
        for mid in self.catalog.map_ids():
            for p in self.catalog.map(mid)['points']:
                self.assertEqual(p['original_placement']['TemplateFlag'],'None')
                self.assertEqual(p['original_placement']['WeatherAction'],'E_RWA_NONE')
                self.assertEqual(p['original_placement']['DayTimeAction'],'E_RWA_NONE')

    def test_public_maps_are_defensive_copies(self):
        scene=self.catalog.map(10011);scene['points'].clear();scene['definitions'].clear()
        self.assertEqual(len(self.catalog.map(10011)['points']),142)

if __name__=='__main__':unittest.main(verbosity=2)
