"""Configuration loader and typed project settings management."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "configs" / "config.yaml"


@dataclass(frozen=True)
class ProjectConfig:
    """High-level project metadata and reproducibility settings."""

    name: str = "transaction-fraud-detection-platform"
    dataset: str = "sparkov_credit_card_fraud"
    seed: int = 42


@dataclass(frozen=True)
class PathsConfig:
    """Resolved filesystem paths for project data, models, and reports."""

    raw_data: Path = PROJECT_ROOT / "data" / "raw"
    interim_data: Path = PROJECT_ROOT / "data" / "interim"
    processed_data: Path = PROJECT_ROOT / "data" / "processed"
    models_dir: Path = PROJECT_ROOT / "models"
    reports_dir: Path = PROJECT_ROOT / "reports"

    @classmethod
    def from_dict(cls, data: dict[str, Any], root: Path = PROJECT_ROOT) -> PathsConfig:
        """Build `PathsConfig` by resolving relative paths against `root`.

        Args:
            data: Dictionary containing path entries from `config.yaml`.
            root: Project root directory for resolving relative paths.

        Returns:
            A `PathsConfig` instance with absolute `Path` attributes.
        """
        def _resolve(key: str, default: str) -> Path:
            path = Path(data.get(key, default))
            return path if path.is_absolute() else (root / path)

        return cls(
            raw_data=_resolve("raw_data", "data/raw"),
            interim_data=_resolve("interim_data", "data/interim"),
            processed_data=_resolve("processed_data", "data/processed"),
            models_dir=_resolve("models_dir", "models"),
            reports_dir=_resolve("reports_dir", "reports"),
        )


@dataclass(frozen=True)
class DataSourceConfig:
    """External dataset source configuration (Google Drive archive & CSV names)."""

    gdrive_file_id: str = "1Nnqnr2tv42mv5Pbtmj1eLSRszjOzbDw3"
    gdrive_url: str = ""
    archive_name: str = "sparkov_fraud.zip"
    train_csv: str = "fraudTrain.csv"
    test_csv: str = "fraudTest.csv"
    remove_zip_after_extract: bool = True


@dataclass(frozen=True)
class PreprocessingConfig:
    """Column definitions and parameters for preprocessing and splitting."""

    id_col: str = "trans_num"
    card_col: str = "cc_num"
    target_col: str = "is_fraud"
    timestamp_col: str = "trans_date_trans_time"
    unix_time_col: str = "unix_time"
    rename_cols: dict[str, str] = field(
        default_factory=lambda: {
            "state": "state_code",
            "long": "lon",
            "merch_long": "merch_lon",
        }
    )
    drop_cols: list[str] = field(
        default_factory=lambda: ["Unnamed: 0", "first", "last", "street"]
    )
    categorical_cols: list[str] = field(
        default_factory=lambda: [
            "merchant",
            "category",
            "gender",
            "state_code",
            "job",
        ]
    )
    numerical_cols: list[str] = field(
        default_factory=lambda: [
            "amt",
            "lat",
            "lon",
            "city_pop",
            "merch_lat",
            "merch_lon",
        ]
    )
    val_size: float = 0.15


@dataclass(frozen=True)
class TrainingConfig:
    """Model training and decision threshold parameters."""

    threshold: float = 0.5


@dataclass(frozen=True)
class AppConfig:
    """Backend FastAPI and Dashboard UI runtime configuration."""

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    ui_port: int = 8501


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL connection configuration."""

    url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fraud_detection"
    echo: bool = False


@dataclass(frozen=True)
class Settings:
    """Root typed configuration container for the entire platform."""

    project: ProjectConfig = field(default_factory=ProjectConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    data_source: DataSourceConfig = field(default_factory=DataSourceConfig)
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    training: TrainingConfig = field(default_factory=TrainingConfig)
    app: AppConfig = field(default_factory=AppConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    raw: dict[str, Any] = field(default_factory=dict)


def load_raw_config(config_path: str | Path = CONFIG_PATH) -> dict[str, Any]:
    """Load the raw YAML configuration dictionary from disk.

    Args:
        config_path: Path to the YAML configuration file.

    Returns:
        Parsed dictionary from YAML.

    Raises:
        FileNotFoundError: If `config_path` does not exist.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def load_config(config_path: str | Path = CONFIG_PATH) -> Settings:
    """Load and parse the project YAML configuration into typed dataclasses.

    Environment variable `DATABASE_URL`, if set, takes precedence over the
    `database.url` value in `configs/config.yaml`.

    Args:
        config_path: Path to the YAML configuration file.

    Returns:
        A populated `Settings` instance.
    """
    raw = load_raw_config(config_path)

    proj_raw = raw.get("project", {})
    source_raw = raw.get("data_source", {})
    prep_raw = raw.get("preprocessing", {})
    train_raw = raw.get("training", {})
    app_raw = raw.get("app", {})
    db_raw = raw.get("database", {})

    default_db_url = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/fraud_detection"
    )
    resolved_db_url = os.getenv("DATABASE_URL") or db_raw.get("url", default_db_url)

    return Settings(
        project=ProjectConfig(
            name=proj_raw.get("name", "transaction-fraud-detection-platform"),
            dataset=proj_raw.get("dataset", "sparkov_credit_card_fraud"),
            seed=int(proj_raw.get("seed", 42)),
        ),
        paths=PathsConfig.from_dict(raw.get("paths", {}), root=PROJECT_ROOT),
        data_source=DataSourceConfig(
            gdrive_file_id=source_raw.get(
                "gdrive_file_id", "1Nnqnr2tv42mv5Pbtmj1eLSRszjOzbDw3"
            ),
            gdrive_url=source_raw.get("gdrive_url", ""),
            archive_name=source_raw.get("archive_name", "sparkov_fraud.zip"),
            train_csv=source_raw.get("train_csv", "fraudTrain.csv"),
            test_csv=source_raw.get("test_csv", "fraudTest.csv"),
            remove_zip_after_extract=bool(
                source_raw.get("remove_zip_after_extract", True)
            ),
        ),
        preprocessing=PreprocessingConfig(
            id_col=prep_raw.get("id_col", "trans_num"),
            card_col=prep_raw.get("card_col", "cc_num"),
            target_col=prep_raw.get("target_col", "is_fraud"),
            timestamp_col=prep_raw.get("timestamp_col", "trans_date_trans_time"),
            unix_time_col=prep_raw.get("unix_time_col", "unix_time"),
            rename_cols=dict(
                prep_raw.get(
                    "rename_cols",
                    {"state": "state_code", "long": "lon", "merch_long": "merch_lon"},
                )
            ),
            drop_cols=list(
                prep_raw.get("drop_cols", ["Unnamed: 0", "first", "last", "street"])
            ),
            categorical_cols=list(
                prep_raw.get(
                    "categorical_cols",
                    ["merchant", "category", "gender", "state_code", "job"],
                )
            ),
            numerical_cols=list(
                prep_raw.get(
                    "numerical_cols",
                    ["amt", "lat", "lon", "city_pop", "merch_lat", "merch_lon"],
                )
            ),
            val_size=float(prep_raw.get("val_size", 0.15)),
        ),
        training=TrainingConfig(
            threshold=float(train_raw.get("threshold", 0.5)),
        ),
        app=AppConfig(
            api_host=app_raw.get("api_host", "0.0.0.0"),
            api_port=int(app_raw.get("api_port", 8000)),
            ui_port=int(app_raw.get("ui_port", 8501)),
        ),
        database=DatabaseConfig(
            url=resolved_db_url,
            echo=bool(db_raw.get("echo", False)),
        ),
        raw=raw,
    )
