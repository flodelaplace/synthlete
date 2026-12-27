"""Write the table of docs/settings.md from the code, so that both always agree."""
from pathlib import Path

from synthlete.ui.describe import CHOICES, GROUPS, NOT_FOR, SETTINGS

lines, shown = [], set()
for sport, settings in SETTINGS.items():
    lines += [f"<details><summary><b>All the settings: {sport}</b></summary>", "", "| Setting | Range | What it does |", "|---|---|---|"]
    for group, title in GROUPS.items():
        rows = [f"| `{group}.{k}` | {v[2]:g} to {v[3]:g} {v[1]} | {v[0]}{'. ' + v[5] if v[5] else ''} |" for (g, k), v in settings.items() if g == group]
        rows += [f"| `{group}.{k}` | {', '.join(str(x).lower() for x in v[1])} | {v[0]} |" for (g, k), v in CHOICES.items() if g == group and (g, k) not in NOT_FOR[sport]]
        lines += [f"| **{title}** | | |", *rows] if rows else []
    lines += ["", "</details>", ""]
path = Path(__file__).parents[1] / "docs/settings.md"
text = path.read_text(encoding="utf-8")
a, b = text.index("<!-- settings -->"), text.index("<!-- /settings -->")
path.write_text(text[:a] + "<!-- settings -->\n" + "\n".join(lines) + text[b:], encoding="utf-8")
print({k: len(v) for k, v in SETTINGS.items()}, "settings,", len(CHOICES), "choices")
