"""طبقة العزل الافتراضي (Sandbox) وحماية SSRF وخزنة حقن الأسرار عند التنفيذ فقط."""

import asyncio
import ipaddress
import re
import socket
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_data, encrypt_data
from app.db.models import EncryptedSecret

# نطاقات الشبكة الداخلية وبيانات السحابة المحجوبة افتراضياً ضد هجمات SSRF
_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
    "0.0.0.0",
    "::1",
}


def _is_ip_internal(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_outbound_url(
    url: str,
    allowlist: list[str] | None = None,
    allow_local_llm: bool = False,
) -> tuple[bool, str]:
    """التحقق الصارم من أمان الرابط الصادر ضد SSRF عبر حل DNS وفحص كافة عناوين IP الناتجة."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "صيغة الرابط غير صالحة"

    if parsed.scheme not in ("http", "https"):
        return False, f"البروتوكول '{parsed.scheme}' غير مسموح (يُسمح فقط بـ http/https)"

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        return False, "الرابط يفتقد اسم النطاق"

    # حجب عنوان metadata السحابي دائماً حتى لو سمحنا بـ local LLM
    if hostname in ("169.254.169.254", "metadata.google.internal", "metadata"):
        return False, "محجوب أمنياً: عنوان بيانات سحابية داخلية"

    # حجب الصيغ الرقمية المموّهة (مثل 2130706433 أو 0x7f000001)
    if hostname.isdigit() or hostname.startswith("0x"):
        try:
            num_ip = ipaddress.ip_address(int(hostname, 0))
            if _is_ip_internal(num_ip) and not allow_local_llm:
                return False, f"محجوب أمنياً: عنوان IP رقمي داخلي ({hostname})"
        except ValueError:
            return False, f"محجوب أمنياً: اسم نطاق رقمي غير صالح ({hostname})"

    is_internal = (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    )
    if not is_internal:
        try:
            ip = ipaddress.ip_address(hostname)
            if _is_ip_internal(ip):
                is_internal = True
        except ValueError:
            # حل DNS وفحص جميع عناوين IP التي يرجعها النطاق (يمنع nip.io / DNS rebinding للداخل)
            try:
                infos = socket.getaddrinfo(hostname, None)
                for info in infos:
                    sock_ip = ipaddress.ip_address(info[4][0])
                    if _is_ip_internal(sock_ip):
                        is_internal = True
                        break
            except OSError:
                pass

    if is_internal and not allow_local_llm:
        return False, f"محجوب أمنياً: لا يُسمح بالوصول للشبكة الداخلية ({hostname})"

    if allowlist:
        allowed_lower = [d.strip().lower().rstrip(".") for d in allowlist if d.strip()]
        if not any(hostname == d or hostname.endswith(f".{d}") for d in allowed_lower):
            return False, f"النطاق '{hostname}' غير مدرج في قائمة المواقع المسموحة"

    return True, "ok"


async def validate_outbound_url_async(
    url: str,
    allowlist: list[str] | None = None,
    allow_local_llm: bool = False,
) -> tuple[bool, str]:
    """نسخة غير متزامنة من فحص SSRF تستخدم حل DNS غير الحاجز داخل حلقة asyncio."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "صيغة الرابط غير صالحة"

    if parsed.scheme not in ("http", "https"):
        return False, f"البروتوكول '{parsed.scheme}' غير مسموح (يُسمح فقط بـ http/https)"

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        return False, "الرابط يفتقد اسم النطاق"

    if hostname in ("169.254.169.254", "metadata.google.internal", "metadata"):
        return False, "محجوب أمنياً: عنوان بيانات سحابية داخلية"

    if hostname.isdigit() or hostname.startswith("0x"):
        try:
            num_ip = ipaddress.ip_address(int(hostname, 0))
            if _is_ip_internal(num_ip) and not allow_local_llm:
                return False, f"محجوب أمنياً: عنوان IP رقمي داخلي ({hostname})"
        except ValueError:
            return False, f"محجوب أمنياً: اسم نطاق رقمي غير صالح ({hostname})"

    is_internal = (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    )
    if not is_internal:
        try:
            ip = ipaddress.ip_address(hostname)
            if _is_ip_internal(ip):
                is_internal = True
        except ValueError:
            try:
                loop = asyncio.get_running_loop()
                infos = await loop.getaddrinfo(hostname, None)
                for info in infos:
                    sock_ip = ipaddress.ip_address(info[4][0])
                    if _is_ip_internal(sock_ip):
                        is_internal = True
                        break
            except OSError:
                pass

    if is_internal and not allow_local_llm:
        return False, f"محجوب أمنياً: لا يُسمح بالوصول للشبكة الداخلية ({hostname})"

    if allowlist:
        allowed_lower = [d.strip().lower().rstrip(".") for d in allowlist if d.strip()]
        if not any(hostname == d or hostname.endswith(f".{d}") for d in allowed_lower):
            return False, f"النطاق '{hostname}' غير مدرج في قائمة المواقع المسموحة"

    return True, "ok"


def validate_sandbox_path(target_path: str | Path, sandbox_root: Path) -> Path:
    """التأكد من بقاء المسار داخل مجلد الـ Sandbox ومنع اختراق ../."""
    root_resolved = sandbox_root.resolve()
    root_resolved.mkdir(parents=True, exist_ok=True)
    candidate = (root_resolved / target_path).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as e:
        raise PermissionError(f"SandboxViolation: path escapes sandbox root ({target_path})") from e
    return candidate


def strip_secrets_from_text(text: str, secret_values: list[str]) -> str:
    """ضمان عدم تسرب أي قيمة سرية محفوظة إلى سياق النموذج أو المخرجات."""
    masked = text
    for val in secret_values:
        if val and len(val) >= 6:
            masked = masked.replace(val, "[REDACTED_SECRET]")
    return masked


class SecretVault:
    """خزنة الأسرار المشفرة (AES-256-GCM): تُحقن في طبقة التنفيذ فقط ولا تُعاد للنموذج."""

    @staticmethod
    async def set_secret(
        session: AsyncSession,
        name: str,
        plaintext_value: str,
        scope: str = "executor",
    ) -> None:
        if not re.match(r"^[A-Za-z0-9_.-]{2,64}$", name):
            raise ValueError("اسم السر يجب أن يحتوي على أحرف وأرقام و _ . - فقط")
        enc = encrypt_data(plaintext_value)
        now_iso = datetime.now(UTC).isoformat()
        res = await session.execute(select(EncryptedSecret).where(EncryptedSecret.name == name))
        row = res.scalar_one_or_none()
        if row:
            row.value_enc = enc
            row.scope = scope
            row.updated_at = now_iso
        else:
            session.add(
                EncryptedSecret(
                    name=name,
                    value_enc=enc,
                    scope=scope,
                    updated_at=now_iso,
                )
            )
        await session.flush()

    @staticmethod
    async def resolve_for_executor(session: AsyncSession, name: str) -> str | None:
        """فك تشفير السر داخل طبقة التنفيذ الموثوقة فقط (لا يُستخدم في سياق LLM)."""
        res = await session.execute(select(EncryptedSecret).where(EncryptedSecret.name == name))
        row = res.scalar_one_or_none()
        if not row:
            return None
        return decrypt_data(row.value_enc)

    @staticmethod
    async def get_secret(session: AsyncSession, name: str) -> str | None:
        """اسم مختصر مرادف لـ resolve_for_executor لاستخدامه داخل طبقة التنفيذ الموثوقة فقط."""
        return await SecretVault.resolve_for_executor(session, name)

    @staticmethod
    async def list_secret_names(session: AsyncSession) -> list[dict[str, str]]:
        """عرض أسماء الأسرار فقط دون كشف قيمها أبداً."""
        res = await session.execute(select(EncryptedSecret).order_by(EncryptedSecret.name.asc()))
        rows = res.scalars().all()
        return [{"name": r.name, "scope": r.scope, "updated_at": r.updated_at} for r in rows]
