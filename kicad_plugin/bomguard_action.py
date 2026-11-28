import json
import urllib.request
from pathlib import Path

try:
    import pcbnew
except ImportError:
    pcbnew = None

BASE_URL = "https://bomguard-pcba.up.railway.app/api/v1"


def to_mm(val: float) -> float:
    return round(float(pcbnew.ToMM(val)) if pcbnew and hasattr(pcbnew, "ToMM") else float(val) / 1_000_000.0, 4)


def export_board_bom_csv(board) -> str:
    groups: dict[tuple[str, str, str], list[str]] = {}
    for fp in board.GetFootprints():
        ref, val = fp.GetReference(), fp.GetValue() or ""
        fp_name = str(fp.GetFPID().GetLibItemName())
        lcsc = ""
        if hasattr(fp, "GetFieldByName"):
            fld = fp.GetFieldByName("LCSC") or fp.GetFieldByName("JLCPCB")
            if fld:
                lcsc = fld.GetText().strip()
        groups.setdefault((val, fp_name, lcsc), []).append(ref)
    lines = ["Comment,Designator,Footprint,LCSC"]
    for (val, fp_name, lcsc), refs in sorted(groups.items()):
        lines.append(f'"{val}","{" ".join(sorted(refs))}","{fp_name}","{lcsc}"')
    return "\n".join(lines)


def export_board_cpl_csv(board) -> str:
    lines = ["Designator,Package,Mid X,Mid Y,Layer,Rotation"]
    for fp in sorted(board.GetFootprints(), key=lambda x: x.GetReference()):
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
        headers={"Content-Type": "application/json", "User-Agent": "KiCad-BOMGuard-Plugin/1.1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def audit_with_bomguard(csv_text: str, boards: int = 5) -> dict:
    return post_bomguard("audit-bom", {"csv": csv_text, "boards": boards})


def audit_cpl_with_bomguard(cpl_text: str) -> dict:
    return post_bomguard("audit-cpl", {"csv": cpl_text})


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
            data = audit_with_bomguard(export_board_bom_csv(board), 5)
            cpl = audit_cpl_with_bomguard(export_board_cpl_csv(board))
            s, cs = data["summary"], cpl["summary"]
            msg = (
                f"BOMGuard Live Audit ({s['total_lines']} BOM lines x 5 boards)\n"
                f"Extended Parts (+$3 fee): {s['extended_parts']}\n"
                f"Shortages / Out-of-Stock: {s['shortages']}\n"
                f"Footprint Mismatches: {s['pkg_mismatches']}\n"
                f"Basic Swaps Found: {s['swappable_to_basic']} (Est. Savings: ${s['est_savings_usd']} USD)\n"
                f"CPL Rotations Adjusted: {cs['rotations_adjusted']}/{cs['total_rows']}\n\n"
                f"Export PDF Report & Unlock JLCPCB CSV:\nhttps://bomguard-pcba.up.railway.app"
            )
            wx.MessageBox(msg, "BOMGuard PCBA Audit", wx.OK | wx.ICON_INFORMATION)

    BOMGuardKiCadPlugin().register()
