"""Local stand-in for the email and SMS gateways.

The mini ESB calls POST /email or POST /sms. This app prints the alert
and returns a small confirmation. Nothing leaves the machine.
"""

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Mock Notifier")


class Alert(BaseModel):
    to: str = Field(min_length=1)
    subject: str
    body: str


def log_and_confirm(channel: str, alert: Alert) -> dict:
    print(
        f"[{channel}] to={alert.to} | {alert.subject} | {alert.body}",
        flush=True,
    )
    return {"channel": channel, "delivered": True, "to": alert.to}


@app.post("/email")
def send_email(alert: Alert):
    return log_and_confirm("email", alert)


@app.post("/sms")
def send_sms(alert: Alert):
    return log_and_confirm("sms", alert)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001)
