"""CLI entry point: python -m wiki_preprocessor ./raw_sources/ --project ./my_wiki"""

import argparse
import logging
import sys
from pathlib import Path

from wiki_preprocessor.config import load_config
from wiki_preprocessor.dispatcher import batch_preprocess


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="wiki_preprocessor",
        description="Multimodal preprocessor for LLM Wiki knowledge base",
    )
    parser.add_argument(
        "input_dir",
        type=Path,
        help="Directory containing files to preprocess",
    )
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="Path to llm_wiki project directory (contains raw/sources/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config.yaml (default: ./config.yaml)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually processing",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "--compile",
        action="store_true",
        help="After preprocessing, compile sources into wiki pages via LLM",
    )
    return parser.parse_args(argv)


def trigger_rescan(api_base: str, project_id: str) -> bool:
    """Trigger llm_wiki source rescan via API."""
    if not project_id:
        logging.warning("No llm_wiki project_id configured, skipping rescan")
        return False

    import urllib.request
    import urllib.error

    url = f"{api_base}/api/v1/projects/{project_id}/sources/rescan"
    try:
        req = urllib.request.Request(url, method="POST", data=b"")
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                logging.info("llm_wiki rescan triggered successfully")
                return True
            else:
                logging.warning(f"Rescan returned status {resp.status}")
                return False
    except urllib.error.URLError as e:
        logging.warning(f"Could not reach llm_wiki API at {api_base}: {e}")
        logging.warning("Make sure llm_wiki desktop app is running")
        return False


def main(argv=None):
    args = parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("wiki_preprocessor")

    if not args.input_dir.exists():
        logger.error(f"Input directory not found: {args.input_dir}")
        sys.exit(1)

    config_path = args.config or Path("config.yaml")
    config = load_config(config_path if config_path.exists() else None)

    sources_dir = args.project / "raw" / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Scanning {args.input_dir} ...")

    if args.dry_run:
        from wiki_preprocessor.dispatcher import _get_image_exts, _get_audio_exts
        image_exts = _get_image_exts(config)
        audio_exts = _get_audio_exts(config)
        for f in sorted(args.input_dir.iterdir()):
            if not f.is_file() or f.name.startswith("."):
                continue
            ext = f.suffix.lower()
            if ext in image_exts:
                print(f"  [IMAGE]    {f.name} → {f.stem}.caption.md")
            elif ext in audio_exts:
                print(f"  [AUDIO]    {f.name} → {f.stem}.transcript.md")
            else:
                print(f"  [DOCUMENT] {f.name} → copy as-is")
        return

    results = batch_preprocess(args.input_dir, sources_dir, config)
    logger.info(f"Processed {len(results)} files → {sources_dir}")

    llm_wiki_cfg = config.get("llm_wiki", {})
    trigger_rescan(
        api_base=llm_wiki_cfg.get("api_base", "http://localhost:19828"),
        project_id=llm_wiki_cfg.get("project_id", ""),
    )

    logger.info("Done. Open the project in llm_wiki or Obsidian to view.")

    if args.compile:
        import requests as http_requests
        api_base = llm_wiki_cfg.get("api_base", "http://localhost:19828")
        project_path = str(args.project.resolve())
        try:
            resp = http_requests.post(
                f"{api_base}/api/v1/projects/default/sources/ingest-all",
                json={"projectPath": project_path},
                timeout=600,
            )
            data = resp.json()
            total = data.get("totalSources", 0)
            results_list = data.get("results", [])
            ok_count = sum(1 for r in results_list if not r.get("error"))
            logger.info(f"Compiled {total} sources ({ok_count} succeeded) → {args.project / 'wiki'}")
        except Exception as e:
            logger.error(f"Compilation via Node.js server failed: {e}")
            logger.error("Make sure llm_wiki_server is running: cd llm_wiki_server && npm run dev")


if __name__ == "__main__":
    main()
