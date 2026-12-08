"""Interface de configuration : fenêtres Zenity (GTK), avec repli en terminal."""
from __future__ import annotations

import getpass
import os
import shutil
import subprocess
from typing import List, Optional


class TerminalUI:
    def ask_text(self, title: str, prompt: str, default: str = "", secret: bool = False) -> Optional[str]:
        try:
            if secret:
                value = getpass.getpass(f"{prompt} : ")
            else:
                value = input(f"{prompt} [{default}] : " if default else f"{prompt} : ")
        except (EOFError, KeyboardInterrupt):
            return None
        return value.strip() or default or None

    def ask_folder(self, title: str, prompt: str) -> Optional[str]:
        return self.ask_text(title, prompt)

    def ask_choice(self, title: str, prompt: str, options: List[str]) -> Optional[str]:
        print(prompt)
        for i, opt in enumerate(options, 1):
            print(f"  {i}. {opt}")
        try:
            raw = input("Votre choix (numéro) : ").strip()
            return options[int(raw) - 1]
        except (EOFError, KeyboardInterrupt, ValueError, IndexError):
            return None

    def info(self, title: str, message: str) -> None:
        print(message)

    def error(self, title: str, message: str) -> None:
        print(f"Erreur : {message}")


class ZenityUI(TerminalUI):
    def _run(self, args: List[str]) -> Optional[str]:
        result = subprocess.run(["zenity", "--no-markup", *args], capture_output=True, text=True)
        if result.returncode != 0:
            return None
        return result.stdout.strip()

    def ask_text(self, title, prompt, default="", secret=False):
        args = ["--entry", "--title", title, "--text", prompt, "--entry-text", default, "--width", "460"]
        if secret:
            args.append("--hide-text")
        return self._run(args) or None

    def ask_folder(self, title, prompt):
        return self._run(["--file-selection", "--directory", "--title", f"{title} — {prompt}"]) or None

    def ask_choice(self, title, prompt, options):
        args = ["--list", "--title", title, "--text", prompt, "--column", "Choix",
                "--width", "460", "--height", "360", *options]
        return self._run(args) or None

    def info(self, title, message):
        self._run(["--info", "--title", title, "--text", message, "--width", "420"])

    def error(self, title, message):
        self._run(["--error", "--title", title, "--text", message, "--width", "420"])


def zenity_available() -> bool:
    return bool(shutil.which("zenity") and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))


def get_ui(force_terminal: bool = False) -> TerminalUI:
    return TerminalUI() if force_terminal or not zenity_available() else ZenityUI()
