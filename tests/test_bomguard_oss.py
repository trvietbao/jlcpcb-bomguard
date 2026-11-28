import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bomguard_cli
from kicad_plugin import bomguard_action


class FakeFPID:
    def __init__(self, name: str):
        self._name = name

    def GetLibItemName(self) -> str:
        return self._name


class FakePos:
    def __init__(self, x_mm: float, y_mm: float):
        self.x = int(x_mm * 1_000_000)
        self.y = int(y_mm * 1_000_000)


class FakeField:
    def __init__(self, txt: str):
        self._txt = txt

    def GetText(self) -> str:
        return self._txt


class FakeFootprint:
    def __init__(self, ref: str, val: str, fp_name: str, props: dict[str, str], x: float, y: float, layer: str, rot: float, dnp: bool = False):
        self._ref, self._val, self._fp = ref, val, fp_name
        self._props, self._pos, self._layer, self._rot, self._dnp = props, FakePos(x, y), layer, rot, dnp

    def GetReference(self) -> str:
        return self._ref

    def GetValue(self) -> str:
        return self._val

    def GetFPID(self) -> FakeFPID:
        return FakeFPID(self._fp)

    def GetProperties(self) -> dict[str, str]:
        return self._props

    def GetPosition(self) -> FakePos:
        return self._pos

    def GetLayerName(self) -> str:
        return self._layer

    def GetOrientationDegrees(self) -> float:
        return self._rot

    def IsDNP(self) -> bool:
        return self._dnp


class FakeBoard:
    def __init__(self, footprints, path: str = ""):
        self._fps = footprints
        self._path = path

    def GetFootprints(self):
        return self._fps

    def GetFileName(self) -> str:
        return self._path


class TestBOMGuardOSS(unittest.TestCase):
    def test_kicad_export_skips_dnp_and_reads_properties(self) -> None:
        fps = [
            FakeFootprint("U1", "AMS1117-3.3", "SOT-223", {"LCSC": "C6186"}, 12.5, 10.0, "F.Cu", 0),
            FakeFootprint("R9", "0R", "R_0603", {"LCSC": "C21189"}, 5.0, 4.0, "B.Cu", 90, dnp=True),
        ]
        board = FakeBoard(fps)
        bom = bomguard_action.export_board_bom_csv(board)
        cpl = bomguard_action.export_board_cpl_csv(board)
        self.assertIn("C6186", bom)
        self.assertNotIn("R9", bom)
        self.assertIn('"U1","SOT-223","12.5","10.0","Top","0"', cpl)
        self.assertNotIn("R9", cpl)

    def test_save_fixed_cpl_beside_board(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pcb = Path(tmp) / "sensor.kicad_pcb"
            pcb.write_text("(kicad_pcb)", encoding="utf-8")
            out = bomguard_action.save_fixed_cpl_beside_board(FakeBoard([], str(pcb)), "Designator,Mid X,Mid Y,Layer,Rotation\n")
            self.assertTrue(Path(out).exists())

    def test_cli_step_summary_and_checkout_url(self) -> None:
        mock_bom = {
            "order": {"id": "AABBCCDD", "client_token": "tok123"},
            "summary": {"total_lines": 1, "boards": 5, "extended_parts": 1, "shortages": 0, "pkg_mismatches": 0, "swappable_to_basic": 1, "est_savings_usd": 3, "est_savings_vnd": 76500},
            "rows": [{"designator": "R1", "value": "10k", "pkg": "0603", "current_lcsc": "C2074209", "stock": 5000, "status": "EXTENDED_FEE", "alt_hint": "C25***"}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            bom_p = Path(tmp) / "bom.csv"
            sum_p = Path(tmp) / "summary.md"
            bom_p.write_text("Comment,Designator,Footprint,LCSC\n10k,R1,R_0603,C2074209\n", encoding="utf-8")
            with patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(sum_p)}), patch.object(bomguard_cli, "request_json", return_value=mock_bom):
                shortages = bomguard_cli.run_cli_audit(bom_p, 5, None, False)
            self.assertEqual(shortages, 0)
            summary_txt = sum_p.read_text(encoding="utf-8")
            self.assertIn("https://bomguard-pcba.up.railway.app/?id=AABBCCDD&token=tok123", summary_txt)


if __name__ == "__main__":
    unittest.main()
