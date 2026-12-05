"""Run a provider over a dataset's public tasks: cached, resumable, retrying, append-only."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import struct
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from visuforge.dataset import ANSWER_FORMAT, PublicTask, git_sha
from visuforge.evaluate.config import ProviderConfig, RunConfig
from visuforge.evaluate.parse import parse_response
from visuforge.evaluate.prompt import CONDITIONS, PROMPT_VERSION, SYSTEM, build_messages, prompt_sha256
from visuforge.evaluate.providers import build_provider
from visuforge.evaluate.providers.base import (
    Provider,
    ProviderError,
    ProviderTimeout,
    QuotaExhaustedError,
    RateLimitError,
)

TERMINAL = {"ok", "invalid", "truncated", "refusal"}
TRUNCATION_REASONS = {
    "MAX_TOKENS",
    "length",
    "max_tokens",
}  # outcomes that are final (cached / skipped on resume)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def load_public_tasks(dataset: Path) -> list[PublicTask]:
    lines = (dataset / "public/tasks.jsonl").read_text().splitlines()
    return [PublicTask.model_validate_json(x) for x in lines if x.strip()]


def dataset_public_hash(dataset: Path) -> str | None:
    p = dataset / "manifest.json"
    if not p.exists():
        return None
    return json.loads(p.read_text()).get("hashes", {}).get("public_tasks")


def order_tasks(
    tasks: list[PublicTask],
    run: RunConfig,
    limit: int | None = None,
    task_filter: Callable[[PublicTask], bool] | None = None,
) -> list[PublicTask]:
    ts = sorted((t for t in tasks if task_filter is None or task_filter(t)), key=lambda t: t.task_id)
    if run.shuffle:
        perm = np.random.default_rng(run.seed).permutation(len(ts))
        ts = [ts[i] for i in perm]
    return ts[:limit] if limit is not None else ts


def settings_sha(cfg: ProviderConfig) -> str:
    """Inference settings (model, max_tokens, temperature, thinking budget, extra_body, ...) as one hash."""
    return _sha(json.dumps(cfg.public_settings(), sort_keys=True).encode())


def cache_key(
    provider: str, model: str, condition: str, task_id: str, image_sha: str, settings: str = ""
) -> str:
    return _sha(f"{provider}|{model}|{PROMPT_VERSION}|{condition}|{task_id}|{image_sha}|{settings}".encode())


def estimate_cost(cfg: ProviderConfig, tin: int | None, tout: int | None) -> float | None:
    p = cfg.pricing
    if p is None or not p.complete or tin is None or tout is None:
        return None
    return round(tin * p.input_per_mtok / 1e6 + tout * p.output_per_mtok / 1e6, 8)  # type: ignore[operator]


def backoff_delay(run: RunConfig, task_id: str, attempt: int, retry_after: float | None = None) -> float:
    """Exponential backoff with seeded jitter in [0.5, 1.5) x base*2^(attempt-1), capped."""
    seed = int.from_bytes(hashlib.sha256(f"{run.seed}|{task_id}|{attempt}".encode()).digest()[:8], "big")
    jitter = 0.5 + np.random.default_rng(seed).random()
    d = min(run.backoff_max_s, run.backoff_base_s * (2 ** (attempt - 1)) * jitter)
    if retry_after is not None:
        d = max(d, min(retry_after, run.backoff_max_s))
    return d


def call_with_retries(
    provider: Provider,
    cfg: ProviderConfig,
    run: RunConfig,
    system: str,
    user: str,
    image: bytes | None,
    task_id: str,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[Any, ProviderError | None, int]:
    """(result or None, last error or None, attempts)."""
    last: ProviderError | None = None
    for attempt in range(1, max(1, run.max_attempts) + 1):
        try:
            return provider.complete(system, user, image, cfg, task_id=task_id), None, attempt
        except ProviderError as e:
            last = e
            limit = run.max_attempts
            if run.server_error_max_attempts is not None and (e.status or 0) >= 500:
                limit = min(limit, max(1, run.server_error_max_attempts))
            if not e.retryable or attempt >= limit:
                return None, e, attempt
            ra = e.retry_after if isinstance(e, RateLimitError) else None
            sleep(backoff_delay(run, task_id, attempt, ra))
    return None, last, max(1, run.max_attempts)


def _atomic_write(p: Path, text: str) -> None:
    """Write via a temp file in the same dir + os.replace, so readers see the old or the new file, never a torn one."""
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, p)


def _read_cache(p: Path) -> dict[str, Any] | None:
    """Cached row, or None on a miss. A torn/unreadable file (killed mid-write before R2) counts as a miss."""
    if not p.exists():
        return None
    try:
        row = json.loads(p.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None  # re-requested; the new answer atomically replaces the torn file
    return row if isinstance(row, dict) else None


def repair_torn_tail(p: Path) -> int:
    """Cut a torn final line (killed mid-append) off an append-only JSONL file before appending to it (R3).

    Only a final line *without* its trailing newline can be torn (each row is one write ending in "\n"); if it
    does not parse it is moved to <name>.torn and the file is truncated after the last newline. A complete final
    row that only lacks the newline gets the newline. Unparseable lines elsewhere are left alone (and still raise).
    Returns the number of bytes removed.
    """
    if not p.exists():
        return 0
    data = p.read_bytes()
    if not data or data.endswith(b"\n"):
        return 0
    cut = data.rfind(b"\n") + 1
    tail = data[cut:]
    try:
        json.loads(tail)
    except (json.JSONDecodeError, UnicodeDecodeError):
        with open(p.with_name(p.name + ".torn"), "ab") as f:
            f.write(tail + b"\n")
        with open(p, "r+b") as f:
            f.truncate(cut)
        return len(tail)
    with open(p, "ab") as f:
        f.write(b"\n")
    return 0


def _read_jsonl(p: Path) -> list[dict[str, Any]]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h


class RunDirBusyError(RuntimeError):
    """Another process (or thread) is already evaluating into this run directory."""


@contextmanager
def run_dir_lock(run_dir: Path) -> Iterator[None]:
    """Exclusive, non-blocking lock on <run_dir>/.lock for one evaluate() session (R1).

    flock(2) locks belong to the open file description, so a second open() in the same process also conflicts,
    and the OS releases the lock when the holder dies (even on SIGKILL): a stale .lock file never blocks a resume.
    """
    f = open(run_dir / ".lock", "a")  # held for the whole session
    try:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RunDirBusyError(
                f"run dir {run_dir} is in use by another evaluation process; wait for it or stop it first"
            ) from None
        yield
    finally:
        f.close()


# public answer_format -> answer_type (both public information; inverse of the exporter's table)
ANSWER_TYPE_BY_FORMAT = {fmt: atype.value for atype, fmt in ANSWER_FORMAT.items()}


def evaluate(
    dataset: Path,
    run_dir: Path,
    provider_cfg: ProviderConfig,
    condition: str,
    *,
    provider_name: str | None = None,
    run_cfg: RunConfig | None = None,
    limit: int | None = None,
    task_filter: Callable[[PublicTask], bool] | None = None,
    transport: Any = None,
    provider: Provider | None = None,
    sleep: Callable[[float], None] = time.sleep,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Evaluate one provider/model under one condition. Returns the run manifest."""
    if condition not in CONDITIONS:
        raise ValueError(f"condition must be one of {CONDITIONS}")
    run = run_cfg or RunConfig()
    provider_cfg.check_runnable()
    pname = provider_name or provider_cfg.kind
    prov = provider or build_provider(provider_cfg, name=pname, transport=transport)
    mock = bool(getattr(prov, "is_mock", False))

    tasks = order_tasks(load_public_tasks(dataset), run, limit, task_filter)
    run_dir.mkdir(parents=True, exist_ok=True)
    with run_dir_lock(run_dir):
        return _evaluate_locked(
            dataset,
            run_dir,
            provider_cfg,
            condition,
            run,
            pname,
            prov,
            provider,
            mock,
            tasks,
            sleep,
            progress,
        )


def _evaluate_locked(
    dataset: Path,
    run_dir: Path,
    provider_cfg: ProviderConfig,
    condition: str,
    run: RunConfig,
    pname: str,
    prov: Provider,
    provider: Provider | None,
    mock: bool,
    tasks: list[PublicTask],
    sleep: Callable[[float], None],
    progress: Callable[[int, int], None] | None,
) -> dict[str, Any]:
    """Body of evaluate(), run while holding the run-dir lock."""
    cache_dir = Path(run.cache_dir) if run.cache_dir else run_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "raw").mkdir(exist_ok=True)
    resp_path = run_dir / "responses.jsonl"
    man_path = run_dir / "run_manifest.json"

    identity = {
        "provider": pname,
        "provider_kind": provider_cfg.kind,
        "model": provider_cfg.model,
        "condition": condition,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": prompt_sha256(),
        "settings_sha256": settings_sha(provider_cfg),
        "dataset_public_tasks_sha256": dataset_public_hash(dataset),
        "mock": mock,
    }
    started = _now()
    if man_path.exists():
        manifest = json.loads(man_path.read_text())
        clash = {k: (manifest.get(k), v) for k, v in identity.items() if manifest.get(k) != v}
        if clash:
            raise ValueError(f"run dir {run_dir} belongs to a different run: {clash}")
        manifest.setdefault("sessions", [])
    else:
        run_id = "run_" + _sha(f"{json.dumps(identity, sort_keys=True)}|{started}".encode())[:12]
        manifest = {"run_id": run_id, **identity, "sessions": []}
    manifest.update(
        {
            "settings": provider_cfg.public_settings(),
            "run_config": run.model_dump(mode="json"),
            "system_prompt_sha256": _sha(SYSTEM.encode()),
            "dataset": str(dataset.resolve()),
            "n_tasks": len(tasks),
            "task_ids": [t.task_id for t in tasks],
            "git_sha": git_sha(),
            "started": manifest.get("started", started),
            "finished": None,
        }
    )
    _atomic_write(man_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")

    torn = repair_torn_tail(resp_path)
    last = {r["task_id"]: r for r in _read_jsonl(resp_path)}  # last row per task, as scoring reads it (R4)
    done = {tid for tid, r in last.items() if r.get("status") in TERMINAL}
    todo = [t for t in tasks if t.task_id not in done]
    lock = threading.Lock()
    stats: dict[str, Any] = {
        "provider_calls": 0,
        "cached": 0,
        "skipped_done": len(tasks) - len(todo),
        "written": 0,
    }
    if torn:
        stats["torn_tail_bytes_removed"] = torn  # fragment kept in responses.jsonl.torn
    stop = threading.Event()
    pace = {"last": None}
    pace_lock = threading.Lock()

    def wait_turn() -> None:
        """Space request starts by run.min_interval_s (free-tier requests-per-minute pacing)."""
        if run.min_interval_s <= 0:
            return
        with pace_lock:
            now = time.monotonic()
            if pace["last"] is not None:
                gap = run.min_interval_s - (now - pace["last"])
                if gap > 0:
                    sleep(gap)
            pace["last"] = time.monotonic()

    def write(row: dict[str, Any]) -> None:
        with lock:
            with open(resp_path, "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            stats["written"] += 1
            if progress:
                progress(stats["written"], len(todo))

    def one(t: PublicTask) -> None:
        if stop.is_set():
            return  # left unanswered: scored as missing now, retried on resume
        img = (dataset / "public" / t.image).read_bytes()
        img_sha = _sha(img)
        key = cache_key(pname, provider_cfg.model, condition, t.task_id, img_sha, settings_sha(provider_cfg))
        cpath = cache_dir / f"{key}.json"
        cached = _read_cache(cpath)
        if cached is not None:
            row = cached
            row.update({"cached": True, "ts": _now()})
            with lock:
                stats["cached"] += 1
            write(row)
            return
        system, user, image = build_messages(t.model_dump(), img, condition)
        atype = ANSWER_TYPE_BY_FORMAT.get(t.answer_format)
        wait_turn()
        if stop.is_set():
            return
        t0 = time.perf_counter()
        res, err, attempts = call_with_retries(prov, provider_cfg, run, system, user, image, t.task_id, sleep)
        latency = round(time.perf_counter() - t0, 4)
        with lock:
            stats["provider_calls"] += attempts
        row: dict[str, Any] = {
            "task_id": t.task_id,
            "provider": pname,
            "model": provider_cfg.model,
            "model_reported": None,
            "condition": condition,
            "prompt_version": PROMPT_VERSION,
            "image_sha256": img_sha,
            "raw_text": None,
            "parsed": None,
            "latency_s": latency,
            "input_tokens": None,
            "output_tokens": None,
            "cost_usd_est": None,
            "attempts": attempts,
            "error": None,
            "finish_reason": None,
            "cached": False,
            "mock": mock,
            "ts": _now(),
        }
        if isinstance(err, QuotaExhaustedError) and run.stop_on_quota_exhausted:
            stop.set()
            with lock:
                stats.setdefault(
                    "stopped",
                    {
                        "reason": "quota_exhausted",
                        "quota_id": err.quota_id,
                        "quota_value": err.quota_value,
                        "at_task": t.task_id,
                    },
                )
            return
        server_err = res is None and err is not None and (err.status or 0) >= 500
        with lock:
            stats["_consec_5xx"] = stats.get("_consec_5xx", 0) + 1 if server_err else 0
            if (
                run.max_consecutive_server_errors
                and stats["_consec_5xx"] >= run.max_consecutive_server_errors
            ):
                stop.set()
                stats.setdefault(
                    "stopped",
                    {
                        "reason": "provider_overloaded",
                        "quota_id": None,
                        "quota_value": None,
                        "at_task": t.task_id,
                        "consecutive_server_errors": stats["_consec_5xx"],
                    },
                )
        if res is None:
            row["status"] = "timeout" if isinstance(err, ProviderTimeout) else "api_error"
            row["error"] = f"{type(err).__name__}: {err}"
            if err is not None and err.raw is not None:
                (run_dir / "raw" / f"{t.task_id}.json").write_text(json.dumps(err.raw, sort_keys=True))
            write(row)
            return
        (run_dir / "raw" / f"{t.task_id}.json").write_text(json.dumps(res.raw, sort_keys=True, default=str))
        if res.refused:
            parsed, status = None, "refusal"
        elif atype is None:
            parsed, status = None, "invalid"
            row["error"] = f"unknown answer_format {t.answer_format!r}"
        else:
            parsed, status = parse_response(res.text, atype)
            if status == "invalid" and (res.finish_reason or "") in TRUNCATION_REASONS:
                status = "truncated"  # output budget exhausted (e.g. by thinking) before a FINAL line
        row.update(
            {
                "status": status,
                "raw_text": res.text,
                "parsed": parsed,
                "model_reported": res.model_reported,
                "input_tokens": res.input_tokens,
                "output_tokens": res.output_tokens,
                "cost_usd_est": estimate_cost(provider_cfg, res.input_tokens, res.output_tokens),
                "finish_reason": res.finish_reason,
            }
        )
        _atomic_write(cpath, json.dumps(row, sort_keys=True))
        write(row)

    try:
        with ThreadPoolExecutor(max_workers=max(1, run.concurrency)) as ex:
            list(ex.map(one, todo))
    finally:
        close = getattr(prov, "close", None)
        if provider is None and close:
            close()
    finished = _now()
    manifest["finished"] = finished
    stats.pop("_consec_5xx", None)
    manifest["sessions"].append({"started": started, "finished": finished, **stats})
    _atomic_write(man_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def estimate(
    dataset: Path,
    provider_cfg: ProviderConfig,
    condition: str,
    run_cfg: RunConfig | None = None,
    limit: int | None = None,
    task_filter: Callable[[PublicTask], bool] | None = None,
) -> dict[str, Any]:
    """Call/token/cost ranges for a run. Makes no calls. Token counts are rough heuristics (chars/4)."""
    run = run_cfg or RunConfig()
    tasks = order_tasks(load_public_tasks(dataset), run, limit, task_filter)
    text_toks = []
    sizes: set[tuple[int, int]] = set()
    for t in tasks:
        system, user, _ = build_messages(t.model_dump(), None, condition)
        text_toks.append((len(system) + len(user)) // 4)
        if condition == "image":
            with open(dataset / "public" / t.image, "rb") as f:
                sz = png_size(f.read(24))
            if sz:
                sizes.add(sz)
    n = len(tasks)
    img_tok = provider_cfg.image_tokens_estimate if condition == "image" else 0
    in_total = None if img_tok is None else sum(text_toks) + n * img_tok
    lo_hi = provider_cfg.output_tokens_estimate or [16, provider_cfg.max_tokens]
    out_lo, out_hi = n * lo_hi[0], n * lo_hi[1]
    cost = None
    p = provider_cfg.pricing
    if p is not None and p.complete and in_total is not None:
        cost = [
            round(in_total * p.input_per_mtok / 1e6 + out_lo * p.output_per_mtok / 1e6, 4),  # type: ignore[operator]
            round(in_total * p.input_per_mtok / 1e6 + out_hi * p.output_per_mtok / 1e6, 4),  # type: ignore[operator]
        ]
    return {
        "provider_kind": provider_cfg.kind,
        "model": provider_cfg.model,
        "condition": condition,
        "n_tasks": n,
        "calls_min": n,
        "calls_max": n * max(1, run.max_attempts),
        "text_input_tokens_est": sum(text_toks),
        "image_sizes_px": sorted(sizes),
        "image_tokens_per_image_est": img_tok,
        "input_tokens_est": in_total,
        "output_tokens_est_range": [out_lo, out_hi],
        "cost_usd_est_range": cost,
        "notes": [
            "no API calls were made",
            "text tokens ~ chars/4 (heuristic)",
            "image tokens from config image_tokens_estimate (null -> unknown)",
            "cost only when pricing is configured; retries (calls_max) not included in cost range",
        ],
    }
