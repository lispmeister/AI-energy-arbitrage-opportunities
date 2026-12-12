"""Download EIA-860 (annual, final 2025), EIA-860M (latest monthly) and EIA-923 (2025) bulk files."""
import argparse
from common import download, extract_zip, validate_zip, validate_xlsx, RAW

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--refresh", action="store_true", help="accept changed publisher bytes and preserve the prior snapshot")
args = parser.parse_args()

LIC = "US federal government data (EIA)"
z860 = download("https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip", RAW / "eia860/eia8602025.zip", LIC, "EIA-860 final 2025 data, released 2026-09-10", validator=lambda p: validate_zip(p, ["2___Plant_Y2025.xlsx", "3_1_Generator_Y2025.xlsx"]), refresh=args.refresh)
extract_zip(z860, RAW / "eia860/extracted")
download("https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx", RAW / "eia860m/october_generator2026.xlsx", LIC, "EIA-860M October 2026 (released 2026-11-24)", validator=validate_xlsx, refresh=args.refresh)
z923 = download("https://www.eia.gov/electricity/data/eia923/xls/f923_2025.zip", RAW / "eia923/f923_2025.zip", LIC, "EIA-923 2025", validator=lambda p: validate_zip(p, ["EIA923_Schedules_2_3_4_5_M_12_2025_Final.xlsx"]), refresh=args.refresh)
extract_zip(z923, RAW / "eia923/extracted")
print("ok")
