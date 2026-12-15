import json
from typing import Any, Dict, List, Optional, Sequence, Set

import httpx
from loguru import logger

from src.db.repository import (
    JobRepository,
    _turkish_case_variants,
    _turkish_lower,
    parse_alternate_urls,
)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EXPO_BATCH_SIZE = 100


def _parse_eligible_departments(raw: Any) -> List[str]:
    """eligible_departments alanını (liste, JSON dizi veya virgüllü metin) liste olarak çözer."""
    if not raw:
        return []
    if isinstance(raw, (list, tuple, set)):
        return [str(item).strip() for item in raw if str(item).strip()]
    text = str(raw).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except (json.JSONDecodeError, TypeError):
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def _extract_job_platforms(job: Any) -> Set[str]:
    """İlanın birincil platformunu ve alternate_urls içindeki alternatif platformları döndürür."""
    platforms: Set[str] = set()
    primary = (getattr(job, "source_platform", None) or "").strip()
    if primary:
        platforms.add(_turkish_lower(primary))

    for alt in parse_alternate_urls(getattr(job, "alternate_urls", None)):
        plat = (alt.get("platform") or "").strip()
        if plat:
            platforms.add(_turkish_lower(plat))

    alt_sources = getattr(job, "alternate_sources", None)
    if isinstance(alt_sources, (list, tuple)):
        for entry in alt_sources:
            plat = (
                entry.get("platform")
                if isinstance(entry, dict)
                else getattr(entry, "platform", None)
            )
            if plat and str(plat).strip():
                platforms.add(_turkish_lower(str(plat).strip()))

    return platforms


def matches_subscription(job: Any, sub: Any) -> bool:
    """
    Bir ilanın verilen push aboneliğindeki tüm filtre kurallarıyla eşleşip
    eşleşmediğini repository.py ile birebir uyumlu Türkçe kurallarla kontrol eder.
    """
    if not getattr(job, "is_active", True):
        return False

    sub_dept = (getattr(sub, "department", None) or "").strip()
    if sub_dept:
        dept_lower = _turkish_lower(sub_dept)
        primary_cat = (getattr(job, "department_category", None) or "").strip()
        eligible = _parse_eligible_departments(getattr(job, "eligible_departments", None))
        dept_matched = _turkish_lower(primary_cat) == dept_lower or any(
            _turkish_lower(item) == dept_lower for item in eligible
        )
        if not dept_matched:
            return False

    sub_city = (getattr(sub, "city", None) or "").strip()
    if sub_city:
        loc_str = (getattr(job, "location", None) or "").strip()
        all_loc_raw = getattr(job, "all_locations", None)
        if isinstance(all_loc_raw, (list, tuple, set)):
            all_loc_str = ", ".join(str(x).strip() for x in all_loc_raw if str(x).strip())
        else:
            all_loc_str = str(all_loc_raw or "").strip()

        padded_all_loc = f", {all_loc_str}, "
        padded_loc = f", {loc_str}, "
        city_matched = False
        for variant in _turkish_case_variants(sub_city):
            if (
                f", {variant}, " in padded_all_loc
                or f", {variant}, " in padded_loc
                or f", {variant} (+" in padded_loc
                or f", {variant} " in padded_loc
            ):
                city_matched = True
                break

        if not city_matched and getattr(sub, "include_nationwide", True):
            city_matched = _turkish_lower(loc_str) == "tüm türkiye"

        if not city_matched:
            return False

    sub_work_model = (getattr(sub, "work_model", None) or "").strip()
    if sub_work_model:
        job_wm = getattr(job, "work_model", None) or ""
        if _turkish_lower(sub_work_model) not in _turkish_lower(job_wm):
            return False

    sub_job_type = (getattr(sub, "job_type", None) or "").strip()
    if sub_job_type:
        job_jt = getattr(job, "job_type", None) or ""
        if _turkish_lower(sub_job_type) not in _turkish_lower(job_jt):
            return False

    sub_platform = (getattr(sub, "platform", None) or "").strip()
    if sub_platform:
        if _turkish_lower(sub_platform) not in _extract_job_platforms(job):
            return False

    return True


def build_push_messages(
    new_jobs: Sequence[Any],
    subscriptions: Sequence[Any],
) -> List[Dict[str, Any]]:
    """
    Etkin abonelikler için yeni eşleşen ilanları gruplayarak Expo Push
    bildirim yükleri (payload) üretir.
    """
    messages: List[Dict[str, Any]] = []
    if not new_jobs or not subscriptions:
        return messages

    for sub in subscriptions:
        if not getattr(sub, "enabled", True):
            continue
        token = (getattr(sub, "expo_push_token", None) or "").strip()
        if not token:
            continue

        matches = [job for job in new_jobs if matches_subscription(job, sub)]
        if not matches:
            continue

        first = matches[0]
        if len(matches) == 1:
            title = f"Yeni Staj İlanı · {first.company_name}"
            body = f"{first.title} ({getattr(first, 'location', None) or 'Türkiye'})"
        else:
            title = f"{len(matches)} Yeni Uygun İlan"
            body = f"{first.company_name} — {first.title} ve {len(matches) - 1} ilan daha"

        messages.append(
            {
                "to": token,
                "title": title,
                "body": body,
                "sound": "default",
                "data": {
                    "jobId": getattr(first, "id", None),
                    "count": len(matches),
                },
            }
        )

    return messages


def send_expo_push_notifications(
    messages: Sequence[Dict[str, Any]],
    client: Optional[httpx.Client] = None,
) -> int:
    """
    Hazırlanmış Expo Push mesajlarını en fazla 100'lük paketler halinde gönderir.
    Ağ veya HTTP hatalarında exception fırlatmaz, uyarı loglar ve gönderilen/denenen sayıyı döner.
    """
    if not messages:
        return 0

    msg_list = list(messages)
    total_sent = 0
    owns_client = client is None
    active_client = client or httpx.Client(timeout=10.0)

    try:
        for idx in range(0, len(msg_list), EXPO_BATCH_SIZE):
            batch = msg_list[idx : idx + EXPO_BATCH_SIZE]
            try:
                resp = active_client.post(
                    EXPO_PUSH_URL,
                    json=batch,
                    headers={
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                )
                if resp.status_code >= 400:
                    logger.warning(
                        f"[Push] Expo Push HTTP {resp.status_code} yanıtı: {resp.text[:300]}"
                    )
                    continue

                try:
                    payload = resp.json()
                    tickets = payload.get("data") if isinstance(payload, dict) else None
                    if isinstance(tickets, list):
                        for ticket in tickets:
                            if isinstance(ticket, dict) and ticket.get("status") == "error":
                                logger.warning(
                                    f"[Push] Expo bildirim bileti hatası: {ticket.get('message')} ({ticket.get('details')})"
                                )
                except Exception:
                    pass

                total_sent += len(batch)
            except Exception as exc:
                logger.warning(f"[Push] Expo Push gönderim hatası: {exc}")
    finally:
        if owns_client:
            active_client.close()

    return total_sent


def notify_subscribers_for_new_jobs(
    repo: JobRepository,
    new_jobs: Sequence[Any],
    client: Optional[httpx.Client] = None,
) -> int:
    """
    Yeni eklenen ilanlar için veritabanındaki etkin abonelikleri okuyup
    eşleşen bildirimleri Expo Push servisine iletir.
    """
    if not new_jobs:
        return 0

    subscriptions = repo.list_active_push_subscriptions()
    if not subscriptions:
        return 0

    messages = build_push_messages(new_jobs, subscriptions)
    if not messages:
        return 0

    return send_expo_push_notifications(messages, client=client)
