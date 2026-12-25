"""Launch RuneLite in developer mode with the Target Lens plugin sideloaded.

The control panel calls :func:`start_runelite_dev` when it opens: if no
RuneLite window exists it installs the bundled ``target-lens.jar`` into
%USERPROFILE%\\.runelite\\sideloaded-plugins, makes sure the extra RuneLite
runtime jars are present, and starts ``net.runelite.client.RuneLite`` with the
bundled RuneLite JRE (``--developer-mode`` requires the launcher version to be
absent, so the official launcher cannot be used).

Developer mode additionally needs two small runtime jars that the launcher's
stripped ``repository2`` omits:

* the full ``runelite-api-<version>.jar`` (gameval classes for DevTools), and
* ``jagexauth-0.3.jar`` (the Jagex account login helper used by the hidden
  "Jagex Accounts" sidebar panel).

Both are downloaded once into ``%USERPROFILE%\\.runelite\\target-lens-libs``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from opencvbot import win32

RUNELITE_DIR = Path.home() / ".runelite"
REPO_DIR = RUNELITE_DIR / "repository2"
SIDELOAD_DIR = RUNELITE_DIR / "sideloaded-plugins"
LIB_DIR = RUNELITE_DIR / "target-lens-libs"
PLUGIN_JAR_NAME = "target-lens.jar"
AGENT_JAR_NAME = "target-lens-agent.jar"
BUNDLED_PLUGIN_JAR = Path(__file__).resolve().parent / "assets" / PLUGIN_JAR_NAME
BUNDLED_AGENT_JAR = Path(__file__).resolve().parent / "assets" / AGENT_JAR_NAME
LAUNCH_GUARD_FILE = "last-launch.txt"
LAUNCH_GUARD_SECONDS = 25.0
JAGEXAUTH_VERSION = "0.3"
REPO_URL = "https://repo.runelite.net"

#: Same DLL blacklist the RuneLite launcher passes (overlay hook DLLs that
#: otherwise crash the client).
BLACKLISTED_DLLS = (
    "RTSSHooks.dll,RTSSHooks64.dll,NahimicOSD.dll,NahimicMSIOSD.dll,"
    "Nahimic2OSD.dll,Nahimic2DevProps.dll,k_fps32.dll,k_fps64.dll,"
    "SS2DevProps.dll,SS2OSD.dll,GTIII-OSD64-GL.dll,GTIII-OSD64-VK.dll,"
    "GTIII-OSD64.dll,OWExplorer.dll,OWClient.dll,OWUtils.dll"
)


@dataclass(frozen=True)
class RuneliteLaunch:
    """Outcome of launching/preparing RuneLite dev integration."""

    status: str  # "launched", "starting", "already_running", "configured", "failed", "unsupported"
    message: str
    pid: int | None = None
    launcher_configured: bool = False

    @property
    def ok(self) -> bool:
        return self.status in {
            "launched",
            "starting",
            "already_running",
            "configured",
        }


@dataclass(frozen=True)
class LauncherConfigResult:
    """Outcome of :func:`configure_launcher_settings`."""

    changed: bool
    path: Path
    message: str


@dataclass(frozen=True)
class LauncherSetup:
    """Installed plugin/agent paths plus launcher settings result."""

    plugin_path: Path
    agent_path: Path
    settings: LauncherConfigResult


Launcher = Callable[[list[str]], object]
Fetcher = Callable[[str, Path], bool]


def find_runelite_window() -> int | None:
    """Return a RuneLite window handle (even minimised), or None."""
    if not win32.IS_WINDOWS:
        return None
    hwnd = win32.find_game_window(include_hidden=True)
    if hwnd:
        return hwnd
    try:
        for candidate, title, class_name in win32._enumerate_windows():
            if "sunawtframe" in class_name.lower() and title.lower().startswith(
                "runelite"
            ):
                return int(candidate)
    except Exception:  # noqa: BLE001 - window lookup is best-effort
        return None
    return None


def ensure_plugin_installed(
    bundled_jar: Path | str = BUNDLED_PLUGIN_JAR,
    side_dir: Path | str = SIDELOAD_DIR,
) -> Path:
    """Copy the bundled plugin jar to RuneLite's sideloaded-plugins folder."""
    source = Path(bundled_jar)
    destination_dir = Path(side_dir)
    target = destination_dir / PLUGIN_JAR_NAME
    if source.is_file():
        destination_dir.mkdir(parents=True, exist_ok=True)
        try:
            same = target.is_file() and target.read_bytes() == source.read_bytes()
        except OSError:
            same = False
        if not same:
            shutil.copyfile(source, target)
    if not target.is_file():
        raise FileNotFoundError(
            f"Target Lens plugin jar not found: {source} (build it with "
            "runelite_plugin\\build.ps1 -Install)"
        )
    return target


def ensure_agent_installed(
    bundled_jar: Path | str = BUNDLED_AGENT_JAR,
    lib_dir: Path | str = LIB_DIR,
) -> Path:
    """Copy the bundled launcher agent jar into target-lens-libs."""
    source = Path(bundled_jar)
    destination_dir = Path(lib_dir)
    target = destination_dir / AGENT_JAR_NAME
    if source.is_file():
        destination_dir.mkdir(parents=True, exist_ok=True)
        try:
            same = target.is_file() and target.read_bytes() == source.read_bytes()
        except OSError:
            same = False
        if not same:
            shutil.copyfile(source, target)
    if not target.is_file():
        raise FileNotFoundError(
            f"Target Lens launcher agent jar not found: {source} "
            "(rebuild with runelite_plugin\\build.ps1 -Install)"
        )
    return target


def launcher_dir() -> Path:
    """RuneLite launcher install dir (%LOCALAPPDATA%\\RuneLite)."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "RuneLite"
    return Path.home() / "AppData" / "Local" / "RuneLite"


def launcher_settings_path(install_dir: Path | str | None = None) -> Path:
    base = Path(install_dir) if install_dir is not None else launcher_dir()
    return base / "settings.json"


def configure_launcher_settings(
    agent_jar: Path | str,
    settings_path: Path | str | None = None,
    *,
    install_dir: Path | str | None = None,
) -> LauncherConfigResult:
    """Make the normal RuneLite launcher (and Jagex Launcher) load Target Lens.

    Adds ``--developer-mode`` to the launcher's client arguments plus ``-ea``
    and ``-javaagent:<target-lens-agent.jar>`` to its JVM arguments, keeping
    any existing settings.  The agent clears the launcher-version property and
    appends the extra API/Jagex-auth jars before the client starts, so
    side-loading works and Jagex Launcher logins keep working normally.
    """
    agent = Path(agent_jar)
    if not agent.is_file():
        raise FileNotFoundError(f"launcher agent jar not found: {agent}")
    path = (
        Path(settings_path)
        if settings_path is not None
        else launcher_settings_path(install_dir)
    )
    data: dict[str, object] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"existing RuneLite launcher settings at {path} are not valid "
                f"JSON ({exc}); not modified"
            ) from exc
        if isinstance(loaded, dict):
            data = loaded
        elif loaded is not None:
            raise ValueError(
                f"existing RuneLite launcher settings at {path} are not a JSON "
                "object; not modified"
            )
    before = json.dumps(data, sort_keys=True)
    raw_client = data.get("clientArguments")
    client_args = (
        [str(value) for value in raw_client] if isinstance(raw_client, list) else []
    )
    if "--developer-mode" not in client_args:
        client_args.append("--developer-mode")
    data["clientArguments"] = client_args
    raw_jvm = data.get("jvmArguments")
    jvm_args = (
        [
            str(value)
            for value in raw_jvm
            if AGENT_JAR_NAME.lower() not in str(value).lower()
        ]
        if isinstance(raw_jvm, list)
        else []
    )
    if "-ea" not in jvm_args:
        jvm_args.append("-ea")
    jvm_args.append(f"-javaagent:{agent.resolve()}")
    data["jvmArguments"] = jvm_args
    changed = json.dumps(data, sort_keys=True) != before or not path.is_file()
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        return LauncherConfigResult(
            True, path, f"RuneLite launcher configured for Target Lens ({path})"
        )
    return LauncherConfigResult(
        False, path, f"RuneLite launcher already configured ({path})"
    )


def prepare_launcher_integration(
    *,
    repo_dir: Path | str = REPO_DIR,
    side_dir: Path | str = SIDELOAD_DIR,
    lib_dir: Path | str = LIB_DIR,
    bundled_jar: Path | str = BUNDLED_PLUGIN_JAR,
    bundled_agent_jar: Path | str = BUNDLED_AGENT_JAR,
    settings_path: Path | str | None = None,
    install_dir: Path | str | None = None,
    fetcher: Fetcher | None = None,
) -> LauncherSetup:
    """Install Target Lens + launcher agent and configure RuneLite settings.

    This does **not** start RuneLite.  Start RuneLite yourself (for example
    from the Jagex Launcher) and the plugin will be loaded automatically.
    """
    if fetcher is None:
        fetcher = _http_download
    plugin = ensure_plugin_installed(bundled_jar, side_dir)
    agent = ensure_agent_installed(bundled_agent_jar, lib_dir)
    jars, warnings = ensure_runtime_jars(repo_dir, lib_dir, fetcher=fetcher)
    if not jars:
        raise RuntimeError("no RuneLite jars available")
    settings = configure_launcher_settings(
        agent, settings_path, install_dir=install_dir
    )
    if warnings:
        settings = LauncherConfigResult(
            settings.changed,
            settings.path,
            settings.message + "; " + "; ".join(warnings),
        )
    return LauncherSetup(plugin_path=plugin, agent_path=agent, settings=settings)


def find_java() -> Path:
    """Locate javaw/java: RuneLite's bundled JRE first, then PATH."""
    candidates: list[Path] = []
    override = os.environ.get("RUNELITE_JAVA")
    if override:
        candidates.append(Path(override))
    for base in (
        os.environ.get("LOCALAPPDATA"),
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
    ):
        if not base:
            continue
        candidates.append(Path(base) / "RuneLite" / "jre" / "bin" / "javaw.exe")
        candidates.append(Path(base) / "RuneLite" / "jre" / "bin" / "java.exe")
    for name in ("javaw", "java"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "RuneLite's Java runtime was not found. Run the normal RuneLite "
        "launcher once, or set RUNELITE_JAVA to a javaw.exe/java.exe path."
    )


def _version_key(name: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in name.replace("-", ".").split("."):
        if piece.isdigit():
            parts.append(int(piece))
        elif parts:
            break
    return tuple(parts)


def _client_jar(jars: Sequence[Path]) -> Path | None:
    clients = [jar for jar in jars if jar.name.startswith("client-")]
    if not clients:
        return None
    return max(clients, key=lambda jar: _version_key(jar.stem[len("client-") :]))


def _http_download(url: str, destination: Path) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(destination.name + ".tmp")
    request = urllib.request.Request(url, headers={"User-Agent": "TargetLens"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            tmp.write_bytes(response.read())
        tmp.replace(destination)
        return True
    except Exception:  # noqa: BLE001 - offline/network failure is non-fatal
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _ensure_api_extra_jar(
    full_api: Path, runtime_api: Path | None, libs: Path, version: str
) -> Path | None:
    """Build a jar with only the API classes missing from the runtime jar.

    The launcher's ``runelite-api-*-runtime.jar`` omits generated classes such
    as ``net.runelite.api.gameval.VarbitID``.  Appending the *full* API jar to
    the bootstrap class loader would shadow API classes from the runtime jar
    (e.g. OverlayIndex loses access to slf4j and breaks the client), so the
    agent gets a minimal extra jar containing only entries absent from the
    runtime jar.
    """
    extra = libs / f"runelite-api-extra-{version}.jar"
    try:
        newest_source = max(
            full_api.stat().st_mtime if full_api.is_file() else 0.0,
            runtime_api.stat().st_mtime
            if runtime_api is not None and runtime_api.is_file()
            else 0.0,
        )
        if (
            extra.is_file()
            and extra.stat().st_size > 0
            and extra.stat().st_mtime >= newest_source
        ):
            return extra
        if not full_api.is_file() or runtime_api is None or not runtime_api.is_file():
            return None
        with (
            zipfile.ZipFile(full_api) as source,
            zipfile.ZipFile(runtime_api) as runtime,
        ):
            runtime_names = set(runtime.namelist())
            tmp = extra.with_name(extra.name + ".tmp")
            added = 0
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as target:
                for info in source.infolist():
                    if info.is_dir() or info.filename in runtime_names:
                        continue
                    target.writestr(info, source.read(info.filename))
                    added += 1
            if added <= 0:
                tmp.unlink(missing_ok=True)
                return None
            tmp.replace(extra)
        return extra
    except (OSError, zipfile.BadZipFile):
        try:
            extra.with_name(extra.name + ".tmp").unlink(missing_ok=True)
        except OSError:
            pass
        return None


def ensure_runtime_jars(
    repo_dir: Path | str = REPO_DIR,
    lib_dir: Path | str = LIB_DIR,
    *,
    fetcher: Fetcher = _http_download,
    jagexauth_version: str = JAGEXAUTH_VERSION,
) -> tuple[list[Path], list[str]]:
    """Return the RuneLite classpath jars and download any missing extras."""
    repository = Path(repo_dir)
    if not repository.is_dir():
        raise FileNotFoundError(
            f"RuneLite repository not found at {repository} - run RuneLite once first."
        )
    repo_jars = sorted(
        (jar for jar in repository.glob("*.jar") if jar.is_file()),
        key=lambda jar: jar.name,
    )
    client = _client_jar(repo_jars)
    if client is None:
        raise FileNotFoundError(f"No RuneLite client jar found in {repository}")
    version = client.stem[len("client-") :]
    libs = Path(lib_dir)
    libs.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    extras: list[Path] = []
    api_jar = libs / f"runelite-api-{version}.jar"
    if not api_jar.is_file():
        url = (
            f"{REPO_URL}/net/runelite/runelite-api/{version}/runelite-api-{version}.jar"
        )
        if not fetcher(url, api_jar):
            warnings.append(
                f"could not download runelite-api-{version}.jar (DevTools may fail to start)"
            )
    if api_jar.is_file():
        extras.append(api_jar)
        runtime_candidates = sorted(
            repository.glob(f"runelite-api-{version}-runtime*.jar")
        )
        runtime_jar = runtime_candidates[0] if runtime_candidates else None
        extra_jar = _ensure_api_extra_jar(api_jar, runtime_jar, libs, version)
        if extra_jar is None:
            warnings.append("could not build the API extra jar for developer mode")
    auth_jar = libs / f"jagexauth-{jagexauth_version}.jar"
    if not auth_jar.is_file():
        url = (
            f"{REPO_URL}/net/runelite/jagexauth/{jagexauth_version}/"
            f"jagexauth-{jagexauth_version}.jar"
        )
        if not fetcher(url, auth_jar):
            warnings.append(
                "could not download the Jagex auth helper jar (Add Jagex Account "
                "will fail)"
            )
    if auth_jar.is_file():
        extras.insert(0, auth_jar)
    # Extras first so the full API jar provides gameval classes and the jagex
    # auth jar provides the helper binary resource.
    return [*extras, *repo_jars], warnings


def build_launch_command(
    java: Path | str,
    jars: Sequence[Path | str],
    *,
    extra_args: Iterable[str] = (),
) -> list[str]:
    """Build the javaw argument list that mirrors the official launcher."""
    classpath = os.pathsep.join(str(jar) for jar in jars)
    args = [
        str(java),
        "-ea",
        "-Xmx768m",
        "-Xss2m",
        "-XX:CompileThreshold=1500",
        "-Dsun.java2d.d3d=true",
        "-Dsun.java2d.opengl=false",
        f"-Drunelite.launcher.blacklistedDlls={BLACKLISTED_DLLS}",
        "-cp",
        classpath,
        "net.runelite.client.RuneLite",
        "--developer-mode",
        "--noupdate",
    ]
    args.extend(str(arg) for arg in extra_args)
    return args


def default_launcher(
    command: list[str],
    *,
    cwd: Path = RUNELITE_DIR,
) -> subprocess.Popen[bytes]:
    """Start the client detached so it outlives the bot panel's process."""
    creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    return subprocess.Popen(
        command,
        cwd=str(cwd if cwd.is_dir() else Path.home()),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=creationflags,
    )


def start_runelite_dev(
    *,
    repo_dir: Path | str = REPO_DIR,
    side_dir: Path | str = SIDELOAD_DIR,
    lib_dir: Path | str = LIB_DIR,
    bundled_jar: Path | str = BUNDLED_PLUGIN_JAR,
    bundled_agent_jar: Path | str = BUNDLED_AGENT_JAR,
    settings_path: Path | str | None = None,
    install_dir: Path | str | None = None,
    launcher: Launcher = default_launcher,
    fetcher: Fetcher = _http_download,
    window_finder: Callable[[], int | None] = find_runelite_window,
    java_finder: Callable[[], Path] = find_java,
    now: float | None = None,
) -> RuneliteLaunch:
    """Install Target Lens + launcher integration and start RuneLite dev mode.

    Also wires the normal RuneLite launcher (used by the Jagex Launcher) to
    pass ``--developer-mode -ea -javaagent:<agent>`` via ``settings.json`` so
    starting RuneLite from the Jagex Launcher loads the plugin and keeps its
    automatic Jagex Account login.

    Never raises: all failures are returned as ``RuneliteLaunch("failed", ...)``
    so the control panel can open and display the reason.
    """
    if not win32.IS_WINDOWS:
        return RuneliteLaunch("unsupported", "RuneLite auto-launch is Windows-only.")
    current = time.time() if now is None else float(now)
    try:
        lib_dir_path = Path(lib_dir)
        warnings: list[str] = []
        launcher_configured = False
        launcher_note = ""
        try:
            agent_path = ensure_agent_installed(bundled_agent_jar, lib_dir_path)
            result = configure_launcher_settings(
                agent_path, settings_path, install_dir=install_dir
            )
            launcher_configured = True
            launcher_note = result.message
        except Exception as exc:  # noqa: BLE001 - optional integration
            warnings.append(f"Jagex Launcher integration not configured: {exc}")
        if window_finder() is not None:
            try:
                ensure_plugin_installed(bundled_jar, side_dir)
            except OSError:
                pass
            message = (
                "RuneLite is already running - the Target Lens plugin is "
                "loaded when the client was started by this app."
            )
            if launcher_note:
                message += " " + launcher_note + "."
            if warnings:
                message += " Note: " + "; ".join(warnings)
            return RuneliteLaunch(
                "already_running", message, launcher_configured=launcher_configured
            )
        guard = lib_dir_path / LAUNCH_GUARD_FILE
        if guard.is_file():
            try:
                last = float(guard.read_text(encoding="utf-8").strip())
            except (OSError, ValueError):
                last = 0.0
            if 0.0 <= current - last < LAUNCH_GUARD_SECONDS:
                return RuneliteLaunch(
                    "starting",
                    "RuneLite is already starting in developer mode - waiting "
                    "for its window...",
                    launcher_configured=launcher_configured,
                )
        plugin_path = ensure_plugin_installed(bundled_jar, side_dir)
        java = java_finder()
        jars, jar_warnings = ensure_runtime_jars(
            repo_dir, lib_dir_path, fetcher=fetcher
        )
        warnings.extend(jar_warnings)
        command = build_launch_command(java, jars)
        process = launcher(command)
        try:
            lib_dir_path.mkdir(parents=True, exist_ok=True)
            guard.write_text(f"{current:.3f}", encoding="utf-8")
        except OSError:
            pass
        message = (
            "Starting RuneLite in developer mode with the Target Lens plugin "
            f"({plugin_path.name}) sideloaded..."
        )
        if launcher_note:
            message += " " + launcher_note + "."
        if warnings:
            message += " Note: " + "; ".join(warnings)
        pid = getattr(process, "pid", None)
        return RuneliteLaunch(
            "launched",
            message,
            int(pid) if pid else None,
            launcher_configured=launcher_configured,
        )
    except Exception as exc:  # noqa: BLE001 - reported to the GUI
        return RuneliteLaunch(
            "failed",
            f"Could not start RuneLite dev client: {exc}",
        )
