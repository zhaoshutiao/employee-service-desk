"""为已存在应用启用正式服务接口；不更改图、提示词或模型。密钥仅保存于后端私有文件。"""
import os,json,subprocess,argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--quality-report');args=parser.parse_args()
gate_passed=False
if args.quality_report:
    subprocess.run([sys.executable,str(ROOT/'scripts/quality_release.py'),'check','--report',args.quality_report],check=True);gate_passed=True
state=json.loads((ROOT/'deployment.json').read_text())
SCRIPT=r'''
import json,sys,secrets
from sqlalchemy import select
from app_factory import create_app
from extensions.ext_database import db
from models.model import App,ApiToken
from models.account import Account,TenantAccountJoin
from models.workflow import Workflow
from services.workflow_service import WorkflowService
req=json.load(sys.stdin)
_,flask=create_app()
with flask.app_context():
    app=db.session.get(App,req['app_id']);assert app and app.name=='企业智能服务助手'
    join=db.session.scalars(select(TenantAccountJoin).where(TenantAccountJoin.tenant_id==app.tenant_id,TenantAccountJoin.role=='owner')).one()
    owner=db.session.get(Account,join.account_id);owner.set_tenant_id(app.tenant_id)
    draft=WorkflowService().get_draft_workflow(app_model=app)
    models=[n['data']['model']['name'] for n in draft.graph_dict['nodes'] if n['data']['type']=='llm']
    assert models==['glm-4.7-flash','glm-4.7-flash'],'Model configuration changed; inspect first'
    if not app.workflow_id:
        assert req.get('gate_passed'),'New app publication requires passing quality report; existing published apps are not republished'
        published=WorkflowService().publish_workflow(session=db.session,app_model=app,account=owner,marked_name='员工工作台接入',marked_comment='原工作流接入本地工作台，不修改模型配置')
        db.session.flush();app.workflow_id=published.id
    app.enable_api=True
    key=db.session.scalar(select(ApiToken).where(ApiToken.app_id==app.id,ApiToken.token==req.get('existing_key','')))
    if key is None:
        key=ApiToken(app_id=app.id,tenant_id=app.tenant_id,type='app',token='app-'+secrets.token_urlsafe(32));db.session.add(key)
    db.session.commit()
    print('WORKBENCH_CONNECT='+json.dumps({'app_id':app.id,'token':key.token,'models':models}))
'''
keyfile=ROOT/'.dify-api-key'
r=subprocess.run(['docker','exec','-i',os.environ.get('DIFY_API_CONTAINER','docker-api-1'),'/app/api/.venv/bin/python','-c',SCRIPT],input=json.dumps({'app_id':state['app_id'],'existing_key':keyfile.read_text().strip() if keyfile.exists() else '','gate_passed':gate_passed}),capture_output=True,text=True)
if r.returncode:
    print(r.stderr[-4000:]);raise SystemExit(r.returncode)
row=next(json.loads(x.split('=',1)[1]) for x in r.stdout.splitlines() if x.startswith('WORKBENCH_CONNECT='))
keyfile.write_text(row.pop('token'));keyfile.chmod(0o600)
print(json.dumps({'connected':True,**row,'credential':'stored in backend only'},ensure_ascii=False))
