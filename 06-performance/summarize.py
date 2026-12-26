#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Summarize coldchain JMeter JTL + monitor logs for one retest tag.

Usage:
  python summarize.py --tag TAG --threads 50,100 [--warmup 120]
Reads (relative to 06-performance/):
  out/<tag>_<threads>.jtl
  out/jstat_gc_<tag>.log  out/jstat_<tag>.log  out/mysql_<tag>.log
Prints ASCII-only summary so it survives Windows cmd/git-bash consoles.
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")


def quant(el, p):
    if not el:
        return None
    el = sorted(el)
    n = len(el)
    return el[min(n - 1, max(0, int(round(p * n)) - 1))]


def parse_jtl(path, warmup_s):
    rows = list(csv.DictReader(open(path, encoding="utf-8", errors="replace")))
    rows = [r for r in rows if r.get("label") != "login"]
    if not rows:
        print("  [jtl] %s: empty" % os.path.basename(path))
        return
    t0 = min(int(r["timeStamp"]) for r in rows)
    t1 = max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rows)
    cut = t0 + warmup_s * 1000
    st = [r for r in rows if int(r["timeStamp"]) >= cut]
    if not st:
        st = rows
        cut = t0
    span = max(1.0, (t1 - cut) / 1000.0)
    bad = [r for r in st if r.get("success") != "true"]
    print("  file=%s steady_n=%d TPS=%.1f fail=%d span=%.0fs"
          % (os.path.basename(path), len(st), len(st) / span, len(bad), span))
    for lab in ("stat_all", "purchase_page", "user_list", "po_add", "po_find_id", "po_update"):
        seg = [r for r in st if r.get("label") == lab and r.get("success") == "true"]
        el = [int(r["elapsed"]) for r in seg]
        n = len(el)
        if not n:
            continue
        print("    %-13s n=%-7d p50=%-4s p95=%-5s p99=%-5s max=%-5s avg=%.1f"
              % (lab, n, quant(el, .50), quant(el, .95), quant(el, .99), max(el), sum(el) / n))
    if bad:
        c = collections.Counter((r.get("failureMessage") or "")[:60] or r.get("responseCode") or "?" for r in bad)
        for k, v in c.most_common(3):
            print("    fail-sample x%d: %s" % (v, k))


def parse_jstat_gc(path):
    rows = [l.split() for l in open(path, encoding="utf-8", errors="replace")
            if l.strip() and l.split()[0].replace(".", "").isdigit()]
    if not rows:
        print("  [jstat -gc] no data")
        return
    oc = [float(r[6]) / 1024 for r in rows]
    ou = [float(r[7]) / 1024 for r in rows]
    fgc = [int(r[14]) for r in rows]
    gct = float(rows[-1][16])
    span = max(1, (len(rows) - 1) * 30)
    print("  [jstat -gc] rows=%d span~%ds OC(MB) %.0f->%.0f OU %.0f->%.0f (min %.0f max %.0f) FGC %d->%d GCT=%.3fs (%.3f%%)"
          % (len(rows), span, oc[0], oc[-1], ou[0], ou[-1], min(ou), max(ou),
             fgc[0], fgc[-1], gct, 100.0 * gct / span))


def parse_jstat_gcutil(path):
    if not os.path.exists(path):
        print("  [jstat -gcutil] MISSING (out/%s)" % os.path.basename(path))
        return
    rows = [l.split() for l in open(path, encoding="utf-8", errors="replace")
            if l.strip() and l.split()[0].replace(".", "").isdigit()]
    if not rows:
        print("  [jstat -gcutil] empty")
        return
    o = [float(r[3]) for r in rows]
    print("  [jstat -gcutil] rows=%d O%% %.1f->%.1f (min %.1f max %.1f) FGC %s->%s GCT %s->%s"
          % (len(rows), o[0], o[-1], min(o), max(o), rows[0][8], rows[-1][8], rows[0][10], rows[-1][10]))


def parse_mysql(path):
    if not os.path.exists(path):
        print("  [mysql] no log")
        return
    t = open(path, encoding="utf-8", errors="replace").read()
    conn = re.findall(r"Threads_connected\t(\d+)", t)
    run = re.findall(r"Threads_running\t(\d+)", t)
    wa = re.findall(r"Innodb_row_lock_waits\t(\d+)", t)
    rd = re.findall(r"Innodb_buffer_pool_reads\t(\d+)", t)
    rq = re.findall(r"Innodb_buffer_pool_read_requests\t(\d+)", t)
    q = re.findall(r"Questions\t(\d+)", t)
    if not conn:
        print("  [mysql] log has no samples")
        return
    print("  [mysql] samples=%d connected=%s running_max=%s lock_delta=%d phys_read_delta=%d logical_read_delta=%d questions_delta=%d"
          % (len(conn), dict(collections.Counter(conn).most_common(3)),
             max(map(int, run)) if run else "-",
             (int(wa[-1]) - int(wa[0])) if wa else 0,
             (int(rd[-1]) - int(rd[0])) if rd else 0,
             (int(rq[-1]) - int(rq[0])) if rq else 0,
             (int(q[-1]) - int(q[0])) if q else 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--threads", required=True)
    ap.add_argument("--warmup", type=int, default=120)
    a = ap.parse_args()
    print("== summary tag=%s warmup=%ss" % (a.tag, a.warmup))
    for t in [x.strip() for x in a.threads.split(",") if x.strip()]:
        p = os.path.join(OUT, "%s_%s.jtl" % (a.tag, t))
        print("-- threads=%s" % t)
        if os.path.exists(p):
            parse_jtl(p, a.warmup)
        else:
            print("  missing %s" % p)
    print("-- monitors")
    parse_jstat_gc(os.path.join(OUT, "jstat_gc_%s.log" % a.tag))
    parse_jstat_gcutil(os.path.join(OUT, "jstat_%s.log" % a.tag))
    parse_mysql(os.path.join(OUT, "mysql_%s.log" % a.tag))
    return 0


if __name__ == "__main__":
    sys.exit(main())
