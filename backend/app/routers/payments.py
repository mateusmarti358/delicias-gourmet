
"""Webhooks públicos de provedores de pagamento."""

import base64
import hashlib
import hmac
import json
import logging
import re

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_der_public_key
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..database import get_session
from ..models import Order
from ..realtime import orders_ws

router = APIRouter(prefix="/api", tags=["payments"])
settings = get_settings()
log = logging.getLogger("delicias.payments")


def _pagbank_base_url() -> str:
    if settings.pagbank_environment.strip().lower() == "sandbox":
        return "https://sandbox.api.pagseguro.com"
    return "https://api.pagseguro.com"


async def _get_webhook_public_key():
    """Consulta a chave pública oficial do PagBank."""
    token = settings.pagbank_token.strip()
    if not token:
        raise HTTPException(503, "Token PagBank não configurado.")

    url = f"{_pagbank_base_url()}/public-keys/webhook"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                },
            )
            response.raise_for_status()
            data = response.json()
            public_key_b64 = data.get("public_key")

            if not isinstance(public_key_b64, str) or not public_key_b64:
                raise ValueError("Chave pública ausente.")

            public_key_der = base64.b64decode(
                public_key_b64, validate=True
            )
            public_key = load_der_public_key(public_key_der)

            if not isinstance(public_key, ec.EllipticCurvePublicKey):
                raise ValueError("Tipo de chave pública inesperado.")

            return public_key

    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.error("Não foi possível obter a chave pública do webhook PagBank.")
        raise HTTPException(
            503,
            "Não foi possível validar a notificação do PagBank.",
        ) from exc


def _validate_signature(raw_body: bytes, signatures: list[str], public_key) -> bool:
    """Aceita a notificação se pelo menos uma assinatura for válida."""
    for signature in signatures:
        try:
            signature_bytes = base64.b64decode(
                signature.strip(), validate=True
            )
            public_key.verify(
                signature_bytes,
                raw_body,
                ec.ECDSA(hashes.SHA256()),
            )
            return True
        except (InvalidSignature, ValueError, TypeError):
            continue

    return False


def _validate_authenticity_token(raw_body: bytes, received: str) -> bool:
    """Valida o cabeçalho x-authenticity-token do PagBank.

    O PagBank envia o SHA-256 (hex) de "{token}-{corpo bruto}".
    """
    token = settings.pagbank_token.strip()
    if not token:
        raise HTTPException(503, "Token PagBank não configurado.")

    expected = hashlib.sha256(f"{token}-".encode("utf-8") + raw_body).hexdigest()
    return hmac.compare_digest(expected, received.strip().lower())


_PAGBANK_ORDER_ID = re.compile(r"ORDE_[A-Za-z0-9-]{1,100}")


async def _fetch_pagbank_order(order_id: str) -> dict:
    """Consulta o pedido direto na API do PagBank (fonte confiável)."""
    token = settings.pagbank_token.strip()
    if not token:
        raise HTTPException(503, "Token PagBank não configurado.")

    url = f"{_pagbank_base_url()}/orders/{order_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                },
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.error("Não foi possível consultar o pedido no PagBank.")
        raise HTTPException(503, "Não foi possível consultar o PagBank.") from exc

    if not isinstance(data, dict):
        raise HTTPException(502, "Resposta inesperada do PagBank.")
    return data


@router.post("/webhooks/pagbank", status_code=200)
async def pagbank_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    raw_body = await request.body()

    authenticity_token = request.headers.get("x-authenticity-token", "")

    # O PagBank pode enviar mais de uma assinatura durante a rotação de chaves.
    signatures = []
    for header_value in request.headers.getlist("x-payload-signature"):
        signatures.extend(
            value.strip()
            for value in header_value.split(",")
            if value.strip()
        )

    if authenticity_token.strip():
        # Mecanismo padrão da API de Pedidos: SHA-256 de "{token}-{payload}".
        if not _validate_authenticity_token(raw_body, authenticity_token):
            log.warning("Notificação PagBank rejeitada: x-authenticity-token inválido.")
            raise HTTPException(401, "Assinatura da notificação inválida.")
    elif signatures:
        # Alternativa: assinatura ECDSA com a chave pública do PagBank.
        public_key = await _get_webhook_public_key()
        if not _validate_signature(raw_body, signatures, public_key):
            log.warning("Notificação PagBank rejeitada: assinatura inválida.")
            raise HTTPException(401, "Assinatura da notificação inválida.")
    trusted = bool(authenticity_token.strip() or signatures)

    try:
        payload = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "Payload inválido.") from exc

    if not isinstance(payload, dict):
        raise HTTPException(400, "Payload inválido.")

    if not trusted:
        # Sem assinatura: o corpo serve apenas para saber QUAL pedido consultar.
        # O status real é buscado direto na API do PagBank com o nosso token.
        notified_id = payload.get("id")
        if not isinstance(notified_id, str) or not _PAGBANK_ORDER_ID.fullmatch(notified_id):
            raise HTTPException(400, "Payload inválido.")

        exists = await session.scalar(
            select(Order.id).where(Order.pagbank_order_id == notified_id)
        )
        if exists is None:
            log.warning("Webhook PagBank recebido para pedido externo não localizado.")
            return {"received": True}

        payload = await _fetch_pagbank_order(notified_id)
        if payload.get("id") != notified_id:
            raise HTTPException(502, "Resposta inesperada do PagBank.")

    pagbank_id = payload.get("id")
    charges = payload.get("charges") or []

    if not pagbank_id or not charges or not isinstance(charges[0], dict):
        return {"received": True}

    charge = charges[0]
    charge_status = str(charge.get("status", "")).upper()
    charge_id = charge.get("id")

    if not charge_status:
        return {"received": True}

    order = await session.scalar(
        select(Order)
        .where(Order.pagbank_order_id == pagbank_id)
        .with_for_update()
    )

    if order is None:
        log.warning("Webhook PagBank recebido para pedido externo não localizado.")
        return {"received": True}

    # Confere também o identificador da cobrança, quando já estiver salvo.
    if order.pagbank_charge_id and charge_id != order.pagbank_charge_id:
        log.warning("Cobrança PagBank não corresponde ao pedido local.")
        raise HTTPException(400, "Cobrança não corresponde ao pedido.")

    # Confere o valor informado pelo PagBank antes de atualizar o pagamento.
    amount = charge.get("amount") or {}
    if amount.get("value") is not None:
        try:
            if int(amount["value"]) != order.total_cents:
                log.warning("Valor da cobrança PagBank diferente do pedido local.")
                raise HTTPException(400, "Valor da cobrança não corresponde ao pedido.")
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Valor da cobrança inválido.") from exc

    new_status = {
        "PAID": "paid",
        "CANCELED": "canceled",
        "DECLINED": "declined",
    }.get(charge_status)

    if new_status and order.payment_status != "paid":
        order.payment_status = new_status
        await session.commit()
        await orders_ws.publish(
            {"type": "order_updated", "order_id": order.id}
        )
    else:
        await session.rollback()

    return {"received": True}
