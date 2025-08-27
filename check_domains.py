#!/usr/bin/env python3
"""
Mass domain checker.

- Reads domains from a text file (one per line) or CSV (expects a 'domain' column).
- For each domain, attempts:
  1) DNS check (A/AAAA/NS) via dnspython if installed.
  2) HTTP HEAD/GET reachability via requests.
  3) WHOIS lookup via python-whois if installed (may be rate-limited/inaccurate).

Outputs a CSV with columns: domain, dns_resolves, http_status, http_ok, whois_status, notes.

Usage:
    python check_domains.py --input candidate_domains.txt --output results.csv
    python check_domains.py --input candidate_domains.csv --output results.csv

Install (optional) dependencies locally:
    pip install dnspython requests python-whois
"""
import argparse
import csv
import os
import sys

def safe_import(modname):
    try:
        return __import__(modname)
    except Exception:
        return None

dns = safe_import("dns.resolver")
requests = safe_import("requests")
whois = safe_import("whois")

def read_domains(input_path):
    domains = []
    if input_path.lower().endswith(".csv"):
        import pandas as pd
        df = pd.read_csv(input_path)
        if "domain" not in df.columns:
            raise SystemExit("CSV must have a 'domain' column.")
        domains = [str(x).strip() for x in df["domain"].tolist() if str(x).strip()]
    else:
        with open(input_path, "r", encoding="utf-8") as f:
            for line in f:
                d = line.strip()
                if d:
                    domains.append(d)
    return domains

def check_dns(domain):
    if dns is None:
        return None, "dnspython not installed"
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = 2.0
        answers = []
        for rtype in ("A","AAAA","NS"):
            try:
                ans = resolver.resolve(domain, rtype, lifetime=2.0)
                answers.extend([str(r) for r in ans])
            except Exception:
                pass
        return (len(answers) > 0), None
    except Exception as e:
        return False, f"dns_error:{e}"

def check_http(domain):
    if requests is None:
        return None, "requests not installed"
    url = f"http://{domain}"
    try:
        r = requests.head(url, timeout=2, allow_redirects=True)
        status = r.status_code
        ok = 200 <= status < 400
        return (status, ok), None
    except Exception:
        try:
            r = requests.get(url, timeout=3, allow_redirects=True)
            status = r.status_code
            ok = 200 <= status < 400
            return (status, ok), None
        except Exception as e:
            return (None, False), f"http_error:{e}"

def check_whois(domain):
    if whois is None:
        return None, "whois not installed"
    try:
        w = whois.whois(domain)
        # Heuristic: if there is a creation_date or registrar, likely registered
        registered = bool(w.creation_date or w.registrar)
        return ("registered" if registered else "maybe_available"), None
    except Exception as e:
        return None, f"whois_error:{e}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Path to candidate_domains.txt or .csv")
    ap.add_argument("--output", required=True, help="Path to output results CSV")
    ap.add_argument("--skip-whois", action="store_true", help="Skip WHOIS to avoid rate limits")
    ap.add_argument("--append-candidates", help="Path to append likely-available domains as they are found")
    args = ap.parse_args()

    domains = read_domains(args.input)
    # Stream results to CSV and console as we go
    fieldnames = ["domain","dns_resolves","http_status","http_ok","whois_status","notes"]
    total = len(domains)
    written = 0
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        f.flush()
        for idx, d in enumerate(domains, start=1):
            notes = []
            dns_ok, dns_note = check_dns(d)
            if dns_note: notes.append(dns_note)

            http_tuple, http_note = check_http(d)
            if http_note: notes.append(http_note)
            http_status, http_ok = http_tuple if http_tuple is not None else (None, None)

            whois_status = None
            if not args.skip_whois:
                whois_status, whois_note = check_whois(d)
                if whois_note: notes.append(whois_note)

            row = {
                "domain": d,
                "dns_resolves": dns_ok,
                "http_status": http_status,
                "http_ok": http_ok,
                "whois_status": whois_status,
                "notes": "; ".join(notes) if notes else ""
            }
            writer.writerow(row)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
            written += 1

            # If requested, append strictly likely-available candidates incrementally
            try:
                if args.append_candidates:
                    # Strict rule: require NO DNS and NO HTTP response (i.e., HTTP status is None)
                    candidate = (dns_ok is False) and (http_status is None)
                    if candidate:
                        with open(args.append_candidates, "a", encoding="utf-8") as af:
                            af.write(d + "\n")
                            af.flush()
                            try:
                                os.fsync(af.fileno())
                            except Exception:
                                pass
            except Exception as e:
                # Non-fatal; record in notes for visibility on console
                pass

            # Console progress output for immediate feedback
            print(f"{idx}/{total} {d} dns={dns_ok} http_status={http_status} http_ok={http_ok} whois={whois_status} notes={row['notes']}")
            sys.stdout.flush()

    print(f"Wrote {written} results to {args.output}")

if __name__ == "__main__":
    main()
