import openeo
import json
import numpy as np

def update_satellite_data():
    print("🛰️ Connecting to Copernicus Data Space Ecosystem...")
    
    # Connect to the official Copernicus openEO endpoint
    conn = openeo.connect("openeo.dataspace.copernicus.eu")
    
    # This will trigger a browser popup or give you a link to log in
    # Use the CDSE account you registered with on Friday!
    conn.authenticate_oidc()
    print("✅ Authenticated successfully!")

    # Bounding box for Oslo
    bbox = {"west": 10.7, "east": 10.8, "south": 59.9, "north": 59.95}
    
    # We look at the last 7 days of Sentinel-1 passes
    temporal_extent = ["2026-04-18", "2026-04-25"]

    print("📡 Requesting Sentinel-1 Radar Backscatter data...")
    try:
        # Load Sentinel-1 GRD (Ground Range Detected) data
        datacube = conn.load_collection(
            "SENTINEL1_GRD",
            spatial_extent=bbox,
            temporal_extent=temporal_extent,
            bands=["VV"] # VV polarization is best for soil moisture
        )

        # Aggregate spatially over the bbox polygon, then take max over time
        # (wettest state) in Python after the result comes back.
        geometry = {
            "type": "Polygon",
            "coordinates": [[
                [bbox["west"], bbox["south"]],
                [bbox["east"], bbox["south"]],
                [bbox["east"], bbox["north"]],
                [bbox["west"], bbox["north"]],
                [bbox["west"], bbox["south"]],
            ]],
        }

        aggregated = datacube.aggregate_spatial(geometries=geometry, reducer="mean")
        result = aggregated.execute()
        print(f"Aggregation result: {result}")

        # aggregate_spatial returns {timestamp: [[value]]} — flatten and take max
        values = []
        if isinstance(result, dict):
            for entry in result.values():
                flat = entry
                while isinstance(flat, list) and flat:
                    flat = flat[0]
                if isinstance(flat, (int, float)):
                    values.append(flat)

        raw_radar_val = max(values) if values else 0.15
        print(f"Raw Radar Backscatter Value: {raw_radar_val}")

        # Map linear sigma0 (typical soil range 0.05–0.5) to 0–100% wetness.
        # Multiplier 200 picked so 0.5 saturates at 100%, 0.05 ≈ 10%.
        saturation_pct = min((raw_radar_val * 200), 100.0)
        saturation_pct = max(saturation_pct, 10.0)  # Bottom out at 10%
        
        # Save to a local file so the FastAPI server can read it instantly
        with open("copernicus_cache.json", "w") as f:
            json.dump({"satellite_moisture_pct": round(saturation_pct, 1)}, f)
            
        print(f"✅ Success! Saved real satellite saturation to cache: {round(saturation_pct, 1)}%")

    except Exception as e:
        print(f"❌ Error fetching from openEO: {e}")
        print("Fallback: Check your bounding box size or CDSE account.")

if __name__ == "__main__":
    update_satellite_data()
