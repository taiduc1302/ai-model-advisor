import pytest


@pytest.fixture(autouse=True)
def advisor_home(tmp_path_factory, monkeypatch):
    """No test reads or writes the outcomes of the person who runs the tests."""
    home = tmp_path_factory.mktemp("advisor-home")
    monkeypatch.setenv("AI_MODEL_ADVISOR_HOME", str(home))
    return home
