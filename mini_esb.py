"""Mini ESB for factory sensor alerts.

A reading passes through four steps, in the same spirit as a short
Apache Synapse mediation sequence:

  1. validate_reading   — known sensor type and the unit that belongs to it
  2. exceeds_threshold  — alert only when the value is strictly above the limit
  3. format_alert       — turn the reading into a short message
  4. route_alert        — POST that message to the local notifier

A normal reading stops after step 2. The notifier is not called.
"""

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

NOTIFIER_URL = "http://127.0.0.1:8001"

# Demo rules. "Above the limit" means value > limit, so the limit itself is normal.
RULES = {
    "temperature": {
        "limit": 80,
        "unit": "C",
        "channel": "email",
        "recipient": "Operations",
    },
    "vibration": {
        "limit": 7,
        "unit": "mm/s",
        "channel": "sms",
        "recipient": "Maintenance",
    },
}


class Reading(BaseModel):
    sensor_id: str = Field(min_length=1)
    sensor_type: str
    value: float
    unit: str


def validate_reading(reading: Reading) -> dict:
    """Reject an unknown sensor type or a unit that does not match the rule."""
    rule = RULES.get(reading.sensor_type)
    if rule is None:
        known = ", ".join(RULES)
        raise HTTPException(
            status_code=400,
            detail=f"Unknown sensor_type '{reading.sensor_type}'. Expected one of: {known}.",
        )
    if reading.unit != rule["unit"]:
        raise HTTPException(
            status_code=400,
            detail=(
                f"sensor_type '{reading.sensor_type}' must use unit "
                f"'{rule['unit']}', got '{reading.unit}'."
            ),
        )
    return rule


def exceeds_threshold(value: float, limit: float) -> bool:
    """True only when the reading is above the limit."""
    return value > limit


def format_alert(reading: Reading, rule: dict) -> dict:
    """Build the message body the notifier will log."""
    return {
        "to": rule["recipient"],
        "subject": f"{reading.sensor_type} alert from {reading.sensor_id}",
        "body": (
            f"{reading.sensor_id} reported {reading.value} {reading.unit}. "
            f"Limit is {rule['limit']} {rule['unit']}."
        ),
    }


def route_alert(channel: str, message: dict) -> dict:
    """POST /email or POST /sms on the mock notifier and return its confirmation."""
    url = f"{NOTIFIER_URL}/{channel}"
    try:
        response = httpx.post(url, json=message, timeout=5.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach the notifier at {url}: {exc}",
        ) from exc
    return response.json()


app = FastAPI(title="Mini ESB")


@app.post("/readings")
def receive_reading(reading: Reading):
    rule = validate_reading(reading)

    if not exceeds_threshold(reading.value, rule["limit"]):
        return {
            "status": "normal",
            "sensor_id": reading.sensor_id,
            "sensor_type": reading.sensor_type,
            "value": reading.value,
            "unit": reading.unit,
            "limit": rule["limit"],
            "notification": None,
        }

    message = format_alert(reading, rule)
    confirmation = route_alert(rule["channel"], message)
    return {
        "status": "alert",
        "sensor_id": reading.sensor_id,
        "sensor_type": reading.sensor_type,
        "value": reading.value,
        "unit": reading.unit,
        "limit": rule["limit"],
        "channel": rule["channel"],
        "message": message,
        "notification": confirmation,
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
