"""Executed as a child process in an isolated temporary working directory (not a security sandbox)."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

class RecordingResult(unittest.TextTestResult):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs); self.ids=[]
    def startTest(self,test):
        self.ids.append(test.id()); super().startTest(test)

def main():
    root=Path(sys.argv[1]).resolve(); oracle=Path(sys.argv[2]).resolve()
    sys.path.insert(0,str(root))
    spec=importlib.util.spec_from_file_location("external_oracle",oracle)
    module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    suite=unittest.defaultTestLoader.loadTestsFromModule(module)
    result=unittest.TextTestRunner(verbosity=2,resultclass=RecordingResult).run(suite)
    data={"tests":result.testsRun,"ids":sorted(result.ids),"failures":len(result.failures),
          "errors":len(result.errors),"skipped":len(result.skipped),"expected_failures":len(result.expectedFailures),
          "unexpected_successes":len(result.unexpectedSuccesses)}
    print("PROOFOFFIX_RESULT:"+json.dumps(data),flush=True)
    return 0 if result.wasSuccessful() else 1

if __name__=="__main__": raise SystemExit(main())
