#!/usr/bin/env python3
"""Final branding-only patch, after the cn4 feature patches. Preserves package ID and user data."""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")

def replace_exact(relative, old, new):
    path = root / relative
    data = path.read_text(encoding="utf-8")
    count = data.count(old)
    if count != 1:
        raise RuntimeError(f"{relative}: expected one {old!r}, found {count}")
    path.write_text(data.replace(old, new, 1), encoding="utf-8")

replace_exact(
    "app/src/main/java/com/example/ui/MainScreen.kt",
    '"LiveSub 中文课堂版"', '"Tralive"'
)
replace_exact(
    "app/src/main/res/values/strings.xml",
    '<string name="app_name">LiveSub 中文课堂版</string>',
    '<string name="app_name">Tralive</string>'
)
replace_exact(
    "app/src/main/java/com/example/ui/components/HistoryBottomSheet.kt",
    '"LiveSub_课堂记录_${System.currentTimeMillis()}.zip"',
    '"Tralive_课堂记录_${System.currentTimeMillis()}.zip"'
)
replace_exact("app/build.gradle.kts", "versionCode = 10008", "versionCode = 20000")
replace_exact("app/build.gradle.kts", 'versionName = "1.3.0-cn4"', 'versionName = "2.0"')
print("Tralive 2.0: app label, main title, export name, version updated. Application ID unchanged.")
