"""Bounded retained native merchant model; read-only static bytes."""
from pathlib import Path
import sys,io,contextlib,struct,bisect
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
d=n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
fs=list(struct.iter_unpack('<III',n.PE.get_data(d.VirtualAddress,d.Size)));starts=[n.IB+x[0]for x in fs]
out=io.StringIO()
with contextlib.redirect_stdout(out):
    for a in(0x2d46b70,0x2d47ce0,0x2d47d50,0x2d47da0,0x35db290,0x35db460):
        k=bisect.bisect_right(starts,a)-1;end=n.IB+fs[k][1]
        if a>=end:n.dis(a,0x70)
        else:n.dis(starts[k],min(end-starts[k],20000))
(HERE/'merchant_model_native.txt').write_text(out.getvalue(),encoding='utf8')
print('static saved',len(out.getvalue()))
