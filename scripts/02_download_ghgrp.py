"""EPA GHGRP 2023 data summary spreadsheets (multi-year facility list, 2010-2023)."""
import argparse
from common import download, extract_zip, validate_zip, RAW
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--refresh", action="store_true", help="accept changed publisher bytes and preserve the prior snapshot")
args = parser.parse_args()
z = download("https://www.epa.gov/system/files/other-files/2024-10/2023_data_summary_spreadsheets.zip",
             RAW / "ghgrp/2023_data_summary_spreadsheets.zip", "US federal government data (EPA)",
             "GHGRP data summary, reporting years 2010-2023, as of Oct 2024",
             validator=lambda p: validate_zip(p, ["ghgp_data_2023.xlsx", "ghgp_data_by_year_2023.xlsx"]), refresh=args.refresh)
extract_zip(z, RAW / "ghgrp/extracted")
print("ok")
