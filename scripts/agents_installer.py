"""Manage the user-scoped AI-agents files. Requires Python 3.11+."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib

SOURCE = Path(__file__).resolve().parents[1]
STATE = "ai-agents/manifest.json"
JOURNAL = "ai-agents/transaction.json"
LOCK = ".ai-agents-install.lock"
DOCUMENTS = (
    "rules/general.md", "rules/delegation.md", "rules/quality.md",
    "rules/security.md", "rules/git.md", "templates/task.md",
    "templates/report.md", "docs/roles.md", "docs/architecture.md",
    "docs/testing/functional-test-01.md", "docs/installation.md", "README.md",
)
AGENT_PATH = re.compile(r"agents/[a-z][a-z0-9_-]*\.toml")
BEGIN = b"<!-- BEGIN AI-agents Team Lead -->"
END = b"<!-- END AI-agents Team Lead -->"


def allowed(name):
    return name == "AGENTS.md" or AGENT_PATH.fullmatch(name) or name in {
        "ai-agents/" + doc for doc in DOCUMENTS
    }


def safe(path):
    """Reject symlinks, junctions and other reparse points along the path."""
    for candidate in (*reversed(path.parents), path):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"Reparse point is unsupported: {candidate.name}")
    return path


def read(path):
    path = safe(path)
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError(f"Expected a regular file: {path.name}")
        return path.read_bytes()
    except FileNotFoundError:
        return None


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def pack(data):
    if data is None:
        return None
    return {"base64": base64.b64encode(data).decode("ascii"), "sha256": digest(data)}


def unpack(record):
    if record is None:
        return None
    data = base64.b64decode(record["base64"], validate=True)
    if digest(data) != record["sha256"]:
        raise ValueError("Backup checksum mismatch")
    return data


def json_bytes(record):
    return (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")


def parse_toml(data, filename):
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ValueError(f"Invalid UTF-8 TOML: {filename}") from None


def agent_name(data, filename):
    agent = parse_toml(data, filename)
    for field in ("name", "description", "developer_instructions"):
        if not isinstance(agent.get(field), str) or not agent[field].strip():
            raise ValueError(f"Missing or invalid {field}: {filename}")
    return agent["name"]


def source_files(original):
    instructions = (SOURCE / "scripts/TeamLead.global.md").read_bytes()
    prefix = original or b""
    prefix.decode("utf-8-sig")
    if BEGIN in prefix or END in prefix:
        raise ValueError("Existing AGENTS.md already contains AI-agents markers")
    result = {
        "AGENTS.md": prefix + (b"\n\n" if prefix else b"") +
        BEGIN + b"\n" + instructions + b"\n" + END + b"\n",
        **{"ai-agents/" + doc: (SOURCE / doc).read_bytes() for doc in DOCUMENTS},
    }
    directory = SOURCE / ".codex/agents"
    agent_context = (
        "Применяй инструкции текущего проекта. Упоминания «здесь» и «в этом "
        "репозитории» ниже относятся к центральному проекту AI-agents. В любом "
        "проекте общие правила, шаблоны и описание ролей открывай явно из "
        "CODEX_HOME/ai-agents (по умолчанию $HOME/.codex/ai-agents). "
        "Проектные инструкции читай в текущем репозитории. "
        "Соблюдай границы поручения и не запускай вложенных агентов.\n\n"
    ).encode("utf-8")
    required_roles = set("""
        ai_ml_engineer backend_developer business_analyst code_reviewer
        database_engineer devops_engineer frontend_developer qa_engineer
        security_engineer solution_architect technical_writer
        network-diagnostics windows-engineer linux-engineer
    """.split())
    roles = set()
    for path in sorted(directory.glob("*.toml")):
        name = "agents/" + path.name
        data = path.read_bytes()
        role = agent_name(data, path.name)
        if not AGENT_PATH.fullmatch(name) or role != path.stem:
            raise ValueError(f"Source agent name must match filename: {path.name}")
        roles.add(role)
        opener = re.search(rb'^developer_instructions[ \t]*=[ \t]*"""\r?\n', data, re.M)
        if opener is None:
            raise ValueError(f"Expected multiline developer_instructions: {path.name}")
        start = opener.end()
        result[name] = data[:start] + agent_context + data[start:]
        agent_name(result[name], path.name)
    if required_roles - roles:
        raise ValueError("Missing source agents: " + ", ".join(sorted(required_roles - roles)))
    return result


def existing_manifest(root):
    data = read(root / STATE)
    if data is None:
        return None
    manifest = json.loads(data)
    if manifest["version"] != 1 or "AGENTS.md" not in manifest["files"]:
        raise ValueError("Unsupported or incomplete manifest")
    for name, checksum in manifest["files"].items():
        if not allowed(name) or not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise ValueError("Invalid managed path or checksum in manifest")
    valid_dirs = {
        parent.as_posix()
        for name in (*manifest["files"], STATE)
        for parent in Path(name).parents if parent != Path(".")
    }
    if set(manifest["directories"]) - valid_dirs or type(manifest["created_root"]) is not bool:
        raise ValueError("Invalid directory ownership in manifest")
    unpack(manifest["original_instructions"])
    return manifest


def plan(root, operation, *, locked=False, created_root=False):
    if not locked and read(root / LOCK) is not None:
        raise ValueError("Installation lock is present")
    if read(root / JOURNAL) is not None:
        raise ValueError("Incomplete transaction. Preserve transaction.json and recover before retrying.")
    manifest = existing_manifest(root)
    if operation in ("update", "uninstall", "test") and manifest is None:
        raise ValueError("AI-agents is not installed")
    previous = manifest["files"] if manifest else {}
    original = unpack(manifest["original_instructions"]) if manifest else read(root / "AGENTS.md")
    if not manifest and safe(root / "ai-agents").exists():
        raise ValueError("Unmanaged ai-agents directory already exists")

    problems = []
    current = {name: read(root / name) for name in previous}
    for name, checksum in previous.items():
        if digest(current[name]) != checksum:
            problems.append(f"Managed file missing or modified: {name}")

    if operation == "uninstall":
        target = {name: None for name in previous}
        target["AGENTS.md"] = original
        target[STATE] = None
        directories = manifest["directories"]
        remove_root = manifest["created_root"]
    else:
        override = read(root / "AGENTS.override.md")
        if override is not None and override.decode("utf-8-sig").strip():
            problems.append("AGENTS.override.md takes precedence over AGENTS.md")
        config = read(root / "config.toml")
        if config is not None:
            settings = parse_toml(config, "config.toml").get("agents", {})
            if isinstance(settings, dict) and settings.get("enabled") is False:
                problems.append("config.toml disables subagents (agents.enabled = false)")

        desired = source_files(original)
        installed_names = {Path(name).stem.casefold() for name in desired if AGENT_PATH.fullmatch(name)}
        directory = safe(root / "agents")
        if directory.exists() and not directory.is_dir():
            raise ValueError("agents must be a directory")
        for path in directory.iterdir() if directory.exists() else ():
            if path.suffix.lower() != ".toml":
                continue
            relative = "agents/" + path.name
            data = read(path)
            role = agent_name(data, path.name)
            if relative not in previous and (
                relative in desired or role.casefold() in installed_names
            ):
                problems.append(f"Unmanaged agent collision: {relative}")

        for name in desired:
            if name not in current:
                current[name] = read(root / name)
            if name != "AGENTS.md" and name not in previous and current[name] is not None:
                problems.append(f"Unmanaged file already exists: {name}")

        if operation in ("test", "install") and manifest:
            for name in sorted(set(desired) | set(previous)):
                if digest(desired.get(name)) != previous.get(name):
                    problems.append(f"Source and manifest differ: {name} (run update)")
        target = {name: desired.get(name) for name in previous}
        target.update(desired)
        directories = set(manifest["directories"] if manifest else [])
        for name in (*desired, STATE):
            for parent in Path(name).parents:
                if parent != Path(".") and not safe(root / parent).exists():
                    directories.add(parent.as_posix())
        remove_root = manifest["created_root"] if manifest else created_root
        target[STATE] = json_bytes({
            "version": 1,
            "original_instructions": pack(original),
            "files": {name: digest(data) for name, data in desired.items()},
            "directories": sorted(directories),
            "created_root": remove_root,
        })

    if problems:
        raise ValueError("\n".join(problems))
    current[STATE] = read(root / STATE)
    changes = {name: (current.get(name), data) for name, data in target.items()
               if current.get(name) != data}
    return changes, directories, remove_root


def replace(path, data):
    path = safe(path)
    if data is None:
        path.unlink(missing_ok=True)
        return
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def prune(root, directories):
    for name in sorted(directories, key=lambda value: len(Path(value).parts), reverse=True):
        path = safe(root / name)
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()


def apply(root, changes):
    created = set()
    applied = []
    journal = root / JOURNAL
    journal_written = False
    try:
        for name in (*changes, JOURNAL):
            for parent in reversed(Path(name).parents):
                if parent == Path("."):
                    continue
                path = safe(root / parent)
                if not path.exists():
                    path.mkdir()
                    created.add(parent.as_posix())
        for name, (before, _) in changes.items():
            if read(root / name) != before:
                raise ValueError(f"File changed after planning: {name}")
        replace(journal, json_bytes({
            "before": {name: pack(before) for name, (before, _) in changes.items()},
            "after_sha256": {name: digest(after) for name, (_, after) in changes.items()},
            "created_directories": sorted(created),
        }))
        journal_written = True
        for name, (before, after) in changes.items():
            if read(root / name) != before:
                raise ValueError(f"File changed during installation: {name}")
            replace(root / name, after)
            applied.append(name)
        journal.unlink()
    except Exception:
        failed = []
        for name in reversed(applied):
            try:
                before, after = changes[name]
                if read(root / name) != after:
                    raise ValueError("File was edited during transaction")
                replace(root / name, before)
            except (OSError, ValueError):
                failed.append(name)
        if failed:
            raise ValueError("Rollback incomplete; keep transaction.json: " + ", ".join(failed)) from None
        if journal_written:
            journal.unlink()
        prune(root, created)
        raise


def run(root, operation, preview=False):
    root = safe(Path(os.path.abspath(root)))
    if root == Path(root.anchor) or root == SOURCE / ".codex":
        raise ValueError("Choose a Codex home outside the repo-scoped .codex directory")
    print(f"Codex home: {root}", flush=True)
    if operation == "status":
        if read(root / LOCK) is not None or read(root / JOURNAL) is not None:
            raise ValueError("Installation locked or interrupted")
        manifest = existing_manifest(root)
        if manifest is None:
            if safe(root / "ai-agents").exists():
                raise ValueError("No manifest; unmanaged ai-agents directory already exists")
            print("Status: not installed")
            return
        agents = sum(1 for name in manifest["files"] if AGENT_PATH.fullmatch(name))
        print(f"Status: installed ({agents} agents, {len(manifest['files'])} managed files)", flush=True)
        plan(root, "test")
        print("Integrity and source match: OK")
        return
    absent = not root.exists()
    changes, directories, remove_root = plan(root, operation, created_root=absent)
    if operation == "test":
        agents = sum(1 for name in existing_manifest(root)["files"] if AGENT_PATH.fullmatch(name))
        print(f"PASS: {agents} agents, TOML, instructions, manifest hashes and source match.")
        return
    if not changes:
        print("No changes required.")
        return
    print(f"Agent files in plan: {sum(1 for name in changes if AGENT_PATH.fullmatch(name))}")
    for name, (before, after) in changes.items():
        action = "Restore/remove" if operation == "uninstall" else (
            "Add" if before is None else "Remove" if after is None else "Update"
        )
        print(f"{action}: {name}")
    if preview:
        print(f"Dry run: no files written. Applying this plan uses {LOCK} and {JOURNAL} temporarily.")
        return

    if absent:
        root.mkdir()
    lock = root / LOCK
    acquired = False
    cleanup_root = absent
    try:
        with safe(lock).open("xb"):
            acquired = True
        confirmed, directories, remove_root = plan(root, operation, locked=True, created_root=absent)
        if confirmed != changes:
            raise ValueError("Plan changed while acquiring the lock; retry")
        apply(root, changes)
        cleanup_root = operation == "uninstall" and remove_root
        if operation == "uninstall":
            prune(root, directories)
    finally:
        if acquired:
            safe(lock).unlink()
        if cleanup_root and root.is_dir() and not any(root.iterdir()):
            root.rmdir()
    print(f"PASS: {operation}")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 success, 1 conflict or operation failed, 2 invalid usage.",
    )
    parser.add_argument("operation", choices=("install", "update", "uninstall", "test", "status"),
                        help="modify the installation, check integrity, or show installation status")
    parser.add_argument("root", nargs="?", help="Codex home (default: CODEX_HOME or ~/.codex)")
    parser.add_argument("--dry-run", "--preview", action="store_true",
                        help="validate and show the install, update or uninstall plan without writing")
    options = parser.parse_args()
    if options.dry_run and options.operation in ("test", "status"):
        parser.error("--dry-run applies only to install, update and uninstall")
    try:
        root = options.root or os.environ.get("CODEX_HOME") or Path.home() / ".codex"
        run(root, options.operation, options.dry_run)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
