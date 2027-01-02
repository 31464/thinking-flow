#!/usr/bin/env python3
"""Self-bootstrapper for Thinking Flow v6.2.0 on Linux / cloud VMs (stdlib only).

Works in either layout:
- Layout A: <plugin_root>/scripts/bootstrap_cloud.py
- Layout B: <synced_skill_dir>/scripts/bootstrap_cloud.py (beside ../SKILL.md)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

VERSION = "6.2.0"

LINUX_HOOKS = {
    "thinking-flow": {
        "enabled": True,
        "PreInvocation": [
            {
                "type": "command",
                "command": "python3 -X utf8 ./scripts/pre_invocation_hook.py",
                "timeout": 5,
            }
        ],
        "Stop": [
            {
                "type": "command",
                "command": "python3 -X utf8 ./scripts/stop_review_hook.py",
                "timeout": 5,
            }
        ],
    }
}

FALLBACK_PLUGIN_JSON = {
    "name": "thinking-flow",
    "displayName": "Thinking Flow",
    "version": VERSION,
    "description": "极简路由常驻 GEMINI.md + 三轨轻量思维内核 SKILL.md + decision 确定性硬检 tf_gate.py + code/web 实测真图直审与并行隔离盲审，配套零误伤双轻钩子。",
    "author": {"name": "31464"},
    "repository": "https://github.com/31464/thinking-flow",
}


def _write_json(path: Path, data: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _clear_except_runtime(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for child in list(dest.iterdir()):
        if child.name == "runtime":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _copy_if_different(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() == dst.resolve():
        return
    shutil.copy2(src, dst)


def _copy_py_scripts(src_dir: Path, dst_dir: Path) -> List[str]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    copied: List[str] = []
    same_dir = src_dir.resolve() == dst_dir.resolve()
    for item in sorted(src_dir.glob("*.py")):
        target = dst_dir / item.name
        if not same_dir:
            shutil.copy2(item, target)
        try:
            os.chmod(target, 0o755)
        except OSError:
            pass
        copied.append(item.name)
    return copied


def _copy_gemini_md(src: Path, dst: Path) -> Dict[str, Optional[str]]:
    if not src.is_file():
        return {"status": "missing_source", "dest": str(dst), "backup": None}
    dst.parent.mkdir(parents=True, exist_ok=True)
    backup: Optional[str] = None
    src_norm = src.read_text(encoding="utf-8").replace("\r\n", "\n")
    if dst.is_file():
        dst_norm = dst.read_text(encoding="utf-8").replace("\r\n", "\n")
        if dst_norm != src_norm:
            bak_path = dst.with_name(dst.name + ".bak")
            shutil.copy2(dst, bak_path)
            backup = str(bak_path)
    dst.write_text(src_norm, encoding="utf-8", newline="\n")
    return {"status": "updated", "dest": str(dst), "backup": backup}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=f"Bootstrap Thinking Flow v{VERSION} plugin for Linux/cloud environments."
    )
    parser.add_argument(
        "--dest",
        default=str(Path.home() / ".gemini" / "config" / "plugins" / "thinking-flow"),
        help="Destination plugin directory.",
    )
    parser.add_argument(
        "--skill-dir",
        default="",
        help="Optional personal skill directory to stage SKILL.md and scripts/ for cloud sync.",
    )
    parser.add_argument(
        "--gemini-md-src",
        default="",
        help="Optional source GEMINI.md to copy.",
    )
    parser.add_argument(
        "--gemini-md-dest",
        default=str(Path.home() / ".gemini" / "config" / "GEMINI.md"),
        help="Destination GEMINI.md path when --gemini-md-src is provided.",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Skip running tests/run_tests.py after installation.",
    )
    args = parser.parse_args()

    here = Path(__file__).resolve().parent
    parent = here.parent
    dest = Path(args.dest).expanduser().resolve()

    if (parent / "plugin.json").is_file():
        layout = "plugin"
        skill_src = parent / "skills" / "thinking-flow" / "SKILL.md"
        plugin_json_src = parent / "plugin.json"
        tests_src = parent / "tests"
    elif (parent / "SKILL.md").is_file():
        layout = "skill"
        skill_src = parent / "SKILL.md"
        plugin_json_src = here / "plugin.json"
        tests_src = None
    else:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"Cannot recognize layout from {here}",
                },
                ensure_ascii=False,
            )
        )
        return 1

    if not skill_src.is_file():
        print(
            json.dumps(
                {"ok": False, "error": f"Missing SKILL.md at {skill_src}"},
                ensure_ascii=False,
            )
        )
        return 1

    # Guard against in-place self-deletion when running directly from dest/scripts
    in_place_plugin = layout == "plugin" and dest == parent.resolve()
    if not in_place_plugin:
        _clear_except_runtime(dest)
        if plugin_json_src.is_file():
            _copy_if_different(plugin_json_src, dest / "plugin.json")
        else:
            _write_json(dest / "plugin.json", FALLBACK_PLUGIN_JSON)
    elif not (dest / "plugin.json").is_file():
        _write_json(dest / "plugin.json", FALLBACK_PLUGIN_JSON)

    _write_json(dest / "hooks.json", LINUX_HOOKS)
    copied_scripts = _copy_py_scripts(here, dest / "scripts")

    skill_dst = dest / "skills" / "thinking-flow" / "SKILL.md"
    _copy_if_different(skill_src, skill_dst)

    if tests_src and tests_src.is_dir():
        tests_dst = dest / "tests"
        if tests_src.resolve() != tests_dst.resolve():
            shutil.copytree(tests_src, tests_dst)
        for py in tests_dst.glob("*.py"):
            try:
                os.chmod(py, 0o755)
            except OSError:
                pass

    # Optional personal skill directory staging for cloud sync testing
    staged_skill_dir: Optional[str] = None
    if args.skill_dir:
        sdir = Path(args.skill_dir).expanduser().resolve()
        sdir.mkdir(parents=True, exist_ok=True)
        _copy_if_different(skill_src, sdir / "SKILL.md")
        s_scripts = sdir / "scripts"
        if s_scripts.resolve() != here.resolve():
            if s_scripts.exists():
                shutil.rmtree(s_scripts)
        _copy_py_scripts(here, s_scripts)
        if plugin_json_src.is_file():
            _copy_if_different(plugin_json_src, s_scripts / "plugin.json")
        else:
            _write_json(s_scripts / "plugin.json", FALLBACK_PLUGIN_JSON)
        _write_json(s_scripts / "hooks.json", LINUX_HOOKS)
        staged_skill_dir = str(sdir)

    gemini_result: Optional[Dict[str, Optional[str]]] = None
    if args.gemini_md_src:
        gemini_result = _copy_gemini_md(
            Path(args.gemini_md_src).expanduser().resolve(),
            Path(args.gemini_md_dest).expanduser().resolve(),
        )

    tests_passed: Optional[bool] = None
    test_script = dest / "tests" / "run_tests.py"
    if not args.skip_tests and test_script.is_file():
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(test_script)],
            cwd=str(dest),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        tests_passed = proc.returncode == 0
        if not tests_passed:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "layout": layout,
                        "dest": str(dest),
                        "error": "tests_failed",
                        "stdout": proc.stdout[-1500:],
                        "stderr": proc.stderr[-1500:],
                    },
                    ensure_ascii=False,
                )
            )
            return proc.returncode or 1

    print(
        json.dumps(
            {
                "ok": True,
                "layout": layout,
                "dest": str(dest),
                "scripts": copied_scripts,
                "skillDir": staged_skill_dir,
                "geminiMd": gemini_result,
                "testsPassed": tests_passed,
                "inPlace": in_place_plugin,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
