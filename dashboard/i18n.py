"""Arabic / English. t("English text") -> the text in the current language (English is the key and the fallback).
cols(name) -> translated column / axis name. The language lives in st.session_state["lang"] ("en" | "ar")."""
import streamlit as st

AR = {
    # pages & navigation
    "Executive overview": "النظرة التنفيذية", "Customer 360": "عميل 360", "Lending / Credit": "الإقراض والائتمان",
    "Collections": "التحصيل", "Risk": "المخاطر", "Retail & payments": "التجزئة والمدفوعات", "Data quality": "جودة البيانات",
    "Users & permissions": "المستخدمون والصلاحيات", "My account": "حسابي", "Sign in": "تسجيل الدخول", "Sign out": "تسجيل الخروج",
    "Language": "اللغة", "Forgot password?": "نسيت كلمة السر؟", "Back to sign in": "رجوع لتسجيل الدخول",
    # login / account
    "Sign in with your dashboard account": "سجّل دخولك بحساب الداشبورد", "Username": "اسم المستخدم", "Password": "كلمة السر",
    "Wrong username or password, or the account is disabled or temporarily locked.":
        "اسم المستخدم أو كلمة السر غلط، أو الحساب موقوف أو مقفول مؤقتًا.",
    "Change password": "تغيير كلمة السر", "Current password": "كلمة السر الحالية", "New password": "كلمة السر الجديدة",
    "Confirm new password": "تأكيد كلمة السر الجديدة", "Save": "حفظ", "Password changed. Please sign in again.":
        "اتغيرت كلمة السر. سجّل دخول تاني.", "The two passwords do not match.": "كلمتين السر مش متطابقين.",
    "You must set your own password before continuing.": "لازم تختار كلمة سر خاصة بيك قبل ما تكمل.",
    "min_length": "10 حروف على الأقل", "letters_digits": "لازم تحتوي على حروف وأرقام", "not_username": "ماينفعش تحتوي على اسم المستخدم",
    "wrong_current": "كلمة السر الحالية غلط", "same_as_old": "لازم تختلف عن كلمة السر القديمة", "not_verified": "لازم تتحقق الأول",
    "Reset your password": "إعادة تعيين كلمة السر", "Continue": "متابعة",
    "Choose how to verify it is you": "اختار طريقة التحقق من هويتك",
    "Code by e-mail": "كود على الإيميل", "Code by SMS": "كود في رسالة SMS", "Characters of my password": "حروف من كلمة السر",
    "Send code": "ابعت الكود", "Enter the 6-digit code": "اكتب الكود (6 أرقام)", "Verify": "تحقق",
    "If the account exists and has this method, a code was sent.": "لو الحساب موجود وعليه الطريقة دي، اتبعت كود.",
    "Please wait a minute before asking for a new code.": "استنى دقيقة قبل ما تطلب كود جديد.",
    "The code could not be sent. Try another method or contact the administrator.":
        "الكود مااتبعتش. جرّب طريقة تانية أو كلّم الأدمن.",
    "Wrong or expired code.": "الكود غلط أو انتهت صلاحيته.",
    "Type the characters at these positions of your current password:": "اكتب الحروف اللي في الأماكن دي من كلمة السر الحالية:",
    "Character": "الحرف رقم", "Wrong characters. After 3 wrong attempts recovery is locked for 30 minutes.":
        "حروف غلط. بعد 3 محاولات غلط الاسترجاع بيتقفل 30 دقيقة.",
    "Verified. Choose a new password.": "تم التحقق. اختار كلمة سر جديدة.",
    "No recovery method is available for this account right now. Contact the administrator.":
        "مفيش طريقة استرجاع متاحة للحساب ده دلوقتي. كلّم الأدمن.",
    "Password reset. You can sign in now.": "اتغيرت كلمة السر. تقدر تسجل دخول دلوقتي.",
    "not configured": "مش متفعّل", "Contact details": "بيانات التواصل", "E-mail": "الإيميل", "Phone": "الموبايل",
    "Recovery e-mail and phone are set by the administrator.": "الإيميل والموبايل بتوع الاسترجاع بيحددهم الأدمن.",
    "Password rules: at least 10 characters, letters and digits, not your username.":
        "شروط كلمة السر: 10 حروف على الأقل، حروف وأرقام، ومش فيها اسم المستخدم.",
    # common
    "You do not have access to this page.": "مالكش صلاحية على الصفحة دي.", "Download CSV": "تحميل CSV",
    "Data scope": "نطاق البيانات", "names": "الأسماء", "all segments": "كل الشرائح", "all governorates": "كل المحافظات",
    "full": "كاملة", "masked": "مخفية جزئيًا", "none": "بدون", "of": "من", "loans": "قرض", "completed": "مكتملة",
    # executive
    "Customers": "العملاء", "Open portfolio (EGP)": "المحفظة المفتوحة (ج.م)", "Outstanding principal of open loans": "أصل القروض المفتوحة المتبقي",
    "Overdue (EGP)": "المتأخرات (ج.م)", "On open loans": "على القروض المفتوحة", "Open loans": "القروض المفتوحة",
    "Disbursed (EGP)": "المصروف (ج.م)", "Written-off balance (EGP)": "رصيد مُعدَم (ج.م)", "Default rate": "نسبة التعثر",
    "Recovery rate": "نسبة الاسترداد", "NPL ratio": "نسبة القروض غير المنتظمة", "loans ended in default": "من القروض انتهت بالتعثر",
    "of overdue amounts were recovered": "من المبالغ المتأخرة اتحصّلت", "average open balance per loan (EGP)": "متوسط الرصيد المفتوح للقرض (ج.م)",
    "Disbursements per month (EGP)": "المصروف شهريًا (ج.م)", "Customers by current risk band": "العملاء حسب درجة المخاطر الحالية",
    "Open portfolio: segment → product": "المحفظة المفتوحة: الشريحة ← المنتج", "Open balance by DPD bucket": "الرصيد المفتوح حسب أيام التأخير",
    "By governorate": "حسب المحافظة",
    # customer 360
    "Your role sees aggregated data only (no single-customer view).": "دورك بيشوف أرقام مجمّعة بس (من غير بيانات عميل منفرد).",
    "Customer ID": "كود العميل", "…or search by name (min. 3 letters)": "…أو ابحث بالاسم (3 حروف على الأقل)",
    "Enter a customer ID (format CUST + 7 digits).": "اكتب كود العميل (CUST + 7 أرقام).",
    "Customer not found in your data scope.": "العميل مش موجود في نطاق بياناتك.", "Score": "السكور",
    "Credit limit (EGP)": "الحد الائتماني (ج.م)", "Exposure (EGP)": "التعرّض (ج.م)", "Limit utilization": "استخدام الحد",
    "Profile": "البيانات الأساسية", "Risk history (SCD2)": "تاريخ المخاطر (SCD2)", "Limit history": "تاريخ الحدود",
    "Loans": "القروض", "Installments": "الأقساط", "Credit score over time": "السكور على مدار الوقت",
    "Credit limit history": "تاريخ الحد الائتماني", "Installments timeline": "الأقساط على الخط الزمني",
    # lending
    "Loan portfolio — Lending / Credit": "محفظة القروض — الإقراض والائتمان", "Products": "المنتجات", "Open balance (EGP)": "الرصيد المفتوح (ج.م)",
    "Avg rate": "متوسط الفائدة", "Avg tenor (months)": "متوسط المدة (شهور)", "Loans: product → status": "القروض: المنتج ← الحالة",
    "Default rate heatmap: product × disbursement year": "خريطة التعثر: المنتج × سنة الصرف",
    "Installments paid ÷ due per month": "المدفوع ÷ المستحق من الأقساط شهريًا", "Product summary": "ملخص المنتجات",
    # collections
    "Actions": "الإجراءات", "Loans in collections": "قروض تحت التحصيل", "Amount due (EGP)": "المستحق (ج.م)",
    "Recovered (EGP)": "المسترد (ج.م)", "Collection actions by DPD bucket": "إجراءات التحصيل حسب أيام التأخير",
    "Recovery rate by bucket": "نسبة الاسترداد حسب شريحة التأخير", "Recovery rate by action": "نسبة الاسترداد حسب الإجراء",
    "Weekly amount due vs recovered (EGP)": "المستحق مقابل المسترد أسبوعيًا (ج.م)", "Agent performance": "أداء المحصّلين",
    "Top 15 agents by recovery rate": "أفضل 15 محصّل في الاسترداد", "Work list — open loans with DPD ≥ 30": "قائمة العمل — قروض مفتوحة متأخرة 30 يوم أو أكتر",
    # risk
    "Risk analytics": "تحليل المخاطر", "Average credit score": "متوسط السكور", "of customers are HIGH risk": "من العملاء مخاطرهم عالية",
    "Credit score distribution": "توزيع السكور", "Default rate by current risk band": "نسبة التعثر حسب درجة المخاطر",
    "Risk migration": "انتقال المخاطر", "No band changes in the history yet.": "مفيش تغييرات في درجة المخاطر لسه.",
    "Risk migration flows (from → to)": "تدفقات انتقال المخاطر (من ← إلى)", "Migrations per month": "الانتقالات شهريًا",
    "worsened": "اتدهورت", "improved": "اتحسنت",
    # retail
    "Retail banking & payments": "خدمات التجزئة والمدفوعات", "Active accounts": "الحسابات النشطة", "Deposits (EGP)": "الودائع (ج.م)",
    "Balance of active accounts": "رصيد الحسابات النشطة", "Active cards": "الكروت النشطة", "Transactions": "المعاملات",
    "Completed transaction value by channel (EGP)": "قيمة المعاملات المكتملة حسب القناة (ج.م)", "Value by transaction type": "القيمة حسب نوع المعاملة",
    "Accounts: type → status": "الحسابات: النوع ← الحالة", "Cards: type → status": "الكروت: النوع ← الحالة",
    "Spend by merchant category": "الإنفاق حسب نوع التاجر",
    # data quality / admin
    "Data quality & pipeline": "جودة البيانات وخط التشغيل", "Loads": "التحميلات", "Last extract": "آخر استخراج",
    "Failed / mismatched": "فاشلة / غير مطابقة", "Bronze loads": "تحميلات Bronze", "Tables in the warehouse": "الجداول في المستودع",
    "Quarantined rows": "الصفوف المعزولة", "Last dbt run": "آخر تشغيل لـ dbt", "Bronze freshness: last ingestion": "حداثة Bronze: آخر تحميل",
    "warn after 24 h, error after 26 h": "تحذير بعد 24 ساعة، خطأ بعد 26 ساعة",
    "Edit dashboard/config/access.yaml (departments, roles) and use dashboard/manage_users.py (users). Read-only here.":
        "التعديل من dashboard/config/access.yaml (الإدارات والأدوار) و dashboard/manage_users.py (المستخدمين). الصفحة دي للعرض بس.",
    "Departments": "الإدارات", "Roles": "الأدوار", "Users": "المستخدمون",
    # departments / roles (config values)
    "Executive Management": "الإدارة التنفيذية", "Risk Management": "إدارة المخاطر", "Lending / Credit ": "الإقراض",
    "Retail Banking & Payments": "خدمات التجزئة والمدفوعات", "Customer Service": "خدمة العملاء", "Data & IT": "البيانات وتقنية المعلومات",
    "Administrator": "مدير النظام", "Executive (all data, read only)": "تنفيذي (كل البيانات، عرض فقط)", "Risk analyst": "محلل مخاطر",
    "Lending officer": "موظف إقراض", "Collections agent (Mass segment)": "محصّل (شريحة Mass)",
    "Retail & payments manager": "مدير التجزئة والمدفوعات", "Customer service": "خدمة العملاء", "Data engineer": "مهندس بيانات",
    # data values
    "LOW": "منخفضة", "MEDIUM": "متوسطة", "HIGH": "عالية", "Mass": "Mass (عام)", "Affluent": "Affluent (ميسور)",
    "Premium": "Premium (مميز)", "SME Owner": "صاحب منشأة صغيرة", "Regular": "منتظم", "Late": "متأخر", "Paid Off": "مسدد",
    "Defaulted": "متعثر", "No Loans": "بدون قروض", "Verified": "موثّق", "Pending": "قيد المراجعة", "Rejected": "مرفوض",
    "Personal Loan": "قرض شخصي", "Auto Loan": "قرض سيارة", "Mortgage": "تمويل عقاري", "Consumer Durables": "سلع معمرة",
    "SME Loan": "قرض منشآت صغيرة", "BNPL": "اشتري الآن وادفع لاحقًا", "Current": "منتظم",
    # read + execute (2026-11-30), dark mode
    "Dark mode": "الوضع الليلي", "Dark mode: menu ⋮ (top corner) → Dark":
        "الوضع الليلي: من قايمة ⋮ (فوق في الركن) ← Dark", "Operations": "العمليات", "Job": "المهمة", "Run": "تشغيل", "Running…": "جاري التشغيل…",
    "Finished": "خلصت", "Failed": "فشلت", "log": "السجل", "Audit log": "سجل العمليات", "No actions yet.": "مفيش عمليات لسه.",
    "A job is running:": "فيه مهمة شغالة:", "Another job is already running. Try again when it finishes.":
        "فيه مهمة تانية شغالة. جرّب تاني لما تخلص.",
    "Runs the data pipeline on this machine. One job at a time; pages may be slow while a job writes the warehouse.":
        "بتشغّل خط البيانات على الجهاز ده. مهمة واحدة في المرة، والصفحات ممكن تبطأ وقت ما المهمة بتكتب في المستودع.",
    "Load the extract into Bronze (days already loaded are skipped), then rebuild Silver and Gold":
        "تحميل الاستخراج في Bronze (الأيام اللي اتحملت قبل كده بتتخطى) وبعدين إعادة بناء Silver وGold",
    "Rebuild Silver and Gold with all tests": "إعادة بناء Silver وGold مع كل الاختبارات",
    "Refresh the Gold marts only": "تحديث جداول Gold بس", "Run all data tests (no rebuild)": "تشغيل كل اختبارات البيانات (من غير إعادة بناء)",
    "Read + execute: you can add and change users here. Every change is recorded in the audit log.":
        "قراءة وتنفيذ: تقدر تضيف وتعدّل المستخدمين من هنا. كل تعديل بيتسجل في سجل العمليات.",
    "Change users": "تعديل المستخدمين", "Add user": "إضافة مستخدم", "Edit user": "تعديل مستخدم", "User": "المستخدم",
    "Full name": "الاسم بالكامل", "Department": "الإدارة", "Role": "الدور",
    "Username: letters and digits only; full name is required.": "اسم المستخدم حروف وأرقام بس، والاسم بالكامل مطلوب.",
    "This username already exists.": "اسم المستخدم ده موجود قبل كده.",
    "User created. One-time password (shown once, must be changed at first sign-in):":
        "اتعمل المستخدم. كلمة سر لمرة واحدة (بتظهر مرة واحدة، ولازم تتغير أول دخول):",
    "Save role and department": "حفظ الدور والإدارة", "Saved.": "اتحفظ.", "Recovery e-mail": "إيميل الاسترجاع",
    "Recovery phone (+20...)": "موبايل الاسترجاع (+20...)", "Save contact": "حفظ بيانات التواصل", "Invalid e-mail.": "الإيميل غلط.",
    "Phone must be in international format, e.g. +201001234567.": "الموبايل لازم يكون بالصيغة الدولية، مثلًا +201001234567.",
    "Reset password": "إعادة تعيين كلمة السر", "New one-time password (shown once):": "كلمة سر جديدة لمرة واحدة (بتظهر مرة واحدة):",
    "Disable": "إيقاف", "Enable": "تفعيل", "Yes, delete this user": "أيوه، امسح المستخدم ده", "Delete user": "مسح المستخدم",
    "Your own account cannot be disabled, deleted or given another role here.":
        "حسابك نفسه مينفعش يتوقف أو يتمسح أو يتغير دوره من هنا.",
    "active": "نشط", "disabled": "موقوف", "email": "الإيميل", "phone": "الموبايل", "failures": "الأخطاء",
    "flash": "flash", "notice": "notice",
    # Snowflake page (2026-12-07)
    "Snowflake data": "بيانات Snowflake", "Snowflake tables": "جداول Snowflake",
    "No Snowflake tables yet.": "لسه مفيش جداول من Snowflake.",
    "Ask the administrator to connect Snowflake: python bronze\\snowflake_sync.py --setup, then copy the tables.":
        "اطلب من الأدمن يوصّل Snowflake: python bronze\\snowflake_sync.py --setup وبعدين ينسخ الجداول.",
    "Table": "الجدول", "Rows": "الصفوف", "Columns": "الأعمدة", "Last copy": "آخر نسخ", "Last copies": "آخر عمليات النسخ",
    "Preview": "معاينة", "Column profile": "ملف الأعمدة", "type": "النوع", "nulls": "فاضي", "distinct": "قيم مختلفة",
    "Top values": "أكتر القيم", "Over time": "على مدار الوقت", "Hidden for your role (personal data)": "مخفي لدورك (بيانات شخصية)",
    "Copy from Snowflake now": "انسخ من Snowflake دلوقتي",
    "Copy the Snowflake tables into the warehouse": "انسخ جداول Snowflake للمستودع",
}

COLS_AR = {
    "month": "الشهر", "week": "الأسبوع", "disbursed": "المصروف", "loans": "القروض", "balance": "الرصيد", "overdue": "المتأخرات",
    "customers": "العملاء", "city": "المحافظة", "segment": "الشريحة", "product_type": "المنتج", "risk_band": "درجة المخاطر",
    "dpd_bucket": "شريحة التأخير", "bucket": "شريحة التأخير", "credit_score": "السكور", "valid_from": "من", "valid_to": "إلى",
    "credit_limit_egp": "الحد الائتماني", "limit_type": "نوع الحد", "due_date": "تاريخ الاستحقاق", "paid_date": "تاريخ السداد",
    "days_past_due": "أيام التأخير", "status": "الحالة", "loan_id": "رقم القرض", "customer_id": "كود العميل", "full_name": "الاسم",
    "collection_efficiency": "كفاءة التحصيل", "cohort": "سنة الصرف", "recovery_rate": "نسبة الاسترداد", "action": "الإجراء",
    "due": "المستحق", "recovered": "المسترد", "agent_id": "المحصّل", "actions": "الإجراءات", "default_rate": "نسبة التعثر",
    "n": "العدد", "direction": "الاتجاه", "channel": "القناة", "amount": "القيمة", "transaction_type": "نوع المعاملة",
    "account_type": "نوع الحساب", "card_type": "نوع الكارت", "merchant_category": "نوع التاجر", "table_name": "الجدول",
    "rows": "الصفوف", "layer": "الطبقة", "loan_status": "حالة القرض", "loan_amount_egp": "مبلغ القرض", "tenor_months": "المدة",
    "dpd": "أيام التأخير", "outstanding_balance": "الرصيد القائم", "overdue_amount": "المتأخرات", "is_default": "متعثر",
    "installment_no": "رقم القسط", "amount_due": "المستحق", "amount_paid": "المدفوع", "collection_date": "تاريخ الإجراء",
    "dpd_at_action": "التأخير وقت الإجراء", "recovered_amount": "المسترد", "version_no": "النسخة", "is_current": "حالية",
    "record_source": "المصدر", "change_reason": "سبب التغيير", "avg_ticket": "متوسط القرض", "open_balance": "الرصيد المفتوح",
    "from_band": "من", "to_band": "إلى", "field": "البيان", "value": "القيمة", "key": "الكود", "name": "الاسم", "role": "الدور",
    "label": "الوصف", "pages": "الصفحات", "segments": "الشرائح", "cities": "المحافظات", "names": "الأسماء", "export": "تصدير",
    "admin": "أدمن", "username": "المستخدم", "department": "الإدارة", "email": "إيميل", "phone": "موبايل", "active": "نشط",
    "execute": "تنفيذ", "time": "الوقت", "user": "المستخدم", "detail": "التفاصيل", "result": "النتيجة", "node": "العنصر", "seconds": "ثواني", "failures": "الأخطاء", "t": "الجدول", "batch_id": "الدفعة", "table": "الجدول",
    "extract_date": "تاريخ الاستخراج", "source_file": "الملف", "rows_source": "صفوف المصدر", "rows_written": "صفوف مكتوبة",
    "ingestion_time": "وقت التحميل", "gender": "النوع", "birth_date": "تاريخ الميلاد", "employment_type": "الوظيفة",
    "monthly_income_egp": "الدخل الشهري", "join_date": "تاريخ الانضمام", "kyc_status": "حالة التحقق", "borrower_category": "فئة المقترض",
}


def lang() -> str:
    return st.session_state.get("lang", "en")


def t(text: str) -> str:
    return AR.get(text, AR.get(str(text).strip(), text)) if lang() == "ar" else text


def cols(name: str) -> str:
    return COLS_AR.get(name, name) if lang() == "ar" else name
