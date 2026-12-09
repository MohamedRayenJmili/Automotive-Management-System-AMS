import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

STARTUP_TIMEOUT_SECONDS = 90
DOCKER_START_TIMEOUT_SECONDS = 180


def docker_engine_ready(docker_cli: str) -> bool:
    try:
        result = subprocess.run(
            [docker_cli, "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def find_docker_desktop() -> Path | None:
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Docker"
        / "Docker"
        / "Docker Desktop.exe",
        Path(os.environ.get("ProgramW6432", r"C:\Program Files"))
        / "Docker"
        / "Docker"
        / "Docker Desktop.exe",
    ]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(
            Path(local_app_data) / "Programs" / "Docker" / "Docker" / "Docker Desktop.exe"
        )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def ensure_docker_engine() -> None:
    docker_cli = shutil.which("docker.exe") or shutil.which("docker")
    if not docker_cli:
        raise RuntimeError(
            "Docker Desktop is required. Install it, then run this launcher again."
        )
    if docker_engine_ready(docker_cli):
        return

    desktop_app = find_docker_desktop()
    if desktop_app is None:
        raise RuntimeError(
            "Docker is installed but its engine is stopped. Start Docker Desktop, wait "
            "until it reports that the engine is running, then retry."
        )

    print("Docker engine is stopped; opening Docker Desktop...")
    try:
        subprocess.Popen(
            [str(desktop_app)],
            cwd=desktop_app.parent,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise RuntimeError(f"Could not open Docker Desktop: {error}") from error

    print("Waiting for Docker Desktop to become ready...")
    deadline = time.monotonic() + DOCKER_START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if docker_engine_ready(docker_cli):
            return
        time.sleep(3)
    raise RuntimeError(
        "Docker Desktop did not start its engine within "
        f"{DOCKER_START_TIMEOUT_SECONDS} seconds. Open Docker Desktop and retry."
    )


def wait_for_service(name: str, url: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        exit_code = process.poll()
        if exit_code is not None:
            raise RuntimeError(f"{name} exited during startup with status {exit_code}.")
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError):
            time.sleep(1)
    raise RuntimeError(f"{name} did not become ready within {STARTUP_TIMEOUT_SECONDS} seconds.")


def stop_processes(processes: list[tuple[str, subprocess.Popen]]) -> None:
    for name, process in reversed(processes):
        if process.poll() is None:
            print(f"Stopping {name}...")
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def start() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    setup_script = repo_root / "scripts" / "setup-postgres.ps1"
    backend_dir = repo_root / "backend"
    frontend_dir = repo_root / "frontend"
    venv_python = repo_root / ".venv" / "Scripts" / "python.exe"
    vite_entry = frontend_dir / "node_modules" / "vite" / "bin" / "vite.js"

    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise RuntimeError("Windows PowerShell is required to run the PostgreSQL setup.")

    ensure_docker_engine()

    print("Preparing the Python environment, PostgreSQL, and database schema...")
    subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(setup_script),
        ],
        cwd=repo_root,
        check=True,
    )

    node = shutil.which("node.exe") or shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required. Install Node.js 20 or later and try again.")
    if not vite_entry.exists():
        cmd = shutil.which("cmd.exe") or "cmd.exe"
        print("Installing frontend dependencies...")
        subprocess.run(
            [cmd, "/d", "/c", "npm.cmd", "install"],
            cwd=frontend_dir,
            check=True,
        )

    processes: list[tuple[str, subprocess.Popen]] = []
    try:
        print("Starting the backend API...")
        api = subprocess.Popen(
            [
                str(venv_python),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=backend_dir,
        )
        processes.append(("backend API", api))
        wait_for_service("Backend API", "http://127.0.0.1:8000/api/health", api)

        print("Starting the web interface...")
        frontend = subprocess.Popen(
            [node, str(vite_entry), "--host", "127.0.0.1"],
            cwd=frontend_dir,
        )
        processes.append(("web interface", frontend))
        wait_for_service("Web interface", "http://127.0.0.1:5173", frontend)

        print()
        print("AMS is running:")
        print("  Web app:  http://127.0.0.1:5173")
        print("  API docs: http://127.0.0.1:8000/api/docs")
        print("Press Ctrl+C to stop the application servers.")

        while True:
            for name, process in processes:
                exit_code = process.poll()
                if exit_code is not None:
                    raise RuntimeError(f"{name} stopped with exit status {exit_code}.")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping AMS...")
        return 0
    finally:
        stop_processes(processes)


if __name__ == "__main__":
    try:
        raise SystemExit(start())
    except KeyboardInterrupt:
        print("\nAMS startup interrupted.", file=sys.stderr)
        raise SystemExit(130)
    except subprocess.CalledProcessError as error:
        print(f"Startup command failed with exit status {error.returncode}.", file=sys.stderr)
        raise SystemExit(error.returncode)
    except OSError as error:
        print(f"Could not start AMS: {error}", file=sys.stderr)
        raise SystemExit(1)
    except RuntimeError as error:
        print(f"Could not start AMS: {error}", file=sys.stderr)
        raise SystemExit(1)
