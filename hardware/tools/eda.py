#!/usr/bin/env python3
"""Altium -> KiCad migration and independent review pipeline.

Never reads hardware/NotOnlyFans (legacy). Never writes to input directories.
The importer is intentionally separate from review and never overwrites an
existing native design. All output is a candidate requiring human review.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
import zipfile

ROOT = Path(__file__).resolve().parents[2]
CURRENT = ROOT / "hardware" / "altium-current"
NATIVE = ROOT / "hardware" / "kicad"
STEM = "NotOnlyFans"
CLI = "kicad-cli"
SOURCE_EXTENSIONS = {".prjpcb", ".schdoc", ".pcbdoc", ".schlib", ".pcblib",
                     ".intlib", ".step", ".stp", ".wrl", ".x_t", ".sat"}
NATIVE_EXTENSIONS = {".kicad_pro", ".kicad_sch", ".kicad_pcb", ".kicad_sym",
                     ".kicad_mod", ".kicad_dru", ".kicad_wks", ".step", ".stp",
                     ".wrl", ".glb", ".stpz", ".stepz", ".kicad_jobset"}
NATIVE_NAMES = {"sym-lib-table", "fp-lib-table"}
CFB = bytes.fromhex("D0CF11E0A1B11AE1")


class DesignError(RuntimeError):
    pass


def fail(message):
    raise DesignError(message)


def inside(root, name):
    """Reject absolute paths, traversal and links outside this input."""
    if not isinstance(name, str) or not name.strip():
        fail("Expected a relative nonempty file name")
    name = name.replace("\\", "/")
    p = Path(name)
    if p.is_absolute() or ":" in name or ".." in p.parts:
        fail("Path outside source: " + name)
    root = root.resolve()
    target = (root / p).resolve()
    if not target.is_relative_to(root):
        fail("Path outside source: " + name)
    return target


def checked_file(root, name, extension):
    p = inside(root, name)
    if p.suffix.lower() != extension or not p.is_file():
        fail("Missing or wrong input type: " + name)
    return p


def read_project(path):
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    # Ignore unrelated sections, including duplicated Altium output options.
    section = ""
    docs = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif re.fullmatch(r"Document[0-9]+", section, re.I):
            match = re.match(r"DocumentPath\s*=\s*(.+)", line, re.I)
            if match:
                docs.append(match[1].strip().strip('"').replace("\\", "/"))
    if not docs:
        fail("No DocumentPath entries found in the PrjPcb")
    return docs


def select_sources(root):
    root = root.resolve()
    config = root / "import.json"
    if not config.is_file():
        fail("No current hardware/altium-current/import.json. Legacy files are excluded.")
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != {"project", "root_schematic", "board"}:
        fail("import.json must explicitly identify project, root_schematic and board")
    project = checked_file(root, data["project"], ".prjpcb")
    sch = checked_file(root, data["root_schematic"], ".schdoc")
    pcb = checked_file(root, data["board"], ".pcbdoc")
    # Resolve relative DocumentPath entries against the actual project location.
    paths = []
    missing_libraries = []
    for name in read_project(project):
        ext = Path(name).suffix.lower()
        if ext not in {".schdoc", ".pcbdoc", ".pcblib", ".schlib", ".intlib"}:
            continue
        try:
            doc = inside(root, str(project.parent.relative_to(root) / name))
        except DesignError:
            if ext in {".schdoc", ".pcbdoc"}:
                raise
            missing_libraries.append(name)
            continue
        if not doc.is_file():
            if ext in {".schdoc", ".pcbdoc"}:
                fail("Missing document referenced by project: " + name)
            missing_libraries.append(name)
        else:
            paths.append(doc)
    if sch not in paths or pcb not in paths:
        fail("Selected root schematic and board must be listed in PrjPcb")
    sheets = sorted(set(p for p in paths if p.suffix.lower() == ".schdoc"))
    # Reject Git LFS pointer stubs and non-Altium/empty input (binary CFB or
    # recognizable ASCII records). Importability still requires KiCad itself.
    for p in [pcb, *sheets]:
        with p.open("rb") as handle:
            prefix = handle.read(512)
        if prefix.startswith(b"version https://git-lfs.github.com/spec/"):
            fail("Git LFS object not downloaded: " + p.name)
        if not prefix or not (prefix.startswith(CFB) or b"RECORD=" in prefix.upper()
                              or b"|HEADER=" in prefix.upper()):
            fail("Not a recognizable Altium document: " + p.name)
    return project, sch, pcb, sheets, missing_libraries


def fingerprint(root):
    result = []
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            fail("Symlinks are not permitted in a project: " + str(p))
        if p.is_file():
            h = hashlib.sha256()
            with p.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    h.update(chunk)
            result.append({"path": p.relative_to(root).as_posix(),
                           "bytes": p.stat().st_size, "sha256": h.hexdigest()})
    return result


def json_write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def run(args, log, cwd=None, timeout=480):
    print("+ " + " ".join(map(str, args)), flush=True)
    with log.open("w", encoding="utf-8") as handle:
        try:
            result = subprocess.run([str(a) for a in args], cwd=cwd,
                                    stdout=handle, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
            return result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            handle.write("\n" + str(exc) + "\n")
            return 124


def native_project(root):
    project = root / (STEM + ".kicad_pro")
    sch = root / (STEM + ".kicad_sch")
    pcb = root / (STEM + ".kicad_pcb")
    for p in (project, sch, pcb):
        if not p.is_file() or p.stat().st_size == 0:
            fail("Missing native file: " + p.name)
    json.loads(project.read_text(encoding="utf-8"))
    for p, prefix in ((sch, "(kicad_sch"), (pcb, "(kicad_pcb")):
        with p.open("r", encoding="utf-8-sig") as handle:
            if not handle.read(128).lstrip().startswith(prefix):
                fail("Invalid KiCad file: " + p.name)
    return project, sch, pcb


def migrate(source, out):
    source = source.resolve()
    out = out.resolve()
    if out.is_relative_to(source) or source.is_relative_to(out):
        fail("Import output must be separate from source")
    if out.exists():
        fail("Refusing to replace previous import candidate: " + str(out))
    project, sch, pcb, sheets, missing = select_sources(source)
    originals = fingerprint(source)
    out.mkdir(parents=True)
    candidate = out / "candidate"
    candidate.mkdir()
    logs = out / "logs"
    logs.mkdir()
    # Operate on a private copy. Some importers create library tables or
    # converted symbols beside the source during import.
    working = out / "source-copy"
    shutil.copytree(source, working)
    copied_sch = working / sch.relative_to(source)
    copied_pcb = working / pcb.relative_to(source)
    manifest = {"status": "IMPORT_PENDING_REVIEW",
                "source_commit": os_commit(),
                "source_project": project.relative_to(source).as_posix(),
                "root_schematic": sch.relative_to(source).as_posix(),
                "board": pcb.relative_to(source).as_posix(),
                "source_sheet_count": len(sheets), "source_files": originals,
                "missing_external_libraries": missing}
    json_write(out / "import-report.json", manifest)
    if run([CLI, "version"], logs / "version.txt"):
        fail("KiCad CLI unavailable")
    manifest["kicad_version"] = (logs / "version.txt").read_text(encoding="utf-8").strip()
    if run([CLI, "import", "--help"], logs / "import-help.txt"):
        fail("Full-project CLI import is unavailable in this KiCad build; use a compatible nightly. No partial PCB will be published.")
    if run([CLI, "import", "--output", candidate / (STEM + ".kicad_pro"),
            copied_pcb, copied_sch], logs / "import.txt", cwd=candidate):
        fail("Full project import failed. See import.txt; candidate must not be published.")
    native_project(candidate)
    actual = len(list(candidate.rglob("*.kicad_sch")))
    manifest["imported_sheet_files"] = actual
    if actual < len(sheets):
        fail("Possible missing schematic sheets: review importer output; automatic publication blocked.")
    if fingerprint(source) != originals:
        fail("Source changed during migration")
    # Reject symlinks and copy only native EDA data into the editable candidate.
    manifest["native_files"] = fingerprint(candidate)
    manifest["status"] = "IMPORTED_NOT_VALIDATED"
    json_write(out / "import-report.json", manifest)
    shutil.rmtree(working)
    print("Imported candidate, still requires ERC/DRC and connectivity review.")


def os_commit():
    import os
    return os.environ.get("GITHUB_SHA", "local")


def publish_candidate(import_dir, destination):
    source = (import_dir / "candidate").resolve()
    manifest = json.loads((import_dir / "import-report.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "IMPORTED_NOT_VALIDATED":
        fail("No completed import")
    native_project(source)
    if any(destination.glob("*.kicad_pro")) or any(destination.glob("*.kicad_pcb")):
        fail("Native project already exists; do not reimport over editable files")
    destination.mkdir(parents=True, exist_ok=True)
    for p in sorted(source.rglob("*")):
        if p.is_symlink():
            fail("Unexpected link in import")
        if p.is_file() and (p.suffix.lower() in NATIVE_EXTENSIONS or p.name in NATIVE_NAMES):
            target = destination / p.relative_to(source)
            if target.exists():
                fail("Candidate output would overwrite " + str(target))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, target)
    native_project(destination)
    json_write(destination / "import-provenance.json", manifest)


def link_index(out, statuses, state, project_url):
    files = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name != "index.html":
            if p.relative_to(out).parts[0] == "logs":
                continue
            rel = p.relative_to(out).as_posix()
            url = quote(rel)
            title = html.escape(rel)
            if p.suffix.lower() in {".png", ".svg"}:
                files.append(f'<section><h3>{title}</h3><a href="{url}"><img loading="lazy" src="{url}" alt="{title}"></a></section>')
            else:
                files.append(f'<p><a href="{url}">{title}</a></p>')
    status_rows = "".join(f'<li>{html.escape(str(k))}: {html.escape(str(v))}</li>'
                          for k, v in statuses.items())
    project = f'<p><a href="{html.escape(project_url, quote=True)}">KiCad files on GitHub</a> · <a href="https://kicanvas.org/">Interactive KiCanvas viewer</a></p>' if project_url else ""
    page = """<!doctype html><html lang="uk"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NotOnlyFans — hardware review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#111922;color:#e3eaf0;font:16px system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:16px}h1{font-size:24px}h2{font-size:19px}
a{color:#86d5ef;overflow-wrap:anywhere}section{margin:14px 0;padding:12px;border:1px solid #344454;border-radius:8px;background:#1a2633}
img{display:block;width:100%;height:auto;max-height:85vh;object-fit:contain;background:white}
small,p,li{line-height:1.5;overflow-wrap:anywhere}.warn{color:#ffc079}
</style><main><h1>NotOnlyFans · апаратна частина</h1>"""
    page += '<p class="warn">' + html.escape(state) + "</p>"
    page += '<small>Commit: ' + html.escape(os_commit()) + "</small>" + project
    page += "<h2>Перевірки / експорт</h2><ul>" + status_rows + "</ul>"
    page += "<p>Результати ERC/DRC не підтверджують електричну безпеку, номінали, монтаж і правильність перенесення з Altium. Не замовляти плату без окремої перевірки.</p>"
    page += "".join(files) + "</main></html>"
    (out / "index.html").write_text(page, encoding="utf-8")


def review(source, out, manufacture=False, project_url=""):
    source, out = source.resolve(), out.resolve()
    if out.is_relative_to(source) or source.is_relative_to(out):
        fail("Review output must be separate from project")
    if out.exists():
        fail("Refusing to overwrite earlier review")
    out.mkdir(parents=True)
    if not (source / (STEM + ".kicad_pro")).exists():
        if list(source.rglob("*.kicad_sch")) or list(source.rglob("*.kicad_pcb")):
            fail("Incomplete native project; expected NotOnlyFans.kicad_pro")
        link_index(out, {}, "Очікується актуальний проєкт. Стару плату не використано.", "")
        json_write(out / "status.json", {"status": "WAITING_FOR_CURRENT_PROJECT"})
        return 0
    native_project(source)
    logs = out / "logs"
    logs.mkdir()
    reports = out / "reports"
    reports.mkdir()
    for name in ("schematic", "board-top", "board-bottom"):
        (out / name).mkdir()
    statuses = {}
    # Make a scratch project so no ERC, plot or library initializer changes
    # the editable native source. Model/library paths must be project-relative.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="kicad-review-") as temp:
        design = Path(temp) / "project"
        shutil.copytree(source, design)
        _, sch, pcb = native_project(design)
        def task(name, args, *, rule=False):
            rc = run([CLI, *args], logs / (name + ".txt"), cwd=design)
            statuses[name] = ("PASS" if rc == 0 else "VIOLATIONS" if rule and rc == 5 else "FAILED") + f" (exit {rc})"
            return rc
        erc = task("ERC", ["sch", "erc", "--format", "json", "--severity-all",
                           "--exit-code-violations", "-o", reports / "erc.json", sch], rule=True)
        drc = task("DRC_and_schematic_parity", ["pcb", "drc", "--format", "json",
                   "--severity-all", "--schematic-parity", "--all-track-errors",
                   "--exit-code-violations", "-o", reports / "drc.json", pcb], rule=True)
        # Always keep review evidence, even when rules report violations.
        if erc == 0 and not (reports / "erc.json").is_file():
            erc = 1
            statuses["ERC"] = "FAILED (missing report)"
        if drc == 0 and not (reports / "drc.json").is_file():
            drc = 1
            statuses["DRC_and_schematic_parity"] = "FAILED (missing report)"
        task("schematic_pdf", ["sch", "export", "pdf", "-o", out / "schematic.pdf", sch])
        task("schematic_svg", ["sch", "export", "svg", "-o", str(out / "schematic") + "/", sch])
        task("BOM", ["sch", "export", "bom", "-o", out / "bom.csv", sch])
        task("netlist", ["sch", "export", "netlist", "-o", out / "netlist.xml", "--format", "kicadxml", sch])
        for side, layers in (("top", "F.Cu,F.Mask,F.Silkscreen,Edge.Cuts"),
                             ("bottom", "B.Cu,B.Mask,B.Silkscreen,Edge.Cuts")):
            task("PCB_" + side, ["pcb", "export", "svg", "--mode-single",
                 "--fit-page-to-board", "--layers", layers, "-o",
                 str(out / ("board-" + side)) + "/", pcb])
            task("render_" + side, ["pcb", "render", "--side", side,
                 "--width", "1400", "--height", "1000", "-o", out / (side + ".png"), pcb])
        task("STEP", ["pcb", "export", "step", "-o", out / "board.step", pcb])
        if manufacture and erc == 0 and drc == 0:
            fab = out / "fabrication-draft"
            fab.mkdir()
            g = task("gerbers", ["pcb", "export", "gerbers", "--board-plot-params",
                     "-o", str(fab) + "/", pcb])
            d = task("drill", ["pcb", "export", "drill", "-o", str(fab) + "/", pcb])
            # No claim of fabricator-specific approval or verified layer stack.
            (fab / "READ_BEFORE_ORDERING.txt").write_text(
                "DRAFT: verify copper stack, all manufacturing layers, drills, outline, "
                "connectors, power stage and fabrication requirements before ordering.\n", encoding="utf-8")
            if g or d:
                statuses["manufacturing"] = "INCOMPLETE_DRAFT"
            else:
                with zipfile.ZipFile(out / "fabrication-draft.zip", "w", zipfile.ZIP_DEFLATED) as z:
                    for p in fab.rglob("*"):
                        if p.is_file():
                            z.write(p, p.relative_to(fab))
        elif manufacture:
            statuses["manufacturing"] = "BLOCKED by ERC/DRC"
    clean = erc == drc == 0
    complete = all(v.startswith("PASS") for v in statuses.values())
    label = ("ERC/DRC пройдено; ручна перевірка все одно необхідна." if clean
             else "ERC/DRC не пройдено або є помилка виконання. Не для виробництва.")
    if not complete:
        label += " Деякі перевірки або експорти не виконано — дивись звіт."
    json_write(out / "status.json", {"status": "REVIEW_ONLY", "rules_pass": clean,
                                      "all_tasks_pass": complete,
                                      "results": statuses, "commit": os_commit()})
    link_index(out, statuses, label, project_url)
    return 0 if clean and complete else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("import")
    p.add_argument("--source", type=Path, default=CURRENT)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("candidate")
    p.add_argument("--import-dir", type=Path, required=True)
    p.add_argument("--destination", type=Path, default=NATIVE)
    p = sub.add_parser("review")
    p.add_argument("--source", type=Path, default=NATIVE)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--manufacturing-draft", action="store_true")
    p.add_argument("--project-url", default="")
    args = parser.parse_args()
    try:
        if args.command == "import":
            migrate(args.source, args.out)
        elif args.command == "candidate":
            publish_candidate(args.import_dir, args.destination)
        else:
            return review(args.source, args.out, args.manufacturing_draft, args.project_url)
    except (DesignError, OSError, ValueError, TypeError, KeyError) as exc:
        print("Hardware pipeline: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
