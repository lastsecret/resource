import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import workflow14 as w
from jackson_guard import compare
from recipe_guard import review
import yaml
ROOT=Path(__file__).resolve().parents[1]

class JacksonPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)/'base';self.target=Path(self.tmp.name)/'target';self.base.mkdir();self.target.mkdir()
        for p in (self.base,self.target):w.git(p,'init','-q')
    def file(self,rel,text,side='target'):
        p=(self.target if side=='target' else self.base)/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);return p
    def policy(self):return w.jackson_policy(self.base,self.target)
    def test_direct_rule_solutions(self):
        rule=yaml.safe_load((ROOT/'rules/jackson-2-to-3-effective-config.yaml').read_text())['rules'][0]
        self.assertEqual(rule['remediation']['target_value'],'SOURCE_EFFECTIVE_VALUE')
        self.assertIs(rule['remediation']['solutions'][0]['properties']['spring.jackson.deserialization.fail-on-null-for-primitives'],False)
        self.assertIn('configureForJackson2()',rule['remediation']['prohibited_unless_explicitly_approved'])
        self.assertIn('JSON_RECORD_PRIMITIVE_EXPLICIT_NULL_AND_MISSING_SEPARATE_IF_USED',rule['verification']['required'])
    def test_precise_property_passes(self):
        self.file('application.properties','spring.jackson.deserialization.fail-on-null-for-primitives=false\n');self.assertFalse(self.policy()['requires_separate_approval'])
    def test_direct_property_blocks(self):
        self.file('application.properties','spring.jackson.use-jackson2-defaults=true\n');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_false_and_comments_pass(self):
        self.file('application.properties','# spring.jackson.use-jackson2-defaults=true\nspring.jackson.use-jackson2-defaults=false\n');self.assertFalse(self.policy()['requires_separate_approval'])
    def test_yaml_nested(self):
        self.file('application-prod.yml','spring:\n  jackson:\n    use-jackson2-defaults: true\n');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_deployment_environment_candidate(self):
        self.file('deployment.yml','spec:\n  env:\n  - name: SPRING_JACKSON_USEJACKSON2DEFAULTS\n    value: "true"\n');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_builder_method_reference(self):
        self.file('src/main/java/A.java','class A { Object ref = b::configureForJackson2; }');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_yaml_false(self):
        self.file('application.yml','spring:\n  jackson:\n    use-jackson2-defaults: false\n');self.assertFalse(self.policy()['requires_separate_approval'])
    def test_placeholder_requires_review(self):
        self.file('application.properties','spring.jackson.use-jackson2-defaults=${LEGACY:false}\n');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_unchanged_legacy_not_new(self):
        for side in ('base','target'):self.file('application.properties','spring.jackson.use-jackson2-defaults=true\n',side)
        p=self.policy();self.assertFalse(p['requires_separate_approval']);self.assertEqual(len(p['unchanged_candidates']),1)
    def test_changed_legacy_file_requires_review(self):
        self.file('application.properties','spring.jackson.use-jackson2-defaults=true\n','base');self.file('application.properties','spring.jackson.use-jackson2-defaults=true\nother=1\n');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_builder_call_and_comment(self):
        p=self.file('src/main/java/A.java','// builder.configureForJackson2()\nclass A {}');self.assertFalse(self.policy()['requires_separate_approval']);p.write_text('class A { void m(){ b.configureForJackson2(); } }');self.assertTrue(self.policy()['requires_separate_approval'])
    def test_test_fixture_not_production(self):
        self.file('src/test/java/T.java','class T { void m(){ b.configureForJackson2(); } }');self.assertFalse(self.policy()['requires_separate_approval'])
    def test_patch_nested_context(self):
        self.file('application.yml','spring:\n  jackson:\n    use-jackson2-defaults: false\n');p=Path(self.tmp.name)/'rewrite.patch';p.write_text('diff --git a/application.yml b/application.yml\n--- a/application.yml\n+++ b/application.yml\n@@ -1,3 +1,3 @@\n spring:\n   jackson:\n-    use-jackson2-defaults: false\n+    use-jackson2-defaults: true\n')
        self.assertTrue(w.patch_jackson_policy(self.target,p,review(p.read_text()))['requires_separate_approval']);self.assertIn('false',(self.target/'application.yml').read_text())
    def test_exception_requires_hash_and_reason(self):
        self.file('application.properties','spring.jackson.use-jackson2-defaults=true\n');p=self.policy();h=p['target_snapshot'];self.assertIsNone(w.jackson_exception(p,'bad','reason',h));self.assertIsNone(w.jackson_exception(p,h,' ',h));self.assertEqual(w.jackson_exception(p,h,'reviewed',h)['approved_sha256'],h)
    def test_apply_guard_and_explicit_approval(self):
        self.file('application.properties','x=1\n');out=Path(self.tmp.name)/'preview';out.mkdir();p=out/'rewrite.patch';p.write_text('diff --git a/application.properties b/application.properties\n--- a/application.properties\n+++ b/application.properties\n@@ -1 +1,2 @@\n x=1\n+spring.jackson.use-jackson2-defaults=true\n');plan={'stages':[{'recipe':'test'}]};h=w.sha(p);w.write(out/'preview.json',{'plan_sha256':w.digest(plan),'before':w.digest(w.snapshot(self.target)),'patch_sha256':h,'recipe':'test'})
        with self.assertRaisesRegex(ValueError,'separate exact patch approval'):w.apply_preview(self.target,plan,out,h,{})
        self.assertEqual((self.target/'application.properties').read_text(),'x=1\n')
        r=w.apply_preview(self.target,plan,out,h,{},jackson_approval=h,jackson_reason='Reviewed all affected features');self.assertEqual(r['jackson_compatibility_exception']['approved_sha256'],h)
    def test_quality_blocks_broad_even_with_normal_approval(self):
        self.file('application.properties','spring.jackson.use-jackson2-defaults=true\n');p=self.policy();h=p['target_snapshot'];b=p['baseline_snapshot'];m={'tasks':[],'manifest_sha256':w.digest([])};c={};l={'manifest_sha256':m['manifest_sha256'],'target_snapshot':h,'baseline_snapshot':b,'contract_sha256':w.digest(c)};g={'dependencies':[]};plan={'stages':[],'source':'x','target':'y','baseline_graph_sha256':w.graph_identity(g)}
        args=(m,l,True,c,{}, {},g,g,plan,[],h,b,True)
        self.assertIn('BROAD_JACKSON_COMPATIBILITY_UNAPPROVED',w.quality(*args,jackson_policy=p)['issues'])
        self.assertNotIn('BROAD_JACKSON_COMPATIBILITY_UNAPPROVED',w.quality(*args,jackson_policy=p,jackson_approval=h,jackson_reason='reviewed')['issues'])
if __name__=='__main__':unittest.main()
