#!/usr/bin/env python
"""One-command pipeline: meter file → findings table (≤25 rows, official format).

    python run_pipeline.py --input data.xlsx --output findings.xlsx
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import contracts as C  # noqa: E402
from src.pipeline.config import load_config  # noqa: E402
from src.pipeline.orchestrator import PipelineError, run  # noqa: E402
from src.pipeline.reporting import ensure_utf8_console, render_report  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Energy AI — find electricity waste in hourly meter data.")
    p.add_argument("--input", "-i", required=True, help="hourly meter file (.xlsx / .xls / .csv)")
    p.add_argument("--output", "-o", default="findings.xlsx",
                   help="findings file (.xlsx → also writes .csv next to it; or .csv). Default: findings.xlsx")
    p.add_argument("--config", "-c", help="JSON file overriding PipelineConfig fields")
    p.add_argument("--max-rows", type=int, default=None, help=f"max findings rows (≤ {C.MAX_FINDINGS})")
    p.add_argument("--no-refit", action="store_true", help="skip fit-on-arrival, use the saved model in artifacts/")
    p.add_argument("--hourly-out", help="also write the hourly predictions to this .csv")
    p.add_argument("--tariff", type=float, default=None, help="tariff AZN/kWh (overrides config)")
    p.add_argument("--report", help="also write the markdown summary report to this file")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    p.add_argument("-q", "--quiet", action="store_true", help="only warnings and the summary")
    return p.parse_args(argv)


def main(argv=None) -> int:
    ensure_utf8_console()  # before parse_args: --help contains non-cp1252 characters too
    a = parse_args(argv)
    level = logging.DEBUG if a.verbose else logging.WARNING if a.quiet else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    t0 = time.perf_counter()
    try:
        cfg = load_config(a.config, max_rows=a.max_rows, tariff_azn_per_kwh=a.tariff,
                          refit=False if a.no_refit else None)
        res = run(a.input, a.output, cfg, hourly_out=a.hourly_out)
    except FileNotFoundError as e:
        print(f"XƏTA: fayl tapılmadı — {e}", file=sys.stderr)
        return 2
    except PipelineError as e:
        print(f"XƏTA ({e.stage}): {e.message}", file=sys.stderr)
        return 3
    except ValueError as e:
        print(f"XƏTA: {e}", file=sys.stderr)
        return 4
    except Exception as e:  # noqa: BLE001 — last resort: still a clear message and non-zero exit
        logging.getLogger("run_pipeline").exception("unexpected failure")
        print(f"XƏTA (gözlənilməz): {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    report = render_report(res.summary, res.findings, res.timings,
                           warnings=res.warnings, tariff_source=cfg.tariff_source)
    print(report)
    print(f"\nModel: {res.model_source}")
    for p in res.outputs:
        print(f"Yazıldı: {p}")
    if a.report:
        Path(a.report).write_text(report + "\n", encoding="utf-8")
        print(f"Yazıldı: {a.report}")
    print(f"Ümumi icra müddəti: {time.perf_counter() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
