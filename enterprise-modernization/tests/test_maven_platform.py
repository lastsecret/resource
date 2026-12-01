"""Mode propagation and Windows command construction (native Windows smoke conditional)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import maven_exec as me
import maven_inventory as mi
import workflow14 as w
import resolve_evidence as re

class MavenPlatform(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='maven platform ')
        self.root = Path(self.tmp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        (self.project / 'pom.xml').write_text('<project><groupId>demo</groupId><artifactId>app</artifactId><version>1.0.0</version></project>', encoding='utf8')
    def tearDown(self):
        self.tmp.cleanup()
    def test_default_online_and_explicit_offline(self):
        for mode in ('online','offline'):
            p = mi.plan(self.project,self.root/'exports','prod',mode)
            self.assertEqual(p['maven_mode'],mode)
            for key in ('tree_command','classpath_command'):
                a = p['modules'][0][key]
                self.assertEqual('-o' in a, mode=='offline')
                self.assertIn('-Pprod', a)
        self.assertNotIn('-o',mi.plan(self.project,self.root/'default')['modules'][0]['tree_command'])
    def test_invalid_mode(self):
        with self.assertRaises(ValueError):mi.plan(self.project,self.root/'exports',maven_mode='auto')
    def test_windows_quoted_batch(self):
        args=[r'C:\Program Files (x86)\apache-maven\bin\mvn.cmd','-B','-f',r'D:\Work Space\pom.xml','-DoutputFile='+r'D:\Out Space\tree.json','-Pprod,-dev']
        actual=me.launch(args,True,r'C:\Windows')
        self.assertEqual(actual, r'"C:\Windows\System32\cmd.exe" /d /v:off /s /c ""C:\Program Files (x86)\apache-maven\bin\mvn.cmd" "-B" "-f" "D:\Work Space\pom.xml" "-DoutputFile=D:\Out Space\tree.json" "-Pprod,-dev""')
    def test_windows_reject_shell_tokens(self):
        for a in ['bad&whoami','%PATH%','bad"quote','bad\nnewline','!prod','a|b','a^b','a>b']:
            with self.subTest(a=a),self.assertRaises(ValueError):me.launch(['C:/Maven/mvn.cmd',a],True,'C:/Windows')
    def test_windows_exe_and_posix_direct(self):
        self.assertEqual(me.launch(['C:/Maven/mvn.exe','-B'],True),['C:/Maven/mvn.exe','-B'])
        self.assertEqual(me.launch(['/opt/maven/bin/mvn','-B'],False),['/opt/maven/bin/mvn','-B'])
    def test_find_windows_launcher(self):
        with patch.object(me.os,'name','nt'),patch.object(me.shutil,'which',side_effect=lambda n: 'C:/Maven/mvn.cmd' if n=='mvn.cmd' else None):
            self.assertEqual(me.find_maven(),'C:/Maven/mvn.cmd')
    def test_capture_both_modes_and_logs(self):
        for mode in ('online','offline'):
            out=self.root/mode
            with patch.object(mi,'find_maven',return_value='/approved/mvn'),patch.object(mi.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as call:
                r=mi.capture(self.project,out,'prod',True,mode)
            self.assertEqual(r['maven_mode'],mode);self.assertEqual(call.call_count,2)
            self.assertTrue(all(('-o' in c.args[0])==(mode=='offline') for c in call.call_args_list))
            self.assertEqual(len(list(out.glob('*.log'))),2)
    def test_capture_windows_batch_path(self):
        with patch.object(mi,'find_maven',return_value='C:/Maven/mvn.cmd'),patch.object(mi,'launch',side_effect=lambda a:me.launch(a,True,'C:/Windows')),patch.object(mi.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as call:
            r=mi.capture(self.project,self.root/'capture',approved=True)
        self.assertEqual(call.call_count,2);self.assertIn('/d /v:off /s /c',call.call_args.args[0]);self.assertEqual(r['modules'][0]['tree']['status'],'EXIT_ZERO')
    def test_failed_partial_file_removed(self):
        out=self.root/'capture'
        def fail(args,**kwargs):
            for arg in args:
                if arg.startswith(('-DoutputFile=','-Dmdep.outputFile=')):
                    Path(arg.split('=',1)[1]).write_text('partial')
            return SimpleNamespace(returncode=1)
        with patch.object(mi,'find_maven',return_value='/approved/mvn'),patch.object(mi.subprocess,'run',side_effect=fail):
            r=mi.capture(self.project,out,approved=True)
        self.assertFalse((out/'module-0000.json').exists());self.assertFalse((out/'module-0000.classpath').exists());self.assertEqual(r['modules'][0]['tree']['status'],'FAILED')
    def test_approval_unchanged(self):
        with patch.object(mi,'find_maven') as f:
            with self.assertRaises(ValueError):mi.capture(self.project,self.root/'cap')
            f.assert_not_called()
        with patch.object(w,'find_maven') as f:
            with self.assertRaises(ValueError):w.maven(self.project,['verify'],self.root/'test.log',False)
            f.assert_not_called()
    def test_workflow_all_goals_mode(self):
        for mode in ('online','offline'):
            for i,args in enumerate([['clean','verify'],['org.openrewrite.maven:rewrite-maven-plugin:6.46.1:discover'],['org.openrewrite.maven:rewrite-maven-plugin:6.46.1:dryRun'],['org.apache.maven.plugins:maven-help-plugin:3.5.1:effective-pom']]):
                with patch.object(w,'find_maven',return_value='/approved/mvn'),patch.object(w.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
                    r=w.maven(self.project,args,self.root/f'{mode}-{i}.log',True,profiles='prod',maven_mode=mode)
                self.assertEqual(r['maven_mode'],mode);self.assertEqual('-o' in run.call_args.args[0],mode=='offline');self.assertIn('-Pprod',r['command'])
    def test_acquire_propagates_mode(self):
        with patch.object(re,'find_maven',return_value='/approved/mvn'),patch.object(re,'capture',return_value={'modules':[],'build_fingerprint_changed':False}) as cap:
            self.assertEqual(re.acquire(self.project,self.root/'acq',None,True,'offline')['status'],'CAPTURE_INCOMPLETE');self.assertEqual(cap.call_args.args[-1],'offline')
    @unittest.skipUnless(os.name=='nt','native Windows cmd.exe only')
    def test_native_windows_batch_preserves_space_arguments(self):
        script=self.root/'mock maven.cmd'
        script.write_text('@echo off\r\necho %~1\r\necho %~2\r\n',encoding='ascii',newline='')
        args=[str(script),'-DoutputFile='+str(self.root/'out file.json'),'-Pprod,-dev']
        p=subprocess.run(me.launch(args),capture_output=True,check=True)
        self.assertIn('-DoutputFile='+str(self.root/'out file.json'),p.stdout.decode(errors='replace'));self.assertIn('-Pprod,-dev',p.stdout.decode(errors='replace'))

if __name__=='__main__':unittest.main()
