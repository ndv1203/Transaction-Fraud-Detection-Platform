"""Data loading, Google Drive archive extraction, and memory-optimized I/O."""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import gdown
import pandas as pd

from fraud_detection.config import Settings, load_config
from fraud_detection.utils.logger import get_logger

logger = get_logger(__name__)

# Downcast numeric types during CSV parsing to keep peak memory safe on 8GB RAM.
SPARKOV_DTYPE_MAP: dict[str, str] = {
    "cc_num": "string",
    "merchant": "category",
    "category": "category",
    "amt": "float32",
    "first": "string",
    "last": "string",
    "gender": "category",
    "street": "string",
    "city": "string",
    "state": "category",
    "state_code": "category",
    "zip": "string",
    "lat": "float32",
    "long": "float32",
    "lon": "float32",
    "city_pop": "int32",
    "job": "category",
    "dob": "string",
    "trans_num": "string",
    "unix_time": "int64",
    "merch_lat": "float32",
    "merch_long": "float32",
    "merch_lon": "float32",
    "is_fraud": "int8",
}


def download_and_extract_raw_data(
    settings: Settings | None = None,
    force_download: bool = False,
) -> tuple[Path, Path]:
    """Download the Sparkov zip archive from Google Drive and extract CSV files.

    Checks whether `fraudTrain.csv` and `fraudTest.csv` already exist in
    `data/raw/` before downloading to prevent duplicate downloads.

    Args:
        settings: Optional loaded `Settings` object. Loads default config if `None`.
        force_download: Whether to re-download even if raw CSV files exist on disk.

    Returns:
        Tuple of `(train_csv_path, test_csv_path)` inside `data/raw/`.

    Raises:
        RuntimeError: If downloading or archive extraction fails.
    """
    cfg = settings if settings is not None else load_config()
    raw_dir = cfg.paths.raw_data
    raw_dir.mkdir(parents=True, exist_ok=True)

    train_csv_path = raw_dir / cfg.data_source.train_csv
    test_csv_path = raw_dir / cfg.data_source.test_csv

    if not force_download and train_csv_path.exists() and test_csv_path.exists():
        logger.info(
            "Raw dataset files already exist in %s. Skipping download.",
            raw_dir,
        )
        return train_csv_path, test_csv_path

    archive_path = raw_dir / cfg.data_source.archive_name
    file_id = cfg.data_source.gdrive_file_id

    if not archive_path.exists() or force_download:
        logger.info(
            "Downloading dataset archive from Google Drive (ID: %s) to %s...",
            file_id,
            archive_path,
        )
        downloaded_path = gdown.download(
            id=file_id,
            output=str(archive_path),
            quiet=False,
        )
        if not downloaded_path or not archive_path.exists():
            raise RuntimeError(
                "Failed to download archive from Google Drive. Verify that the "
                "file sharing permission is set to 'Anyone with the link'."
            )

    logger.info("Extracting %s into %s...", archive_path.name, raw_dir)
    with zipfile.ZipFile(archive_path, "r") as zip_ref:
        for member in zip_ref.infolist():
            if member.is_dir():
                continue
            target_filename = Path(member.filename).name
            if not target_filename:
                continue
            target_path = raw_dir / target_filename
            with (
                zip_ref.open(member) as source_stream,
                target_path.open("wb") as target_file,
            ):
                shutil.copyfileobj(source_stream, target_file)

    if cfg.data_source.remove_zip_after_extract and archive_path.exists():
        logger.info(
            "Removing temporary zip archive %s to save disk space.",
            archive_path,
        )
        archive_path.unlink()

    if not train_csv_path.exists() or not test_csv_path.exists():
        extracted_files = [p.name for p in raw_dir.iterdir() if p.is_file()]
        raise RuntimeError(
            f"Expected '{train_csv_path.name}' and '{test_csv_path.name}' in "
            f"{raw_dir}, but found: {extracted_files}"
        )

    logger.info(
        "Successfully prepared raw CSV files: %s, %s",
        train_csv_path.name,
        test_csv_path.name,
    )
    return train_csv_path, test_csv_path


def load_raw_csv(
    file_path: str | Path,
    *,
    dtype_map: dict[str, str] | None = None,
    usecols: Sequence[str] | Callable[[str], bool] | None = None,
    nrows: int | None = None,
    parse_dates: bool = True,
) -> pd.DataFrame:
    """Load a raw Sparkov CSV file with memory-optimized data types.

    Args:
        file_path: Path to the CSV file (`fraudTrain.csv` or `fraudTest.csv`).
        dtype_map: Optional custom column dtype mapping. Defaults to
            `SPARKOV_DTYPE_MAP`.
        usecols: Optional sequence of column names or predicate to filter columns.
        nrows: Optional limit on the number of rows to read.
        parse_dates: Whether to parse `trans_date_trans_time` and `dob`.

    Returns:
        Loaded `pandas.DataFrame`.

    Raises:
        FileNotFoundError: If `file_path` does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Raw CSV file not found: {path}")

    effective_dtypes = dtype_map if dtype_map is not None else SPARKOV_DTYPE_MAP
    logger.info("Loading raw CSV from %s (nrows=%s)...", path, nrows)

    df = pd.read_csv(
        path,
        dtype=effective_dtypes,
        usecols=usecols,
        nrows=nrows,
        low_memory=False,
    )

    if parse_dates:
        if (
            "trans_date_trans_time" in df.columns
            and not pd.api.types.is_datetime64_any_dtype(df["trans_date_trans_time"])
        ):
            df["trans_date_trans_time"] = pd.to_datetime(
                df["trans_date_trans_time"],
                format="%Y-%m-%d %H:%M:%S",
                errors="coerce",
            )
        if "dob" in df.columns and not pd.api.types.is_datetime64_any_dtype(df["dob"]):
            df["dob"] = pd.to_datetime(df["dob"], format="%Y-%m-%d", errors="coerce")

    mem_mb = df.memory_usage(deep=True).sum() / (1024**2)
    logger.info(
        "Loaded %s rows x %s cols from %s (%.2f MB).",
        f"{len(df):,}",
        df.shape[1],
        path.name,
        mem_mb,
    )
    return df


def save_parquet(
    df: pd.DataFrame,
    file_path: str | Path,
    *,
    compression: str = "snappy",
    index: bool = False,
    **kwargs: Any,
) -> Path:
    """Save a DataFrame to Apache Parquet format.

    Args:
        df: DataFrame to persist.
        file_path: Destination `.parquet` path.
        compression: Parquet compression codec. Defaults to `"snappy"`.
        index: Whether to write the DataFrame index. Defaults to `False`.
        **kwargs: Additional keyword arguments forwarded to `DataFrame.to_parquet`.

    Returns:
        Resolved `Path` to the written Parquet file.
    """
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(
        path, engine="pyarrow", compression=compression, index=index, **kwargs
    )
    logger.info(
        "Saved DataFrame (%s rows x %s cols) to %s.",
        f"{len(df):,}",
        df.shape[1],
        path,
    )
    return path


def load_parquet(
    file_path: str | Path,
    *,
    columns: Sequence[str] | None = None,
    **kwargs: Any,
) -> pd.DataFrame:
    """Load a DataFrame from an Apache Parquet file.

    Args:
        file_path: Path to the `.parquet` file.
        columns: Optional subset of column names to read.
        **kwargs: Additional keyword arguments forwarded to `pandas.read_parquet`.

    Returns:
        Loaded `pandas.DataFrame`.

    Raises:
        FileNotFoundError: If `file_path` does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Parquet file not found: {path}")
    df = pd.read_parquet(path, engine="pyarrow", columns=columns, **kwargs)
    logger.info(
        "Loaded Parquet (%s rows x %s cols) from %s.",
        f"{len(df):,}",
        df.shape[1],
        path,
    )
    return df
