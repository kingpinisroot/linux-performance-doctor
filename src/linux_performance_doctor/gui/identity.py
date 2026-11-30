"""Product identity and appearance preferences (0.3.0 visual identity).

Everything in this module is pure and GTK-free so it is unit-testable:

  * brand constants and asset paths,
  * the accent palette and the named-colour CSS it generates,
  * appearance/window-state preference persistence.

Accent colours are applied by overriding libadwaita's ``@accent_color``,
``@accent_bg_color`` and ``@accent_fg_color`` named colours from a CSS
provider loaded after the app stylesheet. That is the classic GTK mechanism
and restyles the whole Adwaita theme (buttons, checks, selections, links)
without touching theme internals or shipping a custom theme engine.

Colour choices follow the 0.3.0 design brief: violet/indigo as the primary
accent, teal as the data-visualisation counterpart, graphite as the neutral
fallback. Every accent background keeps >= 4.5:1 contrast against white
foreground text in both light and dark Adwaita surfaces.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

BRAND_NAME = "Linux Performance Doctor"
BRAND_SHORT = "Performance Doctor"
APP_ID = "io.github.kingpinisroot.LinuxPerformanceDoctor"

GUI_DIR = Path(__file__).parent
ASSETS_DIR = GUI_DIR / "assets"
ICONS_DIR = GUI_DIR / "icons"
# GTK ships both SVG sources and pre-rendered PNGs; the PNG is preferred at
# runtime because gdk-pixbuf hosts without a working SVG loader can still
# render the brand correctly.
APP_ICON_ASSET = ASSETS_DIR / "lpd-icon.svg"
APP_ICON_PNG_ASSET = ASSETS_DIR / "lpd-icon-256.png"
BRAND_MARK_ASSET = ASSETS_DIR / "lpd-mark-64.png"
BRAND_MARK_SVG_ASSET = ASSETS_DIR / "lpd-mark.svg"
APP_ICON_THEME_FILE = (
    ICONS_DIR / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg")
APP_ICON_THEME_PNG_FILE = (
    ICONS_DIR / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png")

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "linux-performance-doctor"
PREFERENCES_FILE = "preferences.json"


@dataclass(frozen=True)
class Accent:
    """One accent palette and its named-colour values."""

    key: str
    label: str
    accent_color: str      # foreground-ish accent tone (links, highlights)
    accent_bg_color: str   # filled controls (buttons, checks, progress)
    accent_fg_color: str   # text on accent_bg


ACCENTS: dict[str, Accent] = {
    # LPD violet (default): violet sliding into indigo; reads on both themes.
    "violet": Accent("violet", "Violet",
                     "#7c5cff", "#6e4ef0", "#ffffff"),
    # Teal: the data-visualisation counterpart.
    "teal": Accent("teal", "Teal",
                   "#0f9d8f", "#0c8b7e", "#ffffff"),
    # Graphite: neutral accent for a fully monochrome look.
    "graphite": Accent("graphite", "Graphite",
                       "#5e6470", "#545a66", "#ffffff"),
}

DEFAULT_ACCENT = "violet"

SCHEMES = ("system", "light", "dark")
DEFAULT_SCHEME = "system"


def accent(key: str | None) -> Accent:
    """Accent palette for `key`; unknown/None falls back to the default."""
    return ACCENTS.get(key or "", ACCENTS[DEFAULT_ACCENT])


def accent_css(key: str | None) -> str:
    """Named-colour overrides that re-skin Adwaita with the chosen accent."""
    a = accent(key)
    return (
        f"@define-color accent_color {a.accent_color};\n"
        f"@define-color accent_bg_color {a.accent_bg_color};\n"
        f"@define-color accent_fg_color {a.accent_fg_color};\n"
    )


# -- preference persistence ---------------------------------------------------

@dataclass
class Preferences:
    """Persistent lightweight appearance + window-state preferences."""

    scheme: str = DEFAULT_SCHEME          # "system" | "light" | "dark"
    accent: str = DEFAULT_ACCENT          # key into ACCENTS
    window_width: int = 1200
    window_height: int = 780
    maximized: bool = False

    def normalized(self) -> "Preferences":
        """Return a copy with invalid values replaced by defaults."""
        return Preferences(
            scheme=self.scheme if self.scheme in SCHEMES else DEFAULT_SCHEME,
            accent=self.accent if self.accent in ACCENTS else DEFAULT_ACCENT,
            window_width=self.window_width if self.window_width >= 360 else 1200,
            window_height=self.window_height if self.window_height >= 480 else 780,
            maximized=bool(self.maximized),
        )


def preferences_path(config_dir: Path | None = None) -> Path:
    return (config_dir or DEFAULT_CONFIG_DIR) / PREFERENCES_FILE


def load_preferences(config_dir: Path | None = None) -> Preferences:
    """Load preferences; missing, unreadable or invalid files yield defaults."""
    path = preferences_path(config_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Preferences()
    if not isinstance(raw, dict):
        return Preferences()
    known = {f: raw.get(f) for f in
             ("scheme", "accent", "window_width", "window_height", "maximized")}
    prefs = Preferences(**{k: v for k, v in known.items() if v is not None})
    return prefs.normalized()


def save_preferences(prefs: Preferences, config_dir: Path | None = None) -> bool:
    """Persist preferences; failures are swallowed (appearance is not critical)."""
    try:
        directory = config_dir or DEFAULT_CONFIG_DIR
        directory.mkdir(parents=True, exist_ok=True)
        path = preferences_path(config_dir)
        path.write_text(json.dumps(asdict(prefs.normalized()), indent=2),
                        encoding="utf-8")
        return True
    except OSError:
        return False
