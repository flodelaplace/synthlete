"""Write the table of settings in the README from the code, so that both always agree."""
from pathlib import Path

from synthlete.ui.describe import CHOICES, CYCLING, GROUPS

lines = ["<details><summary><b>All the settings</b></summary>", "", "| Setting | Range | What it does |", "|---|---|---|"]
for group, title in GROUPS.items():
    lines.append(f"| **{title}** | | |")
    lines += [f"| `{group}.{k}` | {v[2]:g} to {v[3]:g} {v[1]} | {v[0]}{'. ' + v[5] if v[5] else ''} |" for (g, k), v in CYCLING.items() if g == group]
    lines += [f"| `{group}.{k}` | {', '.join(str(x).lower() for x in v[1])} | {v[0]} |" for (g, k), v in CHOICES.items() if g == group]
path = Path(__file__).parents[1] / "README.md"
text = path.read_text(encoding="utf-8")
a, b = text.index("<!-- settings -->"), text.index("<!-- /settings -->")
path.write_text(text[:a] + "<!-- settings -->\n" + "\n".join(lines) + "\n\n</details>\n" + text[b:], encoding="utf-8")
print(len(CYCLING) + len(CHOICES), "settings")
