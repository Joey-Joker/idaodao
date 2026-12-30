"""Unit tests for release_updater.py (GitHub Release version check, save protection, backup, verification & rollback)."""
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import release_updater as ru


class TestReleaseUpdater(unittest.TestCase):
    def test_version_comparison(self):
        self.assertTrue(ru.is_newer_tag('v0.5-wegame-1229', 'v0.4-wegame-1229'))
        self.assertTrue(ru.is_newer_tag('v0.4-wegame-1230', 'v0.4-wegame-1229'))
        self.assertTrue(ru.is_newer_tag('v0.4.1-wegame-1229', 'v0.4-wegame-1229'))
        self.assertFalse(ru.is_newer_tag('v0.4-wegame-1228', 'v0.4-wegame-1229'))
        self.assertFalse(ru.is_newer_tag('v0.4-wegame-1229', 'v0.4-wegame-1229'))

    def test_select_release_download(self):
        rel = {
            'tag_name': 'v0.5-wegame-1229',
            'assets': [
                {'name': '_v0.5_.zip', 'size': 210_000_000, 'browser_download_url': 'https://example/full.zip'},
                {'name': 'tiandao_patch_v0.5.zip', 'size': 5_000_000, 'browser_download_url': 'https://example/patch.zip'},
            ],
            'zipball_url': 'https://api.github.com/zipball/v0.5',
        }
        url, name, size, is_zb = ru._select_release_download(rel)
        self.assertEqual((url, name, size, is_zb), ('https://example/patch.zip', 'tiandao_patch_v0.5.zip', 5_000_000, False))

        rel2 = {'tag_name': 'v0.6', 'assets': [], 'zipball_url': 'https://api.github.com/zipball/v0.6'}
        url2, name2, size2, is_zb2 = ru._select_release_download(rel2)
        self.assertEqual((url2, name2, size2, is_zb2), ('https://api.github.com/zipball/v0.6', 'v0.6-source.zip', 0, True))

    def test_apply_portable_bundle_preserves_all_user_saves_and_backs_up(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = root / 'game'
            here = app / 'analysis' / 'codex_takeover'
            here.mkdir(parents=True)

            # Existing user data that MUST NOT be overwritten
            (here / 'role_inventory_281475032260659.mall.json').write_text('{"my_save": true}', encoding='utf-8')
            (here / 'offline_roles.json').write_text('{"roles": [{"name": "我的改名角色"}]}', encoding='utf-8')
            (here / 'role_jubaopen_281475032260659.json').write_text('{"invest": 999}', encoding='utf-8')
            (here / 'role_jingui_281475032260659.json').write_text('{"jingui": 1}', encoding='utf-8')
            (here / 'server_jubaopen.json').write_text('{"pool": 50000}', encoding='utf-8')
            (here / 'server_jingui.json').write_text('{"server_jg": 1}', encoding='utf-8')
            (here / 'launcher_config.json').write_text('{"game_root": "D:/MyGame"}', encoding='utf-8')
            (here / 'gm_commands.sqlite3').write_bytes(b'USER_DB')
            (here / 'last_session.log').write_text('MY_LOG', encoding='utf-8')
            (here / 'launcher_server.py').write_text('# old server', encoding='utf-8')

            zp = root / 'release_v0.5.zip'
            with zipfile.ZipFile(zp, 'w') as zf:
                zf.writestr('天刀本地控制台.cmd', '@echo new cmd')
                zf.writestr('analysis/codex_takeover/launcher_server.py', '# new server v0.5')
                zf.writestr('analysis/codex_takeover/wegame_1230_patches.json', '{"v": 1230}')
                zf.writestr('analysis/codex_takeover/role_inventory_281475032260659.mall.json', '{"starter": 1}')
                zf.writestr('analysis/codex_takeover/role_inventory_999.mall.json', '{"new_starter": 1}')
                zf.writestr('analysis/codex_takeover/offline_roles.json', '{"roles": []}')
                zf.writestr('analysis/codex_takeover/role_jubaopen_281475032260659.json', '{"invest": 0}')
                zf.writestr('analysis/codex_takeover/role_jingui_281475032260659.json', '{"jingui": 0}')
                zf.writestr('analysis/codex_takeover/server_jubaopen.json', '{"pool": 0}')
                zf.writestr('analysis/codex_takeover/server_jingui.json', '{"server_jg": 0}')
                zf.writestr('analysis/codex_takeover/launcher_config.json', '{"game_root": "WRONG"}')
                zf.writestr('analysis/codex_takeover/gm_commands.sqlite3', b'EMPTY_DB')
                zf.writestr('analysis/codex_takeover/last_session.log', 'RESET_LOG')

            res = ru.apply_update_zip(
                zp,
                {'tag': 'v0.5-wegame-1230', 'name': 'v0.5', 'published_at': '2026-12-30T00:00:00Z', 'asset_name': zp.name},
                target_here=here,
                target_app_root=app,
            )
            self.assertGreaterEqual(res['updated'], 4)
            self.assertEqual(res['preserved'], 9)
            self.assertEqual(res['verified_saves'], 2)
            self.assertTrue(res['backup_dir'].startswith('pre_update_v0.5-wegame-1230_'))

            # Pre-update backup folder & console-visible backup file exist
            snap = here / 'backups' / res['backup_dir']
            self.assertTrue((snap / 'role_inventory_281475032260659.mall.json').is_file())
            self.assertTrue((snap / 'offline_roles.json').is_file())
            self.assertTrue((snap / 'role_jubaopen_281475032260659.json').is_file())
            self.assertTrue(any((here / 'backups').glob('role_inventory_281475032260659.mall.pre_update_*.json')))

            # Updated code & root cmd
            self.assertEqual((here / 'launcher_server.py').read_text(encoding='utf-8'), '# new server v0.5')
            self.assertEqual((here / 'wegame_1230_patches.json').read_text(encoding='utf-8'), '{"v": 1230}')
            self.assertEqual((app / '天刀本地控制台.cmd').read_text(encoding='utf-8'), '@echo new cmd')
            # Missing starter save seeded cleanly
            self.assertEqual((here / 'role_inventory_999.mall.json').read_text(encoding='utf-8'), '{"new_starter": 1}')
            # ALL existing user data preserved 100%
            self.assertEqual((here / 'role_inventory_281475032260659.mall.json').read_text(encoding='utf-8'), '{"my_save": true}')
            self.assertEqual((here / 'offline_roles.json').read_text(encoding='utf-8'), '{"roles": [{"name": "我的改名角色"}]}')
            self.assertEqual((here / 'role_jubaopen_281475032260659.json').read_text(encoding='utf-8'), '{"invest": 999}')
            self.assertEqual((here / 'role_jingui_281475032260659.json').read_text(encoding='utf-8'), '{"jingui": 1}')
            self.assertEqual((here / 'server_jubaopen.json').read_text(encoding='utf-8'), '{"pool": 50000}')
            self.assertEqual((here / 'server_jingui.json').read_text(encoding='utf-8'), '{"server_jg": 1}')
            self.assertEqual((here / 'launcher_config.json').read_text(encoding='utf-8'), '{"game_root": "D:/MyGame"}')
            self.assertEqual((here / 'gm_commands.sqlite3').read_bytes(), b'USER_DB')
            self.assertEqual((here / 'last_session.log').read_text(encoding='utf-8'), 'MY_LOG')

            ver = json.loads((here / 'release_version.json').read_text(encoding='utf-8'))
            self.assertEqual(ver['tag'], 'v0.5-wegame-1230')
            self.assertEqual(ver['verified_saves'], 2)

    def test_automatic_rollback_when_new_code_cannot_load_local_save(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            here = root / 'analysis' / 'codex_takeover'
            here.mkdir(parents=True)
            (here / 'role_inventory_281475032260659.mall.json').write_text('{"my_save": true}', encoding='utf-8')
            (here / 'launcher_server.py').write_text('# working v0.4', encoding='utf-8')
            (here / 'native_mall_catalog.py').write_text('class MallCatalog:\n    policies = {}\n', encoding='utf-8')
            (here / 'native_purchase_store.py').write_text('class PurchaseStore:\n    def __init__(self, p, a, pol): pass\n', encoding='utf-8')

            # Bad release whose new PurchaseStore fails to load the existing local save!
            zp = root / 'bad_release.zip'
            with zipfile.ZipFile(zp, 'w') as zf:
                zf.writestr('bad-pkg/launcher_server.py', '# broken v9.9')
                zf.writestr('bad-pkg/new_extra_file.py', '# should be removed on rollback')
                zf.writestr('bad-pkg/native_mall_catalog.py', 'class MallCatalog:\n    policies = {}\n')
                zf.writestr('bad-pkg/native_purchase_store.py', 'class PurchaseStore:\n    def __init__(self, p, a, pol): raise ValueError("schema broke")\n')

            with self.assertRaises(RuntimeError) as ctx:
                ru.apply_update_zip(zp, {'tag': 'v9.9-broken'}, target_here=here, target_app_root=root)
            self.assertIn('自动回滚', str(ctx.exception))
            self.assertIn('schema broke', str(ctx.exception))

            # Verify full rollback of replaced & newly added files + save untouched
            self.assertEqual((here / 'launcher_server.py').read_text(encoding='utf-8'), '# working v0.4')
            self.assertIn('pass', (here / 'native_purchase_store.py').read_text(encoding='utf-8'))
            self.assertFalse((here / 'new_extra_file.py').exists())
            self.assertFalse((here / 'release_version.json').exists())
            self.assertEqual((here / 'role_inventory_281475032260659.mall.json').read_text(encoding='utf-8'), '{"my_save": true}')

    def test_skips_identical_files_and_handles_locked_pyd_hot_swap(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_same = root / 'src_same.pyd'
            dst_same = root / 'dst_same.pyd'
            src_same.write_bytes(b'SAME_PYD_BYTES')
            dst_same.write_bytes(b'SAME_PYD_BYTES')
            self.assertTrue(ru._files_identical(src_same, dst_same))

            # Simulate Windows WinError 32 on direct overwrite of a loaded .pyd,
            # verifying rename-aside hot-swap succeeds cleanly.
            src_new = root / 'src_new.pyd'
            dst_locked = root / 'td_native_rs.pyd'
            src_new.write_bytes(b'NEW_PYD_V2')
            dst_locked.write_bytes(b'OLD_PYD_V1')
            real_replace = ru.os.replace
            calls = []

            def fake_replace(a, b):
                calls.append((Path(a).name, Path(b).name))
                if Path(a).name.endswith('.upd.tmp') and Path(b).name == 'td_native_rs.pyd' and len(calls) == 1:
                    err = PermissionError(13, 'in use')
                    err.winerror = 32
                    raise err
                return real_replace(a, b)

            ru.os.replace = fake_replace
            try:
                ru._copy_file_atomic(src_new, dst_locked)
            finally:
                ru.os.replace = real_replace

            self.assertEqual(dst_locked.read_bytes(), b'NEW_PYD_V2')
            self.assertGreaterEqual(len(calls), 3)

    def test_web_fallback_when_api_rate_limited_403(self):
        import urllib.error
        from unittest.mock import patch

        with ru._LOCK:
            ru._STATE['state'] = 'idle'
            ru._STATE['latest'] = None

        def fake_api(url, timeout=12.0):
            raise urllib.error.HTTPError(url, 403, 'rate limit exceeded', {}, None)

        def fake_web(url, timeout=12.0, *, accept='text/html'):
            if url.endswith('/releases/latest'):
                return (
                    'https://github.com/fortuneCookieGO/idaodao/releases/tag/v0.5.1-wegame-1229',
                    '<html><h1>v0.5.1-wegame-1229</h1><div class="markdown-body"><p>增量修复</p></div></html>',
                )
            return (
                url,
                '<li><a href="/fortuneCookieGO/idaodao/releases/download/v0.5.1-wegame-1229/tiandao_patch_v0.5.1-wegame-1229.zip">zip</a><span>9.68 MB</span></li>',
            )

        with patch.object(ru, '_http_get_json', side_effect=fake_api), \
             patch.object(ru, '_http_get_text', side_effect=fake_web):
            st = ru.check_latest_release('fortuneCookieGO/idaodao')
        self.assertEqual(st['error'], '')
        self.assertEqual(st['latest']['tag'], 'v0.5.1-wegame-1229')
        self.assertEqual(st['latest']['asset_name'], 'tiandao_patch_v0.5.1-wegame-1229.zip')
        self.assertGreater(st['latest']['asset_size'], 9_000_000)

    def test_real_local_saves_pass_subprocess_verifier(self):
        here = Path(__file__).resolve().parent
        saves = sorted(here.glob('role_inventory_*.mall.json'))
        if not saves:
            self.skipTest('No local role_inventory_*.mall.json in workspace')
        pre_hashes = {p: ru._sha256_file(p) for p in ru._collect_local_user_saves(here)}
        checked = ru._verify_saves_with_updated_code(here, pre_hashes)
        self.assertEqual(checked, len(saves))


if __name__ == '__main__':
    unittest.main()
