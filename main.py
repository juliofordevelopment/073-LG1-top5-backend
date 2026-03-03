from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import expenses


app = FastAPI()

# Include the expenses router (same pattern as To Do backend)
app.include_router(expenses.router)

# CORS configuration — allows the frontend to call our API
# This is the same as in the To Do backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Expense Approval API is running!"}
