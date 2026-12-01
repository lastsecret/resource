"""Hybrid route policy: missing trailing 4.1 composite must not discard 4.0."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import workflow14 as w

class HybridRecipeRoute(unittest.TestCase):
    def setUp(self):
        self.plan={'source':'3.5.7','target':'4.1.3','stages':[{'recipe':w.RECIPE_41.replace('4_1','4_0'),'stage':'spring-boot-3.5-to-4.0'},{'recipe':w.RECIPE_41,'stage':'spring-boot-4.0-to-4.1'}]}
    def checks(self,plan,values):return [{'recipe':s['recipe'],'available':v} for s,v in zip(plan['stages'],values)]
    def route(self,values,code=0,plan=None):
        plan=self.plan if plan is None else plan;return w.route_discovery(plan,self.checks(plan,values),code)
    def test_prefix_retained(self):
        r=self.route([True,False]);self.assertEqual([s['method'] for s in r['stages']],['OPENREWRITE','AGENT_RULES']);self.assertEqual(len(w.rewrite_stages(r)),1);self.assertEqual(len(w.agent_stages(r)),1);self.assertNotIn('method',self.plan['stages'][0])
    def test_both_available(self):self.assertEqual(len(w.rewrite_stages(self.route([True,True]))),2)
    def test_missing_first_not_skipped(self):self.assertIsNone(self.route([False,True]));self.assertIsNone(self.route([False,False]))
    def test_discovery_error_not_missing_recipe(self):self.assertIsNone(self.route([True,False],1))
    def test_missing_40_only_is_not_fallback(self):
        p={**self.plan,'target':'4.0.9','stages':self.plan['stages'][:1]};self.assertIsNone(self.route([False],plan=p));self.assertEqual(len(w.rewrite_stages(self.route([True],plan=p))),1)
    def test_direct_40_to_41(self):
        p={**self.plan,'source':'4.0.9','stages':self.plan['stages'][1:]};r=self.route([False],plan=p);self.assertEqual(w.rewrite_stages(r),[]);self.assertEqual(len(w.agent_stages(r)),1)
    def test_cannot_defer_prefix(self):
        r=self.route([True,False]);r['stages'][0].update(method='AGENT_RULES',reason='RECIPE_NOT_DISCOVERED');self.assertRaises(ValueError,w.rewrite_stages,r)
    def test_missing_extra_not_silently_skipped(self):
        p=copy.deepcopy(self.plan);p['stages'].append({'recipe':'x.Extra','stage':'operator-selected'});self.assertIsNone(self.route([True,True,False],plan=p))
    def test_system_task_stable_across_scans(self):
        r=self.route([True,False]);scan={'workflow_findings':w.stage_findings(r)};a=w.tasks_from(scan,'BASELINE');b=w.tasks_from(scan,'POST_REWRITE',a);self.assertEqual(len(b['tasks']),1);self.assertEqual(a['tasks'][0]['task_id'],b['tasks'][0]['task_id']);self.assertEqual(b['tasks'][0]['rule_id'],w.AGENT_STAGE_RULE)
    def test_mismatched_discovery_check_rejected(self):
        checks=self.checks(self.plan,[True,False]);checks[0]['recipe']='other';self.assertIsNone(w.route_discovery(self.plan,checks,0))
    def test_cannot_delete_available_prefix(self):
        r=self.route([True,False]);r['stages'].pop(0);self.assertRaises(ValueError,w.rewrite_stages,r)
