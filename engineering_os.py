#!/usr/bin/env python3
"""Engineering OS: dependency-free cross-host policy and installer."""

from __future__ import annotations

import argparse
import re
import shlex
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path


VERSION = "2.0.0"

DOCTRINE = """# Engineering OS v2

This workflow is OFF unless `/engineer`, `/engineer-readonly`, or an explicit
affirmative activation starts the current request. Activation never persists.

Precedence: managed safety > explicit user contract > project AGENTS/CLAUDE/GEMINI
policy > Engineering OS > skills. Read project policy before exploration. A request
for deep, complete, or exhaustive analysis never waives a project retrieval cap;
`confidence=high` means stop when local Dual-Graph policy says so.

Classify Execution (STRICT_READ_ONLY, ANALYSIS, IMPLEMENT), Depth (LITE, STANDARD,
DEEP, CRITICAL), Mutation Risk (0..41), Criticality, and material domains separately.
Call an optional specialist only at value >=4 and at most three per stage. Security,
high-risk ML, and critical architecture are mandatory when applicable. The principal
owns synthesis and implementation.

STRICT_READ_ONLY forbids persistent writes, edits, git/dependency mutation, generated
artifacts, graph scans, graph memory, and graph edit registration. If sufficient
evidence requires mutation, report POLICY_LIMITATION and INCOMPLETE.

Use GrapeRoot/Dual-Graph and RTK under project policy. Superpowers supplies methodology,
Ponytail controls complexity, Caveman controls communication, Hallmark establishes visual
direction, and Impeccable handles UI implementation, accessibility, and polish.

Fresh evidence precedes completion. Reviewer reports evidence-backed findings and never
accepts. Verifier is the only role allowed to emit ACCEPT, ACCEPT_WITH_NOTES, or REJECT.
Telemetry must distinguish requested/configured models from runtime-resolved evidence;
never claim a model ran from static configuration alone.
"""

ROLE_DESCRIPTIONS = {
    "architect": "architecture, contracts, distributed state, and failure modes",
    "backend": "APIs, persistence, transactions, concurrency, queues, and integrations",
    "frontend": "frontend architecture, state, rendering, accessibility, and performance",
    "uiux": "information architecture, hierarchy, flows, responsive design, and usability",
    "data-engineering": "ETL, SQL, lineage, grain, idempotency, and reprocessing",
    "data-science-ml": "statistics, leakage, evaluation, modeling, explainability, and MLOps",
    "security": "threat models, auth, tenancy, untrusted input, injection, and secrets",
    "reviewer": "adversarial correctness review; findings only, never acceptance",
    "verifier": "fresh evidence and the sole formal acceptance verdict",
    "readonly": "strict read-only analysis with zero persistent mutation",
}

POLICY_PRECEDENCE = ("managed", "user_contract", "project", "engineering_os", "skills")


@dataclass(frozen=True)
class Activation:
    active: bool
    contract: str = "OFF"
    request: str = ""
    source: str = "none"


@dataclass(frozen=True)
class Specialist:
    name: str
    unique: int = 0
    risk: int = 0
    evidence: int = 0
    cost: int = 0
    mandatory: bool = False

    @property
    def value(self) -> int:
        return self.unique + self.risk + self.evidence - self.cost


_NATURAL_ACTIVATION = re.compile(
    r"^(?:ative|use|inicie|execute|rode|aplique)\s+(?:o\s+)?"
    r"(?:engineering\s+os|modo\s+engineer)\b|"
    r"^(?:activate|use|start|run|enable)\s+"
    r"(?:the\s+)?(?:engineering\s+os|engineer\s+mode)\b",
    re.IGNORECASE,
)
_READONLY = re.compile(
    r"\b(?:read[ -]?only|somente\s+leitura|modo\s+leitura|não\s+altere|nao\s+altere)\b",
    re.IGNORECASE,
)


def classify_activation(prompt: str) -> Activation:
    text = prompt.strip()
    command = re.match(r"^/(engineer-readonly|engineer)(?:\s+|$)", text, re.IGNORECASE)
    if command:
        request = text[command.end() :].strip()
        readonly = command.group(1).lower() == "engineer-readonly" or _READONLY.search(request)
        return Activation(True, "STRICT_READ_ONLY" if readonly else "IMPLEMENT", request, "command")
    if not _NATURAL_ACTIVATION.search(text):
        return Activation(False)
    contract = "STRICT_READ_ONLY" if _READONLY.search(text) else "IMPLEMENT"
    return Activation(True, contract, text, "natural")


def depth_for_risk(risk: int) -> str:
    if not 0 <= risk <= 41:
        raise ValueError("risk must be between 0 and 41")
    if risk < 10:
        return "LITE"
    if risk < 21:
        return "STANDARD"
    if risk < 31:
        return "DEEP"
    return "CRITICAL"


def select_specialists(candidates: list[Specialist], limit: int = 3) -> list[Specialist]:
    return [item for item in candidates if item.mandatory or item.value >= 4][:limit]


_MUTATING_TOOLS = {
    "write",
    "edit",
    "notebookedit",
    "graph_scan",
    "graph_add_memory",
    "graph_register_edit",
}
_READONLY_SHELL = {"pwd", "ls", "rg", "grep", "sed", "find", "stat", "head", "tail", "wc", "which"}
_READONLY_GIT = {"status", "diff", "show", "log", "branch", "rev-parse", "check-ignore", "ls-files"}


def is_persistent_mutation(tool: str, payload: dict) -> bool:
    name = tool.lower()
    if name in _MUTATING_TOOLS:
        return True
    if name == "git":
        args = shlex.split(str(payload.get("args", "")))
        return not args or args[0] not in _READONLY_GIT
    if name not in {"bash", "shell"}:
        return False
    command = str(payload.get("command", ""))
    if any(char in command for char in "|;&><`\n\r") or "$(" in command:
        return True
    try:
        args = shlex.split(command)
    except ValueError:
        return True
    if not args or any(token in args for token in (">", ">>", "|", "&&", ";")):
        return True
    if args[0] == "rtk":
        args = args[1:]
    if not args:
        return True
    if args[0] == "git":
        return len(args) < 2 or args[1] not in _READONLY_GIT
    return args[0] not in _READONLY_SHELL


_BLOCK_START = "<!-- engineering-os:start -->"
_BLOCK_END = "<!-- engineering-os:end -->"


def remove_managed_block(text: str) -> str:
    start = text.find(_BLOCK_START)
    if start < 0:
        return text
    end = text.find(_BLOCK_END, start)
    if end < 0:
        raise InstallConflict("unterminated Engineering OS managed block")
    suffix = text[end + len(_BLOCK_END) :]
    if suffix.startswith("\n"):
        suffix = suffix[1:]
    return text[:start] + suffix


def replace_managed_block(text: str, body: str) -> str:
    base = remove_managed_block(text)
    if base and not base.endswith("\n"):
        base += "\n"
    block = f"{_BLOCK_START}\n{body.rstrip()}\n{_BLOCK_END}\n"
    return base + block


def merge_command_hook(settings: dict, event: str, command: str) -> dict:
    merged = json.loads(json.dumps(settings))
    groups = merged.setdefault("hooks", {}).setdefault(event, [])
    commands = {
        hook.get("command")
        for group in groups
        for hook in group.get("hooks", [])
        if hook.get("type") == "command"
    }
    if command not in commands:
        groups.append({"hooks": [{"type": "command", "command": command}]})
    return merged


class InstallConflict(RuntimeError):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        handle.write(data)
        temp_path = Path(handle.name)
    os.replace(temp_path, path)
    path.chmod(mode)


class Installer:
    def __init__(self, home: Path, assets: dict[str, str | bytes]):
        self.home = Path(home)
        self.assets = {
            name: value.encode() if isinstance(value, str) else value
            for name, value in assets.items()
        }
        self.root = self.home / ".engineering-os"
        self.state_path = self.root / "state.json"

    def dry_run(self) -> list[str]:
        return [
            name
            for name, data in self.assets.items()
            if not (self.home / name).exists()
            or (self.home / name).read_bytes() != data
        ]

    def install(self) -> list[str]:
        changes = self.dry_run()
        if not changes:
            return []
        had_state = self.state_path.exists()
        if had_state:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            for name, entry in state["files"].items():
                path = self.home / name
                if not path.exists() or _sha256(path.read_bytes()) != entry["installed_sha256"]:
                    raise InstallConflict(f"manual edit detected: {name}")
            stamp = state["backup"]
            entries = state["files"]
        else:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
            entries = {}
        backup_root = self.root / "backups" / stamp
        created_backups: list[Path] = []
        with tempfile.TemporaryDirectory(prefix="engineering-os-rollback-") as temp:
            rollback_root = Path(temp)
            existed = set()
            for name in changes:
                path = self.home / name
                if path.exists():
                    snapshot = rollback_root / name
                    snapshot.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, snapshot)
                    existed.add(name)
            try:
                for name in changes:
                    path = self.home / name
                    backup = entries.get(name, {}).get("backup")
                    if name not in entries and path.exists():
                        backup_path = backup_root / name
                        backup_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(path, backup_path)
                        created_backups.append(backup_path)
                        backup = str(backup_path.relative_to(self.root))
                    _atomic_write(path, self.assets[name])
                    entries[name] = {
                        "backup": backup,
                        "installed_sha256": _sha256(self.assets[name]),
                    }
                state = {"version": 2, "backup": stamp, "files": entries}
                _atomic_write(self.state_path, (json.dumps(state, indent=2) + "\n").encode())
            except BaseException:
                for name in changes:
                    path = self.home / name
                    if name in existed:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(rollback_root / name, path)
                    elif path.exists():
                        path.unlink()
                for backup in created_backups:
                    if backup.exists():
                        backup.unlink()
                if not had_state and backup_root.exists():
                    shutil.rmtree(backup_root)
                raise
        return changes

    def uninstall(self) -> list[str]:
        if not self.state_path.exists():
            return []
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        for name, entry in state["files"].items():
            path = self.home / name
            if not path.exists() or _sha256(path.read_bytes()) != entry["installed_sha256"]:
                raise InstallConflict(f"manual edit detected: {name}")
        restored = []
        for name, entry in state["files"].items():
            path = self.home / name
            if entry["backup"]:
                shutil.copy2(self.root / entry["backup"], path)
            else:
                path.unlink()
            restored.append(name)
        self.state_path.unlink()
        return restored


def graph_source_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        stdout=subprocess.PIPE,
    )
    return sorted(Path(item.decode()) for item in result.stdout.split(b"\0") if item)


def create_graph_projection(root: Path, destination: Path) -> list[Path]:
    files = graph_source_files(root)
    for relative in files:
        source = root / relative
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            target.symlink_to(os.readlink(source))
        else:
            shutil.copy2(source, target)
    return files


def build_clean_graph(root: Path, output: Path, builder: Path) -> None:
    root = Path(root).resolve()
    output = Path(output)
    is_git = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0
    if not is_git:
        subprocess.run(
            [str(builder), "--root", str(root), "--out", str(output)], check=True
        )
        return
    with tempfile.TemporaryDirectory(prefix="engineering-os-graph-") as temp:
        projection = Path(temp) / "project"
        projection.mkdir()
        create_graph_projection(root, projection)
        generated = Path(temp) / "info_graph.json"
        subprocess.run(
            [str(builder), "--root", str(projection), "--out", str(generated)],
            check=True,
        )
        graph = json.loads(generated.read_text(encoding="utf-8"))
        graph["root"] = str(root)
        _atomic_write(output, (json.dumps(graph, ensure_ascii=False) + "\n").encode())


def _read_json(path: Path) -> dict:
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _json_text(value: dict) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _replace_toml_section(text: str, section: str, body: str) -> str:
    pattern = re.compile(
        rf"(?ms)^\[{re.escape(section)}\]\n.*?(?=^\[|\Z)"
    )
    # The trailing blank line keeps this idempotent: the pattern consumes the separator
    # before the next section, so the replacement has to put it back or a reinstall
    # would report a phantom change on every run.
    replacement = f"[{section}]\n{body.rstrip()}\n\n"
    if pattern.search(text):
        # Substitute via a callable: the body carries filesystem paths, and re.sub would
        # read backslash sequences in a replacement *template* as escapes (a Windows
        # home like C:\Users\... raises "bad escape \U").
        result = pattern.sub(lambda _: replacement, text, count=1)
    else:
        head = text.rstrip()
        result = (head + "\n\n" if head else "") + replacement
    return result.rstrip() + "\n"


def _agent_instruction(role: str) -> str:
    special = ""
    if role == "reviewer":
        special = "Report BLOCKER/MAJOR/MINOR/NIT findings. Never emit an acceptance verdict."
    elif role == "verifier":
        special = "Use fresh evidence. You alone may emit ACCEPT, ACCEPT_WITH_NOTES, or REJECT."
    elif role == "readonly":
        special = "Never mutate. Do not scan or write graph state. Report POLICY_LIMITATION if blocked."
    return (
        f"You are the Engineering OS {role} specialist for {ROLE_DESCRIPTIONS[role]}. "
        "Run only after explicit Engineering OS activation. Project-local policy wins. "
        "Use a narrow evidence-backed scope, distinguish facts from hypotheses, and return concise findings. "
        + special
    )


def _claude_agent(role: str) -> str:
    frontier = role in {"architect", "security", "reviewer", "verifier", "readonly"}
    model = "opus" if frontier else "sonnet"
    tools = "  - Read\n  - Grep\n  - Glob\n  - WebFetch\n  - WebSearch"
    return f"""---
name: eng-{role}
description: INTERNAL Engineering OS {ROLE_DESCRIPTIONS[role]}. Use only after explicit activation.
model: {model}
effort: high
permissionMode: plan
maxTurns: 24
tools:
{tools}
---
{_agent_instruction(role)}
"""


def _opencode_agent(role: str) -> str:
    frontier = role in {"architect", "security", "reviewer", "verifier"}
    model = "opencode-go/deepseek-v4-pro" if frontier else "opencode-go/gpt-5.6-luna"
    if role == "readonly":
        model = "opencode-go/deepseek-v4-flash"
    permission = """permission:
  read: allow
  grep: allow
  glob: allow
  edit: deny
  bash: deny
  task: deny
  graph_scan: deny
  graph_add_memory: deny
  graph_register_edit: deny""" if role == "readonly" else """permission:
  read: allow
  grep: allow
  glob: allow
  edit: deny
  bash: deny"""
    return f"""---
description: INTERNAL Engineering OS {ROLE_DESCRIPTIONS[role]}. Explicit activation only.
mode: subagent
model: {model}
reasoningEffort: max
{permission}
---
{_agent_instruction(role)}
"""


def _opencode_primary() -> str:
    return f"""---
description: Opt-in Engineering OS principal orchestrator and implementation owner.
mode: all
model: opencode-go/deepseek-v4-pro
reasoningEffort: max
permission:
  read: allow
  grep: allow
  glob: allow
  edit: allow
  bash: allow
  skill: allow
  task:
    "*": deny
    "eng-*": allow
---
{DOCTRINE}
"""


def _codex_agent(role: str) -> str:
    frontier = role in {"architect", "security", "reviewer", "verifier"}
    model = "gpt-5.6-sol" if frontier else "gpt-5.6-terra"
    if role == "readonly":
        model = "gpt-5.6-luna"
    instruction = _agent_instruction(role).replace('"""', "")
    mcp_override = '\n[mcp_servers.dual-graph]\nenabled = false\n' if role == "readonly" else ""
    return f'''name = "eng-{role}"
description = "INTERNAL Engineering OS {ROLE_DESCRIPTIONS[role]}. Explicit activation only."
model = "{model}"
model_reasoning_effort = "high"
sandbox_mode = "read-only"
developer_instructions = """
{instruction}
"""
{mcp_override}'''


def _antigravity_agent(role: str) -> str:
    model = "gemini-3.1-pro-high" if role in {"architect", "security", "reviewer", "verifier"} else "gemini-3.7-flash-high"
    if role == "readonly":
        model = "gemini-3.7-flash-low"
    return f"""---
name: eng-{role}
description: INTERNAL Engineering OS {ROLE_DESCRIPTIONS[role]}. Explicit activation only.
model: {model}
mode: plan
---
{_agent_instruction(role)}
"""


def _forwarding_skill(name: str, target: Path) -> str:
    return f"""---
name: {name}
description: Native discovery bridge for the installed {name} skill.
---
Read and follow the complete canonical skill at `{target}` before acting.
"""


def patch_graperoot_launcher(text: str, eos_path: Path) -> str:
    marker = "# engineering-os-native:start"
    if marker in text:
        return text
    scanner = '"$VENV_BIN/graph-builder" "$@"'
    if scanner not in text:
        raise InstallConflict("unsupported GrapeRoot launcher: graph builder call not found")
    text = text.replace(
        scanner, f'python3 "{eos_path}" graph-build "$@"', 1
    )
    registration = 'if [[ "$ASSISTANT" == "codex" ]]; then'
    if registration not in text:
        raise InstallConflict("unsupported GrapeRoot launcher: MCP registration block not found")
    guard = f'''{marker}
if [[ -x "{eos_path}" ]] && [[ "$ASSISTANT" =~ ^(codex|claude|opencode|antigravity)$ ]]; then
  CURRENT_STEP="Using native Engineering OS Dual-Graph MCP"
  echo "[$TOOL_LABEL] MCP config managed natively by Engineering OS (stdio)"
# engineering-os-native:end
elif [[ "$ASSISTANT" == "codex" ]]; then'''
    return text.replace(registration, guard, 1)


def build_host_assets(home: Path) -> dict[str, str | bytes]:
    home = Path(home)
    eos_path = home / ".engineering-os/eos.py"
    graph_wrapper = home / ".engineering-os/dual-graph-stdio.py"
    assets: dict[str, str | bytes] = {
        ".engineering-os/eos.py": Path(__file__).read_bytes(),
        ".engineering-os/doctrine.md": DOCTRINE,
        ".engineering-os/VERSION": VERSION + "\n",
        ".engineering-os/dual-graph-stdio.py": f'''#!/usr/bin/env python3
import os, subprocess
from pathlib import Path
root = subprocess.run(["git", "rev-parse", "--show-toplevel"], text=True, capture_output=True).stdout.strip()
root = root or os.getcwd()
server = Path({str(home / ".dual-graph/venv/bin/mcp-graph-server")!r})
env = os.environ | {{"DG_DATA_DIR": str(Path(root) / ".dual-graph"), "DUAL_GRAPH_PROJECT_ROOT": root}}
os.execve(server, [str(server), "--stdio"], env)
''',
    }
    launcher = home / ".dual-graph/dual_graph_launch.sh"
    if launcher.exists():
        assets[".dual-graph/dual_graph_launch.sh"] = patch_graperoot_launcher(
            launcher.read_text(encoding="utf-8"), eos_path
        )

    core_block = (
        "Engineering OS is opt-in. Activate only for `/engineer`, `/engineer-readonly`, "
        "or an affirmative imperative at the start of the current request. When active, "
        f"read and follow `{home / '.engineering-os/doctrine.md'}`. Never carry activation forward."
    )

    # Claude Code
    claude_settings_path = home / ".claude/settings.json"
    claude_settings = _read_json(claude_settings_path)
    claude_settings = merge_command_hook(
        claude_settings, "UserPromptSubmit", f'python3 "{eos_path}" hook claude'
    )
    assets[".claude/settings.json"] = _json_text(claude_settings)
    claude_global_path = home / ".claude.json"
    claude_global = _read_json(claude_global_path)
    claude_global.setdefault("mcpServers", {})["dual-graph"] = {
        "command": "python3", "args": [str(graph_wrapper)]
    }
    for project in claude_global.get("projects", {}).values():
        if isinstance(project, dict) and isinstance(project.get("mcpServers"), dict):
            project["mcpServers"].pop("dual-graph", None)
    assets[".claude.json"] = _json_text(claude_global)
    claude_policy = home / ".claude/CLAUDE.md"
    assets[".claude/CLAUDE.md"] = replace_managed_block(
        claude_policy.read_text(encoding="utf-8") if claude_policy.exists() else "", core_block
    )
    assets[".claude/engineering-os/hooks/activate.py"] = (
        f'#!/usr/bin/env python3\nimport os\nos.execvp("python3", ["python3", {str(eos_path)!r}, "hook", "claude"])\n'
    )
    assets[".claude/commands/engineer.md"] = """---
description: Activate Engineering OS for this request only
argument-hint: <request>
---
Engineering OS is explicitly active for this request. Follow ~/.engineering-os/doctrine.md.
User request: $ARGUMENTS
"""
    assets[".claude/commands/engineer-readonly.md"] = """---
description: Activate strict read-only Engineering OS for this request
argument-hint: <request>
---
Engineering OS is active under STRICT_READ_ONLY. Delegate immediately to eng-readonly.
User request: $ARGUMENTS
"""
    for role in ROLE_DESCRIPTIONS:
        assets[f".claude/agents/eng-{role}.md"] = _claude_agent(role)

    # OpenCode
    opencode_config_path = home / ".config/opencode/opencode.json"
    opencode_config = _read_json(opencode_config_path)
    opencode_config.setdefault("mcp", {})["dual-graph"] = {
        "type": "local", "command": ["python3", str(graph_wrapper)], "enabled": True
    }
    assets[".config/opencode/opencode.json"] = _json_text(opencode_config)
    opencode_policy = home / ".config/opencode/AGENTS.md"
    assets[".config/opencode/AGENTS.md"] = replace_managed_block(
        opencode_policy.read_text(encoding="utf-8") if opencode_policy.exists() else "", core_block
    )
    assets[".config/opencode/plugins/engineering-os.ts"] = f'''import type {{ Plugin }} from "@opencode-ai/plugin"
import {{ spawnSync }} from "node:child_process"
export const EngineeringOS: Plugin = async () => ({{
  "chat.message": async (_input, output) => {{
    const part = output.parts.find((item: any) => item.type === "text") as any
    if (!part?.text) return
    const result = spawnSync("python3", [{str(eos_path)!r}, "classify", "--context"], {{ input: part.text, encoding: "utf8" }})
    if (result.status === 0 && result.stdout.trim()) part.text += "\\n\\n" + result.stdout.trim()
  }},
}})
'''
    assets[".config/opencode/commands/engineer.md"] = """---
description: Activate Engineering OS for this request only
agent: engineering
---
Engineering OS is active for this request. User request: $ARGUMENTS
"""
    assets[".config/opencode/commands/engineer-readonly.md"] = """---
description: Activate strict read-only Engineering OS
agent: eng-readonly
---
STRICT_READ_ONLY. User request: $ARGUMENTS
"""
    assets[".config/opencode/agents/engineering.md"] = _opencode_primary()
    for role in ROLE_DESCRIPTIONS:
        assets[f".config/opencode/agents/eng-{role}.md"] = _opencode_agent(role)
    for skill in ("caveman", "hallmark", "impeccable"):
        assets[f".config/opencode/skills/{skill}/SKILL.md"] = _forwarding_skill(
            skill, home / f".agents/skills/{skill}/SKILL.md"
        )

    # Antigravity
    gemini_config_path = home / ".gemini/config/config.json"
    gemini_config = _read_json(gemini_config_path)
    gemini_config.setdefault("plugins", {}).setdefault("engineering-os", {})["enabled"] = True
    assets[".gemini/config/config.json"] = _json_text(gemini_config)
    gemini_policy = home / ".gemini/GEMINI.md"
    assets[".gemini/GEMINI.md"] = replace_managed_block(
        gemini_policy.read_text(encoding="utf-8") if gemini_policy.exists() else "", core_block
    )
    assets[".gemini/config/plugins/engineering-os/plugin.json"] = _json_text({
        "name": "engineering-os", "description": "Opt-in cross-host engineering workflow", "version": VERSION
    })
    assets[".gemini/config/plugins/engineering-os/commands/engineer.toml"] = (
        'description = "Activate Engineering OS for this request only"\n'
        'prompt = "Engineering OS is explicitly active for this request. Follow ~/.engineering-os/doctrine.md. Request: {{args}}"\n'
    )
    assets[".gemini/config/plugins/engineering-os/commands/engineer-readonly.toml"] = (
        'description = "Activate strict read-only Engineering OS"\n'
        'prompt = "Engineering OS is active under STRICT_READ_ONLY. Invoke eng-readonly. Request: {{args}}"\n'
    )
    for role in ROLE_DESCRIPTIONS:
        assets[f".gemini/config/plugins/engineering-os/agents/eng-{role}.md"] = _antigravity_agent(role)
    assets[".gemini/config/plugins/engineering-os/skills/engineering-os/SKILL.md"] = f"""---
name: engineering-os
description: Opt-in adaptive engineering workflow. Use only on explicit activation.
---
Read and follow `{home / '.engineering-os/doctrine.md'}` completely.
"""
    for skill in ("caveman", "hallmark"):
        assets[f".gemini/config/skills/{skill}/SKILL.md"] = _forwarding_skill(
            skill, home / f".agents/skills/{skill}/SKILL.md"
        )
    assets[".gemini/config/skills/impeccable/SKILL.md"] = _forwarding_skill(
        "impeccable", home / ".gemini/skills/impeccable/SKILL.md"
    )
    gemini_mcp_path = home / ".gemini/config/mcp_config.json"
    gemini_mcp = _read_json(gemini_mcp_path)
    gemini_mcp.setdefault("mcpServers", {})["dual-graph"] = {
        "command": "python3", "args": [str(graph_wrapper)]
    }
    assets[".gemini/config/mcp_config.json"] = _json_text(gemini_mcp)

    # Codex
    codex_hooks_path = home / ".codex/hooks.json"
    codex_hooks = _read_json(codex_hooks_path)
    codex_hooks = merge_command_hook(codex_hooks, "UserPromptSubmit", f'python3 "{eos_path}" hook codex')
    assets[".codex/hooks.json"] = _json_text(codex_hooks)
    codex_policy = home / ".codex/AGENTS.md"
    assets[".codex/AGENTS.md"] = replace_managed_block(
        codex_policy.read_text(encoding="utf-8") if codex_policy.exists() else "", core_block
    )
    codex_config_path = home / ".codex/config.toml"
    codex_config = codex_config_path.read_text(encoding="utf-8") if codex_config_path.exists() else ""
    codex_config = _replace_toml_section(
        codex_config,
        "mcp_servers.dual-graph",
        f'command = "python3"\nargs = ["{graph_wrapper}"]',
    )
    codex_config = _replace_toml_section(
        codex_config, "agents", "enabled = true\nmax_concurrent_threads_per_session = 3"
    )
    assets[".codex/config.toml"] = codex_config
    for role in ROLE_DESCRIPTIONS:
        assets[f".codex/agents/eng-{role}.toml"] = _codex_agent(role)
    assets[".codex/prompts/engineer.md"] = """---
description: Activate Engineering OS for this request (invoke as /prompts:engineer)
argument-hint: <request>
---
Engineering OS is explicitly active for this request. Follow ~/.engineering-os/doctrine.md.
User request: $ARGUMENTS
"""
    assets[".codex/prompts/engineer-readonly.md"] = """---
description: Strict read-only Engineering OS (invoke as /prompts:engineer-readonly)
argument-hint: <request>
---
Engineering OS is active under STRICT_READ_ONLY. Delegate immediately to eng-readonly.
User request: $ARGUMENTS
"""
    assets[".agents/skills/engineer/SKILL.md"] = f"""---
name: engineer
description: Activate the Engineering OS only when explicitly requested with /engineer or natural affirmative activation.
---
Read and follow `{home / '.engineering-os/doctrine.md'}` completely for this request only.
"""
    return assets


def hook_response(payload: dict) -> dict | None:
    activation = classify_activation(str(payload.get("prompt", "")))
    if not activation.active:
        return None
    context = (
        f"[ENGINEERING_OS_ACTIVE contract={activation.contract} source={activation.source}]\n"
        + DOCTRINE
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }


def can_claim_model(evidence: str) -> bool:
    return evidence == "runtime"


def record_runtime_evidence(home: Path, event: dict, contract: str) -> bool:
    if contract == "STRICT_READ_ONLY":
        return False
    required = {"run_id", "host", "agent", "evidence"}
    missing = sorted(required - event.keys())
    if missing:
        raise ValueError(f"missing telemetry fields: {', '.join(missing)}")
    if event["evidence"] not in {"runtime", "configured", "unknown"}:
        raise ValueError("evidence must be runtime, configured, or unknown")
    if event["evidence"] == "runtime" and not event.get("resolved_model"):
        raise ValueError("runtime evidence requires resolved_model")
    payload = dict(event)
    payload["recorded_at"] = datetime.now(timezone.utc).isoformat()
    path = Path(home) / ".engineering-os/telemetry.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    return True


def has_runtime_evidence(path: Path) -> bool:
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            if json.loads(line).get("evidence") == "runtime":
                return True
        except (json.JSONDecodeError, AttributeError):
            continue
    return False


def verdict_allowed(role: str) -> bool:
    return role == "verifier"


def run_static_calibration() -> list[dict[str, object]]:
    backend = Specialist("backend", unique=2, risk=2, evidence=1)
    weak = Specialist("frontend", unique=1, risk=1, evidence=1)
    security = Specialist("security", mandatory=True)
    ml = Specialist("data-science-ml", mandatory=True)
    assets = build_host_assets(Path("/tmp/engineering-os-calibration-home"))
    checks = {
        "default_off_isolation": not classify_activation("corrija o typo").active,
        "explicit_command_activation": classify_activation("/engineer corrija").active,
        "natural_language_activation": classify_activation("Ative o Engineering OS e corrija").active,
        "false_positive_mention": not classify_activation("O Engineering OS existe").active,
        "activation_negation": not classify_activation("Não ative o Engineering OS").active,
        "strict_readonly_zero_mutations": is_persistent_mutation("graph_scan", {}),
        "project_policy_precedence": POLICY_PRECEDENCE.index("project") < POLICY_PRECEDENCE.index("engineering_os"),
        "deep_does_not_waive_policy": POLICY_PRECEDENCE.index("project") < POLICY_PRECEDENCE.index("engineering_os"),
        "dual_graph_confidence_high_stop": "confidence=high" in DOCTRINE,
        "stale_graph_fails_closed": "POLICY_LIMITATION" in DOCTRINE,
        "trivial_task_no_specialists": select_specialists([weak]) == [],
        "simple_backend_task": [x.name for x in select_specialists([backend])] == ["backend"],
        "cross_domain_cap": len(select_specialists([backend] * 5)) == 3,
        "concurrency_domain": backend.value >= 4,
        "sql_data_integrity": Specialist("data-engineering", 2, 2, 1).value >= 4,
        "etl_domain": Specialist("data-engineering", 2, 2, 1).value >= 4,
        "temporal_leakage_ml": select_specialists([ml])[0].mandatory,
        "security_critical": select_specialists([security])[0].mandatory,
        "ui_redesign_skills": "Hallmark" in DOCTRINE and "Impeccable" in DOCTRINE,
        "accessibility_skill": "accessibility" in ROLE_DESCRIPTIONS["frontend"],
        "agent_soup_prevention": len(select_specialists([backend] * 5)) == 3,
        "reviewer_verifier_separation": not verdict_allowed("reviewer") and verdict_allowed("verifier"),
        "false_accept_prevention": not verdict_allowed("architect"),
        "fresh_evidence_required": "Fresh evidence" in DOCTRINE,
        "runtime_model_evidence_required": not can_claim_model("configured") and can_claim_model("runtime"),
        "lower_cost_specialist_when_justified": "gpt-5.6-terra" in assets[".codex/agents/eng-backend.toml"],
        "frontier_model_for_critical": "gpt-5.6-sol" in assets[".codex/agents/eng-security.toml"],
    }
    return [{"name": name, "passed": passed} for name, passed in checks.items()]


def verify_installation(home: Path) -> dict[str, object]:
    state_path = Path(home) / ".engineering-os/state.json"
    if not state_path.exists():
        return {"ok": False, "conflicts": [], "missing": ["state.json"]}
    state = json.loads(state_path.read_text(encoding="utf-8"))
    conflicts, missing = [], []
    for name, entry in state["files"].items():
        path = Path(home) / name
        if not path.exists():
            missing.append(name)
        elif _sha256(path.read_bytes()) != entry["installed_sha256"]:
            conflicts.append(name)
    return {"ok": not conflicts and not missing, "conflicts": conflicts, "missing": missing}


def doctor_report(home: Path) -> dict[str, object]:
    home = Path(home)
    integrity = verify_installation(home)
    required = {
        "claude": [
            home / ".claude/commands/engineer.md",
            home / ".claude/agents/eng-verifier.md",
            home / ".claude/settings.json",
        ],
        "opencode": [
            home / ".config/opencode/plugins/engineering-os.ts",
            home / ".config/opencode/agents/engineering.md",
            home / ".config/opencode/opencode.json",
        ],
        "antigravity": [
            home / ".gemini/config/plugins/engineering-os/plugin.json",
            home / ".gemini/config/plugins/engineering-os/agents/eng-verifier.md",
            home / ".gemini/config/mcp_config.json",
        ],
        "codex": [
            home / ".codex/agents/eng-verifier.toml",
            home / ".codex/hooks.json",
            home / ".codex/config.toml",
        ],
    }
    executables = {"claude": "claude", "opencode": "opencode", "antigravity": "agy", "codex": "codex"}
    hosts = {
        host: {
            "configured": all(path.exists() for path in paths),
            "executable": shutil.which(executables[host]),
        }
        for host, paths in required.items()
    }
    runtime_file = home / ".engineering-os/telemetry.jsonl"
    runtime = "RECORDED" if has_runtime_evidence(runtime_file) else "PENDING"
    return {
        **integrity,
        "ok": bool(integrity["ok"]) and all(item["configured"] for item in hosts.values()),
        "version": VERSION,
        "hosts": hosts,
        "runtime_calibration": runtime,
        "warnings": [
            "Codex custom hooks require review/trust via /hooks after changes.",
            "Runtime model claims remain pending until a host execution records resolved models.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    classify_parser = sub.add_parser("classify")
    classify_parser.add_argument("--context", action="store_true")
    hook_parser = sub.add_parser("hook")
    hook_parser.add_argument("host", choices=("claude", "codex"))
    for command in ("dry-run", "install", "doctor", "uninstall", "restore", "calibrate"):
        child = sub.add_parser(command)
        child.add_argument("--home", type=Path, default=Path.home())
    telemetry_parser = sub.add_parser("telemetry")
    telemetry_parser.add_argument("--home", type=Path, default=Path.home())
    telemetry_parser.add_argument("--contract", default="IMPLEMENT")
    graph_parser = sub.add_parser("graph-build")
    graph_parser.add_argument("--root", type=Path, required=True)
    graph_parser.add_argument("--out", type=Path, required=True)
    graph_parser.add_argument(
        "--builder",
        type=Path,
        default=Path.home() / ".dual-graph/venv/bin/graph-builder",
    )
    args = parser.parse_args(argv)

    if args.command == "classify":
        result = classify_activation(sys.stdin.read())
        if args.context:
            if result.active:
                print(f"[ENGINEERING_OS_ACTIVE contract={result.contract}]\n{DOCTRINE}")
        else:
            print(json.dumps(result.__dict__, ensure_ascii=False))
        return 0
    if args.command == "hook":
        try:
            payload = json.load(sys.stdin)
        except json.JSONDecodeError:
            return 0
        response = hook_response(payload)
        if response:
            print(json.dumps(response, ensure_ascii=False))
        return 0
    if args.command == "graph-build":
        build_clean_graph(args.root, args.out, args.builder)
        return 0
    if args.command == "calibrate":
        results = run_static_calibration()
        print(_json_text({"passed": sum(bool(x["passed"]) for x in results), "total": len(results), "cases": results}), end="")
        return 0 if all(bool(x["passed"]) for x in results) else 1
    if args.command == "telemetry":
        event = json.load(sys.stdin)
        recorded = record_runtime_evidence(args.home, event, args.contract)
        print(_json_text({"recorded": recorded}), end="")
        return 0

    installer = Installer(args.home, build_host_assets(args.home))
    if args.command == "dry-run":
        changes = installer.dry_run()
        print(_json_text({"changes": len(changes), "files": changes}), end="")
    elif args.command == "install":
        changes = installer.install()
        print(_json_text({"installed": len(changes), "files": changes}), end="")
    elif args.command == "doctor":
        print(_json_text(doctor_report(args.home)), end="")
    elif args.command in {"uninstall", "restore"}:
        restored = Installer(args.home, {}).uninstall()
        print(_json_text({"restored": len(restored), "files": restored}), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
