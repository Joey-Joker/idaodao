from pathlib import Path
import contextlib,io,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as s
out=io.StringIO()
with contextlib.redirect_stdout(out):
    print('Enum registration: SRT_NORMAL=0, DYNAMIC=1, WITH_WEIGHT=2, PERIOD=3')
    s.dis(0x308db8d,0x76)
    print('stShopInfo.eShopRefreshType reflection field offset0x130')
    s.dis(0x308e86d,0x21)
    print('mShops native element stride0x1e8; default construction30b2a80 from resize')
    s.dis(0x3096c7b,0xb)
    s.dis(0x30a7d4e,0xb)
    print('Important limitation: complete default construction30b2a80..30b2c7d does not explicitly write base+130.')
    print('Therefore missing XML attribute -> SRT_NORMAL is compatibility policy, not a proven constructor default.')
(HERE/'shop_refresh_default_evidence.txt').write_text(out.getvalue(),encoding='utf-8')
print(out.getvalue())
