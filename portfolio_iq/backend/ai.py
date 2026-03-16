"""
ai.py — AI logic using Google Gemini.
Handles natural language chat and portfolio rebalancing suggestions.
"""

import os
import json
import glob
import google.generativeai as genai
from backend.db import get_client, get_model_funds, get_holdings
from backend.calculator import calculate_rebalancing

# Load environment variable
# Assuming dotenv is already called in app.py

# System instruction simulating Senior Wealth Advisor
SYSTEM_INSTRUCTION = (
    "You are a Senior Wealth Advisor at PortfolioIQ. Your job is to analyze client portfolios, "
    "compare them to the recommended model plan (Wealth Builder 2025), and provide clear, "
    "actionable, and highly professional rebalancing advice.\n"
    "Focus on asset allocation, drift from target, mitigating risk, and providing a data-driven rationale.\n"
    "Mention specific funds and precise percentage or cash amounts. Always remain objective and polite.\n"
    "Output MUST be in JSON format when returning suggestions."
)

def _init_model():
    """Initializes and returns the Gemini model."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    
    genai.configure(api_key=api_key)
    
    # Configure safety settings to BLOCK_ONLY_HIGH for HARM_CATEGORY_DANGEROUS_CONTENT
    safety_settings = [
        {
            "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
            "threshold": "BLOCK_ONLY_HIGH"
        }
    ]
    
    model = genai.GenerativeModel(
        model_name="gemini-1.5-flash",
        system_instruction=SYSTEM_INSTRUCTION,
        safety_settings=safety_settings
    )
    return model

def _get_context_files_text():
    """Reads all .csv and .txt files in the data/ directory to be used as context."""
    context_text = ""
    data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    if os.path.exists(data_dir):
        files = glob.glob(os.path.join(data_dir, "*.csv")) + glob.glob(os.path.join(data_dir, "*.txt"))
        for file_path in files:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    filename = os.path.basename(file_path)
                    content = f.read()
                    context_text += f"\n--- Start File: {filename} ---\n{content}\n--- End File: {filename} ---\n"
            except Exception as e:
                print(f"Error reading file {file_path}: {e}")
    return context_text

def chat(client_id: str, messages: list) -> str:
    """Handle free-form chat with the AI advisor."""
    model = _init_model()
    if not model:
        return "I'm offline. Please configure GEMINI_API_KEY."

    client      = get_client(client_id)
    holdings    = get_holdings(client_id)
    model_funds = get_model_funds()
    result      = calculate_rebalancing(holdings, model_funds)
    context_files = _get_context_files_text()

    # Build prompt context
    system_ctx = (
        f"Client Name: {client['client_name']}\n"
        f"Total Value: ₹{result['total_value']}\n"
        f"To Buy: ₹{result['total_to_buy']} | To Sell: ₹{result['total_to_sell']}\n"
        f"Context Files Data (Market Trends, etc.): \n{context_files}\n"
        f"Portfolio Data: {json.dumps(result['funds'], indent=2)}\n"
        "User question:\n"
    )

    # Convert chat history to Gemini format (optional, but we'll pack into the prompt for now)
    prompt = system_ctx
    for msg in messages:
        if msg["role"] == "user":
            prompt += f"User: {msg['content']}\n"
        else:
            prompt += f"Advisor: {msg['content']}\n"

    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        print(f"Gemini API Error: {e}")
        return "Sorry, I encountered an error while processing your request."


def suggest_rebalancing(client_id: str) -> dict:
    """Returns a structured JSON suggestion for the portfolio."""
    model = _init_model()
    if not model:
        return {"error": "GEMINI_API_KEY is not configured on the server."}

    client      = get_client(client_id)
    holdings    = get_holdings(client_id)
    model_funds = get_model_funds()
    result      = calculate_rebalancing(holdings, model_funds)
    context_files = _get_context_files_text()

    if result["total_value"] == 0:
        return {"summary": "This portfolio is currently empty.", "actions": [], "rationale": ""}

    prompt = f"""
Analyze this portfolio rebalancing event and return a JSON object ONLY. Do not write markdown blocks or backticks like ```json.
Context Files Data (Market Trends, etc.): \n{context_files}\n

Client Name: {client['client_name']}
Current Portfolio Value: ₹{result['total_value']}
To Buy: ₹{result['total_to_buy']}
To Sell: ₹{result['total_to_sell']}

Funds Data:
{json.dumps(result['funds'], indent=2)}

You must return EXACTLY this JSON structure:
{{
  "summary": "1-2 sentence high level summary of the portfolio health and actions needed",
  "actions": ["Bullet point 1 (actionable)", "Bullet point 2"],
  "rationale": "Detailed paragraph explaining WHY these moves make sense and referencing specific funds.",
  "caution": "Any 1-sentence warning (e.g. tax implications, exit loads) or null if none."
}}
"""
    try:
        # Use generation config to enforce JSON output where supported.
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
            )
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Gemini API Error: {e}")
        return {
            "error": "Failed to generate AI analysis.",
            "summary": "",
            "actions": [],
            "rationale": str(e)
        }