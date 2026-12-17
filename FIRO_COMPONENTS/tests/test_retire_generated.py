"""Only retire standard, complete POR registrations."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install_progressive_wat as wat


def registrations(name):
    blocks = []
    for i, path in enumerate(wat.FILES[:-1]):
        label = name if i == 0 else f"{name}-{wat.PERIOD}"
        target = path.replace(wat.TEMPLATE, name)
        blocks.append(f"ManagerBegin\nName={label}\nFile={target}\nClass=Wat{i}\nManagerEnd\n")
    return "".join(blocks).replace("\n", "\r\n").encode()


class RetirementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "scripts/alt_config/WAT/PGFIRO_C.txt"
        self.config.parent.mkdir(parents=True)
        self.config.write_text('firoActive: true\nfiroSpaceConfigCSV: "scripts/externalRules/FIRO_SPACEConfig_Progressive_C.csv"\n')
        self.keep = b"".join(registrations(name) for name in
                             (wat.TEMPLATE, "FIRO_Base", "NOFIRO", "PGFIRO_C_copy", "PGFIRO_B", "FXFIRO_A"))
        self.old = registrations("PGFIRO_C")

    def test_exact_match_only(self):
        result, retired = wat.retire_generated(self.root, self.keep + self.old)
        self.assertEqual(retired, ["PGFIRO_C"])
        self.assertEqual(result.rstrip(), self.keep.rstrip())
        self.assertTrue(self.config.exists())

    def test_equivalent_format_and_changed_settings(self):
        text = ('# Original WAT settings\n\n'
                'firoSpaceConfigCSV: scripts/externalRules/FIRO_SPACEConfig_Progressive_C.csv\n'
                'firoActive:   true  \n')
        self.config.write_text(text, encoding="utf-8-sig")
        self.assertEqual(wat.retire_generated(self.root, self.keep + self.old)[1], ["PGFIRO_C"])
        for change in (text + "firoActive: true", text + "firoPreRelease: false",
                       text.replace("_C.csv", "_A.csv"), text.replace("true", "false")):
            self.config.write_text(change)
            with self.assertRaises(ValueError):
                wat.retire_generated(self.root, self.keep + self.old)

    def test_standard_withdrawal_only(self):
        for family in ("Progressive", "OptimizedShares"):
            original = ('firoActive: true\n'
                        f'firoSpaceConfigCSV: "scripts/externalRules/FIRO_SPACEConfig_{family}_C.csv"\n')
            line = 'withdrawalConfigCSV: "scripts/externalRules/WithdrawalConfig.csv"\n'
            self.config.write_text(original + line)
            wat.verify_generated_override(self.config, family, "C")
            for invalid in (line + line, line.replace("Config.csv", "ConfigNone.csv")):
                self.config.write_text(original + invalid)
                with self.assertRaises(ValueError):
                    wat.verify_generated_override(self.config, family, "C")

    def test_ambiguous_or_custom(self):
        for data in (self.old + self.old, self.old.split(b"ManagerEnd")[0] + b"ManagerEnd\r\n",
                     self.old + self.old.replace(wat.PERIOD.encode(), b"WY_2015").split(b"ManagerEnd\r\n", 1)[1]):
            with self.assertRaises(ValueError):
                wat.retire_generated(self.root, self.keep + data)
        self.config.write_text("firoActive: false")
        with self.assertRaises(ValueError):
            wat.retire_generated(self.root, self.keep + self.old)
