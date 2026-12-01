"""只初始化本地配置，不覆盖已有文件；不输出令牌。"""
from pathlib import Path
import secrets
ROOT=Path(__file__).resolve().parent
if not (ROOT/'.env').exists():
    (ROOT/'.env').write_text((ROOT/'.env.example').read_text().replace('TICKET_TOKEN=','TICKET_TOKEN='+secrets.token_urlsafe(32)))
    (ROOT/'.env').chmod(0o600)
folder=ROOT/'.secrets';folder.mkdir(exist_ok=True);folder.chmod(0o700)
key=folder/'dify_api_key'
if not key.exists():key.touch(mode=0o600)
print('本地配置已就绪。将Dify应用API密钥填入 .secrets/dify_api_key；配置不会提交到Git。')
