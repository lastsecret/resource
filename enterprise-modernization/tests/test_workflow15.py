"""Managed workflow policy tests. No real Maven or Agent execution."""
import argparse,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
import workflow14 as w
import workflow15 as v
import modernize
class Managed(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve();self.src=self.root/'project';self.src.mkdir();(self.src/'pom.xml').write_text('<project/>');(self.src/'A.java').write_text('class A {}');w.git(self.src,'init','-q');w.git(self.src,'add','.');w.git(self.src,'-c','user.name=T','-c','user.email=t@local.invalid','commit','-qm','init');self.config=ROOT/'examples/java17-to-boot413.json'
    def engine(self,policy='balanced'):
        r=w.init(self.src,None,self.config);s=Path(r['session']);w.write(s/'profiles.json',{'baseline':None,'target':None});w.write(s/'workflow-state.json',{'schema':'0.15','revision':0,'step':'CAPTURE_BASELINE','pending':None,'policy':policy,'history':[],'warnings':[],'in_flight':None,'build_approved':False,'repair_count':0,'max_repairs':2,'rewrite_skipped':False,'defer_readiness':False,'checkpoint':{x:w.digest(w.snapshot(s/x)) for x in ('baseline','target')}});return v.Engine(s)
    def decision(self,e,d,**kw):
        return argparse.Namespace(action=e.s['pending']['id'],decision=d,reason='operator test',jackson_sha256=None,jackson_reason=None,**kw)
    def test_dirty_snapshot_preserves_source(self):
        (self.src/'A.java').write_text('class A {int x;}');(self.src/'New.java').write_text('class New {}');w.git(self.src,'add','A.java');before=w.git(self.src,'status','--porcelain');r=w.init(self.src,None,self.config,allow_dirty=True);s=Path(r['session']);self.assertEqual(w.snapshot(s/'baseline'),w.snapshot(self.src));self.assertEqual(w.snapshot(s/'target'),w.snapshot(self.src));self.assertEqual(before,w.git(self.src,'status','--porcelain'));self.assertEqual(w.read(s/'session.json')['source_snapshot_kind'],'APPROVED_WORKING_TREE')
    def test_dirty_deleted_file(self):
        (self.src/'A.java').unlink();r=w.init(self.src,None,self.config,allow_dirty=True);self.assertFalse((Path(r['target'])/'A.java').exists())
    def test_default_build_requires_approval(self):
        e=self.engine();e.step();self.assertEqual(e.s['pending']['detail']['type'],'BUILD');self.assertFalse(e.s['build_approved']);self.assertEqual(e.s['step'],'CAPTURE_BASELINE')
    def test_resume_waiting_does_not_reissue(self):
        e=self.engine();e.step();q=e.s['pending']['id'];e=v.Engine(e.root);e.step();self.assertEqual(e.s['pending']['id'],q)
    def test_wrong_approval_id(self):
        e=self.engine();e.step();a=self.decision(e,'approve');a.action='wrong';self.assertRaises(ValueError,e.approve,a)
    def test_approval_authorizes_only_build(self):
        e=self.engine();e.step();e.approve(self.decision(e,'approve'));self.assertTrue(e.s['build_approved']);self.assertEqual(e.s['step'],'CAPTURE_BASELINE');self.assertIsNone(e.s['pending'])
    def test_strict_refuses_defer(self):
        e=self.engine('strict');e.s['step']='BASELINE_VERIFY';e.fail({'exit_code':2});self.assertNotIn('defer',e.s['pending']['choices']);self.assertRaises(ValueError,e.approve,self.decision(e,'defer'))
    def test_balanced_records_deferral(self):
        e=self.engine();e.s['step']='BASELINE_VERIFY';e.fail({'exit_code':2});e.approve(self.decision(e,'defer'));self.assertEqual(e.s['step'],'BASELINE_JAVA');self.assertTrue(e.s['defer_readiness']);self.assertEqual(len(e.s['warnings']),1)
    def test_flexible_auto_defer_baseline(self):
        e=self.engine('flexible');e.s['step']='BASELINE_VERIFY';e.fail({'exit_code':2});self.assertEqual(e.s['step'],'BASELINE_JAVA');self.assertIsNone(e.s['pending']);self.assertTrue(e.s['defer_readiness'])
    def test_integrity_failure_not_deferrable(self):
        e=self.engine('flexible');e.s['step']='BASELINE_VERIFY';e.fail({'exit_code':3,'stderr':'Frozen test integrity violation'});self.assertNotIn('defer',e.s['pending']['choices'])
    def test_plan_missing_can_defer(self):
        e=self.engine();e.s['step']='PLAN';e.fail({'exit_code':2});e.approve(self.decision(e,'defer'));self.assertTrue(e.s['rewrite_skipped']);e.step();self.assertEqual(e.s['step'],'BASELINE_SCAN')
    def test_out_of_band_edit_blocked(self):
        e=self.engine();(e.root/'target/A.java').write_text('changed');self.assertRaisesRegex(ValueError,'outside authorized',e.step)
    def test_baseline_production_edit_never_allowed(self):
        e=self.engine();e.s['pending']={'kind':'AGENT'};(e.root/'baseline/A.java').write_text('changed');self.assertRaisesRegex(ValueError,'Baseline production',e.check_integrity)
    def test_repair_bound(self):
        e=self.engine();e.repair('first');e.repair('second');self.assertRaises(ValueError,e.repair,'third')
    def test_interrupted_not_replayed(self):
        e=self.engine();e.s['in_flight']=['apply'];self.assertRaisesRegex(ValueError,'Interrupted',e.step)
    def test_managed_legacy_cli_denied(self):
        e=self.engine();self.assertEqual(modernize.main(['--session',str(e.root),'scan','--phase','BASELINE']),3)
    def test_unverified_report_not_pass(self):
        e=self.engine();e.s['step']='COMPLETE';e.s['gate_exit']=3;self.assertEqual(e.report()['verification_gate'],'BLOCKED')
    def test_lock_exclusive(self):
        e=self.engine();(e.root/'workflow.lock').write_text('owner');self.assertRaises(ValueError,lambda: e.locked().__enter__())
    def test_replace_recipe_before_rewrite(self):
        e=self.engine();e.s['step']='REPOSITORY_PREFLIGHT';w.write(e.root/'recipe-plan.json',{'old':True});e.fail({'exit_code':2,'stderr':'Recipe discovery failed or recipe unavailable'});self.assertIn('replace-recipe',e.s['pending']['choices']);a=self.decision(e,'replace-recipe',plugin_version='6.46.1',recipe_artifact=['org.openrewrite.recipe:rewrite-spring:6.37.1']);e.approve(a);self.assertEqual(e.s['step'],'PLAN');self.assertFalse((e.root/'recipe-plan.json').exists());self.assertEqual(len(list((e.root/'recipe-plan-history').glob('*.json'))),1)
    def test_bad_replacement_rejected(self):
        e=self.engine();e.s['step']='PLAN';e.fail({'exit_code':2});a=self.decision(e,'replace-recipe',plugin_version='LATEST',recipe_artifact=['g:a:1.2']);self.assertRaises(ValueError,e.approve,a);self.assertEqual(e.s['step'],'PLAN')
    def test_stale_approval_inputs_rejected(self):
        e=self.engine();e.step();(e.root/'profiles.json').write_text('{"baseline":"other","target":null}');self.assertRaisesRegex(ValueError,'Approval inputs changed',e.approve,self.decision(e,'approve'))
