"""只验证质量接口与原始资料展示，不调用模型、不改工单。"""
import http.cookiejar,json,os
from urllib.request import Request,build_opener,HTTPCookieProcessor
from urllib.error import HTTPError
BASE=os.environ.get('WORKBENCH_URL','http://127.0.0.1:8766')
def call(o,path,data=None,expected=200,token=None):
 headers={'Content-Type':'application/json'}
 if token:headers['Authorization']='Bearer '+token
 r=Request(BASE+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
 try:
  with o.open(r,timeout=10) as response:code=response.status;result=json.load(response)
 except HTTPError as e:code=e.code;result=json.load(e)
 assert code==expected,(path,code,result)
 return result
employee=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()));admin=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
call(employee,'/api/login',{'user_id':'E001'});call(admin,'/api/login',{'user_id':'A001'})
call(employee,'/api/quality',expected=403)
d=call(admin,'/api/quality');assert len(d['documents'])==8
assert all(x['owner'] and x['version'] and x['sha256'] for x in d['documents'])
assert d['gate_report'] and d['gate_report']['current'] and not d['gate_report']['passed']
assert d['gate_report']['case_count']==24 and d['gate_report']['failures']==5
assert len(d['traces'])>=24 and all(x['origin']=='offline_evaluation' for x in d['traces'][:24])
assert len([x for x in d['traces'] if x['snapshot_id']==d['snapshot']['snapshot_id']])>=24
assert all('record_id' in x for t in d['traces'] for x in t['candidates'])
call(admin,'/v1/retrieval-traces',{},401)
assert len(call(employee,'/api/knowledge')['documents'])==8
print('Quality API checks passed: permissions, 8 metadata records, current failed gate, 24 labelled retrieval traces, authentication, source display.')
