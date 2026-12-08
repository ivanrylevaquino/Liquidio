import json
import os
import re
import threading
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict

import httpx
import jwt

from backend.app.core.config import settings


def _safe_folder_name(name: str | None) -> str:
    """Project codes become folder names; keep them filesystem- and Drive-safe."""
    if not name:
        return "unassigned"
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return cleaned or "unassigned"


class StorageError(Exception):
    """Raised when a storage backend cannot save or return a file."""


class StorageAdapter(ABC):
    """
    Abstract storage adapter interface.
    Allows zero-cost switching between local filesystem and Google Drive (REQ-206).
    """
    @abstractmethod
    def save_file(
        self,
        file_bytes: bytes,
        filename: str,
        folder: str | None = None,
        content_type: str | None = None,
    ) -> Dict[str, Any]:
        """Saves file and returns metadata (local_path or gdrive_file_id/gdrive_view_url)."""

    @abstractmethod
    def get_file(self, identifier: str) -> bytes:
        """Retrieves raw file bytes by path or cloud file ID."""


class LocalStorageAdapter(StorageAdapter):
    """
    Local filesystem storage adapter.
    Saves uploaded receipt files under <upload_dir>/<project folder>/<uuid>.<ext>.
    """
    def __init__(self, upload_dir: str | None = None):
        self.upload_dir = os.path.abspath(upload_dir or settings.LOCAL_STORAGE_DIR)
        os.makedirs(self.upload_dir, exist_ok=True)

    def save_file(
        self,
        file_bytes: bytes,
        filename: str,
        folder: str | None = None,
        content_type: str | None = None,
    ) -> Dict[str, Any]:
        ext = os.path.splitext(filename)[1].lower()[:10]
        target_dir = os.path.join(self.upload_dir, _safe_folder_name(folder)) if folder else self.upload_dir
        os.makedirs(target_dir, exist_ok=True)
        destination_path = os.path.join(target_dir, f"{uuid.uuid4().hex}{ext}")

        with open(destination_path, "wb") as f:
            f.write(file_bytes)

        return {
            "file_name": filename,
            "local_path": destination_path,
            "gdrive_file_id": None,
            "gdrive_view_url": None,
        }

    def get_file(self, identifier: str) -> bytes:
        path = os.path.abspath(identifier)
        if not path.startswith(self.upload_dir + os.sep):
            raise StorageError("Refusing to read a file outside the receipt storage folder.")
        if not os.path.exists(path):
            raise FileNotFoundError(f"File not found on local storage: {identifier}")
        with open(path, "rb") as f:
            return f.read()


class GoogleDriveStorageAdapter(StorageAdapter):
    """
    Google Drive storage adapter (REQ-204, SDD §2.5) using the Drive v3 REST API.

    Credentials, in order of preference:
      * OAuth refresh token for a regular Google account (free 15 GB): set
        GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET and GDRIVE_REFRESH_TOKEN
        (scripts/gdrive_authorize.py obtains the token).
      * Service account key file (GDRIVE_SERVICE_ACCOUNT_FILE) with GDRIVE_FOLDER_ID
        pointing to a folder in a Shared Drive the service account can write to.

    Files are placed in <root folder>/<project code>/. The root folder is
    GDRIVE_FOLDER_ID, or a folder named GDRIVE_ROOT_FOLDER_NAME created on first use.
    """
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    API = "https://www.googleapis.com/drive/v3"
    UPLOAD_API = "https://www.googleapis.com/upload/drive/v3"
    FOLDER_MIME = "application/vnd.google-apps.folder"
    SCOPE = "https://www.googleapis.com/auth/drive.file"

    # Shared across instances so each request does not fetch a new token
    _token_lock = threading.Lock()
    _token_cache: Dict[str, Any] = {"token": None, "expiry": 0.0}
    _folder_cache: Dict[str, str] = {}

    @classmethod
    def reset_cache(cls) -> None:
        cls._token_cache = {"token": None, "expiry": 0.0}
        cls._folder_cache = {}

    def __init__(self, client: httpx.Client | None = None):
        if not settings.drive_configured:
            raise StorageError(
                "Google Drive storage is selected but no credentials are configured "
                "(set GDRIVE_CLIENT_ID/GDRIVE_CLIENT_SECRET/GDRIVE_REFRESH_TOKEN or GDRIVE_SERVICE_ACCOUNT_FILE)."
            )
        self.client = client or httpx.Client(timeout=30.0)

    # ---------------------------------------------------------------- auth
    def _fetch_token(self) -> Dict[str, Any]:
        if settings.GDRIVE_CLIENT_ID and settings.GDRIVE_CLIENT_SECRET and settings.GDRIVE_REFRESH_TOKEN:
            data = {
                "client_id": settings.GDRIVE_CLIENT_ID,
                "client_secret": settings.GDRIVE_CLIENT_SECRET,
                "refresh_token": settings.GDRIVE_REFRESH_TOKEN,
                "grant_type": "refresh_token",
            }
            token_url = self.TOKEN_URL
        else:
            try:
                with open(settings.GDRIVE_SERVICE_ACCOUNT_FILE, "r", encoding="utf-8") as f:
                    key = json.load(f)
            except (OSError, ValueError) as exc:
                raise StorageError(f"Cannot read Google service account file: {exc}") from exc
            token_url = key.get("token_uri", self.TOKEN_URL)
            now = int(time.time())
            assertion = jwt.encode(
                {
                    "iss": key["client_email"],
                    "scope": "https://www.googleapis.com/auth/drive",
                    "aud": token_url,
                    "iat": now,
                    "exp": now + 3600,
                },
                key["private_key"],
                algorithm="RS256",
            )
            data = {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}

        resp = self.client.post(token_url, data=data)
        if resp.status_code != 200:
            raise StorageError(f"Google token request failed ({resp.status_code}): {resp.text[:200]}")
        return resp.json()

    def _token(self) -> str:
        cache = type(self)._token_cache
        with self._token_lock:
            if cache["token"] and time.time() < cache["expiry"] - 60:
                return cache["token"]
            payload = self._fetch_token()
            cache["token"] = payload["access_token"]
            cache["expiry"] = time.time() + int(payload.get("expires_in", 3600))
            return cache["token"]

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._token()}"}

    # ------------------------------------------------------------- folders
    @staticmethod
    def _q_escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace("'", "\\'")

    def _find_or_create_folder(self, name: str, parent_id: str) -> str:
        cache_key = f"{parent_id}/{name}"
        if cache_key in self._folder_cache:
            return self._folder_cache[cache_key]

        query = (
            f"name = '{self._q_escape(name)}' and mimeType = '{self.FOLDER_MIME}' "
            f"and '{self._q_escape(parent_id)}' in parents and trashed = false"
        )
        resp = self.client.get(
            f"{self.API}/files",
            headers=self._headers(),
            params={
                "q": query,
                "fields": "files(id,name)",
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            },
        )
        if resp.status_code != 200:
            raise StorageError(f"Drive folder lookup failed ({resp.status_code}): {resp.text[:200]}")
        files = resp.json().get("files", [])
        if files:
            folder_id = files[0]["id"]
        else:
            created = self.client.post(
                f"{self.API}/files",
                headers=self._headers(),
                params={"supportsAllDrives": "true", "fields": "id"},
                json={"name": name, "mimeType": self.FOLDER_MIME, "parents": [parent_id]},
            )
            if created.status_code not in (200, 201):
                raise StorageError(f"Drive folder creation failed ({created.status_code}): {created.text[:200]}")
            folder_id = created.json()["id"]
        self._folder_cache[cache_key] = folder_id
        return folder_id

    def _root_folder(self) -> str:
        if settings.GDRIVE_FOLDER_ID:
            return settings.GDRIVE_FOLDER_ID
        return self._find_or_create_folder(settings.GDRIVE_ROOT_FOLDER_NAME, "root")

    # --------------------------------------------------------------- files
    def save_file(
        self,
        file_bytes: bytes,
        filename: str,
        folder: str | None = None,
        content_type: str | None = None,
    ) -> Dict[str, Any]:
        parent = self._root_folder()
        if folder:
            parent = self._find_or_create_folder(_safe_folder_name(folder), parent)

        boundary = f"liquidio-{uuid.uuid4().hex}"
        metadata = json.dumps({"name": filename, "parents": [parent]})
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n"
            f"--{boundary}\r\nContent-Type: {content_type or 'application/octet-stream'}\r\n\r\n"
        ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        resp = self.client.post(
            f"{self.UPLOAD_API}/files",
            headers={**self._headers(), "Content-Type": f"multipart/related; boundary={boundary}"},
            params={"uploadType": "multipart", "supportsAllDrives": "true", "fields": "id,webViewLink"},
            content=body,
        )
        if resp.status_code not in (200, 201):
            raise StorageError(f"Drive upload failed ({resp.status_code}): {resp.text[:200]}")
        data = resp.json()
        return {
            "file_name": filename,
            "local_path": None,
            "gdrive_file_id": data["id"],
            "gdrive_view_url": data.get("webViewLink") or f"https://drive.google.com/file/d/{data['id']}/view",
        }

    def get_file(self, identifier: str) -> bytes:
        resp = self.client.get(
            f"{self.API}/files/{identifier}",
            headers=self._headers(),
            params={"alt": "media", "supportsAllDrives": "true"},
        )
        if resp.status_code != 200:
            raise StorageError(f"Drive download failed ({resp.status_code})")
        return resp.content


def get_storage_adapter() -> StorageAdapter:
    """
    Factory returning the adapter used for local staging of receipt images.
    Receipts are always written locally first; in Drive mode the archive step
    (get_archive_adapter) also uploads them to Google Drive.
    """
    return LocalStorageAdapter()


def get_archive_adapter() -> StorageAdapter | None:
    """Returns the Google Drive adapter when STORAGE_MODE=drive, else None."""
    if settings.STORAGE_MODE == "drive":
        return GoogleDriveStorageAdapter()
    return None
