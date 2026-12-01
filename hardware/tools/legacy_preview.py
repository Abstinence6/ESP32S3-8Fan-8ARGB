#!/usr/bin/env python3
"""Isolated preview of an explicitly selected Altium revision; never promote partial imports."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import eda
from strip_routing import strip_routing


def preview(source, config, out, native, project_url="", *, current=False, unroute=False):
    if unroute and not current:
        eda.fail("Unrouting is only allowed on explicit current preview copies")
    prefix = "CURRENT_PREVIEW" if current else "ARCHIVAL"
    revision = "CURRENT_ALTIUM_PREVIEW_ONLY" if current else "ARCHIVAL_DEMO_ONLY"
    banner = "АКТУАЛЬНІ ВИХІДНИКИ — пробний імпорт" if current else "АРХІВНА РЕВІЗІЯ"
    if unroute:
        banner += " — БЕЗ ТРАСУВАННЯ"
    provenance = "current-preview" if current else "legacy"
    report_name = provenance + "-import.json"
    zip_name = provenance + "-kicad.zip"
    source, out, native = (p.resolve() for p in (source, out, native))
    if any(p.is_relative_to(source) or source.is_relative_to(p)
           for p in (out, native)):
        eda.fail("Preview output must be separate from source")
    if out.exists() or native.exists():
        eda.fail("Refusing to overwrite preview")
    manifest = json.loads(config.read_text(encoding="utf-8"))
    before = eda.fingerprint(source)
    with tempfile.TemporaryDirectory(prefix="altium-preview-") as tmp:
        work = Path(tmp)
        copied = work / "source"
        shutil.copytree(source, copied)
        eda.json_write(copied / "import.json", manifest)
        project, sch, board, sheets, missing = eda.select_sources(copied)
        report = {"revision": revision, "source_commit": eda.os_commit(),
                  "source_files": before, "source_sheet_count": len(sheets),
                  "missing_external_libraries": missing}
        full = False
        failure = ""
        attempt = work / "full"
        try:
            eda.migrate(copied, attempt)
            eda.publish_candidate(attempt, native)
            full = True
        except (eda.DesignError, OSError, ValueError) as exc:
            failure = str(exc)
            if native.exists():
                shutil.rmtree(native)
        if full:
            if unroute:
                report["routing_removed"] = strip_routing(native / "NotOnlyFans.kicad_pcb")
            report["status"] = prefix + "_FULL_IMPORT_NOT_VALIDATED"
            rc = eda.review(native, out, manufacture=False, project_url=project_url)
            if (attempt / "logs").is_dir():
                shutil.copytree(attempt / "logs", out / "logs" / "import")
            status = json.loads((out / "status.json").read_text(encoding="utf-8"))
            status["status"] = report["status"]
            status["revision"] = revision
            if current:
                status["rules_pass"] = False
                status["all_tasks_pass"] = False
            eda.json_write(out / "status.json", status)
            eda.json_write(out / report_name, report)
            eda.link_index(out, status["results"],
                           banner + " — повний імпорт не верифіковано. Не для виробництва.",
                           project_url)
        else:
            native.mkdir(parents=True)
            out.mkdir(parents=True)
            logs = out / "logs"
            logs.mkdir()
            if (attempt / "logs").is_dir():
                shutil.copytree(attempt / "logs", logs / "full-import")
            reports = out / "reports"
            reports.mkdir()
            statuses = {"Full_project_import": "UNAVAILABLE / FAILED: " + failure,
                        "ERC": "NOT RUN — schematic not imported",
                        "Schematic_parity": "NOT RUN — schematic not imported"}
            pcb = native / "NotOnlyFans.kicad_pcb"
            import_rc = eda.run([eda.CLI, "pcb", "import", "--format", "altium",
                                 "-o", pcb, board],
                                logs / "pcb-import.txt", cwd=copied, timeout=600)
            valid = False
            if import_rc == 0 and pcb.is_file():
                with pcb.open("r", encoding="utf-8-sig") as fh:
                    valid = fh.read(128).lstrip().startswith("(kicad_pcb")
            statuses["PCB_import"] = "PASS" if valid else f"FAILED (exit {import_rc})"
            if valid:
                if unroute:
                    report["routing_removed"] = strip_routing(pcb)
                def task(name, args, rule=False):
                    ret = eda.run([eda.CLI, *args], logs / (name + ".txt"),
                                  cwd=native, timeout=240)
                    statuses[name] = ("PASS" if ret == 0 else "VIOLATIONS" if rule and ret == 5
                                      else "FAILED") + f" (exit {ret})"
                # Board-only checks use imported/default board rules; NOT schematic parity.
                task("DRC_board_only", ["pcb", "drc", "--format", "json", "--severity-all",
                                       "--exit-code-violations", "-o", reports / "drc.json", pcb], True)
                for side, layers in (("top", "F.Cu,F.Mask,F.Silkscreen,Edge.Cuts"),
                                     ("bottom", "B.Cu,B.Mask,B.Silkscreen,Edge.Cuts")):
                    folder = out / ("board-" + side)
                    folder.mkdir()
                    task("PCB_" + side, ["pcb", "export", "svg", "--mode-single",
                         "--fit-page-to-board", "--exclude-drawing-sheet", "--layers", layers,
                         "-o", str(folder) + "/", pcb])
                    task("render_" + side, ["pcb", "render", "--side", side, "--width", "1400",
                         "--height", "1000", "--quality", "basic", "-o", out / (side + ".png"), pcb])
                task("STEP", ["pcb", "export", "step", "-o", out / "board.step", pcb])
            report["status"] = prefix + ("_PCB_ONLY" if valid else "_IMPORT_FAILED")
            report["full_import_error"] = failure
            status = {"status": report["status"], "revision": revision, "commit": eda.os_commit(),
                      "rules_pass": False, "all_tasks_pass": False, "results": statuses}
            eda.json_write(out / "status.json", status)
            eda.json_write(out / report_name, report)
            eda.link_index(out, statuses,
                (banner + " — імпортовано тільки PCB. Схема та відповідність мереж не перевірені. Не для виробництва."
                 if valid else banner + " — імпорт не виконано. Дивись звіти."),
                project_url if valid else "")
            # Partial success must never pass the full-project gate.
            rc = 1
        if "routing_removed" in report:
            removed = report["routing_removed"]
            status["routing_removed"] = removed
            status["results"]["Routing_removed"] = (
                f"Segments: {removed['segments']}; arcs: {removed['arcs']}; vias: {removed['vias']}; "
                f"footprints preserved: {removed['footprints_preserved']}"
            )
            eda.json_write(out / "status.json", status)
            eda.json_write(out / report_name, report)
        if eda.fingerprint(source) != before:
            eda.fail("Altium source changed during preview")
        if report["status"] != prefix + "_IMPORT_FAILED":
            eda.json_write(native / (provenance + "-provenance.json"), report)
            # Include a ZIP with actual native design (and all dependencies)
            # in the public review so it can be opened in KiCad without CI login.
            with eda.zipfile.ZipFile(out / zip_name, "w", eda.zipfile.ZIP_DEFLATED) as z:
                for p in sorted(native.rglob("*")):
                    if p.is_file() and (p.suffix.lower() in eda.NATIVE_EXTENSIONS
                                       or p.name in eda.NATIVE_NAMES
                                       or p.name.endswith("provenance.json")):
                        z.write(p, p.relative_to(native))
            eda.link_index(out, status["results"],
                (banner + " — повний імпорт не верифіковано. Не для виробництва."
                 if full else banner + " — тільки PCB; схема ще не імпортована. Не для виробництва."),
                project_url)
        # Current Altium preview is never an approved editable project.
        return 1 if current else rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--project-url", default="")
    parser.add_argument("--current", action="store_true", help="Explicit current Altium input; preview only")
    parser.add_argument("--unroute", action="store_true", help="Strip board-level tracks and vias from preview")
    args = parser.parse_args()
    try:
        return preview(args.source, args.config, args.out, args.native, args.project_url, current=args.current, unroute=args.unroute)
    except (eda.DesignError, OSError, ValueError, TypeError, KeyError) as exc:
        print("Altium preview: " + str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
