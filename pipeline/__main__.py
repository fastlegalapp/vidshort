"""CLI entry point — python -m pipeline."""

import argparse
import sys
import time
from pathlib import Path

from .config import CONFIG_FILE, DRAFTS_DIR, MEDIA_DIR, check_ffmpeg, run_setup
from .log import log, set_verbose


def cmd_draft(args):
    from .draft import generate_draft
    from .state import PipelineState
    import json

    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    job_id = str(int(time.time()))
    lang = getattr(args, "lang", "en")

    print(f"\n  Drafting: {args.news} ({lang.upper()})\n")
    draft = generate_draft(args.news, getattr(args, "context", ""), lang=lang)
    draft["job_id"] = job_id

    out_path = DRAFTS_DIR / f"{job_id}.json"
    state = PipelineState(draft)
    state.complete_stage("research")
    state.complete_stage("draft")
    state.save(out_path)

    print(f"\n  Draft saved: {out_path}")
    script_key = "script_hi" if lang == "hi" else "script"
    script_text = draft.get(script_key) or draft.get("script", "")
    print(f"\n  Script:\n{script_text}")
    print(f"\n  Title: {draft.get('youtube_title', '')}")
    print(f"\n  B-roll prompts:")
    for i, p in enumerate(draft.get("broll_prompts", [])):
        print(f"  {i+1}. {p}")

    return out_path


def cmd_produce(args):
    from .broll import generate_broll
    from .voiceover import generate_voiceover
    from .captions import generate_captions
    from .music import select_and_prepare_music
    from .assemble import assemble_video
    from .state import PipelineState
    import json
    import shutil

    ok, err = check_ffmpeg()
    if not ok:
        raise RuntimeError(err)

    if not args.draft:
        raise ValueError("Draft path is required")
    draft_path = Path(args.draft)
    if not draft_path.exists():
        raise ValueError(f"Draft file not found: {draft_path}")
    try:
        draft = json.loads(draft_path.read_text())
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid draft JSON: {e}")
    job_id = draft.get("job_id")
    if not job_id:
        raise ValueError("Draft missing job_id")
    lang = args.lang
    state = PipelineState(draft)

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    work_dir = MEDIA_DIR / f"work_{job_id}_{lang}"
    work_dir.mkdir(exist_ok=True)

    force = getattr(args, "force", False)
    script = getattr(args, "script", None)
    if not script:
        script = draft.get("script_hi") or draft.get("scriptHi") if lang == "hi" else draft.get("script")
        if (not script or not str(script).strip()) and lang == "hi":
            script = draft.get("script")  # fallback: use English script for Hindi
    script = str(script).strip() if script else ""
    if not script:
        raise ValueError(
            f"No script found for lang={lang}. "
            "Ensure the draft has 'script' (or 'script_hi' for Hindi). Re-run draft if needed."
        )

    print(f"\n  Producing {lang.upper()} video for job {job_id}")

    # B-roll
    if force or not state.is_done("broll"):
        prompts = draft.get("broll_prompts") or ["Cinematic landscape"] * 3
        if not isinstance(prompts, list) or len(prompts) < 1:
            prompts = ["Cinematic landscape"] * 3
        frames = generate_broll(prompts[:3], work_dir)
        if not frames:
            raise ValueError("B-roll generation produced no frames")
        state.complete_stage("broll", {"frames": [str(f) for f in frames]})
    else:
        log("Skipping b-roll (already done)")
        frames = [Path(f) for f in (state.get_artifact("broll", "frames") or []) if f]
        if not frames:
            raise ValueError("No b-roll frames in state; use --force to regenerate")

    # Voiceover
    if force or not state.is_done("voiceover"):
        vo_path = generate_voiceover(script, work_dir, lang)
        if not vo_path or not Path(vo_path).exists():
            raise ValueError("Voiceover generation failed — no output file")
        state.complete_stage("voiceover", {"path": str(vo_path)})
    else:
        log("Skipping voiceover (already done)")
        vo = state.get_artifact("voiceover", "path")
        if not vo:
            raise ValueError("Voiceover artifact path is missing; use --force to regenerate")
        vo_path = Path(vo)

    # Whisper + Captions (pass script for Hindi to bias Devanagari, avoid Urdu)
    if force or not state.is_done("captions"):
        captions_result = generate_captions(vo_path, work_dir, lang, script_hint=script if lang == "hi" else None)
        state.complete_stage("captions", {
            "srt_path": str(captions_result.get("srt_path", "")),
            "ass_path": str(captions_result.get("ass_path", "")),
        })
    else:
        log("Skipping captions (already done)")
        captions_result = {
            "srt_path": state.get_artifact("captions", "srt_path") or "",
            "ass_path": state.get_artifact("captions", "ass_path") or "",
        }

    # Music
    if force or not state.is_done("music"):
        music_result = select_and_prepare_music(vo_path, work_dir)
        state.complete_stage("music", {
            "track_path": str(music_result.get("track_path", "")),
            "duck_filter": music_result.get("duck_filter", ""),
        })
    else:
        log("Skipping music (already done)")
        music_result = {
            "track_path": state.get_artifact("music", "track_path") or "",
            "duck_filter": state.get_artifact("music", "duck_filter") or "",
        }

    # Assemble
    if force or not state.is_done("assemble"):
        video_path = assemble_video(
            frames=frames,
            voiceover=vo_path,
            out_dir=work_dir,
            job_id=job_id,
            lang=lang,
            ass_path=captions_result.get("ass_path"),
            music_path=music_result.get("track_path"),
            duck_filter=music_result.get("duck_filter"),
        )
        state.complete_stage("assemble", {"video_path": str(video_path)})
    else:
        log("Skipping assembly (already done)")
        vp = state.get_artifact("assemble", "video_path")
        if not vp:
            raise ValueError("Assemble artifact path is missing; use --force to regenerate")
        video_path = Path(vp)

    # Save SRT to media dir
    srt_path = captions_result.get("srt_path")
    if srt_path and Path(srt_path).exists():
        final_srt = MEDIA_DIR / f"pipeline_{job_id}_{lang}.srt"
        shutil.copy(srt_path, final_srt)
        draft[f"srt_{lang}"] = str(final_srt)

    draft[f"video_{lang}"] = str(video_path)
    state.save(draft_path)

    print(f"\n  Video: {video_path}")
    return video_path


def cmd_upload(args):
    from .upload import upload_to_youtube
    from .thumbnail import generate_thumbnail
    from .state import PipelineState
    import json

    if not args.draft:
        raise ValueError("Draft path is required")
    draft_path = Path(args.draft)
    draft = json.loads(draft_path.read_text())
    lang = args.lang
    state = PipelineState(draft)
    force = getattr(args, "force", False)

    video_path_val = draft.get(f"video_{lang}") or ""
    video_path = Path(video_path_val)
    srt_path_str = draft.get(f"srt_{lang}")
    srt_path = Path(srt_path_str) if srt_path_str else None

    if not video_path.exists():
        print(f"  No produced video found for lang={lang}. Run produce first.")
        sys.exit(1)

    # Thumbnail
    thumb_path = None
    if force or not state.is_done("thumbnail"):
        try:
            thumb_path = generate_thumbnail(draft, MEDIA_DIR)
            state.complete_stage("thumbnail", {"path": str(thumb_path)})
        except Exception as e:
            log(f"Thumbnail generation failed: {e} — uploading without thumbnail")
    else:
        thumb_p = state.get_artifact("thumbnail", "path", "")
        if thumb_p and Path(thumb_p).exists():
            thumb_path = Path(thumb_p)

    # Upload
    if force or not state.is_done("upload"):
        url = upload_to_youtube(video_path, draft, srt_path, lang, thumb_path)
        state.complete_stage("upload", {"url": url})
    else:
        url = state.get_artifact("upload", "url", "")
        log(f"Skipping upload (already done): {url}")

    draft[f"youtube_url_{lang}"] = url
    state.save(draft_path)
    print(f"\n  Live: {url}")
    return url


def cmd_run(args):
    draft_path = cmd_draft(args)
    if args.dry_run:
        print("  Dry run — skipping produce + upload")
        return

    # Monkey-patch args for produce/upload
    class ProduceArgs:
        draft = str(draft_path)
        lang = args.lang
        script = None
        force = False

    video_path = cmd_produce(ProduceArgs())

    class UploadArgs:
        draft = str(draft_path)
        lang = args.lang
        force = False

    url = cmd_upload(UploadArgs())
    print(f"\n  Done! {url}")


def cmd_topics(args):
    from .topics import TopicEngine

    engine = TopicEngine()
    candidates = engine.discover(limit=getattr(args, "limit", 15))

    if not candidates:
        print("  No topics found from enabled sources.")
        return

    print(f"\n  Trending topics ({len(candidates)} found):\n")
    for i, topic in enumerate(candidates, 1):
        score = f" [{topic.trending_score:.2f}]" if topic.trending_score else ""
        print(f"  {i:2d}. [{topic.source}] {topic.title}{score}")
        if topic.summary:
            print(f"      {topic.summary[:100]}")


def main():
    if not CONFIG_FILE.exists():
        print("  First run detected. Running setup...")
        run_setup()

    parser = argparse.ArgumentParser(
        description="YouTube Shorts Pipeline v2 — AI-Native Content Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    sub = parser.add_subparsers(dest="cmd")

    # draft
    p_draft = sub.add_parser("draft", help="Generate script + metadata")
    p_draft.add_argument("--news", required=False, help="Topic/news headline")
    p_draft.add_argument("--lang", default="en", choices=["en", "hi"], help="Script language: en or hi")
    p_draft.add_argument("--context", default="", help="Channel context")
    p_draft.add_argument("--discover", action="store_true", help="Use topic engine instead of --news")
    p_draft.add_argument("--auto-pick", action="store_true", help="Let Claude pick the best topic")
    p_draft.add_argument("--dry-run", action="store_true", help="Draft only, skip produce")

    # produce
    p_produce = sub.add_parser("produce", help="Generate video from draft")
    p_produce.add_argument("--draft", required=True)
    p_produce.add_argument("--lang", default="en", choices=["en", "hi"])
    p_produce.add_argument("--script", default=None, help="Override script text")
    p_produce.add_argument("--force", action="store_true", help="Redo all stages")

    # upload
    p_upload = sub.add_parser("upload", help="Upload to YouTube")
    p_upload.add_argument("--draft", required=True)
    p_upload.add_argument("--lang", default="en", choices=["en", "hi"])
    p_upload.add_argument("--force", action="store_true", help="Re-upload even if done")

    # run (full pipeline)
    p_run = sub.add_parser("run", help="Full pipeline: draft -> produce -> upload")
    p_run.add_argument("--news", required=False, help="Topic/news headline")
    p_run.add_argument("--lang", default="en", choices=["en", "hi"])
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--context", default="")
    p_run.add_argument("--discover", action="store_true")
    p_run.add_argument("--auto-pick", action="store_true")

    # topics
    p_topics = sub.add_parser("topics", help="Discover trending topics")
    p_topics.add_argument("--limit", type=int, default=15, help="Max topics to show")

    args = parser.parse_args()

    if args.verbose:
        set_verbose(True)

    if not args.cmd:
        parser.print_help()
        return

    # Handle --discover flag for draft/run
    if args.cmd in ("draft", "run") and getattr(args, "discover", False):
        from .topics import TopicEngine
        engine = TopicEngine()
        candidates = engine.discover(limit=15)
        if not candidates:
            print("  No trending topics found. Use --news instead.")
            sys.exit(1)

        if getattr(args, "auto_pick", False):
            args.news = engine.auto_pick(candidates)
            print(f"  Auto-picked: {args.news}")
        else:
            print("\n  Trending topics:\n")
            for i, t in enumerate(candidates, 1):
                print(f"  {i:2d}. [{t.source}] {t.title}")
            choice = input("\n  Pick a number (or enter custom topic): ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(candidates):
                args.news = candidates[int(choice) - 1].title
            else:
                args.news = choice
    elif args.cmd in ("draft", "run") and not getattr(args, "news", None):
        print("  Error: --news or --discover required")
        sys.exit(1)

    if args.cmd == "draft":
        cmd_draft(args)
    elif args.cmd == "produce":
        cmd_produce(args)
    elif args.cmd == "upload":
        cmd_upload(args)
    elif args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "topics":
        cmd_topics(args)


if __name__ == "__main__":
    main()
