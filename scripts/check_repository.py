"""检查脱敏DSL与禁止入库文件。不依赖网络或外部扫描服务。"""
import json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
doc=json.loads((ROOT/'workflows/employee-service.yml').read_text())
assert doc['workflow']['environment_variables'][0]['value']=='','Workflow must not contain a token'
assert all(n['data']['dataset_ids']==['00000000-0000-0000-0000-000000000000'] for n in doc['workflow']['graph']['nodes'] if n['data']['type']=='knowledge-retrieval'),'Do not publish a local knowledge-base ID'
r=subprocess.run(['git','ls-files','-z'],cwd=ROOT,text=True,capture_output=True,check=True)
for name in r.stdout.split('\0'):
 if not name:continue
 p=Path(name)
 assert not any(x in {'.secrets','reports','data','__pycache__'} for x in p.parts),name
 assert p.name not in {'.env','.ticket-token','.dify-api-key','deployment.json'},name
 assert '.sqlite' not in name and not name.endswith(('.db','.pem','.key')),name
print('Repository boundaries and sanitized workflow passed.')
