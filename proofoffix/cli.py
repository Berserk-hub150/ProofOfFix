import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

MAX_ARCHIVE_BYTES=256*1024*1024
MAX_ORACLE_BYTES=1024*1024
MARKER="PROOFOFFIX_RESULT:"

def resolve(repo,revision):
    return subprocess.check_output(["git","-C",str(repo),"rev-parse","--verify","--end-of-options",revision+"^{commit}"],text=True,timeout=15,stderr=subprocess.PIPE).strip()

def extract(repo,sha,dest,archive):
    subprocess.run(["git","-C",str(repo),"archive","--format=tar","--output="+str(archive),sha],check=True,timeout=60,capture_output=True)
    if archive.stat().st_size>MAX_ARCHIVE_BYTES: raise ValueError("archive exceeds size limit")
    dest.mkdir()
    with tarfile.open(archive,"r:") as tar:
        total=0
        for i,m in enumerate(tar):
            if i>=50000: raise ValueError("too many archive members")
            name=PurePosixPath(m.name)
            if name.is_absolute() or ".." in name.parts or "\\" in m.name or ":" in m.name:
                raise ValueError("unsafe archive path")
            if not (m.isfile() or m.isdir()): raise ValueError("symlinks and special entries not supported")
            total+=m.size
            if total>MAX_ARCHIVE_BYTES: raise ValueError("expanded archive too large")
            tar.extract(m,dest,filter="data")

def run_oracle(repo,sha,oracle,timeout):
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="proofoffix-") as d:
        temp=Path(d); root=temp/"repo"; archive=temp/"source.tar"
        extract(repo,sha,root,archive)
        test=temp/"oracle.py"; test.write_bytes(oracle)
        # Separate copy for each run, no mutation of original Git worktree.
        args=[sys.executable,"-I",str(Path(__file__).with_name("runner.py").resolve()),str(root),str(test)]
        try:
            proc=subprocess.run(args,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,text=True,errors="replace")
            output=proc.stdout; code=proc.returncode
        except subprocess.TimeoutExpired as e:
            raw=e.stdout or b""; output=raw.decode("utf-8",errors="replace") if isinstance(raw,bytes) else raw
            return {"status":"inconclusive","reason":"timeout","seconds":round(time.monotonic()-started,3),"log_tail":output[-16000:]}
        rows=[line[len(MARKER):] for line in output.splitlines() if line.startswith(MARKER)]
        status="inconclusive"; counts=None
        if len(rows)==1:
            try:
                counts=json.loads(rows[0]); n=counts["tests"]; ids=counts["ids"]
                clean=n>0 and len(ids)==n and len(set(ids))==n and all(counts[k]==0 for k in ("errors","skipped","expected_failures","unexpected_successes"))
                if clean and code==0 and counts["failures"]==0: status="pass"
                if clean and code==1 and 0<counts["failures"]<=n: status="assertion_failure"
            except (ValueError,KeyError,TypeError): pass
        return {"status":status,"counts":counts,"exit_code":code,"seconds":round(time.monotonic()-started,3),"log_tail":output[-16000:]}

def same_tests(a,b):
    return bool(a.get("counts") and b.get("counts") and a["counts"].get("ids")==b["counts"].get("ids"))

def verdict(bug,regression=None):
    pairs=[bug]+([regression] if regression is not None else [])
    if any(not same_tests(*pair) or any(t["status"]=="inconclusive" for t in pair) for pair in pairs): return "INCONCLUSIVE"
    if [t["status"] for t in bug]!=["assertion_failure","pass"]: return "NOT_VERIFIED"
    if regression is None: return "FIX_VERIFIED_NO_REGRESSION_SUITE"
    return "FIX_VERIFIED" if all(t["status"]=="pass" for t in regression) else "NOT_VERIFIED"

def oracle_bytes(path,repo):
    path=path.resolve()
    if path.is_relative_to(repo): raise ValueError("oracle must be outside the examined Git working tree")
    if not path.is_file() or path.stat().st_size>MAX_ORACLE_BYTES: raise ValueError("invalid or oversized oracle")
    return path.read_bytes()

def main(argv=None):
    p=argparse.ArgumentParser(description="Verify a fix with an unchanged external unittest oracle")
    p.add_argument("repo",type=Path); p.add_argument("--before",required=True); p.add_argument("--after",required=True)
    p.add_argument("--oracle",required=True,type=Path); p.add_argument("--regression",type=Path)
    p.add_argument("--trusted-local",action="store_true"); p.add_argument("--timeout",type=float,default=60)
    p.add_argument("--out",type=Path,default=Path("proof.json"))
    a=p.parse_args(argv)
    if not a.trusted_local: p.error("trusted local execution requires explicit --trusted-local; no sandbox is provided")
    if a.timeout<=0: p.error("positive timeout required")
    try:
        repo=Path(subprocess.check_output(["git","-C",str(a.repo.resolve()),"rev-parse","--show-toplevel"],text=True,timeout=15,stderr=subprocess.PIPE).strip()).resolve()
        shas=[resolve(repo,a.before),resolve(repo,a.after)]
        if shas[0]==shas[1]: raise ValueError("before and after must differ")
        bug_bytes=oracle_bytes(a.oracle,repo); reg_bytes=oracle_bytes(a.regression,repo) if a.regression else None
        bug=[run_oracle(repo,sha,bug_bytes,a.timeout) for sha in shas]
        regression=[run_oracle(repo,sha,reg_bytes,a.timeout) for sha in shas] if reg_bytes is not None else None
        result=verdict(bug,regression)
        report={"schema_version":1,"before":shas[0],"after":shas[1],"oracle_sha256":hashlib.sha256(bug_bytes).hexdigest(),
                "regression_sha256":hashlib.sha256(reg_bytes).hexdigest() if reg_bytes is not None else None,
                "bug_trials":bug,"regression_trials":regression,"verdict":result,"execution":"trusted-local"}
        a.out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        print(result,"|",a.out)
        return 0 if result.startswith("FIX_VERIFIED") else 2 if result=="INCONCLUSIVE" else 1
    except (OSError,ValueError,tarfile.TarError,subprocess.SubprocessError) as e:
        print("proofoffix:",e,file=sys.stderr); return 2
