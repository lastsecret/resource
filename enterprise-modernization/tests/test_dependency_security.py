import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import dependency_security as ds
import workflow14 as w


def graph(*versions):
    return {'provenance':'SCANNER_CAPTURED_LOCAL','completeness':'CAPTURED_DISCOVERED_MODULE_SCOPE',
            'dependencies':[{'ga': ds.GA, 'version': v, 'module': m, 'scope': s} for m,v,s in versions]}


class MariaDBSecurity(unittest.TestCase):
    def test_floor(self):
        for v in ('2.7.14','3.4.4','3.5.9','3.5.2'):
            with self.subTest(v=v): self.assertEqual(ds.assess_version(v), 'BELOW_MINIMUM')
    def test_known_unsafe(self): self.assertEqual(ds.assess_version('3.5.10'), 'KNOWN_UNSAFE_VERSION')
    def test_numeric_order(self):
        for v in ('3.5.11','3.5.100','3.6.0','4.0.0'):
            with self.subTest(v=v): self.assertEqual(ds.assess_version(v), 'MEETS_POLICY')
    def test_unverified(self):
        for v in ('3.5.11-SNAPSHOT','3.5.11-RC1','3.5.10.Final','${mariadb.version}',None):
            with self.subTest(v=v): self.assertEqual(ds.assess_version(v), 'VERSION_UNVERIFIED')
    def test_no_driver(self):
        r=ds.report(graph(), graph()); self.assertEqual(r['target']['status'],'NOT_OBSERVED_IN_SCOPE'); self.assertFalse(ds.gate_issues(r))
    def test_missing_graph(self): self.assertEqual(ds.gate_issues(ds.report(graph(),None)),['MARIADB_JDBC_POLICY_NOT_EVALUATED'])
    def test_source_old_target_fixed(self):
        r=ds.report(graph(('a','3.5.9','runtime')),graph(('a','3.5.11','runtime')))
        self.assertEqual(r['source']['status'],'REMEDIATION_REQUIRED');self.assertFalse(ds.gate_issues(r))
    def test_target_downgrade(self):
        r=ds.report(graph(('a','3.5.11','runtime')),graph(('a','3.5.9','runtime')))
        self.assertIn('MARIADB_JDBC_SECURITY_POLICY_VIOLATION',ds.gate_issues(r))
    def test_every_module_and_scope(self):
        r=ds.report(None,graph(('a','3.5.11','runtime'),('b','3.5.10','test'),('b','3.5.9','compile')))
        self.assertEqual(len(r['target']['rows']),3);self.assertTrue(ds.gate_issues(r))
    def test_unknown_target_blocks(self): self.assertTrue(ds.gate_issues(ds.report(None,graph(('a','3.5.11-SNAPSHOT','runtime')))))
    def test_imported_not_attested(self):
        g=graph(('a','3.5.11','compile'));g['provenance']='USER_IMPORTED_UNATTESTED';self.assertFalse(ds.assess_side(g)['scope_attested'])
    def test_baseline_task_and_reconciliation(self):
        scan={};ds.attach(scan,graph(('a','3.5.9','runtime')),None)
        m=w.tasks_from(scan,'BASELINE');self.assertEqual(len(m['tasks']),1);self.assertEqual(m['tasks'][0]['rule_id'],ds.RULE);self.assertEqual(m['tasks'][0]['knowledge_file'],'MARIADB-JDBC-SECURITY.md')
        scan2={};ds.attach(scan2,graph(('a','3.5.9','runtime')),graph(('a','3.5.10','runtime')))
        m2=w.tasks_from(scan2,'POST_REWRITE',m);self.assertEqual(len(m2['tasks']),1);self.assertEqual(m2['tasks'][0]['task_id'],m['tasks'][0]['task_id']);self.assertGreaterEqual(len(m2['tasks'][0]['observations']),3)
    def test_no_tasks_for_compliant_or_absent(self):
        scan={};ds.attach(scan,graph(('a','3.5.11','runtime')),graph());self.assertEqual(scan['workflow_findings'],[])
    def test_preserve_other_workflow_findings(self):
        scan={'workflow_findings':[{'rule_id':'SYSTEM-TARGET-VERSION'}]};ds.attach(scan,None,graph(('a','3.5.9','runtime')));self.assertEqual(len(scan['workflow_findings']),2)
    def test_final_gate_independent_of_agent(self):
        # All other gates are intentionally irrelevant; test mandatory issue independently.
        m=w.tasks_from({},'BASELINE');c={'tests':{},'protected':{}}
        g=graph(('a','3.5.10','runtime'));g.update(module_coordinates=['a'])
        r=w.quality(m,{},False,c,{}, {},g,g,{'stages':[],'target':'4.0.0','source':'3.5.0','baseline_graph_sha256':w.graph_identity(g)},[],None,None,True)
        self.assertEqual(r['gate'],'BLOCKED');self.assertIn('MARIADB_JDBC_SECURITY_POLICY_VIOLATION',r['issues'])
