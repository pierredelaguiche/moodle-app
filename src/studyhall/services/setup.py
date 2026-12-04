
from __future__ import annotations

import os
from pathlib import Path

from .. import config
from ..llm import providers
from ..moodle import auth
from ..moodle import site as sites
from ..moodle.client import Moodle


class Setup:
    KEY_FILE = ".llm_key"
    TOKEN_FILE = ".claude_token"

    def __init__(self, ctx, lock):
        self.x, self.lock = ctx, lock
        self._pending = None
        self._env_token = bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"))
        self._load_claude_token()

    def _load_claude_token(self):

        f = self.x.settings.home / self.TOKEN_FILE
        if not self._env_token and f.is_file():
            os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = f.read_text(encoding="utf-8").strip()

    def _has_token(self):
        s = self.x.settings
        return bool(os.environ.get("MOODLE_TOKEN")) or s.token_path.is_file()

    def status(self):
        s = self.x.settings
        site, root_ok = bool(s.site_url), bool(s.dest_root and Path(s.dest_root).is_dir())
        key = providers._read_key(s.llm, s.home, ("ANTHROPIC_API_KEY", "LLM_API_KEY"))
        return {"site_url": s.site_url, "dest_root": str(s.dest_root or ""), "root_ok": root_ok, "site": site, "token": self._has_token(),
                "connected": self.x.moodle is not None, "claude_login": bool(providers.find_claude_cli()), "api_key": bool(key), "claude_token": bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")),
                "provider": s.llm.get("provider") or "auto", "site_example": sites.example(), "desktop": os.environ.get("STUDYHALL_DESKTOP") == "1",
                "universities": sorted(({"name": k["name"], "url": k["url"], "country": k.get("country", "")} for k in sites.KNOWN), key=lambda k: k["name"]),
                "pending": bool(self._pending), "site_name": sites.NAMES.get(s.site_url, ""), "complete": site and root_ok and self._has_token(), "home": str(s.home),
                "root_suggest": str(Path.home() / "Documents" / "Studyhall")}

    def _live(self):
        s = self.x.settings
        self.x.site_url = s.site_url
        if s.site_url and self._has_token():
            try:
                self.x.moodle = Moodle(s.site_url, config.read_token(s))
            except config.ConfigError:
                pass

    def resolve_site(self, text):
        try:
            return sites.find(text, self.x.settings.site_aliases)
        except sites.SiteError as e:
            raise ValueError(str(e))

    def save_places(self, site_url=None, dest_root=None, create=False):
        changes, found = {}, None
        if create and dest_root and str(dest_root).strip():
            target = Path(str(dest_root).strip()).expanduser()
            if not target.is_absolute():
                raise ValueError("Give the full path of the folder to create.")
            try:
                target.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise ValueError(f"Could not create that folder: {e.strerror or e}")
            dest_root = str(target)
        if site_url is not None:
            found = self.resolve_site(site_url) if site_url.strip() else None
            changes["site_url"] = found["url"] if found else ""
        if dest_root is not None:
            changes["dest_root"] = dest_root
        if changes:
            config.update(self.x.settings, changes)
            self._live()
        out = self.status()
        if found:
            out.update(site_name=found["name"], site_note=found["note"])
        return out

    def begin(self):

        base = self.x.settings.require_site()
        url, passport = auth.begin(base)
        self._pending = (base, passport)
        return {"url": url}

    def finish(self, pasted):
        if not self._pending:
            raise ValueError("Press 'Sign in to Moodle' first, then paste the address Moodle sends you to.")
        base, passport = self._pending
        try:
            token, _ = auth.parse(base, passport, pasted or "")
        except auth.HandshakeError as e:
            raise ValueError(str(e))
        m = Moodle(base, token)
        try:
            info = m.call("core_webservice_get_site_info")
        except Exception as e:
            raise ValueError(f"Moodle did not accept that token: {e}")
        config.save_token(self.x.settings, token)
        self.x.moodle = m
        self._pending = None
        return {**self.status(), "user": (info or {}).get("fullname", "")}

    def save_api_key(self, key):
        key = (key or "").strip()
        if len(key) < 20 or any(c.isspace() for c in key):
            raise ValueError("That does not look like an API key.")
        config.write_private(self.x.settings.home / self.KEY_FILE, key + "\n")
        config.update(self.x.settings, {"llm.provider": "claude"})
        return self.status()

    def remove_api_key(self):
        p = self.x.settings.home / self.KEY_FILE
        if p.exists():
            p.unlink()
        config.update(self.x.settings, {"llm.provider": ""})
        return self.status()

    def save_claude_token(self, token):

        token = (token or "").strip()
        if len(token) < 20 or any(c.isspace() for c in token):
            raise ValueError("That does not look like a Claude token (run `claude setup-token` on your computer).")
        if self._env_token:
            raise ValueError("CLAUDE_CODE_OAUTH_TOKEN is set in the environment (.env); change it there.")
        config.write_private(self.x.settings.home / self.TOKEN_FILE, token + "\n")
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return self.status()

    def remove_claude_token(self):
        p = self.x.settings.home / self.TOKEN_FILE
        if p.exists():
            p.unlink()
        if not self._env_token:
            os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        return self.status()
