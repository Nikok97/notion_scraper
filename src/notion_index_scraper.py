# notion_index_scraper.py

import json
from typing import List
from pathlib import Path

from playwright.sync_api import sync_playwright, Page

from utils import (
    capture_song_nodes,
    extract_song_block_ids,
)

# CSS selector used to identify song/title header nodes in the Notion index
HEADER_SELECTOR = (
    'div[style*="white-space: nowrap"]'
    '[style*="overflow: hidden"]'
    '[style*="text-overflow: ellipsis"]'
)


def build_notion_root_url(notion_page_url: str) -> str:
    """
    Given a full Notion page URL, return its root `.site/` URL.
    """
    return notion_page_url.split(".site/", 1)[0] + ".site/"


def collect_song_block_ids(
    page: Page,
    logger,
    error_logger,
) -> List[str]:
    """
    Capture visible song/title nodes from the page and extract their block IDs.
    """
    block_ids: List[str] = []

    try:
        snapshots = capture_song_nodes(page, HEADER_SELECTOR)
        logger.info(
            "Captured %d song nodes", len(snapshots) if snapshots else 0
        )
    except Exception:
        error_logger.error("Failed to capture song nodes", exc_info=True)
        return block_ids

    if not snapshots:
        return block_ids

    for snapshot in snapshots:
        try:
            block_id = extract_song_block_ids(snapshot)
            if block_id:
                block_ids.append(block_id)
        except Exception:
            error_logger.error("Failed to extract block ID", exc_info=True)

    return block_ids


def export_urls_to_json(
    urls: List[str],
    output_path: Path,
    logger,
    error_logger,
) -> None:
    """
    Export a list of URLs to a UTF-8 encoded JSON file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(urls, f, indent=4, ensure_ascii=False)

        logger.info("Saved %d URLs -> %s", len(urls), output_path)
    except Exception:
        error_logger.error("Failed to export URLs to JSON", exc_info=True)


def run_index_scraper(notion_job_url: str, paths_dict, logger, error_logger) -> None:
    """
    Entrypoint.
    """

    notion_root_url = build_notion_root_url(notion_job_url)
    output_file = paths_dict["data_dir"] / "list_of_notion_urls.json"

    # Short-circuit if output already exists
    if output_file.exists():
        logger.info(
            "Index file already exists, skipping index scraper: %s",
            output_file,
        )
        return

    browser = None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()

        page.goto(notion_job_url, timeout=30_000)
        page.wait_for_load_state("domcontentloaded")

        block_ids = collect_song_block_ids(
            page, logger, error_logger
        )
        full_urls = [
            notion_root_url + block_id for block_id in block_ids
        ]

        export_urls_to_json(
            full_urls, output_file, logger, error_logger
        )