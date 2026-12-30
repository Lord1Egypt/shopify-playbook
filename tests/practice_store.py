"""The practice store for tests: the commands as an agent types them, on a folder of the test's own."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from playbook import __main__ as cli
from playbook.ops import practice


@unittest.skipUnless(shutil.which("openssl"), "no openssl")
class Store(unittest.TestCase):
    seed, days, lang = 5, 6, "en"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        for p in (mock.patch.dict(os.environ, {"PRACTICE": "1", "OWNER_LANG": self.lang}), mock.patch.object(cli, "STATE", self.state), mock.patch.object(cli, "_PRACTICE", None)):
            p.start()
            self.addCleanup(p.stop)
        self.p = practice.Practice(self.state / "practice")
        self.p.new(self.seed)
        self.p.next(self.days)
        self.dir = self.p.dir

    def again(self):
        """The same store from its first day, for the next case of a loop."""
        shutil.rmtree(self.dir)
        os.environ["OWNER_LANG"] = self.lang
        self.p.new(self.seed)
        self.p.next(self.days)

    @contextlib.contextmanager
    def world(self):
        """The made-up store, open for a change behind the commands' back."""
        p = practice.Practice(self.dir)
        yield p
        p.save()

    def on(self):
        return sorted(k for k, a in practice.Practice(self.dir).w["ads"].items() if a["active"])

    def env(self, line):
        with open(self.dir / "practice.env", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def ops(self, *words):
        """Output, and the message of a command that ends in an error."""
        cli.STATE, cli._PRACTICE = self.state, None
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                cli.main(["ops", *words])
        except SystemExit as exc:
            out.write(str(exc.code if exc.code not in (None, 0, 1) else ""))
        return out.getvalue()

    def day(self, mode="write"):
        """(the owner's part, the part for the model) of `ops day`."""
        owner, _, mine = self.ops("day", mode).partition("--- for you")
        return owner, mine

    def signed(self, *words):
        """The command, the owner's signature, the command again."""
        out = self.ops(*words)
        self.assertIn("page: ", out)
        self.ops("accept", practice.Practice(self.dir).owner_signs(out.split("page: ")[1].split()[0]))
        return self.ops(*words)

    def files(self):
        return {f.relative_to(self.dir): f.read_bytes() for f in self.dir.rglob("*") if f.is_file()}
