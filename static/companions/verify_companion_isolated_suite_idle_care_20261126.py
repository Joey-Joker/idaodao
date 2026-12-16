from pathlib import Path

here = Path(__file__).resolve().parent
source_path = here / 'verify_companion_isolated_suite_20261126.py'
source = source_path.read_text(encoding='utf-8')
old = "STEM = HERE / 'companion_isolated_suite_20261126'"
new = "STEM = HERE / 'companion_isolated_suite_idle_care_20261126'"
if source.count(old) != 1:
    raise ValueError('historical suite verifier stem changed')
source = source.replace(old, new)
path = Path(__file__).resolve()
exec(compile(source, str(path), 'exec'), {'__name__': '__main__', '__file__': str(path)})
