import { useEffect, useState } from "react";

// Backend API (FastAPI) address
const API = "http://localhost:8000";
// How often the dashboard refreshes, in milliseconds
const POLL_MS = 2000;

// Dot colours for the colour breakdown
const COLOR_MAP = {
  white: "#f5f5f5", black: "#222", red: "#e53935", blue: "#1e88e5",
  silver: "#b0bec5", gray: "#757575", grey: "#757575", yellow: "#fdd835",
  green: "#43a047", brown: "#6d4c41", unknown: "#9e9e9e",
};

export default function App() {
  const [summary, setSummary] = useState({ total: 0, by_color: [], by_direction: [] });
  const [latest, setLatest] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function load() {
      try {
        const [s, l] = await Promise.all([
          fetch(`${API}/api/summary`).then((r) => r.json()),
          fetch(`${API}/api/latest?limit=15`).then((r) => r.json()),
        ]);
        setSummary(s);
        setLatest(l);
        setError(null);
      } catch (e) {
        setError("Backend se connect nahi ho paa raha");
      }
    }
    load();
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer); // stop polling when the page closes
  }, []);

  const up = summary.by_direction.find((d) => d.direction === "up")?.count ?? 0;
  const down = summary.by_direction.find((d) => d.direction === "down")?.count ?? 0;

  return (
    <div className="page">
      <h1>Vehicle Analytics Dashboard</h1>
      {error && <p className="error">{error}</p>}

      <div className="cards">
        <div className="card"><span>Total vehicles</span><b>{summary.total}</b></div>
        <div className="card"><span>Up</span><b>{up}</b></div>
        <div className="card"><span>Down</span><b>{down}</b></div>
      </div>

      <h2>Breakdown by colour</h2>
      <div className="colors">
        {summary.by_color.map((c) => (
          <div className="color-row" key={c.color}>
            <i style={{ background: COLOR_MAP[c.color] || "#9e9e9e" }} />
            <span className="name">{c.color}</span>
            <div className="bar">
              <div style={{ width: `${summary.total ? (c.count / summary.total) * 100 : 0}%` }} />
            </div>
            <span className="num">{c.count}</span>
          </div>
        ))}
      </div>

      <h2>Latest entries</h2>
      <table>
        <thead>
          <tr><th>ID</th><th>Vehicle ID</th><th>Colour</th><th>Direction</th><th>Time</th></tr>
        </thead>
        <tbody>
          {latest.map((r) => (
            <tr key={r.id}>
              <td>{r.id}</td>
              <td>{r.vehicle_id}</td>
              <td>{r.color}</td>
              <td>{r.direction}</td>
              <td>{new Date(r.counted_at).toLocaleTimeString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}