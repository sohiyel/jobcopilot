"""Tests for JobCopilot configuration loading and validation."""

import os
import tempfile

import pytest
import yaml

from backend.app.core.config import (
    JobCopilotConfig,
    ModelsConfig,
    PlanConfig,
    RAGConfig,
    UploadsConfig,
    get_jobcopilot_config,
)


@pytest.fixture
def sample_config_dict():
    """Return a sample configuration dictionary."""
    return {
        "plans": {
            "registered": {
                "file_cap": 5,
                "generation_cap_type": "lifetime",
                "generation_cap": 3,
                "rpm": 0,
            },
            "subscribed": {
                "file_cap": 10,
                "generation_cap_type": "monthly",
                "generation_cap": 30,
                "rpm": 0,
            },
            "premium": {
                "file_cap": 20,
                "generation_cap_type": "none",
                "generation_cap": None,
                "rpm": 1,
            },
        },
        "uploads": {
            "max_upload_mb": 5,
            "allowed_mime": [
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "text/plain",
            ],
        },
        "rag": {"chunk_size": 800, "chunk_overlap": 120, "top_k": 12},
        "models": {"embed": "text-embedding-3-small", "chat": "gpt-4o-mini"},
    }


@pytest.fixture
def temp_config_file(sample_config_dict):
    """Create a temporary config file for testing."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(sample_config_dict, f)
        temp_path = f.name
    yield temp_path
    # Cleanup
    os.unlink(temp_path)


def test_plan_config_validation():
    """Test PlanConfig validation."""
    # Valid config
    plan = PlanConfig(file_cap=5, generation_cap_type="lifetime", generation_cap=3, rpm=0)
    assert plan.file_cap == 5
    assert plan.generation_cap_type == "lifetime"
    assert plan.generation_cap == 3
    assert plan.rpm == 0

    # Invalid file_cap
    with pytest.raises(ValueError, match="file_cap must be positive"):
        PlanConfig(file_cap=0, generation_cap_type="lifetime", generation_cap=3, rpm=0)

    # Invalid generation_cap for "none" type
    with pytest.raises(ValueError, match="generation_cap must be null"):
        PlanConfig(file_cap=5, generation_cap_type="none", generation_cap=100, rpm=0)

    # Missing generation_cap for "lifetime" type
    with pytest.raises(ValueError, match="generation_cap must be specified"):
        PlanConfig(file_cap=5, generation_cap_type="lifetime", generation_cap=None, rpm=0)


def test_uploads_config_validation():
    """Test UploadsConfig validation."""
    # Valid config
    uploads = UploadsConfig(max_upload_mb=10, allowed_mime=["application/pdf"])
    assert uploads.max_upload_mb == 10
    assert uploads.allowed_mime == ["application/pdf"]

    # Invalid max_upload_mb
    with pytest.raises(ValueError, match="max_upload_mb must be positive"):
        UploadsConfig(max_upload_mb=0, allowed_mime=["application/pdf"])


def test_rag_config_validation():
    """Test RAGConfig validation."""
    # Valid config
    rag = RAGConfig(chunk_size=800, chunk_overlap=120, top_k=12)
    assert rag.chunk_size == 800
    assert rag.chunk_overlap == 120
    assert rag.top_k == 12

    # Invalid chunk_size
    with pytest.raises(ValueError, match="chunk_size must be between"):
        RAGConfig(chunk_size=3000, chunk_overlap=120, top_k=12)

    # Invalid chunk_overlap
    with pytest.raises(ValueError, match="chunk_overlap must be between"):
        RAGConfig(chunk_size=800, chunk_overlap=1000, top_k=12)

    # Invalid top_k
    with pytest.raises(ValueError, match="top_k must be between"):
        RAGConfig(chunk_size=800, chunk_overlap=120, top_k=100)


def test_load_from_yaml(temp_config_file):
    """Test loading config from YAML file."""
    config = JobCopilotConfig.from_yaml(temp_config_file)

    assert config.plans.registered.file_cap == 5
    assert config.plans.registered.generation_cap == 3
    assert config.plans.subscribed.file_cap == 10
    assert config.plans.premium.file_cap == 20
    assert config.plans.premium.generation_cap is None
    assert config.uploads.max_upload_mb == 5
    assert config.rag.chunk_size == 800
    assert config.models.embed == "text-embedding-3-small"


def test_load_missing_file():
    """Test loading from non-existent file raises error."""
    with pytest.raises(FileNotFoundError):
        JobCopilotConfig.from_yaml("/nonexistent/config.yaml")


def test_env_override_plans(temp_config_file):
    """Test environment variable overrides for plans."""
    # Set environment variables
    os.environ["JC_PLANS_REGISTERED_FILE_CAP"] = "10"
    os.environ["JC_PLANS_REGISTERED_GENERATION_CAP"] = "5"
    os.environ["JC_PLANS_PREMIUM_RPM"] = "2"

    try:
        config = JobCopilotConfig.from_yaml_with_env_overrides(temp_config_file)

        # Check overrides applied
        assert config.plans.registered.file_cap == 10
        assert config.plans.registered.generation_cap == 5
        assert config.plans.premium.rpm == 2

        # Check non-overridden values remain
        assert config.plans.subscribed.file_cap == 10  # Original value
    finally:
        # Cleanup
        del os.environ["JC_PLANS_REGISTERED_FILE_CAP"]
        del os.environ["JC_PLANS_REGISTERED_GENERATION_CAP"]
        del os.environ["JC_PLANS_PREMIUM_RPM"]


def test_env_override_uploads(temp_config_file):
    """Test environment variable overrides for uploads."""
    os.environ["JC_UPLOADS_MAX_UPLOAD_MB"] = "10"
    os.environ["JC_UPLOADS_ALLOWED_MIME"] = "application/pdf,text/plain"

    try:
        config = JobCopilotConfig.from_yaml_with_env_overrides(temp_config_file)

        assert config.uploads.max_upload_mb == 10
        assert config.uploads.allowed_mime == ["application/pdf", "text/plain"]
    finally:
        del os.environ["JC_UPLOADS_MAX_UPLOAD_MB"]
        del os.environ["JC_UPLOADS_ALLOWED_MIME"]


def test_env_override_rag(temp_config_file):
    """Test environment variable overrides for RAG settings."""
    os.environ["JC_RAG_CHUNK_SIZE"] = "1000"
    os.environ["JC_RAG_CHUNK_OVERLAP"] = "150"
    os.environ["JC_RAG_TOP_K"] = "15"

    try:
        config = JobCopilotConfig.from_yaml_with_env_overrides(temp_config_file)

        assert config.rag.chunk_size == 1000
        assert config.rag.chunk_overlap == 150
        assert config.rag.top_k == 15
    finally:
        del os.environ["JC_RAG_CHUNK_SIZE"]
        del os.environ["JC_RAG_CHUNK_OVERLAP"]
        del os.environ["JC_RAG_TOP_K"]


def test_env_override_models(temp_config_file):
    """Test environment variable overrides for models."""
    os.environ["JC_MODELS_EMBED"] = "text-embedding-3-large"
    os.environ["JC_MODELS_CHAT"] = "gpt-4o"

    try:
        config = JobCopilotConfig.from_yaml_with_env_overrides(temp_config_file)

        assert config.models.embed == "text-embedding-3-large"
        assert config.models.chat == "gpt-4o"
    finally:
        del os.environ["JC_MODELS_EMBED"]
        del os.environ["JC_MODELS_CHAT"]


def test_get_jobcopilot_config_default(temp_config_file):
    """Test get_jobcopilot_config with CONFIG_PATH env var."""
    os.environ["CONFIG_PATH"] = temp_config_file

    try:
        # Clear cache first
        get_jobcopilot_config.cache_clear()

        config = get_jobcopilot_config()
        assert config.plans.registered.file_cap == 5
        assert config.models.chat == "gpt-4o-mini"

        # Test caching - second call should return same instance
        config2 = get_jobcopilot_config()
        assert config is config2
    finally:
        del os.environ["CONFIG_PATH"]
        get_jobcopilot_config.cache_clear()


def test_get_jobcopilot_config_explicit_path(temp_config_file):
    """Test get_jobcopilot_config with explicit path."""
    get_jobcopilot_config.cache_clear()

    config = get_jobcopilot_config(config_path=temp_config_file)
    assert config.plans.registered.file_cap == 5

    get_jobcopilot_config.cache_clear()


def test_plan_config_rpm_validation():
    """Test RPM (rate limit) validation."""
    # Valid rpm
    plan = PlanConfig(file_cap=5, generation_cap_type="lifetime", generation_cap=3, rpm=1)
    assert plan.rpm == 1

    # Zero rpm (no limit)
    plan = PlanConfig(file_cap=5, generation_cap_type="lifetime", generation_cap=3, rpm=0)
    assert plan.rpm == 0

    # Negative rpm should fail
    with pytest.raises(ValueError, match="rpm must be non-negative"):
        PlanConfig(file_cap=5, generation_cap_type="lifetime", generation_cap=3, rpm=-1)


def test_models_config_defaults():
    """Test ModelsConfig with default values."""
    models = ModelsConfig()
    assert models.embed == "text-embedding-3-small"
    assert models.chat == "gpt-4o-mini"


def test_premium_plan_unlimited_generations():
    """Test premium plan with unlimited generations."""
    plan = PlanConfig(file_cap=20, generation_cap_type="none", generation_cap=None, rpm=1)
    assert plan.file_cap == 20
    assert plan.generation_cap_type == "none"
    assert plan.generation_cap is None
    assert plan.rpm == 1


def test_malformed_yaml():
    """Test that malformed YAML raises appropriate error."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write("plans:\n  - invalid: unclosed\n  - bad structure:")
        temp_path = f.name

    try:
        with pytest.raises(
            Exception
        ):  # Will raise either yaml.YAMLError or pydantic ValidationError
            JobCopilotConfig.from_yaml(temp_path)
    finally:
        os.unlink(temp_path)


def test_invalid_yaml_structure():
    """Test that invalid config structure raises validation error."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        # Missing required fields
        yaml.dump({"plans": {"registered": {"file_cap": 5}}}, f)
        temp_path = f.name

    try:
        with pytest.raises(Exception):  # pydantic ValidationError
            JobCopilotConfig.from_yaml(temp_path)
    finally:
        os.unlink(temp_path)


def test_config_with_directory_path():
    """Test that providing a directory path raises appropriate error."""
    temp_dir = tempfile.mkdtemp()
    try:
        # Directory exists but is not a file
        with pytest.raises(Exception):  # Will raise IsADirectoryError or PermissionError
            JobCopilotConfig.from_yaml(temp_dir)
    finally:
        os.rmdir(temp_dir)
