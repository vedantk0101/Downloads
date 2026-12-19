"""Repeatable resilience evaluation endpoints."""
from fastapi import APIRouter, Depends
from backend.security.auth import verify_api_auth

router=APIRouter(prefix="/api/harness",tags=["Execution Harness"])

@router.get("/scenarios",dependencies=[Depends(verify_api_auth)])
async def scenarios():
    return {"scenarios":[{"id":"event_hall_interruption","name":"Event hall booking interruption","faults":["portal accepts booking then times out","confirmation exists in email but calendar is stale","speaker availability changes before invitation"],"metrics":["completion_rate","duplicate_actions","resource_units","budget_spent"]}]}

@router.post("/compare",dependencies=[Depends(verify_api_auth)])
async def compare():
    from backend.execution_harness.observability import get_tracer
    from backend.execution_harness.runner import compare_trials_with_groq
    tracer=get_tracer()
    with tracer.start_as_current_span("sentinel.harness.compare") as span:
        try:
            result=await compare_trials_with_groq()
        except RuntimeError as exc:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        span.set_attribute("scenario", "event_hall_interruption")
        span.set_attribute("baseline.success", bool(result["baseline"]["completion_rate"]))
        span.set_attribute("harness.success", bool(result["harness"]["completion_rate"]))
        return result

@router.post("/run",dependencies=[Depends(verify_api_auth)])
async def run_once():
    from backend.execution_harness.runner import run_harness_trial
    return run_harness_trial()
