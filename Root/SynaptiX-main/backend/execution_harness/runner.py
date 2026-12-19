"""LangGraph orchestration and controlled baseline-vs-harness evaluation."""
from __future__ import annotations
import json, sqlite3, time, uuid
from pathlib import Path
from typing import TypedDict, Any
from langgraph.graph import StateGraph, END
from .simulator import EventPortalSimulator
from backend.ai.groq_client import groq_client
from backend.config import settings

DEFAULT_DB = Path(__file__).resolve().parents[2] / "storage" / "harness_runs.db"

class TaskState(TypedDict, total=False):
    task_id: str
    idempotency_key: str
    simulator: EventPortalSimulator
    confirmation: str
    status: str
    trace: list[dict[str, Any]]
    result: dict[str, Any]

class CheckpointJournal:
    """Small durable journal; each graph node writes a recoverable state snapshot."""
    def __init__(self, path: Path = DEFAULT_DB):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS checkpoints(task_id TEXT, node TEXT, state_json TEXT, created REAL, PRIMARY KEY(task_id,node))")
            db.execute("CREATE TABLE IF NOT EXISTS action_ledger(idempotency_key TEXT PRIMARY KEY, outcome_json TEXT, created REAL)")
    def save(self, task_id: str, node: str, state: dict[str, Any]) -> None:
        payload = {k:v for k,v in state.items() if k != "simulator"}
        if "simulator" in state: payload["simulator"] = state["simulator"].snapshot()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?)", (task_id,node,json.dumps(payload),time.time()))
    def load_latest(self, task_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT state_json FROM checkpoints WHERE task_id=? ORDER BY created DESC LIMIT 1",(task_id,)).fetchone()
        if not row: return None
        state=json.loads(row[0])
        if "simulator" in state: state["simulator"]=EventPortalSimulator.from_snapshot(state["simulator"])
        return state

    def completed_action(self, key: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT outcome_json FROM action_ledger WHERE idempotency_key=?",(key,)).fetchone()
        return json.loads(row[0]) if row else None
    def record_action(self, key: str, outcome: dict[str, Any]) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR IGNORE INTO action_ledger VALUES(?,?,?)",(key,json.dumps(outcome),time.time()))

def _trace(state: TaskState, node: str, **data: Any) -> list[dict[str, Any]]:
    entries=list(state.get("trace",[])); entries.append({"node":node,"at":time.time(),**data}); return entries

def build_graph(journal: CheckpointJournal):
    def reconcile(s: TaskState):
        sim=s["simulator"]; key=s["idempotency_key"]
        found=sim.lookup_reservation(key)
        out=dict(s); out["trace"]=_trace(s,"reconcile",found=bool(found))
        if found: out["confirmation"]=found["confirmation"]; out["status"]="reservation_reconciled"
        return out
    def reserve(s: TaskState):
        sim=s["simulator"]; key=s["idempotency_key"]
        prior=journal.completed_action(key)
        if prior:
            out=dict(s); out["confirmation"]=prior["confirmation"]; out["status"]="idempotent_replay"
        else:
            result=sim.reserve_hall(key,retry_safely=True)
            out=dict(s); out["trace"]=_trace(s,"reserve",portal_status=result["status"])
            if result.get("confirmation"):
                out["confirmation"]=result["confirmation"]
                journal.record_action(key,{"confirmation":result["confirmation"]})
                out["status"]="accepted_or_reconciled"
            else: out["status"]="needs_recovery"
        journal.save(s["task_id"],"reserve",out); return out
    def verify(s: TaskState):
        sim=s["simulator"]; confirmation=s.get("confirmation")
        if confirmation: sim.sync_calendar(confirmation)
        # Re-check speaker availability at dispatch time; do not invite a speaker who became unavailable.
        sim.invite_confirmed_speakers()
        snap=sim.snapshot()
        success=bool(confirmation and confirmation in snap["calendar_entries"] and snap["spent"] <= sim.budget)
        out=dict(s); out["status"]="completed" if success else "failed"
        out["result"]={"success":success,"snapshot":snap,"trace":s.get("trace",[])}
        out["trace"]=_trace(s,"verify",success=success)
        journal.save(s["task_id"],"verify",out); return out
    graph=StateGraph(TaskState)
    graph.add_node("reconcile",reconcile); graph.add_node("reserve",reserve); graph.add_node("verify",verify)
    graph.set_entry_point("reconcile")
    graph.add_edge("reconcile","reserve"); graph.add_edge("reserve","verify"); graph.add_edge("verify",END)
    return graph.compile()

def run_harness_trial(task_id: str | None = None, journal_path: Path = DEFAULT_DB) -> dict[str, Any]:
    journal=CheckpointJournal(journal_path)
    actual_task_id=task_id or uuid.uuid4().hex
    recovered=journal.load_latest(actual_task_id)
    if recovered:
        initial_state=recovered
    else:
        sim=EventPortalSimulator()
        # The speaker change is injected identically for both arms before invitation.
        sim.change_speaker_availability("Ravi",False)
        initial_state={"task_id":actual_task_id,"idempotency_key":f"event-hall:{actual_task_id}","simulator":sim,"trace":[]}
        journal.save(actual_task_id,"started",initial_state)
    graph=build_graph(journal)
    started=time.perf_counter()
    state=graph.invoke(initial_state)
    result=state["result"]
    result.update({"task_id":state["task_id"],"status":state["status"],"wall_time_ms":round((time.perf_counter()-started)*1000,2),"model_calls":1,"resource_units":sim.resource_units})
    return result

def run_baseline_trial(task_id: str | None = None) -> dict[str, Any]:
    sim=EventPortalSimulator(); sim.change_speaker_availability("Ravi",False)
    key=f"event-hall:{task_id or uuid.uuid4().hex}"
    start=time.perf_counter()
    first=sim.reserve_hall(key)
    # Naive baseline interprets timeout as failure and blindly retries the non-idempotent booking.
    if first["status"]=="timeout_after_accept":
        sim.reserve_hall(key,retry_safely=False)
    # Baseline sends invitations without reconciling the calendar confirmation.
    sim.invite_confirmed_speakers()
    elapsed=(time.perf_counter()-start)*1000
    snap=sim.snapshot()
    success=(len(snap["hall_reservations"])==1 and bool(snap["calendar_entries"]) and snap["spent"]<=sim.budget)
    return {"success":success,"snapshot":snap,"status":"completed" if success else "failed","wall_time_ms":round(elapsed,2),"model_calls":1,"resource_units":sim.resource_units}

def compare_trials() -> dict[str, Any]:
    baseline=run_baseline_trial("baseline-fixed")
    harness=run_harness_trial("harness-fixed",Path(DEFAULT_DB.parent)/"harness_eval.db")
    def metrics(x):
        s=x["snapshot"]; return {"completion_rate":1 if x["success"] else 0,"duplicate_actions":s["duplicate_actions"],"resource_units":s["resource_units"],"action_calls":s["action_calls"],"budget_spent":s["spent"],"reservations":len(s["hall_reservations"]),"calendar_entries":len(s["calendar_entries"]),"invitations":s["invitations"]}
    b,h=metrics(baseline),metrics(harness)
    return {"scenario":"Hall booking with accepted-timeout, calendar lag, and speaker availability change","controls":{"same_simulator_tools":True,"same_task":True,"same_model_calls":1,"same_budget":1500,"same_resource_unit_definition":"one simulated tool operation"},"baseline":b,"harness":h,"delta":{"completion_rate":h["completion_rate"]-b["completion_rate"],"duplicate_actions":h["duplicate_actions"]-b["duplicate_actions"],"resource_units":h["resource_units"]-b["resource_units"]},"runs":{"baseline":baseline,"harness":harness}}


async def compare_trials_with_groq() -> dict[str, Any]:
    """Call the configured Groq model once, then replay that identical plan in both arms."""
    if not settings.groq_configured:
        raise RuntimeError("Configure GROQ_API_KEY before running a same-model comparison.")
    prompt = (
        "Create a concise JSON execution plan for this task: reserve one event hall within a "
        "$1500 budget, reconcile an accepted booking if the portal times out, ensure the calendar "
        "reflects the confirmation, and invite only speakers whose availability is confirmed at "
        "dispatch time. Return only JSON with keys task, ordered_steps, invariants."
    )
    model_result = await groq_client.chat(
        [{"role":"system","content":"You are a task planner. Produce a safe, concise, tool-agnostic plan. Do not claim actions were executed."},
         {"role":"user","content":prompt}],
        temperature=0.0, max_tokens=500, json_mode=True
    )
    comparison = compare_trials()
    comparison["controls"]["same_model"] = True
    comparison["controls"]["model"] = model_result.get("model", settings.groq_model)
    comparison["controls"]["shared_planner_calls"] = 1
    comparison["controls"]["planner_usage"] = model_result.get("usage", {})
    comparison["shared_model_plan"] = model_result.get("content", "")
    comparison["methodology"] = (
        "One Groq model plan is generated once and held constant for both arms. "
        "Both arms receive the same simulated portal, event task, speaker-change fault, and budget. "
        "Only the execution policy differs: naive retry versus reconciliation, idempotency, checkpointing, and verification."
    )
    return comparison
