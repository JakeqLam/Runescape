"""Tests for launching RuneLite developer mode from the control panel."""

from __future__ import annotations

import time
from pathlib import Path

from opencvbot import runelite


def _make_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    repo = tmp_path / "repository2"
    repo.mkdir()
    (repo / "client-1.13.10.jar").write_bytes(b"client")
    (repo / "guice-4.1.0-no_aop.jar").write_bytes(b"guice")
    import zipfile

    with zipfile.ZipFile(repo / "runelite-api-1.13.10-runtime.jar", "w") as zf:
        zf.writestr("net/runelite/api/RuntimeOnly.class", b"runtime")
    side = tmp_path / "sideloaded-plugins"
    libs = tmp_path / "target-lens-libs"
    return repo, side, libs


def _agent(tmp_path: Path) -> Path:
    agent = tmp_path / "target-lens-agent.jar"
    agent.write_bytes(b"agent")
    return agent


def test_ensure_plugin_installed_copies_bundle(tmp_path: Path) -> None:
    bundled = tmp_path / "bundled.jar"
    bundled.write_bytes(b"plugin-v1")
    side = tmp_path / "sideloaded"
    target = runelite.ensure_plugin_installed(bundled, side)
    assert target == side / "target-lens.jar"
    assert target.read_bytes() == b"plugin-v1"
    # Same bytes: no rewrite needed (mtime unchanged).
    before = target.stat().st_mtime_ns
    runelite.ensure_plugin_installed(bundled, side)
    assert target.stat().st_mtime_ns == before
    # New bundled version replaces the installed jar.
    bundled.write_bytes(b"plugin-v2")
    runelite.ensure_plugin_installed(bundled, side)
    assert target.read_bytes() == b"plugin-v2"


def test_runtime_jars_downloads_missing_extras_and_orders_them(tmp_path: Path) -> None:
    repo, _side, libs = _make_repo(tmp_path)
    downloads: list[tuple[str, Path]] = []

    def fake_fetcher(url: str, destination: Path) -> bool:
        downloads.append((url, destination))
        if "runelite-api" in url:
            import zipfile

            with zipfile.ZipFile(destination, "w") as zf:
                zf.writestr("net/runelite/api/RuntimeOnly.class", b"runtime")
                zf.writestr("net/runelite/api/gameval/VarbitID.class", b"extra")
        else:
            destination.write_bytes(b"downloaded")
        return True

    jars, warnings = runelite.ensure_runtime_jars(repo, libs, fetcher=fake_fetcher)
    assert warnings == []
    names = [jar.name for jar in jars]
    assert names[0] == "jagexauth-0.3.jar"
    assert "runelite-api-1.13.10.jar" in names
    assert names.index("runelite-api-1.13.10.jar") < names.index("client-1.13.10.jar")
    urls = [url for url, _dest in downloads]
    assert any("jagexauth/0.3/jagexauth-0.3.jar" in url for url in urls)
    assert any("/runelite-api/1.13.10/runelite-api-1.13.10.jar" in url for url in urls)
    extra_jar = libs / "runelite-api-extra-1.13.10.jar"
    assert extra_jar.is_file()
    import zipfile

    with zipfile.ZipFile(extra_jar) as zf:
        names_in_extra = set(zf.namelist())
    assert "net/runelite/api/gameval/VarbitID.class" in names_in_extra
    assert "net/runelite/api/RuntimeOnly.class" not in names_in_extra
    # Second call reuses the downloaded extras (no further downloads).
    downloads.clear()
    jars2, warnings2 = runelite.ensure_runtime_jars(repo, libs, fetcher=fake_fetcher)
    assert downloads == [] and warnings2 == []
    assert [jar.name for jar in jars2] == names


def test_runtime_jars_reports_download_failures(tmp_path: Path) -> None:
    repo, _side, libs = _make_repo(tmp_path)

    def failing_fetcher(url: str, destination: Path) -> bool:
        return False

    jars, warnings = runelite.ensure_runtime_jars(repo, libs, fetcher=failing_fetcher)
    assert len(warnings) == 2
    names = [jar.name for jar in jars]
    assert "jagexauth-0.3.jar" not in names
    assert "runelite-api-1.13.10.jar" not in names
    assert "client-1.13.10.jar" in names


def test_launch_command_has_dev_mode_and_classpath(tmp_path: Path) -> None:
    jars = [Path("auth.jar"), Path("client.jar"), Path("api.jar")]
    command = runelite.build_launch_command(Path("javaw.exe"), jars)
    assert command[0] == "javaw.exe"
    assert "-ea" in command
    assert "net.runelite.client.RuneLite" in command
    assert "--developer-mode" in command and "--noupdate" in command
    assert command[command.index("-cp") + 1] == "auth.jar;client.jar;api.jar" or (
        command[command.index("-cp") + 1]
        == f"auth.jar{runelite.os.pathsep}client.jar{runelite.os.pathsep}api.jar"
    )


def test_start_launches_when_no_window_and_guard_blocks_duplicates(
    tmp_path: Path,
) -> None:
    repo, side, libs = _make_repo(tmp_path)
    bundled = tmp_path / "bundled.jar"
    bundled.write_bytes(b"jar")
    launched: list[list[str]] = []

    class Proc:
        pid = 4242

    def fake_launcher(cmd: list[str]) -> Proc:
        launched.append(cmd)
        return Proc()

    def fake_fetcher(url: str, destination: Path) -> bool:
        destination.write_bytes(b"x")
        return True

    kwargs: dict[str, object] = {
        "repo_dir": repo,
        "side_dir": side,
        "lib_dir": libs,
        "bundled_jar": bundled,
        "bundled_agent_jar": _agent(tmp_path),
        "settings_path": tmp_path / "settings.json",
        "launcher": fake_launcher,
        "fetcher": fake_fetcher,
        "window_finder": lambda: None,
        "java_finder": lambda: Path("javaw.exe"),
    }
    result = runelite.start_runelite_dev(now=1000.0, **kwargs)
    assert result.status == "launched" and result.ok and result.pid == 4242
    assert "Target Lens" in result.message
    assert len(launched) == 1
    assert (side / "target-lens.jar").read_bytes() == b"jar"
    cmd = launched[0]
    assert "--developer-mode" in cmd
    cp = cmd[cmd.index("-cp") + 1]
    assert "jagexauth-0.3.jar" in cp and "client-1.13.10.jar" in cp

    # Re-opening the panel while the client is still booting must not spawn a
    # second RuneLite process.
    again = runelite.start_runelite_dev(now=1005.0, **kwargs)
    assert again.status == "starting"
    assert len(launched) == 1
    # After the guard window it may try again if no window ever appeared.
    later = runelite.start_runelite_dev(now=1100.0, **kwargs)
    assert later.status == "launched" and len(launched) == 2


def test_start_does_nothing_when_runelite_window_exists(tmp_path: Path) -> None:
    repo, side, libs = _make_repo(tmp_path)
    bundled = tmp_path / "bundled.jar"
    bundled.write_bytes(b"jar")
    launched: list[list[str]] = []
    settings = tmp_path / "settings.json"
    result = runelite.start_runelite_dev(
        repo_dir=repo,
        side_dir=side,
        lib_dir=libs,
        bundled_jar=bundled,
        bundled_agent_jar=_agent(tmp_path),
        settings_path=settings,
        launcher=lambda cmd: launched.append(cmd) or object(),
        fetcher=lambda url, dest: True,
        window_finder=lambda: 12345,
        java_finder=lambda: Path("javaw.exe"),
        now=1000.0,
    )
    assert result.status == "already_running" and result.ok
    assert result.launcher_configured
    assert launched == []
    # The plugin is still installed so the next launch is ready.
    assert (side / "target-lens.jar").is_file()
    assert "--developer-mode" in settings.read_text(encoding="utf-8")


def test_start_failure_is_returned_not_raised(tmp_path: Path) -> None:
    repo, side, libs = _make_repo(tmp_path)
    result = runelite.start_runelite_dev(
        repo_dir=repo,
        side_dir=side,
        lib_dir=libs,
        bundled_jar=tmp_path / "missing.jar",
        bundled_agent_jar=_agent(tmp_path),
        settings_path=tmp_path / "settings.json",
        launcher=lambda cmd: object(),
        fetcher=lambda url, dest: True,
        window_finder=lambda: None,
        java_finder=lambda: Path("javaw.exe"),
        now=time.time(),
    )
    assert result.status == "failed" and not result.ok
    assert "Could not start RuneLite" in result.message


def test_ensure_agent_installed_copies_bundle(tmp_path: Path) -> None:
    agent = _agent(tmp_path)
    libs = tmp_path / "libs"
    target = runelite.ensure_agent_installed(agent, libs)
    assert target == libs / "target-lens-agent.jar"
    assert target.read_bytes() == b"agent"


def test_configure_launcher_settings_preserves_existing_and_is_idempotent(
    tmp_path: Path,
) -> None:
    import json

    agent = _agent(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "clientArguments": ["--profile=main"],
                "jvmArguments": [
                    "-Xmx1536m",
                    "-javaagent:C:\\old\\target-lens-agent.jar",
                ],
                "someExistingOption": True,
            }
        ),
        encoding="utf-8",
    )
    first = runelite.configure_launcher_settings(agent, settings)
    assert first.changed
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["clientArguments"] == ["--profile=main", "--developer-mode"]
    assert data["someExistingOption"] is True
    jvm_args = data["jvmArguments"]
    assert "-Xmx1536m" in jvm_args
    assert "-ea" in jvm_args
    agent_entries = [a for a in jvm_args if "target-lens-agent.jar" in a]
    assert agent_entries == [f"-javaagent:{agent.resolve()}"]
    # Second run is a no-op.
    before = settings.read_bytes()
    second = runelite.configure_launcher_settings(agent, settings)
    assert not second.changed
    assert settings.read_bytes() == before


def test_prepare_launcher_integration_installs_without_launching(
    tmp_path: Path,
) -> None:
    import json
    import zipfile

    plugin = tmp_path / "bundled-plugin.jar"
    plugin.write_bytes(b"plugin")
    agent = _agent(tmp_path)
    side = tmp_path / "sideloaded-plugins"
    libs = tmp_path / "target-lens-libs"
    settings = tmp_path / "settings.json"
    repo = tmp_path / "repository2"
    repo.mkdir()
    (repo / "client-1.13.10.jar").write_bytes(b"client")
    with zipfile.ZipFile(repo / "runelite-api-1.13.10-runtime.jar", "w") as zf:
        zf.writestr("net/runelite/api/RuntimeOnly.class", b"runtime")

    def fake_fetcher(url: str, destination: Path) -> bool:
        if "runelite-api" in url:
            with zipfile.ZipFile(destination, "w") as zf:
                zf.writestr("net/runelite/api/gameval/VarbitID.class", b"extra")
        else:
            destination.write_bytes(b"auth")
        return True

    setup = runelite.prepare_launcher_integration(
        repo_dir=repo,
        side_dir=side,
        lib_dir=libs,
        bundled_jar=plugin,
        bundled_agent_jar=agent,
        settings_path=settings,
        fetcher=fake_fetcher,
    )
    assert setup.plugin_path == side / "target-lens.jar"
    assert setup.agent_path == libs / "target-lens-agent.jar"
    assert setup.plugin_path.read_bytes() == b"plugin"
    assert setup.agent_path.read_bytes() == b"agent"
    assert (libs / "runelite-api-extra-1.13.10.jar").is_file()
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert "--developer-mode" in data["clientArguments"]
    assert f"-javaagent:{setup.agent_path.resolve()}" in data["jvmArguments"]
    assert setup.settings.changed is True


def test_configure_launcher_settings_rejects_bad_json(tmp_path: Path) -> None:
    import pytest

    agent = _agent(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        runelite.configure_launcher_settings(agent, settings)
    assert settings.read_text(encoding="utf-8") == "{broken"
