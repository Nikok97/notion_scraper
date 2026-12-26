# notion_crawler.py

import random
import json

from playwright.sync_api import sync_playwright
from utils import countdown_sleep_timer, process_notion_page


def run_crawler(urls, paths_dict, logger, error_logger, stop_number = 0):
    """
    Main crawler loop.

    - Launches Playwright browser
    - Iterates over Notion URLs
    - Delegates page-level work to process_notion_page
    - Applies pacing between pages
    """

    crawl_completed = False
    browser = None
    dict_of_empty_songs = dict()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()

            # Loop through the list of URLs
            for idx, url in enumerate(urls, start=1):
                logger.info(
                    f"[{idx}/{len(urls)}] Processing URL: {url}"
                )

                try:
                    page.goto(url, timeout=30000)
                    page.wait_for_load_state(
                        "domcontentloaded", timeout=15000
                    )

                    result = process_notion_page(
                        page=page,
                        paths_dict=paths_dict,
                        logger=logger,
                        error_logger=error_logger,
                    )

                    if not result:
                        logger.warning(
                            f"No output for URL: {url}"
                        )

                    if isinstance(result, dict):
                        dict_of_empty_songs[result["song_name"]] = result["url"]

                except KeyboardInterrupt:
                    raise

                except Exception:
                    error_logger.error(
                        f"Failed processing URL: {url}",
                        exc_info=True,
                    )
                    continue

                # Short delay between pages
                wait_time = random.uniform(5, 8)
                countdown_sleep_timer(wait_time)

                # Optional stop for test runs
                if stop_number > 0 and idx == stop_number:
                    break

            crawl_completed = True
            if crawl_completed:
                logger.info("Crawler finished successfully")

            # Write registry of empty songs
            try:
                with open(paths_dict['output_dir'] / 'dict_of_empty_songs.json', "w", encoding="utf-8") as f:
                    json.dump(dict_of_empty_songs, f, indent=4, ensure_ascii=False)
            except Exception:
                error_logger.error("Failed to write empty URLs to JSON", exc_info=True)

    finally:
        # Ensure browser is closed even if errors occur
        try:
            if browser:
                browser.close()
        except Exception:
            error_logger.error(
                "Error closing browser", exc_info=True
            )




