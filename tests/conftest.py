import pytest

from citewise.config import parse_project


@pytest.fixture
def project_data():
    return {
        "name": "Test",
        "brand": {"name": "Acme Labs", "aliases": ["Acme"], "domains": ["acmelabs.com"]},
        "competitors": [{"name": "Globex", "domains": ["globex.io"]}, {"name": "Initech", "domains": ["initech.co.uk"]}],
        "prompts": [{"text": "best analytics tools?", "topic": "category"}, "acme vs globex"],
        "engines": [{"name": "m1", "provider": "mock"}, {"name": "m2", "provider": "mock"}],
        "settings": {"samples": 2, "database": ":memory:"},
    }


@pytest.fixture
def project(project_data):
    return parse_project(project_data)
