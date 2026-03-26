"""
Git SSH → HTTPS PAT Migrator
Converts Azure DevOps remote origins to HTTPS+PAT across all git repos in a folder.
Handles: SSH URLs, HTTPS without PAT, HTTPS with stale/missing PAT.
"""
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, ttk

# Hide console windows for subprocess calls on Windows
_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

# git@ssh.dev.azure.com:v3/{org}/{project}/{repo}
_SSH = re.compile(r"^git@ssh\.dev\.azure\.com:v3/([^/]+)/([^/]+)/([^/]+?)(?:\.git)?$")

# https://org:token@dev.azure.com/... — already has PAT embedded
_HTTPS_WITH_PAT = re.compile(r"^https://[^:@/]+:[^@/]+@dev\.azure\.com/")

# https://org@dev.azure.com/{org}/{project}/_git/{repo}
_HTTPS_USER_NO_PAT = re.compile(r"^https://([^:@/]+)@(dev\.azure\.com/.+)$")

# https://dev.azure.com/{org}/{project}/_git/{repo}  (no user prefix)
_HTTPS_NO_USER = re.compile(r"^https://dev\.azure\.com/([^/]+)/(.+)$")

# Extract org from any Azure DevOps URL (SSH / HTTPS variants)
_ORG_FROM_URL = re.compile(
    r"^(?:git@ssh\.dev\.azure\.com:v3/([^/]+)"
    r"|https://([^:@/]+)(?::[^@/]*)?@dev\.azure\.com"
    r"|https://dev\.azure\.com/([^/]+))"
)


def convert_to_pat_url(url: str, pat: str) -> tuple[str | None, str]:
    """
    Convert any Azure DevOps remote URL to HTTPS+PAT format.
    Returns (new_url, reason) where new_url is None when no change needed.
    reason: 'ssh' | 'https_no_pat' | 'already_pat' | 'unknown'
    """
    # Already has PAT — skip
    if _HTTPS_WITH_PAT.match(url):
        return None, "already_pat"

    # SSH format
    m = _SSH.match(url)
    if m:
        org, project, repo = m.groups()
        return f"https://{org}:{pat}@dev.azure.com/{org}/{project}/_git/{repo}", "ssh"

    # HTTPS with user but no PAT: https://org@dev.azure.com/...
    m = _HTTPS_USER_NO_PAT.match(url)
    if m:
        user, rest = m.groups()
        return f"https://{user}:{pat}@{rest}", "https_no_pat"

    # HTTPS with no user at all: https://dev.azure.com/{org}/...
    m = _HTTPS_NO_USER.match(url)
    if m:
        org, rest = m.groups()
        return f"https://{org}:{pat}@dev.azure.com/{org}/{rest}", "https_no_pat"

    return None, "unknown"


def get_url_org(url: str) -> str | None:
    """Extract Azure DevOps organisation name from any remote URL."""
    m = _ORG_FROM_URL.match(url)
    if m:
        return m.group(1) or m.group(2) or m.group(3)
    return None


def find_git_repos(root: str) -> list[str]:
    """Recursively find all git repo root directories under root."""
    repos = []
    for dirpath, dirnames, _ in os.walk(root):
        if ".git" in dirnames:
            repos.append(dirpath)
            dirnames.remove(".git")  # don't recurse into .git
    return repos


def get_remote_url(repo_path: str) -> str | None:
    """Get current origin remote URL, returns None if not found."""
    result = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=repo_path, capture_output=True, text=True,
        creationflags=_SUBPROCESS_FLAGS,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def set_remote_url(repo_path: str, new_url: str) -> bool:
    """Set origin remote URL. Returns True on success."""
    result = subprocess.run(
        ["git", "remote", "set-url", "origin", new_url],
        cwd=repo_path, capture_output=True, text=True,
        creationflags=_SUBPROCESS_FLAGS,
    )
    return result.returncode == 0


def verify_remote(repo_path: str) -> bool:
    """Verify remote connectivity via git ls-remote."""
    result = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--heads", "origin"],
        cwd=repo_path, capture_output=True, text=True, timeout=15,
        creationflags=_SUBPROCESS_FLAGS,
    )
    return result.returncode == 0


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Git SSH → HTTPS PAT Migrator")
        self.resizable(True, True)
        self.minsize(640, 480)
        self._build_ui()
        self._running = False

    def _build_ui(self):
        pad = {"padx": 10, "pady": 5}

        # --- Root folder row ---
        folder_frame = tk.Frame(self)
        folder_frame.pack(fill=tk.X, **pad)
        tk.Label(folder_frame, text="Root Folder:", width=11, anchor="w").pack(side=tk.LEFT)
        self.folder_var = tk.StringVar()
        tk.Entry(folder_frame, textvariable=self.folder_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        tk.Button(folder_frame, text="Browse", command=self._browse).pack(side=tk.LEFT)

        # --- Azure Org row ---
        org_frame = tk.Frame(self)
        org_frame.pack(fill=tk.X, **pad)
        tk.Label(org_frame, text="Azure Org:", width=11, anchor="w").pack(side=tk.LEFT)
        self.org_var = tk.StringVar()
        org_entry = tk.Entry(org_frame, textvariable=self.org_var)
        org_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        tk.Label(org_frame, text="(filter by org name — leave blank to migrate ALL orgs)", fg="#888888",
                 font=("Segoe UI", 8)).pack(side=tk.LEFT)

        # --- PAT row ---
        pat_frame = tk.Frame(self)
        pat_frame.pack(fill=tk.X, **pad)
        tk.Label(pat_frame, text="PAT Token:", width=11, anchor="w").pack(side=tk.LEFT)
        self.pat_var = tk.StringVar()
        self.pat_entry = tk.Entry(pat_frame, textvariable=self.pat_var, show="*")
        self.pat_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.show_btn = tk.Button(pat_frame, text="Show", width=6, command=self._toggle_pat)
        self.show_btn.pack(side=tk.LEFT)

        # --- Buttons row ---
        btn_frame = tk.Frame(self)
        btn_frame.pack(fill=tk.X, **pad)
        self.start_btn = tk.Button(btn_frame, text="▶  Start Migration", command=self._start, bg="#0078d4", fg="white", padx=12)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(btn_frame, text="Clear Log", command=self._clear_log).pack(side=tk.LEFT)

        # --- Progress bar ---
        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill=tk.X, padx=10, pady=(0, 5))

        # --- Log output ---
        self.log = scrolledtext.ScrolledText(self, state=tk.DISABLED, font=("Consolas", 9), wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 5))
        # Tag colors
        self.log.tag_config("ok", foreground="#00aa00")
        self.log.tag_config("skip", foreground="#888888")
        self.log.tag_config("warn", foreground="#cc8800")
        self.log.tag_config("err", foreground="#cc0000")
        self.log.tag_config("info", foreground="#0078d4")
        self.log.tag_config("header", foreground="#333333", font=("Consolas", 9, "bold"))

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Ready")
        tk.Label(self, textvariable=self.status_var, anchor="w", relief=tk.SUNKEN).pack(fill=tk.X, padx=10, pady=(0, 2))

        # --- Footer ---
        footer = tk.Frame(self)
        footer.pack(fill=tk.X, padx=10, pady=(0, 6))
        tk.Label(footer, text="by Leo ", fg="#888888", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        link = tk.Label(footer, text="github.com/leotrinh", fg="#0078d4", font=("Segoe UI", 8), cursor="hand2")
        link.pack(side=tk.LEFT)
        link.bind("<Button-1>", lambda _: __import__("webbrowser").open("https://github.com/leotrinh"))
        tk.Label(footer, text=" ♥ with Love", fg="#888888", font=("Segoe UI", 8)).pack(side=tk.LEFT)

    # ------------------------------------------------------------------ helpers

    def _browse(self):
        folder = filedialog.askdirectory(title="Select root folder containing git repos")
        if folder:
            self.folder_var.set(folder)

    def _toggle_pat(self):
        if self.pat_entry.cget("show") == "*":
            self.pat_entry.config(show="")
            self.show_btn.config(text="Hide")
        else:
            self.pat_entry.config(show="*")
            self.show_btn.config(text="Show")

    def _log(self, msg: str, tag: str = ""):
        self.log.config(state=tk.NORMAL)
        self.log.insert(tk.END, msg + "\n", tag)
        self.log.see(tk.END)
        self.log.config(state=tk.DISABLED)

    def _clear_log(self):
        self.log.config(state=tk.NORMAL)
        self.log.delete("1.0", tk.END)
        self.log.config(state=tk.DISABLED)
        self.status_var.set("Ready")
        self.progress["value"] = 0

    def _set_status(self, text: str):
        self.status_var.set(text)

    # ------------------------------------------------------------------ migration

    def _start(self):
        root = self.folder_var.get().strip()
        pat = self.pat_var.get().strip()
        org_filter = self.org_var.get().strip()

        # --- Validate all fields before running ---
        errors = []
        if not root:
            errors.append("Root Folder is required.")
        elif not os.path.isdir(root):
            errors.append(f"Root Folder does not exist: {root}")
        if not pat:
            errors.append("PAT Token is required.")
        elif len(pat) < 10:
            errors.append("PAT Token looks too short — please check.")
        if org_filter and re.search(r"[\s/\\]", org_filter):
            errors.append("Azure Org must not contain spaces or slashes.")

        if errors:
            for msg in errors:
                self._log(f"VALIDATION ERROR: {msg}", "err")
            return

        self.start_btn.config(state=tk.DISABLED)
        self._running = True
        # Run in background thread to keep UI responsive
        threading.Thread(target=self._run_migration, args=(root, pat, org_filter), daemon=True).start()

    def _run_migration(self, root: str, pat: str, org_filter: str):
        self._log(f"Scanning: {root}", "info")
        if org_filter:
            self._log(f"Org filter: {org_filter} (only repos under this org will be migrated)", "info")
        repos = find_git_repos(root)
        total = len(repos)

        if total == 0:
            self._log("No git repositories found.", "warn")
            self.after(0, lambda: self.start_btn.config(state=tk.NORMAL))
            return

        self._log(f"Found {total} repositories.\n", "header")
        self.after(0, lambda: self.progress.config(maximum=total, value=0))

        converted = skipped = errors = 0

        for i, repo_path in enumerate(repos, 1):
            repo_name = os.path.basename(repo_path)
            prefix = f"[{i:>3}/{total}] {repo_name}"

            current_url = get_remote_url(repo_path)

            if current_url is None:
                self._log(f"{prefix} — WARN: no 'origin' remote", "warn")
                skipped += 1
            elif org_filter and get_url_org(current_url) != org_filter:
                # Skip repos that don't belong to the specified org
                url_org = get_url_org(current_url) or "unknown"
                self._log(f"{prefix} — SKIP: org mismatch ({url_org} ≠ {org_filter})", "skip")
                skipped += 1
            else:
                new_url, reason = convert_to_pat_url(current_url, pat)

                if reason == "already_pat":
                    self._log(f"{prefix} — SKIP: PAT already present", "skip")
                    skipped += 1
                elif reason == "unknown":
                    self._log(f"{prefix} — SKIP: unrecognized URL: {current_url[:60]}", "skip")
                    skipped += 1
                elif not set_remote_url(repo_path, new_url):
                    self._log(f"{prefix} — ERR: failed to set remote URL", "err")
                    errors += 1
                else:
                    # Verify connectivity
                    try:
                        ok = verify_remote(repo_path)
                    except subprocess.TimeoutExpired:
                        ok = False

                    tag = f"[{reason}]"
                    if ok:
                        self._log(f"{prefix} — OK ✓  {tag}", "ok")
                        converted += 1
                    else:
                        self._log(f"{prefix} — ERR: URL set but connection failed — check PAT/permissions  {tag}", "err")
                        errors += 1

            progress_val = i
            self.after(0, lambda v=progress_val: self.progress.config(value=v))
            self.after(0, lambda s=f"Processing {i}/{total}...": self._set_status(s))

        # Summary
        self._log(
            f"\nDone — Converted: {converted} | Skipped: {skipped} | Errors: {errors}",
            "header",
        )
        summary = f"Done: {total} repos | Converted: {converted} | Skipped: {skipped} | Errors: {errors}"
        self.after(0, lambda: self._set_status(summary))
        self.after(0, lambda: self.start_btn.config(state=tk.NORMAL))


if __name__ == "__main__":
    app = App()
    app.mainloop()
