import re


def extract_number(value):
    if value is None:
        return 0.0

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip().lower()
    match = re.search(r"[-+]?\d*\.?\d+", text)
    if match:
        try:
            return float(match.group())
        except ValueError:
            return 0.0
    return 0.0


def normalize_disease(disease):
    d = (disease or "").strip().lower()

    mapping = {
        "bp": "high_bp",
        "high bp": "high_bp",
        "high blood pressure": "high_bp",
        "hypertension": "high_bp",
        "obese": "obesity",
        "overweight": "obesity",
        "heart problem": "heart_disease",
        "heart disease": "heart_disease",
        "cardiac": "heart_disease",
        "kidney problem": "kidney_disease",
        "kidney disease": "kidney_disease",
        "renal disease": "kidney_disease",
        "sugar": "diabetes",
        "diabetic": "diabetes",
        "acid reflux": "acidity",
        "gastric": "acidity",
    }

    return mapping.get(d, d)


def analyze_food_by_disease(food, disease):
    disease = normalize_disease(disease)

    calories = extract_number(food.get("calories", 0))
    sugar = extract_number(food.get("sugar", 0))
    sodium = extract_number(food.get("sodium", 0))
    fat = extract_number(food.get("fat", 0))
    carbs = extract_number(food.get("carbs", 0))
    fiber = extract_number(food.get("fiber", 0))

    if disease == "diabetes":
        if sugar > 15 or carbs > 30:
            return {
                "recommendation": "Avoid or eat very rarely",
                "frequency": "Rarely",
                "reason": "This food is high in sugar or carbs and may raise blood sugar quickly."
            }
        elif sugar > 10 or carbs > 20:
            return {
                "recommendation": "Eat in moderation",
                "frequency": "1-2 times/week",
                "reason": "This food has moderate sugar or carbs, so portion control is important."
            }
        elif fiber >= 3:
            return {
                "recommendation": "Good choice",
                "frequency": "3-5 times/week",
                "reason": "Lower sugar with decent fiber makes it a better option for diabetes."
            }
        else:
            return {
                "recommendation": "Can eat",
                "frequency": "2-4 times/week",
                "reason": "This is a relatively better option for diabetes when eaten in moderation."
            }

    elif disease == "high_bp":
        if sodium > 400:
            return {
                "recommendation": "Avoid",
                "frequency": "Rarely",
                "reason": "This food is high in sodium and may worsen blood pressure."
            }
        elif sodium > 150:
            return {
                "recommendation": "Eat in moderation",
                "frequency": "1-2 times/week",
                "reason": "This food has moderate sodium and should be limited."
            }
        else:
            return {
                "recommendation": "Can eat",
                "frequency": "3-6 times/week",
                "reason": "This is a lower sodium option."
            }

    elif disease == "obesity":
        if calories > 300 or fat > 15:
            return {
                "recommendation": "Limit intake",
                "frequency": "1 time/week",
                "reason": "This food is high in calories or fat."
            }
        elif fiber >= 3:
            return {
                "recommendation": "Better option",
                "frequency": "3-5 times/week",
                "reason": "Fiber may help with fullness and appetite control."
            }
        else:
            return {
                "recommendation": "Can eat in moderation",
                "frequency": "2-4 times/week",
                "reason": "This food is not extremely high in calories."
            }

    elif disease == "heart_disease":
        if sodium > 300 or fat > 15:
            return {
                "recommendation": "Avoid",
                "frequency": "Rarely",
                "reason": "High sodium or fat is not good for heart health."
            }
        else:
            return {
                "recommendation": "Can eat",
                "frequency": "2-5 times/week",
                "reason": "This is a better choice for heart health."
            }

    elif disease == "kidney_disease":
        if sodium > 200:
            return {
                "recommendation": "Avoid or restrict",
                "frequency": "Rarely",
                "reason": "Higher sodium may be unsuitable in kidney-related dietary control."
            }
        else:
            return {
                "recommendation": "Can eat with caution",
                "frequency": "1-3 times/week",
                "reason": "Looks lower in sodium, but kidney diets should still be individualized."
            }

    elif disease == "acidity":
        if fat > 15:
            return {
                "recommendation": "Avoid",
                "frequency": "Rarely",
                "reason": "High-fat foods may worsen acidity symptoms."
            }
        else:
            return {
                "recommendation": "Usually okay",
                "frequency": "2-5 times/week",
                "reason": "This food is not very high in fat, so it may be easier to tolerate."
            }

    else:
        if calories > 400:
            return {
                "recommendation": "Eat in moderation",
                "frequency": "1-2 times/week",
                "reason": "This is calorie-dense, so avoid eating it too often."
            }
        else:
            return {
                "recommendation": "Can eat",
                "frequency": "3-6 times/week",
                "reason": "This food is generally okay in moderation."
            }