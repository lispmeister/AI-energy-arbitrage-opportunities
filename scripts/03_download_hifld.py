"""HIFLD copies that survived the Aug 2025 shutdown of HIFLD Open (ArcGIS REST, paged, 1 request/second).
Transmission lines: services2.arcgis.com/LYMgRMwHfrWWEg3s (74,553 features at check time).
Substations: services.arcgis.com/XG15cJAlne2vxtgt (47,358 features, data last edited May 2018 = stale)."""
import argparse
from common import arcgis_dump, RAW
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--refresh", action="store_true", help="accept changed service bytes and preserve the prior snapshot")
args = parser.parse_args()
LIC = "US government works (HIFLD / DHS; data.gov lists usa.gov/government-works)"
# Feature pages use form-encoded POST in common.arcgis_dump so long ID lists do not
# exceed ArcGIS front-end URL limits; the ID inventory remains a complete GET query.
arcgis_dump("https://services2.arcgis.com/LYMgRMwHfrWWEg3s/arcgis/rest/services/HIFLD_US_Electric_Power_Transmission_Lines/FeatureServer/0",
            RAW / "hifld/hifld_transmission_lines.json", out_fields="ID,TYPE,STATUS,OWNER,VOLTAGE,VOLT_CLASS,INFERRED,SUB_1,SUB_2,SOURCEDATE",
            license=LIC, notes="geometry simplified (maxAllowableOffset=0.0005 deg, precision 5)", page=500,
            extra={"maxAllowableOffset": 0.0005, "geometryPrecision": 5}, refresh=args.refresh)
arcgis_dump("https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/Electric_Substations/FeatureServer/0",
            RAW / "hifld/hifld_substations_2018.json", out_fields="OBJECTID,NAME,CITY,STATE,LINES,MAX_VOLTAG,MIN_VOLTAG,LATITUDE,LONGITUDE,SOURCE,DATE",
            license=LIC, notes="stale copy, data last edited 2018-05", page=500, refresh=args.refresh)
print("ok")
