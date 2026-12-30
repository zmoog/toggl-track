import json
from unittest.mock import patch

import pytest
import requests
from click.testing import CliRunner

from toggl_track.cli import cli


PROJECTS = [
    {"id": 42, "workspace_id": 10, "name": "Launch [red]v2[/red]", "active": True},
    {"id": 73, "workspace_id": 20, "name": "Café", "active": False},
]


@pytest.fixture
def get_projects():
    with patch("toggl_track.toggl.requests.get") as get:
        get.return_value.status_code = 200
        get.return_value.text = json.dumps(PROJECTS)
        yield get


def invoke(*options, token="test-token"):
    return CliRunner().invoke(cli, options, env={"TOGGL_API_TOKEN": token})


def test_projects_list(get_projects):
    result = invoke("projects", "list")
    assert result.exit_code == 0, result.output
    assert "Project ID" in result.output
    assert "Workspace ID" in result.output
    for project in PROJECTS:
        assert project["name"] in result.output
        assert str(project["id"]) in result.output

    assert get_projects.call_count == 1
    args, kwargs = get_projects.call_args
    assert args[0] == "https://api.track.toggl.com/api/v9/me/projects"
    assert kwargs["auth"] == ("test-token", "api_token")
    assert kwargs["timeout"] > 0


def test_workspace_json(get_projects):
    result = invoke(
        "--format", "json", "--json-root", "projects",
        "projects", "list", "--workspace-id", "20",
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {"projects": [PROJECTS[1]]}


def test_projects_ndjson(get_projects):
    result = invoke("--format", "ndjson", "projects", "list")
    assert result.exit_code == 0, result.output
    assert [json.loads(line) for line in result.output.splitlines()] == PROJECTS


@pytest.mark.parametrize("format, expected", [
    ("text", "No projects found."),
    ("json", "[]"),
    ("ndjson", ""),
])
def test_no_projects(get_projects, format, expected):
    get_projects.return_value.text = "[]"
    result = invoke("--format", format, "projects", "list")
    assert result.exit_code == 0, result.output
    assert result.output.strip() == expected
    if format == "ndjson":
        assert result.output == ""


@pytest.mark.parametrize("token", [None, ""])
def test_projects_without_token(get_projects, token):
    result = invoke("projects", "list", token=token)
    assert result.exit_code == 1
    assert "TOGGL_API_TOKEN" in result.output
    get_projects.assert_not_called()


@pytest.mark.parametrize("status, message", [(403, "403"), (200, "Invalid")])
def test_projects_response_error(get_projects, status, message):
    get_projects.return_value.status_code = status
    get_projects.return_value.text = "private response"
    result = invoke("projects", "list")
    assert result.exit_code == 1
    assert message in result.output
    assert "private response" not in result.output


def test_invalid_workspace(get_projects):
    result = invoke("projects", "list", "--workspace-id", "0")
    assert result.exit_code == 2
    assert "--workspace-id" in result.output
    get_projects.assert_not_called()


def test_projects_timeout(get_projects):
    get_projects.side_effect = requests.Timeout()
    result = invoke("projects", "list")
    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "test-token" not in result.output
