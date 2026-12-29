<div dir="rtl">

<p align="left"><a href="README.md">English</a> | <strong>العربية</strong></p>

# سند (Sanad)

منصة مساعد شخصي ذاتية الاستضافة تركز على الخصوصية، والموافقة الصريحة قبل تنفيذ الإجراءات، والتحكم الكامل في النماذج والتكاملات والأجهزة المرتبطة.

[أحدث إصدار](https://github.com/DeloNest/Sanad/releases/latest) · [صورة Docker (GHCR)](https://github.com/DeloNest/Sanad/pkgs/container/sanad-core)

## البنية العامة

ينقسم نظام سند إلى مكونين:

- **الخادم (Host):** يعمل على جهازك أو خادمك الخاص، ويدير اتصالات النماذج والأسرار المشفّرة والمهام والذاكرة والتكاملات وسياسات الموافقة، ويبدأ عند التشغيل الأول بمعالج إعداد من 4 خطوات.
- **العميل (Client):** يتصل بالخادم للمحادثة ومراجعة الموافقات ومزامنة الإشعارات. يتوفر كـ **تطبيق أندرويد** (مع تحديثات تلقائية عبر Obtainium) وكـ **واجهة ويب** (تُقدَّم مباشرة من الخادم عند تفعيل مشاركة عميل الويب في الإعدادات).

## التثبيت والإعداد

### 1. الخادم — تطبيق سطح مكتب ويندوز (نافذة أصلية)
مناسب للاستخدام الشخصي على ويندوز دون الحاجة لفتح المتصفح.

1. نزّل ملف `SanadDesktopSetup-v*.exe` من [صفحة الإصدارات](https://github.com/DeloNest/Sanad/releases/latest).
2. شغّل المثبّت؛ يفتح سند في نافذته الخاصة مع نواة الخادم المدمجة.
3. أكمل معالج الإعداد ذي الخطوات الأربع (حساب المدير، مزوّد النماذج، التفضيلات ومشاركة الويب، وإقران أندرويد عبر QR).
4. **التحديث:** نزّل وشغّل النسخة الأحدث من `SanadDesktopSetup-v*.exe` فوق التثبيت الحالي؛ وتبقى جميع بياناتك في `%LOCALAPPDATA%\Sanad` محفوظة.

### 2. الخادم — خدمة ويندوز (خلفية + واجهة ويب)
مناسب لتشغيل سند في الخلفية على جهاز ويندوز والوصول إليه من أي متصفح.

1. نزّل ملف `SanadServerSetup-v*.exe` من [صفحة الإصدارات](https://github.com/DeloNest/Sanad/releases/latest).
2. شغّل المثبّت؛ يبدأ الخادم في شريط المهام ويفتح `http://127.0.0.1:8000` في المتصفح للإعداد الأولي.
3. فعّل **Web Client Sharing** من معالج الإعداد أو إعدادات الأمان للوصول من الأجهزة الأخرى على الشبكة أو عبر نفق آمن.
4. **التحديث:** ثبّت النسخة الأحدث من `SanadServerSetup-v*.exe` مباشرة؛ ويبقى ملف `.env` وقاعدة البيانات كما هما.

### 3. الخادم — خادم لينكس (`.deb` + `systemd`)
نسخة خادم ويب لتوزيعات Debian وUbuntu.

1. نزّل وثبّت حزمة `.deb` من [صفحة الإصدارات](https://github.com/DeloNest/Sanad/releases/latest):
   ```bash
   curl -LO https://github.com/DeloNest/Sanad/releases/latest/download/sanad_5.0.0_all.deb
   sudo dpkg -i sanad_5.0.0_all.deb
   ```
   تنشئ الحزمة مستخدم الخدمة `sanad`، وتعدّ البيئة `/opt/sanad/.venv`، وتولّد مفاتيح التشفير في `/opt/sanad/.env`، وتبدأ `sanad.service`.
2. افتح `http://<server-ip>:8000` في المتصفح لإكمال معالج الإعداد.
3. **إدارة الخدمة والتحديث:**
   ```bash
   sudo systemctl status sanad.service
   # للتحديث: نزّل ملف .deb الجديد ونفّذ sudo dpkg -i sanad_<version>_all.deb
   ```

### 4. الخادم — Docker / Docker Compose (`amd64` و`arm64`)
صورة متعددة المعماريات متوفرة على GitHub Container Registry (`ghcr.io/delonest/sanad-core:latest`).

1. أنشئ مجلدًا وولّد مفاتيح `.env`:
   ```bash
   mkdir sanad && cd sanad
   cat <<EOF > .env
   ENC_KEY=$(openssl rand -hex 32)
   PEPPER=$(openssl rand -hex 32)
   SANAD_PORT=8000
   EOF
   ```
2. احفظ ملف `docker-compose.yml` (أو استخرج `Sanad-docker-v*.zip` من [صفحة الإصدارات](https://github.com/DeloNest/Sanad/releases/latest))، راجع النص الكامل للملف في [README.md](README.md).
3. شغّل الحاويات:
   ```bash
   docker compose up -d
   ```
4. افتح `http://<server-ip>:8000` في المتصفح وأكمل معالج الإعداد.
5. **تحديث Docker:**
   ```bash
   docker compose pull && docker compose up -d
   ```
   يدعم التحديث التلقائي عبر [Watchtower](https://containrrr.dev/watchtower/) (`com.centurylinklabs.watchtower.enable=true`).

### 5. العميل — أندرويد (عبر Obtainium)
1. ثبّت [Obtainium](https://github.com/ImranR98/Obtainium/releases) على هاتفك.
2. اختر **Add App** وأدخل الرابط:
   ```text
   https://github.com/DeloNest/Sanad
   ```
3. يقوم Obtainium بتنزيل `Sanad.apk` الموقّع وتحديثه تلقائيًا عند صدور نسخة جديدة.
4. افتح سند على أندرويد، وامنحه صلاحية الوصول للإشعارات، وامسح رمز QR الظاهر في معالج الإعداد (أو من **Security -> Pair New Device**).

### 6. العميل — واجهة الويب
عند تفعيل **Web Client Sharing** في إعدادات الخادم، افتح عنوان الخادم المحلي (`http://<host-ip>:8000`) أو نطاق HTTPS / Cloudflare Tunnel من أي متصفح وسجّل الدخول بحساب المدير أو Passkey.

## القدرات الأساسية (v5.0.0)

- **موافقات تيليجرام ثنائية الاتجاه ومنظومة التقييم الآلي:** استلم بطاقات اعتماد المستوى الثاني مباشرة في تيليجرام مع أزرار اعتماد/رفض فورية (مربوطة بهوية المالك وتجزئة المحتوى، بينما يبقى المستوى الثالث بالبصمة داخل التطبيق)، بالإضافة إلى حزمة التقييم الآلي (`make eval` -> `server/eval/run_eval.py`) ووِيدجت الشاشة الرئيسية لأندرويد مع اختبارات JUnit.

- **عميل MCP الآمن (Model Context Protocol):** ربط خوادم MCP (HTTP/SSE أو Stdio محلي) مثل Notion وGitHub وObsidian وHome Assistant مع تصنيف تلقائي للخطورة — القراءة فقط (Tier 1) تُعزل بـ `<untrusted>`، بينما التعديل/الحذف (Tier 2/3) يمر إجبارياً عبر بطاقة موافقتك (HITL).
- **قاعدة المعرفة الهجينة (Hybrid RAG):** فهرسة تلقائية لملفات PDF وOffice والملاحظات داخل SQLite (`knowledge_chunks` + `knowledge_fts` + متجهات دلالية مدمجة عبر RRF) مع مساحات عمل والاستشهاد بالمصدر.
- **الرؤية والتنفيذ المتوازي والبحث متعدد المحركات:** تحليل الصور المرفقة (Vision)، تشغيل أدوات القراءة المستقلة (Tier 0) بالتوازي عبر `asyncio.gather`، وبحث ويب عبر **SearXNG** ذاتي الاستضافة أو Tavily أو Brave أو DuckDuckGo احتياطياً.
- **الموافقات البشرية (Human-in-the-Loop):** تتطلب الإجراءات الخارجية (الردود، إرسال البريد، رسائل واتساب، دعوات التقويم للمدعوين، أدوات MCP المعدّلة) موافقة صريحة مرتبطة بالمستلم وبصمة SHA-256 للمحتوى مع تنقيح DLP وقفل SQLite ذري ودعم البصمة للمستوى الثالث.
- **دعم أكثر من 22 مزود نماذج ووكلاء CLI:** يدعم DeepSeek وClaude (مع Prompt Caching) وOpenAI وGemini وOpenRouter وGroq وxAI وQwen، والبوابات المحلية (OmniRoute، Ollama، LM Studio، LiteLLM، vLLM)، ووكلاء CLI المحليين (`claude`، `opencode`، `gemini`، `codex`) مع توجيه ذكي للأدوات وتتبع الاستهلاك.
- **قنوات المراسلة والإنتاجية:** جسر واتساب المباشر المدمج (`bridge/whatsapp` عبر Baileys v7 + Cloud API الرسمي)، Telegram Business Bot، ربط Google وMicrosoft الرسمي عبر OAuth2، وحسابات IMAP/SMTP المتعددة.
- **متصفح معزول وتدخل بشري:** ملف Playwright Chromium مستقل مع قائمة نطاقات مسموحة وحماية SSRF غير متزامنة وعرض مباشر وبطاقات تسجيل دخول داخل المحادثة.
- **ثيم Zen Inspired موحد وتجربة متقدمة:** وضع داكن / فاتح / تلقائي بخط `IBM Plex Sans Arabic` أو `Cairo` على الويب PWA (مع `Ctrl+K` ومعاينة جانبية وTTS)، سطح مكتب ويندوز، وتطبيق أندرويد (Share Target لنصوص/صور/PDF وTTS مدمج وPasskey/WebAuthn وتذاكر WebSocket أحادية الاستخدام).

## بنية المستودع

```text
├── server/       # نواة الخادم (FastAPI، طابور المهام، الموافقات، الأمان، التكاملات، PDF/Office)
├── web/          # معالج الإعداد وواجهة الويب PWA (React، TypeScript، Vite، Tailwind v4، shadcn/ui)
├── android/      # تطبيق أندرويد (Kotlin، Jetpack Compose Material 3، Share Target، Obtainium)
├── bridge/       # جسر واتساب المباشر الخفيف (Node.js، Baileys v7)
├── installers/   # مثبّتات ويندوز (.exe / Inno Setup) وحزمة لينكس .deb
├── deploy/       # إعدادات Docker Compose وسكربت التحديث
├── scripts/      # النسخ الاحتياطي والاستعادة والتحديث الآمن مع التراجع التلقائي
└── shared/       # رموز تصميم Zen Inspired والمخططات المشتركة
```

## الترخيص

جميع الحقوق محفوظة. راجع ملف [LICENSE](LICENSE).

</div>
