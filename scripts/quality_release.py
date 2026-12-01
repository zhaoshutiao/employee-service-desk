"""显式快照与门禁；check/compare只读，不发布或恢复Dify。"""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from knowledge_governance import snapshot
from evaluation.quality import evaluate
p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
s=sub.add_parser('snapshot');s.add_argument('--output',required=True)
s=sub.add_parser('check');s.add_argument('--report',required=True)
s=sub.add_parser('compare');s.add_argument('--baseline',required=True);s.add_argument('--candidate',required=True)
a=p.parse_args();current=snapshot()
if a.action=='snapshot':
 out=Path(a.output);assert not out.exists(),'refusing to overwrite snapshot';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(current,ensure_ascii=False,indent=2)+'\n');print(current['snapshot_id'])
elif a.action=='check':
 report=json.loads(Path(a.report).read_text());assert report['snapshot']['snapshot_id']==current['snapshot_id'],'stale report, run regression again'
 cases=json.loads((ROOT/'evaluation/golden_cases.json').read_text())['cases'];result=evaluate(cases,report['traces'],current['retrieval_profile'])
 if not result['passed']:raise SystemExit('检索门禁未通过，拒绝发布；请检查报告中的失败案例。')
 print('Current snapshot retrieval gate passed; no publish performed.')
else:
 b=json.loads(Path(a.baseline).read_text());c=json.loads(Path(a.candidate).read_text());bm=b['metrics'];cm=c['metrics']
 assert {x['case_id'] for x in b['cases']}=={x['case_id'] for x in c['cases']},'case sets differ; do not compare as same benchmark'
 print(json.dumps({'baseline_snapshot':b['snapshot']['snapshot_id'],'candidate_snapshot':c['snapshot']['snapshot_id'],'metric_delta':{k:cm[k]-v for k,v in bm.items()}},ensure_ascii=False,indent=2))
