"""EPA GHGRP 2023 data summary spreadsheets (multi-year facility list, 2010-2023)."""
import zipfile
from common import download, RAW
z = download("https://www.epa.gov/system/files/other-files/2024-10/2023_data_summary_spreadsheets.zip",
             RAW / "ghgrp/2023_data_summary_spreadsheets.zip", "US federal government data (EPA)",
             "GHGRP data summary, reporting years 2010-2023, as of Oct 2024")
zipfile.ZipFile(z).extractall(RAW / "ghgrp/extracted")
print("ok")
