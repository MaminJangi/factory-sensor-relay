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

## MCP and two agents

`sensor_mcp.py` exposes `get_reading(sensor_id)` over MCP. Agent 1 calls it to get a reading. The runner passes the returned JSON to Agent 2, which uses `submit_reading(reading)` on `alert_mcp.py`. That tool sends the JSON to `POST /readings` and returns the ESB's HTTP status and body. The ESB applies the same rules as in Part 3A. `run_agents.py` starts both MCP servers as separate stdio subprocesses.

Each agent is a role prompt, a model call, and access to one MCP tool. Both roles use the same configured model. In the local demo that model is Qwen3 0.6B. The runner checks each proposed tool call and passes the tool result from one role to the next.

| Sensor ID | Reading | Expected ESB result |
| --- | --- | --- |
| `temp-01` | 91.5 C | Alert, mock email to Operations |
| `vib-02` | 8.4 mm/s | Alert, mock SMS to Maintenance |
| `temp-03` | 80 C | Normal, no notification |

Install the requirements from the project folder and start the notifier and ESB with the commands above. In a third PowerShell tab, test both MCP tools directly:

```powershell
.\.venv\Scripts\python.exe run_agents.py --check-tools --demo
```

For a model-backed run, configure one OpenAI-compatible Chat Completions endpoint that supports named function tool calls:

```powershell
Copy-Item .env.example .env
notepad .env
```

- `LLM_BASE_URL` is the provider's API base URL, including its version path if needed.
- `LLM_MODEL` is the exact model ID registered with that provider.
- `LLM_API_KEY` is the provider key when authentication is required. A local llama.cpp server can use an empty value. Keep `.env` local.

For a local run, use [llama.cpp](https://github.com/ggml-org/llama.cpp) and a [Qwen3 0.6B GGUF model](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF). The example settings use `qwen3-0.6b` as the model alias on port 8088. From the folder with the unpacked `llama-server.exe` and model file, start the local model server:

```powershell
.\llama-server.exe -m .\Qwen3-0.6B-Q8_0.gguf --alias qwen3-0.6b --host 127.0.0.1 --port 8088 --jinja --reasoning off -c 2048
```

Back in the project folder, run:

```powershell
.\.venv\Scripts\python.exe run_agents.py --demo
```

`--demo` runs all three readings. Pass a sensor ID instead to run one case, for example `run_agents.py temp-03`. In a model-backed run each agent requests one tool call from the model. The runner checks the proposed arguments against the input before executing the tool. The final line for each reading comes from the ESB reply. The notifier terminal records only the two alert cases in a successful three-reading run.
