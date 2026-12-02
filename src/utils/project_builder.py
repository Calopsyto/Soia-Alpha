"""Geradores de projetos frontend com proteção contra sobrescrita."""

from pathlib import Path

from src.core.constants import (
    CSS_TEMPLATE,
    HTML_TEMPLATE,
    JS_TEMPLATE,
    NEXT_CONFIG,
    NEXT_GLOBALS_CSS,
    NEXT_LAYOUT,
    NEXT_PACKAGE_JSON,
    NEXT_PAGE,
    NEXT_TS_CONFIG,
    REACT_APP,
    REACT_INDEX_CSS,
    REACT_INDEX_HTML,
    REACT_MAIN,
    REACT_PACKAGE_JSON,
    REACT_VITE_CONFIG,
    TAILWIND_CONFIG,
    TS_APP,
    TS_INDEX_HTML,
    TS_MAIN,
    TS_PACKAGE_JSON,
    TS_VITE_CONFIG,
)


def _check_conflicts(base: Path, relative_files: list[str]) -> None:
    """Falha antes de criar pastas se algum arquivo do usuário seria substituído."""
    conflicts = [str(base / name) for name in relative_files if (base / name).exists()]
    if conflicts:
        preview = "\n".join(conflicts[:10])
        raise FileExistsError(
            "A criação foi cancelada para não substituir arquivos existentes:\n" + preview
        )


def _write_new(path: Path, content: str) -> None:
    """Abre o arquivo em modo exclusivo, evitando sobrescrita em condições de corrida."""
    with path.open("x", encoding="utf-8") as file:
        file.write(content)


def _create_folders(base: Path, folders: list[str]) -> None:
    for folder in folders:
        (base / folder).mkdir(parents=True, exist_ok=True)


def frontend_base(path: str) -> None:
    """Cria uma estrutura frontend com HTML, CSS e JavaScript."""
    base = Path(path)
    _check_conflicts(base, ["index.html", "css/style.css", "js/script.js"])
    _create_folders(base, ["css", "js", "assets", "imgs"])
    _write_new(base / "index.html", HTML_TEMPLATE)
    _write_new(base / "css/style.css", CSS_TEMPLATE)
    _write_new(base / "js/script.js", JS_TEMPLATE)


def frontend_react(path: str) -> None:
    """Cria uma estrutura React com Vite."""
    base = Path(path)
    files = [
        "package.json",
        "vite.config.js",
        "index.html",
        ".gitignore",
        "src/main.jsx",
        "src/App.jsx",
        "src/index.css",
    ]
    _check_conflicts(base, files)
    _create_folders(
        base,
        ["public", "src/assets", "src/components", "src/hooks", "src/context", "src/services"],
    )
    _write_new(base / "package.json", REACT_PACKAGE_JSON)
    _write_new(base / "vite.config.js", REACT_VITE_CONFIG)
    _write_new(base / "index.html", REACT_INDEX_HTML)
    _write_new(base / ".gitignore", "node_modules\ndist\n.env\n")
    _write_new(base / "src/main.jsx", REACT_MAIN)
    _write_new(base / "src/App.jsx", REACT_APP)
    _write_new(base / "src/index.css", REACT_INDEX_CSS)


def frontend_typescript(path: str) -> None:
    """Cria uma estrutura React com TypeScript e Vite."""
    base = Path(path)
    files = [
        "package.json",
        "vite.config.ts",
        "index.html",
        "tsconfig.json",
        "src/main.tsx",
        "src/App.tsx",
        "src/types/index.ts",
    ]
    _check_conflicts(base, files)
    _create_folders(
        base,
        [
            "public",
            "src/assets",
            "src/components",
            "src/hooks",
            "src/pages",
            "src/types",
            "src/utils",
        ],
    )
    _write_new(base / "package.json", TS_PACKAGE_JSON)
    _write_new(base / "vite.config.ts", TS_VITE_CONFIG)
    _write_new(base / "index.html", TS_INDEX_HTML)
    _write_new(base / "tsconfig.json", NEXT_TS_CONFIG)
    _write_new(base / "src/main.tsx", TS_MAIN)
    _write_new(base / "src/App.tsx", TS_APP)
    _write_new(base / "src/types/index.ts", "// Defina seus types aqui")


def frontend_nextjs(path: str) -> None:
    """Cria uma estrutura Next.js com App Router."""
    base = Path(path)
    files = [
        "src/app/layout.tsx",
        "src/app/page.tsx",
        "src/app/globals.css",
        "package.json",
        "next.config.js",
        "tailwind.config.js",
    ]
    _check_conflicts(base, files)
    _create_folders(
        base,
        [
            "public/assets",
            "src/app",
            "src/app/api",
            "src/components",
            "src/lib",
            "src/styles",
        ],
    )
    _write_new(base / "src/app/layout.tsx", NEXT_LAYOUT)
    _write_new(base / "src/app/page.tsx", NEXT_PAGE)
    _write_new(base / "src/app/globals.css", NEXT_GLOBALS_CSS)
    _write_new(base / "package.json", NEXT_PACKAGE_JSON)
    _write_new(base / "next.config.js", NEXT_CONFIG)
    _write_new(base / "tailwind.config.js", TAILWIND_CONFIG)
