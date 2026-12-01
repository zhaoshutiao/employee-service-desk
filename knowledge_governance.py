"""知识清单与可复现快照。内容来自 knowledge/*.txt，清单只描述来源与适用范围。"""
import hashlib,json
from datetime import date
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def digest(data):return hashlib.sha256(data).hexdigest()
def load_manifest(root=ROOT):
    root=Path(root); manifest=json.loads((root/'knowledge/manifest.json').read_text())
    seen=set()
    for doc in manifest['documents']:
        assert doc['record_id'] not in seen,'duplicate record identity';seen.add(doc['record_id'])
        assert Path(doc['file']).name==doc['file'],'invalid source path'
        content=(root/'knowledge'/doc['file']).read_bytes()
        assert digest(content)==doc['sha256'],'content changed without manifest revision: '+doc['file']
        for key in ['title','owner','version','effective_from','audience','status']:
            assert doc.get(key),'missing '+key
        date.fromisoformat(doc['effective_from'])
        if doc.get('effective_to'):assert doc['effective_to']>doc['effective_from']
    actual={p.name for p in (root/'knowledge').glob('*.txt')}
    assert actual=={d['file'] for d in manifest['documents']},'manifest/source mismatch'
    return manifest

def corpus(root=ROOT):
    m=load_manifest(root)
    return [{'name':d['file'],'content':(Path(root)/'knowledge'/d['file']).read_text()} for d in m['documents'] if d['status']=='published']

def snapshot(root=ROOT):
    root=Path(root);m=load_manifest(root)
    policy=json.loads((root/'evaluation/retrieval_profile.json').read_text())
    files=['knowledge/manifest.json','evaluation/golden_cases.json','evaluation/retrieval_profile.json','evidence_node.py','build.py','workflow_helpers.py','knowledge_governance.py','evaluation/quality.py','scripts/quality_release.py','scripts/deploy_quality_draft.py','manage.py','connect_dify.py']
    assets={f:digest((root/f).read_bytes()) for f in files}
    assets.update({'knowledge/'+d['file']:d['sha256'] for d in m['documents']})
    payload={'schema_version':1,'knowledge_release':m['release'],'retrieval_profile':policy,'assets':assets}
    payload['snapshot_id']=digest(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode())
    return payload
