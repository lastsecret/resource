import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import workflow14 as w
import task_scope as ts
import acceptance_gate as ac
from declarative import collect
RID='JCK3-NULL-PRIMITIVES-001'

def scan(hits,rid=RID,status='DETECTED',**kw):
    return {'evaluations':[{'rule_id':rid,'status':status,'applicability':'REVIEW_REQUIRED','location_evidence':hits,**kw}]}
def hit(n,module='a:b'):return {'module':module,'location':f'A.java:{n}'}

class TaskScope(unittest.TestCase):
    def setUp(self):
        self.m=w.tasks_from(scan([hit(1),hit(2)]),'BASELINE');self.t=self.m['tasks'][0];self.tid=self.t['task_id'];self.ids=self.t['finding_ids'];self.case='.|T|test';self.tests={self.tid:{'cases':[self.case]}};self.g={'task_id':self.tid,'observation_ids':self.ids,'disposition':'TEST','reason':'synthetic same mapper','tests':[self.case]};self.c={'tests':self.tests,'finding_groups':[self.g]}
    def test_large_workload(self):
        rules=list(w.rule_policy())[:15];r={'evaluations':[{'rule_id':rid,'status':'DETECTED','applicability':'REVIEW_REQUIRED','location_evidence':[hit(i) for i in range(200)]} for rid in rules]};m=w.tasks_from(r,'BASELINE');self.assertEqual(m['stats']['task_count'],15);self.assertEqual(m['stats']['location_observations'],3000);self.assertEqual(sum(len(t['locations']) for t in m['tasks']),3000)
    def test_module_isolation(self):
        m=w.tasks_from(scan([hit(1),hit(2),hit(1,'b:c'),hit(1,None)]),'BASELINE');self.assertEqual(len(m['tasks']),3)
    def test_unbound_directories_separate(self):
        m=w.tasks_from(scan([{**hit(1,None),'module_dir':'a'},{**hit(2,None),'module_dir':'b'}]),'BASELINE');self.assertEqual(len(m['tasks']),2)
    def test_previous_manifest_digest_required(self):
        m=copy.deepcopy(self.m);m['tasks'][0]['observations'].pop()
        with self.assertRaisesRegex(ValueError,'manifest changed'):w.tasks_from(scan([hit(3)]),'BASELINE',m)
    def test_fallback_keeps_unbound_location(self):
        m=w.tasks_from(scan([hit(1)],locations=['A.java:1','B.java:2']),'BASELINE');self.assertEqual(len(m['tasks']),2);self.assertEqual(m['stats']['location_count_per_rule_module'],2)
    def test_identical_observation_dedup(self):
        m=w.tasks_from(scan([hit(1),hit(1)]),'BASELINE');self.assertEqual(len(m['tasks'][0]['observations']),1)
    def test_rescan_preserves_group_and_old_evidence(self):
        old=copy.deepcopy(self.m);m=w.tasks_from(scan([hit(9)]),'POST_REWRITE',self.m);self.assertEqual(self.m,old);self.assertEqual(len(m['tasks']),1);self.assertEqual(m['tasks'][0]['task_id'],self.tid);self.assertEqual(len(m['tasks'][0]['finding_ids']),3);self.assertTrue(set(self.ids)<=set(m['tasks'][0]['finding_ids']))
    def test_repeat_same_scan_no_duplicate(self):
        m=w.tasks_from(scan([hit(1),hit(2)]),'BASELINE',self.m);self.assertEqual(m,self.m)
    def test_negative_scope_preserved_separate_review_kind(self):
        m=w.tasks_from(scan([],status='NOT_DETECTED',matched_component_modules=['a:b','c:d']),'BASELINE');self.assertEqual(m['stats']['review_only_tasks'],2);self.assertEqual(m['stats']['candidate_work_tasks'],0)
    def test_acceptance_not_multiplied_by_locations(self):self.assertEqual(len(ac.expected(self.m)),len(ac.specs(RID)))
    def test_old_manifest_rejected(self):
        with self.assertRaisesRegex(ValueError,'Old task model'):w.tasks_from(scan([hit(1)]),'BASELINE',{'tasks':[]})
    def test_missing_group_preflight_blocks(self):
        with self.assertRaisesRegex(ValueError,'coverage incomplete'):ts.validate(self.m,[],self.tests,True)
    def test_draft_blocked_group(self):
        rows=ts.template(self.m,{});self.assertEqual(rows[0]['disposition'],'BLOCKED');rows[0]['reason']='unresolved'
        with self.assertRaisesRegex(ValueError,'unresolved'):ts.validate(self.m,rows,self.tests,True)
    def test_group_split_covers_each_observation(self):
        rows=[{**self.g,'observation_ids':[i]} for i in self.ids];self.assertEqual(ts.validate(self.m,rows,self.tests,True),rows)
    def test_duplicate_group_rejected(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):ts.validate(self.m,[self.g,self.g],self.tests,True)
    def test_foreign_finding_rejected(self):
        with self.assertRaisesRegex(ValueError,'Unknown'):ts.validate(self.m,[{**self.g,'observation_ids':['F-unknown']}],self.tests,True)
    def test_required_behavior_cannot_use_assessment(self):
        with self.assertRaisesRegex(ValueError,'requires paired'):ts.validate(self.m,[{**self.g,'disposition':'ASSESSMENT','tests':[]}],self.tests,True)
    def test_unrelated_test_rejected(self):
        with self.assertRaisesRegex(ValueError,'same task'):ts.validate(self.m,[{**self.g,'tests':['other|T|test']}],self.tests,True)
    def test_previous_test_cannot_be_waived(self):
        with self.assertRaisesRegex(ValueError,'test removed'):ts.validate(self.m,[{**self.g,'disposition':'NOT_APPLICABLE','tests':[]}],self.tests,True,self.c)
    def test_new_finding_requires_contract_extension(self):
        m=w.tasks_from(scan([hit(9)]),'POST_REWRITE',self.m);rows=ts.template(m,self.c);self.assertEqual(len(rows),2);self.assertEqual(rows[0],self.g)
        with self.assertRaisesRegex(ValueError,'coverage incomplete'):ts.validate(m,[self.g],self.tests,True)
    def test_response_requires_exact_partition(self):
        r={'observation_ids':[self.ids[0]],'disposition':'TEST','reason':'synthetic','evidence':[{'path':'A.java'}]}
        with self.assertRaisesRegex(ValueError,'Unknown'):ts.validate_response(self.t,[r],self.c,lambda x:x)
    def test_final_gate_missing_groups_and_skipped_tests(self):
        self.assertIn('FINDING_GROUP_PLAN_INCOMPLETE',ts.issues(self.m,{}, {},{},{}));self.assertIn('FINDING_GROUP_RESPONSE_INCOMPLETE',ts.issues(self.m,self.c,{}, {self.case:'PASS'},{self.case:'PASS'}))
        rr=ts.response_template(self.t,self.c);rr[0].update(reason='synthetic review',evidence=[{'path':'A.java'}]);l={'responses':{self.tid:{'finding_reviews':ts.validate_response(self.t,rr,self.c,lambda x:x)}}};self.assertEqual(ts.issues(self.m,self.c,l,{self.case:'PASS'},{self.case:'PASS'}),[]);self.assertIn('FINDING_GROUP_TEST_MISSING_OR_FAILED',ts.issues(self.m,self.c,l,{self.case:'PASS'},{self.case:'SKIP'}))
    def test_declarative_full_capture_removes_200_hit_cap(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'A.java').write_text('class A {\n'+'\n'.join(f'void a{i}() {{ new ObjectMapper(); }}' for i in range(250))+'\n}')
            plans={RID:{'match_any':[{'type':'java.constructor','pattern':'ObjectMapper'}]}}
            old,meta,_=collect(p,plans);full,fullmeta,_=collect(p,plans,max_hits_per_rule=None);self.assertEqual(len(old[RID]),200);self.assertIn(RID,meta['truncated_rules']);self.assertEqual(len(full[RID]),250);self.assertEqual(fullmeta['truncated_rules'],[])
