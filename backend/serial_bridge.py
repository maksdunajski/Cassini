"""Read soil moisture from Arduino over USB serial and POST to the SewerCast webhook.

Mirrors the KINEIS satellite flow locally so the backend stays unchanged.
Run alongside `uvicorn main:app`:

    python serial_bridge.py --port COM5
"""
import argparse
import re
import sys
import time

import httpx
import serial
from serial.serialutil import SerialException

# Match either:
#   "Soil Moisture: 47%"           -> direct percent
#   "Analog (AO): 564 ..."          -> raw 0-1023 ADC reading; convert to %
MOISTURE_PCT_RE = re.compile(r"Soil Moisture:\s*(\d+)\s*%")
ANALOG_RE = re.compile(r"Analog\s*\(AO\):\s*(\d+)")


def analog_to_moisture_pct(analog: int) -> int:
    """Convert raw 10-bit ADC reading to soil moisture %.

    Sensor inverts: low ADC = wet, high ADC = dry.
    Calibrated against observed range (dry ~1023, in-water ~430).
    """
    DRY = 1023
    WET = 430
    span = DRY - WET
    pct = (DRY - analog) / span * 100
    return max(0, min(100, round(pct)))


def parse_moisture(line: str) -> int | None:
    m = MOISTURE_PCT_RE.search(line)
    if m:
        return int(m.group(1))
    m = ANALOG_RE.search(line)
    if m:
        return analog_to_moisture_pct(int(m.group(1)))
    return None
DEFAULT_PORT = "COM5"
DEFAULT_BAUD = 9600
DEFAULT_WEBHOOK = "http://localhost:8000/api/iot-webhook"
RECONNECT_DELAY_S = 3


def post_moisture(client: httpx.Client, webhook: str, moisture: int) -> None:
    try:
        resp = client.post(webhook, json={"moisture": moisture}, timeout=5.0)
        resp.raise_for_status()
        print(f"  → POST {webhook} {{moisture: {moisture}}} [{resp.status_code}]")
    except httpx.HTTPError as e:
        print(f"  ! webhook POST failed: {e}")


def read_loop(port: str, baud: int, webhook: str) -> None:
    with httpx.Client() as client:
        while True:
            try:
                print(f"Opening {port} @ {baud} baud...")
                with serial.Serial(port, baud, timeout=2) as ser:
                    print(f"Connected to {port}. Listening for 'Soil Moisture: NN%' lines.")
                    while True:
                        raw = ser.readline()
                        if not raw:
                            continue
                        line = raw.decode("utf-8", errors="replace").strip()
                        if not line:
                            continue
                        print(f"[arduino] {line}")
                        moisture = parse_moisture(line)
                        if moisture is not None:
                            post_moisture(client, webhook, moisture)
            except SerialException as e:
                print(f"! Serial error on {port}: {e}")
                print(f"  retrying in {RECONNECT_DELAY_S}s...")
                time.sleep(RECONNECT_DELAY_S)
            except KeyboardInterrupt:
                print("\nStopped by user.")
                return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=DEFAULT_PORT, help=f"Serial port (default: {DEFAULT_PORT})")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD, help=f"Baud rate (default: {DEFAULT_BAUD})")
    parser.add_argument("--webhook", default=DEFAULT_WEBHOOK, help=f"Webhook URL (default: {DEFAULT_WEBHOOK})")
    args = parser.parse_args()

    read_loop(args.port, args.baud, args.webhook)
    return 0


if __name__ == "__main__":
    sys.exit(main())
