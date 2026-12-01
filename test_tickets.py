import importlib.util,os,tempfile,unittest
from pathlib import Path
class Tickets(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();os.environ['TICKET_TOKEN']='test-only';os.environ['TICKET_DB']=self.tmp.name+'/tickets.db'
        spec=importlib.util.spec_from_file_location('tickets',Path(__file__).with_name('ticket_server.py'));self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m)
    def tearDown(self):self.tmp.cleanup()
    def call(self,action,session='one',**kw):return self.m.process(dict(action=action,session=session,**kw))
    def test_confirmation_and_idempotency(self):
        self.assertFalse(self.call('confirm')['ok'])
        self.assertTrue(self.call('draft',summary='VPN连接失败，重启客户端后无效')['ok'])
        self.assertNotIn('ticket_id',self.call('query'))
        first=self.call('confirm');second=self.call('confirm');self.assertEqual(first['ticket_id'],second['ticket_id'])
        self.assertEqual(len(self.call('query')['tickets']),1)
    def test_session_isolation_and_cancel(self):
        self.call('draft',summary='报销发票抬头错误，需要人工确认')
        self.assertFalse(self.call('confirm',session='other')['ok'])
        self.call('cancel');self.assertFalse(self.call('confirm')['ok'])
    def test_sensitive_and_unknown(self):
        self.assertFalse(self.call('draft',summary='账号问题，密码：123456')['ok'])
        self.assertFalse(self.call('approve')['ok'])
if __name__=='__main__':unittest.main()
