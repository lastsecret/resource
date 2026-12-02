import csv
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('lite', ROOT/'scripts/lite.py')
lite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lite)

class LiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root/'sample'
        self.project.mkdir()
        (self.project/'pom.xml').write_text('<project/>')
    def put(self, name, text='test'):
        p = self.project/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p
    def test_copy_current_without_git(self):
        self.put('src/main/java/X.java', 'current edit')
        self.put('src/test/java/XTest.java')
        self.put('.mvn/wrapper/maven-wrapper.properties')
        self.put('module/pom.xml')
        self.put('module/target/classes/X.class')
        self.put('src/main/java/target/Domain.java')
        self.put('target/generated')
        self.put('.modernization/sessions/old/pom.xml')
        self.put('.git', 'gitdir: somewhere')
        r = lite.snapshot(self.project)
        b = Path(r['baseline'])
        self.assertEqual(r['status'],'COMPLETE')
        self.assertEqual((b/'src/main/java/X.java').read_text(),'current edit')
        self.assertTrue((b/'src/test/java/XTest.java').exists())
        self.assertTrue((b/'src/main/java/target/Domain.java').exists())
        self.assertTrue((b/'.mvn/wrapper/maven-wrapper.properties').exists())
        for p in ['target','module/target','.modernization','.git']:
            self.assertFalse((b/p).exists())
        self.assertEqual(b.parent.parent, self.project/'.modernization/lite')
        (b/'src/main/java/X.java').write_text('snapshot only')
        self.assertEqual((self.project/'src/main/java/X.java').read_text(),'current edit')
    def test_fresh_and_checklist(self):
        a, b = lite.snapshot(self.project), lite.snapshot(self.project)
        self.assertNotEqual(a['run'],b['run'])
        with Path(b['checklist']).open(encoding='utf-8') as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),103)
        self.assertEqual(len({r['rule_id'] for r in rows}),103)
        self.assertTrue(all(r['status']=='PENDING' for r in rows))
        self.assertIn('SYSTEM-MARIADB-JDBC-SECURITY',{r['rule_id'] for r in rows})
    def test_override_exclusions(self):
        self.put('build/Build.java')
        self.put('generated/X')
        r=lite.snapshot(self.project,keep=['build'],extra=['generated'])
        b=Path(r['baseline'])
        self.assertTrue((b/'build/Build.java').exists())
        self.assertFalse((b/'generated').exists())
    def test_internal_output_rejected(self):
        with self.assertRaises(ValueError): lite.snapshot(self.project,self.project/'snapshot')
    def test_links_not_live(self):
        src=self.put('src/X.java')
        outside=self.root/'external'; outside.write_text('private')
        try:
            (self.project/'inside').symlink_to(src)
            (self.project/'outside').symlink_to(outside)
            (self.project/'cycle').symlink_to(self.project,target_is_directory=True)
        except OSError: self.skipTest('symlink unavailable')
        r=lite.snapshot(self.project); b=Path(r['baseline'])
        self.assertEqual(r['status'],'COMPLETE_WITH_OMISSIONS')
        self.assertEqual((b/'inside').resolve(),b/'src/X.java')
        self.assertFalse((b/'outside').exists())
        self.assertFalse((b/'cycle').exists())
        self.assertEqual(len(r['omitted']),2)
    def test_reserved_exclusion_cannot_be_overridden(self):
        self.put('.modernization/sessions/old/pom.xml')
        self.put('module/.modernization/lite/old/baseline/pom.xml')
        self.put('module/.modernization-lite/old/pom.xml')
        self.put('module/.git/config')
        r=lite.snapshot(self.project, keep=['.modernization','.modernization-lite','.git'])
        b=Path(r['baseline'])
        self.assertEqual(r['status'],'COMPLETE')
        for p in ['.modernization','module/.modernization','module/.modernization-lite','module/.git']:
            self.assertFalse((b/p).exists())
        self.assertTrue((self.project/'.modernization/sessions/old/pom.xml').exists())
        second=lite.snapshot(self.project)
        self.assertFalse((Path(second['baseline'])/'.modernization').exists())
        self.assertTrue(b.exists())
    def test_existing_ignore_preserved(self):
        ignore=self.put('.modernization/lite/.gitignore','custom-rule\n')
        root_ignore=self.put('.gitignore','original\n')
        r=lite.snapshot(self.project)
        self.assertEqual(ignore.read_text(),'custom-rule\n')
        self.assertEqual(root_ignore.read_text(),'original\n')
        self.assertTrue(r['warnings'])
    @unittest.skipUnless(shutil.which('git'),'git not installed (optional)')
    def test_git_ignores_new_runs(self):
        subprocess.run(['git','init','-q',str(self.project)],check=True)
        r=lite.snapshot(self.project)
        result=subprocess.run(['git','-C',str(self.project),'check-ignore',str(Path(r['baseline'])/'pom.xml')],capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((self.project/'.gitignore').exists())
    def test_reserved_path_symlink_rejected(self):
        outside=self.root/'outside';outside.mkdir()
        try:
            (self.project/'.modernization').symlink_to(outside,target_is_directory=True)
        except OSError: self.skipTest('symlink unavailable')
        with self.assertRaises(ValueError): lite.snapshot(self.project)
        self.assertEqual(list(outside.iterdir()),[])
    def test_alias_to_old_snapshot_not_copied(self):
        self.put('.modernization/sessions/old/pom.xml')
        try:
            (self.project/'alias').symlink_to(self.project/'.modernization/sessions/old',target_is_directory=True)
        except OSError: self.skipTest('symlink unavailable')
        r=lite.snapshot(self.project)
        self.assertEqual(r['status'],'COMPLETE_WITH_OMISSIONS')
        self.assertFalse((Path(r['baseline'])/'alias').exists())
    def test_explicit_output(self):
        r=lite.snapshot(self.project, self.project/'.modernization/lite/custom')
        self.assertEqual(Path(r['run']).parent,self.project/'.modernization/lite/custom')
        self.assertFalse((Path(r['baseline'])/'.modernization').exists())
        external=lite.snapshot(self.project,self.root/'external')
        self.assertEqual(Path(external['run']).parent,self.root/'external')
    def test_rewrite_argument_and_docs(self):
        arg=subprocess.check_output([sys.executable,str(ROOT/'scripts/lite.py'),'rewrite-exclusions'],text=True).strip()
        self.assertEqual(arg,'-Drewrite.exclusions='+','.join(lite.REWRITE_EXCLUSIONS))
        for filename in ['references/REWRITE.md','references/ISOLATION.md']:
            self.assertIn(arg,(ROOT/filename).read_text())
        skill=(ROOT/'SKILL.md').read_text()
        self.assertIn('including when every OpenRewrite stage succeeds',skill)
        self.assertIn('100 rule IDs and 3 policies',skill)
    def test_reference_files_and_ids(self):
        cat=json.loads((ROOT/'references/catalog.json').read_text())
        for r in cat['rules']:
            p=ROOT/'references'/r['rule_file']
            self.assertTrue(p.exists(),p)
            self.assertIn(r['id'],p.read_text(encoding='utf-8'))

    def test_compact_rule_catalog_complete(self):
        cat=json.loads((ROOT/'references/catalog.json').read_text(encoding='utf-8'))
        ids=[r['id'] for r in cat['rules']]
        self.assertEqual(len(ids),100)
        self.assertEqual(len(set(ids)),100)
        heads=[]
        for f in (ROOT/'references/rules').glob('*.md'):
            text=f.read_text(encoding='utf-8')
            heads.extend(re.findall(r'^## ([A-Z0-9-]+) —',text,re.M))
        self.assertCountEqual(heads,ids)
        self.assertEqual(sum(len(re.findall(r'^- `T-[^`]+`:',f.read_text(encoding='utf-8'),re.M)) for f in [ROOT/'references/TEST-IDEAS.md']),135)

    def test_compact_docs_no_obsolete_engine_refs(self):
        removed=['acceptance-cases.yaml','verification-catalog.yaml','EVIDENCE-POLICY.md','gap-policy-v014.json','tools/project_scanner.py','recipes/recipe-availability.yaml','constraints/java-runtime-policy.yaml','constraints/mariadb-jdbc-security.json']
        for f in ROOT.rglob('*.md'):
            text=f.read_text(encoding='utf-8')
            for name in removed:
                self.assertNotIn(name,text,f)
            for link in re.findall(r'\]\(([^)]+)\)',text):
                if not link.startswith(('http','#','mailto:')):
                    self.assertTrue((f.parent/link.split('#')[0]).exists(),(f,link))

if __name__=='__main__': unittest.main()
