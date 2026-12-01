"""Real Git tests for managed project-local sessions (no Maven or Agent invocation)."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

PACK=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PACK/'tools'))
import workflow14 as w
from safety import files
from inventory import build_fingerprint
from module_index import Modules
from maven_inventory import plan

class SessionLayout(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.src=self.root/'source with spaces';self.src.mkdir()
        (self.src/'pom.xml').write_text('<project><groupId>demo</groupId><artifactId>source</artifactId><version>1</version></project>')
        (self.src/'A.java').write_text('class A {}\n')
        w.git(self.src,'init','-q');self.commit()
        self.config=PACK/'examples/java17-to-boot413.json'
        self.namespace=self.src/'.modernization';self.sessions=self.namespace/'sessions'
        self.original=w.snapshot(self.src)
    def commit(self):
        w.git(self.src,'add','.');w.git(self.src,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture')
    def init(self,out=None):return w.init(self.src,out,self.config)
    def cli(self,*args):
        return subprocess.run([sys.executable,str(PACK/'tools/modernize.py'),*map(str,args)],capture_output=True,text=True)
    def assert_clean(self):self.assertEqual(w.git(self.src,'status','--porcelain','--untracked-files=all'),b'')
    def test_default_session_real_clone_and_isolation(self):
        result=self.init();session=Path(result['session']);b=Path(result['baseline']);t=Path(result['target'])
        self.assertEqual(session.parent,self.sessions);self.assertRegex(session.name,r'^\d{8}-\d{6}(?:-\d+)?$')
        self.assertEqual(result['session_location'],'PROJECT_INTERNAL');self.assertEqual(w.read(session/'session.json')['original'],self.original)
        self.assertEqual(w.snapshot(b),self.original);self.assertEqual(w.snapshot(t),self.original)
        (t/'A.java').write_text('class A { int x; }');self.assertEqual(w.snapshot(b),self.original);self.assertEqual(w.snapshot(self.src),self.original)
        self.assertFalse((b/'.modernization').exists());self.assertFalse((t/'.modernization').exists());self.assert_clean()
    def test_same_second_unique_and_old_session_preserved(self):
        with patch.object(w,'datetime') as clock:
            clock.now.return_value=datetime(2026,12,1,10,30,0)
            a=Path(self.init()['session']);sentinel=a/'sentinel';sentinel.write_text('keep')
            b=Path(self.init()['session'])
        self.assertEqual(a.name,'20261201-103000');self.assertEqual(b.name,'20261201-103000-001');self.assertEqual(sentinel.read_text(),'keep');self.assert_clean()
    def test_explicit_external_session_unchanged(self):
        r=self.init(self.root/'external');self.assertEqual(r['session_location'],'EXTERNAL');self.assertFalse(self.namespace.exists());self.assert_clean()
    def test_explicit_managed_session(self):
        r=self.init(self.sessions/'custom');self.assertEqual(Path(r['session']),self.sessions/'custom');self.assert_clean()
    def test_no_overwrite_even_empty(self):
        (self.sessions/'empty').mkdir(parents=True)
        with self.assertRaises(ValueError):self.init(self.sessions/'empty')
        self.assertEqual(list((self.sessions/'empty').iterdir()),[])
    def test_reject_unmanaged_internal_ancestor_or_nested(self):
        for path in (self.src/'migration',self.src,self.root,self.sessions,self.sessions/'a'/'b'):
            with self.subTest(path=path),self.assertRaises(ValueError):self.init(path)
        self.assertFalse(self.namespace.exists())
    def test_existing_exclude_preserved_and_idempotent(self):
        p=self.src/'.git/info/exclude';p.write_bytes(b'# custom\nprivate.txt')
        self.init(self.sessions/'a');self.init(self.sessions/'b')
        self.assertEqual(p.read_bytes(),b'# custom\nprivate.txt\n/.modernization/\n');self.assertFalse((self.src/'.gitignore').exists());self.assert_clean()
    def test_dirty_project_blocked_before_exclude_change(self):
        p=self.src/'.git/info/exclude';before=p.read_bytes();(self.src/'A.java').write_text('dirty')
        with self.assertRaisesRegex(ValueError,'Commit or stash'):self.init()
        self.assertEqual(p.read_bytes(),before);self.assertFalse(self.namespace.exists())
    def test_tracked_reserved_path_rejected(self):
        self.namespace.mkdir();(self.namespace/'keep.txt').write_text('project content');self.commit()
        with self.assertRaisesRegex(ValueError,'Tracked .modernization'):self.init()
        self.assertEqual((self.namespace/'keep.txt').read_text(),'project content')
    def test_untracked_non_session_content_rejected(self):
        self.namespace.mkdir();(self.namespace/'keep.txt').write_text('user content')
        with self.assertRaisesRegex(ValueError,'only the sessions'):self.init()
    def test_gitignore_override_blocks(self):
        (self.src/'.gitignore').write_text('!/.modernization/\n');self.commit()
        with self.assertRaisesRegex(ValueError,'ignore policy'):self.init()
        self.assertFalse(self.namespace.exists())
    def test_namespace_symlink_blocked(self):
        outside=self.root/'outside';outside.mkdir()
        try:self.namespace.symlink_to(outside,target_is_directory=True)
        except OSError:self.skipTest('Symlinks unavailable')
        with self.assertRaises(ValueError):self.init()
        self.assertEqual(list(outside.iterdir()),[])
    def test_session_child_symlink_blocked(self):
        outside=self.root/'outside';outside.mkdir();self.sessions.mkdir(parents=True)
        try:(self.sessions/'alias').symlink_to(outside,target_is_directory=True)
        except OSError:self.skipTest('Symlinks unavailable')
        with self.assertRaises(ValueError):self.init(self.sessions/'alias')
        self.assertEqual(list(outside.iterdir()),[])
    def test_historical_session_not_scanned_or_in_inventory(self):
        fingerprint=build_fingerprint(self.src);r=self.init();p=Path(r['session'])/'target'/'new-module';p.mkdir()
        (p/'pom.xml').write_text('<project><groupId>demo</groupId><artifactId>history</artifactId></project>');(p/'Hidden.java').write_text('class Hidden {}')
        counts={};seen={x.relative_to(self.src).as_posix() for x in files(self.src,counts)}
        self.assertEqual(seen,{'pom.xml','A.java'});self.assertEqual(counts['session_dirs_excluded'],1)
        self.assertEqual(build_fingerprint(self.src),fingerprint);self.assertEqual([x['module'] for x in Modules(self.src).report()],['demo:source'])
        self.assertEqual([x['module'] for x in plan(self.src,self.root/'inventory')['modules']],['demo:source'])
        self.assertEqual(w.snapshot(self.src),self.original);self.assert_clean()
    def test_historical_build_reports_and_patches_not_discovered(self):
        r=self.init();h=Path(r['session'])/'target'/'target';(h/'rewrite').mkdir(parents=True);(h/'rewrite/rewrite.patch').write_text('history')
        (h/'surefire-reports').mkdir();(h/'surefire-reports/TEST-History.xml').write_text('<testsuite><testcase classname="History" name="x"/></testsuite>')
        active=self.src/'target/surefire-reports';active.mkdir(parents=True);(active/'TEST-Active.xml').write_text('<testsuite><testcase classname="Active" name="x"/></testsuite>')
        self.assertEqual(w.junit_cases(self.src),{'.|Active|x':'PASS'});self.assertEqual(list(w.project_artifacts(self.src,'target/rewrite/rewrite.patch')),[])
    def test_reserved_paths_cannot_be_snapshotted_or_modified_via_guard(self):
        t=Path(self.init()['target']);(t/'.modernization').mkdir();(t/'.modernization/hidden').write_text('not a session')
        with self.assertRaisesRegex(ValueError,'Reserved session namespace'):w.snapshot(t)
        with self.assertRaises(ValueError):w.safe_path(t,'.modernization/hidden')
    def test_cli_default_returns_exact_path_and_profiles(self):
        r=self.cli('init','--project',self.src,'--config',self.config,'--source-profiles','prod')
        self.assertEqual(r.returncode,0,r.stderr);data=json.loads(r.stdout);s=Path(data['session']);self.assertEqual(s.parent,self.sessions)
        self.assertEqual(w.read(s/'profiles.json')['baseline'],'prod');self.assert_clean()
    def test_cli_requires_explicit_session_for_non_init(self):
        r=self.cli('jackson-policy');self.assertEqual(r.returncode,2);self.assertIn('--session is required',r.stderr)
    def test_source_linked_git_worktree_uses_common_exclude(self):
        linked=self.root/'linked source';w.git(self.src,'worktree','add','--detach',str(linked),'HEAD')
        r=w.init(linked,None,self.config);self.assertEqual(Path(r['session']).parent,linked/'.modernization/sessions')
        self.assertEqual(w.git(linked,'status','--porcelain','--untracked-files=all'),b'');self.assertIn(b'/.modernization/',(self.src/'.git/info/exclude').read_bytes())

if __name__=='__main__':unittest.main()
