#!/usr/bin/env python3
"""Soft high-gloss styling for LiveSub; no HyperLight code copied."""
from pathlib import Path
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else "upstream")
base=root/"app/src/main/java/com/example/ui"
def replace(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f"Expected one occurrence of {a[:65]!r}, got {s.count(a)}")
    return s.replace(a,b,1)
p=base/"theme/Theme.kt"
s=p.read_text()
s=replace(s,"import androidx.compose.material3.MaterialTheme","import androidx.compose.foundation.shape.RoundedCornerShape\nimport androidx.compose.material3.Shapes\nimport androidx.compose.material3.MaterialTheme")
s=replace(s,"import androidx.compose.ui.platform.LocalContext","import androidx.compose.ui.platform.LocalContext\nimport androidx.compose.ui.unit.dp")
for a,b in [
("primary = ElectricBlue80,","primary = Color(0xFF9AB9FF),"),
("onPrimary = Color(0xFF002F6C),","onPrimary = Color(0xFF112A59),"),
("primaryContainer = Color(0xFF1E3A8A),","primaryContainer = Color(0xFF263B5F),"),
("background = DarkBackground,","background = Color(0xFF0D1524),"),
("surface = DarkSurface,","surface = Color(0xFF192439),"),
("surfaceVariant = DarkSurfaceVariant,","surfaceVariant = Color(0xFF293752),"),
("primary = ElectricBlue40,","primary = Color(0xFF386DE0),"),
("primaryContainer = Color(0xFFDBEAFE),","primaryContainer = Color(0xFFDCE9FF),"),
("secondaryContainer = Color(0xFFE0E7FF),","secondaryContainer = Color(0xFFE6EDFF),"),
("background = LightBackground,","background = Color(0xFFF5F7FC),"),
("surface = LightSurface,","surface = Color(0xFFFEFEFF),"),
("surfaceVariant = LightSurfaceVariant,","surfaceVariant = Color(0xFFE9EFF9),")]:
    s=replace(s,a,b)
s=replace(s,"@Composable\nfun MyApplicationTheme(","private val SoftShapes = Shapes(\n    extraSmall = RoundedCornerShape(12.dp),\n    small = RoundedCornerShape(16.dp),\n    medium = RoundedCornerShape(22.dp),\n    large = RoundedCornerShape(28.dp),\n    extraLarge = RoundedCornerShape(34.dp)\n)\n\n@Composable\nfun MyApplicationTheme(")
s=replace(s,"        colorScheme = colorScheme,\n        typography = Typography,","        colorScheme = colorScheme,\n        shapes = SoftShapes,\n        typography = Typography,")
p.write_text(s)
p=base/"MainScreen.kt";s=p.read_text()
s=replace(s,"import androidx.compose.animation.AnimatedVisibility","import androidx.compose.animation.AnimatedContent\nimport androidx.compose.animation.fadeIn\nimport androidx.compose.animation.fadeOut\nimport androidx.compose.animation.togetherWith\nimport androidx.compose.animation.AnimatedVisibility")
s=replace(s,'NavigationBar(modifier = Modifier.testTag("main_navigation_bar")) {','NavigationBar(\n                modifier = Modifier.clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).testTag("main_navigation_bar"),\n                containerColor = MaterialTheme.colorScheme.surface,\n                tonalElevation = 4.dp\n            ) {')
s=replace(s,"            when (selectedTab) {\n                TAB_TRANSLATE -> TranslateTab(","            AnimatedContent(\n                targetState = selectedTab,\n                transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(120)) },\n                label = \"页面柔和切换\"\n            ) { currentTab ->\n                when (currentTab) {\n                TAB_TRANSLATE -> TranslateTab(")
s=replace(s,"                else -> SettingsScreen(viewModel = viewModel, onOpenModels = { selectedTab = TAB_MODELS })\n            }","                else -> SettingsScreen(viewModel = viewModel, onOpenModels = { selectedTab = TAB_MODELS })\n                }\n            }")
for rel in ["MainScreen.kt","SettingsScreen.kt","ModelManagementScreen.kt","components/LanguageSelectorRow.kt","components/HistoryBottomSheet.kt","components/SubtitleOverlay.kt"]:
    p=base/rel
    s=p.read_text()
    for a,b in [(10,16),(12,18),(14,22),(16,24),(18,26),(20,28)]:
        s=s.replace(f"RoundedCornerShape({a}.dp)",f"RoundedCornerShape({b}.dp)")
    p.write_text(s)
p=root/"app/build.gradle.kts";s=p.read_text()
s=replace(s,"versionCode = 10006","versionCode = 10007")
s=replace(s,'versionName = "1.3.0-cn2"','versionName = "1.3.0-cn3"')
p.write_text(s)
print("cn3 样式补丁完成：统一圆角、层次配色、底部导航柔和圆角、页面切换动画")
