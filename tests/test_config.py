import pytest

from citewise.config import ConfigError, load_project, normalize_domain, parse_project


def test_parse_defaults(project):
    assert project.brand.terms == ["Acme Labs", "Acme"]
    assert project.prompts[1].text == "acme vs globex"
    assert project.engines[0].model == "mock-1"
    assert project.settings.samples == 2


def test_normalize_domain():
    assert normalize_domain("https://www.Example.com/path?q=1") == "example.com"
    assert normalize_domain("sub.example.com:8080") == "sub.example.com"


@pytest.mark.parametrize("patch,msg", [
    ({"brand": None}, "brand"),
    ({"prompts": []}, "prompt"),
    ({"engines": []}, "engines"),
    ({"engines": [{"provider": "nope"}]}, "unknown provider"),
    ({"engines": [{"name": "a", "provider": "mock"}, {"name": "a", "provider": "mock"}]}, "unique"),
])
def test_config_errors(project_data, patch, msg):
    data = {**project_data, **patch}
    if patch.get("brand", 1) is None:
        del data["brand"]
    with pytest.raises(ConfigError, match=msg):
        parse_project(data)


def test_example_file_parses(tmp_path):
    from citewise.cli import EXAMPLE

    p = tmp_path / "c.toml"
    p.write_text(EXAMPLE)
    proj = load_project(p)
    assert len(proj.engines) == 4
    assert {e.provider for e in proj.engines} == {"openai", "perplexity", "gemini", "anthropic"}


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="does not exist"):
        load_project(tmp_path / "nope.toml")


def test_ollama_example_file_parses():
    from pathlib import Path

    proj = load_project(Path(__file__).parent.parent / "examples" / "ollama.toml")
    assert len(proj.engines) == 1
    engine = proj.engines[0]
    assert engine.provider == "ollama"
    assert engine.model == "llama3.2:3b"
    assert engine.base_url == "http://localhost:11434"
