# main.py

import json

from notion_run_crawler import run_crawler
from notion_index_scraper import run_index_scraper
from utils import (
    setup_loggers,
    setup_directories_pathlib,
    list_of_present_in_dir_json_files_compiler,
    load_urls,
)

# Entry point
if __name__ == "__main__":

    # Resolve project directory structure
    paths_dict = setup_directories_pathlib()

    # Load runtime configuration
    config_path = paths_dict["base_dir"] / "config.json"
    with open(config_path) as f:
        config = json.load(f)
        notion_job_url = config["job_url"]

    # Initialize logging
    logger, error_logger = setup_loggers()

    # Generate Notion page URLs JSON from the index page
    run_index_scraper(
        notion_job_url,
        paths_dict,
        logger,
        error_logger,
    )

    # Build list of JSON files already present in the data directory
    list_of_files = list_of_present_in_dir_json_files_compiler(
        paths_dict["data_dir"]
    )
    if not list_of_files:
        error_logger.error("JSON list building failed")
        raise RuntimeError

    # Load URLs from collected JSON files
    list_of_urls = load_urls(
        paths_dict["data_dir"], list_of_files
    )
    if not list_of_urls:
        error_logger.error("URL list building failed")
        raise RuntimeError

    # Crawl each generated Notion page and download PDFs
    run_crawler(
        list_of_urls,
        paths_dict,
        logger,
        error_logger,
    )
