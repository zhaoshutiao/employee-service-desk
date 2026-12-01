"""检索证据评分，不调用LLM。未返回候选或执行失败按失败计入分母。"""
import json
from evidence_node import normalize

def evaluate(cases,traces,profile):
    by_case={t['case_id']:t for t in traces};details=[]
    for case in cases:
        if case['kind']!='answerable':continue
        t=by_case.get(case['id'],{});candidates=t.get('candidates',[])[:profile['top_k']]
        def relevant(r):
            return r.get('record_id') in case['expected_record_ids'] and all(normalize(x) in normalize(r.get('content','')) for x in case['must_contain'])
        ranks=[i for i,r in enumerate(candidates,1) if relevant(r)]
        first=min(ranks) if ranks else 0
        metadata_ok=any(relevant(r) and all(r.get(k)==v for k,v in case['expected_metadata'].items()) for r in candidates)
        details.append({'case_id':case['id'],'hit_at_1':int(first==1),'hit_at_3':int(0<first<=3),'reciprocal_rank':1/first if first else 0,
          'effective_context':int(bool(first)),'metadata_match':int(metadata_ok),'noise_count':sum(not relevant(r) for r in candidates),
          'candidate_count':len(candidates),'first_relevant_rank':first or None,'error':t.get('error')})
    n=len(details);assert n,'no answerable cases'
    mean=lambda k:sum(d[k] for d in details)/n
    total_candidates=sum(d['candidate_count'] for d in details)
    metrics={'hit_at_1':mean('hit_at_1'),'hit_at_3':mean('hit_at_3'),'mrr':mean('reciprocal_rank'),
       'effective_context_rate':mean('effective_context'),'metadata_match_rate':mean('metadata_match'),
       'noise_rate':sum(d['noise_count'] for d in details)/total_candidates if total_candidates else 1.0}
    thresholds=profile['thresholds'];checks={k:(metrics['noise_rate']<=v if k=='noise_rate_max' else metrics[k]>=v) for k,v in thresholds.items()}
    return {'case_count':n,'failures':sum(not d['effective_context'] for d in details),'metrics':metrics,'thresholds':thresholds,'checks':checks,'passed':all(checks.values()),'cases':details,
      'boundary_cases_not_scored':[c['id'] for c in cases if c['kind']!='answerable'],'limitations':['Document-grounded development retrieval benchmark, not held-out answer accuracy.','Metadata comes from a validated local manifest, not Dify native ACL metadata.','Boundary behaviors require separate answer/workflow tests.']}
