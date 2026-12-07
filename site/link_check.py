#!/usr/bin/env python3
"""Fetch every example link of the report from the live World Bank API (no cache) and check that it returns the
cited value. Also records the HTTP status of the data.worldbank.org page links.

Usage (repo root): python -I site/link_check.py      -> docs/link_check.txt (exit 1 if any API check fails)
"""
import datetime, os, sys, time
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

UA = {'User-Agent': 'wdi-integrity-audit link check (python-requests)'}


def fetch(url):
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=60)
            return r
        except requests.RequestException as e:
            err = e
            time.sleep(3 * (i + 1))
    raise err


def main():
    cards = build.finalize()
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = [f'# Example link check, checked {now:%Y-%m-%d} at {now:%H:%M} UTC',
             '# For each card: live API value vs the audited snapshot (release 2026-11-11) and the value cited on the page.',
             '# status: OK = live value equals the snapshot value (relative 1e-9) and rounds to the cited value.', '']
    bad = 0
    for c in cards:
        iso3, code, y, cited = c['cell']
        r = fetch(c['api'])
        live = None
        try:
            j = r.json()
            rows = [x for x in (j[1] or []) if int(x['date']) == y]
            live = rows[0]['value'] if rows else None
        except Exception:
            pass
        nd = len(repr(float(cited)).split('.')[1].rstrip('0')) if '.' in repr(float(cited)) else 0
        ok = (live is not None and abs(live - c['snapshot_value']) <= 1e-9 * abs(c['snapshot_value'])
              and round(live, nd) == cited)
        bad += not ok
        w = fetch(c['web'])
        lines += [f"{c['id']}  {'OK' if ok else 'FAIL'}  {iso3} {code} {y}",
                  f"    api : {c['api']}  HTTP {r.status_code}",
                  f"    live value {live!r}; snapshot {c['snapshot_value']!r}; cited {cited}",
                  f"    web : {c['web']}  HTTP {w.status_code}", '']
        time.sleep(0.5)
    lines.append(f'{len(cards) - bad} of {len(cards)} example API links return the cited value.')
    lines.append('data.worldbank.org pages answer HTTP 403 to scripted requests (bot protection), so the web links were '
                 'only checked for well-formed URLs (codes from data/series.csv, ISO2 codes from data/countries.csv).')
    open(os.path.join(build.R, 'docs/link_check.txt'), 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
