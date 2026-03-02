"""ElevenLabs / deAPI TTS + macOS say fallback."""

from pathlib import Path

import requests

from .config import VOICE_ID_EN, VOICE_ID_HI, get_elevenlabs_key, get_deapi_key, run_cmd
from .log import log
from .retry import with_retry


@with_retry(max_retries=3, base_delay=2.0)
def _call_elevenlabs(script: str, voice_id: str, api_key: str) -> bytes:
    """Call ElevenLabs TTS API and return audio bytes."""
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={
            "text": script,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.4,
                "similarity_boost": 0.85,
                "style": 0.3,
                "use_speaker_boost": True,
            },
        },
        timeout=60,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
    return r.content


def _say_fallback(script: str, out_dir: Path) -> Path:
    """macOS 'say' fallback TTS."""
    out_path = out_dir / "voiceover_say.aiff"
    mp3_path = out_dir / "voiceover_say.mp3"
    run_cmd(["say", "-o", str(out_path), script])
    run_cmd([
        "ffmpeg", "-i", str(out_path), "-acodec", "libmp3lame",
        str(mp3_path), "-y", "-loglevel", "quiet",
    ])
    return mp3_path


def generate_voiceover(script: str, out_dir: Path, lang: str = "en") -> Path:
    """Generate voiceover via deAPI (if key set), ElevenLabs, or macOS 'say' fallback."""
    out_path = out_dir / f"voiceover_{lang}.mp3"
    deapi_key = get_deapi_key()
    elevenlabs_key = get_elevenlabs_key()

    if deapi_key:
        log(f"Generating {lang} voiceover via deAPI...")
        try:
            from .deapi_client import txt2audio
            txt2audio(deapi_key, script, out_path, lang=lang)
            log(f"Voiceover saved: {out_path.name}")
            return out_path
        except Exception as e:
            log(f"deAPI TTS failed: {e} — trying ElevenLabs fallback")
            if elevenlabs_key:
                pass  # fall through to ElevenLabs
            else:
                return _say_fallback(script, out_dir)

    if elevenlabs_key:
        voice_id = VOICE_ID_HI if lang == "hi" else VOICE_ID_EN
        log(f"Generating {lang} voiceover via ElevenLabs...")
        try:
            audio_bytes = _call_elevenlabs(script, voice_id, elevenlabs_key)
            out_path.write_bytes(audio_bytes)
            log(f"Voiceover saved: {out_path.name}")
            return out_path
        except Exception as e:
            log(f"ElevenLabs failed: {e} — using 'say' fallback")
            return _say_fallback(script, out_dir)

    log("No deAPI or ElevenLabs key — using macOS 'say' fallback")
    return _say_fallback(script, out_dir)
