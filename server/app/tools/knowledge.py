"""أداة البحث الهجين في مكتبة المعرفة الشخصية (PDF / Office / Notes RAG)."""

from typing import Any

from pydantic import BaseModel, Field

from app.core.rag.store import hybrid_search
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(
        ..., min_length=2, max_length=400, description="سؤال أو عبارة البحث في الملفات"
    )
    workspace: str | None = Field(
        default=None, description="مساحة العمل الاختيارية (مثل general أو work)"
    )
    limit: int = Field(default=5, ge=1, le=10, description="عدد المقاطع المطلوبة")


class SearchKnowledgeTool(BaseTool):
    name: str = "search_knowledge"
    description: str = "بحث دلالي هجين (FTS5 + Vectors) في جميع ملفات PDF وOffice والملاحظات المرفوعة في مكتبة المعرفة الشخصية مع الاستشهاد بالمصدر."
    risk_tier: int = 0
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = SearchKnowledgeArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        params = SearchKnowledgeArgs.model_validate(args.model_dump())
        session = ctx.get("session")

        async def _search(s: Any) -> dict[str, Any]:
            hits = await hybrid_search(
                s,
                query=params.query,
                limit=params.limit,
                workspace=params.workspace,
            )
            wrapped = [
                {
                    "source": h["source_name"],
                    "workspace": h["workspace"],
                    "chunk_index": h["chunk_index"],
                    "score": h["score"],
                    "excerpt": wrap_untrusted(
                        h["content"], source="knowledge", ref=str(h["source_name"])
                    ),
                }
                for h in hits
            ]
            return {"query": params.query, "count": len(wrapped), "results": wrapped}

        if session:
            return await _search(session)
        async with async_session_factory() as sess:
            return await _search(sess)
