# Git SSH → HTTPS PAT Migrator

A lightweight Windows GUI tool to batch-migrate Azure DevOps git remote origins from SSH (or plain HTTPS) to **HTTPS + Personal Access Token** across all repos in a folder — no more expired SSH keys.

## Download

**[⬇ Download GitPATMigrator.exe](https://github.com/leotrinh/azure-pat-migrator/blob/master/dist/GitPATMigrator.exe)**

> Windows 64-bit. No installation required — just run the exe.

---

## How it works

Recursively scans a root folder for `.git` repos and rewrites each `origin` remote:

| Before | After |
|---|---|
| `git@ssh.dev.azure.com:v3/leo/myproject/myrepo` | `https://leo:<PAT>@dev.azure.com/leo/myproject/_git/myrepo` |
| `https://leo@dev.azure.com/leo/myproject/_git/myrepo` | `https://leo:<PAT>@dev.azure.com/leo/myproject/_git/myrepo` |

After rewriting, each repo is verified with `git ls-remote` to confirm the PAT works.
Repos that already have a PAT embedded are skipped (idempotent — safe to re-run).

---

## Usage

| Field | Example | Notes |
|---|---|---|
| **Root Folder** | `D:\DevSpaces\AGSAP` | Browse or type path — scans all sub-repos recursively |
| **Azure Org** | `leo` | Optional. Filter to migrate only repos under this org name. Leave blank to migrate all orgs. |
| **PAT Token** | `your-pat-here` | Generate at `dev.azure.com → User Settings → Personal Access Tokens` |

1. Select **Root Folder**
2. Enter **Azure Org** (recommended — prevents accidentally migrating repos from other orgs)
3. Paste your **PAT Token**
4. Click **Start Migration**

All fields are validated before migration starts.

---

## Screenshots

**Migration:**

![Migration run](docs/static/screen.png)

---

## URL formats supported

- SSH: `git@ssh.dev.azure.com:v3/{org}/{project}/{repo}`
- HTTPS without PAT: `https://{org}@dev.azure.com/{org}/{project}/_git/{repo}`
- HTTPS without user: `https://dev.azure.com/{org}/{project}/_git/{repo}`
- Already has PAT → skipped

Non-Azure repos (GitHub, GitLab, etc.) are skipped with `[unrecognized URL]`.

---

## Build from source

```bash
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name GitPATMigrator git-pat-migrator.py
# Output: dist/GitPATMigrator.exe
```

Requires Python 3.10+ (uses `str | None` union syntax).

---

*by Leo · [github.com/leotrinh](https://github.com/leotrinh) ♥ with Love*
