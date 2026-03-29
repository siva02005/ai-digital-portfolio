import os
import json
from typing import Any, Dict, List

import requests
from flask import Flask, jsonify, render_template, request
from google.generativeai import GenerativeModel, configure
import google.generativeai as genai


app = Flask(__name__)

GITHUB_API_BASE = "https://api.github.com"
GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")


class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def fetch_recent_repositories(username: str, top_n: int = 3) -> List[Dict[str, Any]]:
    user_url = f"{GITHUB_API_BASE}/users/{username}"
    user_res = requests.get(user_url, headers=GITHUB_HEADERS, timeout=10)

    if user_res.status_code == 404:
        raise AppError("GitHub user not found.", 404)
    if user_res.status_code != 200:
        raise AppError("Unable to fetch GitHub user details right now.", 502)

    repos_url = f"{GITHUB_API_BASE}/users/{username}/repos"
    params = {
        "sort": "updated",
        "direction": "desc",
        "per_page": 30,
        "type": "owner",
    }
    repos_res = requests.get(repos_url, headers=GITHUB_HEADERS, params=params, timeout=10)

    if repos_res.status_code != 200:
        raise AppError("Unable to fetch repositories from GitHub.", 502)

    repos = repos_res.json()
    non_forks = [repo for repo in repos if not repo.get("fork")]

    if not non_forks:
        raise AppError("No non-fork repositories found for this user.", 404)

    top_repos = non_forks[:top_n]
    summarized = []

    for repo in top_repos:
        summarized.append(
            {
                "name": repo.get("name", "Unknown"),
                "description": repo.get("description") or "No description provided.",
                "language": repo.get("language") or "Unknown",
                "topics": repo.get("topics", []),
                "stars": repo.get("stargazers_count", 0),
                "updated_at": repo.get("updated_at", "N/A"),
                "html_url": repo.get("html_url", "#"),
            }
        )

    return summarized


def build_prompt(username: str, repos: List[Dict[str, Any]]) -> str:
    return f"""
You are a senior technical recruiter and engineering career coach.
Analyze this candidate's GitHub project portfolio and return strict JSON.

Candidate GitHub Username: {username}
Recent Repositories (most recently updated first):
{repos}

Return ONLY valid JSON in this exact schema:
{{
  "professional_overview": [
    "Line 1 (max 22 words)",
    "Line 2 (max 22 words)",
    "Line 3 (max 22 words)"
  ],
  "core_strengths": [
    "Strength 1",
    "Strength 2",
    "Strength 3"
  ],
  "next_step_skill": "A single practical next skill with 1-sentence reason",
  "tone": "recruiter-friendly, concise, credible"
}}

Rules:
- Be specific to repository evidence.
- Avoid generic buzzwords unless justified.
- Keep writing clear and professional.
- Ensure exactly 3 overview lines and exactly 3 strengths.
""".strip()


def analyze_with_gemini(username: str, repos: List[Dict[str, Any]]) -> Dict[str, Any]:
    if GEMINI_API_KEY == "YOUR_GEMINI_KEY":
        raise AppError(
            "Gemini API key is not configured. Set GEMINI_API_KEY in your environment.",
            500,
        )

    prompt = build_prompt(username, repos)
    static_fallback_models = [
        GEMINI_MODEL,
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
    ]

    last_error = None
    raw_text = ""

    configure(api_key=GEMINI_API_KEY)

    dynamic_models: List[str] = []
    try:
        listed = genai.list_models()
        for model in listed:
            if "generateContent" in getattr(model, "supported_generation_methods", []):
                name = getattr(model, "name", "")
                if name.startswith("models/"):
                    dynamic_models.append(name.replace("models/", "", 1))
    except Exception:
        dynamic_models = []

    model_candidates: List[str] = []
    preferred_prefixes = ("gemini-2.5", "gemini-2.0", "gemini-1.5")
    for model_name in dynamic_models:
        if model_name.startswith(preferred_prefixes):
            model_candidates.append(model_name)
    for model_name in dynamic_models:
        if model_name not in model_candidates:
            model_candidates.append(model_name)
    for model_name in static_fallback_models:
        if model_name not in model_candidates:
            model_candidates.append(model_name)

    for model_name in model_candidates:
        try:
            model = GenerativeModel(model_name)
            response = model.generate_content(prompt)
            raw_text = (response.text or "").strip()
            if raw_text:
                break
        except Exception as exc:
            last_error = exc
            continue

    if not raw_text:
        raise AppError(f"Gemini analysis failed: {str(last_error)}", 502)

    try:
        cleaned = raw_text
        if cleaned.startswith("```json"):
            cleaned = cleaned[len("```json") :]
        elif cleaned.startswith("```"):
            cleaned = cleaned[len("```") :]
        if cleaned.endswith("```"):
            cleaned = cleaned[: -len("```")]
        parsed = json.loads(cleaned.strip())
    except Exception as exc:
        raise AppError("Gemini returned an unexpected format. Try again.", 502) from exc

    return parsed


@app.errorhandler(AppError)
def handle_app_error(error: AppError):
    return jsonify({"error": error.message}), error.status_code


@app.errorhandler(Exception)
def handle_unexpected_error(error: Exception):
    return jsonify({"error": "Unexpected server error.", "details": str(error)}), 500


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/analyze")
def analyze():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()

    if not username:
        raise AppError("Please provide a GitHub username.", 400)

    repos = fetch_recent_repositories(username=username, top_n=3)
    analysis = analyze_with_gemini(username=username, repos=repos)

    return jsonify(
        {
            "username": username,
            "repositories": repos,
            "analysis": analysis,
        }
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8001"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
