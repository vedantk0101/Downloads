import React, { useEffect, useState } from 'react';
import { Gauge, Play } from 'lucide-react';
import { api } from '../services/api';

export default function BenchmarkLabPage({ onNotify }) {
  const [runs, setRuns] = useState([]);
  const [includeGroq, setIncludeGroq] = useState(false);
  const [running, setRunning] = useState(false);
  const [harnessResult, setHarnessResult] = useState(null);
  const [harnessRunning, setHarnessRunning] = useState(false);

  const load = async () => {
    try {
      const res = await api.listBenchmarks();
      if (res.success) setRuns(res.data.benchmarks || []);
    } catch (e) {
      onNotify?.(e.message, 'error');
    }
  };

  useEffect(() => { load(); }, []);

  const runNow = async () => {
    setRunning(true);
    try {
      const res = await api.runBenchmark(includeGroq);
      onNotify?.(res.result, res.success ? 'success' : 'error');
      await load();
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setRunning(false);
    }
  };

  const latest = runs[0];

  const runHarness = async () => {
    setHarnessRunning(true);
    try {
      const result = await api.compareExecutionHarness();
      setHarnessResult(result);
      onNotify?.('Interruption-resilience comparison completed.', 'success');
    } catch (e) {
      onNotify?.(e.message, 'error');
    } finally {
      setHarnessRunning(false);
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <h1 className="page-title">Benchmark Lab</h1>
          <p className="page-subtitle">Measured latency and health checks across storage, companion, monitoring, discovery, and Groq API.</p>
        </div>
        <div className="row">
          <label className="row" style={{ fontSize: 12.5, gap: 6 }}>
            <input type="checkbox" checked={includeGroq} onChange={(e) => setIncludeGroq(e.target.checked)} />
            Include live Groq API probe
          </label>
          <button type="button" className="btn btn-secondary" onClick={runHarness} disabled={harnessRunning}>
            {harnessRunning ? 'Comparing...' : 'Run Resilience Trial'}
          </button>
          <button type="button" className="btn btn-primary" onClick={runNow} disabled={running}>
            <Play size={14} /> {running ? 'Running...' : 'Run Benchmark'}
          </button>
        </div>
      </div>

      {harnessResult && (
        <div className="card-white">
          <div className="card-title">Interruption-Resilience Trial</div>
          <p className="muted">{harnessResult.scenario}</p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Metric</th><th>Baseline</th><th>Harness</th><th>Change</th></tr></thead>
              <tbody>
                <tr><td>Completion rate</td><td>{harnessResult.baseline.completion_rate}</td><td>{harnessResult.harness.completion_rate}</td><td>{harnessResult.delta.completion_rate}</td></tr>
                <tr><td>Duplicate actions</td><td>{harnessResult.baseline.duplicate_actions}</td><td>{harnessResult.harness.duplicate_actions}</td><td>{harnessResult.delta.duplicate_actions}</td></tr>
                <tr><td>Resource units</td><td>{harnessResult.baseline.resource_units}</td><td>{harnessResult.harness.resource_units}</td><td>{harnessResult.delta.resource_units}</td></tr>
                <tr><td>Budget spent</td><td>${harnessResult.baseline.budget_spent}</td><td>${harnessResult.harness.budget_spent}</td><td>—</td></tr>
              </tbody>
            </table>
          </div>
          <p className="muted">Controlled simulator trial: same task, same simulated tools, same budget and one planner call per arm. See README for limitations.</p>
        </div>
      )}

      {latest && (
        <div className="card-white">
          <div className="card-title">
            <span className="row"><Gauge size={16} color="var(--accent)" /> Latest Run — {latest.created_at?.slice(0, 19).replace('T', ' ')}</span>
            <span className="badge badge-success">{latest.metrics.passed}/{latest.metrics.total_checks} Passed • Avg {latest.metrics.avg_latency_ms} ms</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Check</th><th>Status</th><th>Latency</th><th>Measured Detail</th></tr></thead>
              <tbody>
                {(latest.metrics.checks || []).map((c, idx) => (
                  <tr key={idx}>
                    <td style={{ fontWeight: 500 }}>{c.name}</td>
                    <td><span className={`badge ${c.status === 'passed' ? 'badge-success' : c.status === 'failed' ? 'badge-danger' : 'badge-warning'}`}>{c.status}</span></td>
                    <td className="mono">{c.latency_ms} ms</td>
                    <td className="muted">{c.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card-white">
        <div className="card-title">History ({runs.length})</div>
        {runs.length === 0 ? <div className="empty-state">No benchmark runs yet.</div> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Timestamp</th><th>Passed</th><th>Avg Latency</th></tr></thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">{r.created_at?.slice(0, 19).replace('T', ' ')}</td>
                    <td>{r.metrics.passed} / {r.metrics.total_checks}</td>
                    <td className="mono">{r.metrics.avg_latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
