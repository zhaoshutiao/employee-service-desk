"""显式执行真实Dify关键词检索，输出本地报告；不发布、不改索引、不调用模型。"""
import argparse,json,os,subprocess,sys,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from knowledge_governance import load_manifest,snapshot
from evaluation.quality import evaluate
import evidence_node
SCRIPT=r'''
import json,sys
from app_factory import create_app
from extensions.ext_database import db
from models.dataset import Dataset,Document
from core.rag.datasource.retrieval_service import RetrievalService
from core.rag.retrieval.retrieval_methods import RetrievalMethod
req=json.load(sys.stdin);_,app=create_app()
with app.app_context():
    dataset=db.session.get(Dataset,req['dataset_id']);assert dataset,'Dataset not found'
    out=[]
    for case in req['cases']:
        try:
            docs=RetrievalService.retrieve(RetrievalMethod.KEYWORD_SEARCH,req['dataset_id'],case['query'],top_k=req['top_k'],score_threshold=0.0)
            records=[]
            for item in docs:
                meta=item.metadata or {};doc=db.session.get(Document,meta.get('document_id'))
                assert doc and doc.dataset_id==req['dataset_id'],'Dataset scope mismatch'
                meta={**meta,'document_name':doc.name,'dataset_id':doc.dataset_id}
                records.append({'title':doc.name,'content':item.page_content,'metadata':meta})
            out.append({'case_id':case['id'],'query':case['query'],'records':records})
        except Exception as e:out.append({'case_id':case['id'],'records':[],'error_type':type(e).__name__})
    print('QUALITY_RESULT='+json.dumps(out,ensure_ascii=False,default=str))
'''
def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset-id',required=True);p.add_argument('--output',required=True);p.add_argument('--container',default=os.environ.get('DIFY_API_CONTAINER','docker-api-1'));a=p.parse_args()
    output=Path(a.output);assert not output.exists(),'refusing to overwrite existing report'
    release=snapshot();manifest=load_manifest()
    for d in manifest['documents']:d['source_text']=(ROOT/'knowledge'/d['file']).read_text()
    evidence_node.MANIFEST=manifest;evidence_node.RELEASE=release;evidence_node.DATASET_SCOPE=[a.dataset_id]
    cases=json.loads((ROOT/'evaluation/golden_cases.json').read_text())['cases']
    inputs={'dataset_id':a.dataset_id,'cases':[c for c in cases if c['kind']=='answerable'],'top_k':release['retrieval_profile']['top_k']}
    proc=subprocess.run(['docker','exec','-i',a.container,'/app/api/.venv/bin/python','-c',SCRIPT],input=json.dumps(inputs,ensure_ascii=False),capture_output=True,text=True,timeout=240)
    if proc.returncode:raise RuntimeError('Dify retrieval process failed; no release evidence generated. '+proc.stderr[-1200:])
    rows=next(json.loads(x.split('=',1)[1]) for x in proc.stdout.splitlines() if x.startswith('QUALITY_RESULT='));traces=[]
    for r in rows:
        trace=json.loads(evidence_node.main(r['records'],r['query'],r['query'],'offline-golden')['trace_json']);trace['case_id']=r['case_id']
        if r.get('error_type'):trace['error']=r['error_type']
        traces.append(trace)
    report=evaluate(cases,traces,release['retrieval_profile']);report.update(snapshot=release,created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),dataset_id=a.dataset_id,traces=traces,model_called=False,scope='Dify native direct retrieval; query rewriting not evaluated')
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['case_count','failures','metrics','passed','model_called']},ensure_ascii=False))
    return 0 if report['passed'] else 2
if __name__=='__main__':raise SystemExit(main())
