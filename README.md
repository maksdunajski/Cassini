# SewerCast

Sewer overflow risk monitor for Oslo. Combines a real-time soil moisture sensor (Arduino + KINEIS satellite IoT), Sentinel-1 SAR satellite data via Copernicus openEO, and Open-Meteo rainfall forecasts into a single risk score, visualized on a Leaflet map.

## Project Structure

```
Cassini/
├── arduino/
│   └── sewercast_node/
│       └── sewercast_node.ino     # Arduino sketch: reads soil moisture, sends to KINEIS
├── backend/
│   ├── main.py                    # FastAPI server (risk model + webhook)
│   ├── serial_bridge.py           # Reads Arduino over USB serial, POSTs to webhook
│   ├── fetch_copernicus.py        # Pulls Sentinel-1 backscatter from Copernicus openEO
│   └── copernicus_cache.json      # Cached satellite reading (auto-refreshed every 30 min)
├── sewercast/                     # React + Vite + Leaflet frontend
│   ├── src/App.jsx                # Map UI, polls /api/risk-scores every 3 s
│   └── package.json
├── requirements.txt               # Python dependencies
├── PRESENTATION.md                # Project pitch / slides content
└── README.md
```

### Data flow

```
Arduino (moisture sensor) ──USB serial──> serial_bridge.py ──HTTP POST──> FastAPI /api/iot-webhook
                                                                                │
Copernicus openEO (Sentinel-1) ──> fetch_copernicus.py ──> copernicus_cache.json
                                                                                │
Open-Meteo (rainfall forecast) ─────────────────────────────────────────────────┤
                                                                                ▼
                                                                      FastAPI /api/risk-scores
                                                                                │
                                                                                ▼
                                                                  React frontend (Leaflet map)
```

## Arduino Connections

Capacitive/resistive soil moisture sensor wired to an Arduino with a KINEIS dev kit module:

| Sensor pin | Arduino pin | Notes                                      |
|------------|-------------|--------------------------------------------|
| VCC        | 5V          | Power                                      |
| GND        | GND         | Ground                                     |
| AO         | A0          | Analog output (0–1023, low = wet)          |
| DO         | D2          | Digital threshold output (unused in logic) |

KINEIS module:
- Connected via `Serial1` (TX1/RX1) at 9600 baud — exact wiring depends on your KINEIS dev kit, see its documentation.
- The Arduino prints `Soil Moisture: NN%` to USB serial (debug + ingestion by `serial_bridge.py`) and sends `AT+SEND=NN` to the KINEIS module.

Calibration in `serial_bridge.py`: dry ≈ 1023, fully wet (in water) ≈ 430. Adjust if your sensor differs.

## How to Launch the Entire Project

You'll need **four** processes running. Use four terminals (or a tmux/Windows Terminal split).

### Prerequisites

- Python 3.11+
- Node.js 18+
- Arduino IDE
- A Copernicus Data Space Ecosystem (CDSE) account for satellite data
- Soil moisture sensor wired to an Arduino (see above)

### 1. Flash the Arduino

1. Open `arduino/sewercast_node/sewercast_node.ino` in the Arduino IDE.
2. Select your board and port.
3. Upload. Open the Serial Monitor at 9600 baud to confirm it prints `Soil Moisture: NN%`.
4. Note the COM port (e.g. `COM5` on Windows, `/dev/ttyUSB0` on Linux, `/dev/cu.usbmodem*` on macOS).

### 2. Backend — FastAPI server

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r ../requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

On startup, `main.py` kicks off a background loop that calls `fetch_copernicus.py` every 30 minutes. The first run will prompt you to authenticate with your CDSE account in the browser.

### 3. Serial bridge — Arduino → backend webhook

In a new terminal (with the same `.venv` activated):

```bash
cd backend
python serial_bridge.py --port COM5
```

Replace `COM5` with your Arduino's port. The bridge reads moisture lines from the Arduino and POSTs them to `http://localhost:8000/api/iot-webhook`.

### 4. Frontend — React app

In a new terminal:

```bash
cd sewercast
npm install
npm run dev
```

Open the URL Vite prints (usually http://localhost:5173). The map polls the backend every 3 seconds and updates the outfall risk markers live.

### Verifying it works

- Backend health: open http://localhost:8000/ — should return the service JSON.
- Live data: open http://localhost:8000/api/risk-scores — `latest_iot_moisture_pct` should change as you wet/dry the sensor.
- Frontend: the "IoT Soil Moisture" stat card should track the sensor in near real time.
