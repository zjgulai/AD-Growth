"""In-process bounded async job registry for heavy MCP tools.

The registry owns admission, lifecycle, role isolation and TTL cleanup. It never writes
secrets or opens DuckDB; tool-side persistence remains inside the shielded tool itself.
"""
from __future__ import annotations

import asyncio
import atexit
from collections import OrderedDict
import threading
import time
import uuid
from typing import Any, Awaitable, Callable

from ad_growth.mcp_catalog_meta import ROLE_ORDER

TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELLED"}
MAX_RUNNING_JOBS = 4
MAX_JOB_RECORDS = 200
COMPLETED_TTL_SEC = 3600.0
DEFAULT_WAIT_BUDGET_SEC = 45.0


class McpJobRegistry:
    def __init__(self, max_running: int = MAX_RUNNING_JOBS, max_records: int = MAX_JOB_RECORDS, ttl_sec: float = COMPLETED_TTL_SEC) -> None:
        self.max_running = max_running
        self.max_records = max_records
        self.ttl_sec = ttl_sec
        self._jobs: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self._loop_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None

    def _worker_loop(self) -> asyncio.AbstractEventLoop:
        """Return the registry-owned loop; it outlives per-request TestClient loops."""
        with self._loop_lock:
            if self._loop is not None and self._loop.is_running():
                return self._loop
            ready = threading.Event()

            def run_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self._loop = loop
                ready.set()
                loop.run_forever()
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.close()

            self._loop_thread = threading.Thread(target=run_loop, name="ad-growth-mcp-job-loop", daemon=True)
            self._loop_thread.start()
            ready.wait(timeout=5.0)
            if self._loop is None:
                raise RuntimeError("MCP job worker loop failed to start")
            return self._loop

    def shutdown(self) -> None:
        with self._loop_lock:
            loop = self._loop
            self._loop = None
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)

    @staticmethod
    def _awaitable_job(job_future: Any) -> Awaitable[Any]:
        wrapped = asyncio.wrap_future(job_future)
        wrapped.add_done_callback(lambda future: None if future.cancelled() else future.exception())
        return wrapped

    def _prune(self) -> None:
        now = time.time()
        expired = [
            job_id for job_id, job in self._jobs.items()
            if job["status"] in TERMINAL_STATES and now - float(job.get("finished_at") or now) > self.ttl_sec
        ]
        for job_id in expired:
            self._jobs.pop(job_id, None)
        while len(self._jobs) > self.max_records:
            self._jobs.popitem(last=False)

    def _public_job(self, job: dict[str, Any], include_result: bool) -> dict[str, Any]:
        payload = {
            "status": job["status"],
            "job_id": job["job_id"],
            "tool_name": job["tool_name"],
            "owner_role": job["owner_role"],
            "required_role": job["required_role"],
            "created_at_monotonic": round(job["created_at"], 3),
            "elapsed_sec": round(time.time() - job["created_at"], 3),
            "sage_context": dict(job.get("sage_context") or {}),
        }
        if job["status"] == "RUNNING":
            payload["message"] = "任务仍在后台安全执行；可继续使用 get_mcp_job_status 长轮询。"
        if job["status"] == "FAILED":
            payload["error"] = job.get("error", "unknown job failure")
        if include_result and job["status"] == "COMPLETED":
            payload["result"] = job.get("result")
        if job["status"] == "CANCELLED":
            payload["message"] = "任务已取消；幂等重复取消返回同一终态。"
        return payload

    def _forbidden(self, job_id: str, owner_role: str, requester_role: str) -> dict[str, Any]:
        return {"status": "ERR_MCP_FORBIDDEN_ROLE", "job_id": job_id, "owner_role": owner_role, "requester_role": requester_role, "message": "低权限角色不得读取或取消高权限角色发起的任务输出。"}

    def _can_access(self, job: dict[str, Any], requester_role: str) -> bool:
        return ROLE_ORDER.get(requester_role, -1) >= ROLE_ORDER.get(str(job.get("owner_role") or "admin"), 99)

    async def start(self, tool_name: str, required_role: str, owner_role: str, runner: Callable[[], Awaitable[Any]], sage_context: dict[str, str] | None = None) -> dict[str, Any] | None:
        with self._lock:
            self._prune()
            running = sum(1 for job in self._jobs.values() if job["status"] == "RUNNING")
            if running >= self.max_running:
                return None
            job_id = "job_" + uuid.uuid4().hex[:20]
            job: dict[str, Any] = {
                "job_id": job_id,
                "tool_name": tool_name,
                "required_role": required_role,
                "owner_role": owner_role,
                "status": "RUNNING",
                "created_at": time.time(),
                "finished_at": 0.0,
                "result": None,
                "error": "",
                "sage_context": dict(sage_context or {}),
            }

            async def execute() -> Any:
                try:
                    result = await runner()
                except asyncio.CancelledError:
                    job["status"] = "CANCELLED"
                    job["finished_at"] = time.time()
                    raise
                except Exception as exc:
                    job["status"] = "FAILED"
                    job["error"] = f"{type(exc).__name__}: {exc}"
                    job["finished_at"] = time.time()
                    raise
                job["status"] = "COMPLETED"
                job["result"] = result
                job["finished_at"] = time.time()
                return result

            job["task"] = asyncio.run_coroutine_threadsafe(execute(), self._worker_loop())
            self._jobs[job_id] = job
            while len(self._jobs) > self.max_records:
                self._jobs.popitem(last=False)
            return job

    async def run_bounded(self, tool_name: str, required_role: str, owner_role: str, wait_budget_sec: float, runner: Callable[[], Awaitable[Any]], sage_context: dict[str, str] | None = None) -> tuple[str, Any, dict[str, Any] | None]:
        job = await self.start(tool_name, required_role, owner_role, runner, sage_context=sage_context)
        if job is None:
            return "queue_full", None, None
        try:
            result = await asyncio.wait_for(asyncio.shield(self._awaitable_job(job["task"])), timeout=max(0.0, float(wait_budget_sec)))
            return "completed", result, job
        except asyncio.TimeoutError:
            return "accepted_async", None, job

    async def wait_status(self, job_id: str, wait_up_to_sec: float, requester_role: str) -> dict[str, Any]:
        wait = max(0.0, min(20.0, float(wait_up_to_sec or 0.0)))
        with self._lock:
            self._prune()
            job = self._jobs.get(str(job_id or ""))
        if job is None:
            return {"status": "ERR_MCP_JOB_NOT_FOUND", "job_id": job_id, "message": "任务不存在、已超出内存环形窗口或已完成超过 60 分钟。"}
        if not self._can_access(job, requester_role):
            return self._forbidden(job_id, str(job.get("owner_role") or "admin"), requester_role)
        if job["status"] in TERMINAL_STATES:
            return self._public_job(job, include_result=True)
        try:
            await asyncio.wait_for(asyncio.shield(self._awaitable_job(job["task"])), timeout=wait)
        except asyncio.TimeoutError:
            return self._public_job(job, include_result=False)
        except asyncio.CancelledError:
            return self._public_job(job, include_result=False)
        except Exception:
            return self._public_job(job, include_result=False)
        return self._public_job(job, include_result=True)

    async def cancel(self, job_id: str, requester_role: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(str(job_id or ""))
        if job is None:
            return {"status": "ERR_MCP_JOB_NOT_FOUND", "job_id": job_id, "message": "任务不存在、已超出内存环形窗口或已完成超过 60 分钟。"}
        if not self._can_access(job, requester_role):
            return self._forbidden(job_id, str(job.get("owner_role") or "admin"), requester_role)
        if job["status"] == "RUNNING":
            job["task"].cancel()
            job["status"] = "CANCELLED"
            job["finished_at"] = time.time()
        return self._public_job(job, include_result=False)

    async def reset(self) -> None:
        with self._lock:
            tasks = [job["task"] for job in self._jobs.values() if job["status"] == "RUNNING"]
            for task in tasks:
                task.cancel()
            self._jobs.clear()
        if tasks:
            await asyncio.gather(*(self._awaitable_job(task) for task in tasks), return_exceptions=True)


_JOB_REGISTRY = McpJobRegistry()
atexit.register(_JOB_REGISTRY.shutdown)


def get_job_registry() -> McpJobRegistry:
    return _JOB_REGISTRY
