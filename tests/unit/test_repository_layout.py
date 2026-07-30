"""Repository-boundary regression tests."""

from pathlib import Path

from backend.app.config import Settings


ROOT = Path(__file__).resolve().parents[2]


def test_top_level_boundaries_are_present():
    expected_directories = {
        "backend",
        "web",
        "desktop",
        "bioplot",
        "sdk",
        "tests",
        "docs",
        "scripts",
        "deploy",
        "data",
        "legacy",
    }
    assert expected_directories <= {
        path.name for path in ROOT.iterdir() if path.is_dir()
    }


def test_legacy_and_runtime_assets_do_not_leak_into_root():
    retired_root_entries = {
        "doc",
        "test_data",
        "ux-preview",
        "Nlrp5小鼠",
        "behavapp.db",
        "test_behavapp.db",
        "test_bug_probe.db",
        "docker-compose.yml",
        "Dockerfile.api",
        "Dockerfile.worker",
        "nginx.conf",
        "cli.py",
        "v1_import.py",
        "_verify_routes.py",
    }
    assert not retired_root_entries.intersection(
        path.name for path in ROOT.iterdir()
    )


def test_default_runtime_paths_are_contained_in_data_directory():
    assert Settings.model_fields["database_url"].default == (
        "sqlite:///./data/behaviorapp.db"
    )
    assert Settings.model_fields["file_storage_root"].default == "./data/files"
    assert (ROOT / "data" / "README.md").is_file()


def test_archives_and_server_deployment_are_explicitly_isolated():
    assert (ROOT / "docs" / "archive" / "pre-v2").is_dir()
    assert (ROOT / "docs" / "archive" / "ai-discussions").is_dir()
    assert (ROOT / "legacy" / "prototypes" / "ux-preview").is_dir()
    assert (ROOT / "deploy" / "server" / "docker-compose.yml").is_file()


def test_analysis_adapters_depend_on_application_service_not_api_routes():
    coordinator = (
        ROOT / "backend" / "app" / "services" / "analysis_run_service.py"
    )
    assert coordinator.is_file()
    for relative_path in (
        "backend/app/api/v1/analysis_batches.py",
        "backend/app/api/v1/agent.py",
    ):
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "AnalysisRunCoordinator" in source
        assert "from backend.app.api.v1.workflows import" not in source
        assert "from backend.app.api.v1.barnes import" not in source


def test_r3_preprocessing_responsibilities_have_explicit_service_boundaries():
    services_root = ROOT / "backend" / "app" / "services"
    expected = {
        "raw_media_service.py": "class RawMediaService",
        "media_inspection_service.py": "class MediaInspectionService",
        "preprocess_planning_service.py": "class PreprocessPlanningService",
        "preprocess_execution_service.py": "class PreprocessExecutionService",
        "preprocess_catalog_service.py": "class PreprocessCatalogService",
        "acquisition_draft_service.py": "class AcquisitionDraftService",
        "assignment_service.py": "class AssignmentService",
    }
    for filename, declaration in expected.items():
        path = services_root / filename
        assert path.is_file(), f"missing R3 service: {filename}"
        source = path.read_text(encoding="utf-8")
        assert declaration in source
        assert "backend.app.api." not in source

    facade = services_root / "preprocessing_service.py"
    facade_source = facade.read_text(encoding="utf-8")
    assert "class PreprocessingServices" in facade_source
    assert len(facade_source.splitlines()) < 350


def test_preprocessing_adapters_orchestrate_r3_services_not_the_kernel():
    for relative_path in (
        "backend/app/api/v1/preprocessing.py",
        "backend/app/api/v1/agent.py",
    ):
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "PreprocessingServices" in source
        assert "preprocessing_kernel" not in source


def test_r32_services_own_implementations_without_kernel_delegation():
    services_root = ROOT / "backend" / "app" / "services"
    service_files = (
        "raw_media_service.py",
        "media_inspection_service.py",
        "preprocess_planning_service.py",
        "preprocess_execution_service.py",
        "preprocess_catalog_service.py",
        "acquisition_draft_service.py",
        "assignment_service.py",
    )
    for filename in service_files:
        source = (services_root / filename).read_text(encoding="utf-8")
        assert "preprocessing_kernel" not in source
        assert "self._kernel" not in source
        assert "*args, **kwargs" not in source
        assert "backend.app.api." not in source


def test_r33_removes_preprocessing_kernel_and_legacy_facade():
    services_root = ROOT / "backend" / "app" / "services"
    assert not (services_root / "preprocessing_kernel.py").exists()
    facade_source = (
        services_root / "preprocessing_service.py"
    ).read_text(encoding="utf-8")
    assert "class PreprocessingServices" in facade_source
    assert "class PreprocessingService:" not in facade_source
    assert "preprocessing_kernel" not in facade_source
