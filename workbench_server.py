"""本地模拟工作台后端。标准库、SQLite、Dify正式服务API。"""
import hashlib,hmac,json,mimetypes,os,re,secrets,sqlite3,threading,uuid
from datetime import datetime,timezone
from pathlib import Path
from http.cookies import SimpleCookie
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlparse,parse_qs
from ticket_server import Handler as LegacyHandler,DB,TOKEN
from knowledge_governance import load_manifest,snapshot
ROOT=Path(__file__).resolve().parent
USERS={'E001':{'id':'E001','name':'林晓','role':'employee','department':'产品设计','label':'员工'},'S001':{'id':'S001','name':'陈远','role':'specialist','department':'共享服务中心','label':'服务专员'},'A001':{'id':'A001','name':'周宁','role':'admin','department':'企业运营','label':'管理员'}}
STATUSES=['待受理','处理中','待员工补充','待员工确认','已解决','已取消']
TRANSITIONS={'待受理':['处理中'],'处理中':['待员工补充','待员工确认'],'待员工补充':['处理中'],'待员工确认':['已解决','处理中'],'已解决':['待受理'],'已取消':[]}
def now():return datetime.now(timezone.utc).isoformat()
def db():
    c=sqlite3.connect(DB,timeout=20);c.row_factory=sqlite3.Row;c.execute('PRAGMA journal_mode=WAL');return c
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY,user TEXT,title TEXT,dify_id TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY,conversation TEXT,role TEXT,content TEXT,created TEXT,metadata TEXT);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,user TEXT,conversation TEXT,status TEXT,error TEXT,created TEXT,request_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS ticket_events(id TEXT PRIMARY KEY,ticket TEXT,actor TEXT,kind TEXT,content TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS retrieval_traces(id TEXT PRIMARY KEY, session TEXT, query TEXT, snapshot_id TEXT, payload TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS feedback(id TEXT PRIMARY KEY,user TEXT,message TEXT,value TEXT,UNIQUE(user,message));''')
        cols={r[1] for r in c.execute('PRAGMA table_info(tickets)')}
        for name,typ in [('assignee','TEXT'),('updated','TEXT'),('priority','TEXT')]:
            if name not in cols:c.execute('ALTER TABLE tickets ADD COLUMN '+name+' '+typ)
        c.execute("UPDATE jobs SET status='failed',error='服务已重启，请重新发送问题' WHERE status='running'")
def event(c,tid,actor,kind,content):c.execute('INSERT INTO ticket_events VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),tid,actor,kind,content,now()))
def visible_ticket(c,user,tid):
    row=c.execute('SELECT * FROM tickets WHERE id=?',(tid,)).fetchone()
    if not row or (user['role']=='employee' and row['employee']!=user['id']):raise PermissionError('无法访问该工单')
    return dict(row)
def chat_job(job_id,user,cid,query):
    try:
        with db() as c: conv=dict(c.execute('SELECT * FROM conversations WHERE id=? AND user=?',(cid,user['id'])).fetchone())
        key=Path(os.environ.get('DIFY_API_KEY_FILE',str(ROOT/'.dify-api-key'))).read_text().strip()
        payload={'inputs':{},'query':query,'response_mode':'blocking','user':'workbench-'+user['id'],'auto_generate_name':False}
        if conv['dify_id']:payload['conversation_id']=conv['dify_id']
        req=Request(os.environ.get('DIFY_API_BASE','http://docker-api-1:5001/v1').rstrip('/')+'/chat-messages',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
        with urlopen(req,timeout=240) as response: result=json.load(response)
        answer=re.sub(r'<think>.*?</think>','',result.get('answer',''),flags=re.S).strip()
        if not answer or '<think>' in answer:raise ValueError('模型未返回可展示答案')
        with db() as c:
            trace=c.execute('SELECT id FROM retrieval_traces WHERE session=? AND query=? ORDER BY created DESC LIMIT 1',(result.get('conversation_id'),query)).fetchone()
            result.setdefault('metadata',{})['retrieval_trace_id']=trace['id'] if trace else None
            c.execute('UPDATE conversations SET dify_id=? WHERE id=?',(result.get('conversation_id'),cid))
            c.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),cid,'assistant',answer,now(),json.dumps(result.get('metadata',{}),ensure_ascii=False),))
            c.execute("UPDATE jobs SET status='completed' WHERE id=?",(job_id,))
    except Exception as exc:
        # 不把远端原始异常和认证信息返回给浏览器。
        reason='Dify 暂时无法完成请求，请稍后重试。工单页面仍可使用。'
        if isinstance(exc,HTTPError):reason=f'Dify 接口返回错误（HTTP {exc.code}），请稍后重试。'
        with db() as c:c.execute("UPDATE jobs SET status='failed',error=? WHERE id=?",(reason,job_id))
class WorkbenchHandler(LegacyHandler):
    def json(self,obj,status=200,headers=None):
        body=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        for k,v in (headers or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(body)
    def user(self):
        cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));token=cookie.get('workbench_session')
        if not token:raise PermissionError('请先选择演示身份登录')
        with db() as c:row=c.execute('SELECT user FROM sessions WHERE token=?',(hashlib.sha256(token.value.encode()).hexdigest(),)).fetchone()
        if not row or row['user'] not in USERS:raise PermissionError('登录已失效')
        return USERS[row['user']]
    def body(self,max_size=16000):
        if 'application/json' not in self.headers.get('Content-Type',''):raise ValueError('需要JSON请求')
        size=int(self.headers.get('Content-Length','0'))
        if size>max_size:raise ValueError('请求内容过长')
        origin=self.headers.get('Origin')
        if origin and urlparse(origin).netloc!=self.headers.get('Host'):raise PermissionError('不允许跨站请求')
        return json.loads(self.rfile.read(size) or b'{}')
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/health':return super().do_GET()
        try:
            if path.startswith('/api/'):
                if path=='/api/demo-users':return self.json({'users':list(USERS.values())})
                u=self.user()
                with db() as c:
                    if path=='/api/me':return self.json({'user':u})
                    if path=='/api/overview':
                        rows=[dict(r) for r in c.execute('SELECT * FROM tickets'+(' WHERE employee=?' if u['role']=='employee' else '')+' ORDER BY created DESC',(u['id'],) if u['role']=='employee' else ())]
                        return self.json({'total':len(rows),'open':sum(r['status'] not in ['已解决','已取消'] for r in rows),'resolved':sum(r['status']=='已解决' for r in rows),'waiting':sum(r['status']=='待受理' for r in rows),'recent':rows[:5]})
                    if path=='/api/tickets':
                        rows=c.execute('SELECT * FROM tickets'+(' WHERE employee=?' if u['role']=='employee' else '')+' ORDER BY created DESC',(u['id'],) if u['role']=='employee' else ()).fetchall();return self.json({'tickets':[dict(r) for r in rows]})
                    if path.startswith('/api/tickets/'):
                        tid=path.rsplit('/',1)[1];ticket=visible_ticket(c,u,tid)
                        events=c.execute('SELECT * FROM ticket_events WHERE ticket=? ORDER BY created',(tid,)).fetchall()
                        return self.json({'ticket':ticket,'events':[dict(r) for r in events]})
                    if path=='/api/conversations':return self.json({'conversations':[dict(r) for r in c.execute('SELECT id,title,created FROM conversations WHERE user=? ORDER BY created DESC',(u['id'],))]})
                    if path.startswith('/api/conversations/'):
                        cid=path.rsplit('/',1)[1];conv=c.execute('SELECT id,title,created FROM conversations WHERE id=? AND user=?',(cid,u['id'])).fetchone()
                        if not conv:raise PermissionError('无法访问该会话')
                        return self.json({'conversation':dict(conv),'messages':[dict(r) for r in c.execute('SELECT * FROM messages WHERE conversation=? ORDER BY created',(cid,))]})
                    if path.startswith('/api/jobs/'):
                        row=c.execute('SELECT * FROM jobs WHERE id=? AND user=?',(path.rsplit('/',1)[1],u['id'])).fetchone()
                        if not row:raise PermissionError('无法访问该任务')
                        return self.json(dict(row))
                    if path=='/api/knowledge':
                        docs=[]
                        for d in load_manifest()['documents']:
                            p=ROOT/'knowledge'/d['file']
                            docs.append({'id':p.stem,'name':p.name,'content':p.read_text(),'category':p.name.split('-')[0],'metadata':d})
                        return self.json({'documents':docs})
                    if path=='/api/quality':
                        if u['role']!='admin':raise PermissionError('需要管理员身份')
                        rows=c.execute('SELECT id,query,snapshot_id,payload,created FROM retrieval_traces ORDER BY created DESC LIMIT 30').fetchall()
                        traces=[]
                        for row in rows:
                            item=json.loads(row['payload'])
                            traces.append({'id':row['id'],'query':row['query'],'created':row['created'],'snapshot_id':row['snapshot_id'],'retrieval_query':item['retrieval_query'],'candidates':item['candidates'],'rejected':item['rejected'],'origin':'offline_evaluation' if item['session']=='offline-golden' else 'workflow'})
                        current=snapshot();report_file=Path(os.environ.get('QUALITY_REPORT_FILE',str(ROOT/'reports/latest-retrieval.json')));gate=None
                        if report_file.exists():
                            report=json.loads(report_file.read_text());gate={'current':report['snapshot']['snapshot_id']==current['snapshot_id'],'passed':report['passed'],'case_count':report['case_count'],'failures':report['failures'],'metrics':report['metrics'],'failed_cases':[x['case_id'] for x in report['cases'] if not x['effective_context']]}
                        return self.json({'snapshot':current,'gate_report':gate,'documents':load_manifest()['documents'],'traces':traces,'notice':'检索追踪是运行记录，不是模型正确率；离线门禁报告由CLI产生。'})
                    if path=='/api/admin':
                        if u['role']!='admin':raise PermissionError('需要管理员身份')
                        counts={table:c.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ['conversations','messages','tickets','feedback']}
                        jobs=[dict(r) for r in c.execute('SELECT status,count(*) count FROM jobs GROUP BY status')]
                        state=json.loads((ROOT/'deployment.json').read_text()) if (ROOT/'deployment.json').exists() else {'url':os.environ.get('DIFY_APP_URL','http://localhost/apps')}
                        return self.json({'counts':counts,'jobs':jobs,'dify_url':state['url'],'model':'glm-4.7-flash','documents':8,'mode':'本地模拟环境'})
                return self.json({'error':'接口不存在'},404)
            allowed={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if path not in allowed:return self.json({'error':'页面不存在'},404)
            p=ROOT/'web'/allowed[path];body=p.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(p.name)[0]+'; charset=utf-8');self.send_header('Cache-Control','no-cache');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(body)
        except PermissionError as e:self.json({'error':str(e)},403)
        except Exception:self.json({'error':'暂时无法加载，请稍后重试'},500)
    def do_POST(self):
        if urlparse(self.path).path=='/v1/tickets':return super().do_POST()
        path=urlparse(self.path).path
        try:
            if path=='/v1/retrieval-traces':
                if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+TOKEN):return self.json({'error':'Unauthorized'},401)
                data=self.body(max_size=128000)
                uuid.UUID(data['trace_id'])
                if not re.fullmatch(r'[a-f0-9]{64}',str(data.get('snapshot_id',''))):raise ValueError('Invalid snapshot')
                if len(data.get('candidates',[]))>20 or len(data.get('rejected',[]))>20:raise ValueError('Too many candidates')
                allowed=['schema_version','trace_id','session','query','retrieval_query','snapshot_id','knowledge_release','profile','candidates','rejected']
                data={k:data[k] for k in allowed};data['query']=str(data['query'])[:2000];data['retrieval_query']=str(data['retrieval_query'])[:2000]
                current=snapshot()
                if data['snapshot_id']!=current['snapshot_id']:raise ValueError('Snapshot mismatch; deploy matching workflow and source')
                with db() as c:c.execute('INSERT OR IGNORE INTO retrieval_traces VALUES(?,?,?,?,?,?)',(data['trace_id'],data['session'],data['query'],data['snapshot_id'],json.dumps(data,ensure_ascii=False),now()))
                return self.json({'ok':True,'trace_saved':True,'trace_id':data['trace_id']})
            body=self.body()
            if path=='/api/login':
                uid=body.get('user_id')
                if uid not in USERS:raise ValueError('无效演示身份')
                token=secrets.token_urlsafe(32)
                with db() as c:c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,now()))
                return self.json({'user':USERS[uid]},headers={'Set-Cookie':'workbench_session='+token+'; HttpOnly; SameSite=Strict; Path=/'})
            u=self.user()
            if path=='/api/logout':
                cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));token=cookie.get('workbench_session')
                if token:
                    with db() as c:c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(token.value.encode()).hexdigest(),))
                return self.json({'ok':True},headers={'Set-Cookie':'workbench_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/'})
            if path=='/api/chat':
                if u['role']!='employee':raise PermissionError('请使用员工身份咨询；专员请在工单中处理问题')
                query=str(body.get('query','')).strip()
                if not query or len(query)>2000:raise ValueError('请输入1至2000字的问题')
                request_id=str(body.get('request_id',''))
                if not re.fullmatch(r'[a-zA-Z0-9-]{8,80}',request_id):raise ValueError('缺少有效请求标识')
                cid=body.get('conversation_id');jid=str(uuid.uuid4())
                with db() as c:
                    old=c.execute('SELECT * FROM jobs WHERE request_id=?',(u['id']+':'+request_id,)).fetchone()
                    if old:return self.json({'job_id':old['id'],'conversation_id':old['conversation']})
                    if cid:
                        if not c.execute('SELECT id FROM conversations WHERE id=? AND user=?',(cid,u['id'])).fetchone():raise PermissionError('无法访问该会话')
                        if c.execute("SELECT id FROM jobs WHERE conversation=? AND status='running'",(cid,)).fetchone():raise ValueError('请等待当前回答完成')
                    else:
                        cid=str(uuid.uuid4());c.execute('INSERT INTO conversations VALUES(?,?,?,?,?)',(cid,u['id'],query[:35],None,now()))
                    c.execute('INSERT INTO messages VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),cid,'user',query,now(),'{}'))
                    c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?)',(jid,u['id'],cid,'running',None,now(),u['id']+':'+request_id))
                threading.Thread(target=chat_job,args=(jid,u,cid,query),daemon=True).start()
                return self.json({'job_id':jid,'conversation_id':cid},202)
            if path=='/api/tickets':
                if u['role']!='employee':raise PermissionError('请使用员工身份提交申请')
                summary=str(body.get('summary','')).strip();category=body.get('category');request_id=str(body.get('request_id',''))
                if not 5<=len(summary)<=2000:raise ValueError('请填写5至2000字的问题描述')
                if re.search(r'密码\s*[:：]|验证码\s*[:：]|\b\d{17}[0-9Xx]\b',summary):raise ValueError('请删除密码、验证码或身份证号')
                if category not in ['IT','人事','财务','行政']:raise ValueError('请选择服务类别')
                if body.get('confirmed') is not True:raise ValueError('请先确认申请内容')
                if not re.fullmatch(r'[a-zA-Z0-9-]{8,80}',request_id):raise ValueError('缺少有效请求标识')
                did='web:'+u['id']+':'+request_id
                with db() as c:
                    old=c.execute('SELECT id FROM tickets WHERE draft_id=?',(did,)).fetchone()
                    if old:return self.json({'ticket_id':old['id']})
                    tid='ES-'+uuid.uuid4().hex[:10].upper()
                    c.execute('INSERT INTO tickets(id,employee,summary,category,status,created,draft_id,updated,priority) VALUES(?,?,?,?,?,?,?,?,?)',(tid,u['id'],summary,category,'待受理',now(),did,now(),'普通'))
                    event(c,tid,u['id'],'created','员工确认提交申请')
                return self.json({'ticket_id':tid},201)
            if path.startswith('/api/tickets/'):
                tid=path.rsplit('/',1)[1];action=body.get('action');content=str(body.get('content','')).strip()[:2000]
                with db() as c:
                    row=visible_ticket(c,u,tid);status=row['status'];new=status;assignee=row.get('assignee')
                    if action=='reply':
                        if not content:raise ValueError('请输入回复内容')
                        if status in ['已解决','已取消']:raise ValueError('请重新打开工单后回复')
                        if u['role']=='employee' and status=='待员工补充':new='处理中'
                        event(c,tid,u['id'],'reply',content)
                    elif action=='transition':
                        new=body.get('status')
                        if new not in TRANSITIONS.get(status,[]):raise ValueError('不允许此状态变更')
                        if u['role']=='employee':
                            if (status,new) not in [('待员工确认','已解决'),('待员工确认','处理中'),('已解决','待受理')]:raise PermissionError('员工无权执行此操作')
                        else:
                            if new=='已解决':raise PermissionError('最终解决需员工确认')
                            if new in ['待员工补充','待员工确认'] and not content:raise ValueError('请填写需要补充的信息或处理结果')
                            if not assignee:assignee=u['id']
                        event(c,tid,u['id'],'status',status+' → '+new+(('：'+content) if content else ''))
                    elif action=='cancel':
                        if u['role']!='employee':raise PermissionError('仅提交人可取消')
                        if status in ['已解决','已取消']:raise ValueError('当前状态不能取消')
                        new='已取消';event(c,tid,u['id'],'status','员工取消申请')
                    else:raise ValueError('不支持的操作')
                    c.execute('UPDATE tickets SET status=?,assignee=?,updated=? WHERE id=?',(new,assignee,now(),tid))
                return self.json({'ok':True,'status':new})
            if path=='/api/feedback':
                if body.get('value') not in ['有用','无用']:raise ValueError('无效反馈')
                with db() as c:
                    row=c.execute('SELECT m.id FROM messages m JOIN conversations c ON m.conversation=c.id WHERE m.id=? AND c.user=? AND m.role=?',(body.get('message_id'),u['id'],'assistant')).fetchone()
                    if not row:raise PermissionError('无法评价该回答')
                    c.execute('INSERT INTO feedback VALUES(?,?,?,?) ON CONFLICT(user,message) DO UPDATE SET value=excluded.value',(str(uuid.uuid4()),u['id'],row['id'],body['value']))
                return self.json({'ok':True})
            self.json({'error':'接口不存在'},404)
        except PermissionError as e:self.json({'error':str(e)},403)
        except (ValueError,json.JSONDecodeError) as e:self.json({'error':str(e)},400)
        except Exception:self.json({'error':'操作失败，数据未确认更新，请刷新检查'},500)
