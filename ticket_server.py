"""仅模拟员工 E001；内网令牌认证；SQLite 持久化与确认提交。"""
import json, os, re, sqlite3, uuid, threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
TOKEN=os.environ['TICKET_TOKEN']
DB=os.environ.get('TICKET_DB','/data/tickets.sqlite3')
LOCK=threading.Lock()
def connection():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS drafts (session TEXT PRIMARY KEY, summary TEXT, draft_id TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, employee TEXT, summary TEXT, category TEXT, status TEXT, created TEXT, draft_id TEXT UNIQUE)')
    return c

def process(data):
    action=data.get('action'); session=str(data.get('session',''))[:100]
    if not session: return {'ok':False,'message':'缺少会话标识，未执行操作。'}
    with LOCK, connection() as c:
        if action=='draft':
            summary=str(data.get('summary','')).strip()[:2000]
            if len(summary)<5: return {'ok':False,'message':'请补充具体问题，例如：转人工：VPN连接超时，已重启客户端仍无效。'}
            if re.search(r'密码\s*[:：]|验证码\s*[:：]|\b\d{17}[0-9Xx]\b',summary):
                return {'ok':False,'message':'请勿提供密码、验证码或身份证号，请删除敏感信息后重试。'}
            did=str(uuid.uuid4()); c.execute('INSERT OR REPLACE INTO drafts VALUES (?,?,?)',(session,summary,did))
            return {'ok':True,'message':'待提交预览（尚未创建工单）\n模拟申请人：E001\n问题：'+summary+'\n\n确认无误请回复「确认提交」；取消请回复「取消提交」。'}
        if action=='cancel':
            c.execute('DELETE FROM drafts WHERE session=?',(session,)); return {'ok':True,'message':'已取消待提交草稿，未创建工单。'}
        if action=='confirm':
            d=c.execute('SELECT * FROM drafts WHERE session=?',(session,)).fetchone()
            if not d: return {'ok':False,'message':'当前会话没有待确认草稿。请先发送「转人工：具体问题」。'}
            old=c.execute('SELECT * FROM tickets WHERE draft_id=?',(d['draft_id'],)).fetchone()
            if old: return {'ok':True,'ticket_id':old['id'],'message':'该请求已提交，工单编号：'+old['id']+'，不会重复创建。'}
            summary=d['summary']; category='行政'
            for label,words in [('IT',['VPN','vpn','账号','设备','电脑','网络']),('人事',['请假','年假','入职','考勤']),('财务',['发票','报销','出差','费用'])]:
                if any(w in summary for w in words): category=label; break
            tid='ES-'+uuid.uuid4().hex[:10].upper(); created=datetime.now(timezone.utc).isoformat()
            c.execute('INSERT INTO tickets(id,employee,summary,category,status,created,draft_id) VALUES (?,?,?,?,?,?,?)',(tid,'E001',summary,category,'待受理',created,d['draft_id']))
            return {'ok':True,'ticket_id':tid,'message':f'工单创建成功\n编号：{tid}\n受理队列：{category}\n状态：待受理\n这是模拟服务队列，尚无真实专员接单。\n查询请发送「查询工单 {tid}」。'}
        if action=='query':
            tid=str(data.get('ticket_id','')).upper()
            rows=c.execute('SELECT id,summary,category,status,created FROM tickets WHERE employee=?'+(' AND id=?' if tid else '')+' ORDER BY created DESC LIMIT 10',('E001',tid) if tid else ('E001',)).fetchall()
            if not rows: return {'ok':True,'message':'未找到当前模拟员工可访问的工单。'}
            return {'ok':True,'tickets':[dict(r) for r in rows],'message':'我的模拟工单\n'+'\n\n'.join(f"编号：{r['id']}\n问题：{r['summary']}\n队列：{r['category']}\n状态：{r['status']}" for r in rows)}
        return {'ok':False,'message':'不支持的操作，未执行写入。'}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path!='/health': self.send_error(404); return
        self.send_response(200);self.end_headers();self.wfile.write(b'{"ok":true}')
    def do_POST(self):
        if self.path!='/v1/tickets': self.send_error(404);return
        if self.headers.get('Authorization')!='Bearer '+TOKEN: self.send_error(401);return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size>12000: self.send_error(413);return
            data=json.loads(self.rfile.read(size)); result=process(data)
            body=json.dumps(result,ensure_ascii=False).encode()
            self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(body)
        except Exception:
            self.send_error(500,'Service unavailable')
if __name__=='__main__':
    connection().close()
    from workbench_server import WorkbenchHandler, init
    init()
    ThreadingHTTPServer(('0.0.0.0',8765),WorkbenchHandler).serve_forever()
