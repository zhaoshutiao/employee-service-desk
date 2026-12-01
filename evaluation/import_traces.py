"""显式导入真实离线检索记录到本地工作台；界面标记为离线评测。"""
import argparse,json
from pathlib import Path
from urllib.request import Request,urlopen
p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--base-url',default='http://127.0.0.1:8766');p.add_argument('--token-file',required=True);a=p.parse_args()
token=Path(a.token_file).read_text().strip();report=json.loads(Path(a.report).read_text())
for trace in report['traces']:
    assert trace['session']=='offline-golden','Only offline evaluation traces may be imported'
    req=Request(a.base_url.rstrip('/')+'/v1/retrieval-traces',data=json.dumps(trace,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+token},method='POST')
    with urlopen(req,timeout=10) as response:assert json.load(response)['trace_saved']
print('Imported',len(report['traces']),'offline evaluation traces; no LLM calls.')
