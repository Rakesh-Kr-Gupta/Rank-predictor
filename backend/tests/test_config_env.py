"""Settings must accept the values exactly as written in .env.example."""
from app.core.config import Settings


def test_cors_origins_comma_separated(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, http://localhost:4173")
    assert Settings().cors_origins == ["http://localhost:5173", "http://localhost:4173"]


def test_cors_origins_json_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example", "https://b.example"]')
    assert Settings().cors_origins == ["https://a.example", "https://b.example"]


def test_env_example_loads(tmp_path, monkeypatch):
    import pathlib
    example = pathlib.Path(__file__).resolve().parents[2] / ".env.example"
    for name in ("CORS_ORIGINS", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=str(example))
    assert "http://localhost:5173" in s.cors_origins


def test_env_example_has_no_inline_comments():
    """Docker's env_file keeps "# ..." after an empty value as the value itself, so comments go on their own line."""
    import pathlib
    import re
    example = pathlib.Path(__file__).resolve().parents[2] / ".env.example"
    bad = [ln for ln in example.read_text().splitlines() if re.match(r"^[A-Z_][A-Z0-9_]*=.*\s#", ln)]
    assert bad == []
