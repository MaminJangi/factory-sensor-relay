# Factory Sensor Relay

Two small local apps. Simulated factory sensors post a JSON reading to the ESB. The ESB validates it, compares it with a threshold, and formats an alert only when the value is above the limit. The alert is then sent over HTTP to a mock notifier, which logs it and returns a confirmation.

| Sensor type | Alert when | Notifier call | Recipient |
| --- | --- | --- | --- |
| `temperature` | value > 80 `C` | `POST /email` | Operations |
| `vibration` | value > 7 `mm/s` | `POST /sms` | Maintenance |

A reading at or below the limit returns `"status": "normal"`. The ESB does not call the notifier.

Start the notifier first (port 8001), then the ESB (port 8000).

## Setup

Open PowerShell in the repository folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

Terminal 1:

```powershell
.\.venv\Scripts\python.exe mock_notifier.py
```

Terminal 2:

```powershell
.\.venv\Scripts\python.exe mini_esb.py
```

## Sample requests

`-UseBasicParsing` keeps these commands working in Windows PowerShell 5.1. A successful call prints the JSON response. For the invalid calls, the `catch` block prints the error body.

Temperature above 80 C. Expect `"status": "alert"` and an email log on the notifier.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/readings -ContentType "application/json" -Body '{"sensor_id":"temp-01","sensor_type":"temperature","value":91.5,"unit":"C"}' -UseBasicParsing | ConvertTo-Json -Depth 5
```

Vibration above 7 mm/s. Expect `"status": "alert"` and an SMS log on the notifier.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/readings -ContentType "application/json" -Body '{"sensor_id":"vib-02","sensor_type":"vibration","value":8.4,"unit":"mm/s"}' -UseBasicParsing | ConvertTo-Json -Depth 5
```

Normal reading. 80 C is the limit, so this stays normal and the notifier stays quiet.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/readings -ContentType "application/json" -Body '{"sensor_id":"temp-01","sensor_type":"temperature","value":80,"unit":"C"}' -UseBasicParsing | ConvertTo-Json -Depth 5
```

Invalid data. The unit does not match the temperature rule, so the ESB returns 400 and does not call the notifier.

```powershell
try {
  Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/readings -ContentType "application/json" -Body '{"sensor_id":"temp-01","sensor_type":"temperature","value":91.5,"unit":"F"}' -UseBasicParsing
} catch {
  $_.ErrorDetails.Message
}
```

A body that is missing a field, or has a value that is not a number, is rejected before `validate_reading` runs. The response status is 422.

```powershell
try {
  Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/readings -ContentType "application/json" -Body '{"sensor_id":"temp-01","sensor_type":"temperature","unit":"C"}' -UseBasicParsing
} catch {
  $_.ErrorDetails.Message
}
```
