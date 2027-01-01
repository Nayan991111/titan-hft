"""When did each prediction, and each data file, first reach GitHub?

Reads GitHub's own record of every push to main (the repository activity API,
public, no account needed), then looks inside the tree that each push left
behind. For every hypothesis row it prints the first push that carried the row,
whether the row was still unrun in that push, and the first push that carried
its data file. Times are GitHub's, not the measuring machine's.

    python3 -I scripts/registration_times.py > docs/registration-times.tsv

Two forced pushes replaced the history on 2026-11-11 and 2026-11-17. GitHub
still serves the replaced commits, so they are fetched by name and read too.
"""
import json
import re
import subprocess
import sys
import tempfile
import urllib.request

REPO = "Nayan991111/titan-hft"
API = f"https://api.github.com/repos/{REPO}/activity?per_page=100"


def pushes():
    rows, url = [], API
    while url:
        with urllib.request.urlopen(url, timeout=60) as r:
            rows += json.load(r)
            m = re.search(r'<([^>]+)>; rel="next"', r.headers.get("Link", ""))
            url = m.group(1) if m else None
    rows = [r for r in rows if r["ref"] == "refs/heads/main"]
    return sorted(rows, key=lambda r: r["timestamp"])


def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True)


def main():
    log = pushes()
    gaps = sum(1 for a, b in zip(log, log[1:]) if a["after"] != b["before"])
    d = tempfile.mkdtemp()
    subprocess.run(["git", "clone", "-q", f"https://github.com/{REPO}", d], check=True)
    for r in log:
        if git(d, "cat-file", "-e", r["after"]).returncode:
            git(d, "fetch", "-q", "origin", r["after"])
    unread = sum(1 for r in log if git(d, "cat-file", "-e", r["after"]).returncode)
    row_at, status_at, file_at, cites = {}, {}, {}, {}
    for r in log:
        for f in git(d, "ls-tree", "--name-only", r["after"], "results/").stdout.split():
            file_at.setdefault(f, r["timestamp"])
        for line in git(d, "show", r["after"] + ":docs/experiments.md").stdout.splitlines():
            m = re.match(r"\| \*{0,2}(H\d+[a-z]?)\*{0,2} \|", line)
            if m:
                h = m.group(1)
                if h not in row_at:
                    row_at[h] = r["timestamp"]
                    status_at[h] = line.split("|")[3].strip()
                cites[h] = re.findall(r"results/[A-Za-z0-9_.-]+\.txt", line)
    print(f"# {len(log)} pushes, {gaps} gaps in the chain, {unread} push tips that could not be read", file=sys.stderr)
    print("row\trow_first_pushed_utc\tstatus_then\tdata_file\tdata_first_pushed_utc\torder")
    n = {}
    for h in row_at:
        own = [f for f in cites[h] if re.search(rf"_{h.lower()}[_.]", f)]
        f = (own or cites[h] or [""])[0]
        unrun = re.match(r"(pending|registered)", status_at[h], re.I) is not None
        t = file_at.get(f, "")
        order = ("no data file" if not f else "row first" if unrun and row_at[h] < t else
                 "same push" if row_at[h] == t else "row arrived with its verdict" if not unrun else "data first")
        n[order] = n.get(order, 0) + 1
        print("\t".join((h, row_at[h], "unrun" if unrun else "had a verdict", f, t, order)))
    print("# " + ", ".join(f"{k}: {v}" for k, v in sorted(n.items())), file=sys.stderr)


if __name__ == "__main__":
    main()
