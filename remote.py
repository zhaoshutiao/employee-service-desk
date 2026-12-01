import json,sys,importlib,time
from flask import g
from sqlalchemy import select
from app_factory import create_app
from extensions.ext_database import db
from models.account import Account,TenantAccountJoin
from models.model import App,Site
from models.dataset import Dataset,Document,DocumentSegment
from services.workflow_service import WorkflowService
from services.app_dsl_service import AppDslService
from services.dataset_service import DatasetService,DocumentService
from services.file_service import FileService
from services.entities.knowledge_entities.knowledge_entities import KnowledgeConfig,RetrievalModel
req=json.load(sys.stdin)
_,flask_app=create_app()
def emit(x):print('ES_RESULT='+json.dumps(x,ensure_ascii=False,default=str),flush=True)
with flask_app.app_context(),flask_app.test_request_context('/'):
    tenants=db.session.scalars(select(TenantAccountJoin).where(TenantAccountJoin.role=='owner')).all()
    assert len(tenants)==1,'Expected one owner workspace; select explicitly if multiple'
    tenant=tenants[0].tenant_id;owner=db.session.get(Account,tenants[0].account_id);owner.set_tenant_id(tenant);g._login_user=owner
    state=req.get('state',{}); action=req['action']; service=WorkflowService()
    if action=='knowledge':
        name='员工服务台MVP｜模拟企业制度 v1'
        dataset=db.session.get(Dataset,state.get('dataset_id')) if state.get('dataset_id') else None
        if not dataset:
            assert not db.session.scalar(select(Dataset).where(Dataset.tenant_id==tenant,Dataset.name==name)),'Existing untracked knowledge base'
            dataset=DatasetService.create_empty_dataset(tenant,name,'仅模拟公开内部规则；不含敏感资料，固定演示身份。','economy',owner,permission='only_me',retrieval_model=RetrievalModel(search_method='keyword_search',reranking_enable=False,top_k=5,score_threshold_enabled=False))
            state.update(dataset_id=dataset.id,documents=[]);emit({'state':state})
        for item in req['corpus']:
            old=db.session.scalar(select(Document).where(Document.dataset_id==dataset.id,Document.name==item['name']))
            if old:continue
            upload=FileService(db.engine).upload_file(filename=item['name'],content=item['content'].encode(),mimetype='text/plain',user=owner,source='datasets')
            config=KnowledgeConfig.model_validate({'indexing_technique':'economy','doc_form':'text_model','doc_language':'Chinese','data_source':{'info_list':{'data_source_type':'upload_file','file_info_list':{'file_ids':[upload.id]}}},'process_rule':{'mode':'custom','rules':{'pre_processing_rules':[{'id':'remove_extra_spaces','enabled':False},{'id':'remove_urls_emails','enabled':False}],'segmentation':{'separator':'\n\n','max_tokens':1000,'chunk_overlap':0}}}})
            docs,batch=DocumentService.save_document_with_dataset_id(dataset,config,owner);state['documents'].extend({'id':d.id,'name':d.name} for d in docs);emit({'state':state})
        emit({'state':state,'done':True})
    elif action=='knowledge-status':
        docs=db.session.scalars(select(Document).where(Document.dataset_id==state['dataset_id'])).all()
        emit({'documents':[{'name':d.name,'status':d.indexing_status,'error':d.error} for d in docs],'segments':len(db.session.scalars(select(DocumentSegment).where(DocumentSegment.dataset_id==state['dataset_id'])).all())})
    elif action=='models':
        from core.model_manager import ModelManager
        from graphon.model_runtime.entities.model_entities import ModelType
        out=[]
        for provider,model in [('langgenius/tongyi/tongyi','qwen3.6-plus-2026-04-02'),('langgenius/zhipuai/zhipuai','glm-4.7-flash'),('langgenius/zhipuai/zhipuai','glm-4-flash'),('langgenius/zhipuai/zhipuai','glm-4.5-flash')]:
            try:
                instance=ModelManager.for_tenant(tenant,owner.id).get_model_instance(tenant_id=tenant,provider=provider,model_type=ModelType.LLM,model=model)
                schema=instance.model_type_instance.get_model_schema(model=model,credentials=instance.credentials)
                out.append({'provider':provider,'model':model,'configured':bool(instance.credentials),'parameters':[p.name for p in schema.parameter_rules]})
            except Exception as e: out.append({'provider':provider,'available':False,'error_type':type(e).__name__})
        emit({'models':out})
    elif action=='diagnostics':
        from models.workflow import WorkflowRun,WorkflowNodeExecutionModel
        runs=db.session.scalars(select(WorkflowRun).where(WorkflowRun.app_id==state['app_id']).order_by(WorkflowRun.created_at.desc()).limit(4)).all()
        emit({'runs':[{'status':str(r.status),'error':r.error,'nodes':[{'id':n.node_id,'status':str(n.status),'error':n.error,'elapsed':n.elapsed_time} for n in db.session.scalars(select(WorkflowNodeExecutionModel).where(WorkflowNodeExecutionModel.workflow_run_id==r.id)).all()]} for r in runs]})
    elif action=='compare':
        app=db.session.get(App,state['app_id']);assert app.tenant_id==tenant and app.name==req['document']['app']['name']
        draft=service.get_draft_workflow(app_model=app)
        changes=[]
        def diff(a,b,path=''):
            if type(a)!=type(b): changes.append({'path':path,'before':a,'after':b});return
            if isinstance(a,dict):
                for k in sorted(set(a)|set(b)):
                    if k not in a or k not in b:changes.append({'path':path+'/'+k,'before':a.get(k),'after':b.get(k)})
                    else:diff(a[k],b[k],path+'/'+k)
            elif isinstance(a,list):
                if len(a)!=len(b):changes.append({'path':path,'lengths':[len(a),len(b)]})
                else:
                    for i,(x,y) in enumerate(zip(a,b)):diff(x,y,path+'/'+str(i))
            elif a!=b:changes.append({'path':path,'before':a,'after':b})
        diff(draft.graph_dict,req['document']['workflow']['graph'],'graph')
        diff(draft.features_dict,req['document']['workflow']['features'],'features')
        emit({'actual_hash':draft.unique_hash,'changes':changes})
    elif action=='deploy':
        doc=req['document'];assert doc['app']['name']=='企业内部员工服务台｜MVP'
        schemas={'start':('graphon.nodes.start.entities','StartNodeData'),'code':('graphon.nodes.code.entities','CodeNodeData'),'if-else':('graphon.nodes.if_else.entities','IfElseNodeData'),'llm':('graphon.nodes.llm.entities','LLMNodeData'),'answer':('graphon.nodes.answer.entities','AnswerNodeData'),'http-request':('graphon.nodes.http_request.entities','HttpRequestNodeData'),'knowledge-retrieval':('core.workflow.nodes.knowledge_retrieval.entities','KnowledgeRetrievalNodeData')}
        for n in doc['workflow']['graph']['nodes']:
            m,c=schemas[n['data']['type']];getattr(importlib.import_module(m),c).model_validate(n['data'])
            if n['data']['type']=='code':compile(n['data']['code'],n['id'],'exec')
        service.validate_graph_structure(graph=doc['workflow']['graph'])
        app=db.session.get(App,state.get('app_id')) if state.get('app_id') else None
        if app:
            assert app.tenant_id==tenant and app.name==doc['app']['name']
            draft=service.get_draft_workflow(app_model=app)
            assert draft.unique_hash==state['draft_hash'],'Concurrent draft changed'
            service.sync_draft_workflow(app_model=app,graph=doc['workflow']['graph'],features=doc['workflow']['features'],unique_hash=draft.unique_hash,account=owner,environment_variables=draft.environment_variables,conversation_variables=draft.conversation_variables)
        else:
            assert not db.session.scalar(select(App).where(App.tenant_id==tenant,App.name==doc['app']['name'])),'Existing untracked app'
            r=AppDslService(db.session).import_app(account=owner,import_mode='yaml-content',yaml_content=json.dumps(doc,ensure_ascii=False))
            assert str(r.status) in ('completed','completed-with-warnings'),r.model_dump_json()
            db.session.commit();app=db.session.get(App,r.app_id);app.enable_api=False;app.enable_site=False;db.session.commit()
        draft=service.get_draft_workflow(app_model=app)
        state.update(app_id=app.id,draft_hash=draft.unique_hash,url='http://localhost/app/'+app.id+'/workflow');emit({'state':state,'nodes':len(draft.graph_dict['nodes'])})
    elif action in ('run','publish','status'):
        app=db.session.get(App,state['app_id']);assert app.tenant_id==tenant and app.name=='企业内部员工服务台｜MVP'
        draft=service.get_draft_workflow(app_model=app)
        if action=='run':
            from services.app_generate_service import AppGenerateService
            from core.app.entities.app_invoke_entities import InvokeFrom
            db.session().expire_on_commit=False
            args={'inputs':{},'query':req['query'],'files':[],'response_mode':'blocking'}
            if req.get('conversation_id'):args['conversation_id']=req['conversation_id']
            t=time.monotonic();result=AppGenerateService.generate(app_model=app,user=owner,args=args,invoke_from=InvokeFrom.DEBUGGER,streaming=False)
            emit({'response':result,'seconds':round(time.monotonic()-t,2)})
        if action=='publish':
            assert draft.unique_hash==state['draft_hash']
            published=service.publish_workflow(session=db.session,app_model=app,account=owner,marked_name='员工服务台 MVP',marked_comment='原生RAG、逐步排障、预览确认与持久化工单；固定模拟员工。')
            db.session.flush();app.workflow_id=published.id;app.enable_api=False;app.enable_site=True;db.session.commit()
        if action in ('publish','status'):
            site=db.session.scalar(select(Site).where(Site.app_id==app.id))
            emit({'state':state,'actual_draft_hash':draft.unique_hash,'models':[n['data'].get('model') for n in draft.graph_dict['nodes'] if n['data']['type']=='llm'],'published':bool(app.workflow_id),'web_url':'http://localhost/chat/'+site.code if site else None})
