import argparse,json,subprocess,sys,secrets,os
from pathlib import Path
from build import build,DOCS
ROOT=Path(__file__).resolve().parent
STATE=ROOT/'deployment.json';SECRET=ROOT/'.ticket-token'
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['knowledge','knowledge-status','diagnostics','models','compare','deploy','run','publish','status']);p.add_argument('--query');p.add_argument('--conversation-id');p.add_argument('--quality-report');a=p.parse_args()
    if a.action=='publish':
        if not a.quality_report:p.error('发布前必须提供 --quality-report；检索门禁未通过不得发布')
        result=subprocess.run([sys.executable,str(ROOT/'scripts/quality_release.py'),'check','--report',a.quality_report])
        if result.returncode:raise SystemExit(result.returncode)
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    if not SECRET.exists():SECRET.write_text(secrets.token_urlsafe(32));SECRET.chmod(0o600)
    token=SECRET.read_text().strip();request={'action':a.action,'state':state}
    if a.action=='knowledge':request['corpus']=[{'name':n,'content':c} for n,c in DOCS]
    if a.action in ('deploy','compare'):
        doc=build(state['dataset_id'],token);request['document']=doc
        export=build(state['dataset_id'],'');(ROOT/'workflows/employee-service.yml').write_text(json.dumps(export,ensure_ascii=False,indent=2))
    if a.action=='run':request.update(query=a.query,conversation_id=a.conversation_id)
    r=subprocess.run(['docker','exec','-i',os.environ.get('DIFY_API_CONTAINER','docker-api-1'),'/app/api/.venv/bin/python','-c',(ROOT/'remote.py').read_text()],input=json.dumps(request,ensure_ascii=False),text=True,capture_output=True)
    for line in r.stdout.splitlines():
        if line.startswith('ES_RESULT='):
            obj=json.loads(line[10:])
            if obj.get('state'):STATE.write_text(json.dumps(obj['state'],ensure_ascii=False,indent=2))
            print(json.dumps(obj,ensure_ascii=False))
    if r.returncode:print(r.stderr[-7000:]);sys.exit(r.returncode)
if __name__=='__main__':main()
