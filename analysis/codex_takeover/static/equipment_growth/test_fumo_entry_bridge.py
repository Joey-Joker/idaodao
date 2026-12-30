from pathlib import Path
import json
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_fumo_entry_bridge


class EntryBridgeTests(unittest.TestCase):
    def test_build_does_not_start_runtime(self):
        self.assertEqual(native_fumo_entry_bridge.build_hook(), (ROOT / 'native_fumo_entry_bridge.js').read_text(encoding='utf8'))

    def test_node_fake_environment(self):
        result = subprocess.run(['node', str(Path(__file__).with_suffix('.js'))], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('TOTAL 10', result.stdout)

    def test_guards_match_retained_original_native(self):
        sys.path.insert(0, str(ROOT / 'static'))
        import current_listen_static as native
        script = "const b=require('./native_fumo_entry_bridge.js');process.stdout.write(JSON.stringify(b.GUARDS));"
        result = subprocess.run(['node', '-e', script], cwd=ROOT, check=True, capture_output=True, text=True)
        for address, code in json.loads(result.stdout):
            self.assertEqual(native.rd(address, len(code)//2).hex(), code, hex(address))

    def test_actual_adapter_on_cpu_owned_memory(self):
        path = Path(__file__).with_name('test_fumo_entry_adapter.js')
        result = subprocess.run(['node', str(path)], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
