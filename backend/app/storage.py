"""Owner-isolated private local storage adapter (swappable for S3/MinIO later)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from app.config import get_settings
from app.security import sanitize_filename, sha256_bytes


class StorageError(RuntimeError):
    pass


class PrivateStorage:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or get_settings().storage_local_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_owner(self, owner_id: str) -> str:
        safe = "".join(ch for ch in owner_id if ch.isalnum() or ch in "-_")
        if not safe:
            raise StorageError("Invalid owner ID.")
        return safe

    def _safe_resolve(self, file_key: str) -> Path:
        if not file_key or ".." in Path(file_key).parts or file_key.startswith(("/", "\\")):
            raise StorageError("Invalid storage key.")
        candidate = (self.root / file_key).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise StorageError("Path escapes private storage root.")
        return candidate

    def put_document(self, owner_id: str, original_filename: str, content: bytes) -> tuple[str, str]:
        owner = self._safe_owner(owner_id)
        safe_name = sanitize_filename(original_filename)
        checksum = sha256_bytes(content)
        file_key = f"owners/{owner}/docs/{uuid4().hex}_{safe_name}"
        target = self._safe_resolve(file_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return file_key, checksum

    def read_bytes(self, file_key: str, *, expected_owner_id: str) -> bytes:
        owner = self._safe_owner(expected_owner_id)
        if not file_key.startswith(f"owners/{owner}/"):
            raise StorageError("Cross-owner storage access denied.")
        path = self._safe_resolve(file_key)
        if not path.is_file():
            raise FileNotFoundError(f"Stored file not found: {file_key}")
        return path.read_bytes()

    def delete(self, file_key: str, *, expected_owner_id: str) -> bool:
        owner = self._safe_owner(expected_owner_id)
        if not file_key.startswith(f"owners/{owner}/"):
            raise StorageError("Cross-owner storage delete denied.")
        path = self._safe_resolve(file_key)
        if path.is_file():
            path.unlink()
            return True
        return False

    def put_report(self, owner_id: str, document_id: str, audit_id: str, pdf_bytes: bytes) -> str:
        owner = self._safe_owner(owner_id)
        safe_doc = self._safe_owner(document_id)
        safe_audit = self._safe_owner(audit_id)
        file_key = f"owners/{owner}/reports/{safe_doc}/audit_{safe_audit}.pdf"
        target = self._safe_resolve(file_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(pdf_bytes)
        return file_key

    def delete_document_reports(self, owner_id: str, document_id: str) -> int:
        owner = self._safe_owner(owner_id)
        safe_doc = self._safe_owner(document_id)
        report_dir = self._safe_resolve(f"owners/{owner}/reports/{safe_doc}")
        if not report_dir.is_dir():
            return 0
        removed = 0
        for p in list(report_dir.glob("*.pdf")):
            if p.is_file():
                p.unlink()
                removed += 1
        try:
            report_dir.rmdir()
        except OSError:
            pass
        return removed
