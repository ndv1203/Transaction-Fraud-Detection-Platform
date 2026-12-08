"""CLI entrypoint for downloading, validating, and preprocessing Sparkov data."""

from __future__ import annotations

import argparse
import gc
import sys
from pathlib import Path

# Ensure both project root (for `preprocessing`) and `src` (for `fraud_detection`)
# are importable when executing this script directly via `uv run python scripts/...`.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_PROJECT_ROOT), str(_PROJECT_ROOT / "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fraud_detection.config import load_config  # noqa: E402
from fraud_detection.utils.logger import get_logger  # noqa: E402
from preprocessing.loader import download_and_extract_raw_data  # noqa: E402
from preprocessing.pipeline import process_raw_file  # noqa: E402

logger = get_logger("scripts.run_preprocessing")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the preprocessing pipeline.

    Returns:
        Parsed `argparse.Namespace`.
    """
    parser = argparse.ArgumentParser(
        description="Run Sparkov CSV download, validation, and Parquet conversion."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional custom path to config.yaml.",
    )
    parser.add_argument(
        "--nrows",
        type=int,
        default=None,
        help="Optional row limit per file (useful for smoke tests).",
    )
    parser.add_argument(
        "--drop-pii",
        action="store_true",
        help="Drop PII columns (first, last, street) when writing interim Parquet.",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Ensure raw CSV files are downloaded from Google Drive before processing.",
    )
    return parser.parse_args()


def main() -> None:
    """Execute the raw data download, cleaning, validation, and Parquet workflow."""
    args = parse_args()
    cfg = load_config(args.config) if args.config else load_config()

    if args.download:
        download_and_extract_raw_data(settings=cfg)

    datasets = [
        (
            cfg.paths.raw_data / cfg.data_source.train_csv,
            cfg.paths.interim_data / "train_cleaned.parquet",
        ),
        (
            cfg.paths.raw_data / cfg.data_source.test_csv,
            cfg.paths.interim_data / "test_cleaned.parquet",
        ),
    ]

    for raw_csv, out_parquet in datasets:
        if not raw_csv.exists():
            logger.warning("Skipping missing raw dataset: %s", raw_csv)
            continue
        res = process_raw_file(
            raw_csv,
            output_parquet_path=out_parquet,
            settings=cfg,
            drop_pii=args.drop_pii,
            nrows=args.nrows,
        )
        logger.info(
            "Summary for %s: %s",
            raw_csv.name,
            res.validation_report.to_summary_dict(),
        )
        del res
        gc.collect()


if __name__ == "__main__":
    main()
