from fastapi import FastAPI
from contextlib import asynccontextmanager
import asyncio
import whatsapp_handler
import followup_scheduler
import uvicorn

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Start the background follow-up scheduler loop
    scheduler_task = asyncio.create_task(followup_scheduler.start_followup_scheduler())
    yield
    # Shutdown: Cancel the scheduler background loop cleanly
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass

app = FastAPI(
    title="BizBot AI",
    description="FastAPI backend for WhatsApp AI Business Agent",
    version="0.1.0",
    lifespan=lifespan
)

# Include the WhatsApp webhook router
app.include_router(whatsapp_handler.router)

@app.get("/")
def read_root():
    return {"status": "online", "message": "BizBot AI Backend is running!"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
