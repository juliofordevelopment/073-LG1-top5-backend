# ============================================================
# BigCompany Inc.'s Expense Database (simulated)
# In a real app, this would be a PostgreSQL database
# like in the To Do backend.
# ============================================================

EXPENSES_DB = {
    "EXP-001": {
        "employee": "Alice Johnson",
        "department": "Engineering",
        "description": "Team lunch at downtown restaurant",
        "amount": 127.50,
        "category": "meals",
        "status": "pending",
    },
    "EXP-002": {
        "employee": "Bob Smith",
        "department": "Sales",
        "description": "Flight to New York for client meeting",
        "amount": 1250.00,
        "category": "travel",
        "status": "pending",
    },
    "EXP-003": {
        "employee": "Carol Davis",
        "department": "Marketing",
        "description": "Annual Adobe Creative Cloud subscription",
        "amount": 659.88,
        "category": "software",
        "status": "pending",
    },
    "EXP-004": {
        "employee": "Dave Wilson",
        "department": "Engineering",
        "description": "Keyboard and mouse for home office",
        "amount": 89.99,
        "category": "equipment",
        "status": "pending",
    },
}

# Company expense policy
EXPENSE_POLICY = {
    "auto_approve_limit": 500.00,
    "max_meal_expense": 150.00,
    "max_travel_expense": 2000.00,
    "max_software_expense": 1000.00,
    "max_equipment_expense": 500.00,
}
