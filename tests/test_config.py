import json

from src.utils import config_handler
from src.utils import get_config as config_api


def test_ensure_config_cria_arquivos_sem_instalar_dependencias(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    default_file = tmp_path / "default_config.json"
    monkeypatch.setattr(config_handler, "CONFIG_FILE", config_file)
    monkeypatch.setattr(config_handler, "DEFAULT_CONFIG_FILE", default_file)

    config_handler.ensure_config()

    config = json.loads(config_file.read_text(encoding="utf-8"))
    assert config["commands"]["initial_directory"] == "."
    assert config["settings"]["ignore_dirs"].count(".venv") == 1
    assert default_file.exists()


def test_ensure_config_preserva_preferencias_e_completa_opcoes(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    default_file = tmp_path / "default_config.json"
    config_file.write_text(
        json.dumps({"settings": {"language": "en"}, "git": {"default_branch": "develop"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(config_handler, "CONFIG_FILE", config_file)
    monkeypatch.setattr(config_handler, "DEFAULT_CONFIG_FILE", default_file)

    config_handler.ensure_config()

    config = json.loads(config_file.read_text(encoding="utf-8"))
    assert config["settings"]["language"] == "en"
    assert config["git"]["default_branch"] == "develop"
    assert config["commands"]["env_name"] == "venv"


def test_get_e_set_config_usam_arquivo_configurado(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({"settings": {"language": "pt-br"}}), encoding="utf-8"
    )
    monkeypatch.setattr(config_api, "CONFIG_FILE", config_file)

    assert config_api.get_config("settings", "language") == "pt-br"
    config_api.set_config("settings", "language", "en")

    assert config_api.get_config("settings", "language") == "en"
