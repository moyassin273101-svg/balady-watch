// k6 smoke test (docs/MCP.md "k6"): 1 virtual user for 10 seconds against the local API.
// Local only: the target must be the API on 127.0.0.1:8000 or localhost:8000; no k6 Cloud,
// no remote outputs, usage reports off. Results go to tests/load/results/ (git-ignored):
//   k6 run --summary-export tests/load/results/smoke.json tests/load/smoke.js
import http from "k6/http";
import { check } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
if (!/^http:\/\/(127\.0\.0\.1|localhost):8000$/.test(BASE_URL)) {
  throw new Error(`BASE_URL must be the local API (127.0.0.1:8000), not ${BASE_URL}`);
}

export const options = {
  vus: 1,
  duration: "10s",
  noUsageReport: true,
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
  },
};

// The cheapest public endpoint: the API docs page (no token, no database).
export default function () {
  const res = http.get(`${BASE_URL}/docs`);
  check(res, { "status is 200": (r) => r.status === 200 });
}
