import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from proofoffix.cli import verdict,main
class Tests(unittest.TestCase):
    def trial(self,status,ids=("a",)):
        return {"status":status,"counts":{"ids":list(ids)}}
    def test_verified(self):
        fail=self.trial("assertion_failure"); ok=self.trial("pass")
        self.assertEqual(verdict([fail,ok]),"FIX_VERIFIED_NO_REGRESSION_SUITE")
        self.assertEqual(verdict([fail,ok],[ok,ok]),"FIX_VERIFIED")
    def test_regression(self):
        fail=self.trial("assertion_failure"); ok=self.trial("pass")
        self.assertEqual(verdict([fail,ok],[ok,fail]),"NOT_VERIFIED")
    def test_not_a_fix(self):
        ok=self.trial("pass"); self.assertEqual(verdict([ok,ok]),"NOT_VERIFIED")
    def test_changed_tests(self):
        self.assertEqual(verdict([self.trial("assertion_failure"),self.trial("pass",("b",))]),"INCONCLUSIVE")
    def test_inconclusive(self):
        self.assertEqual(verdict([{"status":"inconclusive"},self.trial("pass")]),"INCONCLUSIVE")
    def test_real_git(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); repo=root/"repo"; repo.mkdir()
            def git(*args): subprocess.run(["git","-C",str(repo),*args],check=True,capture_output=True)
            git("init","-q"); git("config","user.name","Test"); git("config","user.email","test@example.invalid")
            (repo/"calc.py").write_text("def divide(a,b): return a//b\n")
            git("add","."); git("commit","-qm","bug")
            (repo/"calc.py").write_text("def divide(a,b): return a/b\n")
            git("add","."); git("commit","-qm","fix")
            (repo/"calc.py").write_text("raise RuntimeError('uncommitted code must not run')\n")
            oracle=root/"oracle.py"; oracle.write_text("import unittest\nfrom calc import divide\nclass T(unittest.TestCase):\n def test_bug(self): self.assertEqual(divide(3,2),1.5)\n")
            reg=root/"regression.py"; reg.write_text("import unittest\nfrom calc import divide\nclass T(unittest.TestCase):\n def test_even(self): self.assertEqual(divide(4,2),2)\n")
            out=root/"proof.json"
            code=main([str(repo),"--before","HEAD~1","--after","HEAD","--oracle",str(oracle),"--regression",str(reg),"--trusted-local","--out",str(out)])
            self.assertEqual(code,0)
            report=json.loads(out.read_text())
            self.assertEqual(report["verdict"],"FIX_VERIFIED")
            self.assertEqual([x["status"] for x in report["bug_trials"]],["assertion_failure","pass"])
            self.assertEqual([x["status"] for x in report["regression_trials"]],["pass","pass"])
