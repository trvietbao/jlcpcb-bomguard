import argparse
import json
import sys
import urllib.request
from pathlib import Path

BASE_URL = "https://bomguard-pcba.up.railway.app/api/v1"


def post_json(endpoint: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(f"{BASE_URL}/{endpoint}", data=body, headers={"Content-Type": "application/json", "User-Agent": "BOMGuard-CLI/1.1"}, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_cli_audit(csv_path: Path, boards: int) -> int:
    data = post_json("audit-bom", {"csv": csv_path.read_text(encoding="utf-8"), "boards": boards})
    s = data["summary"]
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
    print("Unlock ready-to-order Basic-optimized JLCPCB CSV at: https://bomguard-pcba.up.railway.app")
    return int(s["shortages"])


def run_cpl_audit(cpl_path: Path, out_cpl: Path | None) -> None:
    data = post_json("audit-cpl", {"csv": cpl_path.read_text(encoding="utf-8")})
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
    parser.add_argument("--fail-on-shortage", action="store_true")
    args = parser.parse_args()
    if not args.bom_csv and not args.cpl:
        parser.error("Provide bom_csv and/or --cpl")
    shortages = run_cli_audit(args.bom_csv, args.boards) if args.bom_csv else 0
    if args.cpl:
        run_cpl_audit(args.cpl, args.out_cpl)
    if args.fail_on_shortage and shortages > 0:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
