import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from negociete.lasergrbl_viewer import LaserGRBLViewer
from negociete.operator_review import inspect_manifest, write_once
import test_operator_review as review


class ViewerTests(unittest.TestCase):
    def setUp(self):
        fixture = review.OperatorReviewTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.ws = fixture.ws
        self.manifest = fixture.make()
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.desktop = Path(sandbox.name)
        self.exe = self.desktop / "LaserGRBL.exe"
        self.exe.touch()
        settings = self.desktop / "review.json"
        settings.write_bytes(fixture.local.read_bytes())
        self.env = {
            "NEGOCIETE_LASERGRBL_EXE": str(self.exe),
            "NEGOCIETE_LASERGRBL_REVIEW_CONFIG": str(settings),
            "NEGOCIETE_WINE_BIN": str(self.desktop),
            "DISPLAY": ":99",
        }
        job, _, _, self.data = inspect_manifest(self.ws, self.manifest, review.E, review.START)
        self.job = job

    def export(self):
        return write_once(self.ws.root / "operator", self.job, self.data)[0]

    def test_default_refuses_without_starting_program(self):
        with patch.dict(os.environ, {}, clear=True), patch("subprocess.Popen") as popen:
            response = LaserGRBLViewer(self.ws).request(self.manifest)
        self.assertFalse(response["available"])
        popen.assert_not_called()

    def test_native_argv_has_only_filename_as_argument(self):
        with patch("sys.platform","win32"):
            self.assertEqual(LaserGRBLViewer(self.ws).command(self.exe, Path("with space.nc")),
                             ([str(self.exe), "with space.nc"], None))

    @unittest.skipUnless(os.name == "posix", "requiere entorno POSIX de prueba")
    def test_rejects_missing_or_tampered_files_and_arbitrary_paths(self):
        with patch.dict(os.environ, self.env), patch("sys.platform","linux"), patch("subprocess.Popen") as popen:
            viewer = LaserGRBLViewer(self.ws)
            no_file = viewer.request(self.manifest)
            self.assertFalse(no_file["launch_requested"])
            self.assertIn("exporta", no_file["reason"])
            with self.assertRaises(ValueError):
                viewer.request("../" + self.manifest)
            dest = self.export()
            dest.write_bytes(b"edited")
            with self.assertRaisesRegex(ValueError, "no coincide"):
                viewer.request(self.manifest)
            dest.unlink()
            target = self.desktop / "other.nc"
            target.write_bytes(self.data)
            dest.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "enlaces"):
                viewer.request(self.manifest)
            popen.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "requiere entorno POSIX de prueba")
    def test_wine_arguments_redirect_stdio_and_block_duplicate(self):
        nc = self.export()
        wine = self.desktop / "wine"
        winepath = self.desktop / "winepath"
        wine.touch()
        winepath.touch()
        response_mock = Mock(stdout=f"Z:\\Work Space\\{nc.name}\n")
        with (patch.dict(os.environ, self.env), patch("sys.platform","linux"),
              patch("subprocess.run", return_value=response_mock) as convert,
              patch("subprocess.Popen") as popen):
            popen.return_value.poll.return_value = None
            viewer = LaserGRBLViewer(self.ws)
            response = viewer.request(self.manifest)
            self.assertTrue(response["launch_requested"])
            self.assertIsNone(response["file_loaded"])
            self.assertFalse(response["physical_execution"])
            self.assertFalse(viewer.request(self.manifest)["launch_requested"])
            popen.assert_called_once()
            self.assertEqual(convert.call_args.args[0], [str(winepath), "-w", str(nc)])
            self.assertEqual(popen.call_args.args[0], [str(wine), str(self.exe), response_mock.stdout.strip()])
            self.assertFalse(popen.call_args.kwargs["shell"])
            self.assertEqual(popen.call_args.kwargs["stdout"], subprocess.DEVNULL)

    @unittest.skipUnless(os.name == "posix", "requiere entorno POSIX de prueba")
    def test_malformed_wine_mapping_does_not_launch(self):
        self.export()
        (self.desktop / "wine").touch()
        (self.desktop / "winepath").touch()
        with (patch.dict(os.environ, self.env), patch("sys.platform","linux"),
              patch("subprocess.run", return_value=Mock(stdout="Z:\\a.nc\nZ:\\b.nc\n")),
              patch("subprocess.Popen") as popen):
            with self.assertRaisesRegex(ValueError, "no válida"):
                LaserGRBLViewer(self.ws).request(self.manifest)
            popen.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "requiere ejecutables de prueba POSIX")
    def test_stdio_launch_with_stub_wine(self):
        import sys
        import anyio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        nc = self.export()
        fixtures = {
            "winepath": '#!/bin/sh\nprintf "%s\\n" "Z:\\\\Review Space\\\\' + nc.name + '"\n',
            "wine": '#!/bin/sh\nprintf "%s\\n" "$@" > launch.tmp\nmv launch.tmp launch.txt\necho not-json-rpc\n',
        }
        for name, script in fixtures.items():
            dest = self.desktop / name
            dest.write_text(script)
            dest.chmod(0o700)

        async def verify():
            env = {**os.environ, **self.env, "NEGOCIETE_WORKSPACE": str(self.ws.root)}
            params = StdioServerParameters(command=sys.executable, args=["-m", "negociete.server"], env=env)
            with anyio.fail_after(10):
                async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as session:
                    await session.initialize()
                    result = await session.call_tool("open_job_in_lasergrbl", {"manifest_name": self.manifest})
                    self.assertFalse(result.isError, result)
                    output = result.structuredContent or json.loads(result.content[0].text)
                    self.assertTrue(output["launch_requested"], output)
                    self.assertIsNone(output["file_loaded"])
                    receipt = self.desktop / "launch.txt"
                    while not receipt.exists():
                        await anyio.sleep(0.02)
                    self.assertEqual(receipt.read_text().splitlines(),
                                     [str(self.exe), f"Z:\\Review Space\\{nc.name}"])
                    info = await session.call_tool("get_system_info", {})
                    output = info.structuredContent or json.loads(info.content[0].text)
                    self.assertFalse(output["hardware_access"])
                    self.assertEqual(output["server_version"], "0.3.0")

        anyio.run(verify)
