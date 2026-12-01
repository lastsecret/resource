import json,sys,tempfile,unittest,subprocess,shutil,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import workflow14 as w
import acceptance_gate as ac

class Workflow14(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.src=self.root/'source';self.src.mkdir()
        (self.src/'pom.xml').write_text('<project>3.5.7</project>\n');(self.src/'src/test/java').mkdir(parents=True);(self.src/'src/test/java/T.java').write_text('class T {}\n');(self.src/'A.java').write_text('class A {}\n')
        w.git(self.src,'init','-q');w.git(self.src,'add','.');w.git(self.src,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','baseline')
        self.cfg={'schema_version':'0.4','source':{'spring_boot_version':'3.5.7','java':{'feature_version':17}},'target':{'spring_boot_version':'4.1.3','java':{'mode':'preserve','feature_version':None,'change_approved':False}},'toolchain':{'compiler_release':17,'runtime_jdk':17,'migration_tool_jdk':21,'ci_jdk':17,'docker_jdk':17},'components':[{'id':'spring-boot','version':'4.1.3'}]};self.config=self.root/'cfg.json';w.write(self.config,self.cfg)
        self.session=self.root/'session';w.init(self.src,self.session,self.config);self.b=self.session/'baseline';self.t=self.session/'target';self.original=w.snapshot(self.src)
        self.graph=self.side('3.5.7');self.plan=w.recipe_plan(self.cfg,self.graph,'6.46.1',['org.openrewrite.recipe:rewrite-spring:6.37.1']);self.m=self.manifest();self.case='.|sample.T|test';self.test='src/test/java/T.java';self.c=w.freeze_contract(self.b,self.t,self.original,self.m,{'tests':[{'task_id':self.m['tasks'][0]['task_id'],'files':[self.test],'cases':[self.case]}], 'acceptance':[{'task_id':self.m['tasks'][0]['task_id'],'case_id':x['id'],'disposition':'TEST','reason':'Synthetic mapping only','tests':[self.case]} for x in self.m['tasks'][0]['acceptance_cases']]})
    def tearDown(self):self.temp.cleanup()
    def side(self,v):return {'provenance':'SCANNER_CAPTURED_LOCAL','completeness':'CAPTURED_DISCOVERED_MODULE_SCOPE','module_coordinates':['x:a'],'capture_scope':{'requested_profiles':'DEFAULT_REQUEST','build_fingerprint':'x'},'dependencies':[{'ga':'org.springframework.boot:spring-boot','version':v,'module':'x:a','scope':'compile','classifier':''}]}
    def manifest(self):return w.tasks_from({'evaluations':[{'rule_id':'JCK3-NULL-PRIMITIVES-001','status':'DETECTED','applicability':'IMPORTED_PAIR_MATCH','location_evidence':[{'module':'x:a','location':'A.java:1'}]}]},'BASELINE')
    def response(self,decision='NO_CHANGE'):
        return {'manifest_sha256':self.m['manifest_sha256'],'target_snapshot':w.digest(w.snapshot(self.t)),'results':[{'task_id':self.m['tasks'][0]['task_id'],'rule_id':'JCK3-NULL-PRIMITIVES-001','decision':decision,'reason':'fixture review','changes':[],'evidence':[{'side':'baseline','path':'A.java','line':1}],'tests':[self.case],'acceptance':[{'case_id':x['id'],'disposition':'TEST','reason':'Synthetic mapping only','evidence':[{'side':'baseline','path':'A.java','line':1}]} for x in self.m['tasks'][0]['acceptance_cases']]}]}
    def submit(self,resp=None):return w.review_responses(self.m,resp or self.response(),self.b,self.t,w.digest(w.snapshot(self.t)),self.c)
    def mock_maven(self,project,args,log,approved,java_home=None,profiles=None,maven_mode="online"):
        recipe=self.plan['stages'][0]['recipe'];Path(log).write_text(recipe+'\n')
        if any(x.endswith(':dryRun') for x in args):
            f=Path(project)/'target/rewrite/rewrite.patch';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('diff --git a/A.java b/A.java\n--- a/A.java\n+++ b/A.java\n@@ -1 +1 @@\n-class A {}\n+class A { int n; }\n')
        return {'exit_code':0,'log_sha256':w.sha(log)}
    def preview(self):
        with patch.object(w,'maven',side_effect=self.mock_maven):return w.dry_run(self.t,self.plan,0,self.session/'rewrite',True)
    def gate(self,ledger=None,approved=True,case=True,target='4.1.3',java=True):
        current=w.digest(w.snapshot(self.t));base=w.digest(w.snapshot(self.b));stages=[{'status':'APPROVED_PATCH_APPLIED','recipe':s['recipe']} for s in self.plan['stages']]
        return w.quality(self.m,ledger if ledger is not None else self.submit(),approved,self.c,{'snapshot':base,'status':'PASS','cases':{self.case:'PASS'}},{'snapshot':current,'status':'PASS','cases':{self.case:'PASS' if case else 'SKIP'}},self.graph,self.side(target),self.plan,stages,current,base,java)
    def test_init_keeps_source_pristine(self):self.assertEqual(w.snapshot(self.src),self.original);self.assertEqual(w.snapshot(self.b),w.snapshot(self.t));self.assertTrue((self.b/'.git').is_file())
    def test_plan_two_ordered_composites(self):self.assertEqual([x['recipe'].rsplit('_',1)[1] for x in self.plan['stages']],['0','1'])
    def test_plan_actual_source_mismatch(self):self.assertRaises(ValueError,w.recipe_plan,self.cfg,self.side('3.5.6'),'6.46.1',['org.openrewrite.recipe:rewrite-spring:6.37.1'])
    def test_plan_dynamic_artifact_rejected(self):self.assertRaises(ValueError,w.recipe_plan,self.cfg,self.graph,'6.46.1',['org.openrewrite.recipe:rewrite-spring:RELEASE'])
    def test_plan_supplement_candidate(self):g=copy.deepcopy(self.graph);g['dependencies'].append({'ga':'com.fasterxml.jackson.core:jackson-databind','version':'2.19.2','module':'x:a'});self.assertTrue(w.recipe_plan(self.cfg,g,'6.46.1',['org.openrewrite.recipe:rewrite-spring:6.37.1'])['supplemental_candidates'])
    def test_patch_dry_run_apply_exact(self):r=self.preview();self.assertEqual(w.snapshot(self.t),self.original);a=w.apply_preview(self.t,self.plan,self.session/'rewrite',r['patch_sha256'],self.c['protected']);self.assertEqual(a['status'],'APPROVED_PATCH_APPLIED');self.assertIn('int n',(self.t/'A.java').read_text());self.assertEqual(w.snapshot(self.b),self.original)
    def test_patch_stale(self):r=self.preview();(self.t/'A.java').write_text('class B {}\n');self.assertRaises(ValueError,w.apply_preview,self.t,self.plan,self.session/'rewrite',r['patch_sha256'],self.c['protected'])
    def test_patch_wrong_digest(self):self.preview();self.assertRaises(ValueError,w.apply_preview,self.t,self.plan,self.session/'rewrite','bad',self.c['protected'])
    def test_patch_reject_protected_file(self):r=self.preview();self.assertRaises(ValueError,w.apply_preview,self.t,self.plan,self.session/'rewrite',r['patch_sha256'],{'A.java':w.sha(self.t/'A.java')})
    def test_missing_discovery(self):
        def missing(project,args,log,*a):Path(log).write_text(self.plan['stages'][0]['recipe']+'Extra');return {'exit_code':0}
        with patch.object(w,'maven',side_effect=missing):self.assertRaises(ValueError,w.dry_run,self.t,self.plan,0,self.session/'rewrite',True)
    def test_baseline_production_change_rejected(self):(self.b/'A.java').write_text('changed');self.assertRaises(ValueError,w.freeze_contract,self.b,self.t,self.original,self.m,{'tests':[]})
    def test_frozen_test_changed_rejected(self):(self.t/self.test).write_text('changed');self.assertRaises(ValueError,w.freeze_contract,self.b,self.t,self.original,self.m,{'tests':[{'task_id':self.m['tasks'][0]['task_id'],'files':[self.test],'cases':[self.case]}]},self.c)
    def test_unmapped_new_baseline_test_rejected(self):(self.b/'src/test/java/New.java').write_text('class New {}');self.assertRaises(ValueError,w.freeze_contract,self.b,self.t,self.original,self.m,{'tests':[]})
    def test_rescan_preserves_old_hit_and_adds_new(self):m=w.tasks_from({'evaluations':[{'rule_id':'JCK3-NULL-PRIMITIVES-001','status':'DETECTED','applicability':'IMPORTED_PAIR_MATCH','locations':['A.java:9']}]},'POST_REWRITE',self.m);self.assertEqual(len(m['tasks']),2);self.assertIn(self.m['tasks'][0]['task_id'],[x['task_id'] for x in m['tasks']])
    def test_every_hit_retained_in_group(self):m=w.tasks_from({'evaluations':[{'rule_id':'JCK3-NULL-PRIMITIVES-001','status':'DETECTED','applicability':'IMPORTED_PAIR_MATCH','locations':['A.java:1','A.java:2']}]},'BASELINE');self.assertEqual(len(m['tasks']),1);self.assertEqual(len(m['tasks'][0]['observations']),2)
    def test_missing_response_blocked(self):r=self.response();r['results']=[];l=self.submit(r);self.assertEqual(len(l['missing']),1);self.assertEqual(self.gate(l)['gate'],'BLOCKED')
    def test_duplicate_response_rejected(self):r=self.response();r['results']*=2;self.assertRaises(ValueError,self.submit,r)
    def test_wrong_rule_rejected(self):r=self.response();r['results'][0]['rule_id']='wrong';self.assertRaises(ValueError,self.submit,r)
    def test_evidence_path_escape_rejected(self):r=self.response();r['results'][0]['evidence'][0]['path']='../source/A.java';self.assertRaises(ValueError,self.submit,r)
    def test_false_change_rejected(self):r=self.response('CHANGE_NEEDED');r['results'][0]['changes']=['A.java'];self.assertRaises(ValueError,self.submit,r)
    def test_gate_requires_review(self):self.assertIn('HUMAN_REVIEW_MISSING',self.gate(approved=False)['issues'])
    def test_gate_target_version(self):self.assertIn('EXACT_TARGET_VERSION_NOT_OBSERVED',self.gate(target='4.1.4')['issues'])
    def test_gate_skip_is_not_pass(self):self.assertIn('TASKS_NOT_CLOSED',self.gate(case=False)['issues'])
    def test_gate_requires_java(self):self.assertIn('EFFECTIVE_JAVA_NOT_VERIFIED',self.gate(java=False)['issues'])
    def test_gate_all_evidence_scoped_pass(self):self.assertEqual(self.gate()['gate'],'PASS_SCOPED')
    def test_gate_unresolved_task(self):self.assertIn('TASKS_NOT_CLOSED',self.gate(self.submit(self.response('BLOCKED')))['issues'])
    def test_test_report_fail_skip_and_freshness(self):
        def mv(project,args,log,*x):
            Path(log).write_text('fixture only');f=Path(project)/'target/surefire-reports/TEST-T.xml';f.parent.mkdir(parents=True,exist_ok=True);f.write_text('<testsuite><testcase classname="sample.T" name="test"/><testcase classname="sample.T" name="skip"><skipped/></testcase></testsuite>');return {'exit_code':0,'log_sha256':w.sha(log)}
        stale=self.t/'target/surefire-reports/TEST-stale.xml';stale.parent.mkdir(parents=True);stale.write_text('<testsuite><testcase classname="fake" name="stale"/></testsuite>')
        with patch.object(w,'maven',side_effect=mv):r=w.test_run(self.t,self.session/'test-target',True,None,None,self.c['protected'])
        self.assertEqual(r['cases'],{self.case:'PASS','.|sample.T|skip':'SKIP'});self.assertFalse(stale.exists());self.assertEqual(r['status'],'PASS')
    def test_no_real_report_not_pass(self):
        def mv(project,args,log,*x):Path(log).write_text('no tests');return {'exit_code':0,'log_sha256':w.sha(log)}
        with patch.object(w,'maven',side_effect=mv):r=w.test_run(self.t,self.session/'test-target',True,None,None,self.c['protected'])
        self.assertEqual(r['status'],'FAIL_OR_NOT_RUN')
    def test_policy_all_rules(self):self.assertEqual(len(w.rule_policy()),100);self.assertEqual(w.rule_policy()['JCK3-NULL-PRIMITIVES-001']['test_policy'],'REQUIRED_IF_APPLICABLE')

    # Synthetic outcomes verify orchestration, not the library behavior.
    def test_acceptance_catalog_preserved_and_global_cases(self):
        rows=ac.catalog();self.assertEqual(len(rows),135)
        self.assertTrue(all(x['actual_result']=='NOT_RUN' for x in rows))
        m=w.tasks_from({'evaluations':[]},'BASELINE',include_global=True)
        self.assertEqual(len(m['tasks']),2);self.assertEqual(len(ac.expected(m)),15)
    def test_acceptance_template_covers_every_pair(self):
        rows=ac.template(self.m,{});self.assertEqual(len(rows),7)
        self.assertTrue(all(x['disposition']=='BLOCKED' for x in rows))
    def test_acceptance_omitted_plan_blocks_before_rewrite(self):
        c=copy.deepcopy(self.c);c['acceptance'].pop()
        with self.assertRaisesRegex(ValueError,'incomplete'):ac.pre_rewrite(self.m,c,{'cases':{self.case:'PASS'}})
    def test_acceptance_baseline_skip_blocks_before_rewrite(self):
        with self.assertRaisesRegex(ValueError,'baseline tests'):ac.pre_rewrite(self.m,self.c,{'cases':{self.case:'SKIP'}})
    def test_acceptance_baseline_complete_allows_rewrite(self):
        ac.pre_rewrite(self.m,self.c,{'cases':{self.case:'PASS'}})
    def test_acceptance_missing_response_blocks_gate(self):
        r=self.response();r['results'][0]['acceptance'].pop();l=self.submit(r)
        self.assertEqual(len(l['missing_acceptance']),1)
        self.assertIn('ACCEPTANCE_CASES_NOT_CLOSED',self.gate(l)['issues'])
    def test_acceptance_duplicate_mapping_rejected(self):
        with self.assertRaisesRegex(ValueError,'Duplicate'):ac.freeze(self.m,self.c['acceptance']*2,self.c['tests'],None)
    def test_acceptance_unknown_case_rejected(self):
        rows=copy.deepcopy(self.c['acceptance']);rows[0]['case_id']='UNKNOWN'
        with self.assertRaisesRegex(ValueError,'Unknown'):ac.freeze(self.m,rows,self.c['tests'],None)
    def test_acceptance_wrong_task_test_rejected(self):
        rows=copy.deepcopy(self.c['acceptance']);rows[0]['tests']=['.|unrelated.Test|pass']
        with self.assertRaisesRegex(ValueError,'same frozen task'):ac.freeze(self.m,rows,self.c['tests'],None)
    def test_acceptance_cannot_replace_behavior_with_assessment(self):
        rows=copy.deepcopy(self.c['acceptance']);rows[0].update(disposition='ASSESSMENT',tests=[])
        with self.assertRaisesRegex(ValueError,'Paired test required'):ac.freeze(self.m,rows,self.c['tests'],None)
    def test_acceptance_previously_frozen_test_cannot_be_waived(self):
        rows=copy.deepcopy(self.c['acceptance']);rows[0].update(disposition='NOT_APPLICABLE',tests=[])
        with self.assertRaisesRegex(ValueError,'Previously mapped'):ac.freeze(self.m,rows,self.c['tests'],self.c)
    def test_acceptance_response_requires_evidence(self):
        r=self.response();r['results'][0]['acceptance'][0]['evidence']=[]
        with self.assertRaisesRegex(ValueError,'Case-specific evidence'):self.submit(r)
    def test_acceptance_response_cannot_waive_frozen_test(self):
        r=self.response();r['results'][0]['acceptance'][0]['disposition']='NOT_APPLICABLE'
        with self.assertRaisesRegex(ValueError,'differs from frozen'):self.submit(r)
    def test_acceptance_gate_target_skip(self):
        report=self.gate(case=False)
        self.assertIn('ACCEPTANCE_CASES_NOT_CLOSED',report['issues']);self.assertEqual(report['acceptance']['counts'],{'TEST_MISSING_OR_FAILED':7})
    def test_acceptance_gate_separates_review_and_test_pass(self):
        report=self.gate();self.assertEqual(report['acceptance']['counts'],{'PASS_PAIRED_TEST':7})
        self.assertEqual(report['acceptance']['closure_rate_percent'],100)
        self.assertEqual(self.gate(approved=False)['acceptance']['counts'],{'PENDING_REVIEW':7})
    def test_acceptance_rescan_creates_new_pairs_and_retains_old(self):
        m=w.tasks_from({'evaluations':[{'rule_id':'JCK3-NULL-PRIMITIVES-001','status':'DETECTED','applicability':'IMPORTED_PAIR_MATCH','locations':['A.java:9']}]},'POST_REWRITE',self.m)
        self.assertEqual(len(ac.expected(m)),14)
        rows=ac.template(m,self.c);self.assertEqual(sum(r['disposition']=='TEST' for r in rows),7)
        with self.assertRaisesRegex(ValueError,'incomplete'):ac.pre_rewrite(m,self.c,{'cases':{self.case:'PASS'}})
    def test_acceptance_stale_manifest_spec_rejected(self):
        m=copy.deepcopy(self.m);m['tasks'][0]['acceptance_cases'].pop()
        with self.assertRaisesRegex(ValueError,'Stale'):ac.expected(m)
    def test_acceptance_reviewed_policy_and_na_not_counted_as_runtime(self):
        m=w.tasks_from({'evaluations':[]},'BASELINE',include_global=True)
        plan=ac.template(m,{})
        responses={}
        for r in plan:
            spec=ac.expected(m)[r['task_id'],r['case_id']];r.update(disposition='ASSESSMENT' if spec['verification_mode']=='ASSESSMENT_ALLOWED' else 'NOT_APPLICABLE',reason='Synthetic policy fixture')
            responses.setdefault(r['task_id'],{'acceptance':[]})['acceptance'].append({'case_id':r['case_id'],'disposition':r['disposition'],'reason':'Synthetic policy fixture','evidence':[{'path':'synthetic'}]})
        report=ac.evaluate(m,{'acceptance':plan,'tests':{}},{'responses':responses},True,{}, {})
        self.assertTrue(report['complete']);self.assertNotIn('PASS_PAIRED_TEST',report['counts'])
        self.assertEqual(report['closed'],15)

if __name__=='__main__':unittest.main()
