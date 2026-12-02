#!/bin/sh
# Instalação local da Soia, sem root e sem modificar arquivos de shell.

set -eu

PROJECT_DIR=$(CDPATH= cd -P "$(dirname "$0")" && pwd -P)
VENV_DIR="$PROJECT_DIR/.venv"

if [ -z "${HOME:-}" ]; then
    printf '%s\n' "Erro: a variável HOME não está definida." >&2
    exit 1
fi

BIN_DIR="$HOME/.local/bin"
DATA_DIR="$HOME/.local/share/soia"
LAUNCHER="$BIN_DIR/soia"
PATH_RECORD="$DATA_DIR/project-path"

if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' "Erro: Python 3.10 ou superior é necessário." >&2
    exit 1
fi

if [ ! -f "$PROJECT_DIR/main.py" ] || [ ! -f "$PROJECT_DIR/requirements.txt" ]; then
    printf '%s\n' "Erro: execute este instalador a partir do diretório da Soia." >&2
    exit 1
fi

printf 'Preparando ambiente virtual em %s\n' "$VENV_DIR"
if [ ! -x "$VENV_DIR/bin/python" ]; then
    if ! python3 -m venv "$VENV_DIR"; then
        printf '%s\n' "Erro: não foi possível criar o ambiente virtual." >&2
        printf '%s\n' "No Ubuntu/Debian, instale o pacote python3-venv e tente novamente." >&2
        exit 1
    fi
fi

printf '%s\n' "Instalando dependências no ambiente virtual..."
"$VENV_DIR/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"

mkdir -p "$BIN_DIR" "$DATA_DIR"
cp "$PROJECT_DIR/soia" "$LAUNCHER"
chmod +x "$LAUNCHER"

# O launcher instalado lê este arquivo para localizar o código da aplicação.
# Se o projeto for movido, execute install.sh novamente a partir do novo local.
printf '%s\n' "$PROJECT_DIR" > "$PATH_RECORD"
chmod 600 "$PATH_RECORD"

printf '\nInstalação concluída: %s\n' "$LAUNCHER"
case ":${PATH:-}:" in
    *":$BIN_DIR:"*)
        printf '%s\n' "~/.local/bin já está no PATH."
        ;;
    *)
        printf '\n%s\n' "~/.local/bin ainda não está no PATH."
        printf '%s\n' "Para usar neste terminal, execute:"
        printf '%s\n' '  export PATH="$HOME/.local/bin:$PATH"'
        printf '\n%s\n' "Para Bash, torne a alteração permanente com:"
        printf '%s\n' '  echo '\''export PATH="$HOME/.local/bin:$PATH"'\'' >> ~/.bashrc'
        printf '%s\n' "Para Zsh, use o mesmo comando com ~/.zshrc e reinicie o shell."
        ;;
esac

printf '\n%s\n' "Teste e configure com:"
printf '%s\n' "  soia --version"
printf '%s\n' "  soia --help"
printf '%s\n' "  soia permissions --setup"
printf '\n%s\n' "Se o projeto for movido, execute install.sh novamente."
