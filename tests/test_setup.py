"""Phase 0 setup verification tests."""

import importlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_project_structure():
    """Verify required directories and config files exist."""
    for folder in ("data", "docs", "src", "scripts", "tests"):
        assert (ROOT / folder).is_dir(), f"Missing directory: {folder}"

    for filename in (
        "requirements.txt",
        ".gitignore",
        ".env.example",
        "data/movie_buddy_starter_3000.xlsx",
    ):
        assert (ROOT / filename).is_file(), f"Missing file: {filename}"


def test_gitignore_hides_env():
    """Verify .gitignore excludes .env secrets."""
    gitignore_lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [line.strip() for line in gitignore_lines]


def test_required_packages_installed():
    """Verify core Phase 0 dependencies are importable."""
    required = [
        "openpyxl",
        "pandas",
        "dotenv",
        "fastembed",
        "chromadb",
        "groq",
        "fastapi",
        "uvicorn",
    ]
    for pkg in required:
        assert importlib.import_module(pkg) is not None


def test_heavy_ml_packages_excluded():
    """Ensure PyTorch and sentence-transformers are NOT installed (512 MB RAM limit)."""
    assert importlib.util.find_spec("torch") is None, "torch must not be installed"
    assert (
        importlib.util.find_spec("sentence_transformers") is None
    ), "sentence_transformers must not be installed"
