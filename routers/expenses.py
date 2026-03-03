from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langgraph.types import Command

from expense_data import EXPENSES_DB, EXPENSE_POLICY
from expense_graph import create_expense_graph


router = APIRouter(prefix="/expenses")

# Create the graph once when this module loads
graph = create_expense_graph()


# ============================================================
# Pydantic model for the human review request body
# ============================================================
class ReviewRequest(BaseModel):
    decision: str  # "approved" or "rejected: <reason>"


# ============================================================
# Endpoint 1: List all expenses
# ============================================================
@router.get("")
def list_expenses():
    """Return all expenses with their current status.

    Similar to the GET /todos endpoint in the To Do backend,
    but reads from our in-memory dictionary instead of PostgreSQL.
    """
    expenses = []
    for exp_id, exp in EXPENSES_DB.items():
        expenses.append({
            "id": exp_id,
            **exp,
            "needs_human_review": exp["amount"] > EXPENSE_POLICY["auto_approve_limit"],
        })
    return expenses


# ============================================================
# Endpoint 2: Start processing an expense
# ============================================================
@router.post("/{expense_id}/process")
def process_expense(expense_id: str):
    """Start the LangGraph workflow for an expense.

    This is the BIG difference from the To Do backend:
    - In the To Do app, POST /todos creates a record and returns it. Done.
    - Here, POST /expenses/{id}/process STARTS A WORKFLOW that might pause!

    If the expense is small (≤ $500): the workflow runs to completion.
    If the expense is large (> $500): the workflow PAUSES at interrupt()
    and returns the review request to the frontend.
    """
    if expense_id not in EXPENSES_DB:
        raise HTTPException(status_code=404, detail="Expense not found")

    # Each expense gets its own thread_id so they can be processed independently
    config = {"configurable": {"thread_id": f"thread-{expense_id}"}}

    # Start the workflow — this may complete OR pause at interrupt()
    result = graph.invoke({"expense_id": expense_id}, config)

    # Check if the workflow is paused (waiting for human review)
    state = graph.get_state(config)

    if state.next:  # state.next is non-empty if the workflow is paused
        # The workflow paused at interrupt() — extract what the human needs to see
        interrupt_info = None
        for task in state.tasks:
            if hasattr(task, "interrupts") and task.interrupts:
                interrupt_info = task.interrupts[0].value

        return {
            "status": "waiting_for_review",
            "message": "This expense needs human review before it can be processed.",
            "review_info": interrupt_info,
        }
    else:
        # The workflow completed (auto-approved)
        return {
            "status": "completed",
            "message": "Expense has been processed.",
            "result": result,
        }


# ============================================================
# Endpoint 3: Check the status of an expense workflow
# ============================================================
@router.get("/{expense_id}/status")
def get_expense_status(expense_id: str):
    """Check if an expense workflow is waiting for review or completed.

    This endpoint has no equivalent in the To Do backend because
    To Do operations don't pause. But in LangGraph, a workflow can
    be paused at interrupt() waiting for human input.
    """
    config = {"configurable": {"thread_id": f"thread-{expense_id}"}}

    try:
        state = graph.get_state(config)
    except Exception:
        raise HTTPException(status_code=404, detail="No workflow found for this expense. Process it first.")

    if state.values == {}:
        raise HTTPException(status_code=404, detail="No workflow found for this expense. Process it first.")

    if state.next:
        # Workflow is paused — extract review info
        interrupt_info = None
        for task in state.tasks:
            if hasattr(task, "interrupts") and task.interrupts:
                interrupt_info = task.interrupts[0].value

        return {
            "status": "waiting_for_review",
            "review_info": interrupt_info,
            "current_state": state.values,
        }
    else:
        return {
            "status": "completed",
            "current_state": state.values,
        }


# ============================================================
# Endpoint 4: Submit a human review decision
# ============================================================
@router.post("/{expense_id}/review")
def review_expense(expense_id: str, review: ReviewRequest):
    """Submit a human manager's decision to approve or reject an expense.

    This is the most unique endpoint — it has no equivalent in the To Do backend.
    It uses Command(resume=...) to resume the paused LangGraph workflow.

    The frontend calls this when the manager clicks 'Approve' or 'Reject'.
    """
    config = {"configurable": {"thread_id": f"thread-{expense_id}"}}

    # Check that the workflow is actually paused
    try:
        state = graph.get_state(config)
    except Exception:
        raise HTTPException(status_code=404, detail="No workflow found for this expense.")

    if not state.next:
        raise HTTPException(status_code=400, detail="This expense is not waiting for review.")

    # Resume the workflow with the human's decision
    # This is equivalent to Command(resume="approved") in the notebook
    result = graph.invoke(Command(resume=review.decision), config)

    return {
        "status": "completed",
        "message": f"Expense {expense_id} has been {result.get('decision', 'processed')}.",
        "result": result,
    }
