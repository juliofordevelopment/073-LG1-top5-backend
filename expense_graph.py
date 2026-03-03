import json
from dotenv import load_dotenv
from typing_extensions import TypedDict
from langchain_openai import ChatOpenAI
from langgraph.types import interrupt
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()

from expense_data import EXPENSES_DB, EXPENSE_POLICY


# ============================================================
# Part 1: Define the State
# ============================================================
# This is the data that flows through our graph.
# Same as in the original notebook.

class ExpenseState(TypedDict):
    expense_id: str
    employee: str
    description: str
    amount: float
    category: str
    policy_compliant: bool
    needs_human_review: bool
    ai_recommendation: str
    decision: str
    decision_reason: str


# ============================================================
# Part 2: Define the Nodes (steps of the workflow)
# ============================================================

# Initialize the LLM
llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)


def classify_expense(state: ExpenseState) -> dict:
    """Node 1: Look up the expense and use AI to classify it."""
    expense_id = state["expense_id"]
    expense = EXPENSES_DB.get(expense_id)

    if not expense:
        return {
            "decision": "rejected",
            "decision_reason": f"Expense {expense_id} not found in database.",
        }

    # Use the LLM to check policy compliance
    policy_prompt = f"""You are a finance assistant at BigCompany Inc.
Analyze this expense and determine if it complies with company policy.

Expense:
- Employee: {expense['employee']}
- Description: {expense['description']}
- Amount: ${expense['amount']}
- Category: {expense['category']}

Company Policy Limits:
- Meals: max ${EXPENSE_POLICY['max_meal_expense']}
- Travel: max ${EXPENSE_POLICY['max_travel_expense']}
- Software: max ${EXPENSE_POLICY['max_software_expense']}
- Equipment: max ${EXPENSE_POLICY['max_equipment_expense']}

Respond in this exact JSON format (no markdown, just raw JSON):
{{
    "policy_compliant": true or false,
    "recommendation": "approve" or "reject",
    "reason": "brief explanation"
}}"""

    response = llm.invoke(policy_prompt)

    try:
        analysis = json.loads(response.content)
    except json.JSONDecodeError:
        analysis = {
            "policy_compliant": True,
            "recommendation": "approve",
            "reason": "Unable to parse AI analysis; defaulting to policy-compliant.",
        }

    needs_human = expense["amount"] > EXPENSE_POLICY["auto_approve_limit"]

    return {
        "employee": expense["employee"],
        "description": expense["description"],
        "amount": expense["amount"],
        "category": expense["category"],
        "policy_compliant": analysis["policy_compliant"],
        "needs_human_review": needs_human,
        "ai_recommendation": analysis["recommendation"],
    }


def human_review(state: ExpenseState) -> dict:
    """Node 2: Pause the workflow and ask a human to review.

    This is the key node! interrupt() pauses the workflow.
    The API will return the review request to the frontend.
    When the human responds, Command(resume=...) resumes the workflow.
    """
    review_request = {
        "message": "EXPENSE REVIEW REQUIRED",
        "expense_id": state["expense_id"],
        "employee": state["employee"],
        "description": state["description"],
        "amount": state["amount"],
        "category": state["category"],
        "policy_compliant": state["policy_compliant"],
        "ai_recommendation": state["ai_recommendation"],
        "instructions": "Reply with 'approved' or 'rejected: <reason>'",
    }

    # *** interrupt() pauses the workflow here ***
    human_decision = interrupt(review_request)

    # This code runs only AFTER the human responds
    if human_decision.startswith("rejected"):
        reason = human_decision.replace("rejected:", "").strip()
        reason = reason if reason else "Rejected by manager."
        return {
            "decision": "rejected",
            "decision_reason": f"Manager decision: {reason}",
        }
    else:
        return {
            "decision": "approved",
            "decision_reason": "Approved by manager after review.",
        }


def auto_approve(state: ExpenseState) -> dict:
    """Automatically approve small expenses."""
    return {
        "decision": "approved",
        "decision_reason": f"Auto-approved: amount (${state['amount']:.2f}) is within auto-approve limit.",
    }


def process_decision(state: ExpenseState) -> dict:
    """Node 3: Record the final decision."""
    # Update the expense status in our database
    expense = EXPENSES_DB.get(state["expense_id"])
    if expense:
        expense["status"] = state["decision"]
    return {}


# ============================================================
# Part 3: Routing Logic
# ============================================================

def route_expense(state: ExpenseState) -> str:
    """Decide: auto-approve or send to human review?"""
    if state.get("decision") == "rejected":
        return "process_decision"
    if state["needs_human_review"]:
        return "human_review"
    return "auto_approve"


# ============================================================
# Part 4: Build and Compile the Graph
# ============================================================

def create_expense_graph():
    """Build and return the compiled expense approval graph.

    We wrap this in a function so we can call it from main.py.
    The checkpointer (InMemorySaver) is required for interrupt() to work.
    """
    builder = StateGraph(ExpenseState)

    # Add nodes
    builder.add_node("classify_expense", classify_expense)
    builder.add_node("human_review", human_review)
    builder.add_node("auto_approve", auto_approve)
    builder.add_node("process_decision", process_decision)

    # Add edges
    builder.add_edge(START, "classify_expense")
    builder.add_conditional_edges(
        "classify_expense",
        route_expense,
        {
            "human_review": "human_review",
            "auto_approve": "auto_approve",
            "process_decision": "process_decision",
        },
    )
    builder.add_edge("human_review", "process_decision")
    builder.add_edge("auto_approve", "process_decision")
    builder.add_edge("process_decision", END)

    # Compile with checkpointer (required for interrupt!)
    memory = InMemorySaver()
    graph = builder.compile(checkpointer=memory)

    return graph
