import os
import sys
import logging
import json
import asyncio
from typing import List, Dict, Any, Optional 
import requests
from dotenv import load_dotenv, find_dotenv
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.append(project_root)

LOG_LEVEL_FROM_ENV = os.environ.get('LOG_LEVEL', 'INFO').upper()
numeric_level = getattr(logging, LOG_LEVEL_FROM_ENV, logging.INFO)
logging.basicConfig(
    level=numeric_level, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__) 
logger.info(f"Application starting. CWD: {os.getcwd()}, Project Root: {project_root}")

dotenv_path = find_dotenv()
if not dotenv_path: logger.warning(".env file not found.")
else: logger.info(f"Loading .env file from: '{dotenv_path}'")
load_dotenv(dotenv_path)

from config.settings import settings 
from app.agent_tools import ollama_tool_definitions, available_tools 
from data_pipeline.db_setup import initialize_db 

logger.info(f"Gemini model: '{settings.GEMINI_MODEL_NAME}'")

GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL_NAME}:generateContent"

SYSTEM_PROMPT = """You are an assistant with a tool called 'search_federal_executive_orders'.
If the user asks about executive orders, you MUST call the tool. Use an empty string for keywords if none are given,
and default the date range to 'last_7_days'. Do not list executive orders from your own knowledge.
Otherwise, reply conversationally."""

def ask_gemini(user_message: str) -> List[Dict[str, Any]]:
    """Send one message to Gemini and return the parts of its reply."""
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        "tools": [{"functionDeclarations": [t["function"] for t in ollama_tool_definitions]}],
    }
    response = requests.post(GEMINI_URL, json=body, timeout=60,
                             headers={"x-goog-api-key": settings.GEMINI_API_KEY})
    response.raise_for_status()
    return response.json()["candidates"][0]["content"]["parts"]

def format_results(result_json: str) -> str:
    data = json.loads(result_json)
    if isinstance(data, dict):
        return data.get("message") or data.get("error") or "Unexpected search response."
    items = [
        f"{d.get('title', 'N/A')}\n"
        f"Document Number: {d.get('document_number', 'N/A')}\n"
        f"Publication Date: {d.get('publication_date', 'N/A')}\n"
        f"Link: {d.get('html_url', 'N/A')}"
        for d in data
    ]
    return "Here is what I found:\n\n" + "\n\n".join(items)

app = FastAPI(
    title="Daily Brief Agent API",
    description="API for interacting with the Daily Brief Agent.",
    version="0.1.0",
    openapi_url="/api/v1/openapi.json" 
)

@app.on_event("startup")
async def startup_event():
    try: initialize_db(); logger.info("DB init check completed.")
    except Exception as e: logger.error(f"DB init failed: {e}", exc_info=True)

frontend_dir = os.path.join(project_root, "frontend")
if not os.path.isdir(frontend_dir): logger.error(f"Frontend dir not found: {frontend_dir}")
else: logger.info(f"Frontend dir confirmed: {os.path.abspath(frontend_dir)}")
templates = Jinja2Templates(directory=frontend_dir)
logger.info(f"Jinja2Templates initialized from: {os.path.abspath(frontend_dir)}")

@app.get("/", response_class=HTMLResponse, summary="Chat interface")
async def read_root(request: Request): 
    logger.info("GET / - Serving index.html")
    try:
        return templates.TemplateResponse("index.html", {"request": request})
    except Exception as e:
        logger.error(f"Render index.html error: {e}", exc_info=True)
        return HTMLResponse("<h1>Error</h1><p>Could not load page.</p>", status_code=500)

@app.post("/chat", summary="Process chat message", response_model=None)
async def chat(user_message: str = Form(...)) -> JSONResponse:
    if not settings.GEMINI_API_KEY:
        return JSONResponse({"response": "GEMINI_API_KEY is not set."})
    try:
        parts = await asyncio.to_thread(ask_gemini, user_message)
        call = next((p["functionCall"] for p in parts if "functionCall" in p), None)
        if call and call.get("name") in available_tools:
            result = await asyncio.to_thread(available_tools[call["name"]], **call.get("args", {}))
            reply = format_results(result)
        else:
            reply = "".join(p.get("text", "") for p in parts) or "I got an empty reply."
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        reply = "Something went wrong. Check the server logs."
    return JSONResponse({"response": reply})
