from datetime import datetime, timezone
import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, Optional, Tuple

PASSWORD_HASH_SCHEME = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS = 310_000
PASSWORD_SALT_BYTES = 16
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 128

GRADE_LEVEL_OPTIONS: Tuple[str, ...] = (
    "Hazırlık",
    "1. Sınıf",
    "2. Sınıf",
    "3. Sınıf",
    "4. Sınıf",
    "Yüksek Lisans / Doktora",
    "Yeni Mezun",
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_SEPARATOR_RE = re.compile(r"[\s\-().+]+")
_INVALID_PHONE_MESSAGE = "Geçerli bir cep telefonu numarası girin (ör. 05XX XXX XX XX)."


def hash_password(password: str) -> str:
    """
    Şifreyi PBKDF2-HMAC-SHA256 (310.000 iterasyon, rastgele 16 bayt salt) ile
    güvenli biçimde özetler.
    """
    salt = secrets.token_bytes(PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
    )
    return f"{PASSWORD_HASH_SCHEME}${PASSWORD_HASH_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """
    Verilen düz metin şifreyi kayıtlı PBKDF2 özetiyle sabit zamanlı olarak doğrular.
    Bozuk veya beklenmeyen formatlı özetlerde güvenle False döndürür.
    """
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False
    scheme, iterations_raw, salt_hex, expected_hex = parts
    if scheme != PASSWORD_HASH_SCHEME:
        return False
    try:
        iterations = int(iterations_raw)
        if iterations <= 0:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    if not salt or not expected:
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


def normalize_email(raw: str) -> str:
    """E-posta adresini baş/son boşlukları temizleyip küçük harfe çevirir."""
    return (raw or "").strip().lower()


def is_valid_email(email: str) -> bool:
    """Normalize edilmiş e-posta adresinin temel biçimini ve uzunluğunu doğrular."""
    if not isinstance(email, str):
        return False
    if not email or len(email) > 255:
        return False
    return bool(_EMAIL_RE.match(email))


def validate_password(password: str) -> Optional[str]:
    """Şifre uzunluğunu denetler; geçersizse Türkçe hata mesajı, geçerliyse None döner."""
    if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
        return f"Şifre en az {PASSWORD_MIN_LENGTH} karakter olmalıdır."
    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Şifre en fazla {PASSWORD_MAX_LENGTH} karakter olabilir."
    return None


def normalize_and_validate_phone(raw: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Türkiye cep telefonu numarasını temizler ve E.164 (+905XXXXXXXXX) biçimine dönüştürür.
    Geçerliyse (normalize_numara, None), geçersizse (None, Türkçe hata mesajı) döndürür.
    """
    if not isinstance(raw, str):
        return None, _INVALID_PHONE_MESSAGE
    digits = _PHONE_SEPARATOR_RE.sub("", raw)
    if not digits or not digits.isascii() or not digits.isdigit():
        return None, _INVALID_PHONE_MESSAGE
    if len(digits) == 12 and digits.startswith("905"):
        return f"+90{digits[2:]}", None
    if len(digits) == 11 and digits.startswith("05"):
        return f"+90{digits[1:]}", None
    if len(digits) == 10 and digits.startswith("5"):
        return f"+90{digits}", None
    return None, _INVALID_PHONE_MESSAGE


def validate_required_text(
    value: str,
    label: str,
    min_len: int = 2,
    max_len: int = 150,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Zorunlu metin alanındaki fazla boşlukları sadeleştirip uzunluk sınırlarını doğrular.
    Geçerliyse (temiz_metin, None), geçersizse (None, Türkçe hata mesajı) döndürür.
    """
    if not isinstance(value, str):
        return None, f"{label} alanı zorunludur."
    cleaned = " ".join(value.split())
    if not cleaned:
        return None, f"{label} alanı zorunludur."
    if len(cleaned) < min_len:
        return None, f"{label} en az {min_len} karakter olmalıdır."
    if len(cleaned) > max_len:
        return None, f"{label} en fazla {max_len} karakter olabilir."
    return cleaned, None


def hash_session_token(raw_token: str) -> str:
    """Ham oturum token'ının SHA-256 hex özetini üretir."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> Tuple[str, str]:
    """Yeni bir oturum token'ı ve veritabanında saklanacak SHA-256 özetini üretir."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_session_token(raw_token)


def _parse_iso_datetime(value: Any) -> Optional[datetime]:
    """ISO8601 tarih/saat metnini karşılaştırılabilir UTC-aware datetime nesnesine çevirir."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _pick_newer_entry(cloud_entry: Any, incoming_entry: Any) -> Any:
    """İki kayıtlı ilan girdisinden savedAt zaman damgası daha yeni olanı seçer."""
    cloud_ts = _parse_iso_datetime(
        cloud_entry.get("savedAt") if isinstance(cloud_entry, dict) else None
    )
    incoming_ts = _parse_iso_datetime(
        incoming_entry.get("savedAt") if isinstance(incoming_entry, dict) else None
    )
    if cloud_ts is not None and incoming_ts is not None:
        return incoming_entry if incoming_ts > cloud_ts else cloud_entry
    if incoming_ts is not None and cloud_ts is None:
        return incoming_entry
    return cloud_entry


def _as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _is_meaningful_filter_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    return True


def merge_user_sync_state(cloud: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """
    Buluttaki kullanıcı durumu ile yeni gelen cihaz durumunu veri kaybı olmadan birleştirir.

    - saved / applied: jobId anahtarına göre birleşim; çakışmada daha yeni savedAt kazanır.
    - notes: boş olmayan metinler korunur; ikisi de doluysa deterministiklik için cloud tercih edilir.
    - hidden: doğruluk değeri True olan tüm anahtarların birleşimi.
    - filters: buluttaki dolu/açık değerler korunur, eksik olanlar incoming'den doldurulur.
    """
    cloud_saved = _as_dict(cloud.get("saved"))
    incoming_saved = _as_dict(incoming.get("saved"))
    merged_saved: Dict[str, Any] = dict(cloud_saved)
    for job_id, entry in incoming_saved.items():
        key = str(job_id)
        if key in merged_saved:
            merged_saved[key] = _pick_newer_entry(merged_saved[key], entry)
        else:
            merged_saved[key] = entry

    cloud_applied = _as_dict(cloud.get("applied"))
    incoming_applied = _as_dict(incoming.get("applied"))
    merged_applied: Dict[str, Any] = dict(cloud_applied)
    for job_id, entry in incoming_applied.items():
        key = str(job_id)
        if key in merged_applied:
            merged_applied[key] = _pick_newer_entry(merged_applied[key], entry)
        else:
            merged_applied[key] = entry

    cloud_notes = _as_dict(cloud.get("notes"))
    incoming_notes = _as_dict(incoming.get("notes"))
    merged_notes: Dict[str, str] = {}
    for job_id, note in cloud_notes.items():
        if isinstance(note, str) and note.strip() != "":
            merged_notes[str(job_id)] = note
    for job_id, note in incoming_notes.items():
        key = str(job_id)
        if key not in merged_notes and isinstance(note, str) and note.strip() != "":
            merged_notes[key] = note

    cloud_hidden = _as_dict(cloud.get("hidden"))
    incoming_hidden = _as_dict(incoming.get("hidden"))
    merged_hidden: Dict[str, bool] = {}
    for job_id, flag in cloud_hidden.items():
        if flag:
            merged_hidden[str(job_id)] = True
    for job_id, flag in incoming_hidden.items():
        if flag:
            merged_hidden[str(job_id)] = True

    cloud_filters = _as_dict(cloud.get("filters"))
    incoming_filters = _as_dict(incoming.get("filters"))
    merged_filters: Dict[str, Any] = {}
    for key in list(cloud_filters.keys()) + [
        k for k in incoming_filters.keys() if k not in cloud_filters
    ]:
        cloud_val = cloud_filters.get(key)
        incoming_val = incoming_filters.get(key)
        if _is_meaningful_filter_value(cloud_val):
            merged_filters[key] = cloud_val
        elif _is_meaningful_filter_value(incoming_val):
            merged_filters[key] = incoming_val

    return {
        "saved": merged_saved,
        "applied": merged_applied,
        "notes": merged_notes,
        "hidden": merged_hidden,
        "filters": merged_filters,
    }
