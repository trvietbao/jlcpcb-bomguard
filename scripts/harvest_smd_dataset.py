import csv
import json
import statistics
import urllib.request
from pathlib import Path

JLC_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
QUERIES = [
    ("resistor 0603", "Passive-Resistor"),
    ("resistor 0402", "Passive-Resistor"),
    ("capacitor 0603", "Passive-MLCC"),
    ("capacitor 0402", "Passive-MLCC"),
    ("inductor smd", "Passive-Inductor"),
    ("ldo 3.3v", "Power-LDO"),
    ("buck converter", "Power-Buck"),
    ("mosfet sot-23", "Discrete-MOSFET"),
    ("usb type-c", "Connector-USB"),
    ("stm32", "MCU-ARM"),
    ("esp32", "MCU-Wireless"),
    ("esp32-c3", "MCU-Wireless"),
    ("rp2040", "MCU-ARM"),
    ("ch340", "Interface-UART"),
    ("schottky diode", "Discrete-Diode"),
    ("crystal 3225", "Timing-Crystal"),
    ("capacitor 0805", "Passive-MLCC"),
    ("resistor 0805", "Passive-Resistor"),
    ("led 0603", "Opto-LED"),
    ("opamp soic-8", "Analog-OpAmp"),
    ("can transceiver", "Interface-CAN"),
    ("rs485 transceiver", "Interface-RS485"),
    ("microsd connector", "Connector-Storage"),
    ("spi flash w25q", "Memory-Flash"),
    ("ferrite bead 0603", "Passive-Ferrite"),
    ("tvs diode esd", "Protection-TVS"),
    ("tactile switch smd", "ElectroMech-Switch"),
    ("oscillator 2520", "Timing-Oscillator"),
]


def fetch_batch(keyword: str, page_size: int = 25, lib_type: str = "") -> list[dict]:
    payload = {"currentPage": 1, "pageSize": page_size, "keyword": keyword}
    if lib_type:
        payload["componentLibraryType"] = lib_type
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(JLC_API, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    page = (data.get("data") or {}).get("componentPageInfo") or {}
    return page.get("list") or []


def extract_tier_prices(prices: list[dict]) -> tuple[float, float, float]:
    if not prices:
        return 0.0, 0.0, 0.0
    p1 = float(prices[0].get("productPrice") or 0.0)
    p100 = p1
    p1000 = p1
    for tier in prices:
        start = int(tier.get("startNumber") or 1)
        val = float(tier.get("productPrice") or p1)
        if start <= 100:
            p100 = val
        if start <= 1000:
            p1000 = val
    return round(p1, 5), round(p100, 5), round(p1000, 5)


def collect_records(target_count: int = 500) -> list[dict]:
    seen = set()
    rows = []
    for lib_mode in ("", "base"):
        for kw, cat in QUERIES:
            for item in fetch_batch(kw, 20, lib_mode):
                code = str(item.get("componentCode") or "").strip()
                if not code or code in seen:
                    continue
                seen.add(code)
                is_basic = item.get("componentLibraryType") == "base"
                p1, p100, p1000 = extract_tier_prices(item.get("componentPrices") or [])
                rows.append({
                    "lcsc_code": code,
                    "mpn": str(item.get("componentModelEn") or "").strip(),
                    "brand": str(item.get("componentBrandEn") or "").strip(),
                    "category": cat,
                    "package": str(item.get("componentSpecificationEn") or "").strip(),
                    "library_tier": "Basic" if is_basic else "Extended",
                    "feeder_fee_usd": 0.0 if is_basic else 3.0,
                    "stock_count": int(item.get("stockCount") or 0),
                    "price_1_usd": p1,
                    "price_100_usd": p100,
                    "price_1000_usd": p1000,
                })
                if len(rows) >= target_count:
                    return rows
    return rows


def write_outputs(root: Path, rows: list[dict]) -> dict:
    data_dir = root / "dataset"
    data_dir.mkdir(parents=True, exist_ok=True)
    csv_path = data_dir / "jlcpcb_smd_300_benchmark.csv"
    fields = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    basic_cnt = sum(1 for r in rows if r["library_tier"] == "Basic")
    ext_cnt = len(rows) - basic_cnt
    zero_stock = sum(1 for r in rows if r["stock_count"] == 0)
    low_stock = [r for r in rows if 0 < r["stock_count"] < 100]
    prices = [r["price_1_usd"] for r in rows if r["price_1_usd"] > 0]
    summary = {
        "total_components": len(rows),
        "basic_count": basic_cnt,
        "extended_count": ext_cnt,
        "extended_ratio_pct": round((ext_cnt / len(rows)) * 100, 2),
        "zero_stock_count": zero_stock,
        "low_stock_anomalies": len(low_stock),
        "median_unit_price_usd": round(statistics.median(prices), 4) if prices else 0.0,
    }
    (data_dir / "summary_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    rows = collect_records(500)
    summary = write_outputs(root, rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
