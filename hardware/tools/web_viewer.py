"""Publish a read-only interactive KiCanvas view alongside the static review."""
import argparse
import html
import json
import shutil
from pathlib import Path
from urllib.parse import quote


def url(path):
    return html.escape(quote(path.as_posix(), safe="/"), quote=True)


def stage_viewer(site, source, bundle, license_path, legacy=False, current_preview=False):
    board = source / "NotOnlyFans.kicad_pcb"
    if not board.is_file() or board.is_symlink() or not board.stat().st_size:
        return False
    index = site / "index.html"
    page = index.read_text(encoding="utf-8")
    marker = "<h2>Перевірки / експорт</h2>"
    if marker not in page:
        raise ValueError("Review page anchor not found")
    viewer = site / "viewer"
    files = viewer / "files"
    files.mkdir(parents=True, exist_ok=True)

    def copy_file(path):
        rel = path.relative_to(source)
        dest = files / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        return Path("files") / rel

    pcb = copy_file(board)
    root = source / "NotOnlyFans.kicad_sch"
    schematics = []
    if root.is_file() and not root.is_symlink() and root.stat().st_size:
        schematics.append(copy_file(root))
        for sheet in sorted(source.rglob("*.kicad_sch")):
            if sheet != root and sheet.is_file() and not sheet.is_symlink():
                schematics.append(copy_file(sheet))
        project = source / "NotOnlyFans.kicad_pro"
        if project.is_file() and not project.is_symlink():
            schematics.append(copy_file(project))
    online = all(p.is_file() and p.stat().st_size for p in (bundle, license_path))
    if online:
        shutil.copyfile(bundle, viewer / "kicanvas.js")
        shutil.copyfile(license_path, viewer / "LICENSE.md")

    if legacy and current_preview:
        raise ValueError("Conflicting preview modes")
    revision = ("Архівна плата — демонстрація, не актуальний проєкт." if legacy else
                "Актуальні вихідники — пробний імпорт, не верифіковано. Не для виробництва." if current_preview else
                "Поточна ревізія")
    provenance = source / "current-preview-provenance.json"
    if current_preview and provenance.is_file():
        report = json.loads(provenance.read_text(encoding="utf-8"))
        if "routing_removed" in report:
            revision += " · БЕЗ ТРАСУВАННЯ"
    scheme_link = '<a href="schematic.html">Схема</a>' if schematics else ""
    download = f'<a href="{url(pcb)}" download>Завантажити PCB</a>'
    script = '<script type="module" src="./kicanvas.js"></script>' if online else ""
    fallback = '<p>Інтерактивний модуль недоступний. Завантажте файл або відкрийте <a href="https://kicanvas.org/">KiCanvas</a>.</p>'

    def write_view(name, sources, title):
        embed = (
            '<kicanvas-embed controls="full" src="' + url(sources[0]) + '"></kicanvas-embed>'
            if len(sources) == 1 else
            '<kicanvas-embed controls="full">' +
            "".join(f'<kicanvas-source src="{url(p)}"></kicanvas-source>' for p in sources) +
            '</kicanvas-embed>'
        )
        file_links = "".join(f'<a href="{url(p)}" download>{html.escape(p.name)}</a> ' for p in sources)
        content = embed + '<noscript>' + fallback + '</noscript>' if online else fallback
        (viewer / name).write_text(f"""<!doctype html>
<html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — KiCanvas</title>{script}
<style>
*{{box-sizing:border-box}}html,body{{height:100%;margin:0}}
body{{background:#111827;color:#e5e7eb;font:14px system-ui,sans-serif;display:flex;flex-direction:column}}
nav{{display:flex;gap:12px;flex-wrap:wrap;padding:12px;align-items:center;background:#1f2937}}
a{{color:#93c5fd}}main{{flex:1;min-height:0;display:flex;flex-direction:column}}
kicanvas-embed{{display:block;flex:1;width:100%;min-height:340px}}
footer{{padding:8px 12px;overflow-wrap:anywhere}}p{{padding:12px}}.revision{{font-size:12px;color:#fbbf24}}
</style></head><body>
<nav><a href="../index.html">Огляд</a><a href="index.html">PCB</a>{scheme_link}{download}
<span class="revision">{revision}</span></nav><main>{content}</main>
<footer>{file_links} · <a href="https://kicanvas.org/">KiCanvas</a> · Лише перегляд</footer>
</body></html>""", encoding="utf-8")

    write_view("index.html", [pcb], "Плата")
    if schematics:
        write_view("schematic.html", schematics, "Схема")
    scheme_note = "" if schematics else "<p>Схема недоступна в цій ревізії.</p>"
    embed_section = f"""<section id="interactive"><h2>Інтерактивний перегляд PCB</h2>
<p>{revision} KiCanvas: масштабування, шари, компоненти. Лише перегляд.</p>
<p><a href="viewer/index.html">Відкрити на весь екран</a> ·
<a href="viewer/{url(pcb)}" download>Завантажити PCB</a></p>{scheme_note}
<iframe src="viewer/index.html" title="Інтерактивний перегляд KiCanvas" loading="lazy"
style="display:block;width:100%;height:72vh;min-height:420px;border:1px solid #64748b;border-radius:8px" allowfullscreen></iframe>
<p>Якщо переглядач не працює, нижче залишаються статичні зображення та звіти.</p></section>
"""
    index.write_text(page.replace(marker, embed_section + marker, 1), encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("site", "source", "bundle", "license"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--current-preview", action="store_true")
    args = parser.parse_args()
    stage_viewer(args.site, args.source, args.bundle, args.license, args.legacy, args.current_preview)


if __name__ == "__main__":
    main()
