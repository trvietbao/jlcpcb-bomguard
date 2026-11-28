import json
import time
import urllib.request
from pathlib import Path

JLC_API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
WATCHED_PARTS = [
    ("C2913202", "ESP32-S3-WROOM-1-N16R8", "Wi-Fi + BLE MCU Module"),
    ("C2934560", "ESP32-C3-MINI-1-N4", "RISC-V Wi-Fi/BLE Module"),
    ("C8734", "STM32F103C8T6", "ARM Cortex-M3 72MHz MCU"),
    ("C15742", "STM32F405RGT6", "ARM Cortex-M4 168MHz MCU"),
    ("C2040", "RP2040", "Dual Cortex-M0+ MCU"),
    ("C84681", "CH340C", "USB to UART Bridge (Crystal-less)"),
    ("C6186", "AMS1117-3.3", "1A 3.3V LDO Regulator"),
    ("C181096", "TPS54302DDCR", "28V 3A Buck Converter SOT-23-6"),
    ("C87354", "MP1584EN-LF-Z", "28V 3A Step-Down Converter"),
    ("C20917", "AO3400A", "30V 5.7A N-Channel MOSFET SOT-23"),
    ("C725790", "TP4056", "1A Li-Ion Battery Charger SOP-8"),
    ("C25804", "0603WAF1002T5E", "10kOhm 1% 0603 Resistor"),
]


def fetch_part(lcsc: str, mpn: str) -> dict:
    for kw in (lcsc, mpn):
        body = json.dumps({"currentPage": 1, "pageSize": 3, "keyword": kw}).encode("utf-8")
        req = urllib.request.Request(JLC_API, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            page = (json.loads(resp.read().decode("utf-8")).get("data") or {}).get("componentPageInfo") or {}
            items = page.get("list") or []
        if items:
            return next((x for x in items if x.get("componentCode") == lcsc), items[0])
    return {}


def generate_markdown() -> str:
    ts = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    lines = [
        "# Live JLCPCB SMT Stock & Feeder Tier Index (MCUs, Power & Passives)",
        "",
        f"Last automated warehouse check: **{ts}**",
        "",
        "Audit your full KiCad / Altium / EasyEDA BOM CSV and auto-swap `$3.00` Extended parts to Basic parts in 3 seconds: **[https://bomguard-pcba.up.railway.app](https://bomguard-pcba.up.railway.app)**",
        "",
        "| LCSC Code | Part Number | Role | Library Tier | Feeder Fee | Live SMT Stock | Unit Price (1+) |",
        "| :--- | :--- | :--- | :--- | :--- | ---: | ---: |",
    ]
    for code, mpn, role in WATCHED_PARTS:
        info = fetch_part(code, mpn)
        is_basic = info.get("componentLibraryType") == "base"
        tier = "Basic" if is_basic else "Extended"
        fee = "$0.00" if is_basic else "$3.00"
        stock = int(info.get("stockCount") or 0)
        prices = info.get("componentPrices") or []
        unit = f"${float(prices[0]['productPrice']):.4f}" if prices else "N/A"
        lines.append(f"| `{code}` | **{mpn}** | {role} | {tier} | {fee} | {stock:,} | {unit} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    out_path = Path(__file__).resolve().parent.parent / "LIVE_MCU_STOCK.md"
    out_path.write_text(generate_markdown(), encoding="utf-8")
    print(f"Updated {out_path}")


if __name__ == "__main__":
    main()
