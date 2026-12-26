#utils.py

import time
import json
import requests
import random
import logging

from pathlib import Path
from bs4 import BeautifulSoup

def setup_loggers():
    """
    Sets up a general logger and an error logger, with corresponding handlers and levels.
    """

    # Get the root logger (used by logging.info, logging.warning, etc.)
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # Add a file handler only if one does not already exist
    if not logger.handlers:
        handler = logging.FileHandler('crawler.log')

        # Define the log format
        formatter = logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s'
        )
        handler.setFormatter(formatter)

        #Attach the handler to the root logger
        logger.addHandler(handler)

    # Create / get a named logger dedicated to errors
    error_logger = logging.getLogger('error_logger')
    error_logger.setLevel(logging.ERROR)

    # Prevent error logs from propagating to the root logger
    error_logger.propagate = False

    # Add an error file handler only once
    if not error_logger.handlers:
        error_handler = logging.FileHandler('crawler_errors.log')
        error_handler.setLevel(logging.ERROR)

        # Reuse the same formatting style for consistency
        error_formatter = logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s'
        )
        error_handler.setFormatter(error_formatter)

        # Attach the handler to the error logger
        error_logger.addHandler(error_handler)

    # Return both loggers for use
    return logger, error_logger

def setup_directories_pathlib():

    try:
        SCRIPT_PATH = Path(__file__).resolve()
        CURRENT_DIR = SCRIPT_PATH.parent
        BASE_DIR = CURRENT_DIR.parent
        DATA_DIR = BASE_DIR / "data"
        OUTPUT_DIR = DATA_DIR / "output"
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        paths_dict = {
            "script_path": SCRIPT_PATH,
            "current_dir": CURRENT_DIR,
            "base_dir": BASE_DIR,
            "data_dir": DATA_DIR,
            "output_dir": OUTPUT_DIR
        }
    except Exception as e:
        print(f"Could not create required directories: error {e}")
        raise RuntimeError

    return paths_dict

def list_of_present_dir_html_files_compiler(directory):
    return list(Path(directory).glob("*.html"))

def list_of_present_in_dir_json_files_compiler(directory):
    """
    Returns a list of json files (no re pattern) present in passed directory.
    """
    list_of_files = [f.name for f in directory.iterdir() if f.suffix == ".json"]
    return list_of_files

def load_urls(path, list_of_files) -> list[str] | None:
    list_of_urls = []
    for json_file in list_of_files:
        file_path = path / json_file
        with open(file_path, "r", encoding="utf-8") as f:
            json_exported_data = json.load(f)
            try:
                list_of_urls.extend(json_exported_data)
            except Exception:
                print(f"Failed loading {json_file}")
                return None
    return list_of_urls

def countdown_sleep_timer(waiting_time):
    remaining = int(waiting_time)

    while remaining > 0:
        print(f"Waiting… {remaining} seconds remaining".ljust(40), end="\r", flush=True)
        time.sleep(1)
        remaining -= 1
    print() # move to clean line
    print("Waiting… done.            ")


def extract_song_block_ids (html: str):

    soup = BeautifulSoup(html, "html.parser")

    rows = soup.find_all(
        "div",
        attrs={
            "data-block-id": True,
            "class": lambda c: c and "notion-collection-item" in c
        }) # type: ignore

    for row in rows:
        block_id = row.get("data-block-id")
        if block_id:
            clean_block_id = block_id.replace("-", "")
            return clean_block_id
        else:
            return None

def extract_notion_child_sites_id(page) -> str | None:
    rows = page.locator(
        'div[data-block-id][class*="notion-collection-item"]'
    )

    count = rows.count()
    for i in range(count):
        block_id = rows.nth(i).get_attribute("data-block-id")
        if block_id:
            clean_block_id = block_id.replace("-", "")
            return clean_block_id
        else:
            return None


def capture_song_nodes(page, header_selector, pause=2, max_scrolls=15) -> list[str] | None:
    try:
        snapshots = []
        seen = set()
        page.click("body", force=True)

        for scroll in range(max_scrolls):
            print(f"{scroll} of {max_scrolls}")
            headers = page.query_selector_all(header_selector)

            for header in headers:
                html = header.evaluate("""
                    el => {
                        const parent = el.closest('div.notion-page-block');
                        return parent ? parent.outerHTML : null;
                    }
                """)
                if html and html not in seen:
                    seen.add(html)
                    snapshots.append(html)
                    header.scroll_into_view_if_needed(timeout=5000)
                    time.sleep(pause)

            page.keyboard.press("PageDown")
            time.sleep(pause)

        return snapshots

    except Exception:
        return None

def process_notion_page(page, 
                        paths_dict, 
                        logger, 
                        error_logger):
    """
    Extracts and downloads PDF attachments from a single Notion page.

    Assumes:
    - PDFs are exposed via clickable blocks
    - Clicking a PDF opens it in a new popup tab
    """

    # Wait until the page title (song name) is available
    page.wait_for_selector("h1.content-editable-leaf-rtl", timeout=15000)
    song_page_url = page.url

    # Try to extract the song name from the Notion page header
    try:
        song_name = (
            page.locator("h1.content-editable-leaf-rtl")
            .first
            .inner_text()
            .strip()
        )
    except Exception:
        # Fallback to page title if header is missing
        song_name = page.title().strip()

    # Sanitize name for filesystem usage
    safe_name = "".join(
        c for c in song_name if c.isalnum() or c in " _-()"
    )

    # Locate all visible PDF blocks on the page
    pdf_blocks = page.locator("text=/\\.pdf$/i")
    pdf_count = pdf_blocks.count()
    logger.info(f"Found {pdf_count} PDF(s) for song '{song_name}'")

    # If song page's PDF count is 0, register it
    if pdf_count == 0:
        return {
            "song_name": safe_name,
            "url": song_page_url
        }

    # Process each PDF block individually
    for i in range(pdf_count):
        pdf_page = None

        try:
            # Expect a popup tab to open when clicking the PDF block
            with page.expect_popup() as popup_info:
                clickable = (
                    pdf_blocks
                    .nth(i)
                    .locator(
                        "xpath=ancestor-or-self::*[@role='button' or @tabindex]"
                    )
                    .first
                )
                clickable.click(force=True)

            pdf_page = popup_info.value
            pdf_page.wait_for_load_state(
                "domcontentloaded", timeout=15000
            )

            # Extract the PDF URL from the popup tab
            pdf_url = pdf_page.url
            if not pdf_url.startswith("http"):
                logger.info(
                    f"Invalid PDF URL for block {i+1}, skipping"
                )
                pdf_page.close()
                continue

            # Derive filename from URL
            pdf_filename = pdf_url.split("/")[-1].split("?")[0] or f"{safe_name}_{i+1}.pdf"

            # Create PDF filenames
            pdf_file_folder = paths_dict['output_dir'] / safe_name
            pdf_file_folder.mkdir(parents=True, exist_ok=True)

            # Download the PDF via requests
            logger.info(f"Downloading: {pdf_filename}")
            response = requests.get(
                pdf_url,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=30,
            )
            response.raise_for_status()

            # Write PDF to disk
            with open(pdf_file_folder / pdf_filename, "wb") as f:
                f.write(response.content)

            logger.info(f"PDF downloaded: {pdf_filename}")

            # Random delay between individual PDF downloads
            wait_time = random.uniform(3, 6)
            countdown_sleep_timer(wait_time)

        except KeyboardInterrupt:
            raise

        except Exception:
            error_logger.error(
                f"Error processing PDF block {i+1}",
                exc_info=True,
            )
            continue

        finally:
            # Ensure popup tab is always closed
            if pdf_page and not pdf_page.is_closed():
                pdf_page.close()

    # Return 1 as success signal
    return 1
