#!/usr/bin/env python3
"""TEST DOUBLE ONLY. No Maven/Java/Recipe execution; emits synthetic control-flow artifacts."""
import difflib,json,os,re,sys,xml.etree.ElementTree as ET
from pathlib import Path
args=sys.argv[1:];pom=Path(args[args.index('-f')+1]);root=pom.parent;original=pom.read_text();version=re.search(r'<artifactId>spring-boot-starter-parent</artifactId><version>([^<]+)',original)[1]
def prop(key):return next(x.split('=',1)[1] for x in args if x.startswith('-D'+key+'='))
if any(x.endswith(':tree') for x in args):
    obj={'groupId':'lab','artifactId':'behavior-migration','version':'1.0.0','children':[{'groupId':'org.springframework.boot','artifactId':'spring-boot','version':version,'scope':'compile'},{'groupId':'com.fasterxml.jackson.core' if version.startswith('3.') else 'tools.jackson.core','artifactId':'jackson-databind','version':'2.19.2' if version.startswith('3.') else '3.1.8','scope':'compile'}]}
    if '<artifactId>mariadb-java-client</artifactId>' in original:
        # TEST DOUBLE: represent BOM managed version unless effective property is overridden.
        override=re.search(r'<mariadb.version>([^<]+)</mariadb.version>',original)
        obj['children'].append({'groupId':'org.mariadb.jdbc','artifactId':'mariadb-java-client','version':override[1] if override else '3.5.9','scope':'runtime'})
    Path(prop('outputFile')).write_text(json.dumps(obj))
elif any(x.endswith(':build-classpath') for x in args):Path(prop('mdep.outputFile')).write_text('')
elif any(x.endswith(':discover') for x in args):
    print('org.openrewrite.java.spring.boot4.UpgradeSpringBoot_4_0')
    if os.environ.get('MOCK_MISSING_41')!='1':print('org.openrewrite.java.spring.boot4.UpgradeSpringBoot_4_1')
elif any(x.endswith(':dryRun') for x in args):
    if os.environ.get('MOCK_MISSING_41')=='1' and prop('rewrite.activeRecipes').endswith('4_1'):raise SystemExit('unavailable 4.1 must never be invoked')
    target='4.0.9' if prop('rewrite.activeRecipes').endswith('4_0') else '4.1.3';new=original.replace('<version>'+version+'</version>','<version>'+target+'</version>',1);p=root/'target/rewrite/rewrite.patch';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('diff --git a/pom.xml b/pom.xml\n'+''.join(difflib.unified_diff(original.splitlines(True),new.splitlines(True),fromfile='a/pom.xml',tofile='b/pom.xml')))
elif any(x.endswith(':effective-pom') for x in args):Path(prop('output')).write_text(original)
elif 'verify' in args:
    p=root/'target/surefire-reports/TEST-lab.JsonCodecContractTest.xml';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('<testsuite>'+''.join('<testcase classname="lab.JsonCodecContractTest" name="'+x+'"/>' for x in ['explicitNullPreservesLegacyDefault','missingFieldPreservesLegacyDefault','strictMapperRejectsExplicitNull','serializedBytesPreserveContract'])+'</testsuite>')
else:raise SystemExit('unsupported mock command')
print('SYNTHETIC MOCK MAVEN - NO REAL BUILD')
