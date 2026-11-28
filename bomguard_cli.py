import argparse
import json
import sys
import urllib.request
from pathlib import Path

API_URL = "https://bomguard-pcba.up.railway.app/api/v1/audit-bom"


def run_cli_audit(csv_path: Path, boards: int) -> None:
    raw_csv = csv_path.read_text(encoding="utf-8")
    payload = json.dumps({"csv": raw_csv, "boards": boards}).encode("utf-8")
    req = urllib.request.Request(API_URL, data=payload, headers={"Content-Type": "application/json", "User-Agent": "BOMGuard-CLI/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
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
    print(f"Unlock ready-to-order Basic-optimized JLCPCB CSV at: https://bomguard-pcba.up.railway.app")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Audit KiCad/Altium/EasyEDA BOM against live JLCPCB SMT stock")
    parser.add_argument("bom_csv", type=Path)
    parser.add_argument("--boards", type=int, default=5)
    args = parser.parse_args()
    run_cli_audit(args.bom_csv, args.boards)


if __name__ == "__main__":
    main()
