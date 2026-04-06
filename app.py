import os
import re
import json
import uuid
import sqlite3
from PIL import Image
from flask import Flask, render_template, request, url_for
from google import genai

from disease_rules import analyze_food_by_disease

app = Flask(__name__, template_folder="templates", static_folder="static")

UPLOAD_FOLDER = os.path.join("static", "uploads")
DB_NAME = "database.db"
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# =========================
# GEMINI API SETUP
# =========================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

if not GEMINI_API_KEY:
    try:
        with open("gemini_key.txt", "r", encoding="utf-8") as f:
            GEMINI_API_KEY = f.read().strip()
    except FileNotFoundError:
        GEMINI_API_KEY = ""

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Set environment variable or create gemini_key.txt")

client = genai.Client(api_key=GEMINI_API_KEY)


# =========================
# DATABASE
# =========================
def get_db_connection():
    return sqlite3.connect(DB_NAME)


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_profile (
            id INTEGER PRIMARY KEY,
            disease TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS food_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            disease TEXT,
            input_type TEXT,
            food_name TEXT,
            calories TEXT,
            protein TEXT,
            carbs TEXT,
            fat TEXT,
            fiber TEXT,
            sugar TEXT,
            sodium TEXT,
            recommendation TEXT,
            quantity TEXT,
            weekly_frequency TEXT,
            reason TEXT,
            what_to_eat TEXT DEFAULT '',
            what_to_avoid TEXT DEFAULT '',
            better_alternatives TEXT DEFAULT ''
        )
    """)

    existing_cols = [row[1] for row in cursor.execute("PRAGMA table_info(food_history)").fetchall()]

    if "what_to_eat" not in existing_cols:
        cursor.execute("ALTER TABLE food_history ADD COLUMN what_to_eat TEXT DEFAULT ''")

    if "what_to_avoid" not in existing_cols:
        cursor.execute("ALTER TABLE food_history ADD COLUMN what_to_avoid TEXT DEFAULT ''")

    if "better_alternatives" not in existing_cols:
        cursor.execute("ALTER TABLE food_history ADD COLUMN better_alternatives TEXT DEFAULT ''")

    cursor.execute("SELECT id FROM user_profile WHERE id = 1")
    row = cursor.fetchone()
    if not row:
        cursor.execute("INSERT INTO user_profile (id, disease) VALUES (?, ?)", (1, ""))

    conn.commit()
    conn.close()


def get_current_disease():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT disease FROM user_profile WHERE id = 1")
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else ""


def set_current_disease(disease):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE user_profile SET disease = ? WHERE id = 1", (disease,))
    conn.commit()
    conn.close()


def clear_history():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM food_history")
    conn.commit()
    conn.close()


def get_history():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT food_name, disease, recommendation, quantity, weekly_frequency, reason, input_type
        FROM food_history
        ORDER BY id DESC
        LIMIT 10
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows


def save_history(disease, input_type, result):
    conn = get_db_connection()
    cursor = conn.cursor()

    nutrition = result.get("nutrition", {})
    what_to_eat = ", ".join(result.get("what_to_eat", []))
    what_to_avoid = ", ".join(result.get("what_to_avoid", []))
    better_alternatives = ", ".join(result.get("better_alternatives", []))

    cursor.execute("""
        INSERT INTO food_history (
            disease, input_type, food_name, calories, protein, carbs, fat,
            fiber, sugar, sodium, recommendation, quantity, weekly_frequency,
            reason, what_to_eat, what_to_avoid, better_alternatives
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        disease,
        input_type,
        result.get("food_name", ""),
        str(nutrition.get("calories", "")),
        str(nutrition.get("protein", "")),
        str(nutrition.get("carbs", "")),
        str(nutrition.get("fat", "")),
        str(nutrition.get("fiber", "")),
        str(nutrition.get("sugar", "")),
        str(nutrition.get("sodium", "")),
        result.get("recommendation", ""),
        result.get("quantity", ""),
        result.get("weekly_frequency", ""),
        result.get("reason", ""),
        what_to_eat,
        what_to_avoid,
        better_alternatives
    ))

    conn.commit()
    conn.close()


# =========================
# HELPERS
# =========================
def extract_json(text):
    text = text.strip()

    if text.startswith("```json"):
        text = text.replace("```json", "", 1).strip()
    if text.startswith("```"):
        text = text.replace("```", "", 1).strip()
    if text.endswith("```"):
        text = text[:-3].strip()

    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end != -1:
        text = text[start:end + 1]

    return json.loads(text)


def safe_list(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]
    return []


def normalize_result(result):
    if not isinstance(result, dict):
        result = {}

    nutrition = result.get("nutrition", {})
    if not isinstance(nutrition, dict):
        nutrition = {}

    result["nutrition"] = {
        "calories": str(nutrition.get("calories", "Not available")),
        "protein": str(nutrition.get("protein", "Not available")),
        "carbs": str(nutrition.get("carbs", "Not available")),
        "fat": str(nutrition.get("fat", "Not available")),
        "fiber": str(nutrition.get("fiber", "Not available")),
        "sugar": str(nutrition.get("sugar", "Not available")),
        "sodium": str(nutrition.get("sodium", "Not available")),
    }

    result["food_name"] = str(result.get("food_name", "Unknown food"))
    result["recommendation"] = str(result.get("recommendation", "Eat in moderation"))
    result["quantity"] = str(result.get("quantity", "Moderate portion"))
    result["weekly_frequency"] = str(result.get("weekly_frequency", "Depends on condition"))
    result["reason"] = str(result.get("reason", "General estimate based on the given food and condition."))
    result["what_to_eat"] = safe_list(result.get("what_to_eat", []))
    result["what_to_avoid"] = safe_list(result.get("what_to_avoid", []))
    result["better_alternatives"] = safe_list(result.get("better_alternatives", []))

    return result


def normalize_diet_only_result(result, disease):
    if not isinstance(result, dict):
        result = {}

    meal = result.get("sample_meal_plan", {})
    if not isinstance(meal, dict):
        meal = {}

    return {
        "mode": "diet_only",
        "disease": result.get("disease", disease),
        "diet_summary": result.get("diet_summary", f"Balanced diet guidance for {disease}."),
        "what_to_eat": safe_list(result.get("what_to_eat", [])),
        "what_to_avoid": safe_list(result.get("what_to_avoid", [])),
        "best_habits": safe_list(result.get("best_habits", [])),
        "sample_meal_plan": {
            "breakfast": meal.get("breakfast", "Oats or light healthy breakfast"),
            "lunch": meal.get("lunch", "Balanced lunch with vegetables and protein"),
            "dinner": meal.get("dinner", "Light dinner with easy digestion"),
            "snacks": meal.get("snacks", "Fruits, nuts, or healthy snacks"),
        }
    }


def build_food_prompt(disease, food_text=None, image_mode=False):
    disease_text = disease.strip() if disease.strip() else "No disease/condition provided"

    if image_mode:
        food_part = """
Analyze the uploaded image and identify the most likely food item.
Even if the image is imperfect, blurry, angled, or contains multiple visible features,
still provide the best possible likely food identification.
Do not say you cannot detect unless the image is truly unusable.
If somewhat uncertain, mention that uncertainty inside the reason field only.
"""
    else:
        food_part = f"Analyze this food: {food_text}"

    return f"""
You are a food and health analysis assistant.

User's current disease or condition:
{disease_text}

Task:
{food_part}

Instructions:
- Detect or infer the food name as accurately as possible.
- Estimate nutrition values reasonably.
- Consider the user's disease/condition carefully.
- Tell whether the person should eat it or avoid it.
- Give portion/quantity advice.
- Tell how many times per week it may be eaten.
- Give a short practical reason.
- Also give:
  1. foods the person should eat more often for this condition
  2. foods the person should avoid or limit for this condition
  3. better alternatives to the analyzed food
- Keep suggestions practical and simple.
- Suggestions must be based on the disease/condition, not only on the food.
- Return 4 to 6 items in each suggestion list.
- If no disease is given, provide general healthy suggestions.
- Be medically cautious.
- Return ONLY valid JSON.

Use this JSON format exactly:
{{
  "food_name": "string",
  "nutrition": {{
    "calories": "string",
    "protein": "string",
    "carbs": "string",
    "fat": "string",
    "fiber": "string",
    "sugar": "string",
    "sodium": "string"
  }},
  "recommendation": "Eat / Eat in moderation / Avoid",
  "quantity": "string",
  "weekly_frequency": "string",
  "reason": "string",
  "what_to_eat": ["item 1", "item 2", "item 3", "item 4"],
  "what_to_avoid": ["item 1", "item 2", "item 3", "item 4"],
  "better_alternatives": ["item 1", "item 2", "item 3", "item 4"]
}}
""".strip()


def build_diet_only_prompt(disease):
    return f"""
You are a health food recommendation assistant.

User's disease/condition:
{disease}

Task:
Give direct diet advice without asking for any food name or image.

Instructions:
- Give practical, simple, disease-based diet suggestions.
- Mention what foods are generally good.
- Mention what foods should be limited or avoided.
- Mention daily habits that help.
- Give a small sample meal plan.
- Keep it useful for normal users.
- Be medically cautious.
- Return ONLY valid JSON.

Use this JSON format exactly:
{{
  "mode": "diet_only",
  "disease": "{disease}",
  "diet_summary": "short summary",
  "what_to_eat": ["item 1", "item 2", "item 3", "item 4", "item 5"],
  "what_to_avoid": ["item 1", "item 2", "item 3", "item 4", "item 5"],
  "best_habits": ["habit 1", "habit 2", "habit 3", "habit 4"],
  "sample_meal_plan": {{
    "breakfast": "string",
    "lunch": "string",
    "dinner": "string",
    "snacks": "string"
  }}
}}
""".strip()


def apply_rule_correction(result, disease):
    disease = (disease or "").strip()
    if not disease:
        return result

    try:
        rule_output = analyze_food_by_disease(result.get("nutrition", {}), disease)
        if isinstance(rule_output, dict):
            result["recommendation"] = rule_output.get("recommendation", result.get("recommendation", "Eat in moderation"))
            result["weekly_frequency"] = rule_output.get("frequency", result.get("weekly_frequency", "Depends on condition"))

            gemini_reason = result.get("reason", "").strip()
            rule_reason = rule_output.get("reason", "").strip()

            if gemini_reason and rule_reason:
                result["reason"] = f"{rule_reason} AI note: {gemini_reason}"
            elif rule_reason:
                result["reason"] = rule_reason
    except Exception:
        pass

    return result


def analyze_text_with_gemini(disease, food_text):
    prompt = build_food_prompt(disease=disease, food_text=food_text, image_mode=False)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    result = normalize_result(extract_json(response.text))
    result = apply_rule_correction(result, disease)
    return result


def analyze_image_with_gemini(disease, image_path):
    prompt = build_food_prompt(disease=disease, image_mode=True)
    image = Image.open(image_path)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[image, prompt]
    )
    result = normalize_result(extract_json(response.text))
    result = apply_rule_correction(result, disease)
    return result


def get_diet_suggestion_from_gemini(disease):
    prompt = build_diet_only_prompt(disease)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return normalize_diet_only_result(extract_json(response.text), disease)


def friendly_error_message(prefix, error):
    error_text = str(error)

    if "API_KEY_INVALID" in error_text or "API key not valid" in error_text:
        return "Invalid Gemini API key. Please add a valid key and try again."

    if "429" in error_text:
        return "Gemini rate limit reached. Please wait a little and try again."

    return f"{prefix}: {error_text}"


def render_home(result=None, current_disease=None):
    if current_disease is None:
        current_disease = get_current_disease()

    return render_template(
        "index.html",
        current_disease=current_disease,
        history=get_history(),
        result=result
    )


# =========================
# ROUTES
# =========================
@app.route("/")
def home():
    return render_home(result=None)


@app.route("/set_disease", methods=["POST"])
def update_disease():
    disease = request.form.get("disease", "").strip()
    set_current_disease(disease)
    return render_home(
        result={"message": "Disease/condition saved successfully."},
        current_disease=disease
    )


@app.route("/reset_disease", methods=["POST"])
def reset_disease():
    set_current_disease("")
    return render_home(
        result={"message": "Disease/condition reset successfully. Future analysis will not use the old disease."},
        current_disease=""
    )


@app.route("/reset_all", methods=["POST"])
def reset_all():
    set_current_disease("")
    clear_history()
    return render_template(
        "index.html",
        current_disease="",
        history=[],
        result={"message": "All data reset successfully. Disease cleared and history removed."}
    )


@app.route("/analyze_text", methods=["POST"])
def analyze_text():
    food_name = request.form.get("food_name", "").strip()
    disease = get_current_disease()

    if not food_name:
        return render_home(
            result={"error": "Please enter a food name."},
            current_disease=disease
        )

    try:
        result = analyze_text_with_gemini(disease, food_name)
        save_history(disease, "text", result)
        return render_home(result=result, current_disease=disease)
    except Exception as e:
        return render_home(
            result={"error": friendly_error_message("Gemini text analysis failed", e)},
            current_disease=disease
        )


@app.route("/analyze_image", methods=["POST"])
def analyze_image():
    file = request.files.get("food_image")
    disease = get_current_disease()

    if not file or file.filename == "":
        return render_home(
            result={"error": "Please upload an image."},
            current_disease=disease
        )

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".jpg"

    filename = f"{uuid.uuid4()}{ext}"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)

    image_url = url_for("static", filename=f"uploads/{filename}")

    try:
        result = analyze_image_with_gemini(disease, filepath)
        result["image_path"] = image_url
        save_history(disease, "image", result)
        return render_home(result=result, current_disease=disease)
    except Exception as e:
        return render_home(
            result={
                "error": friendly_error_message("Gemini image analysis failed", e),
                "image_path": image_url
            },
            current_disease=disease
        )


@app.route("/diet_suggestion", methods=["POST"])
def diet_suggestion():
    disease = get_current_disease().strip()

    if not disease:
        return render_home(
            result={"error": "Please save a disease/condition first."},
            current_disease=""
        )

    try:
        result = get_diet_suggestion_from_gemini(disease)
        return render_home(result=result, current_disease=disease)
    except Exception as e:
        return render_home(
            result={"error": friendly_error_message("Diet suggestion failed", e)},
            current_disease=disease
        )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)