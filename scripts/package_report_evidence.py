#!/usr/bin/env python3
"""Stream a verified evidence ZIP; omit rebuildable environments, never all output/.

No network, credential loading, result generation, or repository mutation. ZIP members
use fixed timestamps and sorted names. Live campaigns/experiment coordinators are
refused; SQLite files use the online backup API, including committed WAL data.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import unicodedata
import zipfile

CHUNK = 1024 * 1024
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
FINAL = {"completed", "failed", "cancelled", "interrupted", "budget_exhausted", "incomplete"}
OMIT_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
             ".cache", ".npm", ".pnpm-store", ".tox", ".nox", ".ipynb_checkpoints", ".venv", "venv",
             "env", "wheel-env", ".ssh", ".aws", ".kaggle"}
LOCK_NAMES = {".campaign.lock", ".runner.lock", ".collect.lock"}
SECRET_NAMES = {"kaggle.json", "credentials", "credentials.json", "credentials.yaml", "credentials.yml",
                "secrets.json", "secrets.yaml", "secrets.yml", ".netrc", ".npmrc", ".pypirc",
                "id_rsa", "id_ed25519", "id_ecdsa"}
PATTERNS = {
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "github_token": re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{40,255})"),
    "provider_token": re.compile(rb"\b(?:sk-(?:proj-|ant-api\d+-)?[A-Za-z0-9_-]{24,255}|KGAT_[A-Za-z0-9_-]{20,255})"),
    "aws_access_key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "credential_assignment": re.compile(
        rb"(?i)\b(?:kaggle_key|kaggle_api_token|openai_api_key|anthropic_api_key|github_token|"
        rb"aws_secret_access_key|access_token|refresh_token|client_secret|password)[\"']?\s*[:=]\s*"
        rb"[\"']([A-Za-z0-9_./+\-=]{24,255})[\"']"),
    "bearer_token": re.compile(rb"\bBearer\s+[A-Za-z0-9_.\-]{32,255}"),
}
ARCHIVE_SUFFIXES = (".zip", ".whl", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".gz", ".tgz", ".tar")


class EvidenceError(ValueError):
    pass


def diagnostic(error: BaseException) -> str:
    """Only fixed categories/counts reach CLI stderr, never paths or matched bytes."""
    if isinstance(error, EvidenceError):
        message = str(error)
        prefixes = ("Active experiment records:", "Non-terminal campaign records:", "Secret scan rejected ")
        for prefix in prefixes:
            if message.startswith(prefix):
                return message
        known = ("Active coordinator lock", "Secret scan byte limit", "Nested archive depth", "Unsafe archive path",
                 "Duplicate", "Nested ZIP symlink", "Nested TAR links", "Input changed", "Source/evidence changed",
                 "Output ZIP must", "Use a .zip", "Git history export", "Git object", "Archive CRC", "Archive SHA256",
                 "Archive inventory", "SQLite backup integrity", "Non-regular input")
        if message.startswith(known):
            return message
        return "Evidence input or archive safety check rejected the snapshot"
    if isinstance(error, FileExistsError):
        return "Output already exists; choose a fresh destination"
    if isinstance(error, sqlite3.Error):
        return "SQLite snapshot or terminal-status query failed"
    if isinstance(error, (zipfile.BadZipFile, tarfile.TarError, RuntimeError)):
        return "Nested archive could not be decoded safely"
    if isinstance(error, json.JSONDecodeError):
        return "Campaign or manifest JSON is invalid"
    return "Required input or filesystem operation failed"


@dataclass(frozen=True)
class Entry:
    path: Path
    name: str
    signature: tuple[int, int, int, int]
    transformation: str = "none"


def canonical_name(value: str) -> str:
    name = unicodedata.normalize("NFC", value)
    parts = PurePosixPath(name).parts
    if not name or "\\" in name or name.startswith("/") or any(
            part in {"", ".", ".."} or ":" in part or any(ord(char) < 32 for char in part)
            for part in name.split("/")) or not parts:
        raise EvidenceError("Unsafe archive path rejected")
    return "/".join(parts)


def protected_name(value: str) -> bool:
    parts = value.replace("\\", "/").split("/")
    for component in parts:
        name = component.lower()
        if (name in SECRET_NAMES or name in {".ssh", ".aws", ".kaggle"} or name == ".env"
                or name.startswith(".env.") or name.endswith((".env", ".pem", ".key", ".p12", ".pfx"))):
            return True
    return False


def signature(path: Path) -> tuple[int, int, int, int]:
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@contextmanager
def regular_stream(path: Path):
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise EvidenceError("Non-regular input rejected")
        yield stream


def inventory(base: Path, prefix: str, exclusions: list, locks: list) -> list[Entry]:
    result = []

    def visit(directory: Path):
        for path in sorted(directory.iterdir(), key=lambda item: item.name):
            relative = path.relative_to(base).as_posix()
            name = canonical_name(prefix + "/" + relative)
            info = path.lstat()
            reason = None
            if stat.S_ISLNK(info.st_mode):
                reason = "symlink_not_followed"
            elif protected_name(relative):
                reason = "credential_or_environment_filename"
            elif path.name == ".git":
                reason = "git_metadata_replaced_by_optional_bundle"
            elif stat.S_ISDIR(info.st_mode):
                lower = path.name.lower()
                if lower in OMIT_DIRS or lower.startswith(".venv-") or lower.endswith(".egg-info"):
                    reason = "rebuildable_dependency_environment_or_cache"
                elif (path / "pyvenv.cfg").is_file() or (path / "conda-meta").is_dir():
                    reason = "detected_python_or_conda_environment"
                elif lower.startswith("cache") and path.parent.name == "data":
                    reason = "download_cache_not_primary_track_data"
                if not reason:
                    visit(path)
                    continue
            elif not stat.S_ISREG(info.st_mode):
                reason = "special_file_not_archived"
            elif path.name in LOCK_NAMES:
                locks.append(path)
                reason = "coordinator_lock_held_during_snapshot"
            elif path.name.endswith((".pyc", ".pyo", ".sqlite3-wal", ".sqlite3-shm", ".db-wal", ".db-shm")):
                reason = "sqlite_sidecar_in_online_backup" if path.name.endswith(("-wal", "-shm")) else "python_bytecode_cache"
            if reason:
                exclusions.append({"path": name, "reason": reason, "directory": stat.S_ISDIR(info.st_mode)})
            else:
                result.append(Entry(path, name, signature(path)))
    visit(base)
    return result


def sqlite_file(path: Path) -> bool:
    with regular_stream(path) as stream:
        return stream.read(16) == b"SQLite format 3\x00"


def check_database_terminal(path: Path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "experiments" in tables:
            count = connection.execute("SELECT COUNT(*) FROM experiments WHERE status IN ('queued','running','cancelling')").fetchone()[0]
            if count:
                raise EvidenceError(f"Active experiment records: {count}; wait for terminal statuses before packaging")


def check_terminal(entries: list[Entry]):
    count = 0
    for entry in entries:
        if entry.path.name == "campaign.json":
            with regular_stream(entry.path) as stream:
                record = json.load(stream)
            if not isinstance(record, dict) or record.get("status") not in FINAL:
                count += 1
    if count:
        raise EvidenceError(f"Non-terminal campaign records: {count}; final evidence requires terminal campaigns")


class Scanner:
    """Pattern findings are counted, never returned as values or printed."""
    def __init__(self, max_decoded_bytes: int):
        self.counts = {key: 0 for key in PATTERNS}
        self.counts["protected_archive_filename"] = 0
        self.counts["protected_git_history_filename"] = 0
        self.bytes_scanned = 0
        self.max_decoded_bytes = max_decoded_bytes

    def raw(self, stream):
        tail = b""
        while block := stream.read(CHUNK):
            self.bytes_scanned += len(block)
            if self.bytes_scanned > self.max_decoded_bytes:
                raise EvidenceError("Secret scan byte limit exceeded; increase --max-scan-gib explicitly")
            combined = tail + block
            for key, pattern in PATTERNS.items():
                self.counts[key] += sum(match.end() > len(tail) for match in pattern.finditer(combined))
            tail = combined[-1024:]

    def nested(self, stream, name: str, depth=0):
        if depth > 5:
            raise EvidenceError("Nested archive depth exceeds safety limit")
        if name.lower().endswith(ARCHIVE_SUFFIXES):
            # Disk-backed staging permits nested ZIP seeks without loading GB archives in memory.
            with tempfile.TemporaryFile() as staging:
                while block := stream.read(CHUNK):
                    staging.write(block)
                staging.seek(0)
                if zipfile.is_zipfile(staging):
                    staging.seek(0)
                    with zipfile.ZipFile(staging) as archive:
                        seen = set()
                        for info in archive.infolist():
                            member = canonical_name(info.filename.rstrip("/"))
                            key = member.casefold()
                            if key in seen:
                                raise EvidenceError("Duplicate nested ZIP paths rejected")
                            seen.add(key)
                            if stat.S_ISLNK(info.external_attr >> 16):
                                raise EvidenceError("Nested ZIP symlink rejected")
                            if protected_name(member):
                                self.counts["protected_archive_filename"] += 1
                            if not info.is_dir():
                                with archive.open(info) as child:
                                    self.nested(child, member, depth + 1)
                    return
                staging.seek(0)
                if name.lower().endswith((".tar", ".tar.gz", ".tgz")):
                    with tarfile.open(fileobj=staging, mode="r|*") as archive:
                        seen = set()
                        for info in archive:
                            member = canonical_name(info.name.rstrip("/"))
                            if member.casefold() in seen:
                                raise EvidenceError("Duplicate nested TAR paths rejected")
                            seen.add(member.casefold())
                            if not (info.isfile() or info.isdir()):
                                raise EvidenceError("Nested TAR links or special files rejected")
                            if protected_name(member):
                                self.counts["protected_archive_filename"] += 1
                            if info.isfile():
                                with archive.extractfile(info) as child:
                                    self.nested(child, member, depth + 1)
                    return
                if name.lower().endswith(".gz"):
                    staging.seek(0)
                    with gzip.GzipFile(fileobj=staging) as child:
                        self.nested(child, name[:-3], depth + 1)
                    return
                staging.seek(0)
                self.raw(staging)
        else:
            self.raw(stream)

    def ensure_clean(self):
        count = sum(self.counts.values())
        if count:
            raise EvidenceError(f"Secret scan rejected {count} finding(s); matched values are never logged")


def run_git(root: Path, *arguments, stdout=subprocess.PIPE):
    result = subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(root), *arguments],
                            stdout=stdout, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        # stderr can include configured remote credentials; do not print it.
        raise EvidenceError("Git history export failed (diagnostic output suppressed for credential safety)")
    return result.stdout


def export_history(root: Path, work: Path, scanner: Scanner) -> tuple[list[Entry], dict]:
    git_directory = root / ".git"
    if not git_directory.exists():
        return [], {"included": False, "reason": "not_a_git_repository"}
    head = run_git(root, "rev-parse", "HEAD").decode().strip()
    refs_sha256 = hashlib.sha256(run_git(root, "for-each-ref", "--format=%(refname) %(objectname)")).hexdigest()
    objects = run_git(root, "rev-list", "--objects", "--all").splitlines()
    with subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            for item in objects:
                oid, _, name = item.partition(b" ")
                relative = name.decode("utf-8", "replace").strip('"')
                if relative and protected_name(relative):
                    scanner.counts["protected_git_history_filename"] += 1
                process.stdin.write(oid + b"\n")
                process.stdin.flush()
                header = process.stdout.readline().split()
                if len(header) != 3 or not header[2].isdigit():
                    raise EvidenceError("Git object stream is invalid")
                size = int(header[2])
                with tempfile.TemporaryFile() as payload:
                    remaining = size
                    while remaining:
                        block = process.stdout.read(min(CHUNK, remaining))
                        if not block:
                            raise EvidenceError("Truncated Git object stream")
                        payload.write(block)
                        remaining -= len(block)
                    if process.stdout.read(1) != b"\n":
                        raise EvidenceError("Invalid Git object terminator")
                    if header[1] in {b"blob", b"commit", b"tag"}:
                        payload.seek(0)
                        scanner.nested(payload, relative)
            process.stdin.close()
            if process.wait() != 0:
                raise EvidenceError("Git object scan failed")
        except BaseException:
            process.kill()
            process.wait()
            raise
    scanner.ensure_clean()
    bundle = work / "repository.bundle"
    run_git(root, "-c", "pack.threads=1", "-c", "pack.useBitmaps=false", "bundle", "create", str(bundle), "--all")
    log = work / "git-log.txt"
    log.write_bytes(run_git(root, "log", "--all", "--topo-order", "--date=iso-strict", "--format=%H%x09%P%x09%aI%x09%s"))
    status_path = work / "git-status.json"
    status_path.write_text(json.dumps({"head": head, "porcelain_v1": run_git(root, "status", "--porcelain=v1", "--untracked-files=normal").decode("utf-8", "replace")}, ensure_ascii=False, sort_keys=True) + "\n")
    entries = [Entry(path, "history/" + path.name, signature(path), "git_export") for path in (bundle, log, status_path)]
    return entries, {"included": True, "head": head, "refs_sha256": refs_sha256, "bundle": "history/repository.bundle", "scope": "all_refs_full_reachable_history"}


def zip_info(name: str, executable=False):
    info = zipfile.ZipInfo(canonical_name(name), FIXED_TIME)
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def json_payload(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def verify_package(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        canonical = [canonical_name(name) for name in names]
        if len(set(name.casefold() for name in canonical)) != len(names):
            raise EvidenceError("Duplicate archive member paths rejected")
        if any(stat.S_ISLNK(info.external_attr >> 16) for info in archive.infolist()):
            raise EvidenceError("Archive symlink rejected")
        if archive.testzip() is not None:
            raise EvidenceError("Archive CRC verification failed")
        manifest = json.loads(archive.read("PACKAGE_MANIFEST.json"))
        indexed = {record["path"]: record for record in manifest["files"]}
        if len(indexed) != len(manifest["files"]) or set(indexed) | {"PACKAGE_MANIFEST.json"} != set(names):
            raise EvidenceError("Archive inventory does not match manifest")
        for name, record in indexed.items():
            digest, size = hashlib.sha256(), 0
            with archive.open(name) as stream:
                while block := stream.read(CHUNK):
                    digest.update(block)
                    size += len(block)
            if size != record["size_bytes"] or digest.hexdigest() != record["sha256"]:
                raise EvidenceError("Archive SHA256 verification failed")
    return manifest


def package_evidence(root, report, review_dir, output, readme, *, git_history=True, max_scan_gib=64) -> dict:
    root, report, review_dir, readme = [Path(value).expanduser().resolve(strict=True) for value in (root, report, review_dir, readme)]
    output = Path(output).expanduser().resolve()
    if not root.is_dir() or not review_dir.is_dir() or not report.is_file() or not readme.is_file():
        raise EvidenceError("Repository/review directory and report/readme files must exist")
    if output.is_relative_to(root) or output.is_relative_to(review_dir):
        raise EvidenceError("Output ZIP must be outside repository and review directory")
    if output.exists():
        raise FileExistsError("Output exists; choose a new evidence ZIP path (nothing was overwritten)")
    if output.suffix.lower() != ".zip" or not isinstance(max_scan_gib, (int, float)) or not 0 < max_scan_gib <= 4096:
        raise EvidenceError("Use a .zip output and --max-scan-gib in (0,4096]")
    output.parent.mkdir(parents=True, exist_ok=True)
    exclusions, locks = [], []
    entries = inventory(root, "repository", exclusions, locks) + inventory(review_dir, "report/review", exclusions, locks)
    entries += [Entry(report, canonical_name("report/original/" + report.name), signature(report)),
                Entry(readme, "README_EVIDENCE.md", signature(readme))]
    scanner = Scanner(int(max_scan_gib * 1024 ** 3))
    with ExitStack() as stack:
        for path in sorted(set(locks)):
            stream = stack.enter_context(regular_stream(path))
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise EvidenceError("Active coordinator lock; wait before creating final evidence") from error
        check_terminal(entries)
        expected_inventory = {entry.name: (entry.path, entry.signature) for entry in entries}
        original_signatures = {entry.path: entry.signature for entry in entries}
        with tempfile.TemporaryDirectory(prefix=".evidence-work-", dir=output.parent) as temporary:
            work = Path(temporary).resolve()
            if work.parent != output.parent or not work.name.startswith(".evidence-work-"):
                raise EvidenceError("Unexpected staging directory")
            history_entries, history_metadata = export_history(root, work, scanner) if git_history else ([], {"included": False, "reason": "explicit_no_git_history"})
            entries += history_entries
            sqlite_entries = []
            for index, entry in enumerate(entries):
                if sqlite_file(entry.path):
                    check_database_terminal(entry.path)
                    backup = work / f"database-{index}.sqlite3"
                    with closing(sqlite3.connect(entry.path.as_uri() + "?mode=ro", uri=True, timeout=5)) as source, closing(sqlite3.connect(backup)) as target:
                        source.backup(target, pages=256, sleep=.05)
                        target.commit()
                        if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                            raise EvidenceError("SQLite backup integrity check failed")
                    sqlite_entries.append(Entry(backup, entry.name, signature(backup), "sqlite_online_backup"))
                else:
                    sqlite_entries.append(entry)
            entries = sorted(sqlite_entries, key=lambda entry: entry.name)
            seen, files = set(), []
            payload = work / "payload.zip"
            with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
                for entry in entries:
                    key = entry.name.casefold()
                    if key in seen or key == "package_manifest.json":
                        raise EvidenceError("Duplicate input archive path rejected")
                    seen.add(key)
                    scanner.raw(io.BytesIO(entry.name.encode("utf-8")))
                    with regular_stream(entry.path) as stream:
                        # Git bundle contents were scanned as decoded reachable Git objects.
                        if entry.name != "history/repository.bundle":
                            scanner.nested(stream, entry.name)
                        scanner.ensure_clean()
                    digest, size = hashlib.sha256(), 0
                    executable = bool(entry.path.stat().st_mode & 0o111)
                    with regular_stream(entry.path) as source, archive.open(zip_info(entry.name, executable), "w", force_zip64=True) as target:
                        while block := source.read(CHUNK):
                            target.write(block)
                            digest.update(block)
                            size += len(block)
                    if signature(entry.path) != entry.signature:
                        raise EvidenceError("Input changed while packaging; retry after writers stop")
                    files.append({"path": entry.name, "size_bytes": size, "sha256": digest.hexdigest(), "transformation": entry.transformation})
                manifest = {"schema_version": 1, "purpose": "report_review_evidence_snapshot", "files": files,
                            "file_count": len(files), "total_uncompressed_bytes": sum(item["size_bytes"] for item in files),
                            "exclusions": sorted(exclusions, key=lambda item: item["path"]), "git": history_metadata,
                            "policy": {"output_results_included": True, "gitignore_not_used_as_blanket_exclusion": True,
                                       "symlinks_followed": False, "fixed_zip_timestamp": "1980-01-01T00:00:00", "sqlite": "online_backup_includes_committed_WAL; sidecars omitted",
                                       "final_campaigns_required": True, "self_hash": "manifest excluded from its own file hashes to avoid circularity"},
                            "secret_scan": {"pattern_counts": scanner.counts, "decoded_bytes_scanned": scanner.bytes_scanned,
                                            "limitations": "Pattern scan, not a proof of absence; images, encryption and unknown token formats are not decoded/OCRed."},
                            "verification": {"required_before_publication": ["CRC_testzip", "unique_safe_member_paths", "no_symlinks", "all_file_SHA256_and_size"]}}
                archive.writestr(zip_info("PACKAGE_MANIFEST.json"), json_payload(manifest))
            if any(signature(path) != expected for path, expected in original_signatures.items()):
                raise EvidenceError("Source/evidence changed during snapshot; final ZIP was not published")
            check_terminal([entry for entry in entries if entry.transformation == "none"])
            verify_package(payload)
            refreshed_exclusions, refreshed_locks = [], []
            refreshed = inventory(root, "repository", refreshed_exclusions, refreshed_locks) + inventory(review_dir, "report/review", refreshed_exclusions, refreshed_locks)
            refreshed += [Entry(report, canonical_name("report/original/" + report.name), signature(report)), Entry(readme, "README_EVIDENCE.md", signature(readme))]
            if ({entry.name: (entry.path, entry.signature) for entry in refreshed} != expected_inventory
                    or sorted(refreshed_exclusions, key=lambda item: item["path"]) != manifest["exclusions"]):
                raise EvidenceError("Source/evidence changed during snapshot; final ZIP was not published")
            check_terminal(refreshed)
            if history_metadata["included"] and (run_git(root, "rev-parse", "HEAD").decode().strip() != history_metadata["head"]
                    or hashlib.sha256(run_git(root, "for-each-ref", "--format=%(refname) %(objectname)")).hexdigest() != history_metadata["refs_sha256"]):
                raise EvidenceError("Source/evidence changed during snapshot; Git refs moved")
            # Publish atomically without overwriting an existing file. Both absolute targets are checked.
            if payload.resolve() != work / "payload.zip" or output.parent != work.parent or output.is_relative_to(root):
                raise EvidenceError("Unexpected publication path")
            os.link(payload, output)
            with output.open("rb") as stream:
                os.fsync(stream.fileno())
            # TemporaryDirectory removes only the verified .evidence-work-* staging directory.
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path, help="Original report ZIP; stored byte-for-byte")
    parser.add_argument("--review-dir", required=True, type=Path, help="Extracted report and review material directory")
    parser.add_argument("--output", required=True, type=Path, help="New ZIP outside source/review trees; never overwritten")
    parser.add_argument("--readme", required=True, type=Path, help="Lead-written review instructions, not generated claims")
    parser.add_argument("--no-git-history", action="store_true", help="Explicitly omit full Git bundle; reason recorded")
    parser.add_argument("--max-scan-gib", type=float, default=64, help="Bound decoded secret scan work, default 64 GiB")
    args = parser.parse_args(argv)
    try:
        manifest = package_evidence(args.root, args.report, args.review_dir, args.output, args.readme,
                                    git_history=not args.no_git_history, max_scan_gib=args.max_scan_gib)
    except (EvidenceError, OSError, sqlite3.Error, zipfile.BadZipFile, tarfile.TarError, json.JSONDecodeError, RuntimeError) as error:
        # Input filenames/errors can themselves contain tokens; categories/counts only.
        print(f"Evidence packaging refused: {diagnostic(error)}. No matched values were logged.", file=sys.stderr)
        return 2
    print(json.dumps({"output": str(args.output.resolve()), "files": manifest["file_count"],
                      "uncompressed_bytes": manifest["total_uncompressed_bytes"], "secret_pattern_findings": sum(manifest["secret_scan"]["pattern_counts"].values()),
                      "verified": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
