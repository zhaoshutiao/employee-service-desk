"""此模块也嵌入 Dify Code 节点。MANIFEST 与 RELEASE 由构建器注入。"""
import json,re,uuid,datetime,hashlib

def normalize(s):return re.sub(r'\s+','',s)

def main(records: list, query: str='', retrieval_query: str='', session: str='') -> dict:
    by_file={d['file']:d for d in MANIFEST['documents']}
    today=datetime.date.today().isoformat();items=[];rejected=[]
    for r in records[:20]:
        meta=r.get('metadata') or {};filename=meta.get('document_name') or r.get('title','')
        if globals().get('DATASET_SCOPE') and meta.get('dataset_id') not in DATASET_SCOPE:
            rejected.append({'reason':'dataset_scope_mismatch'});continue
        d=by_file.get(filename)
        if not d:
            rejected.append({'reason':'unknown_document'});continue
        if d['status']!='published' or d['effective_from']>today or (d.get('effective_to') and today>=d['effective_to']):
            rejected.append({'record_id':d['record_id'],'reason':'not_current_published'});continue
        text=r.get('content','');plain=normalize(text)
        if not plain or plain not in normalize(d['source_text']):
            rejected.append({'record_id':d['record_id'],'reason':'source_content_mismatch'});continue
        items.append({'source':len(items)+1,'title':filename,'content':text,'record_id':d['record_id'],
          'version':d['version'],'owner':d['owner'],'audience':d['audience'],'effective_from':d['effective_from'],
          'source_sha256':d['sha256'],'document_id':meta.get('document_id'),'segment_id':meta.get('segment_id') or meta.get('chunk_id'),
          'dataset_id':meta.get('dataset_id'),'score':r.get('score',meta.get('score'))})
    trace={'schema_version':1,'trace_id':str(uuid.uuid4()),'session':session,'query':query[:2000],
           'retrieval_query':retrieval_query[:2000],'snapshot_id':RELEASE['snapshot_id'],
           'knowledge_release':RELEASE['knowledge_release'],'profile':RELEASE['retrieval_profile'],
           'candidates':items,'rejected':rejected}
    return {'evidence':json.dumps(items,ensure_ascii=False),'trace_json':json.dumps(trace,ensure_ascii=False),'trace_id':trace['trace_id'],'accepted_count':len(items)}
