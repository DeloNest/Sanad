"""اختبارات تحليل السيرة الذاتية وتصفية أخبار الوظائف الصارمة."""

from app.api.jobs import is_job_relevant, parse_cv_text


def test_parse_cv_text_bilingual() -> None:
    sample = """
    Waleed Al-Qahtani
    Senior Software Engineer
    waleed@example.com | +966 55 123 4567

    Summary
    Experienced engineer with 6+ years building scalable Python, FastAPI, and React platforms.

    Experience
    - Senior Software Engineer at CloudCorp (2021 - Present)
    - Backend Developer at DataSoft (2019 - 2021)

    Skills
    Python, FastAPI, React, TypeScript, Docker, PostgreSQL, Kotlin

    Education
    - B.Sc. in Computer Science, King Saud University

    Certifications
    - AWS Certified Solutions Architect

    Languages
    Arabic, English
    """
    parsed = parse_cv_text(sample)
    assert parsed["full_name"] == "Waleed Al-Qahtani"
    assert parsed["email"] == "waleed@example.com"
    assert "966" in parsed["phone"]
    assert parsed["experience_years"] >= 6
    assert "Python" in parsed["skills"]
    assert "FastAPI" in parsed["skills"]
    assert "React" in parsed["skills"]
    assert any("CloudCorp" in item for item in parsed["experience"])
    assert any("King Saud" in item for item in parsed["education"])
    assert any("AWS" in item for item in parsed["certifications"])
    assert "العربية" in parsed["languages"]
    assert "English" in parsed["languages"]


def test_is_job_relevant_filters_noise() -> None:
    assert is_job_relevant("شركة أرامكو تعلن عن وظائف شاغرة لحملة البكالوريوس")
    assert is_job_relevant("إطلاق برنامج تمهير الجديد في مجال التقنية عبر جدارات")
    assert is_job_relevant("Tech Startup Hiring Senior Python Engineers in Riyadh")

    assert not is_job_relevant("نتيجة مباراة الهلال والنصر اليوم في الدوري السعودي")
    assert not is_job_relevant("حالة الطقس اليوم في الرياض وأمطار غزيرة متوقعة")
    assert not is_job_relevant("موعد عرض الحلقة الجديدة من مسلسل دراما رمضاني")
