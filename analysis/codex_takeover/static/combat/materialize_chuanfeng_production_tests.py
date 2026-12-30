"""Use the reviewed cases against actual production functions, no wrappers."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
def main():
    for src,dest,old in[
        ('test_wudu_chuanfeng_hit_candidate.py','test_wudu_chuanfeng_hit_repair.py','from static.combat import wudu_chuanfeng_hit_candidate as a'),
        ('test_wudu_chuanfeng_candidate.py','test_wudu_chuanfeng_fast_repair.py','from static.combat import wudu_chuanfeng_candidate as a')]:
        text=(HERE/src).read_text(encoding='utf8')
        if old not in text:raise ValueError('Test import anchor changed')
        (HERE/dest).write_text(text.replace(old,'import native_wudu_chuanfeng as a'),encoding='utf8')
    text=(HERE/'test_chuanfeng_integration_candidate.py').read_text(encoding='utf8')
    start=text.index('    @classmethod');end=text.index('    def public(self):')
    replacement="    @classmethod\n    def setUpClass(cls):\n        fxt.WorldEntryTests.setUpClass();private.CommonMotionTests.setUpClass()\n    def setUp(self):pass\n"
    text=text[:start]+replacement+text[end:]
    text=text.replace('class ChuanfengIntegrationCandidate','class ChuanfengProductionTests')
    text=text.replace('from static.combat.build_chuanfeng_integration_candidate import build\n','')
    (HERE/'test_chuanfeng_production.py').write_text(text,encoding='utf8')
if __name__=='__main__':main()
