#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يولّد artifact.html من index.html.

السبب: للملف صيغتان لا ثالثة لهما.

  index.html     مستند HTML كامل بترويسة <head> فيها <meta charset="utf-8">
                 و lang="ar" و dir="rtl". هذه النسخة تُفتح مباشرة من الجهاز،
                 وبدون ترويسة الترميز يظهر النص العربي مشوّهاً.

  artifact.html  محتوى فقط، بلا ترويسة مستند، لأن منصة النشر تضيف الترويسة
                 بنفسها؛ ووجود <html> و<head> داخلها يُسقطهما المتصفح فتضيع
                 خاصيتا lang و dir.

الملف الأصل هو index.html دائماً. شغّل هذا السكربت بعد أي تعديل عليه.

    python3 build_artifact.py
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "index.html"
TARGET = HERE / "artifact.html"


def main() -> int:
    if not SOURCE.exists():
        print(f"لم يُعثر على {SOURCE.name}", file=sys.stderr)
        return 1

    doc = SOURCE.read_text(encoding="utf-8")

    title_match = re.search(r"<title>(.*?)</title>", doc, re.S)
    body_match = re.search(r"<body[^>]*>(.*)</body>", doc, re.S)

    if not title_match or not body_match:
        print("تعذّر استخراج <title> أو <body> من index.html — "
              "تأكد أنه مستند كامل.", file=sys.stderr)
        return 1

    title = title_match.group(1).strip()
    body = body_match.group(1).strip("\n")

    # وسم العنوان يبقى في المقدمة: منصة النشر تقرأ أول 8 كيلوبايت بحثاً عنه
    TARGET.write_text(f"<title>{title}</title>\n{body}\n", encoding="utf-8")

    print(f"{TARGET.name} ← {SOURCE.name}")
    print(f"  العنوان: {title}")
    print(f"  الحجم  : {TARGET.stat().st_size:,} بايت")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
