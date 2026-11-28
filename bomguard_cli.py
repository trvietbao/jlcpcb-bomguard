import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT_URL = "https://bomguard-pcba.up.railway.app"
BASE_URL = f"{ROOT_URL}/api/v1"


def request_json(url: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = {"User-Agent": "BOMGuard-CLI/1.2", "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if payload is not None else "GET")
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def write_step_summary(s: dict, rows: list[dict], pay_url: str) -> None:
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_file:
        return
    lines = [
        f"### BOMGuard PCBA Audit ({s['total_lines']} lines x {s['boards']} boards)",
        f"- **Extended Parts (+3 USD):** {s['extended_parts']} | **Shortages:** {s['shortages']} | **Pkg Mismatches:** {s['pkg_mismatches']}",
        f"- **Basic Swaps:** {s['swappable_to_basic']} (Est. Savings: **${s['est_savings_usd']} USD**)",
        "",
        "| Designator | Value | Package | LCSC | Stock | Status |",
        "| :--- | :--- | :--- | :--- | ---: | :--- |",
        *[f"| `{r['designator']}` | {r['value']} | {r['pkg']} | `{r['current_lcsc']}` | {r['stock']:,} | {r['status']} |" for r in rows[:30]],
        "",
        f"[Unlock Basic-Optimized JLCPCB BOM CSV]({pay_url})",
    ]
    with Path(summary_file).open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def wait_and_download(oid: str, tok: str, out_bom: Path) -> None:
    print(f"Waiting for VietQR payment confirmation for order {oid}...")
    for _ in range(90):
        status_data = request_json(f"{ROOT_URL}/api/order?id={oid}&token={tok}")
        if status_data.get("order", {}).get("status") == "paid":
            req = urllib.request.Request(f"{ROOT_URL}/api/download?id={oid}&token={tok}", headers={"User-Agent": "BOMGuard-CLI/1.2"})
            with urllib.request.urlopen(req, timeout=20) as r:
                out_bom.write_bytes(r.read())
            print(f"Downloaded Basic-optimized JLCPCB BOM CSV: {out_bom}")
            return
        time.sleep(4)
    raise SystemExit("Timed out waiting for payment confirmation.")


def run_cli_audit(csv_path: Path, boards: int, out_bom: Path | None, wait_pay: bool) -> int:
    data = request_json(f"{BASE_URL}/audit-bom", {"csv": csv_path.read_text(encoding="utf-8"), "boards": boards})
    s, o = data["summary"], data["order"]
    pay_url = f"{ROOT_URL}/?id={o['id']}&token={o['client_token']}"
    print(f"=== BOMGuard PCBA Live Audit ({s['total_lines']} lines x {boards} boards) ===")
    print(f"Extended Parts (+3 USD fee each): {s['extended_parts']}")
    print(f"Shortages / Out-of-Stock        : {s['shortages']}")
    print(f"SMD Footprint Mismatches        : {s['pkg_mismatches']}")
    print(f"Direct Basic-Part Swaps Found   : {s['swappable_to_basic']} (Est. Savings: ${s['est_savings_usd']} USD / {s['est_savings_vnd']:,} VND)")
    print("-" * 76)
    for row in data["rows"]:
        hint = f" -> {row['alt_hint']}" if row.get("alt_hint") else ""
        print(f"{row['designator']:<10} | {row['value']:<12} | {row['pkg']:<8} | {row['current_lcsc']:<10} | stock={row['stock']:<10} | {row['status']}{hint}")
    print("-" * 76)
    print(f"Checkout & download Basic-optimized JLCPCB CSV: {pay_url}")
    write_step_summary(s, data["rows"], pay_url)
    if wait_pay and out_bom:
        wait_and_download(o["id"], o["client_token"], out_bom)
    return int(s["shortages"])


def run_cpl_audit(cpl_path: Path, out_cpl: Path | None) -> None:
    data = request_json(f"{BASE_URL}/audit-cpl", {"csv": cpl_path.read_text(encoding="utf-8")})
    s = data["summary"]
    print(f"=== BOMGuard CPL Rotation Audit ({s['rotations_adjusted']}/{s['total_rows']} adjusted, header_valid={s['header_valid']}) ===")
    for row in data["rows"]:
        off = f"+{row['offset_deg']}°"
        print(f"{row['designator']:<10} | {row['layer']:<6} | {row['raw_rot']:>3}° -> {row['jlc_rot']:>3}° | {off:<5} | {row['note']}")
    if out_cpl and data.get("fixedCsv"):
        out_cpl.write_text(data["fixedCsv"], encoding="utf-8")
        print(f"Wrote JLCPCB-calibrated CPL CSV: {out_cpl}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Audit KiCad/Altium/EasyEDA BOM & CPL against live JLCPCB SMT stock and rotation rules")
    parser.add_argument("bom_csv", nargs="?", type=Path)
    parser.add_argument("--boards", type=int, default=5)
    parser.add_argument("--cpl", type=Path, default=None)
    parser.add_argument("--out-cpl", type=Path, default=None)
    parser.add_argument("--out-bom", type=Path, default=None)
    parser.add_argument("--wait-pay", action="store_true")
    parser.add_argument("--fail-on-shortage", action="store_true")
    args = parser.parse_args()
    if not args.bom_csv and not args.cpl:
        parser.error("Provide bom_csv and/or --cpl")
    shortages = run_cli_audit(args.bom_csv, args.boards, args.out_bom, args.wait_pay) if args.bom_csv else 0
    if args.cpl:
        run_cpl_audit(args.cpl, args.out_cpl)
    if args.fail_on_shortage and shortages > 0:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
