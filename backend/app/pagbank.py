"""Integração PagBank Order API para cobranças PIX."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

from .config import get_settings

settings = get_settings()


def _base_url() -> str:
    return (
        "https://sandbox.api.pagseguro.com"
        if settings.pagbank_environment.strip().lower() == "sandbox"
        else "https://api.pagseguro.com"
    )


def _phone_parts(phone: str) -> dict[str, str]:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if digits.startswith("55") and len(digits) >= 12:
        digits = digits[2:]
    if len(digits) not in (10, 11):
        raise HTTPException(400, "Informe um telefone com DDD válido para pagar com PIX.")
    return {
        "country": "55",
        "area": digits[:2],
        "number": digits[2:],
        "type": "MOBILE",
    }


def _qr_png_link(charge: dict[str, Any]) -> str | None:
    for link in (charge.get("links") or []):
        if link.get("rel") == "QRCODE.PNG":
            href = link.get("href")
            if not isinstance(href, str):
                return None
            parsed = urlparse(href)
            allowed = {"sandbox.api.pagseguro.com", "api.pagseguro.com"}
            if parsed.scheme == "https" and parsed.hostname in allowed:
                return href
    return None


async def create_pix_charge(*, order_id: int, customer: Any, lines: list, total_cents: int) -> dict:
    """Cria pedido PIX no PagBank e devolve os dados do QR Code."""
    token = settings.pagbank_token.strip()
    if not token:
        raise HTTPException(503, "Pagamento PIX ainda não está configurado no servidor.")

    email = (customer.email or "").strip()
    tax_id = "".join(ch for ch in (customer.tax_id or "") if ch.isdigit())
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise HTTPException(400, "Informe um e-mail válido para gerar o PIX.")
    if len(tax_id) != 11:
        raise HTTPException(400, "Informe um CPF válido com 11 números para gerar o PIX.")

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=max(5, min(settings.pagbank_pix_expiration_minutes, 1440)))
    items = []
    for index, (product, qty, addons, _note) in enumerate(lines, start=1):
        unit_amount = product.price_cents + sum(addon["price_cents"] for addon in addons)
        items.append({
            "reference_id": f"{order_id}-{index}",
            "name": product.name[:100],
            "quantity": qty,
            "unit_amount": unit_amount,
        })

    body: dict[str, Any] = {
        "reference_id": f"delicias-order-{order_id}",
        "customer": {
            "name": customer.name.strip()[:80],
            "email": email,
            "tax_id": tax_id,
            "phones": [_phone_parts(customer.phone)],
        },
        "items": items,
        "charges": [{
            "reference_id": f"delicias-charge-{order_id}",
            "description": f"Pedido Delícias Gourmet #{order_id}",
            "amount": {"value": total_cents, "currency": "BRL"},
            "payment_method": {
                "type": "PIX",
                "pix": {"expiration_date": expires_at.isoformat(timespec="seconds").replace("+00:00", "Z")},
            },
        }],
    }
    if settings.pagbank_notification_url.strip():
        body["notification_urls"] = [settings.pagbank_notification_url.strip()]

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-idempotency-key": f"delicias-order-{order_id}",
    }
    base = _base_url()
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            response = await client.post(f"{base}/orders", json=body, headers=headers)
            if response.is_error:
                print(
                    f"ERRO PAGBANK: HTTP {response.status_code} - "
                    f"{response.text[:2000]}"
                )
                raise HTTPException(
                    502,
                    "O PagBank não conseguiu gerar a cobrança PIX. Confira os logs do servidor."
                )
            data = response.json()
            charges = data.get("charges") or []
            if not charges:
                raise HTTPException(502, "O PagBank não retornou os dados da cobrança PIX.")
            charge = charges[0]
            qr = data.get("qr_code") or charge.get("qr_code") or {}
            if isinstance(qr, list):
                qr = qr[0] if qr else {}
            copy_paste = qr.get("text")
            if not copy_paste:
                raise HTTPException(502, "O PagBank não retornou o código PIX copia e cola.")

            png_url = _qr_png_link(charge)
            if not png_url:
                for qr_link in (qr.get("links") or []):
                    if qr_link.get("rel") == "QRCODE.PNG":
                        candidate = qr_link.get("href")
                        parsed = urlparse(candidate or "")
                        if parsed.scheme == "https" and parsed.hostname in {"sandbox.api.pagseguro.com", "api.pagseguro.com"}:
                            png_url = candidate
                            break
            qr_base64 = None
            if png_url:
                try:
                    png_response = await client.get(png_url, headers={"Authorization": f"Bearer {token}"})
                    if png_response.is_success and png_response.headers.get("content-type", "").startswith("image/png"):
                        qr_base64 = base64.b64encode(png_response.content).decode("ascii")
                except httpx.HTTPError:
                    # O código copia e cola continua disponível caso a imagem falhe.
                    qr_base64 = None

            if not data.get("id"):
                raise HTTPException(502, "O PagBank não retornou o identificador do pedido de pagamento.")
            return {
                "order_id": data.get("id"),
                "charge_id": charge.get("id"),
                "status": charge.get("status", "WAITING"),
                "copy_paste": copy_paste,
                "qr_png_url": png_url,
                "qr_png_base64": qr_base64,
                "expires_at": expires_at,
            }
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Não foi possível conectar ao PagBank. Tente novamente.") from exc
