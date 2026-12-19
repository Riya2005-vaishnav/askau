# Load test results

Run: 19 Dec 2026 17:53  |  Server: http://localhost:8000 (own laptop)

- Simultaneous users: 15  |  messages each: 2  |  total: 30
- Succeeded: 30/30  |  failed: 0
- Latency: median 2.7s, p95 3.0s, max 25.4s
- Whole test took 28.1s
- Statuses: {'secure_channel': 7, 'blocked': 4, 'answered': 13, 'not_found': 6}
- Questions used: fast questions only (no AI model)

Notes: run on a laptop with a local AI model, so AI-model answers are slow and answered one at a time. The test hits only our own server, never the bank's website.
