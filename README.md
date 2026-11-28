# JLCPCB BOMGuard — Live SMT Stock Auditor & Extended-Fee Optimizer

**Web App & Instant CSV Optimizer (EN/VI · `.csv`/`;`/TSV upload · PDF Export):** [https://bomguard-pcba.up.railway.app](https://bomguard-pcba.up.railway.app)  
**Live Popular MCU & Power IC Stock Tracker (Auto-refreshed every 12h):** [LIVE_MCU_STOCK.md](./LIVE_MCU_STOCK.md)  
**Empirical JLCPCB Dataset (Kaggle):** [jlcpcb-smt-pcba-stock-pricing-benchmark-2026](https://www.kaggle.com/datasets/vietbaor/jlcpcb-smt-pcba-stock-pricing-benchmark-2026)

---

## Why This Exists

General-purpose AI coding/hardware assistants do not have live access to JLCPCB's Shenzhen SMT feeder inventory:
1. **The $3.00 Extended-Part Trap:** Every unique non-Basic (`Extended`) resistor, capacitor, or regulator in a PCBA order adds a **$3.00 USD (~76,500 VND)** feeder loading fee. Five accidental Extended passives waste **$15.00 USD** on a single prototype run.
2. **Zero-Stock Stalls:** Ordering PCBA with a single `0-stock` LCSC part blocks assembly or forces manual engineering holds.
3. **Footprint Mismatch Defects:** Pairing a KiCad `R_0402` footprint with an `0603` LCSC part code (`C25804`) passes schematic DRC and ruins assembled boards.

**BOMGuard PCBA** queries JLCPCB's live SMT warehouse inventory per line item, flags `SHORTAGE`, `PKG_MISMATCH`, and `EXTENDED_FEE` traps, and automatically finds verified in-stock **Basic Part** drop-in replacements.

---

## 1. Zero-Dependency CLI Usage

Requires only Python 3.9+ standard library:

```bash
python bomguard_cli.py sample_kicad_bom.csv --boards 5 --cpl sample_kicad_cpl.csv --out-cpl cpl_fixed.csv --out-bom bom_fixed.csv --wait-pay
python bomguard_cli.py sample_kicad_bom.csv --cpl sample_kicad_cpl.csv --json
```

CLI prints a direct checkout link (`https://bomguard-pcba.up.railway.app/?id=...&token=...`), supports machine-readable `--json` output, optionally waits for VietQR confirmation with `--wait-pay`, writes both BOM and CPL Markdown tables to `$GITHUB_STEP_SUMMARY`, and exports `$GITHUB_OUTPUT` metrics (`shortages`, `extended_parts`, `est_savings_usd`, `checkout_url`, `cpl_adjusted`).

Example live output:

```text
=== BOMGuard PCBA Live Audit (5 lines x 5 boards) ===
Extended Parts (+3 USD fee each): 2
Shortages / Out-of-Stock        : 1
SMD Footprint Mismatches        : 1
Direct Basic-Part Swaps Found   : 3 (Est. Savings: $6 USD / 153,000 VND)
----------------------------------------------------------------------------
R1 R2      | 10k          | 0603     | C2074209   | stock=9652       | EXTENDED_FEE -> C25*** (Basic)
C1 C2 C3   | 100nF        | 0603     | C1590619   | stock=0          | SHORTAGE -> C14*** (Basic)
R3         | 10k          | 0402     | C25804     | stock=39040277   | PKG_MISMATCH -> C25*** (Basic)
```

To unlock and download the ready-to-upload JLCPCB Production BOM CSV with exact verified Basic LCSC part numbers filled in, open **[https://bomguard-pcba.up.railway.app](https://bomguard-pcba.up.railway.app)**.

---

## 2. REST API (CI/CD & KiCad Pipelines)

```bash
curl -X POST https://bomguard-pcba.up.railway.app/api/v1/audit-bom \
  -H "Content-Type: application/json" \
  -d '{"csv": "Comment,Designator,Footprint,LCSC\n10k,R1,R_0603,C2074209", "boards": 10}'
```

---

## 3. KiCad Action Plugin & GitHub Action (CI/CD)

### KiCad 7/8/9 Native Plugin
Copy `kicad_plugin/bomguard_action.py` into your KiCad `scripting/plugins/` directory and click **Tools → External Plugins → BOMGuard JLCPCB Live Audit** inside PCBNew to audit BOM stock/Basic swaps/MLCC DC-bias and CPL component rotations in one click, saving `cpl_jlcpcb_fixed.csv` and `bomguard_audit_report.md` beside your `.kicad_pcb` file.

### GitHub Action for Hardware Repositories
```yaml
- uses: trvietbao/jlcpcb-bomguard@v1.3.0
  with:
    bom_path: hardware/production/bom.csv
    cpl_path: hardware/production/cpl.csv
    out_cpl: hardware/production/cpl_jlcpcb_fixed.csv
    boards: 10
    fail_on_shortage: true
```

---

## 4. Dành cho Kỹ sư Mạch in & Nhúng tại Việt Nam

* Kiểm tra trực tiếp tồn kho SMT thật tại nhà máy JLCPCB cho file BOM xuất từ **KiCad, Altium Designer, EasyEDA**.
* Phát hiện ngay linh kiện hết hàng (`0 stock`), lệch kiểu chân hàn SMD (`0402`/`0603`/`0805`) và tự động đổi các mã `Extended` sang `Basic Part` để tiết kiệm `76.500 VNĐ` phí nạp feeder trên mỗi dòng linh kiện.
* Truy cập trực tiếp trên trình duyệt 24/7 tại: **[https://bomguard-pcba.up.railway.app](https://bomguard-pcba.up.railway.app)**
