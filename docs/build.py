"""Собирает HTML-документацию из строк документации проекта."""

import sys
from html import escape
from importlib import import_module
from pathlib import Path
from pydoc import HTMLDoc


def main():
    """Сохранить HTML-страницы модулей рядом со скриптом.

    Raises:
        OSError: HTML-файл не удалось записать.
    """
    output = Path(__file__).resolve().parent
    sys.path.insert(0, str(output.parent))
    renderer = HTMLDoc()
    for name in ("bot", "catalog", "recommend", "gbf_tmdb.moods"):
        module = import_module(name)
        page = renderer.page(
            f"Python: module {name}", renderer.document(module),
        )
        module_path = escape(module.__file__)
        source = name.replace(".", "/") + ".py"
        page = page.replace(f"file:{module_path}", f"../{source}")
        page = page.replace(module_path, source)
        page = page.replace(escape(str(output.parent)) + "/", "")
        page = page.replace('href=".">index', 'href="../README.md">README')
        page = "\n".join(line.rstrip() for line in page.splitlines()) + "\n"
        (output / f"{name}.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
