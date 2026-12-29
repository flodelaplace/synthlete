"""The documentation points to things that exist."""

import re
from pathlib import Path

import pytest

from synthlete import params
from synthlete.ui.describe import CHOICES, SETTINGS

ROOT = Path(__file__).parents[1]
PAGES = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "benchmark" / "README.md", *sorted((ROOT / "docs").glob("*.md"))]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_links_and_pictures_exist(page):
    for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
        if link.startswith("http"):
            continue
        name, _, title = link.partition("#")
        target = page.parent / name if name else page
        assert target.exists(), link
        if title:
            titles = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
            assert title in [re.sub(r"[^a-z0-9 -]", "", t.lower()).replace(" ", "-") for t in titles], link


def test_commands_use_real_names():
    known = {f"{g}.{k}" for rows in SETTINGS.values() for g, k in rows} | {f"{g}.{k}" for g, k in CHOICES}
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for name in re.findall(r"synthlete (?:generate|photo) (\w+)(?= )", text):
            assert name in params.sports() or name == "my_settings", (page.name, name)
        for setting in re.findall(r"--sweep ([\w.]+)=", text):
            assert setting in known, (page.name, setting)


def test_every_setting_is_in_the_table():
    text = (ROOT / "docs" / "settings.md").read_text(encoding="utf-8")
    for rows in (*SETTINGS.values(), CHOICES):
        assert all(f"`{g}.{k}`" in text for g, k in rows)
