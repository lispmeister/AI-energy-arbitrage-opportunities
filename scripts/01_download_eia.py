"""Download EIA-860 (annual, final 2025), EIA-860M (latest monthly) and EIA-923 (2025) bulk files."""
import zipfile
from common import download, RAW

LIC = "US federal government data (EIA)"
z860 = download("https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip", RAW / "eia860/eia8602025.zip", LIC, "EIA-860 final 2025 data, released 2026-09-10")
zipfile.ZipFile(z860).extractall(RAW / "eia860/extracted")
download("https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx", RAW / "eia860m/october_generator2026.xlsx", LIC, "EIA-860M October 2026 (released 2026-11-24)")
z923 = download("https://www.eia.gov/electricity/data/eia923/xls/f923_2025.zip", RAW / "eia923/f923_2025.zip", LIC, "EIA-923 2025")
zipfile.ZipFile(z923).extractall(RAW / "eia923/extracted")
print("ok")
