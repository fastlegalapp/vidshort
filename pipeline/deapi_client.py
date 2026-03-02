"""deAPI.ai client — text-to-image, text-to-speech, and polling."""

import time
from pathlib import Path

import requests

from .log import log

DEAPI_BASE = "https://api.deapi.ai"
DEFAULT_IMG_MODEL = "Flux1schnell"
DEFAULT_TTS_MODEL = "Kokoro"


def _poll_until_done(api_key: str, request_id: str, timeout: int = 300) -> dict:
    """Poll request-status until done or error."""
    url = f"{DEAPI_BASE}/api/v1/client/request-status/{request_id}"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    start = time.time()
    while time.time() - start < timeout:
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json().get("data", {})
        status = data.get("status")
        if status == "done":
            return data
        if status == "error":
            raise RuntimeError(f"deAPI job failed: {data.get('message', 'unknown')}")
        time.sleep(2)
    raise TimeoutError(f"deAPI job {request_id} did not complete in {timeout}s")


def txt2img(api_key: str, prompt: str, output_path: Path, model: str = DEFAULT_IMG_MODEL) -> None:
    """Generate image from text, save to output_path."""
    url = f"{DEAPI_BASE}/api/v1/client/txt2img"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "application/json"}
    payload = {
        "prompt": prompt,
        "model": model,
        "width": 768,
        "height": 768,
        "guidance": 7.5,
        "steps": 8,
        "seed": int(time.time() * 1000) % (2**31),
    }
    r = requests.post(url, json=payload, headers=headers, timeout=60)
    r.raise_for_status()
    request_id = r.json().get("data", {}).get("request_id")
    if not request_id:
        raise RuntimeError("deAPI txt2img: no request_id")
    result = _poll_until_done(api_key, request_id)
    result_url = result.get("result_url")
    if not result_url:
        raise RuntimeError("deAPI txt2img: no result_url")
    img_r = requests.get(result_url, timeout=60)
    img_r.raise_for_status()
    output_path.write_bytes(img_r.content)


def txt2audio(
    api_key: str,
    text: str,
    output_path: Path,
    lang: str = "en",
    model: str = DEFAULT_TTS_MODEL,
) -> None:
    """Generate speech from text, save to output_path."""
    url = f"{DEAPI_BASE}/api/v1/client/txt2audio"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "Accept": "application/json"}
    lang_map = {"en": "en-us", "hi": "hi-in"}
    voice_map = {"en": "af_sky", "hi": "af_sky"}  # Kokoro voice; fallback to same
    payload = {
        "text": text,
        "model": model,
        "voice": voice_map.get(lang, "af_sky"),
        "lang": lang_map.get(lang, "en-us"),
        "speed": 1.0,
        "format": "mp3",
        "sample_rate": 24000,
    }
    r = requests.post(url, json=payload, headers=headers, timeout=60)
    r.raise_for_status()
    request_id = r.json().get("data", {}).get("request_id")
    if not request_id:
        raise RuntimeError("deAPI txt2audio: no request_id")
    result = _poll_until_done(api_key, request_id)
    result_url = result.get("result_url")
    if not result_url:
        raise RuntimeError("deAPI txt2audio: no result_url")
    audio_r = requests.get(result_url, timeout=60)
    audio_r.raise_for_status()
    output_path.write_bytes(audio_r.content)
