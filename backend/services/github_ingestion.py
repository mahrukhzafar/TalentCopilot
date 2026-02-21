"""GitHub Repo Ingestion — fetch metadata, README, file tree, code extracts."""
import asyncio
import os
import re
import base64
import logging
import tempfile
from typing import Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..config import get_settings

logger = logging.getLogger(__name__)


def _parse_repo_url(repo_url: str) -> tuple[str, str]:
    """Extract owner/repo from a GitHub URL."""
    # Supports: https://github.com/owner/repo, github.com/owner/repo, owner/repo
    match = re.search(r"(?:github\.com/)?([^/\s]+)/([^/\s?#]+)", repo_url)
    if not match:
        raise ValueError(f"Invalid GitHub URL: {repo_url}")
    owner = match.group(1)
    repo = match.group(2).rstrip(".git")
    return owner, repo


def _get_headers(token: Optional[str] = None) -> dict:
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    return headers


class RateLimitError(Exception):
    """Raised when GitHub API rate limit is hit — should NOT be retried."""
    pass


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((httpx.ConnectError, httpx.ReadTimeout)),
)
async def _github_get(client: httpx.AsyncClient, url: str) -> dict | list | None:
    """GET a GitHub API endpoint with retry/backoff."""
    r = await client.get(url)
    if r.status_code == 404:
        return None
    if r.status_code == 403:
        remaining = r.headers.get("X-RateLimit-Remaining", "?")
        logger.warning(f"GitHub 403 for {url} (remaining: {remaining})")
        raise RateLimitError(f"Rate limit hit (remaining: {remaining}): {url}")
    r.raise_for_status()
    return r.json()


async def fetch_repo_metadata(client: httpx.AsyncClient, owner: str, repo: str) -> dict:
    """Fetch basic repo info."""
    data = await _github_get(client, f"https://api.github.com/repos/{owner}/{repo}")
    if not data:
        raise ValueError(f"Repository {owner}/{repo} not found")
    return {
        "name": data.get("name"),
        "full_name": data.get("full_name"),
        "description": data.get("description"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "language": data.get("language"),
        "topics": data.get("topics", []),
        "default_branch": data.get("default_branch", "main"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
    }


async def fetch_readme(client: httpx.AsyncClient, owner: str, repo: str) -> str:
    """Fetch README content."""
    data = await _github_get(client, f"https://api.github.com/repos/{owner}/{repo}/readme")
    if not data:
        return ""
    content = data.get("content", "")
    try:
        return base64.b64decode(content).decode("utf-8", errors="replace")
    except Exception:
        return ""


async def fetch_file_tree(client: httpx.AsyncClient, owner: str, repo: str, branch: str = "main", max_depth: int = 2) -> list[dict]:
    """Fetch top-level file/folder map (depth-limited)."""
    data = await _github_get(
        client,
        f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    )
    if not data or "tree" not in data:
        return []

    tree = []
    for item in data["tree"]:
        path = item.get("path", "")
        depth = path.count("/")
        if depth < max_depth:
            tree.append({
                "path": path,
                "type": item.get("type"),  # "blob" or "tree"
                "size": item.get("size"),
            })
    return tree


def detect_language_signals(file_tree: list[dict], metadata: dict) -> dict:
    """Detect languages/stack from file extensions and known config files."""
    ext_map = {}
    config_signals = []

    config_files = {
        "package.json": "Node.js",
        "requirements.txt": "Python",
        "Pipfile": "Python",
        "pyproject.toml": "Python",
        "Cargo.toml": "Rust",
        "go.mod": "Go",
        "pom.xml": "Java",
        "build.gradle": "Java/Kotlin",
        "Gemfile": "Ruby",
        "Dockerfile": "Docker",
        "docker-compose.yml": "Docker Compose",
        "tsconfig.json": "TypeScript",
        ".eslintrc.js": "JavaScript Lint",
        "next.config.js": "Next.js",
        "vite.config.ts": "Vite",
    }

    for item in file_tree:
        if item["type"] == "blob":
            path = item["path"]
            name = path.split("/")[-1]

            # Config file detection
            if name in config_files:
                config_signals.append(config_files[name])

            # Extension counting
            if "." in name:
                ext = name.rsplit(".", 1)[-1].lower()
                ext_map[ext] = ext_map.get(ext, 0) + 1

    return {
        "primary_language": metadata.get("language"),
        "detected_configs": config_signals,
        "extension_counts": dict(sorted(ext_map.items(), key=lambda x: -x[1])[:15]),
    }


async def fetch_key_files(client: httpx.AsyncClient, owner: str, repo: str, file_tree: list[dict], max_files: int = 5, max_size: int = 50000) -> list[dict]:
    """Fetch content of key files for retrieval context."""
    # Priority file patterns
    priority_patterns = [
        r"^README",
        r"^(app|main|index|server)\.(py|js|ts|go|rs)$",
        r"^src/(app|main|index)\.(py|js|ts)$",
        r"requirements\.txt$",
        r"package\.json$",
        r"pyproject\.toml$",
    ]

    # Score files by priority
    scored = []
    for item in file_tree:
        if item["type"] != "blob":
            continue
        path = item["path"]
        name = path.split("/")[-1]
        size = item.get("size", 0) or 0

        if size > max_size or size == 0:
            continue

        # Only text-like files
        if not any(name.endswith(ext) for ext in [".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb",
                                                    ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".cfg", ".ini"]):
            continue

        score = 0
        for i, pattern in enumerate(priority_patterns):
            if re.search(pattern, path, re.IGNORECASE):
                score = len(priority_patterns) - i
                break

        scored.append((score, size, path))

    # Sort by score (desc), then size (asc)
    scored.sort(key=lambda x: (-x[0], x[1]))
    selected = scored[:max_files]

    extracts = []
    for _, _, path in selected:
        try:
            data = await _github_get(client, f"https://api.github.com/repos/{owner}/{repo}/contents/{path}")
            if data and "content" in data:
                content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
                extracts.append({"path": path, "content": content[:10000]})
        except (RateLimitError, httpx.HTTPStatusError) as e:
            logger.warning(f"Skipping file {path}: {e}")
            continue
        except Exception as e:
            logger.warning(f"Error fetching {path}: {e}")
            continue

    return extracts


async def ingest_repo(repo_url: str) -> dict:
    """Full ingestion pipeline — returns all extracted data.
    
    Tries GitHub API first.  If rate-limited on the very first call
    (metadata), falls back to a shallow `git clone`.
    """
    settings = get_settings()
    owner, repo = _parse_repo_url(repo_url)
    headers = _get_headers(settings.GITHUB_TOKEN if settings.GITHUB_TOKEN else None)

    try:
        return await _ingest_via_api(repo_url, owner, repo, headers)
    except RateLimitError:
        logger.warning("GitHub API rate-limited — falling back to git clone")
        return await _ingest_via_git_clone(repo_url, owner, repo)


async def _ingest_via_api(repo_url: str, owner: str, repo: str, headers: dict) -> dict:
    """Primary path: use the GitHub REST API."""
    async with httpx.AsyncClient(headers=headers, timeout=30) as client:
        # Fetch metadata first — this is required
        metadata = await fetch_repo_metadata(client, owner, repo)
        branch = metadata.get("default_branch", "main")

        # Remaining fetches are best-effort (graceful on rate limits)
        readme = ""
        file_tree = []
        language_signals = {}
        code_extracts = []

        try:
            readme = await fetch_readme(client, owner, repo)
        except (RateLimitError, Exception) as e:
            logger.warning(f"Could not fetch README: {e}")

        try:
            file_tree = await fetch_file_tree(client, owner, repo, branch)
            language_signals = detect_language_signals(file_tree, metadata)
        except (RateLimitError, Exception) as e:
            logger.warning(f"Could not fetch file tree: {e}")

        try:
            code_extracts = await fetch_key_files(client, owner, repo, file_tree)
        except (RateLimitError, Exception) as e:
            logger.warning(f"Could not fetch code extracts: {e}")

    return {
        "repo_url": repo_url,
        "metadata": metadata,
        "readme": readme,
        "file_tree": file_tree,
        "language_signals": language_signals,
        "code_extracts": code_extracts,
    }


# ---------------------------------------------------------------------------
# Fallback: shallow git clone  (works even when API rate-limited)
# ---------------------------------------------------------------------------

_TEXT_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb",
    ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".cfg", ".ini",
    ".html", ".css", ".sh", ".bat", ".c", ".cpp", ".h", ".hpp",
}


async def _ingest_via_git_clone(repo_url: str, owner: str, repo: str) -> dict:
    """Fallback: shallow-clone the repo and read files from disk."""
    # Normalise URL
    if not repo_url.startswith("http"):
        clone_url = f"https://github.com/{owner}/{repo}.git"
    else:
        clone_url = repo_url.rstrip("/") + ".git" if not repo_url.endswith(".git") else repo_url

    with tempfile.TemporaryDirectory() as tmpdir:
        clone_path = os.path.join(tmpdir, repo)

        proc = await asyncio.create_subprocess_exec(
            "git", "clone", "--depth", "1", clone_url, clone_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"git clone failed: {stderr.decode(errors='replace')}")

        # ---- metadata (best-effort from local) ----
        metadata = {
            "name": repo,
            "full_name": f"{owner}/{repo}",
            "description": "",
            "stars": 0,
            "forks": 0,
            "language": None,
            "topics": [],
            "default_branch": "main",
            "created_at": None,
            "updated_at": None,
        }

        # ---- README ----
        readme = ""
        for name in ("README.md", "README.rst", "README.txt", "README"):
            rpath = os.path.join(clone_path, name)
            if os.path.isfile(rpath):
                with open(rpath, "r", encoding="utf-8", errors="replace") as f:
                    readme = f.read()
                break

        # ---- file tree (depth < 2) ----
        file_tree: list[dict] = []
        for root, dirs, files in os.walk(clone_path):
            dirs[:] = [d for d in dirs if d != ".git"]
            for fname in files:
                full = os.path.join(root, fname)
                rel = os.path.relpath(full, clone_path).replace("\\", "/")
                if rel.count("/") < 2:
                    file_tree.append({"path": rel, "type": "blob", "size": os.path.getsize(full)})
            for dname in dirs:
                full = os.path.join(root, dname)
                rel = os.path.relpath(full, clone_path).replace("\\", "/")
                if rel.count("/") < 2:
                    file_tree.append({"path": rel, "type": "tree", "size": 0})

        language_signals = detect_language_signals(file_tree, metadata)

        # Infer primary language from extension counts
        ext_counts = language_signals.get("extension_counts", {})
        lang_map = {"py": "Python", "js": "JavaScript", "ts": "TypeScript", "go": "Go",
                     "rs": "Rust", "java": "Java", "rb": "Ruby", "cpp": "C++", "c": "C"}
        if ext_counts:
            top_ext = max(ext_counts, key=ext_counts.get)
            metadata["language"] = lang_map.get(top_ext, top_ext)

        # ---- key file extracts ----
        code_extracts: list[dict] = []
        priority_patterns = [
            r"^README", r"^(app|main|index|server)\.", r"^src/(app|main|index)\.",
            r"requirements\.txt$", r"package\.json$", r"pyproject\.toml$",
        ]
        scored = []
        for item in file_tree:
            if item["type"] != "blob":
                continue
            path = item["path"]
            ext = os.path.splitext(path)[1].lower()
            size = item.get("size", 0) or 0
            if ext not in _TEXT_EXTS or size > 50000 or size == 0:
                continue
            score = 0
            for i, pat in enumerate(priority_patterns):
                if re.search(pat, path, re.IGNORECASE):
                    score = len(priority_patterns) - i
                    break
            scored.append((score, size, path))

        scored.sort(key=lambda x: (-x[0], x[1]))
        for _, _, path in scored[:5]:
            fpath = os.path.join(clone_path, path.replace("/", os.sep))
            if os.path.isfile(fpath):
                try:
                    with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read(10000)
                    code_extracts.append({"path": path, "content": content})
                except Exception:
                    pass

    return {
        "repo_url": repo_url,
        "metadata": metadata,
        "readme": readme,
        "file_tree": file_tree,
        "language_signals": language_signals,
        "code_extracts": code_extracts,
    }
