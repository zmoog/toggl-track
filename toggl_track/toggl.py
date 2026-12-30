import os
import urllib
from datetime import datetime
from typing import Optional, Iterator, List, TypeVar

import requests
from pydantic import BaseModel, TypeAdapter, ValidationError


class TimeEntry(BaseModel):
    """TimeEntry model."""
    id: int
    workspace_id: int
    user_id: int
    project_id: int
    task_id: Optional[int] = None
    billable: bool
    at: datetime
    description: str
    start: datetime
    stop: Optional[datetime] = None
    duration: int
    tags: Optional[List[str]] = None

    @property
    def initiative(self) -> str:
        """Returns the initiative part of the description."""
        return self.description.split(":")[0]


class Project(BaseModel):
    """A Toggl project and the workspace it belongs to."""
    id: int
    workspace_id: int
    name: str
    active: bool


class ProjectsError(Exception):
    """The projects request failed or returned an invalid response."""


class MissingAPITokenError(Exception):
    """Raised when the TOGGL_API_TOKEN environment variable is not set."""
    pass


Client = TypeVar("Client", bound="_TogglClient")


class _TogglClient:
    """Shared authentication for Toggl Track API clients."""

    def __init__(self, api_token: str) -> None:
        self.api_token = api_token

    @classmethod
    def from_environment(cls: type[Client]) -> Client:
        """Creates a client from the `TOGGL_API_TOKEN` environment variable."""
        token = os.environ.get("TOGGL_API_TOKEN")
        if not token:
            raise MissingAPITokenError(
                "TOGGL_API_TOKEN environment variable is not set."
            )
        return cls(api_token=token)


class Projects(_TogglClient):
    """Projects API client."""

    def list(self, workspace_id: Optional[int] = None) -> List[Project]:
        """Return the current user's projects, optionally limited to one workspace.

        https://engineering.toggl.com/docs/track/api/me/#get-projects
        """
        try:
            response = requests.get(
                "https://api.track.toggl.com/api/v9/me/projects",
                auth=(self.api_token, "api_token"),
                timeout=15,
            )
        except requests.RequestException as exc:
            raise ProjectsError("Could not reach Toggl Track to list projects.") from exc

        if response.status_code != 200:
            raise ProjectsError(f"Could not list projects (HTTP {response.status_code}).")

        try:
            projects = TypeAdapter(List[Project]).validate_json(response.text)
        except ValidationError as exc:
            raise ProjectsError("Invalid projects response from Toggl Track.") from exc

        if workspace_id is not None:
            return [project for project in projects if project.workspace_id == workspace_id]
        return projects


class TimeEntries(_TogglClient):
    """TimeEntries API client."""

    def list(self, start_date: datetime, end_date: datetime, description: str = None, project_ids: List[int] = []) -> Iterator[TimeEntry]:
        """Fetches the time entries between `start_date` and `end_date` dates.
        
        Time Entries API v9
        https://developers.track.toggl.com/docs/api/time_entries
        """
        params = dict(
            start_date=start_date.isoformat() + "Z",
            end_date=end_date.isoformat() + "Z",
        )

        url = (
            "https://api.track.toggl.com/api/v9/me/time_entries?"
            + urllib.parse.urlencode(params)
        )

        resp = requests.get(url, auth=(self.api_token, "api_token"))
        if resp.status_code != 200:
            raise Exception(resp.text)

        # it looks like the API doesn't support filtering, so I suppose
        # we have to do it ourselves
        try:
            entries = TypeAdapter(List[TimeEntry]).validate_json(resp.text)
        except (ValidationError, ValueError) as e:
            raise JSONParsingError(f"Failed to parse time entries JSON: {e}")

        if description:
            entries = filter(lambda entry: description in entry.initiative, entries)

        if project_ids:
            entries = filter(lambda entry: entry.project_id in project_ids, entries)
        
        return entries
