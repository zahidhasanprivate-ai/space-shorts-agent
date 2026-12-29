"""Start the voice clone workflow and pick up its result (GitHub Actions REST API, GITHUB_TOKEN)."""
from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from datetime import datetime

import requests

from . import config

API = "https://api.github.com"
CLONE_WORKFLOW = "voice-clone.yml"


def _repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "zahidhasanprivate-ai/space-shorts-agent")


def _headers() -> dict:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise RuntimeError("GH_TOKEN is not set")
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def text_id(text: str) -> str:
    """A short mark of a script, so the voice run can tell it has the right version of it."""
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def dispatch(job_id: str, voice: str, text: str) -> None:
    resp = requests.post(
        f"{API}/repos/{_repo()}/actions/workflows/{CLONE_WORKFLOW}/dispatches", headers=_headers(),
        json={"ref": os.environ.get("GITHUB_REF_NAME", "main"),
              "inputs": {"job_id": str(job_id), "voice": voice, "channel": config.CHANNEL, "text_id": text_id(text)}},
        timeout=30,
    )
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"could not start the voice workflow ({resp.status_code}): {resp.text[:200]}")


def start_agent() -> None:
    """Start this channel's agent run now."""
    resp = requests.post(
        f"{API}/repos/{_repo()}/actions/workflows/agent.yml/dispatches", headers=_headers(),
        json={"ref": os.environ.get("GITHUB_REF_NAME", "main"),
              "inputs": {"action": "run", "channel": config.CHANNEL}}, timeout=30,
    )
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"could not start the agent ({resp.status_code}): {resp.text[:200]}")


def agent_active() -> bool:
    """Is a run of this channel going on or waiting to begin?"""
    resp = requests.get(f"{API}/repos/{_repo()}/actions/workflows/agent.yml/runs", headers=_headers(),
                        params={"per_page": 40}, timeout=30)
    resp.raise_for_status()
    return any(r["status"] != "completed" and (r.get("display_title") or "").endswith(" " + config.CHANNEL)
               for r in resp.json().get("workflow_runs", []))


def latest_state() -> dict:
    """This channel's memory as it is in the repository now."""
    resp = requests.get(f"{API}/repos/{_repo()}/contents/data/{config.STATE_FILE.name}",
                        headers=dict(_headers(), Accept="application/vnd.github.raw+json"),
                        params={"ref": os.environ.get("GITHUB_REF_NAME", "main")}, timeout=30)
    if resp.status_code == 404:
        return {}
    resp.raise_for_status()
    return resp.json()


def start_training() -> None:
    """Teach the voice changer this channel's language from your recordings (voice-train.yml)."""
    resp = requests.post(
        f"{API}/repos/{_repo()}/actions/workflows/voice-train.yml/dispatches", headers=_headers(),
        json={"ref": os.environ.get("GITHUB_REF_NAME", "main"), "inputs": {"channel": config.CHANNEL}}, timeout=30,
    )
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"could not start the training workflow ({resp.status_code}): {resp.text[:200]}")


def _time(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def find_run(job_id: str, since_iso: str) -> dict | None:
    """The latest voice clone run for this job started after since_iso (minus a little)."""
    resp = requests.get(
        f"{API}/repos/{_repo()}/actions/workflows/{CLONE_WORKFLOW}/runs", headers=_headers(),
        params={"per_page": 40}, timeout=30,
    )
    resp.raise_for_status()
    since = _time(since_iso) - 30
    runs = [r for r in resp.json().get("workflow_runs", [])
            if f"{config.CHANNEL} #{job_id} " in (r.get("display_title") or "") and _time(r["created_at"]) >= since]
    return max(runs, key=lambda r: r["created_at"]) if runs else None


def run_again(run: dict) -> bool:
    """Repeat only the machines of a voice run that failed; the finished pieces are kept. False if that has been
    tried, or if it was the reading itself that failed (a new run asks for that later)."""
    if int(run.get("run_attempt") or 1) >= 3:
        return False
    jobs = requests.get(f"{API}/repos/{_repo()}/actions/runs/{run['id']}/jobs", headers=_headers(), params={"per_page": 100}, timeout=30)
    jobs.raise_for_status()
    failed = [j["name"] for j in jobs.json().get("jobs", []) if j.get("conclusion") not in ("success", "skipped")]
    if not failed or any(n.startswith("prepare") for n in failed):
        return False
    resp = requests.post(f"{API}/repos/{_repo()}/actions/runs/{run['id']}/rerun-failed-jobs", headers=_headers(), timeout=30)
    print(f"  voice run {run['id']}: {', '.join(failed)[:120]} failed, started again ({resp.status_code})", flush=True)
    return resp.status_code in (200, 201, 204)


def artifact_json(run_id: int, name: str) -> dict | None:
    """The JSON file inside a run's artifact."""
    resp = requests.get(f"{API}/repos/{_repo()}/actions/runs/{run_id}/artifacts", headers=_headers(),
                        timeout=30)
    resp.raise_for_status()
    for art in resp.json().get("artifacts", []):
        if art["name"] == name and not art.get("expired"):
            data = requests.get(art["archive_download_url"], headers=_headers(), timeout=120).content
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for member in z.namelist():
                    if member.endswith(".json"):
                        return json.loads(z.read(member))
    return None


def artifact_file(run_id, name: str, member: str, dest):
    """One file out of a run's artifact, saved at dest."""
    resp = requests.get(f"{API}/repos/{_repo()}/actions/runs/{run_id}/artifacts", headers=_headers(),
                        timeout=30)
    resp.raise_for_status()
    for art in resp.json().get("artifacts", []):
        if art["name"] == name and not art.get("expired"):
            data = requests.get(art["archive_download_url"], headers=_headers(), timeout=600)
            data.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(data.content)) as z:
                dest.write_bytes(z.read(next(m for m in z.namelist() if m.endswith(member))))
            return dest
    raise RuntimeError(f"no artifact {name}")


def start_film(tag: str, scenes: list) -> None:
    """Order AI film for scenes (ai-footage.yml)."""
    resp = requests.post(f"{API}/repos/{_repo()}/actions/workflows/ai-footage.yml/dispatches", headers=_headers(),
                         json={"ref": os.environ.get("GITHUB_REF_NAME", "main"),
                               "inputs": {"tag": tag, "scenes": json.dumps(scenes, ensure_ascii=False)}}, timeout=30)
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"could not start the AI film workflow ({resp.status_code}): {resp.text[:200]}")


def wait_film(tag: str, patience: float) -> int | None:
    """The run that made an order, once it has ended (some of its clips may have failed); None if it takes too long."""
    import time

    end = time.time() + patience
    while time.time() < end:
        time.sleep(30)
        try:
            resp = requests.get(f"{API}/repos/{_repo()}/actions/workflows/ai-footage.yml/runs", headers=_headers(), params={"per_page": 30}, timeout=30)
            resp.raise_for_status()
            run = next((r for r in resp.json().get("workflow_runs", []) if (r.get("display_title") or "").endswith(tag)), None)
        except (requests.RequestException, ValueError):
            continue  # GitHub is busy: ask again
        if run and run["status"] == "completed":
            return run["id"]
    return None
