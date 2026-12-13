"""Personal skills and their adoption into the harness — only when the human says so.

* Skills are made at **user level** (``~/.claude/skills/<name>/``), e.g. with ``/new-skill``.
  They work in every repo for that person, but are not part of the harness.
* ``/adopt-skill <name>`` is typed by the human; the prompt hook issues a one-time token and
  ``harness.py adopt-skill`` consumes it, validates the skill and copies it to the harness
  (``.claude/skills/<name>/``), where it is shared through git.
"""
from __future__ import annotations

import filecmp
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import HarnessConfig
from .model import HarnessError
from .signoff_tokens import SignoffTokenStore


class SkillName:
    """Value object: a kebab-case skill name."""

    PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def __init__(self, value: str) -> None:
        if not self.PATTERN.match(value or "") or len(value) > 64:
            raise HarnessError(f"Invalid skill name '{value}'. Use kebab-case, at most 64 characters.")
        self.value = value

    @property
    def token_key(self) -> str:
        return f"skill:{self.value}"

    def __str__(self) -> str:
        return self.value


class Frontmatter:
    """Reads the front matter of a SKILL.md (flat ``key: value`` lines between ``---``)."""

    def __init__(self, text: str) -> None:
        self.fields = {}
        self.present = False
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return
        for line in lines[1:]:
            if line.strip() == "---":
                self.present = True
                return
            key, sep, value = line.partition(":")
            if sep and not line.startswith((" ", "\t")):
                self.fields[key.strip()] = value.strip()

    def get(self, key: str) -> Optional[str]:
        return self.fields.get(key) or None


@dataclass
class Skill:
    name: str
    folder: Path

    @property
    def skill_md(self) -> Path:
        return self.folder / "SKILL.md"


class SkillLibrary:
    """Personal skills (``~/.claude/skills``) and harness skills (``.claude/skills``)."""

    def __init__(self, config: HarnessConfig, personal_dir: Path) -> None:
        self._config = config
        self._personal_dir = personal_dir

    @property
    def personal_dir(self) -> Path:
        return self._personal_dir

    @property
    def harness_dir(self) -> Path:
        return self._config.root / ".claude" / "skills"

    # ---- queries ----------------------------------------------------------------
    def personal_skills(self) -> list:
        if not self._personal_dir.is_dir():
            return []
        return [Skill(p.name, p) for p in sorted(self._personal_dir.iterdir())
                if p.is_dir() and (p / "SKILL.md").exists() and not p.name.startswith(".")]

    def personal(self, name: str) -> Skill:
        valid = str(SkillName(name))
        skill = Skill(valid, self._personal_dir / valid)
        if not skill.skill_md.exists():
            known = ", ".join(s.name for s in self.personal_skills()) or "none"
            raise HarnessError(
                f"No personal skill '{valid}' in {self._personal_dir}. Personal skills: {known}.")
        return skill

    def in_harness(self, name: str) -> bool:
        return (self.harness_dir / name / "SKILL.md").exists()

    def relation(self, skill: Skill) -> str:
        """'personal only' | 'same as harness' | 'differs from harness'."""
        target = self.harness_dir / skill.name
        if not self.in_harness(skill.name):
            return "personal only"
        return "same as harness" if self._same_tree(skill.folder, target) else "differs from harness"

    def problems(self, skill: Skill) -> list:
        """Everything that keeps a skill from being adopted."""
        meta = Frontmatter(skill.skill_md.read_text(errors="replace"))
        found = []
        if not meta.present:
            found.append("SKILL.md has no front matter block (--- … ---)")
        if meta.get("name") not in (None, skill.name):
            found.append(f"front matter `name` must be '{skill.name}' (is '{meta.get('name')}')")
        if not meta.get("description"):
            found.append("front matter `description` is missing — it is how Claude finds the skill")
        return found

    # ---- commands ---------------------------------------------------------------
    def copy_into_harness(self, skill: Skill) -> bool:
        """Copy the personal skill folder into the harness. Returns True if it replaced one."""
        target = self.harness_dir / skill.name
        replaced = target.exists()
        if replaced:
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(skill.folder, target, ignore=shutil.ignore_patterns(".*", "__pycache__"))
        return replaced

    def remove_personal(self, skill: Skill) -> None:
        shutil.rmtree(skill.folder)

    @staticmethod
    def _same_tree(left: Path, right: Path) -> bool:
        compare = filecmp.dircmp(left, right, ignore=[".DS_Store", "__pycache__"])
        if compare.left_only or compare.right_only or compare.funny_files:
            return False
        _, mismatch, errors = filecmp.cmpfiles(left, right, compare.common_files, shallow=False)
        if mismatch or errors:
            return False
        return all(SkillLibrary._same_tree(left / d, right / d) for d in compare.common_dirs)


class SkillAdoption:
    """Copies a personal skill into the harness — only with a token the human's command issued."""

    def __init__(self, library: SkillLibrary, tokens: SignoffTokenStore) -> None:
        self._library = library
        self._tokens = tokens

    def check(self, name: str) -> Skill:
        skill = self._library.personal(name)
        problems = self._library.problems(skill)
        if problems:
            raise HarnessError(f"Personal skill '{skill.name}' cannot be adopted: " + "; ".join(problems) + ".")
        return skill

    def adopt(self, name: str, remove_personal: bool = False) -> tuple:
        """Returns (name, replaced_existing_harness_skill, adopted_by)."""
        skill = self.check(name)
        try:
            token = self._tokens.consume(SkillName(skill.name).token_key, None)
        except HarnessError:
            raise HarnessError(
                f"No human adoption token for skill '{skill.name}'. A skill enters the harness only when "
                f"the human types `/adopt-skill {skill.name}` (tokens expire after 2h)."
            ) from None
        replaced = self._library.copy_into_harness(skill)
        if remove_personal:
            self._library.remove_personal(skill)
        return skill.name, replaced, token.by
