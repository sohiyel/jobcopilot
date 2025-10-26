"""JobCopilot configuration loader with YAML and environment variable support.

This module loads configuration from config.yaml and allows environment variable overrides.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator


class PlanConfig(BaseModel):
    """Configuration for a user plan tier."""

    file_cap: int = Field(..., description="Maximum number of files allowed")
    generation_cap_type: Literal["lifetime", "monthly", "none"] = Field(
        ..., description="Type of generation limit"
    )
    generation_cap: int | None = Field(
        ..., description="Number of generations allowed (null for unlimited)"
    )
    rpm: int = Field(0, description="Rate limit in requests per minute (0 = no limit)")

    @field_validator("file_cap")
    @classmethod
    def validate_file_cap(cls, v: int) -> int:
        """Validate file cap is positive."""
        if v <= 0:
            raise ValueError("file_cap must be positive")
        return v

    @field_validator("generation_cap")
    @classmethod
    def validate_generation_cap(cls, v: int | None, info) -> int | None:
        """Validate generation cap is positive or None."""
        if v is not None and v <= 0:
            raise ValueError("generation_cap must be positive or null")
        cap_type = info.data.get("generation_cap_type")
        if cap_type == "none" and v is not None:
            raise ValueError("generation_cap must be null when generation_cap_type is 'none'")
        if cap_type in ("lifetime", "monthly") and v is None:
            raise ValueError(
                f"generation_cap must be specified when generation_cap_type is '{cap_type}'"
            )
        return v

    @field_validator("rpm")
    @classmethod
    def validate_rpm(cls, v: int) -> int:
        """Validate rpm is non-negative."""
        if v < 0:
            raise ValueError("rpm must be non-negative")
        return v


class PlansConfig(BaseModel):
    """Configuration for all plan tiers."""

    registered: PlanConfig
    subscribed: PlanConfig
    premium: PlanConfig


class UploadsConfig(BaseModel):
    """Configuration for file uploads."""

    max_upload_mb: int = Field(5, description="Maximum upload size in MB")
    allowed_mime: list[str] = Field(
        default_factory=lambda: [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain",
        ],
        description="Allowed MIME types",
    )

    @field_validator("max_upload_mb")
    @classmethod
    def validate_max_upload_mb(cls, v: int) -> int:
        """Validate max upload size is positive."""
        if v <= 0:
            raise ValueError("max_upload_mb must be positive")
        return v


class RAGConfig(BaseModel):
    """Configuration for RAG (Retrieval-Augmented Generation)."""

    chunk_size: int = Field(800, description="Token size for document chunks")
    chunk_overlap: int = Field(120, description="Token overlap between chunks")
    top_k: int = Field(12, description="Number of top chunks to retrieve")

    @field_validator("chunk_size")
    @classmethod
    def validate_chunk_size(cls, v: int) -> int:
        """Validate chunk size is within reasonable bounds."""
        if v <= 0 or v > 2048:
            raise ValueError("chunk_size must be between 1 and 2048")
        return v

    @field_validator("chunk_overlap")
    @classmethod
    def validate_chunk_overlap(cls, v: int) -> int:
        """Validate chunk overlap is within reasonable bounds."""
        if v < 0 or v > 512:
            raise ValueError("chunk_overlap must be between 0 and 512")
        return v

    @field_validator("top_k")
    @classmethod
    def validate_top_k(cls, v: int) -> int:
        """Validate top_k is within reasonable bounds."""
        if v <= 0 or v > 50:
            raise ValueError("top_k must be between 1 and 50")
        return v


class ModelsConfig(BaseModel):
    """Configuration for LLM models."""

    embed: str = Field("text-embedding-3-small", description="Embedding model name")
    chat: str = Field("gpt-4o-mini", description="Chat model name")


class JobCopilotConfig(BaseModel):
    """Main configuration for JobCopilot application."""

    plans: PlansConfig
    uploads: UploadsConfig
    rag: RAGConfig
    models: ModelsConfig

    @classmethod
    def from_yaml(cls, config_path: str | Path) -> "JobCopilotConfig":
        """Load configuration from YAML file.

        Args:
            config_path: Path to config.yaml file

        Returns:
            JobCopilotConfig instance

        Raises:
            FileNotFoundError: If config file doesn't exist
            yaml.YAMLError: If YAML parsing fails
            ValueError: If configuration validation fails
        """
        config_path = Path(config_path)
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(config_path, "r") as f:
            data = yaml.safe_load(f)

        return cls(**data)

    @classmethod
    def from_yaml_with_env_overrides(cls, config_path: str | Path) -> "JobCopilotConfig":
        """Load configuration from YAML and apply environment variable overrides.

        Environment variables follow the pattern:
        - JC_PLANS_<PLAN>_<KEY> (e.g., JC_PLANS_REGISTERED_FILE_CAP=10)
        - JC_UPLOADS_<KEY> (e.g., JC_UPLOADS_MAX_UPLOAD_MB=10)
        - JC_RAG_<KEY> (e.g., JC_RAG_CHUNK_SIZE=1000)
        - JC_MODELS_<KEY> (e.g., JC_MODELS_CHAT=gpt-4)

        Args:
            config_path: Path to config.yaml file

        Returns:
            JobCopilotConfig instance with env overrides applied
        """
        # Load base config from YAML
        config = cls.from_yaml(config_path)
        data = config.model_dump()

        # Apply environment variable overrides
        data = cls._apply_env_overrides(data)

        # Rebuild config with overrides
        return cls(**data)

    @staticmethod
    def _apply_env_overrides(data: dict[str, Any]) -> dict[str, Any]:
        """Apply environment variable overrides to config data.

        Args:
            data: Config data dictionary

        Returns:
            Updated config data with env overrides
        """
        # Override plans
        for plan_name in ["registered", "subscribed", "premium"]:
            for key in ["file_cap", "generation_cap", "rpm"]:
                env_key = f"JC_PLANS_{plan_name.upper()}_{key.upper()}"
                if env_key in os.environ:
                    value = os.environ[env_key]
                    # Convert to appropriate type
                    if key in ("file_cap", "generation_cap", "rpm"):
                        data["plans"][plan_name][key] = (
                            int(value) if value.lower() != "null" else None
                        )

            # Override generation_cap_type
            env_key = f"JC_PLANS_{plan_name.upper()}_GENERATION_CAP_TYPE"
            if env_key in os.environ:
                data["plans"][plan_name]["generation_cap_type"] = os.environ[env_key]

        # Override uploads
        if "JC_UPLOADS_MAX_UPLOAD_MB" in os.environ:
            data["uploads"]["max_upload_mb"] = int(os.environ["JC_UPLOADS_MAX_UPLOAD_MB"])

        if "JC_UPLOADS_ALLOWED_MIME" in os.environ:
            data["uploads"]["allowed_mime"] = [
                mime.strip() for mime in os.environ["JC_UPLOADS_ALLOWED_MIME"].split(",")
            ]

        # Override RAG
        for key in ["chunk_size", "chunk_overlap", "top_k"]:
            env_key = f"JC_RAG_{key.upper()}"
            if env_key in os.environ:
                data["rag"][key] = int(os.environ[env_key])

        # Override models
        for key in ["embed", "chat"]:
            env_key = f"JC_MODELS_{key.upper()}"
            if env_key in os.environ:
                data["models"][key] = os.environ[env_key]

        return data


@lru_cache
def get_jobcopilot_config(config_path: str | None = None) -> JobCopilotConfig:
    """Get cached JobCopilot configuration.

    Args:
        config_path: Optional path to config.yaml. If not provided, looks for CONFIG_PATH
                    environment variable or defaults to ./config.yaml

    Returns:
        JobCopilotConfig instance
    """
    if config_path is None:
        config_path = os.environ.get("CONFIG_PATH", "config.yaml")

    return JobCopilotConfig.from_yaml_with_env_overrides(config_path)


def get_plan_config(config: JobCopilotConfig, plan_name: str) -> PlanConfig:
    """Get plan configuration by name.

    Args:
        config: JobCopilot configuration instance
        plan_name: Plan name (registered, subscribed, premium)

    Returns:
        PlanConfig: Configuration for the specified plan

    Raises:
        ValueError: If plan name is invalid
    """
    if plan_name == "registered":
        return config.plans.registered
    elif plan_name == "subscribed":
        return config.plans.subscribed
    elif plan_name == "premium":
        return config.plans.premium
    else:
        raise ValueError(f"Invalid plan name: {plan_name}")
