import hashlib,unittest,json,subprocess
import native_career_knack_text_compile as c

class CompileSourceTests(unittest.TestCase):
 def test_exact_whole_original_and_two_saved_callers_only(self):
  raw=c.source()
  for va in c.CALLS:
   new=c.replacement(raw,va);self.assertTrue(new.startswith(raw));self.assertGreater(len(new),len(raw))
   self.assertEqual(new.count(b'QSConfig.AcupointTips'),1)
  for other in(raw[:-1],raw+b'\n',b'print(1)',bytes([raw[0]^1])+raw[1:]):self.assertIsNone(c.replacement(other,next(iter(c.CALLS))))
  self.assertIsNone(c.replacement(raw,0x21080cd));self.assertIsNone(c.replacement(raw,0))
 def test_installer_return_is_private_function_not_module_return(self):
  raw=c.source();suffix=c.replacement(raw,next(iter(c.CALLS)))[len(raw):].decode('utf8')
  self.assertTrue(suffix.startswith('\ndo\n local function __career_install_original_knack_text()'))
  self.assertTrue(suffix.endswith(' end\n __career_install_original_knack_text()\nend\n'))
  self.assertIn('return original(data,...)',suffix);self.assertNotIn('INFO1966',suffix)
 def test_optional_fixed_abi_no_native_function_no_eval_no_forced_result(self):
  js=c.hook_source();self.assertIn('globalThis.__offlineLuaSourceProcessors.register(',js)
  self.assertIn('compiler_original_byte_guard',js);self.assertIn('register_before_original_compiler_bind_required',js)
  for forbidden in('NativeFunction(','eval(','result.replace(','setTimeout(','setInterval(','Interceptor.attach('):self.assertNotIn(forbidden,js)
  self.assertEqual(c.evidence()['render_verified'],False)
  self.assertEqual(hashlib.sha256(c.source()).hexdigest(),c.SOURCE_SHA)
 def test_shared_compiler_owner_source_and_medicine_actual_callbacks_one_attach(self):
  from identity_ui_compat_hooks import configuration
  shared=c.HERE/'identity_ui_compat_hooks.js'
  self.assertIn('identitySourceReplacement',shared.read_text('utf8'))
  data=dict(identity=configuration(),processor=c.processor_configuration(),shared=str(shared))
  run=subprocess.run(['node','static/skill_semantics/test_lua_source_processors.js'],input=json.dumps(data).encode(),capture_output=True,cwd=c.HERE)
  self.assertEqual(run.returncode,0,run.stderr.decode());self.assertIn('one attach',run.stdout.decode())
 def test_normal_startup_build_registers_before_original_owner_without_second_detour(self):
  from identity_ui_compat_hooks import build_hook
  enabled=build_hook(medicine_observe=True,atlas_leaves=True,medicine_arity=True,pet_capacity=True,original_knack_text=True)
  self.assertEqual(enabled.count('Interceptor.attach(at(0x37919a0)'),1)
  self.assertLess(enabled.index('globalThis.__offlineLuaSourceProcessors.register('),enabled.index('globalThis.__offlineInstallIdentityUiCompatibility=options=>'))
  self.assertNotIn('NativeFunction(',enabled)
  disabled=build_hook(original_knack_text=False)
  self.assertNotIn('globalThis.__offlineLuaSourceProcessors.register(',disabled)
  with self.assertRaises(ValueError):build_hook(original_knack_text=1)

if __name__=='__main__':unittest.main()
