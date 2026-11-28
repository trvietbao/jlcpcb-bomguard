import json
import urllib.error
import urllib.request
from pathlib import Path

try:
    import pcbnew
except ImportError:
    pcbnew = None

ROOT_URL = "https://bomguard-pcba.up.railway.app"
BASE_URL = f"{ROOT_URL}/api/v1"


def to_mm(val: float) -> float:
    return round(float(pcbnew.ToMM(val)) if pcbnew and hasattr(pcbnew, "ToMM") else float(val) / 1_000_000.0, 4)


def extract_lcsc(fp) -> str:
    for key in ("LCSC", "JLCPCB", "LCSC Part"):
        if hasattr(fp, "GetFieldByName"):
            fld = fp.GetFieldByName(key)
            if fld and fld.GetText().strip():
                return fld.GetText().strip()
        if hasattr(fp, "GetFieldText"):
            txt = str(fp.GetFieldText(key) or "").strip()
            if txt:
                return txt
        if hasattr(fp, "GetProperties"):
            val = str(fp.GetProperties().get(key, "") or "").strip()
            if val:
                return val
    return ""


def is_excluded(fp, kind: str) -> bool:
    if kind == "bom" and hasattr(fp, "IsExcludedFromBOM") and fp.IsExcludedFromBOM():
        return True
    if kind == "pos" and hasattr(fp, "IsExcludedFromPosFiles") and fp.IsExcludedFromPosFiles():
        return True
    if hasattr(fp, "IsDNP") and fp.IsDNP():
        return True
    return False


def export_board_bom_csv(board) -> str:
    groups: dict[tuple[str, str, str], list[str]] = {}
    for fp in board.GetFootprints():
        if is_excluded(fp, "bom"):
            continue
        ref, val = fp.GetReference(), fp.GetValue() or ""
        fp_name = str(fp.GetFPID().GetLibItemName())
        groups.setdefault((val, fp_name, extract_lcsc(fp)), []).append(ref)
    lines = ["Comment,Designator,Footprint,LCSC"]
    for (val, fp_name, lcsc), refs in sorted(groups.items()):
        lines.append(f'"{val}","{" ".join(sorted(refs))}","{fp_name}","{lcsc}"')
    return "\n".join(lines)


def export_board_cpl_csv(board) -> str:
    lines = ["Designator,Package,Mid X,Mid Y,Layer,Rotation"]
    for fp in sorted(board.GetFootprints(), key=lambda x: x.GetReference()):
        if is_excluded(fp, "pos"):
            continue
        pos = fp.GetPosition()
        layer_name = str(fp.GetLayerName()) if hasattr(fp, "GetLayerName") else "F.Cu"
        side = "Bottom" if ("B." in layer_name or "bot" in layer_name.lower()) else "Top"
        rot = round(float(fp.GetOrientationDegrees())) if hasattr(fp, "GetOrientationDegrees") else 0
        pkg = str(fp.GetFPID().GetLibItemName())
        lines.append(f'"{fp.GetReference()}","{pkg}","{to_mm(pos.x)}","{to_mm(pos.y)}","{side}","{rot}"')
    return "\n".join(lines)


def post_bomguard(endpoint: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}/{endpoint}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "KiCad-BOMGuard-Plugin/1.3"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def audit_with_bomguard(csv_text: str, boards: int = 5) -> dict:
    return post_bomguard("audit-bom", {"csv": csv_text, "boards": boards})


def audit_cpl_with_bomguard(cpl_text: str) -> dict:
    return post_bomguard("audit-cpl", {"csv": cpl_text})


def save_fixed_cpl_beside_board(board, fixed_csv: str) -> str:
    if not fixed_csv or not hasattr(board, "GetFileName"):
        return ""
    pcb_file = str(board.GetFileName() or "").strip()
    if not pcb_file:
        return ""
    out_path = Path(pcb_file).parent / "cpl_jlcpcb_fixed.csv"
    out_path.write_text(fixed_csv, encoding="utf-8")
    return str(out_path)


def format_flagged_summary(rows: list[dict], limit: int = 6) -> list[str]:
    flagged = []
    for r in rows:
        st = str(r.get("status", ""))
        if st != "OK_BASIC":
            hint = f" -> {r['alt_hint']}" if r.get("alt_hint") else ""
            flagged.append(f"- {r.get('designator', '?')} ({r.get('value', '')}): {st}{hint}")
    return flagged[:limit]


def save_audit_report_beside_board(board, bom_data: dict, cpl_data: dict, pay_url: str) -> str:
    if not hasattr(board, "GetFileName"):
        return ""
    pcb_file = str(board.GetFileName() or "").strip()
    if not pcb_file:
        return ""
    s, cs = bom_data["summary"], cpl_data["summary"]
    lines = [
        "# BOMGuard PCBA Audit Report",
        f"- BOM Lines: {s['total_lines']} (x{s['boards']} boards) | Extended: {s['extended_parts']} | Shortages: {s['shortages']} | Mismatches: {s['pkg_mismatches']}",
        f"- Basic Swaps: {s['swappable_to_basic']} (Est. Savings: ${s['est_savings_usd']} USD)",
        f"- CPL Rotations Adjusted: {cs['rotations_adjusted']}/{cs['total_rows']}",
        f"- Checkout & Basic CSV: {pay_url}",
        "",
        "| Designator | Value | Package | LCSC | Stock | Status |",
        "| :--- | :--- | :--- | :--- | ---: | :--- |",
        *[f"| {r['designator']} | {r['value']} | {r['pkg']} | {r['current_lcsc']} | {r['stock']} | {r['status']} |" for r in bom_data.get("rows", [])],
    ]
    out_path = Path(pcb_file).parent / "bomguard_audit_report.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out_path)


if pcbnew is not None:
    class BOMGuardKiCadPlugin(pcbnew.ActionPlugin):
        def defaults(self) -> None:
            self.name = "BOMGuard JLCPCB Live Audit"
            self.category = "Manufacturing"
            self.description = "Verify live JLCPCB SMT stock, SMD footprints, MLCC DC-Bias, Basic swaps, and CPL rotations"
            self.show_toolbar_button = True

        def Run(self) -> None:
            import wx
            board = pcbnew.GetBoard()
            try:
                data = audit_with_bomguard(export_board_bom_csv(board), 5)
                cpl = audit_cpl_with_bomguard(export_board_cpl_csv(board))
            except (urllib.error.URLError, OSError, ValueError) as exc:
                wx.MessageBox(f"BOMGuard API request failed:\n{exc}", "BOMGuard PCBA Error", wx.OK | wx.ICON_ERROR)
                return
            s, cs, o = data["summary"], cpl["summary"], data["order"]
            pay_url = f"{ROOT_URL}/?id={o['id']}&token={o['client_token']}"
            cpl_path = save_fixed_cpl_beside_board(board, cpl.get("fixedCsv", ""))
            rep_path = save_audit_report_beside_board(board, data, cpl, pay_url)
            flagged = format_flagged_summary(data.get("rows", []))
            flag_block = ("\n\nFlagged Components:\n" + "\n".join(flagged)) if flagged else ""
            files_block = "".join([f"\nSaved CPL: {cpl_path}" if cpl_path else "", f"\nSaved Report: {rep_path}" if rep_path else ""])
            msg = (
                f"BOMGuard Live Audit ({s['total_lines']} BOM lines x 5 boards)\n"
                f"Extended Parts (+$3 fee): {s['extended_parts']} | Shortages: {s['shortages']} | Mismatches: {s['pkg_mismatches']}\n"
                f"Basic Swaps Found: {s['swappable_to_basic']} (Est. Savings: ${s['est_savings_usd']} USD)\n"
                f"CPL Rotations Adjusted: {cs['rotations_adjusted']}/{cs['total_rows']}"
                f"{flag_block}{files_block}\n\n"
                f"Export PDF & Unlock JLCPCB Basic CSV:\n{pay_url}"
            )
            wx.MessageBox(msg, "BOMGuard PCBA Audit", wx.OK | wx.ICON_INFORMATION)

    BOMGuardKiCadPlugin().register()