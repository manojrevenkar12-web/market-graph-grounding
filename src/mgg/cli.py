"""
mgg: the one entry point.

  mgg dev        run the study on the dev universe; writes results/dev.json
  mgg claims     check configs/claims.yml against results/dev.json
  mgg heldout    run the held-out universe once, at a committed claims commit; writes a lock and refuses a second run
  mgg readme     regenerate README.md and docs/charts from results/
  mgg export     write the dev graph snapshot (for graphd) and dashboard data
  mgg explain    print the full system's explanation for one dev move:  mgg explain TICKER DAY
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys

import yaml

from mgg.evals.claims import evaluate
from mgg.study.common import ROOT

RESULTS = ROOT / "results"


def _write(name: str, data) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / name).write_text(json.dumps(data, indent=1, sort_keys=True, default=str) + "\n")


def _claims() -> list[dict]:
    return yaml.safe_load((ROOT / "configs" / "claims.yml").read_text())["claims"]


def _print_claims(rs: list[dict]) -> None:
    for r in rs:
        print(f"{'holds' if r['holds'] else 'FAILS'}  {r['id']:<44} {r['lhs']:.4g} vs {r['rhs']:.4g}")
    print(f"{sum(r['holds'] for r in rs)}/{len(rs)} claims hold")


def cmd_dev(_args) -> int:
    from mgg.study.run import run_split
    res = run_split("dev")
    _write("dev.json", res)
    if (ROOT / "configs" / "claims.yml").exists():
        rs = evaluate(res, _claims())
        _write("claims-dev.json", rs)
        _print_claims(rs)
    print(f"dev study done in {res['seconds']} s")
    return 0


def cmd_claims(_args) -> int:
    res = json.loads((RESULTS / "dev.json").read_text())
    rs = evaluate(res, _claims())
    _write("claims-dev.json", rs)
    _print_claims(rs)
    return 0 if all(r["holds"] for r in rs) else 1


def cmd_heldout(_args) -> int:
    from mgg.graph.store import Scorer
    from mgg.study.common import extract_docs, make_world
    from mgg.study.run import fingerprint, fitted, run_split
    if (RESULTS / "heldout.lock").exists():
        print("results/heldout.lock exists: the held-out universe has been run. It runs once.", file=sys.stderr)
        return 1
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "configs"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        print(f"src/ or configs/ has uncommitted changes; commit the claims first:\n{dirty}", file=sys.stderr)
        return 1
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dev = json.loads((RESULTS / "dev.json").read_text())
    w = make_world("dev")
    scorer, sens = fitted(w, extract_docs(w, w.docs)[0])
    if fingerprint(scorer, sens) != dev["fitted"]["fingerprint"]:
        print("refitting on dev does not reproduce the scorer and sensitivities evaluated on dev", file=sys.stderr)
        return 1
    res = run_split("heldout", Scorer(dev["fitted"]["scorer"]), dev["fitted"]["sensitivities"])
    _write("heldout.json", res)
    digest = hashlib.sha256((RESULTS / "heldout.json").read_bytes()).hexdigest()[:16]
    (RESULTS / "heldout.lock").write_text(f"claims_commit: {commit}\nresults_sha256_16: {digest}\n")
    rs = evaluate(res, _claims())
    _write("claims-heldout.json", rs)
    _print_claims(rs)
    return 0


def cmd_readme(_args) -> int:
    from mgg.report.readme import render
    render(ROOT)
    print("README.md and docs/charts regenerated")
    return 0


def cmd_export(_args) -> int:
    from mgg.report.export import export
    export(ROOT)
    print("graphd/testdata and dashboard/public/data written")
    return 0


def cmd_explain(args) -> int:
    from mgg.report.export import explain_one
    for line in explain_one(args.ticker, args.day):
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="mgg", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("dev", cmd_dev), ("claims", cmd_claims), ("heldout", cmd_heldout), ("readme", cmd_readme), ("export", cmd_export)):
        sub.add_parser(name).set_defaults(fn=fn)
    e = sub.add_parser("explain")
    e.add_argument("ticker")
    e.add_argument("day", type=int)
    e.set_defaults(fn=cmd_explain)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
