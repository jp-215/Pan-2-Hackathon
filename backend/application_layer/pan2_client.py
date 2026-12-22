"""Video-generation clients. ALL protocol code is isolated in this module.

The hackathon's hosted renderer is the REACTOR generations API
(docs.reactor.inc): upload files -> POST /generations -> poll -> download
output.mp4 + last_frame.png. Default model: reactor/fast-h3-omni (text+refs ->
clip with audio; first/last-frame keyframes give us clip chaining). Note this
renders with Reactor's FastH3 video model, not the open IFM/PAN2 weights —
for those, see SpacePan2Client below (needs HF PRO).

Config via env vars (or the project .env file):
  PAN2_URL      base URL           (default https://api.reactor.inc)
  PAN2_API_KEY  API key            (set via REACTOR_API_KEY in .env;
                                    legacy REFACTOR-API-KEY also works)
  PAN2_MODEL    generation model   (default reactor/fast-h3-omni)

Dry-run mode writes the caption entries and would-be request JSON to disk and
never touches the network. Every real API call is logged to out/api_log.jsonl.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

import httpx


class SafetyBlockedError(Exception):
    """Raised when the renderer's safety checker blocks a prompt or an output."""


class Pan2NotConfiguredError(Exception):
    """Raised when a real render is requested but no API key is configured."""


from .config import OUT_DIR as _OUT_DIR
from .media import ffmpeg

DEFAULT_LOG_PATH = _OUT_DIR / "api_log.jsonl"

# Durations the Reactor FastH3 models accept; other values are refused.
REACTOR_SECONDS = [5.875, 8.0, 10.125, 12.25, 14.375]


def snap_seconds(duration_s: float) -> float:
    return min(REACTOR_SECONDS, key=lambda s: abs(s - duration_s))


def _ffmpeg_last_frame(video_path: Path, out_png: Path) -> Path:
    subprocess.run(
        [ffmpeg(), "-y", "-loglevel", "error", "-sseof", "-0.3", "-i", str(video_path),
         "-frames:v", "1", "-update", "1", str(out_png)],
        check=True,
    )
    return out_png


class Pan2Client:
    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        dry_run: bool = False,
        log_path: Path = DEFAULT_LOG_PATH,
    ):
        from .config import OUT_DIR, load_env

        load_env()  # .env -> os.environ (idempotent; real env vars win)
        self.base_url = (base_url or os.environ.get("PAN2_URL", "https://api.reactor.inc")).rstrip("/")
        self.api_key = api_key or os.environ.get("PAN2_API_KEY", "")
        self.model = model or os.environ.get("PAN2_MODEL", "reactor/fast-h3-omni")
        self.dry_run = dry_run or not (self.base_url and self.api_key)
        self.log_path = log_path
        self._http = httpx.Client(timeout=120.0) if not self.dry_run else None

    @property
    def _auth(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"}

    def _request(self, method: str, url: str, max_tries: int = 25, **kwargs) -> httpx.Response:
        """HTTP with 429/5xx backoff. The hackathon's shared instance often
        returns 429 no_capacity for stretches, so wait at least 12 s per retry
        (~5 min total) regardless of the optimistic Retry-After header."""
        for attempt in range(max_tries):
            resp = self._http.request(method, url, **kwargs)
            if resp.status_code != 429 and resp.status_code < 500:
                return resp
            wait = min(max(float(resp.headers.get("Retry-After", 0) or 0), 12.0), 120.0)
            self._log({"call": "retry", "url": url, "status": resp.status_code,
                       "wait_s": wait, "attempt": attempt + 1})
            time.sleep(wait)
        return resp

    # -- logging --------------------------------------------------------------

    def _log(self, record: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(json.dumps({"ts": time.time(), **record}) + "\n")

    # -- protocol: Reactor generations API (docs.reactor.inc) -------------------

    def upload_file(self, path: Path, mime_type: str = "image/png") -> str:
        """POST /files then PUT the bytes to the presigned URL; returns file_id."""
        data = path.read_bytes()
        resp = self._request(
            "POST", f"{self.base_url}/files", headers=self._auth,
            json={"name": path.name, "size": len(data), "mime_type": mime_type},
        )
        resp.raise_for_status()
        meta = resp.json()
        up = self._http.put(meta["presigned_url"], content=data,
                            headers={"Content-Type": mime_type})
        up.raise_for_status()
        self._log({"call": "upload_file", "name": path.name, "bytes": len(data),
                   "file_id": meta["file_id"]})
        return meta["file_id"]

    def submit(self, entry: dict, image_path: Optional[Path] = None) -> str:
        """POST /generations; returns the generation id.

        The plain-text caption (original_prompt) is the prompt — FastH3 is not
        trained on PAN 2's structured JSON captions. A previous clip's last
        frame is passed as first_frame_image (+ required reference image).
        """
        prompt = entry["original_prompt"]
        if "fast-h3-omni" in self.model:
            prompt += "\nAmbient sound: gentle waves and light wind; no music, no speech."
        input_: dict = {
            "prompt": prompt,
            "seconds": snap_seconds(float(entry["duration_sec"])),
            "aspect": "16:9",
            "seed": 42,  # fixed across branches so they stay comparable
        }
        if image_path is not None:
            file_id = self.upload_file(Path(image_path))
            input_["reference_images"] = [file_id]  # keyframes need >=1 reference
            input_["first_frame_image"] = file_id
        t0 = time.time()
        resp = self._request("POST", f"{self.base_url}/generations", headers=self._auth,
                             json={"model": self.model, "input": input_})
        self._log({"call": "submit", "model": self.model, "status": resp.status_code,
                   "latency_s": round(time.time() - t0, 2),
                   "clip": entry.get("relative_path"),
                   "error": None if resp.is_success else resp.text[:300]})
        if resp.status_code == 400 and any(w in resp.text.lower()
                                           for w in ("safety", "moderation", "guardrail")):
            raise SafetyBlockedError(resp.text[:500])
        if resp.status_code == 402:
            raise Pan2NotConfiguredError(f"Reactor billing/credits issue: {resp.text[:300]}")
        resp.raise_for_status()
        return resp.json()["id"]

    def fetch(self, generation_id: str, dest: Path, poll_s: float = 5.0,
              timeout_s: float = 900.0) -> Path:
        """Poll GET /generations/{id} until it succeeds, then download
        output.mp4 to dest and last_frame.png next to it (used for chaining)."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            resp = self._request("GET", f"{self.base_url}/generations/{generation_id}",
                                 headers=self._auth)
            resp.raise_for_status()
            gen = resp.json()
            status = gen["status"]
            if status == "failed":
                err = gen.get("error") or {}
                msg = f"{err.get('code')}: {err.get('message')}"
                self._log({"call": "fetch", "id": generation_id, "status": "failed", "error": msg})
                if any(w in msg.lower() for w in ("safety", "moderation", "guardrail")):
                    raise SafetyBlockedError(msg)
                raise RuntimeError(f"Reactor generation failed — {msg}")
            if status == "succeeded":
                files = {f["name"]: f["url"] for f in gen["files"]}
                dest.parent.mkdir(parents=True, exist_ok=True)
                video = self._http.get(files["output.mp4"], follow_redirects=True)
                video.raise_for_status()
                dest.write_bytes(video.content)
                if "last_frame.png" in files:
                    lf = self._http.get(files["last_frame.png"], follow_redirects=True)
                    if lf.is_success:
                        dest.with_name(f"{dest.stem}_last.png").write_bytes(lf.content)
                self._log({"call": "fetch", "id": generation_id, "status": "succeeded",
                           "bytes": len(video.content)})
                return dest
            wait = float(resp.headers.get("Retry-After", poll_s))
            time.sleep(max(wait, 1.0))
        raise TimeoutError(f"Reactor generation {generation_id} did not finish in {timeout_s}s")

    # -- high-level -------------------------------------------------------------

    def generate(self, entry: dict, out_dir: Path, image_path: Optional[Path] = None) -> Optional[Path]:
        """Render one clip (or write its request to disk in dry-run). Returns the
        video path, or None in dry-run."""
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(entry["relative_path"]).stem
        request = {k: v for k, v in entry.items() if not k.startswith("_")}
        request_json = json.dumps(request, indent=2)
        dest = out_dir / entry["relative_path"]
        marker = out_dir / f"{stem}.rendered.json"

        # Cache: reuse an identical request already rendered by this model —
        # the marker's byte count must match the file on disk, so a video
        # overwritten by another renderer can never pass as this one's.
        # Applies in dry-run too, letting the UI replay existing renders.
        if dest.exists() and marker.exists():
            prev = json.loads(marker.read_text())
            old_req = out_dir / f"{stem}.request.json"
            if (prev.get("model") == self.model
                    and prev.get("bytes") == dest.stat().st_size
                    and old_req.exists() and old_req.read_text() == request_json):
                self._log({"call": "cached", "clip": entry["relative_path"]})
                return dest

        (out_dir / f"{stem}.request.json").write_text(request_json)
        (out_dir / f"{stem}.caption.txt").write_text(entry["original_prompt"])
        if self.dry_run:
            self._log({"call": "dry_run", "clip": entry["relative_path"]})
            return None
        generation_id = self.submit(entry, image_path=image_path)
        video = self.fetch(generation_id, dest)
        marker.write_text(json.dumps({"model": self.model, "ts": time.time(),
                                      "generation_id": generation_id,
                                      "bytes": video.stat().st_size}))
        return video

    def generate_chain(self, entries: list[dict], out_dir: Path, species=None) -> list[dict]:
        """Chain clips: each clip's LAST FRAME becomes the next clip's image input.
        On a safety block, retries once with the species' toned-down fallback
        caption; a still-blocked clip is recorded and the chain continues t2v.

        Returns [{entry, video (path|None), status, error?}] per clip.
        """
        from .prompts import render_fallback_caption

        if len(entries) > 4:
            raise ValueError("Chains longer than 4 clips compound errors; refusing.")
        results = []
        prev_frame: Optional[Path] = None
        for entry in entries:
            status, video, error = "rendered", None, None
            try:
                video = self.generate(entry, out_dir, image_path=prev_frame)
                if self.dry_run:
                    status = "cached" if video is not None else "dry_run"
            except SafetyBlockedError as e:
                error = f"Safety checker blocked the prompt: {e}"
                if species is not None:
                    fallback = render_fallback_caption(species, entry["_clip_index"])
                    try:
                        video = self.generate(fallback, out_dir, image_path=None)
                        status = "fallback_rendered"
                    except SafetyBlockedError as e2:
                        status, error = "blocked", f"{error}; fallback also blocked: {e2}"
                else:
                    status = "blocked"
            except (httpx.HTTPError, RuntimeError, TimeoutError) as e:
                # One failed clip (rate limit, transient API error) shouldn't
                # kill the whole branch — record it and keep going.
                status, error = "error", str(e)[:300]
            if video is not None:
                last_png = out_dir / f"{Path(video).stem}_last.png"
                if last_png.exists():  # Reactor returns the model's own last frame
                    prev_frame = last_png
                else:
                    try:
                        prev_frame = _ffmpeg_last_frame(video, last_png)
                    except (subprocess.CalledProcessError, FileNotFoundError) as e:
                        prev_frame = None
                        error = (error or "") + f" last-frame extraction failed: {e}"
            else:
                prev_frame = None
            results.append({"entry": entry["relative_path"], "status": status,
                            "video": str(video) if video else None, "error": error})
        return results


class SpacePan2Client(Pan2Client):
    """REAL PAN 2 rendering via a public Hugging Face Space running the open
    IFM/PAN2 weights on ZeroGPU (default: akhaliq/PAN2, override with
    PAN2_SPACE). This is NOT the hackathon's hosted instance — that API spec is
    still unknown and stays stubbed above — but it is the actual 29B PAN 2
    foundation model. Generations consume the logged-in HF account's ZeroGPU
    quota, so use it for hero clips, not bulk runs.

    The Space's docs: pass the structured caption as the prompt, leave the
    negative prompt empty (it applies PAN 2's own default), optional first
    frame enables i2v (which gives us clip chaining).
    """

    def __init__(self, log_path: Path = DEFAULT_LOG_PATH,
                 num_steps: Optional[int] = None, height: int = 480, width: int = 832,
                 max_frames: Optional[int] = None):
        super().__init__(base_url="", dry_run=True, log_path=log_path)
        self.dry_run = False
        self.num_steps = num_steps or int(os.environ.get("PAN2_SPACE_STEPS", "50"))
        if max_frames is None and os.environ.get("PAN2_SPACE_MAX_FRAMES"):
            max_frames = int(os.environ["PAN2_SPACE_MAX_FRAMES"])
        self.height, self.width = height, width
        self.max_frames = max_frames
        from gradio_client import Client
        self.space = os.environ.get("PAN2_SPACE", "akhaliq/PAN2")
        self._space_client = Client(self.space, token=self._hf_token())

    @staticmethod
    def _hf_token() -> Optional[str]:
        tok = os.environ.get("HF_TOKEN")
        if tok:
            return tok
        tok_file = Path.home() / ".cache" / "huggingface" / "token"
        return tok_file.read_text().strip() if tok_file.exists() else None

    @staticmethod
    def frames_for(duration_s: float, fps: int = 24) -> int:
        # PAN 2 inference docs: frames = 4 * ceil(duration_sec * fps / 4) + 1
        import math
        return 4 * math.ceil(duration_s * fps / 4) + 1

    def generate(self, entry: dict, out_dir: Path, image_path: Optional[Path] = None) -> Path:
        import shutil

        from gradio_client import handle_file

        out_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(entry["relative_path"]).stem
        request = {k: v for k, v in entry.items() if not k.startswith("_")}
        (out_dir / f"{stem}.request.json").write_text(json.dumps(request, indent=2))
        (out_dir / f"{stem}.caption.txt").write_text(entry["original_prompt"])

        frames = self.frames_for(entry["duration_sec"])
        if self.max_frames:
            frames = min(frames, self.max_frames)
        t0 = time.time()
        try:
            video_path = self._space_client.predict(
                prompt=entry["refined_prompt"],
                image=handle_file(str(image_path)) if image_path else None,
                negative_prompt="",  # Space applies PAN 2's default, timed to length
                height=self.height,
                width=self.width,
                num_frames=frames,
                num_steps=self.num_steps,
                seed=42,
                api_name="/generate",
            )
        except Exception as e:
            msg = str(e)
            self._log({"call": "space_generate", "space": self.space, "error": msg[:300],
                       "clip": entry["relative_path"]})
            if "guardrail" in msg.lower() or "safety" in msg.lower():
                raise SafetyBlockedError(msg[:500]) from e
            raise
        dest = out_dir / entry["relative_path"]
        shutil.copyfile(video_path, dest)
        self._log({"call": "space_generate", "space": self.space, "frames": frames,
                   "steps": self.num_steps, "latency_s": round(time.time() - t0, 2),
                   "clip": entry["relative_path"], "bytes": dest.stat().st_size})
        return dest


class MockPan2Client(Pan2Client):
    """Renders clips LOCALLY from the sim timeline (schematic previsualization,
    watermarked "SIM PREVIS — not PAN 2"). Same interface as Pan2Client, so the
    rest of the pipeline — chaining, monitor, UI playback — runs unchanged
    while the hosted PAN 2 API spec is still unknown."""

    def __init__(self, log_path: Path = DEFAULT_LOG_PATH):
        super().__init__(base_url="", dry_run=True, log_path=log_path)
        self.dry_run = False  # we do produce videos — just not via the network

    def generate(self, entry: dict, out_dir: Path, image_path: Optional[Path] = None) -> Path:
        from .mock_renderer import render_entry

        out_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(entry["relative_path"]).stem
        request = {k: v for k, v in entry.items() if not k.startswith("_")}
        (out_dir / f"{stem}.request.json").write_text(json.dumps(request, indent=2))
        (out_dir / f"{stem}.caption.txt").write_text(entry["original_prompt"])
        t0 = time.time()
        video = render_entry(entry, out_dir / entry["relative_path"])
        # Mark the file as a mock render so the hosted renderer's cache can
        # never mistake it for one of its own clips.
        (out_dir / f"{stem}.rendered.json").write_text(json.dumps(
            {"model": "mock_previs", "ts": time.time(), "bytes": video.stat().st_size}))
        self._log({"call": "mock_render", "clip": entry["relative_path"],
                   "latency_s": round(time.time() - t0, 2)})
        return video
