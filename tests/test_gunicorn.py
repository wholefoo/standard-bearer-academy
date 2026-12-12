"""Run separately with python -m unittest discover -s tests -p test_gunicorn.py -v."""
from contextlib import suppress
from http.client import HTTPConnection
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import tomllib
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
COURSE = "/course/grade1/math"
LESSON = "/lesson/grade1/math/counting_review"


class UnixHTTPConnection(HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def stop_server(server):
    try:
        server.terminate()
        server.wait(timeout=5)
    finally:
        # Also handle an exited master that left workers behind.
        with suppress(ProcessLookupError):
            os.killpg(server.pid, signal.SIGKILL)
        server.wait(timeout=5)


class GunicornTest(unittest.TestCase):
    def get(self, path, content_type="text/html"):
        client = UnixHTTPConnection("academy.test", timeout=10)
        client.socket_path = str(self.directory / "server.sock")
        try:
            client.request("GET", path)
            with client.getresponse() as response:
                self.assertEqual(response.status, 200, path)
                self.assertEqual(response.headers.get_content_type(), content_type, path)
                return response.read().decode()
        finally:
            client.close()

    def test_deployment(self):
        command = tomllib.loads((ROOT / ".replit").read_text())["deployment"]["run"]
        self.assertEqual(command, [
            "gunicorn", "--bind=0.0.0.0:5000", "--timeout", "120", "--workers", "2", "app:app"
        ])
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        command[1] = f"--bind=unix:{self.directory}/server.sock"
        # Gunicorn logs "Booting worker" *before* importing app:app.
        config = self.directory / "probe.py"
        config.write_text(
            "from pathlib import Path\n"
            "def post_worker_init(worker):\n"
            "    Path(__file__).with_name(f'ready-{worker.pid}').touch()\n"
        )
        command[1:1] = ["--config", str(config)]
        log = self.directory / "gunicorn.log"
        # Don't pass database settings: app import otherwise initializes project tables.
        with log.open("w") as output:
            server = subprocess.Popen(
                command, cwd=ROOT,
                env={k: os.environ[k] for k in ("PATH", "PYTHONPATH", "PYTHONUSERBASE") if k in os.environ},
                stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
            )
        self.addCleanup(stop_server, server)
        try:
            deadline = time.monotonic() + 20
            while len(list(self.directory.glob("ready-*"))) < 2:
                self.assertIsNone(server.poll(), "Gunicorn exited during startup")
                self.assertLess(time.monotonic(), deadline, "Two workers did not initialize")
                time.sleep(0.05)

            self.assertIn("Raising the Next Generation in Truth", self.get("/"))
            self.assertIn(f'href="{LESSON}"', self.get(COURSE))
            self.assertIn("God made a world full of things we can count!", self.get(LESSON))
            sitemap = ET.fromstring(self.get("/sitemap.xml", "application/xml"))
            ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            self.assertEqual(sitemap.tag, ns + "urlset")
            locations = {loc.text for loc in sitemap.findall(f"{ns}url/{ns}loc")}
            for path in ("/", COURSE, LESSON):
                self.assertIn("http://academy.test" + path, locations)

            self.assertIsNone(server.poll(), "Gunicorn exited during requests")
            workers = list(self.directory.glob("ready-*"))
            self.assertEqual(len(workers), 2, "Unexpected worker restart")
            for worker in workers:
                os.kill(int(worker.name.removeprefix("ready-")), 0)
        except Exception as error:
            error.add_note(log.read_text(errors="replace")[-4000:])
            raise
