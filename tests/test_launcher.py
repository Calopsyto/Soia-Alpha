import os
from pathlib import Path
import subprocess


PROJECT = Path(__file__).resolve().parents[1]
LAUNCHER = PROJECT / "soia"


def fake_project(tmp_path):
    project = tmp_path / "aplicacao"
    python = project / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    (project / "main.py").write_text("# simulado\n", encoding="utf-8")
    python.write_text(
        "#!/bin/sh\nprintf '%s\\n' \"$@\"\n",
        encoding="utf-8",
    )
    python.chmod(0o755)
    return project


def run_launcher(arguments, env):
    return subprocess.run(
        [str(LAUNCHER), *arguments],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def test_version_isolada_e_respondida_pelo_launcher():
    result = run_launcher(["--version"], os.environ.copy())

    assert result.returncode == 0
    assert result.stdout.strip() == "Soia 0.2.0-alpha"


def test_help_flags_e_espacos_sao_encaminhados_sem_alteracao(tmp_path):
    project = fake_project(tmp_path)
    env = os.environ.copy()
    env["SOIA_HOME"] = str(project)

    result = run_launcher(
        ["files", "list", "--path", "/tmp/pasta com espaços", "--json"], env
    )

    assert result.returncode == 0
    assert result.stdout.splitlines() == [
        str(project / "main.py"),
        "files",
        "list",
        "--path",
        "/tmp/pasta com espaços",
        "--json",
    ]


def test_version_de_subcomando_nao_e_interceptada(tmp_path):
    project = fake_project(tmp_path)
    env = os.environ.copy()
    env["SOIA_HOME"] = str(project)

    result = run_launcher(["git", "--version"], env)

    assert result.returncode == 0
    assert result.stdout.splitlines() == [str(project / "main.py"), "git", "--version"]


def test_help_do_app_tambem_e_encaminhado(tmp_path):
    project = fake_project(tmp_path)
    env = os.environ.copy()
    env["SOIA_HOME"] = str(project)

    result = run_launcher(["--help"], env)

    assert result.stdout.splitlines() == [str(project / "main.py"), "--help"]


def test_instalador_tem_sintaxe_posix_valida():
    result = subprocess.run(
        ["sh", "-n", str(PROJECT / "install.sh")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
