import http.cookiejar,json,time,uuid,os
from urllib.request import Request,build_opener,HTTPCookieProcessor
from urllib.error import HTTPError
from pathlib import Path
BASE=os.environ.get('WORKBENCH_URL','http://127.0.0.1:8766');checks=[]
def client(user):
    o=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    call(o,'/api/login',{'user_id':user});return o
def call(o,path,data=None,expected=200):
    req=Request(BASE+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'} if data is not None else {},method='POST' if data is not None else 'GET')
    try:
        with o.open(req,timeout=15) as r:status=r.status;d=json.load(r)
    except HTTPError as e:status=e.code;d=json.load(e)
    assert status==expected,(path,status,d)
    return d
def check(name):checks.append(name);print('PASS '+name,flush=True)
def main():
    e=client('E001');s=client('S001');a=client('A001')
    assert call(e,'/api/me')['user']['role']=='employee';check('模拟登录与服务端身份')
    call(e,'/api/admin',expected=403);check('员工不能访问管理接口')
    call(s,'/api/chat',{'query':'test','request_id':str(uuid.uuid4())},403);check('专员不能冒用员工咨询')
    request_id=str(uuid.uuid4());data={'summary':'联调测试：VPN超时，已重启客户端仍无效。','category':'IT','request_id':request_id}
    call(e,'/api/tickets',data,400);check('未确认不创建工单')
    data['confirmed']=True;tid=call(e,'/api/tickets',data,201)['ticket_id']
    assert call(e,'/api/tickets',data)['ticket_id']==tid;check('创建工单与重复提交防重')
    call(e,'/api/tickets/'+tid,{'action':'transition','status':'处理中'},403);check('员工不能自行接单')
    call(s,'/api/tickets/'+tid,{'action':'transition','status':'处理中'});check('专员接单')
    call(s,'/api/tickets/'+tid,{'action':'transition','status':'待员工补充','content':'请补充发生时间'});check('专员请求补充')
    call(e,'/api/tickets/'+tid,{'action':'reply','content':'今天下午两点发生'});assert call(e,'/api/tickets/'+tid)['ticket']['status']=='处理中';check('员工补充后返回处理中')
    call(s,'/api/tickets/'+tid,{'action':'transition','status':'待员工确认','content':'已完成模拟网络配置修复，请确认'});check('专员提交处理结果')
    call(s,'/api/tickets/'+tid,{'action':'transition','status':'已解决'},403);check('专员不能替员工确认解决')
    call(e,'/api/tickets/'+tid,{'action':'transition','status':'已解决'});check('员工确认解决')
    call(e,'/api/tickets/'+tid,{'action':'transition','status':'待受理'});check('工单重新打开')
    assert len(call(e,'/api/tickets/'+tid)['events'])>=7;check('状态与沟通记录可追溯')
    call(e,'/api/tickets/ES-NONEXIST',expected=403);check('不可访问不存在的工单')
    assert len(call(e,'/api/knowledge')['documents'])==8;check('知识资料原文可读')
    assert call(a,'/api/admin')['model']=='glm-4.7-flash';check('管理概览与模型保持原配置')
    chat=call(e,'/api/chat',{'query':'查询工单','request_id':str(uuid.uuid4())},202)
    deadline=time.monotonic()+100
    while time.monotonic()<deadline:
        job=call(e,'/api/jobs/'+chat['job_id'])
        if job['status']!='running':break
        time.sleep(1)
    assert job['status']=='completed',job
    messages=call(e,'/api/conversations/'+chat['conversation_id'])['messages'];answer=messages[-1]['content']
    assert '工单' in answer and tid in answer,answer
    check('工作台经Dify正式API查询同一工单数据库')
    call(s,'/api/conversations/'+chat['conversation_id'],expected=403);check('会话身份隔离')
    (Path(__file__).parent/'reports').mkdir(exist_ok=True)
    (Path(__file__).parent/'reports/workbench-live.json').write_text(json.dumps({'passed':len(checks),'checks':checks,'ticket_id':tid,'dify_answer':answer},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
