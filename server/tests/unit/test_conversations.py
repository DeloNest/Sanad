"""Conversation sessions: persistence, rename, category, pin, archive, search, delete."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.security import require_web_auth
from app.core.agent.conversations import derive_title, ensure_conversation
from app.db.base import async_session_factory
from app.db.models import ChatMessage
from app.main import app


def test_derive_title_strips_attachments() -> None:
    msg = '[مستند مرفق: a.pdf (ID: f1)]\n<untrusted source="attachment" ref="f1">\nsecret\n</untrusted>\n\nطلب المستخدم: لخص الملف'
    assert derive_title(msg) == "لخص الملف"
    assert derive_title("x " * 100).endswith("…")


@pytest.mark.asyncio
async def test_conversation_crud_and_scoped_messages() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "web_owner"
    try:
        async with async_session_factory() as s:
            cid = await ensure_conversation(s, None, "خطة السفر إلى جدة")
            s.add(
                ChatMessage(
                    id=f"m_{cid}",
                    role="user",
                    source="text",
                    content="رحلة جدة",
                    created_at="2026-12-23T00:00:00",
                    conversation_id=cid,
                )
            )
            other = await ensure_conversation(s, None, "موضوع آخر")
            s.add(
                ChatMessage(
                    id=f"m_{other}",
                    role="user",
                    source="text",
                    content="شيء مختلف",
                    created_at="2026-12-23T00:00:01",
                    conversation_id=other,
                )
            )
            await s.commit()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.get("/v1/conversations")
            assert r.status_code == 200
            ids = [x["id"] for x in r.json()]
            assert cid in ids and other in ids

            msgs = (await c.get(f"/v1/conversations/{cid}/messages")).json()
            assert [m["content"] for m in msgs] == ["رحلة جدة"]

            cat_name = f"سفر_{cid[-4:]}"
            r = await c.patch(
                f"/v1/conversations/{cid}",
                json={"title": "سفر جدة", "category": cat_name, "pinned": True},
            )
            assert r.json()["title"] == "سفر جدة" and r.json()["pinned"] is True
            first = (await c.get("/v1/conversations")).json()[0]
            assert first["id"] == cid
            cats = (await c.get("/v1/conversations/categories")).json()
            assert {"name": cat_name, "count": 1} in cats
            assert [
                x["id"]
                for x in (await c.get("/v1/conversations", params={"category": cat_name})).json()
            ] == [cid]
            assert cid in [
                x["id"] for x in (await c.get("/v1/conversations", params={"q": "رحلة"})).json()
            ]

            await c.patch(f"/v1/conversations/{other}", json={"archived": True})
            assert other not in [x["id"] for x in (await c.get("/v1/conversations")).json()]
            assert other in [
                x["id"]
                for x in (await c.get("/v1/conversations", params={"archived": True})).json()
            ]

            assert (await c.delete(f"/v1/conversations/{other}")).status_code == 200
            assert (await c.get(f"/v1/conversations/{other}/messages")).status_code == 404
            assert (await c.post("/v1/conversations", json={})).json()["title"] == "محادثة جديدة"
    finally:
        app.dependency_overrides.clear()
