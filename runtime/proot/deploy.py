"""Publish only staged Omarchy files into a verified proot-distro 5.x root."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def deploy(action, container, launcher, stage=None):
    root = container / "rootfs"
    receipt = container / "omarchy-termux-v1.json"
    if any(p.is_symlink() for p in (container.parent, container, root, receipt, launcher)):
        raise SystemExit("Refusing a symlinked container, receipt or launcher")
    if action == "own":
        # Only reached after a successful install and guest identity check.
        if not root.is_dir():
            raise SystemExit("Missing proot-distro rootfs")
        with receipt.open("x") as out:
            json.dump({"status": "provisioning", "files": {}}, out)
        return
    if not container.exists():
        if action == "check" and not launcher.exists():
            return
        raise SystemExit(f"Missing managed container or launcher name conflict: {launcher}")
    if not root.is_dir() or not receipt.is_file():
        raise SystemExit(f"Refusing to adopt an existing or incomplete container: {container}")
    state = json.loads(receipt.read_text())
    if state.get("status") not in ("provisioning", "ready"):
        raise SystemExit("Unexpected installer receipt")
    if launcher.exists() and (not launcher.is_file() or digest(launcher) != state.get("launcher")):
        raise SystemExit(f"Preserving locally edited launcher: {launcher}")
    if action == "check":
        return
    if action != "publish" or stage is None:
        raise SystemExit("Expected check, own or publish")
    planned = []
    for source in sorted(stage.rglob("*")):
        if not source.is_file() or source.is_symlink():
            continue
        relative = source.relative_to(stage)
        target = root / relative
        if any(parent.is_symlink() for parent in target.parents if parent.is_relative_to(root)):
            raise SystemExit(f"Symlinked destination directory: {relative}")
        if target.exists() or target.is_symlink():
            if relative.parts[0] == "root":
                # Configuration files are seeds, never managed on upgrades.
                continue
            if (target.is_symlink() or not target.is_file() or
                    digest(target) not in (state["files"].get(str(relative)), digest(source))):
                raise SystemExit(f"Preserving locally modified command: {relative}")
        planned.append((source, target))
    for source, target in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        replace(target, source.read_bytes(), source.stat().st_mode & 0o777)
        state["files"][str(target.relative_to(root))] = digest(source)
    script = HERE / "start-omarchy-proot.sh"
    state.update(status="ready", launcher=digest(script))
    replace(receipt, json.dumps(state, sort_keys=True).encode(), 0o600)
    replace(launcher, script.read_bytes(), 0o755)
    alias = launcher.with_name("start-omarchy.sh")
    try:
        alias.symlink_to(launcher.name)
    except FileExistsError:
        pass  # A previous Termux installation or a personal shortcut owns it.


if __name__ == "__main__":
    deploy(sys.argv[1], *map(Path, sys.argv[2:]))
