"""Safe GitHub push helper. Uses the user's existing Git and GitHub CLI credentials."""
from __future__ import annotations
import os, re, shutil, subprocess
from pathlib import Path
from typing import Any

_SECRET_NAMES = {'.env', '.env.local', '.env.production', 'id_rsa', 'id_ed25519', 'credentials.json', 'firebase.json', 'service-account.json'}

def _run(args: list[str], cwd: Path, timeout: int = 90) -> str:
    p = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, shell=False)
    if p.returncode:
        msg = (p.stderr or p.stdout or 'Command failed').strip()
        raise RuntimeError(msg[-1600:])
    return (p.stdout or '').strip()

def push_folder(folder: str, visibility: str = 'private', commit_message: str = 'Update from SENTINEL') -> dict[str, Any]:
    raw = Path(os.path.expandvars(os.path.expanduser(folder))).resolve()
    if not raw.exists() or not raw.is_dir():
        raise ValueError('Choose an existing folder before pushing to GitHub.')
    if visibility not in {'private', 'public'}:
        raise ValueError('Repository visibility must be public or private.')
    git = shutil.which('git')
    gh = shutil.which('gh')
    if not git:
        raise RuntimeError('Git is not installed or not on PATH. Install Git for Windows first.')
    if not gh:
        raise RuntimeError('GitHub CLI (gh) is required. Install it and run `gh auth login` once.')
    auth = subprocess.run([gh, 'auth', 'status'], cwd=str(raw), capture_output=True, text=True, shell=False)
    if auth.returncode:
        raise RuntimeError('GitHub CLI is not authenticated. Run `gh auth login` in PowerShell, then retry.')

    _run([git, 'init'], raw)
    # Refuse to publish obvious local secrets even if a .gitignore is missing.
    suspicious = []
    for p in raw.rglob('*'):
        if not p.is_file() or '.git' in p.parts or any(x in {'node_modules','venv','.venv','__pycache__'} for x in p.parts):
            continue
        if p.name.lower() in _SECRET_NAMES or p.suffix.lower() in {'.pem', '.p12', '.pfx'}:
            suspicious.append(str(p.relative_to(raw)))
    if suspicious:
        raise RuntimeError('GitHub push blocked: possible secret files found: ' + ', '.join(suspicious[:12]) + '. Remove them from the folder (or move them outside the project) before pushing. .gitignore alone is not treated as proof that a secret is safe.')
    _run([git, 'add', '-A'], raw)
    staged = _run([git, 'status', '--porcelain'], raw)
    if not staged:
        return {'success': True, 'message': 'No changes to commit; checking the GitHub remote.', 'folder': str(raw)}
    # Commit identity must already be configured; do not invent a name/email.
    try:
        _run([git, 'commit', '-m', commit_message[:120]], raw)
    except RuntimeError as exc:
        if 'nothing to commit' not in str(exc).lower():
            raise
    remotes = _run([git, 'remote'], raw).splitlines()
    if not remotes:
        name = re.sub(r'[^A-Za-z0-9_.-]+', '-', raw.name).strip('-') or 'sentinel-project'
        visibility_flag = '--public' if visibility == 'public' else '--private'
        _run([gh, 'repo', 'create', name, visibility_flag, '--source', str(raw), '--remote', 'origin', '--push'], raw, timeout=180)
        remote_url = _run([git, 'remote', 'get-url', 'origin'], raw)
        return {'success': True, 'message': f'Created {visibility} GitHub repository and pushed the folder.', 'folder': str(raw), 'remote': remote_url}
    _run([git, 'push', '-u', 'origin', 'HEAD'], raw, timeout=180)
    remote_url = _run([git, 'remote', 'get-url', 'origin'], raw)
    return {'success': True, 'message': 'Committed and pushed changes to the configured GitHub remote.', 'folder': str(raw), 'remote': remote_url}


def create_blank_repository(name: str, visibility: str = "private") -> dict[str, Any]:
    """Create an empty GitHub repository using the authenticated gh CLI."""
    clean = name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", clean):
        raise ValueError("Repository name may contain only letters, numbers, dots, underscores, and hyphens.")
    if visibility not in {"private", "public"}:
        raise ValueError("Repository visibility must be private or public.")
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError("GitHub CLI (gh) is required. Install it and run `gh auth login`.")
    auth = subprocess.run([gh, "auth", "status"], capture_output=True, text=True, shell=False)
    if auth.returncode:
        raise RuntimeError("GitHub CLI is not authenticated. Run `gh auth login` first.")
    flag = "--public" if visibility == "public" else "--private"
    output = subprocess.run([gh, "repo", "create", clean, flag], capture_output=True, text=True, timeout=120, shell=False)
    if output.returncode:
        raise RuntimeError((output.stderr or output.stdout or "Repository creation failed.").strip()[-1200:])
    return {"success": True, "name": clean, "visibility": visibility, "url": (output.stdout or "").strip()}

def delete_repository(repository: str) -> dict[str, Any]:
    """Delete a remote repository. Caller MUST enforce explicit confirmation."""
    repo = repository.strip().removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Repository must be specified as OWNER/REPOSITORY.")
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError("GitHub CLI (gh) is required. Install it and run `gh auth login`.")
    auth = subprocess.run([gh, "auth", "status"], capture_output=True, text=True, shell=False)
    if auth.returncode:
        raise RuntimeError("GitHub CLI is not authenticated. Run `gh auth login` first.")
    output = subprocess.run([gh, "repo", "delete", repo, "--yes"], capture_output=True, text=True, timeout=120, shell=False)
    if output.returncode:
        raise RuntimeError((output.stderr or output.stdout or "Repository deletion failed.").strip()[-1200:])
    return {"success": True, "repository": repo, "message": f"Deleted GitHub repository {repo}."}
