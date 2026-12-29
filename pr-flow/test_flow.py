import json, tempfile, os, subprocess, unittest
from pathlib import Path
from unittest.mock import patch
import pr_flow as f

class Fake:
    url = 'https://example.test/org/project/_git/repo'
    def __init__(self):
        self.pr = None
        self.threads = []
    def call(self,path="",data=None,**kw):
        if data and not path:
            assert not self.pr
            self.pr = dict(data,pullRequestId=12,status="active")
            return self.pr
        if path.endswith("/threads"):
            if data:
                self.threads.append(data)
            return {"value":self.threads}
        if path:
            return self.pr
        return {"value":[self.pr] if self.pr else []}

class Test(unittest.TestCase):
    def test_arguments(self):
        for e,flag in (("opencode","run"),("claude","-p")):
            self.assertEqual(f.command(e,"gateway/xxxx","pr-review","x"),
                             [e,flag,"--agent","pr-review","--model","gateway/xxxx","x"])
    def test_invalid(self):
        with self.assertRaises(ValueError):
            f.validate({"summary":"ok","complete":"false"})
    def test_flow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            old = Path.cwd()
            try:
                os.chdir(root)
                f.git("init","-b","release/test")
                f.git("config","user.email","test@example.test")
                f.git("config","user.name","Example")
                f.git("init","--bare","remote.git")
                f.git("remote","add","origin",str(root/"remote.git"))
                file = root/"example.txt"
                file.write_text("base")
                f.git("add","example.txt")
                f.git("commit","-m","base")
                f.git("push","origin","HEAD")
                f.git("switch","-c","feature/test")
                file.write_text("new")
                f.git("commit","-am","new")
                f.git("push","origin","HEAD")
                file.write_text("dirty")
                tool = root/"tool"
                tool.mkdir()
                real = f.run
                def runner(args,*a,**kw):
                    if args[0]=="git":
                        return real(args,*a,**kw)
                    c = json.loads(next(tool.glob("output/*/review-context.json")).read_text(encoding="utf-8"))
                    self.assertEqual((Path(c["workspace"])/file.name).read_text(),"new")
                    self.assertIn("+new",Path(c["diff"]).read_text())
                    return b'{"summary":"test","findings":[],"complete":true,"limitations":[]}'
                az = Fake()
                with patch.object(f,"ROOT",tool),patch.object(f,"OUTPUT",tool/"output"),patch.object(f,"run",runner),patch.object(f,"Azure",return_value=az):
                    a = f.argparse.Namespace(target="release/test",offline=False,engine="claude",model="demo",agent="pr-review")
                    d = f.snapshot(a)
                    c = json.loads((d/"review-context.json").read_text(encoding="utf-8"))
                    md = (d/"review.md").read_text(encoding="utf-8")
                    self.assertFalse(Path(c["workspace"]).exists())
                    self.assertEqual(file.read_text(),"dirty")
                    with patch("builtins.input",side_effect=["Title","","n","Title","","y","y"]):
                        f.publish(d,c,md)
                        self.assertIsNone(az.pr)
                        f.publish(d,c,md)
                        f.publish(d,c,md)
                    self.assertEqual(len(az.threads),1)
                    f.git("commit","-am","later")
                    with self.assertRaises(ValueError):
                        f.verify(c)
            finally:
                os.chdir(old)
