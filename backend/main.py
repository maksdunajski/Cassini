import asyncio
import json
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from fetch_copernicus import update_satellite_data

# How often to refresh Sentinel-1 data via openEO. Sentinel-1 satellites pass
# over Oslo every 1–6 days, so refreshing more frequently doesn't yield new data
# but does burn Copernicus quota. 30 min is a safe demo cadence.
SATELLITE_REFRESH_INTERVAL_S = 30 * 60


async def satellite_refresh_loop():
    while True:
        try:
            print("[satellite] refreshing Sentinel-1 data...")
            await asyncio.to_thread(update_satellite_data)
        except Exception as e:
            print(f"[satellite] refresh failed: {e}")
        await asyncio.sleep(SATELLITE_REFRESH_INTERVAL_S)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(satellite_refresh_loop())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)

# Allow frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global variable to store the latest KINEIS IoT reading
latest_iot_moisture = 75.0

# Cache last successful rain forecast so transient Open-Meteo timeouts
# don't crash the endpoint (and trigger CORS errors on 500s).
last_forecast_rain = 0.0

@app.get("/")
async def root():
    return {
        "service": "SewerCast API",
        "endpoints": ["/api/risk-scores", "/api/iot-webhook", "/docs"],
    }

# KINEIS Webhook endpoint
@app.post("/api/iot-webhook")
async def receive_kineis_data(request: Request):
    global latest_iot_moisture
    data = await request.json()
    # Parse this based on how KINEIS formats the JSON
    print(f"Received IoT Data: {data}")
    # Assume data contains {"moisture": 85}
    latest_iot_moisture = data.get("moisture", latest_iot_moisture)
    return {"status": "success"}

@app.get("/api/risk-scores")
async def get_risk_scores():
    global last_forecast_rain
    # 1. Fetch real Weather Forecast (Oslo coordinates as example).
    #    On timeout / network error, fall back to the cached value so we
    #    don't return 500 (which would also break CORS).
    lat, lon = 59.9139, 10.7522
    weather_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&daily=precipitation_sum&timezone=Europe/Berlin"

    forecast_rain = last_forecast_rain
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(weather_url)
            weather_data = resp.json()
        precip_series = weather_data.get('daily', {}).get('precipitation_sum', [])
        if len(precip_series) > 1 and precip_series[1] is not None:
            forecast_rain = precip_series[1]
            last_forecast_rain = forecast_rain
    except (httpx.HTTPError, ValueError) as e:
        print(f"weather fetch failed, using cached {last_forecast_rain}mm: {e}")
    
    # 2. READ REAL SENTINEL-1 DATA FROM OPENEO CACHE
    try:
        with open("copernicus_cache.json", "r") as f:
            cache_data = json.load(f)
            satellite_moisture = cache_data.get("satellite_moisture_pct", 50.0)
    except FileNotFoundError:
        # Fallback just in case the openEO script hasn't run yet
        satellite_moisture = 50.0
    
    # 3. Combined risk model: saturated soil can't absorb rain → runoff floods sewers.
    #    Sensor weighted higher than satellite — it's a real local point measurement,
    #    satellite is a regional average.
    soil_saturation = (latest_iot_moisture * 0.6) + (satellite_moisture * 0.4)
    runoff_coef = 0.3 + 0.7 * (soil_saturation / 100)  # urban surfaces always shed ~30%
    effective_rain = forecast_rain * runoff_coef
    risk_score = (soil_saturation * 0.4) + (min(effective_rain, 50) * 1.2)
    risk_score = min(round(risk_score, 1), 100.0)

    # Define Outfall locations (Hardcoded for MVP). All three share the combined score
    # but live at different coordinates so the map shows the city-wide risk picture.
    outfalls = [
        {"id": 1, "name": "Central River Outfall A", "lat": 59.9130, "lng": 10.7500, "risk": risk_score, "type": "combined_sewer"},
        {"id": 2, "name": "East Bank Outfall B", "lat": 59.9150, "lng": 10.7600, "risk": risk_score, "type": "combined_sewer"},
        {"id": 3, "name": "KINEIS IoT Monitored Outfall", "lat": 59.9100, "lng": 10.7450, "risk": risk_score, "type": "sensor_equipped"},
    ]

    return {
        "city": "Oslo",
        "forecast_rain_mm": forecast_rain,
        "satellite_moisture_pct": satellite_moisture,
        "latest_iot_moisture_pct": latest_iot_moisture,
        "soil_saturation_pct": round(soil_saturation, 1),
        "effective_rain_mm": round(effective_rain, 1),
        "combined_risk_pct": risk_score,
        "outfalls": outfalls,
    }
