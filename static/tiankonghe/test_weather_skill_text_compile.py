"""原正文、简详切换与共享源编译器的天气说明接入。"""
from pathlib import Path
import hashlib,json,subprocess,sys,tempfile,types,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import weather_skill_text_compile as text

IDS=(20201707,20201834,20201910,20201963,20201970,20202064)


class WeatherTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder=Path(self.tmp.name)
        self.document=json.loads(text.DESCRIPTIONS.read_bytes())
        self.rows=self.document['rows']
        self.path=folder/'descriptions.json'
        self.save()
        self.runtime=types.ModuleType('fashion_weather_skills')
        self.runtime.SPECS=dict.fromkeys(IDS)
        self.runtime.description_rules=lambda sid:'测试规则：持续15分钟；调息4小时；仅允许地图。'
        self.addCleanup(patch.stopall)
        patch.object(text,'DESCRIPTIONS',self.path).start()
        patch.dict(sys.modules,{'fashion_weather_skills':self.runtime}).start()

    def save(self):
        self.path.write_text(json.dumps(self.document,ensure_ascii=False),'utf8')

    def test_original_each_mode_and_live_rules_share_one_source(self):
        output=text.texts()
        for row in self.rows:
            self.assertEqual(output[row['id']]['original_tips'],row['tips'])
            parts=output[row['id']]['tips'].split('###')
            original=row['tips'].split('###')
            self.assertEqual(len(parts),len(original))
            for current,prior in zip(parts,original):
                self.assertEqual(current,prior+'\n'+row['decorative']+'\n\n本地使用说明：'+self.runtime.description_rules(row['id']))
        self.runtime.description_rules=lambda sid:'更新后的实际运行规则'
        self.assertTrue(all('更新后的实际运行规则'in r['tips']for r in text.texts().values()))

    def test_original_name_and_full_tips_identify_only_target_skill(self):
        from static.mall.fashion_resources import parse_skill_logical_source as original
        captured=original.parse(original.SOURCE.read_bytes())['rows']
        self.assertEqual(len(captured),1587)
        self.assertEqual(len({r['name']for r in self.rows}),len(IDS))
        for row in self.rows:
            matched=[r['fields']['m_nSkillID']for r in captured
                if (r['fields']['m_kSkillName'],r['fields']['m_kTipsFunction'])==(row['name'],row['tips'])]
            self.assertEqual(matched,[row['id']])

    def test_changed_source_or_invented_text_is_rejected(self):
        old=self.rows[0]['tips']
        self.rows[0]['tips']='未来自客户端的文字'
        self.save()
        with self.assertRaisesRegex(ValueError,'客户端原文不一致'):text.texts()
        self.rows[0]['tips']=old
        self.document['sources'][0]['sha256']='0'*64
        self.save()
        with self.assertRaisesRegex(ValueError,'来源已改变'):text.texts()

    def test_actual_shared_compiler_rewrites_exact_module_only(self):
        from identity_ui_compat_hooks import configuration
        spec=text.configuration()
        original=bytes(spec['original']);replacement=bytes(spec['replacement'])
        self.assertEqual(original,text.SOURCE.read_bytes())
        self.assertEqual(replacement.count(b'GetSkillValue(WeatherSkillTipsText(pSkillElement),pSkillElement,mSkillTipsValue)'),3)
        self.assertIn(b'return original_tips',replacement)
        self.assertIn(b'return skill.m_kTipsDecorative:c_str()',replacement)
        self.assertNotIn(b'skill.m_nSkillID',replacement)
        self.assertEqual(replacement.count(b'local row=weather_text[skill.m_kSkillName:c_str()]'),2)
        self.assertIn(b'original_tips==row.original_tips then return row.tips',replacement)
        self.assertIn(b'skill.m_kTipsFunction:c_str()==row.original_tips then return ""',replacement)
        run=subprocess.run(['node','static/skill_semantics/test_lua_source_processors.js'],
            input=json.dumps(dict(identity=configuration(),processor=spec,shared=str(CORE/'identity_ui_compat_hooks.js'))).encode(),
            capture_output=True,cwd=CORE)
        self.assertEqual(run.returncode,0,run.stderr.decode())
        self.assertIn('one attach',run.stdout.decode())


if __name__=='__main__':unittest.main()
