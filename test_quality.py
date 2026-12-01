import copy,json,tempfile,unittest,shutil
from pathlib import Path
import evidence_node
from knowledge_governance import ROOT,load_manifest,snapshot
from evaluation.quality import evaluate
class Quality(unittest.TestCase):
 def setUp(self):
  self.manifest=load_manifest();self.release=snapshot()
  for d in self.manifest['documents']:d['source_text']=(ROOT/'knowledge'/d['file']).read_text()
  evidence_node.MANIFEST=self.manifest;evidence_node.RELEASE=self.release
  self.doc=next(d for d in self.manifest['documents'] if d['record_id']=='FIN-001')
 def records(self,**kw):return [{'title':self.doc['file'],'content':kw.get('text',self.doc['source_text']),'metadata':{'document_name':self.doc['file'],'score':.8}}]
 def test_source_provenance(self):
  out=evidence_node.main(self.records(),'上海住宿');trace=json.loads(out['trace_json']);c=trace['candidates'][0]
  self.assertEqual(c['record_id'],'FIN-001');self.assertEqual(c['source_sha256'],self.doc['sha256']);self.assertEqual(trace['snapshot_id'],self.release['snapshot_id'])
 def test_content_mismatch_rejected(self):
  t=json.loads(evidence_node.main(self.records(text='住宿上限9999元'))['trace_json']);self.assertEqual(t['candidates'],[]);self.assertEqual(t['rejected'][0]['reason'],'source_content_mismatch')
 def test_expired_rejected(self):
  self.doc['effective_to']='2026-02-01';self.assertEqual(evidence_node.main(self.records())['accepted_count'],0)
 def test_draft_rejected(self):
  self.doc['status']='draft';self.assertEqual(evidence_node.main(self.records())['accepted_count'],0)
 def test_unknown_source_rejected(self):self.assertEqual(evidence_node.main([{'title':'unknown','content':'text'}])['accepted_count'],0)
 def test_manifest_rejects_unrecorded_change(self):
  with tempfile.TemporaryDirectory() as folder:
   shutil.copytree(ROOT/'knowledge',Path(folder)/'knowledge');p=Path(folder)/'knowledge'/self.doc['file'];p.write_text('changed')
   with self.assertRaises(AssertionError):load_manifest(Path(folder))
 def test_metrics_do_not_use_answer(self):
  case={'id':'q','kind':'answerable','expected_record_ids':['FIN-001'],'must_contain':['600元'],'expected_metadata':{'version':'1.0'}}
  t=json.loads(evidence_node.main(self.records())['trace_json']);t['case_id']='q';result=evaluate([case],[t],self.release['retrieval_profile']);self.assertTrue(result['passed'])
  t['candidates'][0]['content']='上海 400元';self.assertFalse(evaluate([case],[t],self.release['retrieval_profile'])['passed'])
 def test_missing_results_are_failures(self):
  case={'id':'q','kind':'answerable','expected_record_ids':['FIN-001'],'must_contain':['600元'],'expected_metadata':{}}
  r=evaluate([case],[],self.release['retrieval_profile']);self.assertEqual(r['failures'],1);self.assertFalse(r['passed'])
 def test_metadata_mismatch_fails_gate(self):
  case={'id':'q','kind':'answerable','expected_record_ids':['FIN-001'],'must_contain':['600元'],'expected_metadata':{'version':'2.0'}}
  t=json.loads(evidence_node.main(self.records())['trace_json']);t['case_id']='q';r=evaluate([case],[t],self.release['retrieval_profile']);self.assertEqual(r['metrics']['metadata_match_rate'],0);self.assertFalse(r['passed'])
if __name__=='__main__':unittest.main()
