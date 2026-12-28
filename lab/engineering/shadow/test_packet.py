"""Offline shadow → standalone Studio. Only invented records, including the mock grants."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.shadow import evaluate, load, packet, synthetic

ROOT = Path(__file__).resolve().parents[2]

# Exercise the built page's file input, Web Crypto check, schema validation and rendering.
STUDIO = r"""
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const {Window} = await import(process.argv[1]);
const window = new Window();
const document = window.document;
const html = readFileSync('Studio.html', 'utf8');
const script = html.match(/<script>([^]*?)<\/script>/)[1];
document.write(html.replace(/<script>[^]*?<\/script>/, '').replace(/<style>[^]*?<\/style>/g, ''));
new Function('document', script)(document);
const get = id => document.getElementById(id);
for (const [file, pin, known, status] of JSON.parse(readFileSync(0, 'utf8'))) {
  get('open').click();
  const item = new window.File([readFileSync(file)], file, {type:'application/json'});
  Object.defineProperty(get('file'), 'files', {configurable:true, value:[item]});
  get('pin').value = '0'.repeat(64);
  await get('load').onclick();
  assert.match(get('error').textContent, /Pin mismatch/);
  get('pin').value = pin;
  await get('load').onclick();
  assert.equal(get('error').textContent, '');
  assert.equal(get('kind').textContent, 'Local · pin matched');
  assert.equal(get('source').lastElementChild.textContent, pin);
  assert.equal(get('later').textContent, 'T' + known);
  assert.equal(get('current').firstElementChild.textContent.toLowerCase(), status);
}
"""


class PacketTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "export"
        self.out = self.root / "private.json"
        synthetic.write(self.source)

    def invoke(self, key: str, path: Path) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", io.StringIO(key)):
            code = packet.main([str(self.source), "--out", str(path)])
        return code, out.getvalue(), err.getvalue()

    def test_terminal_parity_and_withholding(self) -> None:
        export = load(self.source)
        report = evaluate(export)
        saved = json.loads((ROOT / "reports/shadow-126/aggregate.json").read_bytes())
        self.assertEqual(report.aggregate["method_sha256"], saved["method_sha256"])
        opened = 0
        for case, result in zip(export.cases, report.cases):
            path = self.root / f"{opened}.json"
            code, stdout, stderr = self.invoke(case.case_id, path)
            if result.intake != "evaluated":
                self.assertEqual((code, stdout, path.exists()), (2, "", False))
                self.assertNotIn(case.case_id, stderr)
                continue
            self.assertEqual((code, stderr), (0, ""))
            data = path.read_bytes()
            self.assertEqual(stdout, hashlib.sha256(data).hexdigest() + "\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for value in (case.case_id, case.order_id, case.refund_id, "reviewer_a"):
                self.assertNotIn(value.encode(), data)
            view = json.loads(data)
            self.assertEqual(view["format"], "vitryc-playback-1")
            last = view["frames"][-1]
            self.assertEqual((last["known"], last["status"]), (case.known_at, result.vitryc))
            self.assertTrue(all(f["known"] <= case.known_at for f in view["frames"]))
            opened += 1
        self.assertEqual((opened, len(report.cases) - opened), (60, 6))

    def test_built_studio_import(self) -> None:
        modules = os.environ.get("HAPPY_DOM_MODULES")
        if not modules:
            self.skipTest("set HAPPY_DOM_MODULES and put tsc and node on PATH")
        library = (Path(modules) / "happy-dom/lib/index.js").resolve().as_uri()
        subprocess.run(
            [sys.executable, "-B", "-m", "showcase.studio.build", self.root / "Studio.html"],
            cwd=ROOT,
            check=True,
            timeout=60,
        )
        export = load(self.source)
        rows = []
        for case, result in zip(export.cases, evaluate(export).cases):
            if result.vitryc is not None:
                path = self.root / f"{len(rows)}.json"
                code, pin, err = self.invoke(case.case_id, path)
                self.assertEqual(code, 0, err)
                rows.append((path.name, pin.strip(), case.known_at, result.vitryc))
        self.assertEqual(len(rows), 60)
        subprocess.run(
            ["node", "--input-type=module", "-e", STUDIO, library],
            input=json.dumps(rows),
            text=True,
            cwd=self.root,
            check=True,
            timeout=60,
        )

    def test_private_destinations_and_errors(self) -> None:
        repo = self.root / "repo"
        repo.mkdir()
        (repo / ".git").touch()  # Git worktree
        link = self.root / "link"
        link.symlink_to(repo)
        for out in (
            self.source / ".hidden",
            repo / "secret",
            link / "secret",
            self.root / "no" / "secret",
        ):
            code, stdout, err = self.invoke("case-001", out)
            self.assertEqual((code, stdout, out.exists()), (2, "", False))
            self.assertNotIn("secret", err)
        code, stdout, err = self.invoke("secret", self.out)
        self.assertEqual((code, stdout, self.out.exists()), (2, "", False))
        self.assertNotIn("secret", err)
        self.out.write_bytes(b"unchanged")
        self.assertEqual(self.invoke("case-001", self.out)[0], 2)
        self.assertEqual(self.out.read_bytes(), b"unchanged")

    def test_rejects_linked_inputs_and_redacts_argument_errors(self) -> None:
        path = self.source / "refunds.csv"
        target = path.rename(self.root / "secret")
        path.symlink_to(target)
        code, stdout, err = self.invoke("case-001", self.out)
        self.assertEqual((code, stdout, self.out.exists()), (2, "", False))
        self.assertNotIn("secret", err)
        messages = io.StringIO()
        with redirect_stdout(messages), redirect_stderr(messages):
            self.assertEqual(packet.main(["folder", "--out", "file", "--secret"]), 2)
        self.assertNotIn("secret", messages.getvalue())

    def test_authorization_and_git(self) -> None:
        path = self.source / "manifest.json"
        doc = json.loads(path.read_bytes())
        doc["evidence"] = "authorized_export"
        doc["authorization"] = dict(
            reference="secret", purpose="offline_shadow_evaluation", expires_on="2000-01-01"
        )
        path.write_text(json.dumps(doc))
        code, stdout, err = self.invoke("case-001", self.out)
        self.assertEqual((code, stdout, self.out.exists()), (2, "", False))
        self.assertNotIn("secret", err)
        doc["authorization"]["expires_on"] = "9999-01-01"
        path.write_text(json.dumps(doc))
        (self.source / ".git").mkdir()
        self.assertEqual(self.invoke("case-001", self.out)[0], 2)
        (self.source / ".git").rmdir()
        self.assertEqual(self.invoke("case-001", self.out)[0], 0)
        self.assertNotIn(b"secret", self.out.read_bytes())

    def test_no_future_evidence(self) -> None:
        # The approval correction comes after case-008's cutoff. Changing it cannot
        # change even the pin. The later case on that order should see the change.
        path = self.source / "refunds.csv"
        late = self.root / "late.json"
        self.assertEqual(self.invoke("case-008", self.out)[0], 0)
        self.assertEqual(self.invoke("case-009", late)[0], 0)
        path.write_text(path.read_text().replace(",yes,", ",no,"))
        early2, late2 = self.root / "early2", self.root / "late2"
        self.assertEqual(self.invoke("case-008", early2)[0], 0)
        self.assertEqual(self.invoke("case-009", late2)[0], 0)
        self.assertEqual(self.out.read_bytes(), early2.read_bytes())
        self.assertNotEqual(late.read_bytes(), late2.read_bytes())
        cases = self.source / "cases.csv"
        first = load(self.source).cases[0]
        cases.write_text(cases.read_text().replace(str(first.known_at), "0", 1))
        unseen = self.root / "unseen"
        self.assertEqual(self.invoke(first.case_id, unseen)[0], 2)
        self.assertFalse(unseen.exists())
