"""أدوات صيّاد الوظائف والسيرة الذاتية وLinkedIn للوكيل (بحث، مطابقة، أخبار الوظائف، وتحضير التقديم بموافقة HITL)."""

from typing import Any

from pydantic import BaseModel, Field

from app.api.jobs import load_cv_profile, search_live_jobs_and_news
from app.core.browser.service import browser_service
from app.core.hitl.engine import hitl_engine
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class JobsSearchArgs(BaseModel):
    query: str = Field(
        default="",
        description="المسمى الوظيفي أو المجال المطلوب (اتركه فارغاً لاستخدام السيرة الذاتية)",
    )
    location: str = Field(default="", description="المدينة أو الدولة (مثل الرياض أو جدة أو Remote)")
    limit: int = Field(default=10, ge=1, le=20)


class JobsSearchTool(BaseTool):
    name: str = "jobs_search"
    description: str = "البحث الحي عن وظائف مناسبة لسيرة المستخدم الذاتية في LinkedIn ومصادر التوظيف مع حساب نسبة التطابق وروابط المصادر."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = JobsSearchArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, JobsSearchArgs)
        async with async_session_factory() as session:
            cv = await load_cv_profile(session)
        results = await search_live_jobs_and_news(
            args.query, args.location, cv, limit=args.limit, news_only=False
        )
        return {
            "count": len(results),
            "cv_configured": bool(cv.get("cv_text") or cv.get("skills") or cv.get("target_titles")),
            "results": results,
        }


class JobsNewsArgs(BaseModel):
    topic: str = Field(
        default="", description="مجال أخبار الوظائف (مثل تقنية، حكومي، تمهير، جدارات)"
    )
    limit: int = Field(default=10, ge=1, le=20)


class JobsNewsTool(BaseTool):
    name: str = "jobs_news"
    description: str = "جلب أحدث أخبار الوظائف والتوظيف وبرامج التدريب (مثل جدارات وتمهير) مع المصادر والروابط المباشرة."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = JobsNewsArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, JobsNewsArgs)
        async with async_session_factory() as session:
            cv = await load_cv_profile(session)
        results = await search_live_jobs_and_news(
            args.topic, "", cv, limit=args.limit, news_only=True
        )
        return {"count": len(results), "news": results}


class LinkedInApplyAssistArgs(BaseModel):
    job_url: str = Field(..., description="رابط الوظيفة على LinkedIn")
    job_title: str = Field(default="وظيفة LinkedIn", description="المسمى الوظيفي")
    cover_note: str = Field(default="", description="رسالة تقديم مقترحة مبنية على السيرة الذاتية")


class LinkedInApplyAssistTool(BaseTool):
    name: str = "linkedin_apply_assist"
    description: str = "فتح رابط الوظيفة في متصفح سند الدائم (LinkedIn) وتجهيز التقديم من السيرة الذاتية مع طلب موافقة بشرية (HITL) قبل الإرسال النهائي."
    risk_tier: int = 2
    executor: str = "browser"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = LinkedInApplyAssistArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, LinkedInApplyAssistArgs)
        device_id = ctx.get("device_id", "web_owner")
        page_excerpt = ""
        try:
            await browser_service.navigate(args.job_url, actor="agent")
            page = await browser_service.read_page_text(max_chars=2500)
            page_excerpt = wrap_untrusted(
                page.get("text", ""), source="linkedin_job", ref=args.job_url
            )
        except Exception as e:  # noqa: BLE001
            page_excerpt = f"(تعذر معاينة الصفحة تلقائياً: {e})"

        async with async_session_factory() as session:
            action = await hitl_engine.create_action(
                session=session,
                device_id=device_id,
                tool=self,
                args_dict={
                    "kind": "linkedin_apply",
                    "job_url": args.job_url,
                    "job_title": args.job_title,
                    "text": args.cover_note or f"التقديم على {args.job_title} ({args.job_url})",
                },
                session_tainted=True,
                recipient_info={"name": args.job_title, "phone": "LinkedIn"},
                extra_warnings=[
                    "لن يتم إرسال الطلب إلا بعد اعتمادك؛ وفي حال ظهور أسئلة إضافية أو تحقق بشري سيتم تسليمك التحكم من تبويب المتصفح."
                ],
                conversation_id=ctx.get("conversation_id"),
            )
            await session.commit()
            return {
                "action_id": action.id,
                "status": "PENDING_APPROVAL",
                "page_preview": page_excerpt[:1200],
                "message": f"تم فتح الوظيفة وتجهيز طلب التقديم على ({args.job_title}) بانتظار اعتمادك.",
            }
