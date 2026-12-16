from pathlib import Path
import json,re,subprocess,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_welfare_news
import native_welfare_ui
class NewsTests(unittest.TestCase):
    def test_native_hooks_are_at_original_function_entries(self):
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import inspect_native
        source=(native_welfare_news.HERE/'native_welfare_news.js').read_text('utf8')+(native_welfare_news.HERE/'native_member_benefits_ui.js').read_text('utf8')
        targets=[int(v,16)for v in re.findall(r'Interceptor\.attach\(at\((0x[0-9a-f]+)\)',source)]
        self.assertTrue(targets)
        for target in targets:
            self.assertIn(target,inspect_native.begins,'资讯钩子必须位于原函数入口，不能覆盖函数内分支落点')
    def test_member_ui_projection_is_scoped_to_original_functions_and_keys(self):
        result=subprocess.run(['node',str(Path(__file__).with_name('test_member_benefits_ui.cjs'))],encoding='utf8',capture_output=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    def test_native_projection_uses_only_exact_source_and_owned_copied_memory(self):
        result=subprocess.run(['node',str(Path(__file__).with_suffix('.cjs'))],input=json.dumps(native_welfare_news.configuration()),encoding='utf8',capture_output=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    def test_fixed_lua_details_and_native_preview_share_monthly_amounts(self):
        cfg=native_welfare_ui.configuration();text=bytes(cfg['replacement']).decode('utf8')
        self.assertIn('function ShowOfflineWelfareInfo()',text);self.assertIn('count=1000',text);self.assertIn('count=300',text)
        self.assertIn('签到限时活力药永久保存',text)
        from PIL import Image
        strings={s['offset']:bytes(s['bytes']).decode('utf8')for s in native_welfare_news.configuration()['strings']}
        raw=json.loads((native_welfare_news.HERE/'static/welfare/3151aab5fc4e4de4b188774695fee73e_tabs_growth_resources.json').read_bytes())
        original=next(r for r in raw['tables']['latest']if r['id']==1012)
        self.assertEqual(strings[0x30],original['image'])
        self.assertTrue(strings[0x30].endswith('2022_6_11_XinFuYuYue_Mainbanner.png'))
        with Image.open(strings[0x40])as asset:
            self.assertEqual(asset.format,'PNG');self.assertEqual(asset.size,(480,240))
if __name__=='__main__':unittest.main()
