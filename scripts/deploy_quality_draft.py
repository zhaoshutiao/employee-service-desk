"""只更新现有Dify草稿中的证据/追踪节点，不发布，不改模型。备份写入被忽略的reports。"""
import argparse,copy,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from build import build
p=argparse.ArgumentParser();p.add_argument('--state-file',required=True);p.add_argument('--ticket-url',required=True);p.add_argument('--backup',required=True);a=p.parse_args()
backup=Path(a.backup);assert not backup.exists(),'backup exists; choose a new path'
state=json.loads(Path(a.state_file).read_text());os.environ['TICKET_SERVICE_URL']=a.ticket_url
doc=build(state['dataset_id'],'')
SCRIPT=r'''
import copy,json,sys,importlib
from sqlalchemy import select
from app_factory import create_app
from extensions.ext_database import db
from models.model import App
from models.account import Account,TenantAccountJoin
from services.workflow_service import WorkflowService
req=json.loads(sys.stdin.readline());_,flask=create_app()
with flask.app_context():
 app=db.session.get(App,req['app_id']);assert app and app.name=='企业智能服务助手'
 membership=db.session.scalars(select(TenantAccountJoin).where(TenantAccountJoin.tenant_id==app.tenant_id,TenantAccountJoin.role=='owner')).one()
 owner=db.session.get(Account,membership.account_id);owner.set_tenant_id(app.tenant_id)
 service=WorkflowService();draft=service.get_draft_workflow(app_model=app)
 original=copy.deepcopy(draft.graph_dict);graph=copy.deepcopy(original);fresh={n['id']:n for n in req['document']['workflow']['graph']['nodes']}
 models={n['id']:n['data']['model'] for n in original['nodes'] if n['data']['type']=='llm'}
 assert set(models)=={'rewrite','answer_llm'}
 original_nodes={n['id']:n for n in graph['nodes']};assert 'evidence' in original_nodes and 'retrieve' in original_nodes
 assert original_nodes['retrieve']['data']['dataset_ids']==[req['dataset_id']]
 for key in ['code','variables','outputs','title']:original_nodes['evidence']['data'][key]=fresh['evidence']['data'][key]
 if 'trace' not in original_nodes:graph['nodes'].append(fresh['trace'])
 else:original_nodes['trace']['data']=fresh['trace']['data']
 llm=original_nodes['answer_llm']['data'];llm['context']={'enabled':False,'variable_selector':[]}
 for prompt in llm['prompt_template']:
  prompt['text']=prompt['text'].replace('{{#context#}}','[只使用校验后的证据]')
 graph['edges']=[e for e in graph['edges'] if not (e['source']=='evidence' and e['target']=='answer_llm') and not (e['source']=='evidence' and e['target']=='trace') and not(e['source']=='trace' and e['target']=='answer_llm')]
 graph['edges'].extend(e for e in req['document']['workflow']['graph']['edges'] if (e['source'],e['target']) in [('evidence','trace'),('trace','answer_llm')])
 from graphon.nodes.code.entities import CodeNodeData
 from graphon.nodes.http_request.entities import HttpRequestNodeData
 CodeNodeData.model_validate(original_nodes['evidence']['data']);HttpRequestNodeData.model_validate(fresh['trace']['data'])
 compile(original_nodes['evidence']['data']['code'],'evidence','exec');service.validate_graph_structure(graph=graph)
 assert models=={n['id']:n['data']['model'] for n in graph['nodes'] if n['data']['type']=='llm'}
 record={'app_id':app.id,'published_workflow_id':app.workflow_id,'draft_hash':draft.unique_hash,'graph':original,'features':draft.features_dict}
 # 先把备份传回宿主机持久保存，再等待明确继续指令。
 print('BACKUP='+json.dumps(record,ensure_ascii=False),flush=True)
 assert sys.stdin.readline().strip()=='APPLY','Backup not acknowledged'
 published=app.workflow_id
 service.sync_draft_workflow(app_model=app,graph=graph,features=draft.features_dict,unique_hash=draft.unique_hash,account=owner,environment_variables=draft.environment_variables,conversation_variables=draft.conversation_variables)
 db.session.commit();assert app.workflow_id==published
 print('RESULT='+json.dumps({'draft_updated':True,'published_unchanged':True,'models_unchanged':True,'nodes':len(graph['nodes'])}),flush=True)
'''
proc=subprocess.Popen(['docker','exec','-i',os.environ.get('DIFY_API_CONTAINER','docker-api-1'),'/app/api/.venv/bin/python','-c',SCRIPT],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
# JSON首行用于输入，保留stdin用于备份确认。
proc.stdin.write(json.dumps({'app_id':state['app_id'],'dataset_id':state['dataset_id'],'document':doc},ensure_ascii=False)+'\n');proc.stdin.flush()
# 容器脚本使用readline只读取JSON首行。
for line in proc.stdout:
 if line.startswith('BACKUP='):
  backup.parent.mkdir(parents=True,exist_ok=True);backup.write_text(json.dumps(json.loads(line[7:]),ensure_ascii=False,indent=2)+'\n');proc.stdin.write('APPLY\n');proc.stdin.flush()
 elif line.startswith('RESULT='):print(line[7:].strip())
proc.wait()
if proc.returncode:print(proc.stderr.read()[-2500:]);raise SystemExit(proc.returncode)
