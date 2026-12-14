"""Build the release archive and review documents from the Git file list."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ZIP_NAME = "SOURCE.zip"
MANIFEST_NAME = "MANIFEST.sha256"
NOTES_NAME = "RELEASE_NOTES.md"
INDEX_NAME = "REVIEW_INDEX.md"
PACK_NAME = re.compile(r"REVIEW_PACK_[0-9]{2,}\.md")
EXCLUDED_DIRS = {".venv", "__pycache__", ".pytest_cache"}
REVIEW_DIRS = {"src", "tests", "schemas", "scripts", "docs"}
REVIEW_FILES = {"pyproject.toml", "requirements.lock", ".streamlit/config.toml", "README.md"}
PACK_LIMIT = 1200
ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def is_reviewable(path: str) -> bool:
    return PurePosixPath(path).parts[0] in REVIEW_DIRS or path in REVIEW_FILES


def tracked_paths() -> list[str]:
    # Release notes are a sidecar because they carry the archive's own digest.
    sidecars = {ZIP_NAME, MANIFEST_NAME, NOTES_NAME, INDEX_NAME}
    paths = {
        raw.decode("utf-8")
        for raw in git("ls-files", "-z").split(b"\0")
        if raw
    }
    return sorted(
        path for path in paths
        if path not in sidecars and not PACK_NAME.fullmatch(path)
        and EXCLUDED_DIRS.isdisjoint(PurePosixPath(path).parts)
    )


def review_documents(files: dict[str, bytes]) -> dict[str, bytes]:
    documents = {}
    pack_number = 1
    pack_lines = [f"# Review Pack {pack_number:02d}\n"]
    max_source_lines = PACK_LIMIT - 6
    index_rows = []
    non_empty_paths = 0

    for path, contents in sorted(files.items()):
        if not is_reviewable(path):
            continue
        source = contents.decode("utf-8")
        lines = source.splitlines(keepends=True)
        # A fence longer than every backtick run in the file also works for Markdown.
        longest_run = max((len(run) for run in re.findall(r"`+", source)), default=0)
        fence = "`" * max(3, longest_run + 1)
        placements = []
        cursor = 0
        while cursor < len(lines) or not placements:
            # Leave room for the heading, two fences and two blank lines.
            room = PACK_LIMIT - len(pack_lines) - 5
            if room <= 0 or (cursor == 0 and room < len(lines) <= max_source_lines):
                documents[f"REVIEW_PACK_{pack_number:02d}.md"] = "".join(pack_lines[:-1]).encode()
                pack_number += 1
                pack_lines = [f"# Review Pack {pack_number:02d}\n"]
                room = max_source_lines

            end = min(cursor + room, len(lines))
            line_range = f" (lines {cursor + 1}–{end})" if cursor or end < len(lines) else ""
            name = f"REVIEW_PACK_{pack_number:02d}.md"
            placements.append(f"[{pack_number:02d}]({name}){line_range}")
            pack_lines.extend(["\n", f"## `{path}`{line_range}\n", f"{fence}\n"])
            pack_lines.extend(lines[cursor:end])
            if end > cursor and not pack_lines[-1].endswith("\n"):
                pack_lines[-1] += "\n"
            pack_lines.extend([f"{fence}\n", "\n"])
            cursor = end

        non_empty_paths += bool(lines)
        index_rows.append(
            f"| `{path}` | `{sha256(contents).hexdigest()}` | {len(lines)} | "
            f"{', '.join(placements)} |\n"
        )

    documents[f"REVIEW_PACK_{pack_number:02d}.md"] = "".join(pack_lines).encode().rstrip(b"\n") + b"\n"
    indexed_paths = len(index_rows)
    empty_paths = indexed_paths - non_empty_paths
    release_file_count = len(files) + len(documents) + 1
    index_header = (
        "# Review Index\n\n"
        f"This index lists {indexed_paths} reviewable paths "
        f"({non_empty_paths} non-empty and {empty_paths} empty with 0 lines). "
        "Each hash covers the complete file. Ranges identify files split across packs. "
        "The index does not cover every repository file. "
        f"`{MANIFEST_NAME}` is the per-file inventory for the full {release_file_count}-file release set.\n\n"
        "| Path | SHA-256 | Lines | Review pack |\n"
        "|---|---|---:|---|\n"
    )
    documents[INDEX_NAME] = (index_header + "".join(index_rows)).encode()
    return documents


def build_zip(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, contents in sorted(files.items()):
            member = ZipInfo(path, ZIP_TIMESTAMP)
            member.create_system = 3  # Unix file permissions, regardless of host.
            member.external_attr = 0o644 << 16
            archive.writestr(member, contents, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def main() -> None:
    commit = git("rev-parse", "HEAD").decode().strip()
    # Use current worktree bytes for tracked paths, including files staged for release.
    files = {path: (ROOT / path).read_bytes() for path in tracked_paths()}
    review = review_documents(files)
    files.update(review)
    manifest = "".join(
        f"{sha256(contents).hexdigest()}  {path}\n" for path, contents in sorted(files.items())
    )
    archive = build_zip(files)
    digest = sha256(archive).hexdigest()
    notes = f"""# BasisMatch 0.1.0 release notes

| Item | Value |
|---|---|
| Application version | 0.1.0 |
| Frozen specification version | 1.0.0 |
| Git HEAD at packaging time | `{commit}` |
| SOURCE.zip SHA-256 | `{digest}` |
| SOURCE.zip size | {len(archive)} bytes |
| SOURCE.zip files | {len(files)} |

The archive uses the current working-tree contents of tracked paths and the
regenerated review documents. `MANIFEST.sha256` is the per-file inventory.
These release notes are distributed beside the archive so they can record
its SHA-256. The Git HEAD above records packaging provenance.

See the [final review brief](FINAL_REVIEW_BRIEF.md) for the test summary and
[test logs](evidence/test_logs/) for command output and exit codes.
See [known limitations](docs/KNOWN_LIMITATIONS.md) for runtime scope and performance.
"""

    for path in ROOT.glob("REVIEW_PACK_*.md"):
        if PACK_NAME.fullmatch(path.name) and path.name not in review:
            path.unlink()
    for path, contents in review.items():
        (ROOT / path).write_bytes(contents)
    (ROOT / ZIP_NAME).write_bytes(archive)
    (ROOT / MANIFEST_NAME).write_bytes(manifest.encode())
    (ROOT / NOTES_NAME).write_bytes(notes.encode())

    print(f"{ZIP_NAME} sha256={digest} bytes={len(archive)} files={len(files)}")


if __name__ == "__main__":
    main()
