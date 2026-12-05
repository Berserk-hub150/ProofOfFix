# ProofOfFix

**Never trust a fix without before-and-after evidence.**

ProofOfFix runs the same external Python unittest oracle against two committed Git revisions. It requires a real assertion failure before the fix and a passing, non-empty suite afterwards. An optional regression suite must pass on both revisions.

## Quick start

Python 3.12+ and Git. The MVP runs **trusted local code only** in separate temporary directories. It does not install dependencies, provide a security sandbox, or use an AI model.

```bash
python -m pip install .
proofoffix ./my-repo --before HEAD~1 --after HEAD --oracle ./bug_oracle.py --trusted-local --out proof.json
```

An oracle is an external Python file containing unittest.TestCase tests. It must remain outside the examined repository, so the exact same bytes are used for each revision. Example:

```python
import unittest
from calculator import divide

class BugOracle(unittest.TestCase):
    def test_fraction(self):
        self.assertEqual(divide(3, 2), 1.5)
```

Add a separate external suite using `--regression ./regression_oracle.py`. The before/after revisions are resolved to commit SHAs and extracted using Git archives. Only committed tracked files are included, and symlinks and special archive entries are refused. No branches are changed.

## Verdicts

| Verdict | Meaning |
|---|---|
| FIX_VERIFIED | Same bug tests fail by assertion before and pass after; supplied regression tests pass both times |
| FIX_VERIFIED_NO_REGRESSION_SUITE | Bug reproduction verified, regression coverage not supplied |
| NOT_VERIFIED | Expected fail/pass pattern or regression check not satisfied |
| INCONCLUSIVE | Execution error, timeout, empty test set, skipped/expected failures, changed test IDs, or invalid results |

The report contains revision SHAs, oracle hashes, individual test IDs, counts, exit codes, durations and bounded output tails. Exit codes: 0 verified, 1 not verified, 2 inconclusive or execution error.

## Trust boundaries

Run only code, repositories, Git configuration and tests you trust. `--trusted-local` explicitly acknowledges that tests execute with your current account privileges, network and environment. Use a disposable VM for untrusted or AI-generated code. A malicious program can falsify test output or modify its environment. This is evidence for ordinary development workflows, not cryptographic proof or a hardened sandbox. No regression suite can prove absence of all regressions. Project dependencies must already be installed in your selected Python environment. Reports may contain sensitive logs; review before sharing.

## Develop

```bash
python -m unittest discover -s tests -v
```

Roadmap: Docker sandbox, hermetic dependency environments, test oracle integrity and repeated trials, multi-language harnesses, Markdown PR evidence and GitHub Action.

MIT license.
