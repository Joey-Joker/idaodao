"""Static inspection only: historical executable dump with current disk PE data."""
import contextlib
import importlib.util
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('base_inspect', HERE.parent / 'current_listen_static.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

if __name__ == '__main__':
    out = HERE / sys.argv[1]
    with out.open('w', encoding='utf-8') as f, contextlib.redirect_stdout(f):
        for arg in sys.argv[2:]:
            va, size = (int(v, 0) for v in arg.split(':'))
            m.dis(va, size)
