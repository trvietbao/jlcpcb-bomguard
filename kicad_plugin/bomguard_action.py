import json
import os
import urllib.request
from pathlib import Path

try:
    import pcbnew
except ImportError:
    pcbnew = None

AUDIT_API = "https://bomguard-pcba.up.railway.app/api/v1/audit-bom"


def export_board_bom_csv(board) -> str:
    groups: dict[tuple[str, str, str], list[str]] = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        val = fp.GetValue() or ""
        fp_name = str(fp.GetFPID().GetLibItemName())
        lcsc = ""
        if hasattr(fp, "GetFieldByName"):
            fld = fp.GetFieldByName("LCSC") or fp.GetFieldByName("JLCPCB")
            if fld:
                lcsc = fld.GetText().strip()
        key = (val, fp_name, lcsc)
        groups.setdefault(key, []).append(ref)
    lines = ["Comment,Designator,Footprint,LCSC"]
    for (val, fp_name, lcsc), refs in sorted(groups.items()):
        lines.append(f'"{val}","{" ".join(sorted(refs))}","{fp_name}","{lcsc}"')
    return "\n".join(lines)


def audit_with_bomguard(csv_text: str, boards: int = 5) -> dict:
    payload = json.dumps({"csv": csv_text, "boards": boards}).encode("utf-8")
    req = urllib.request.Request(
        AUDIT_API,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "KiCad-BOMGuard-Plugin/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


if pcbnew is not None:
    class BOMGuardKiCadPlugin(pcbnew.ActionPlugin):
        def defaults(self) -> None:
            self.name = "BOMGuard JLCPCB Live Audit"
            self.category = "Manufacturing"
            self.description = "Verify live JLCPCB SMT stock, SMD footprints, MLCC DC-Bias, and Basic-part savings"
            self.show_toolbar_button = True

        def Run(self) -> None:
            import wx
            board = pcbnew.GetBoard()
            csv_text = export_board_bom_csv(board)
            data = audit_with_bomguard(csv_text, 5)
            s = data["summary"]
            msg = (
                f"BOMGuard Live Audit ({s['total_lines']} lines x 5 boards)\n"
                f"Extended Parts (+$3 fee): {s['extended_parts']}\n"
                f"Shortages / Out-of-Stock: {s['shortages']}\n"
                f"Footprint Mismatches: {s['pkg_mismatches']}\n"
                f"Basic Swaps Found: {s['swappable_to_basic']} (Est. Savings: ${s['est_savings_usd']} USD)\n\n"
                f"Unlock optimized JLCPCB CSV:\nhttps://bomguard-pcba.up.railway.app"
            )
            wx.MessageBox(msg, "BOMGuard PCBA Audit", wx.OK | wx.ICON_INFORMATION)

    BOMGuardKiCadPlugin().register()
