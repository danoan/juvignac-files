import logging
import os
from typing import Optional
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io

from backend.config import settings

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
TOKEN_PATH = "token.json"
logger = logging.getLogger(__name__)

_pending_flow: Optional[Flow] = None


def _client_config() -> dict:
    return {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }


def get_credentials() -> Optional[Credentials]:
    if not os.path.exists(TOKEN_PATH):
        return None
    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        if not creds.valid:
            if not creds.refresh_token:
                raise RefreshError("token expired and has no refresh token")
            creds.refresh(Request())
            with open(TOKEN_PATH, "w") as f:
                f.write(creds.to_json())
    except (RefreshError, ValueError) as e:
        logger.warning("Google token unusable, discarding token.json: %s", e)
        os.remove(TOKEN_PATH)
        return None
    return creds


def is_authenticated() -> bool:
    return get_credentials() is not None


def build_auth_url() -> tuple[str, str]:
    global _pending_flow
    _pending_flow = Flow.from_client_config(_client_config(), scopes=SCOPES)
    _pending_flow.redirect_uri = settings.google_redirect_uri
    auth_url, state = _pending_flow.authorization_url(access_type="offline", prompt="consent")
    return auth_url, state


def exchange_code(code: str, state: str) -> None:
    global _pending_flow
    if _pending_flow is None:
        raise RuntimeError("No pending OAuth flow — visit /api/auth/login first")
    _pending_flow.fetch_token(code=code)
    creds = _pending_flow.credentials
    with open(TOKEN_PATH, "w") as f:
        f.write(creds.to_json())
    _pending_flow = None


def _service():
    creds = get_credentials()
    if not creds:
        raise RuntimeError("Not authenticated with Google Drive")
    return build("drive", "v3", credentials=creds)


def find_root_folder() -> Optional[dict]:
    svc = _service()
    results = svc.files().list(
        q=(
            f"name='{settings.drive_root_folder_name}' "
            "and mimeType='application/vnd.google-apps.folder' "
            "and trashed=false"
        ),
        fields="files(id, name)",
        pageSize=1,
    ).execute()
    files = results.get("files", [])
    return files[0] if files else None


def list_folder_contents(folder_id: str) -> tuple[list[dict], list[dict]]:
    """Return (subfolders, files) directly inside folder_id."""
    svc = _service()
    subfolders, files = [], []
    page_token = None
    while True:
        kwargs = dict(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="nextPageToken, files(id, name, mimeType, webViewLink)",
            pageSize=200,
        )
        if page_token:
            kwargs["pageToken"] = page_token
        result = svc.files().list(**kwargs).execute()
        for item in result.get("files", []):
            if item["mimeType"] == "application/vnd.google-apps.folder":
                subfolders.append(item)
            else:
                files.append(item)
        page_token = result.get("nextPageToken")
        if not page_token:
            break
    return subfolders, files


def download_file(drive_file_id: str) -> bytes:
    svc = _service()
    request = svc.files().get_media(fileId=drive_file_id)
    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buffer.getvalue()
