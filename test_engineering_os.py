import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import engineering_os as eos


class ActivationTests(unittest.TestCase):
    def test_explicit_command_activates(self):
        result = eos.classify_activation("/engineer Refatore o parser")
        self.assertTrue(result.active)
        self.assertEqual(result.contract, "IMPLEMENT")
        self.assertEqual(result.request, "Refatore o parser")

    def test_explicit_readonly_command_activates_readonly(self):
        result = eos.classify_activation("/engineer-readonly Audite o fluxo")
        self.assertTrue(result.active)
        self.assertEqual(result.contract, "STRICT_READ_ONLY")

    def test_command_names_require_an_exact_boundary(self):
        for prompt in ("/engineering faça algo", "/engineerish faça algo", "/engineer-readonlyx audite"):
            with self.subTest(prompt=prompt):
                self.assertFalse(eos.classify_activation(prompt).active)

    def test_engineer_command_honors_readonly_language_in_request(self):
        result = eos.classify_activation("/engineer Não altere nada; apenas audite")
        self.assertEqual(result.contract, "STRICT_READ_ONLY")


class RoutingTests(unittest.TestCase):
    def test_value_threshold_and_stage_cap_select_only_useful_specialists(self):
        candidates = [
            eos.Specialist("backend", unique=2, risk=2, evidence=1, cost=0),
            eos.Specialist("frontend", unique=1, risk=1, evidence=1, cost=0),
            eos.Specialist("data", unique=2, risk=2, evidence=1, cost=1),
            eos.Specialist("uiux", unique=2, risk=1, evidence=1, cost=0),
        ]
        selected = eos.select_specialists(candidates)
        self.assertEqual([item.name for item in selected], ["backend", "data", "uiux"])

    def test_mandatory_security_bypasses_value_threshold(self):
        candidates = [eos.Specialist("security", unique=1, risk=1, mandatory=True)]
        self.assertEqual(eos.select_specialists(candidates)[0].name, "security")

    def test_risk_depth_boundaries_are_stable(self):
        self.assertEqual(eos.depth_for_risk(0), "LITE")
        self.assertEqual(eos.depth_for_risk(9), "LITE")
        self.assertEqual(eos.depth_for_risk(10), "STANDARD")
        self.assertEqual(eos.depth_for_risk(20), "STANDARD")
        self.assertEqual(eos.depth_for_risk(21), "DEEP")
        self.assertEqual(eos.depth_for_risk(41), "CRITICAL")
        with self.assertRaises(ValueError):
            eos.depth_for_risk(42)


class ReadOnlyTests(unittest.TestCase):
    def test_mutating_tools_are_blocked(self):
        cases = (
            ("Write", {}),
            ("Bash", {"command": "pytest --snapshot-update"}),
            ("graph_scan", {}),
            ("graph_add_memory", {}),
            ("git", {"args": "commit -am fix"}),
        )
        for tool, payload in cases:
            with self.subTest(tool=tool):
                self.assertTrue(eos.is_persistent_mutation(tool, payload))

    def test_proven_read_tools_are_allowed(self):
        for tool, payload in (
            ("Read", {"file_path": "README.md"}),
            ("graph_continue", {}),
            ("graph_read", {"file": "README.md"}),
            ("Bash", {"command": "git status --short"}),
        ):
            with self.subTest(tool=tool):
                self.assertFalse(eos.is_persistent_mutation(tool, payload))

    def test_unknown_shell_commands_fail_closed(self):
        self.assertTrue(
            eos.is_persistent_mutation("Bash", {"command": "python -m pytest -q"})
        )

    def test_shell_metacharacters_fail_closed_even_without_spaces(self):
        for command in ("sed -n 1p file>out", "rg secret|tee out", "ls;touch out", "rg $(touch out)"):
            with self.subTest(command=command):
                self.assertTrue(eos.is_persistent_mutation("Bash", {"command": command}))

    def test_affirmative_natural_language_activates(self):
        for prompt in (
            "Ative o Engineering OS e revise a API",
            "Use o modo engineer para corrigir o bug",
            "Activate Engineering OS and review the API",
            "Run engineer mode for this task",
        ):
            with self.subTest(prompt=prompt):
                self.assertTrue(eos.classify_activation(prompt).active)

    def test_negation_question_quote_and_mentions_stay_off(self):
        for prompt in (
            "Não ative o Engineering OS",
            "Do not use Engineering OS",
            "Você acha que devo usar o modo engineer?",
            'Documente o exemplo "Ative o Engineering OS"',
            "O Engineering OS tem reviewer e verifier",
            "Sem usar o modo engineer, revise isto",
        ):
            with self.subTest(prompt=prompt):
                self.assertFalse(eos.classify_activation(prompt).active)

    def test_natural_readonly_request_is_detected(self):
        result = eos.classify_activation(
            "Ative o Engineering OS em modo somente leitura e audite a API"
        )
        self.assertTrue(result.active)
        self.assertEqual(result.contract, "STRICT_READ_ONLY")


class LifecycleTests(unittest.TestCase):
    def test_managed_block_preserves_user_content_and_is_idempotent(self):
        original = "# User policy\nKeep this.\n"
        first = eos.replace_managed_block(original, "Engineering OS is opt-in.")
        second = eos.replace_managed_block(first, "Engineering OS is opt-in.")
        self.assertEqual(first, second)
        self.assertTrue(first.startswith(original))
        self.assertEqual(eos.remove_managed_block(first), original)

    def test_toml_section_replacement_is_idempotent_and_keeps_other_sections(self):
        text = "[existing]\nkeep = true\n"
        first = eos._replace_toml_section(text, "agents", "enabled = true")
        first = eos._replace_toml_section(first, "mcp_servers.dual-graph", 'command = "python3"')
        second = eos._replace_toml_section(first, "agents", "enabled = true")
        second = eos._replace_toml_section(second, "mcp_servers.dual-graph", 'command = "python3"')
        self.assertEqual(first, second)
        self.assertIn("[existing]\nkeep = true", second)
        self.assertIn("[agents]\nenabled = true", second)
        self.assertIn('[mcp_servers.dual-graph]\ncommand = "python3"', second)

    def test_toml_section_body_may_contain_backslash_paths(self):
        body = 'args = ["C:\\Users\\dev\\.engineering-os\\wrap.py"]'
        text = "[mcp_servers.dual-graph]\nold = 1\n\n[agents]\nenabled = true\n"
        replaced = eos._replace_toml_section(text, "mcp_servers.dual-graph", body)
        self.assertIn(body, replaced)
        self.assertIn("[agents]\nenabled = true", replaced)

    def test_reinstall_reports_no_pending_changes(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            eos.Installer(home, eos.build_host_assets(home)).install()
            self.assertEqual(eos.Installer(home, eos.build_host_assets(home)).dry_run(), [])

    def test_hook_merge_preserves_existing_hooks_and_deduplicates(self):
        settings = {"model": "opus", "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "existing"}]}]}}
        merged = eos.merge_command_hook(settings, "UserPromptSubmit", "python3 /hook.py")
        merged = eos.merge_command_hook(merged, "UserPromptSubmit", "python3 /hook.py")
        commands = [hook["command"] for group in merged["hooks"]["UserPromptSubmit"] for hook in group["hooks"]]
        self.assertEqual(commands, ["existing", "python3 /hook.py"])
        self.assertEqual(merged["model"], "opus")

    def test_dry_run_does_not_write_and_install_is_reversible(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            policy = home / ".codex" / "AGENTS.md"
            policy.parent.mkdir()
            policy.write_text("user policy\n", encoding="utf-8")
            assets = {
                ".codex/AGENTS.md": eos.replace_managed_block(
                    policy.read_text(encoding="utf-8"), "managed"
                ),
                ".codex/agents/eng-verifier.toml": "name = \"eng-verifier\"\n",
            }
            installer = eos.Installer(home, assets)

            plan = installer.dry_run()
            self.assertEqual(len(plan), 2)
            self.assertFalse((home / ".engineering-os").exists())

            first = installer.install()
            second = installer.install()
            self.assertEqual(len(first), 2)
            self.assertEqual(second, [])
            self.assertIn("managed", policy.read_text(encoding="utf-8"))

            installer.uninstall()
            self.assertEqual(policy.read_text(encoding="utf-8"), "user policy\n")
            self.assertFalse((home / ".codex/agents/eng-verifier.toml").exists())

    def test_uninstall_refuses_to_overwrite_manual_edits(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            installer = eos.Installer(home, {"managed.txt": "installed\n"})
            installer.install()
            (home / "managed.txt").write_text("manual edit\n", encoding="utf-8")
            with self.assertRaises(eos.InstallConflict):
                installer.uninstall()

            state = json.loads((home / ".engineering-os/state.json").read_text())
            self.assertIn("managed.txt", state["files"])

    def test_install_preserves_existing_executable_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            launcher = home / "launcher.sh"
            launcher.write_text("old\n", encoding="utf-8")
            launcher.chmod(0o755)
            installer = eos.Installer(home, {"launcher.sh": "new\n"})
            installer.install()
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)
            installer.uninstall()
            self.assertEqual(launcher.read_text(), "old\n")
            self.assertEqual(launcher.stat().st_mode & 0o777, 0o755)

    def test_install_upgrades_unchanged_managed_files_and_keeps_original_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            target = home / "managed.txt"
            target.write_text("original\n", encoding="utf-8")
            eos.Installer(home, {"managed.txt": "v1\n"}).install()

            changed = eos.Installer(
                home, {"managed.txt": "v2\n", "new.txt": "new\n"}
            ).install()
            self.assertEqual(changed, ["managed.txt", "new.txt"])
            self.assertEqual(target.read_text(), "v2\n")

            eos.Installer(home, {}).uninstall()
            self.assertEqual(target.read_text(), "original\n")
            self.assertFalse((home / "new.txt").exists())

    def test_failed_install_rolls_back_every_file(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            first = home / "first.txt"
            second = home / "second.txt"
            first.write_text("first-original\n", encoding="utf-8")
            second.write_text("second-original\n", encoding="utf-8")
            real_write = eos._atomic_write

            def fail_second(path, data):
                if path == second:
                    raise OSError("simulated disk failure")
                real_write(path, data)

            with mock.patch.object(eos, "_atomic_write", side_effect=fail_second):
                with self.assertRaises(OSError):
                    eos.Installer(
                        home,
                        {"first.txt": "first-new\n", "second.txt": "second-new\n"},
                    ).install()

            self.assertEqual(first.read_text(), "first-original\n")
            self.assertEqual(second.read_text(), "second-original\n")
            self.assertFalse((home / ".engineering-os/state.json").exists())


class GraphHygieneTests(unittest.TestCase):
    def test_projection_contains_only_tracked_and_unignored_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitignore").write_text(".worktrees/\nupload/\n", encoding="utf-8")
            (root / "tracked.py").write_text("print('tracked')\n", encoding="utf-8")
            (root / "draft.py").write_text("print('draft')\n", encoding="utf-8")
            (root / ".worktrees/w1").mkdir(parents=True)
            (root / ".worktrees/w1/copy.py").write_text("bad\n", encoding="utf-8")
            (root / "upload").mkdir()
            (root / "upload/blob.csv").write_text("bad\n", encoding="utf-8")
            subprocess.run(["git", "add", ".gitignore", "tracked.py"], cwd=root, check=True)

            files = eos.graph_source_files(root)
            self.assertEqual(files, [Path(".gitignore"), Path("draft.py"), Path("tracked.py")])

            projection = Path(temp) / "projection"
            eos.create_graph_projection(root, projection)
            self.assertTrue((projection / "tracked.py").exists())
            self.assertTrue((projection / "draft.py").exists())
            self.assertFalse((projection / ".worktrees").exists())
            self.assertFalse((projection / "upload").exists())

    def test_clean_graph_rewrites_projection_root_to_real_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            root.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitignore").write_text("ignored/\n", encoding="utf-8")
            (root / "main.py").write_text("print(1)\n", encoding="utf-8")
            (root / "ignored").mkdir()
            (root / "ignored/bad.py").write_text("bad\n", encoding="utf-8")
            subprocess.run(["git", "add", ".gitignore", "main.py"], cwd=root, check=True)
            builder = base / "builder.py"
            builder.write_text(
                "#!/usr/bin/env python3\n"
                "import json,sys\nfrom pathlib import Path\n"
                "root=Path(sys.argv[sys.argv.index('--root')+1])\n"
                "out=Path(sys.argv[sys.argv.index('--out')+1])\n"
                "files=sorted(str(p.relative_to(root)) for p in root.rglob('*') if p.is_file())\n"
                "out.write_text(json.dumps({'root':str(root),'files':files}))\n",
                encoding="utf-8",
            )
            builder.chmod(0o755)
            output = base / "info_graph.json"

            eos.build_clean_graph(root, output, builder)

            graph = json.loads(output.read_text())
            # build_clean_graph resolves the root, so compare resolved paths: on macOS
            # tempfile hands back /var/... while the real path is /private/var/...
            self.assertEqual(graph["root"], str(root.resolve()))
            self.assertIn("main.py", graph["files"])
            self.assertNotIn("ignored/bad.py", graph["files"])

    def test_non_git_projects_fall_back_to_native_builder(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "plain"
            root.mkdir()
            (root / "main.py").write_text("print(1)\n", encoding="utf-8")
            builder = base / "builder.py"
            builder.write_text(
                "#!/usr/bin/env python3\n"
                "import json,sys\nfrom pathlib import Path\n"
                "root=Path(sys.argv[sys.argv.index('--root')+1])\n"
                "out=Path(sys.argv[sys.argv.index('--out')+1])\n"
                "out.write_text(json.dumps({'root':str(root),'files':['main.py']}))\n",
                encoding="utf-8",
            )
            builder.chmod(0o755)
            output = base / "info_graph.json"
            eos.build_clean_graph(root, output, builder)
            self.assertEqual(json.loads(output.read_text())["files"], ["main.py"])


class HostAssetTests(unittest.TestCase):
    def test_toml_section_replacement_is_byte_idempotent(self):
        initial = 'model = "gpt"\n'
        first = eos._replace_toml_section(initial, "agents", "enabled = true")
        second = eos._replace_toml_section(first, "agents", "enabled = true")
        self.assertEqual(first, second)

    def test_assets_cover_all_hosts_without_replacing_user_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / ".claude").mkdir()
            (home / ".claude/settings.json").write_text(
                json.dumps({"model": "opus", "enabledPlugins": {"user-plugin": True}}),
                encoding="utf-8",
            )
            (home / ".claude.json").write_text(
                json.dumps(
                    {
                        "user": "keep",
                        "projects": {
                            "/repo": {
                                "mcpServers": {
                                    "dual-graph": {"url": "http://127.0.0.1:9999/mcp"},
                                    "other": {"command": "other"},
                                }
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            (home / ".config/opencode").mkdir(parents=True)
            (home / ".config/opencode/opencode.json").write_text(
                json.dumps({"theme": "user-theme"}), encoding="utf-8"
            )
            (home / ".gemini/config").mkdir(parents=True)
            (home / ".gemini/config/config.json").write_text(
                json.dumps({"userSettings": {"custom": True}}), encoding="utf-8"
            )
            (home / ".gemini/config/mcp_config.json").write_text(
                json.dumps({"mcpServers": {"other": {"command": "other"}}}),
                encoding="utf-8",
            )
            (home / ".codex").mkdir()
            (home / ".codex/hooks.json").write_text(
                json.dumps({"hooks": {"Stop": []}}), encoding="utf-8"
            )
            (home / ".codex/AGENTS.md").write_text("@RTK.md\n", encoding="utf-8")

            assets = eos.build_host_assets(home)

            required = {
                ".claude/engineering-os/hooks/activate.py",
                ".claude/commands/engineer.md",
                ".config/opencode/plugins/engineering-os.ts",
                ".config/opencode/agents/engineering.md",
                ".gemini/config/plugins/engineering-os/plugin.json",
                ".gemini/config/plugins/engineering-os/commands/engineer.toml",
                ".codex/agents/eng-verifier.toml",
                ".codex/prompts/engineer.md",
                ".agents/skills/engineer/SKILL.md",
                ".engineering-os/dual-graph-stdio.py",
            }
            self.assertTrue(required.issubset(assets))
            self.assertEqual(json.loads(assets[".claude/settings.json"])["model"], "opus")
            self.assertTrue(
                json.loads(assets[".claude/settings.json"])["enabledPlugins"]["user-plugin"]
            )
            claude_mcp = json.loads(assets[".claude.json"])
            self.assertEqual(claude_mcp["user"], "keep")
            self.assertIn("dual-graph", claude_mcp["mcpServers"])
            self.assertNotIn(
                "dual-graph", claude_mcp["projects"]["/repo"]["mcpServers"]
            )
            self.assertIn("other", claude_mcp["projects"]["/repo"]["mcpServers"])
            self.assertEqual(
                json.loads(assets[".config/opencode/opencode.json"])["theme"],
                "user-theme",
            )
            self.assertTrue(
                json.loads(assets[".gemini/config/config.json"])["userSettings"]["custom"]
            )
            self.assertIn(
                "other", json.loads(assets[".gemini/config/mcp_config.json"])["mcpServers"]
            )

    def test_host_agents_use_economic_and_frontier_tiers(self):
        with tempfile.TemporaryDirectory() as temp:
            assets = eos.build_host_assets(Path(temp))
            self.assertIn("model: sonnet", assets[".claude/agents/eng-backend.md"])
            self.assertIn("model: opus", assets[".claude/agents/eng-verifier.md"])
            self.assertIn("gpt-5.6-terra", assets[".codex/agents/eng-backend.toml"])
            self.assertIn("gpt-5.6-sol", assets[".codex/agents/eng-verifier.toml"])
            self.assertIn("deepseek-v4-pro", assets[".config/opencode/agents/eng-verifier.md"])
            self.assertIn("gpt-5.6-luna", assets[".config/opencode/agents/eng-backend.md"])
            self.assertIn("gemini-3.1-pro-high", assets[".gemini/config/plugins/engineering-os/agents/eng-verifier.md"])
            self.assertIn("gemini-3.7-flash-high", assets[".gemini/config/plugins/engineering-os/agents/eng-backend.md"])
            self.assertIn("gemini-3.7-flash-low", assets[".gemini/config/plugins/engineering-os/agents/eng-readonly.md"])
            primary = assets[".config/opencode/agents/engineering.md"]
            self.assertIn("edit: allow", primary)
            self.assertIn("bash: allow", primary)
            self.assertIn('"eng-*": allow', primary)

    def test_readonly_agents_are_native_readonly(self):
        with tempfile.TemporaryDirectory() as temp:
            assets = eos.build_host_assets(Path(temp))
            self.assertIn("permissionMode: plan", assets[".claude/agents/eng-readonly.md"])
            codex_readonly = assets[".codex/agents/eng-readonly.toml"]
            self.assertIn("sandbox_mode = \"read-only\"", codex_readonly)
            self.assertIn("[mcp_servers.dual-graph]", codex_readonly)
            self.assertIn("enabled = false", codex_readonly)
            opencode_readonly = assets[".config/opencode/agents/eng-readonly.md"]
            self.assertIn("edit: deny", opencode_readonly)
            self.assertIn("graph_scan: deny", opencode_readonly)
            self.assertIn("graph_add_memory: deny", opencode_readonly)
            self.assertIn("graph_register_edit: deny", opencode_readonly)

    def test_graperoot_patch_is_idempotent_and_delegates_scan_and_mcp(self):
        launcher = """_run_graph_builder() {
  "$VENV_BIN/graph-builder" "$@"
}
if [[ "$ASSISTANT" == "codex" ]]; then
  register
elif [[ "$ASSISTANT" == "claude" ]]; then
  register
fi
"""
        first = eos.patch_graperoot_launcher(launcher, Path("/opt/eos.py"))
        second = eos.patch_graperoot_launcher(first, Path("/opt/eos.py"))
        self.assertEqual(first, second)
        self.assertIn('python3 "/opt/eos.py" graph-build "$@"', first)
        self.assertIn('if [[ -x "/opt/eos.py" ]]', first)
        self.assertIn('elif [[ "$ASSISTANT" == "codex" ]]', first)


class RuntimeInterfaceTests(unittest.TestCase):
    def test_hook_injects_context_only_when_activation_is_explicit(self):
        active = eos.hook_response(
            {"prompt": "Ative o Engineering OS em modo somente leitura e audite"}
        )
        inactive = eos.hook_response({"prompt": "Não ative o Engineering OS"})
        self.assertEqual(
            active["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit"
        )
        self.assertIn("STRICT_READ_ONLY", active["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(inactive)

    def test_calibration_suite_has_all_required_scenarios(self):
        results = eos.run_static_calibration()
        self.assertGreaterEqual(len(results), 27)
        self.assertTrue(all(case["passed"] for case in results), results)
        names = {case["name"] for case in results}
        self.assertIn("strict_readonly_zero_mutations", names)
        self.assertIn("runtime_model_evidence_required", names)
        self.assertIn("lower_cost_specialist_when_justified", names)

    def test_doctor_detects_installed_file_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            installer = eos.Installer(home, {"managed.txt": "installed\n"})
            installer.install()
            self.assertTrue(eos.verify_installation(home)["ok"])
            (home / "managed.txt").write_text("tampered\n", encoding="utf-8")
            report = eos.verify_installation(home)
            self.assertFalse(report["ok"])
            self.assertEqual(report["conflicts"], ["managed.txt"])

    def test_doctor_reports_each_host_and_runtime_calibration_state(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            eos.Installer(home, eos.build_host_assets(home)).install()
            report = eos.doctor_report(home)
            self.assertTrue(report["ok"])
            self.assertEqual(
                set(report["hosts"]), {"claude", "opencode", "antigravity", "codex"}
            )
            self.assertTrue(all(host["configured"] for host in report["hosts"].values()))
            self.assertEqual(report["runtime_calibration"], "PENDING")

    def test_doctor_requires_actual_runtime_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            eos.Installer(home, eos.build_host_assets(home)).install()
            eos.record_runtime_evidence(
                home,
                {
                    "run_id": "configured-only",
                    "host": "codex",
                    "agent": "eng-backend",
                    "evidence": "configured",
                },
                "IMPLEMENT",
            )
            self.assertEqual(eos.doctor_report(home)["runtime_calibration"], "PENDING")
            eos.record_runtime_evidence(
                home,
                {
                    "run_id": "runtime",
                    "host": "codex",
                    "agent": "eng-backend",
                    "resolved_model": "gpt-5.6-terra",
                    "evidence": "runtime",
                },
                "IMPLEMENT",
            )
            self.assertEqual(eos.doctor_report(home)["runtime_calibration"], "RECORDED")

    def test_cli_classify_and_lifecycle(self):
        script = Path(__file__).with_name("engineering_os.py")
        active = subprocess.run(
            ["python3", script, "classify", "--context"],
            input="Ative o Engineering OS e revise",
            text=True,
            capture_output=True,
            check=True,
        )
        inactive = subprocess.run(
            ["python3", script, "classify", "--context"],
            input="Não ative o Engineering OS",
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("ENGINEERING_OS_ACTIVE", active.stdout)
        self.assertEqual(inactive.stdout, "")

        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            dry = subprocess.run(
                ["python3", script, "dry-run", "--home", str(home)],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertGreater(json.loads(dry.stdout)["changes"], 20)
            self.assertFalse((home / ".engineering-os").exists())

            subprocess.run(
                ["python3", script, "install", "--home", str(home)],
                text=True,
                capture_output=True,
                check=True,
            )
            doctor = subprocess.run(
                ["python3", script, "doctor", "--home", str(home)],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertTrue(json.loads(doctor.stdout)["ok"])

    def test_runtime_telemetry_is_persisted_but_readonly_never_writes(self):
        event = {
            "run_id": "run-1",
            "host": "codex",
            "agent": "eng-backend",
            "requested_model": "gpt-5.6-terra",
            "resolved_model": "gpt-5.6-terra",
            "evidence": "runtime",
            "reason": "CALL value=5",
        }
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            self.assertFalse(
                eos.record_runtime_evidence(home, event, "STRICT_READ_ONLY")
            )
            self.assertFalse((home / ".engineering-os/telemetry.jsonl").exists())
            self.assertTrue(eos.record_runtime_evidence(home, event, "IMPLEMENT"))
            recorded = json.loads(
                (home / ".engineering-os/telemetry.jsonl").read_text().strip()
            )
            self.assertEqual(recorded["resolved_model"], "gpt-5.6-terra")
            self.assertTrue(eos.can_claim_model(recorded["evidence"]))

    def test_runtime_telemetry_rejects_fabricated_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                eos.record_runtime_evidence(
                    Path(temp),
                    {"run_id": "x", "host": "codex", "agent": "a", "evidence": "claimed"},
                    "IMPLEMENT",
                )


if __name__ == "__main__":
    unittest.main()
