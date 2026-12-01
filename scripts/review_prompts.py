"""Migrate one form in AI mode and write the prompt of every AI task, to review the deterministic hints.

    python scripts/review_prompts.py tests/fixtures/felmeres_replika_fmb.xml --out /tmp/review
    python scripts/review_prompts.py form.xml --config c.json --module rt --out /tmp/review

<out>/m is the migrated module, <out>/prompts/<method>.txt the user part of each task's prompt, and
<out>/prompts/_system.txt the system prompt (constant per data-access mode: the local model caches it). The table
on stdout gives each task's kind and prompt size: the local model reads every byte on a CPU.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("form", type=Path, help="the Forms XML (Forms2XML export)")
    parser.add_argument("--out", type=Path, required=True, help="output folder (replaced)")
    parser.add_argument("--config", type=Path, help="generation config; default: backend_trigger_mode=ai")
    parser.add_argument("--module", default="rt", help="module name (default: rt)")
    parser.add_argument("--imports", action="store_true",
                        help="read the migrator's own java-imports.json (default: no import map)")
    args = parser.parse_args(argv)
    if not args.imports:
        os.environ.setdefault("FRM_JAVA_IMPORT_MAP", "-")
    from frm_forms import backend_assistant as engine
    from frm_forms.assistant_context import system_prompt
    from frm_forms.cli import main as migrate

    out = args.out.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    config = args.config
    if config is None:
        config = Path(tempfile.mkdtemp()) / "config.json"
        config.write_text(json.dumps({"backend_trigger_mode": "ai"}), encoding="utf-8")
    log = io.StringIO()
    with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        code = migrate(["migrate", str(args.form), "--screen", "--module", args.module, "--config", str(config),
                        "--out", str(out / "m")])
    if code != 0:
        print(log.getvalue(), file=sys.stderr)
        return code
    prompts = out / "prompts"
    prompts.mkdir()
    (prompts / "_system.txt").write_text(system_prompt("service"), encoding="utf-8")
    for task in engine.prepare_workspace(out / "m")["tasks"]:
        shown = engine.preview(out / "m", task["id"], engine.Options())
        (prompts / (task["method"] + ".txt")).write_text(shown["user"], encoding="utf-8")
        print(f"{task['method']:44s} {str(task.get('kind')):10s} {len(shown['user'].encode()):6d} bytes")
    print(f"system prompt: {len(system_prompt('service').encode())} bytes; prompts: {prompts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
