"""Small offline fixtures only: never scan/package the production repository here."""
from contextlib import redirect_stderr, redirect_stdout
import fcntl
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile
import zlib

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package_report_evidence.py"
SPEC = importlib.util.spec_from_file_location("evidence_package_script", SCRIPT)
evidence = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = evidence
SPEC.loader.exec_module(evidence)


class EvidencePackageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "repository"
        self.review = self.base / "review"
        self.root.mkdir()
        self.review.mkdir()
        self.report = self.base / "original report.zip"
        with zipfile.ZipFile(self.report, "w") as archive:
            archive.writestr("report.txt", "Original user report, unchanged.\n")
        self.readme = self.base / "review-guide.md"
        self.readme.write_text("# Review evidence\nFixture instructions, not scientific claims.\n")
        self.output = self.base / "evidence.zip"
        (self.root / "main.py").write_text("print('fixture')\n")
        (self.review / "extracted.txt").write_text("Extracted report fixture.\n")

    def package(self, **kwargs):
        return evidence.package_evidence(self.root, self.report, self.review,
                                         kwargs.pop("output", self.output), self.readme, **kwargs)

    def file(self, relative, content=b"fixture"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def campaign(self, status):
        return self.file("output/study/campaigns/campaign-a/campaign.json",
                         json.dumps({"id": "campaign-a", "status": status}).encode())

    def db(self, status="completed", wal=False):
        path = self.root / "output/study/experiments.sqlite3"
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        if wal:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.executescript("CREATE TABLE experiments(id TEXT,status TEXT); CREATE TABLE data(value TEXT);")
        connection.execute("INSERT INTO experiments VALUES('exp-a',?)", (status,))
        connection.execute("INSERT INTO data VALUES('committed')")
        connection.commit()
        return path, connection

    def test_roundtrip_manifest_hashes_original_report_results_build_and_readme(self):
        self.file("output/study/result.json", b'{"status":"completed","race_time_s":123}')
        self.file("frontend/dist/assets/app.js", b"console.log('built frontend');")
        self.file("data/tracks/cache/monza.json", b'{"geometry":"primary offline cache"}')
        manifest = self.package()
        checked = evidence.verify_package(self.output)
        self.assertEqual(manifest, checked)
        self.assertEqual(sum(manifest["secret_scan"]["pattern_counts"].values()), 0)
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.testzip(), None)
            self.assertEqual(archive.read("report/original/original report.zip"), self.report.read_bytes())
            self.assertEqual(archive.read("README_EVIDENCE.md"), self.readme.read_bytes())
            for name in ("repository/output/study/result.json", "repository/frontend/dist/assets/app.js",
                         "repository/data/tracks/cache/monza.json", "report/review/extracted.txt"):
                self.assertIn(name, archive.namelist())
            for record in manifest["files"]:
                data = archive.read(record["path"])
                self.assertEqual(record["size_bytes"], len(data))
                self.assertEqual(record["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(archive.getinfo(record["path"]).date_time, evidence.FIXED_TIME)

    def test_byte_reproducibility_and_sorted_fixed_members(self):
        self.file("z-last.txt", b"last")
        self.file("a-first.txt", b"first")
        self.package()
        second = self.base / "second.zip"
        self.package(output=second)
        self.assertEqual(self.output.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(self.output) as archive:
            names = archive.namelist()[:-1]
            self.assertEqual(names, sorted(names))

    def test_excludes_environment_caches_and_credentials_not_output(self):
        excluded = [".venv/bin/python", "output/wheel-env/bin/python", "deep/custom-env/pyvenv.cfg",
                    "deep/custom-env/lib/tool.py", "frontend/node_modules/lib/index.js", ".pytest_cache/a",
                    "__pycache__/m.pyc", "runtime.env", ".env.local", "credentials.json", "user.pem"]
        for name in excluded:
            self.file(name)
        self.file("output/result.json", b"{}")
        manifest = self.package()
        with zipfile.ZipFile(self.output) as archive:
            names = set(archive.namelist())
            self.assertIn("repository/output/result.json", names)
            for name in excluded:
                self.assertNotIn("repository/" + name, names)
        reasons = {item["reason"] for item in manifest["exclusions"]}
        self.assertIn("credential_or_environment_filename", reasons)
        self.assertIn("detected_python_or_conda_environment", reasons)
        self.assertIn("rebuildable_dependency_environment_or_cache", reasons)

    def test_symlink_is_omitted_and_never_followed(self):
        outside = self.base / "outside.bin"
        outside.write_bytes(b"not evidence")
        (self.root / "leak-link").symlink_to(outside)
        manifest = self.package()
        self.assertIn({"path": "repository/leak-link", "reason": "symlink_not_followed", "directory": False}, manifest["exclusions"])
        with zipfile.ZipFile(self.output) as archive:
            self.assertNotIn("repository/leak-link", archive.namelist())

    def test_output_inside_source_or_review_and_existing_output_rejected(self):
        for output in (self.root / "self.zip", self.review / "self.zip"):
            with self.assertRaisesRegex(evidence.EvidenceError, "outside"):
                self.package(output=output)
        self.output.write_bytes(b"do not replace")
        with self.assertRaises(FileExistsError):
            self.package()
        self.assertEqual(self.output.read_bytes(), b"do not replace")

    def test_nonterminal_campaign_rejected_no_output(self):
        for status in ("running", "queued", "unknown"):
            self.campaign(status)
            with self.assertRaisesRegex(evidence.EvidenceError, "Non-terminal campaign records: 1"):
                self.package()
            self.assertFalse(self.output.exists())

    def test_terminal_failure_is_preserved_not_silently_removed(self):
        self.campaign("failed")
        self.package()
        with zipfile.ZipFile(self.output) as archive:
            record = json.loads(archive.read("repository/output/study/campaigns/campaign-a/campaign.json"))
        self.assertEqual(record["status"], "failed")

    def test_active_coordinator_lock_rejected(self):
        path = self.file("output/study/.campaign.lock", b"")
        with path.open("a+b") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(evidence.EvidenceError, "Active coordinator lock"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_active_experiment_db_rejected(self):
        _, connection = self.db("running")
        connection.close()
        with self.assertRaisesRegex(evidence.EvidenceError, "Active experiment records: 1"):
            self.package()

    def test_sqlite_online_backup_includes_committed_wal_and_omits_sidecars(self):
        path, connection = self.db(wal=True)
        self.addCleanup(connection.close)
        self.assertTrue(path.with_name(path.name + "-wal").is_file())
        manifest = self.package()
        indexed = {record["path"]: record for record in manifest["files"]}
        name = "repository/output/study/experiments.sqlite3"
        self.assertEqual(indexed[name]["transformation"], "sqlite_online_backup")
        restored = self.base / "restored.sqlite3"
        with zipfile.ZipFile(self.output) as archive:
            restored.write_bytes(archive.read(name))
            self.assertFalse(any(member.endswith(("-wal", "-shm")) for member in archive.namelist()))
        with sqlite3.connect(restored) as snapshot:
            self.assertEqual(snapshot.execute("SELECT value FROM data").fetchall(), [("committed",)])
            self.assertEqual(snapshot.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_secret_values_blocked_without_echoing_in_cli(self):
        fake = ("gh" + "p_" + "A" * 36).encode()
        self.file("notes.txt", b"do not share " + fake)
        stderr, stdout = io.StringIO(), io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(stdout):
            code = evidence.main(["--root", str(self.root), "--report", str(self.report), "--review-dir", str(self.review),
                                  "--output", str(self.output), "--readme", str(self.readme)])
        self.assertEqual(code, 2)
        self.assertIn("Secret scan rejected 1 finding", stderr.getvalue())
        self.assertNotIn(fake.decode(), stderr.getvalue() + stdout.getvalue())
        self.assertFalse(self.output.exists())

    def test_nested_report_zip_scanned_without_modifying_original(self):
        with zipfile.ZipFile(self.report, "w") as archive:
            archive.writestr("notes.txt", ("sk" + "-" + "Z" * 40))
        original = self.report.read_bytes()
        with self.assertRaisesRegex(evidence.EvidenceError, "Secret scan rejected"):
            self.package()
        self.assertEqual(self.report.read_bytes(), original)
        self.assertFalse(self.output.exists())

    def test_nested_credentials_filename_rejected(self):
        with zipfile.ZipFile(self.report, "w") as archive:
            archive.writestr("private/kaggle.json", "{}")
        with self.assertRaisesRegex(evidence.EvidenceError, "Secret scan rejected"):
            self.package()

    def test_nested_zip_duplicate_traversal_and_symlink_rejected(self):
        for kind in ("duplicate", "traversal", "symlink"):
            with zipfile.ZipFile(self.report, "w") as archive:
                if kind == "duplicate":
                    archive.writestr("same", "one")
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", UserWarning)
                        archive.writestr("same", "two")
                elif kind == "traversal":
                    archive.writestr("../escape", "bad")
                else:
                    info = zipfile.ZipInfo("link")
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(info, "/outside")
            with self.assertRaises(evidence.EvidenceError):
                self.package()
            self.assertFalse(self.output.exists())

    def test_case_colliding_input_names_rejected(self):
        self.file("CASE.txt", b"first")
        self.file("case.txt", b"second")
        with self.assertRaisesRegex(evidence.EvidenceError, "Duplicate input"):
            self.package()
        self.assertFalse(self.output.exists())

    def test_verifier_rejects_hash_tamper_and_duplicate_members(self):
        self.package()
        bad = self.base / "tampered.zip"
        with zipfile.ZipFile(self.output) as source, zipfile.ZipFile(bad, "w") as target:
            for info in source.infolist():
                target.writestr(info, b"tampered" if info.filename == "repository/main.py" else source.read(info))
        with self.assertRaisesRegex(evidence.EvidenceError, "SHA256"):
            evidence.verify_package(bad)
        with zipfile.ZipFile(bad, "a") as target, warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            target.writestr("repository/main.py", b"duplicate")
        with self.assertRaisesRegex(evidence.EvidenceError, "Duplicate"):
            evidence.verify_package(bad)

    def test_bounded_scan_rejects_excess_decoded_work(self):
        with self.assertRaisesRegex(evidence.EvidenceError, "byte limit"):
            self.package(max_scan_gib=1e-10)
        self.assertFalse(self.output.exists())

    def test_mutation_during_zip_prevents_publication(self):
        original = evidence.Scanner.nested
        changed = False
        def scan(scanner, stream, name, depth=0):
            nonlocal changed
            original(scanner, stream, name, depth)
            if name == "repository/main.py" and not changed:
                changed = True
                (self.root / "main.py").write_text("modified while packaging\n")
        with patch.object(evidence.Scanner, "nested", scan):
            with self.assertRaisesRegex(evidence.EvidenceError, "changed"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_new_source_file_during_verification_prevents_publication(self):
        original = evidence.verify_package
        def verify(path):
            value = original(path)
            self.file("output/late-result.json", b'{}')
            return value
        with patch.object(evidence, "verify_package", verify):
            with self.assertRaisesRegex(evidence.EvidenceError, "changed"):
                self.package()
        self.assertFalse(self.output.exists())

    def test_crc_corruption_rejected(self):
        self.package()
        data = bytearray(self.output.read_bytes())
        with zipfile.ZipFile(self.output) as archive:
            info = archive.getinfo("repository/main.py")
        offset = info.header_offset
        name_length = int.from_bytes(data[offset + 26:offset + 28], "little")
        extra_length = int.from_bytes(data[offset + 28:offset + 30], "little")
        payload_start = offset + 30 + name_length + extra_length
        data[payload_start + info.compress_size // 2] ^= 0x55
        damaged = self.base / "corrupt.zip"
        damaged.write_bytes(data)
        with self.assertRaises((evidence.EvidenceError, zipfile.BadZipFile, zlib.error)):
            evidence.verify_package(damaged)

    def test_scanner_detects_secret_across_chunk_boundary(self):
        token = ("gh" + "p_" + "C" * 36).encode()
        scanner = evidence.Scanner(2048)
        with patch.object(evidence, "CHUNK", 17):
            scanner.raw(io.BytesIO(b"prefix" * 3 + token + b"suffix"))
        self.assertGreater(scanner.counts["github_token"], 0)
        with self.assertRaisesRegex(evidence.EvidenceError, "Secret scan rejected"):
            scanner.ensure_clean()

    def git(self, *args):
        result = subprocess.run(["git", "-C", str(self.root), *args], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, check=False)
        if result.returncode:
            self.fail("Fixture git command failed")
        return result.stdout

    def init_git(self):
        self.git("init", "-q")
        self.git("config", "user.name", "Evidence fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("add", "main.py")
        self.git("commit", "-qm", "Initial fixture checkpoint")

    def test_full_git_bundle_recoverable_without_git_directory_or_remote_config(self):
        self.init_git()
        (self.root / "main.py").write_text("print('second checkpoint')\n")
        self.git("add", "main.py")
        self.git("commit", "-qm", "Second fixture checkpoint")
        manifest = self.package()
        self.assertTrue(manifest["git"]["included"])
        bundle = self.base / "restore.bundle"
        with zipfile.ZipFile(self.output) as archive:
            bundle.write_bytes(archive.read("history/repository.bundle"))
            self.assertIn("history/git-log.txt", archive.namelist())
            self.assertFalse(any(name.startswith("repository/.git/") for name in archive.namelist()))
        restored = self.base / "git-restored"
        result = subprocess.run(["git", "clone", "-q", str(bundle), str(restored)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0)
        count = subprocess.check_output(["git", "-C", str(restored), "rev-list", "--count", "HEAD"]).strip()
        self.assertEqual(count, b"2")

    def test_git_reachable_deleted_secret_blocks_bundle_without_values(self):
        self.init_git()
        fake = "gh" + "p_" + "B" * 36
        self.file("old-notes.txt", fake.encode())
        self.git("add", "old-notes.txt")
        self.git("commit", "-qm", "Unsafe fixture historical content")
        self.git("rm", "-q", "old-notes.txt")
        self.git("commit", "-qm", "Remove unsafe fixture content")
        with self.assertRaisesRegex(evidence.EvidenceError, "Secret scan rejected") as error:
            self.package()
        self.assertNotIn(fake, str(error.exception))
        self.assertFalse(self.output.exists())

    def test_git_history_omission_is_explicit_in_manifest(self):
        self.init_git()
        manifest = self.package(git_history=False)
        self.assertEqual(manifest["git"], {"included": False, "reason": "explicit_no_git_history"})

    def test_safe_path_validation(self):
        for name in ("../escape", "/absolute", "a\\b", "a//b", "a/./b", "C:/drive", "a\x00b"):
            with self.assertRaises(evidence.EvidenceError):
                evidence.canonical_name(name)
        self.assertEqual(evidence.canonical_name("report/Báo cáo.txt"), "report/Báo cáo.txt")


if __name__ == "__main__":
    unittest.main()
