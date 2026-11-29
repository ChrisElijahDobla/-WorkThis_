import random
from typing import Any, Callable, Dict, List, Optional, Tuple

WORKOUTS_PER_DAY = 3
WORKOUT_WEEKS = 1
WEEK_DAYS = 7
MEAL_DAYS = 7
REST_DAY_ITEM = "Rest Day \u2014 Active recovery walk & light stretching, 20 min"

MEAL_SLOT_TYPES = {
    "Breakfast": "breakfast",
    "Lunch": "main course",
    "Snack": "snack,appetizer,fingerfood,beverage",
    "Dinner": "main course",
}

SLOT_LABELS: Dict[str, str] = {
    "push": "Push Day",
    "pull": "Pull Day",
    "legs": "Leg Day",
    "upper": "Upper-Body Strength",
    "fullbody": "Full-Body Strength",
    "hiit": "HIIT & Cardio",
    "mobility": "Mobility & Stretching",
    "cardio_easy": "Steady Cardio",
    "cardio_moderate": "Cardio Conditioning",
}

OFFLINE_EXERCISES: Dict[str, List[str]] = {
    "push": ["push-up", "dumbbell bench press", "dumbbell shoulder press", "incline push-up", "triceps dip", "dumbbell fly", "pike push-up"],
    "pull": ["pull-up", "bent over row", "dumbbell row", "lat pulldown", "inverted row", "dumbbell curl", "reverse fly"],
    "legs": ["squat", "lunge", "romanian deadlift", "step-up", "glute bridge", "goblet squat", "calf raise"],
    "upper": ["dumbbell bench press", "shoulder press", "bent over row", "push-up", "lat pulldown", "dumbbell curl"],
    "fullbody": ["kettlebell swing", "deadlift", "squat", "burpee", "thruster", "push-up", "bent over row"],
    "hiit": ["burpee", "jumping jack", "mountain climber", "jump rope", "high knees", "squat jump"],
    "mobility": ["hamstring stretch", "cat-cow", "hip flexor stretch", "shoulder stretch", "child's pose", "world's greatest stretch"],
}

CARDIO_ACTIVITIES: Dict[str, List[str]] = {
    "cardio_easy": ["Brisk walk", "Easy bike ride", "Elliptical", "Swimming laps", "Incline treadmill walk"],
    "cardio_moderate": ["Jog", "Swimming", "Cycling", "Rowing", "Jump rope", "Hike"],
}

OFFLINE_MEALS: Dict[str, Dict[str, List[str]]] = {
    "lose": {
        "Breakfast": ["eggs, oats, berries", "Greek yogurt, berries, chia seeds", "veggie omelette, whole-grain toast", "protein oats with apple and cinnamon"],
        "Lunch": ["grilled chicken, vegetables, a fist of rice", "tuna salad bowl with beans and greens", "turkey and veggie stir-fry, small portion of rice", "lentil soup, side salad, whole-grain bread"],
        "Dinner": ["fish or tofu, big salad, small potato", "baked chicken, roasted vegetables, quinoa", "shrimp and vegetable stir-fry, cauliflower rice", "lean beef, steamed greens, sweet potato"],
        "Snack": ["yogurt or fruit", "apple with a spoon of peanut butter", "cottage cheese and cucumber", "boiled egg and carrot sticks"],
    },
    "maintain": {
        "Breakfast": ["yogurt, fruit, granola", "scrambled eggs, toast, fruit", "oatmeal with banana and nuts", "whole-grain toast, avocado, egg"],
        "Lunch": ["balanced plate, half vegetables", "chicken wrap with salad", "rice bowl with fish, vegetables, egg", "pasta with vegetables and lean mince"],
        "Dinner": ["lean protein, whole grains, greens", "baked fish, brown rice, steamed vegetables", "chicken stir-fry with noodles", "bean and vegetable stew with rice"],
        "Snack": ["nuts or fruit", "hummus with carrot sticks", "yogurt with honey", "whole-grain crackers with cheese"],
    },
    "gain": {
        "Breakfast": ["oats with milk, banana, peanut butter", "three-egg omelette, toast, fruit juice", "pancakes with yogurt and berries", "breakfast burrito with eggs, beans, cheese"],
        "Lunch": ["large rice or pasta bowl with meat and vegetables", "chicken and rice with avocado", "tuna pasta with olive oil and vegetables", "beef and potato bowl with greens"],
        "Dinner": ["protein, starch, olive oil, vegetables", "salmon, rice, roasted vegetables", "chicken curry with rice and naan", "steak, sweet potato, buttered vegetables"],
        "Snack": ["smoothie, nuts, cheese", "peanut butter sandwich and milk", "trail mix and banana", "yogurt, granola, honey"],
    },
}


class _Bag:
    """Draws every item once (in random order) before any item repeats."""
    def __init__(self, items: List[Any], rng=random):
        self.items = list(items)
        self.rng = rng
        self._bag: List[Any] = []

    def next(self) -> Any:
        if not self._bag:
            self._bag = self.items[:]
            self.rng.shuffle(self._bag)
        return self._bag.pop()


def classify_routine(label: str) -> Optional[str]:
    """Maps a template day label to a slot type. None = rest / non-training label."""
    t = (label or "").lower()
    if "yoga" in t or "mobility" in t or "stretch" in t:
        return "mobility"
    if "rest" in t or "easy walk" in t:
        return None
    if "push" in t:
        return "push"
    if "pull" in t:
        return "pull"
    if "leg" in t or "lower-body" in t:
        return "legs"
    if "upper-body" in t:
        return "upper"
    if "full-body" in t:
        return "fullbody"
    if "interval" in t:
        return "hiit"
    if any(k in t for k in ("brisk", "light cardio", "walk", "bike")):
        return "cardio_easy"
    if any(k in t for k in ("jog", "swim", "cardio", "sport", "hike")):
        return "cardio_moderate"
    return None


def _split_label(label: str) -> Tuple[str, str]:
    """'Full-body strength, 3 sets of 10' -> ('Full-body strength', ', 3 sets of 10')."""
    if ":" in label:
        return label.split(":", 1)[0].strip(), ""
    if "," in label:
        head, tail = label.split(",", 1)
        return head.strip(), ", " + tail.strip()
    return label.strip(), ""


def format_day_workouts(day_routines: List[str]) -> str:
    """Formats a day's exercise list with a single category label (e.g. 'Steady Cardio (40 min): A · B · C')."""
    if not day_routines:
        return ""

    unique_raw = list(dict.fromkeys(str(r or "").strip() for r in day_routines if str(r or "").strip()))
    parsed: List[Tuple[str, str, str]] = []
    for text in unique_raw:
        if " \u2014 " in text:
            cat, _, rest = text.partition(" \u2014 ")
        else:
            cat, rest = "", text

        if "," in rest:
            ex_name, _, rx = rest.partition(",")
            ex_name, rx = ex_name.strip(), rx.strip()
        else:
            ex_name, rx = rest.strip(), ""

        if ex_name:
            ex_name = ex_name[0].upper() + ex_name[1:]
        parsed.append((cat.strip(), ex_name, rx))

    categories = [c for c, _, _ in parsed]
    if all(categories) and len(set(categories)) == 1:
        cat_label = categories[0]
        prescriptions = [rx for _, _, rx in parsed]
        if all(prescriptions) and len(set(prescriptions)) == 1:
            names = " · ".join(ex for _, ex, _ in parsed)
            return f"{cat_label} ({prescriptions[0]}): {names}"
        parts = [f"{ex} ({rx})" if rx else ex for _, ex, rx in parsed]
        return f"{cat_label}: {' · '.join(parts)}"

    return " · ".join(unique_raw)


def _active_day_indices(active_days: int, total_days: int = WEEK_DAYS) -> set:
    """Evenly distributes `active_days` workout sessions across `total_days` so rest days sit in between."""
    active_days = max(1, min(total_days, int(active_days)))
    if active_days == total_days:
        return set(range(total_days))
    if active_days == 1:
        return {0}
    return {int(round(i * (total_days - 1) / (active_days - 1))) for i in range(active_days)}


def build_workout_rotation(
    template: List[str],
    get_pool: Callable[[str], Optional[List[str]]],
    days: int = MEAL_DAYS,
    exercises_per_day: int = WORKOUTS_PER_DAY,
    rng=random,
) -> Tuple[List[str], bool]:
    """Builds a full 7-day schedule with `days` active training sessions spaced evenly and
    Rest Days placed in between. Returns (flat_routines_list_of_21, used_api)."""
    active_count = max(1, min(WEEK_DAYS, int(days)))
    exercises_per_day = max(1, int(exercises_per_day))

    active_template = [lbl for lbl in template if classify_routine(lbl) is not None]
    if not active_template:
        active_template = list(template) or ["Full-body strength, 3 sets of 10"]

    active_slots = _active_day_indices(active_count, WEEK_DAYS)
    used_api = False
    bags: Dict[str, _Bag] = {}
    out: List[str] = []
    session_idx = 0

    for day_idx in range(WEEK_DAYS):
        if day_idx not in active_slots:
            out.extend([REST_DAY_ITEM] * exercises_per_day)
            continue

        label = active_template[session_idx % len(active_template)]
        session_idx += 1

        slot = classify_routine(label)
        if slot is None:
            out.extend([REST_DAY_ITEM] * exercises_per_day)
            continue

        raw_base, suffix = _split_label(label)
        category_label = SLOT_LABELS.get(slot, raw_base)

        if slot in CARDIO_ACTIVITIES:
            if slot not in bags:
                bags[slot] = _Bag(CARDIO_ACTIVITIES[slot], rng)
            for _ in range(exercises_per_day):
                out.append(f"{category_label} \u2014 {bags[slot].next()}{suffix or ', 30 min'}")
            continue

        if slot not in bags:
            api_pool = None if slot == "mobility" else get_pool(slot)
            if api_pool:
                used_api = True
            bags[slot] = _Bag(api_pool or OFFLINE_EXERCISES[slot], rng)

        if slot == "mobility" and not suffix:
            suffix = ", 20 min"

        for _ in range(exercises_per_day):
            out.append(f"{category_label} \u2014 {bags[slot].next()}{suffix}")

    return out, used_api


def ensure_seven_day_meals(meals: List[str], days: int = MEAL_DAYS) -> List[str]:
    """Guarantees a full 7-day (28-meal) list even when rendering older 4-day saved plans."""
    if not meals:
        return []
    target_len = days * 4
    if len(meals) >= target_len:
        return meals[:target_len]
    usable_len = (len(meals) // 4) * 4 or len(meals)
    base = meals[:usable_len]
    return [base[i % len(base)] for i in range(target_len)]

def ensure_seven_day_workouts(routines: List[str], days: int = WEEK_DAYS) -> List[str]:
    """Guarantees a 7-day workout list, inserting Rest Days between sessions for legacy <7-day plans."""
    if not routines:
        return []
    step = WORKOUTS_PER_DAY if len(routines) % WORKOUTS_PER_DAY == 0 else 1
    chunks = [routines[i : i + step] for i in range(0, len(routines), step)]
    if len(chunks) >= days:
        return routines

    active_slots = _active_day_indices(len(chunks), days)
    out: List[str] = []
    chunk_idx = 0
    for d in range(days):
        if d in active_slots and chunk_idx < len(chunks):
            out.extend(chunks[chunk_idx])
            chunk_idx += 1
        else:
            out.extend([REST_DAY_ITEM] * step)
    return out


def meal_query(calc: Dict[str, Any], share: float, rtype: str, slack: float, strict: bool) -> Dict[str, Any]:
    kcal = calc["tdee"] * share
    params: Dict[str, Any] = {
        "type": rtype,
        "minCalories": max(80, int(kcal * (1 - slack))),
        "maxCalories": int(kcal * (1 + slack)),
    }
    if strict:
        params["minProtein"] = int(calc["protein"] * share * 0.7)
        params["maxFat"] = int(calc["fat"] * share * 1.5) + 1
        params["maxCarbs"] = int(calc["carbs"] * share * 1.5) + 1
    return params


def build_meal_rotation(
    calc: Dict[str, Any],
    goal: str,
    shares: Dict[str, float],
    fetch_pool: Callable[[str, Dict[str, Any]], Optional[List[Dict[str, Any]]]],
    days: int = MEAL_DAYS,
    rng=random,
) -> Tuple[List[str], bool]:
    days = max(1, int(days))
    used_api = False
    seen_ids = set()
    per_slot: Dict[str, List[str]] = {}

    for label, share in shares.items():
        target = calc["tdee"] * share
        is_snack = label == "Snack"
        passes = ((0.35, False), (0.55, False)) if is_snack else ((0.15, True), (0.25, False))
        cal_tolerance = 75 if is_snack else 0

        cands: List[Dict[str, Any]] = []
        cand_ids = set()
        for slack, strict in passes:
            raw = fetch_pool(
                label,
                meal_query(calc, share, MEAL_SLOT_TYPES.get(label, "main course"), slack, strict),
            ) or []
            for c in raw:
                if (
                    c["id"] not in seen_ids
                    and c["id"] not in cand_ids
                    and abs(c["kcal"] - target) <= max(target * slack, cal_tolerance)
                ):
                    cands.append(c)
                    cand_ids.add(c["id"])
            if len(cands) >= days:
                break

        rng.shuffle(cands)
        chosen = cands[:days]
        seen_ids.update(c["id"] for c in chosen)
        items = [f"{label}: {c['title']}" for c in chosen]
        if chosen:
            used_api = True

        offline = list(OFFLINE_MEALS.get(goal, OFFLINE_MEALS["maintain"]).get(label, []))
        rng.shuffle(offline)
        for text in offline:
            if len(items) >= days:
                break
            items.append(f"{label}: {text}")
        while len(items) < days and items:
            items.append(items[len(items) % len(chosen or items)])
        per_slot[label] = items

    meals: List[str] = []
    for d in range(days):
        for label in shares:
            slot_items = per_slot[label]
            if slot_items:
                meals.append(slot_items[d % len(slot_items)])
    return meals, used_api