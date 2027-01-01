import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import common


class InventoryTests(unittest.TestCase):
    def load(self, contents):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices.yaml"
            path.write_text(contents, encoding="utf-8")
            return common.load_inventory(path)

    def test_example_inventory(self):
        devices = common.load_inventory("inventory/devices.example.yaml")
        self.assertEqual(len(devices), 4)

    def test_defaults(self):
        devices = self.load("devices: [{name: R1, host: localhost, device_type: cisco_ios}]")
        self.assertEqual(devices[0]["port"], 22)

    def test_invalid_inventory(self):
        for contents in ("[]", "devices: [null]", "devices: []", "devices: [", "devices: [{name: R1}]",
                         "devices: [{name: R1, host: localhost, device_type: cisco_ios, port: true}]",
                         "devices: [{name: R1, host: localhost, device_type: cisco_ios, port: 65536}]",
                         "devices: [{name: R1, host: localhost, device_type: cisco_ios, ping_targets: [invalid]}]",
                         "devices: [{name: R1, host: localhost, device_type: cisco_ios, ping_targets: invalid}]"):
            with self.subTest(contents=contents), self.assertRaises(common.LabError):
                self.load(contents)

    def test_backup_collision(self):
        with self.assertRaises(common.LabError):
            self.load("devices: [{name: 'R/1', host: localhost, device_type: cisco_ios}, {name: R_1, host: localhost, device_type: cisco_ios}]")

    def test_missing_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(common.LabError):
                common.connection_params({"name": "r1", "host": "localhost", "device_type": "cisco_ios"})

    def test_connection_parameters(self):
        with patch.dict(os.environ, {"NET_USERNAME": "test-user", "NET_PASSWORD": "test-only", "NET_SECRET": "test-only-enable"}, clear=True):
            device = {"name": "R1", "host": "localhost", "device_type": "cisco_ios", "port": 2222}
            with patch.object(common, "ConnectHandler") as handler:
                self.assertIs(common.connect(device), handler.return_value)
                self.assertEqual(handler.call_args.kwargs["port"], 2222)
                handler.return_value.enable.assert_called_once()


if __name__ == "__main__":
    unittest.main()
