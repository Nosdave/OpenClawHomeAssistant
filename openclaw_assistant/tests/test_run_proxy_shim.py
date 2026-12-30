"""run.sh hands the proxy shim the image's global node_modules (where undici is), not the npm prefix it exports."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

RUN_SH = Path(__file__).resolve().parent.parent / "run.sh"


class ProxyShimRootTests(unittest.TestCase):
    def line(self):
        lines = [l for l in RUN_SH.read_text().splitlines() if l.startswith("OPENCLAW_GLOBAL_NODE_MODULES=")]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_root_is_asked_without_the_exported_prefix(self):
        text = RUN_SH.read_text()
        self.assertLess(text.index('export npm_config_prefix="/usr/local"'), text.index(self.line()))
        self.assertIn("env -u npm_config_prefix HOME=/root npm root -g", self.line())

    def test_line_ignores_an_exported_prefix(self):
        """A fake npm that prints its prefix: with npm_config_prefix exported the shim root must not follow it."""
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "npm"
            fake.write_text('#!/bin/sh\n[ "$1 $2" = "root -g" ] || exit 2\n'
                            'echo "${npm_config_prefix:-/usr}/lib/node_modules"\n')
            fake.chmod(0o755)
            cmd = 'export npm_config_prefix=/usr/local\n' + self.line() + '\nprintf %s "$OPENCLAW_GLOBAL_NODE_MODULES"'
            env = dict(os.environ, PATH=f"{tmp}:{os.environ.get('PATH', '/usr/bin:/bin')}")
            out = subprocess.run(["bash", "-c", cmd], env=env, capture_output=True, text=True, check=True).stdout
            self.assertEqual(out, "/usr/lib/node_modules")


if __name__ == "__main__":
    unittest.main()
