"""Run a pure function from the SPA's TypeScript source under Node, for unit cases.

The SPA declares no JS test runner (SEC-14 pins `ui/package.json`), so a unit case on a pure
`ui/src` function bundles that one module with the esbuild that Vite already ships in
`ui/node_modules`, then calls the named export under `node` with JSON arguments and returns
the JSON result. Nothing here touches the network or the built bundle.

Env knob (seam 3): `AEH_ESBUILD` names the esbuild executable when `ui/node_modules` is not
installed in this checkout (a worktree, say). With neither present the case skips and says why
— a missing toolchain is an environment fact, not a pass.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "ui"


def _esbuild() -> str | None:
    knob = os.environ.get("AEH_ESBUILD")
    if knob:
        return knob if Path(knob).exists() or shutil.which(knob) else None
    for name in ("esbuild.cmd", "esbuild"):
        candidate = UI / "node_modules" / ".bin" / name
        if candidate.exists():
            return str(candidate)
    return None


def call(module: str, calls: list[tuple[str, list[Any]]],
         env: dict[str, str] | None = None, render: bool = False) -> list[Any]:
    """Bundle `ui/src/<module>` and run each `(export, args)` in order, in one Node process.

    Each call also reports whether it mutated its arguments: the result list holds
    `{"value": <json>, "mutated": bool}` per call, so a purity property can be asserted.

    `env` sets process environment values *before* the module is imported, so a module that
    creates its formatter at load time sees them. Node reads `TZ` then, not from the
    subprocess environment on Windows — the seam `formatDate`'s time-zone cases need.

    `render` renders each call's React element to static HTML (`react-dom/server`) and
    returns the markup as `value`, so a `<MoneyText>`/`<DateText>`/`<Plural>` case tests the
    component the plan names, not only the helper it wraps."""
    esbuild = _esbuild()
    node = shutil.which("node")
    if esbuild is None or node is None:
        pytest.skip("node and esbuild are needed to run a ui/src unit case "
                    "(install ui/node_modules or set AEH_ESBUILD)")
    with tempfile.TemporaryDirectory() as scratch:
        bundle = Path(scratch) / "module.mjs"
        # Resolve the module's own imports (react, lucide-react) from the node_modules the
        # esbuild came from, so a checkout without its own install still bundles.
        process_env = dict(os.environ)
        modules = Path(esbuild).resolve().parent.parent
        if modules.name == "node_modules":
            process_env["NODE_PATH"] = str(modules)
        # A render case bundles `react-dom/server` beside the module: the runner sits in a
        # temp dir, where Node's ESM loader cannot see ui/node_modules (it ignores
        # NODE_PATH), and one bundle keeps the module and the renderer on one React copy.
        entry = Path(scratch) / "entry.mjs"
        source = (UI / "src" / module).as_posix()
        entry.write_text(
            f"export * from {json.dumps(source)};\n"
            + ("export { renderToStaticMarkup as __render } from 'react-dom/server';\n"
               if render else ""),
            encoding="utf-8")
        if "NODE_PATH" not in process_env and (UI / "node_modules").is_dir():
            process_env["NODE_PATH"] = str(UI / "node_modules")
        build = subprocess.run(
            [esbuild, str(entry), "--bundle", "--format=esm",
             "--platform=node", f"--outfile={bundle}", "--log-level=error",
             # react-dom/server is CommonJS and requires Node built-ins; an ESM bundle
             # needs a real `require` for those.
             "--banner:js=import { createRequire as __cr } from 'node:module';"
             " const require = __cr(import.meta.url);"],
            capture_output=True, text=True, timeout=120, env=process_env)
        assert build.returncode == 0, f"esbuild failed on {module}: {build.stderr}"
        runner = Path(scratch) / "run.mjs"
        prelude = "".join(f"process.env[{json.dumps(key)}] = {json.dumps(value)};\n"
                          for key, value in (env or {}).items())
        render_call = ("m.__render(value)" if render else "value")
        runner.write_text(
            prelude
            + "const m = await import('./module.mjs');\n"
            "import { readFileSync } from 'node:fs';\n"
            "const calls = JSON.parse(readFileSync(process.argv[2], 'utf8'));\n"
            "const out = calls.map(([name, args]) => {\n"
            "  const before = JSON.stringify(args);\n"
            "  const value = m[name](...args);\n"
            f"  const shown = value === undefined ? null : {render_call};\n"
            "  return { value: shown,"
            " mutated: JSON.stringify(args) !== before };\n"
            "});\n"
            "process.stdout.write(JSON.stringify(out));\n",
            encoding="utf-8")
        payload = Path(scratch) / "calls.json"
        payload.write_text(json.dumps(calls), encoding="utf-8")
        done = subprocess.run([node, str(runner), str(payload)],
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, f"node failed: {done.stderr}"
        return json.loads(done.stdout)
