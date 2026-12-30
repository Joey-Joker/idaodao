"""单文件改前/改后隔离进程采样；复用真实道生与临时Store路径。"""
from pathlib import Path
import argparse,hashlib,importlib.util,json,statistics,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path);parser.add_argument('--output',required=True,type=Path)
 args=parser.parse_args()
 if args.output.exists():raise FileExistsError(args.output)
 if args.source:
  spec=importlib.util.spec_from_file_location('native_shenbing_passive_damage',args.source)
  module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
  module.__file__=str(CORE/'native_shenbing_passive_damage.py')
 from static.skill_semantics.measure_skill_latency import sample
 from static.skill_semantics.profile_skill_hotpath import sources
 from static.skill_semantics.test_career_driver_parent import DriverParentTests
 DriverParentTests.setUpClass();warmup=[sample(i)for i in range(2)];start=sources();samples=[sample(i)for i in range(6)];end=sources()
 source=args.source if args.source else CORE/'native_shenbing_passive_damage.py'
 report=dict(command=[sys.executable,*sys.argv],source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
  warmup=warmup,samples=samples,source_before=start,source_after=end,changed_sources=[p for p in start if start[p]!=end.get(p)],
  summary={field:dict(min=min(x[field]for x in samples),median=statistics.median(x[field]for x in samples),max=max(x[field]for x in samples))for field in ('route_ms','poll_ms','hit_ms','total_ms')})
 args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(summary=report['summary'],changed_sources=report['changed_sources']),ensure_ascii=False))


if __name__=='__main__':main()
