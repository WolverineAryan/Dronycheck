"""Layer C: OpenAI-compatible VLM/LLM client defaulting to GroqCloud free tier with deterministic fallback."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import mimetypes
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class VlmContextResponse(BaseModel):
    """Validated JSON output from Layer C VLM contextualizer."""

    caption: str = Field(..., description="Concise factual description grounded in evidence")
    anomaly_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_notable: bool = Field(default=False)
    tags: list[str] = Field(default_factory=list)
    recommended_action: str = Field(default="Continue standard monitoring.")
    reasoning: str = Field(default="")
    used_llm: bool = Field(default=False)
    model_used: str = Field(default="deterministic-fallback")
    latency_ms: float = Field(default=0.0)


@dataclass
class VlmContextRequest:
    frame_sec: float
    timestamp_str: str
    monitoring_purpose: str
    spot_name: str
    spot_status: str
    dwell_sec: float
    entry_count: int
    ocr_text: str
    detected_objects: list[dict[str, Any]] = field(default_factory=list)
    ssim_diff: float = 0.0
    baseline_image_path: str | None = None
    current_image_path: str | None = None
    full_frame_path: str | None = None
    alerts_triggered: list[str] = field(default_factory=list)
    repeat_signature: str | None = None
    repeat_count: int = 0


class _AsyncTokenBucket:
    """Simple async token-bucket rate limiter to stay politely inside Groq free-tier RPM."""

    def __init__(self, rate_per_minute: float = 25.0):
        self.interval = 60.0 / max(1.0, rate_per_minute)
        self._last_call = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait_for = self.interval - (now - self._last_call)
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            self._last_call = time.monotonic()


def _encode_image_data_url(image_path: str | None) -> str | None:
    if not image_path:
        return None
    path = Path(image_path)
    if not path.is_file():
        return None
    mime, _ = mimetypes.guess_type(str(path))
    if not mime or not mime.startswith("image/"):
        mime = "image/jpeg"
    try:
        raw = path.read_bytes()
        if not raw:
            return None
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return None


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Parse strict JSON or extract first JSON object from markdown-fenced LLM output."""
    text = text.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


class VlmClient:
    """OpenAI-compatible VLM/LLM client (GroqCloud default, also compatible with xAI Grok / OpenAI)."""

    def __init__(
        self,
        base_url: str = "https://api.groq.com/openai/v1",
        api_key: str = "",
        llm_model: str = "openai/gpt-oss-120b",
        vlm_model: str = "qwen/qwen3.8-27b",
        timeout_sec: float = 25.0,
        rate_per_minute: float = 25.0,
        max_retries: int = 3,
    ):
        self.base_url = (base_url or "https://api.groq.com/openai/v1").rstrip("/")
        self.api_key = (api_key or "").strip()
        self.llm_model = llm_model or "openai/gpt-oss-120b"
        self.vlm_model = vlm_model or "qwen/qwen3.8-27b"
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._bucket = _AsyncTokenBucket(rate_per_minute=rate_per_minute)

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _post_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            await self._bucket.acquire()
            try:
                async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                    resp = await client.post(url, headers=self._headers(), json=payload)
                if resp.status_code == 429:
                    backoff = min(20.0, (2 ** attempt) * 1.5)
                    retry_after = resp.headers.get("retry-after")
                    if retry_after:
                        try:
                            backoff = min(20.0, max(backoff, float(retry_after)))
                        except ValueError:
                            pass
                    logger.warning("LLM HTTP 429; backing off %.1fs (attempt %d/%d)", backoff, attempt + 1, self.max_retries)
                    await asyncio.sleep(backoff)
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(1.0 * (attempt + 1))
        raise RuntimeError(f"LLM API request failed after {self.max_retries} attempts: {last_exc}")

    async def complete_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 512,
    ) -> str | None:
        """Run text-only completion against Groq/OpenAI-compatible endpoint; return None if unconfigured/failed."""
        if not self.is_configured:
            return None
        payload = {
            "model": self.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            data = await self._post_chat(payload)
            choices = data.get("choices") or []
            if not choices:
                return None
            return str(choices[0].get("message", {}).get("content", "")).strip() or None
        except Exception as exc:
            logger.warning("Text completion failed, falling back: %s", exc)
            return None

    async def contextualize_frame(self, req: VlmContextRequest) -> VlmContextResponse:
        """Analyze baseline + current watch-spot crops + Layer A/B evidence via VLM or deterministic fallback."""
        start = time.perf_counter()
        if not self.is_configured:
            return self._deterministic_synthesis(req, latency_ms=(time.perf_counter() - start) * 1000.0)

        baseline_url = _encode_image_data_url(req.baseline_image_path)
        current_url = _encode_image_data_url(req.current_image_path) or _encode_image_data_url(req.full_frame_path)

        objects_desc = [
            f"{d.get('attributes', {}).get('color', '')} {d.get('label', 'object')}".strip()
            + (f" ({d['attributes']['make_model']})" if d.get("attributes", {}).get("make_model") else "")
            for d in req.detected_objects
        ]
        structured_ctx = (
            f"Monitoring Purpose: {req.monitoring_purpose}\n"
            f"Watch Spot: {req.spot_name} | Status: {req.spot_status} | SSIM Diff: {req.ssim_diff:.3f}\n"
            f"Time: {req.timestamp_str} (t={req.frame_sec:.0f}s) | Dwell: {req.dwell_sec:.0f}s | Entries: {req.entry_count}\n"
            f"Repeat: {req.repeat_signature or 'none'} x{req.repeat_count}\n"
            f"Detected Objects (Layer B): {', '.join(objects_desc) if objects_desc else 'none'}\n"
            f"OCR Text (Layer A): {req.ocr_text or 'none'}\n"
            f"Rules/Alerts Fired: {', '.join(req.alerts_triggered) if req.alerts_triggered else 'none'}\n"
            "Return STRICT JSON with keys: caption (string, 1 concise factual sentence), "
            "anomaly_score (0.0-1.0), is_notable (bool), tags (list of short strings), "
            "recommended_action (string), reasoning (string, max 2 sentences). "
            "Do NOT invent any object not supported by the images or Layer A/B evidence."
        )

        content: list[dict[str, Any]] = [{"type": "text", "text": structured_ctx}]
        model_to_use = self.llm_model
        if baseline_url or current_url:
            model_to_use = self.vlm_model
            if baseline_url:
                content.append({"type": "text", "text": "Reference BASELINE watch-spot crop:"})
                content.append({"type": "image_url", "image_url": {"url": baseline_url}})
            if current_url:
                content.append({"type": "text", "text": "CURRENT watch-spot crop / frame:"})
                content.append({"type": "image_url", "image_url": {"url": current_url}})

        payload = {
            "model": model_to_use,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an objective Drone Security Analyst VLM. "
                        "Compare baseline vs current watch-spot state using only visible pixels and provided Layer A/B telemetry. "
                        "Output valid JSON only."
                    ),
                },
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": 350,
        }

        try:
            data = await self._post_chat(payload)
            raw_reply = str(data["choices"][0]["message"]["content"])
            parsed = _extract_json_object(raw_reply)
            if not parsed:
                raise ValueError("VLM response did not contain valid JSON.")
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return VlmContextResponse(
                caption=str(parsed.get("caption") or "").strip()
                or self._deterministic_synthesis(req, elapsed_ms).caption,
                anomaly_score=max(0.0, min(1.0, float(parsed.get("anomaly_score", 0.0)))),
                is_notable=bool(parsed.get("is_notable", bool(req.alerts_triggered))),
                tags=[str(t).strip().lower() for t in (parsed.get("tags") or []) if str(t).strip()],
                recommended_action=str(parsed.get("recommended_action") or "Continue standard monitoring.").strip(),
                reasoning=str(parsed.get("reasoning") or "").strip(),
                used_llm=True,
                model_used=model_to_use,
                latency_ms=round(elapsed_ms, 2),
            )
        except Exception as exc:
            logger.warning("VLM contextualize failed, using deterministic fallback: %s", exc)
            return self._deterministic_synthesis(req, latency_ms=(time.perf_counter() - start) * 1000.0)

    @staticmethod
    def _deterministic_synthesis(req: VlmContextRequest, latency_ms: float = 0.0) -> VlmContextResponse:
        """Grounded deterministic Layer A+B synthesis when LLM_API_KEY is unset or API fails."""
        obj_phrases: list[str] = []
        tags: list[str] = [req.spot_name.lower(), req.spot_status.lower()]

        for det in req.detected_objects:
            attrs = det.get("attributes") or {} if isinstance(det, dict) else (det.attributes or {})
            label = str((det.get("label") if isinstance(det, dict) else det.label) or "object").lower()
            tags.append(label)
            color = str(attrs.get("color", "")).strip().lower()
            if color:
                tags.append(color)
            desc = (
                attrs.get("description")
                or attrs.get("make_model")
                or f"{color} {label}".strip()
            )
            plate = attrs.get("plate") or attrs.get("license_plate")
            if plate:
                desc = f"{desc} [plate {plate}]"
                tags.append(str(plate).lower())
            obj_phrases.append(desc)

        if req.ocr_text:
            tags.append("ocr_hit")

        if req.spot_status == "EXTRA_OBJECT":
            subject = ", ".join(obj_phrases) if obj_phrases else "Unattended/extra object"
            caption = f"{subject} left at {req.spot_name} for {req.dwell_sec:.0f}s."
            anomaly = 0.85
            action = f"Dispatch guard to inspect {req.spot_name} for unattended item."
            notable = True
        elif req.spot_status == "DWELLING":
            subject = ", ".join(obj_phrases) if obj_phrases else "Active subject"
            caption = (
                f"{subject} dwelling at {req.spot_name} for {req.dwell_sec:.0f}s "
                f"at {req.timestamp_str}."
            )
            anomaly = 0.8 if req.alerts_triggered else 0.55
            action = f"Verify authorization at {req.spot_name} and review live feed."
            notable = True
        elif req.spot_status == "OCCUPIED":
            subject = ", ".join(obj_phrases) if obj_phrases else "Movement"
            repeat_note = (
                f" (repeat visit #{req.repeat_count})" if req.repeat_count >= 2 else ""
            )
            caption = f"{subject} observed at {req.spot_name}{repeat_note} at {req.timestamp_str}."
            anomaly = 0.55 if req.repeat_count >= 2 or req.alerts_triggered else 0.25
            action = (
                f"Log repeat vehicle entry at {req.spot_name}."
                if req.repeat_count >= 2
                else "Continue monitoring watch spot."
            )
            notable = bool(req.repeat_count >= 2 or req.alerts_triggered)
        elif req.spot_status == "CLEARED":
            caption = f"{req.spot_name} returned to clear state at {req.timestamp_str}."
            anomaly = 0.05
            action = "Log departure and resume baseline watch."
            notable = False
        else:
            caption = f"{req.spot_name} matches baseline with no active detections at {req.timestamp_str}."
            anomaly = 0.02
            action = "No action required."
            notable = False

        if req.ocr_text:
            snippet = req.ocr_text[:72].strip()
            caption = f"{caption} OCR: \"{snippet}\"."

        if req.alerts_triggered:
            tags.append("alert")
            notable = True
            anomaly = max(anomaly, 0.78)
            action = f"Review triggered alert(s) ({', '.join(req.alerts_triggered)}) at {req.spot_name}."

        deduped_tags = list(dict.fromkeys(t for t in tags if t))
        if req.spot_status == "EXTRA_OBJECT":
            reasoning = f"An unexpected object appeared in {req.spot_name} compared to the clear baseline."
        elif req.spot_status == "DWELLING":
            reasoning = f"Someone or something stayed in {req.spot_name} for {req.dwell_sec:.0f} seconds."
        elif req.spot_status == "OCCUPIED" and req.repeat_count >= 2:
            reasoning = f"The same subject returned to {req.spot_name} for visit {req.repeat_count}."
        elif req.spot_status == "OCCUPIED":
            reasoning = f"Movement was spotted inside {req.spot_name}."
        elif req.spot_status == "CLEARED":
            reasoning = f"{req.spot_name} returned to its normal clear state."
        else:
            reasoning = f"{req.spot_name} looks normal with no unusual activity."
        return VlmContextResponse(
            caption=caption,
            anomaly_score=round(anomaly, 3),
            is_notable=notable,
            tags=deduped_tags,
            recommended_action=action,
            reasoning=reasoning,
            used_llm=False,
            model_used="deterministic-fallback",
            latency_ms=round(latency_ms, 2),
        )
