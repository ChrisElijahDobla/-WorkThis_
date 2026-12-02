import re
import os
import random
import bcrypt
import json
import secrets
import requests
import csv
import datetime
from pathlib import Path
from urllib.parse import quote, urlencode
from typing import Dict, Any, Optional, List, Tuple
from Database import DatabaseManager
from Models import UserMetrics, FitAPIAdapter, RecPlanFactory
from FetchVar import build_workout_rotation, build_meal_rotation, format_day_workouts, ensure_seven_day_workouts, ensure_seven_day_meals, WORKOUTS_PER_DAY, WORKOUT_WEEKS, MEAL_DAYS

# Add near the top of Services.py (below imports)
class FallbackTemplateRuleError(Exception):
    """Raised when a fallback template violates WorkThis! domain or safety rules."""
    pass

class AuthService:
    """Manages user registration, strong password validation, BCrypt authentication, and role checking."""
    PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*[^A-Za-z0-9]).{8,}$")

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    @classmethod
    def validate_password_strength(cls, raw_password: str, confirm_password: str) -> Optional[str]:
        if not raw_password or not cls.PASSWORD_PATTERN.match(raw_password):
            return "Password must be at least 8 characters and include 1 uppercase letter, 1 lowercase letter, and 1 special character."
        if raw_password != confirm_password:
            return "Passwords do not match."
        return None

    def register_user(self, email: str, raw_password: str, confirm_password: str, full_name: str, agreed_terms: bool = True) -> Optional[str]:
        if not agreed_terms:
            return "You must agree to the Terms of Service and Privacy Policy to create an account."

        pw_error = self.validate_password_strength(raw_password, confirm_password)
        if pw_error:
            return pw_error

        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(raw_password.encode("utf-8"), salt).decode("utf-8")

        name_parts = full_name.strip().split(" ", 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        try:
            query = """
                INSERT INTO User (email, password_hash, first_name, last_name)
                VALUES (%s, %s, %s, %s)
            """
            cursor.execute(query, (email.lower().strip(), hashed, first_name, last_name))
            conn.commit()
            return None
        except Exception:
            conn.rollback()
            return "An account with this email already exists. Log in instead."
        finally:
            cursor.close()
            conn.close()

    def authenticate_user(self, email: str, raw_password: str) -> Optional[Dict[str, Any]]:
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = "SELECT * FROM User WHERE email = %s"
            cursor.execute(query, (email.lower().strip(),))
            user = cursor.fetchone()
            if user and bcrypt.checkpw(raw_password.encode("utf-8"), user["password_hash"].encode("utf-8")):
                user.pop("password_hash")
                return user
            return None
        finally:
            cursor.close()
            conn.close()
    
    GITHUB_AUTH_URL = "https://github.com/login/oauth/authorize"
    GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
    GITHUB_USER_URL = "https://api.github.com/user"
    GITHUB_EMAILS_URL = "https://api.github.com/user/emails"

    @classmethod
    def get_github_authorize_url(cls, redirect_uri: str, state: str) -> Optional[str]:
        client_id = os.environ.get("GITHUB_CLIENT_ID", "Ov23lijLbvX3QAOk822A").strip()
        if not client_id:
            return None
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
        return f"{cls.GITHUB_AUTH_URL}?{urlencode(params)}"

    @classmethod
    def exchange_github_code(cls, code: str, redirect_uri: str) -> Optional[Dict[str, str]]:
        client_id = os.environ.get("GITHUB_CLIENT_ID", "Ov23lijLbvX3QAOk822A").strip()
        client_secret = os.environ.get("GITHUB_CLIENT_SECRET", "2a22e65b22acca9f94fe259ebb7421a7d902ced4").strip()
        if not (client_id and client_secret):
            return None

        try:
            token_res = requests.post(
                cls.GITHUB_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                },
                headers={"Accept": "application/json"},
                timeout=8,
            )
            if token_res.status_code != 200:
                return None

            access_token = token_res.json().get("access_token")
            if not access_token:
                return None

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            }
            user_res = requests.get(cls.GITHUB_USER_URL, headers=headers, timeout=8)
            if user_res.status_code != 200:
                return None
            profile = user_res.json()

            email = (profile.get("email") or "").strip().lower()
            full_name = (profile.get("name") or profile.get("login") or "").strip()

            # GitHub omits private emails on /user; fetch the primary verified email from /user/emails
            if not email:
                emails_res = requests.get(cls.GITHUB_EMAILS_URL, headers=headers, timeout=8)
                if emails_res.status_code == 200:
                    emails = emails_res.json()
                    primary = next(
                        (e["email"] for e in emails if e.get("primary") and e.get("verified")),
                        None,
                    )
                    email = (primary or (emails[0]["email"] if emails else "")).strip().lower()

            if not email:
                return None
            return {"email": email, "name": full_name or email.split("@")[0]}
        except Exception as e:
            print(f"GitHub OAuth error: {e}")
            return None

    def login_or_register_oauth(self, email: str, full_name: str) -> Tuple[Dict[str, Any], bool]:
        """Logs in an existing user by email or creates a new account with an unguessable password hash."""
        clean_email = email.lower().strip()
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM User WHERE email = %s", (clean_email,))
            existing = cursor.fetchone()
            if existing:
                existing.pop("password_hash", None)
                return existing, False

            random_hash = bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt()).decode("utf-8")
            name_parts = (full_name or clean_email.split("@")[0]).strip().split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""

            cursor.execute(
                "INSERT INTO User (email, password_hash, first_name, last_name) VALUES (%s, %s, %s, %s)",
                (clean_email, random_hash, first_name, last_name),
            )
            conn.commit()

            cursor.execute("SELECT * FROM User WHERE user_id = %s", (cursor.lastrowid,))
            new_user = cursor.fetchone()
            new_user.pop("password_hash", None)
            return new_user, True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()
    def _verify_user_password(self, cursor, user_id: int, raw_password: str) -> bool:
        cursor.execute("SELECT password_hash FROM User WHERE user_id = %s", (user_id,))
        row = cursor.fetchone()
        if not row or not raw_password:
            return False
        pw_hash = row["password_hash"] if isinstance(row, dict) else row[0]
        return bcrypt.checkpw(raw_password.encode("utf-8"), pw_hash.encode("utf-8"))

    def clear_user_data(self, user_id: int, raw_password: str) -> Optional[str]:
        """Wipes all metrics, saved plans, and progressive state while preserving the User account."""
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if not self._verify_user_password(cursor, user_id, raw_password):
                return "Incorrect password. Your data was not cleared."

            cursor.execute("SELECT workout_id, diet_id FROM Saved_plan WHERE user_id = %s", (user_id,))
            plan_links = cursor.fetchall()

            cursor.execute("DELETE FROM Progressive_state WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM Saved_plan WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM User_metric WHERE user_id = %s", (user_id,))

            for link in plan_links:
                cursor.execute(
                    "DELETE FROM Workout_plan WHERE workout_id = %s AND target_goal NOT LIKE 'fallback_%%'",
                    (link["workout_id"],),
                )
                cursor.execute(
                    "DELETE FROM Diet_plan WHERE diet_id = %s AND target_goal NOT LIKE 'fallback_%%'",
                    (link["diet_id"],),
                )

            try:
                cursor.execute("UPDATE User SET ftue_done = 0 WHERE user_id = %s", (user_id,))
            except Exception:
                pass  # Safe fallback if ftue_done column is not enabled

            conn.commit()
            return None
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()
            conn.close()

    def delete_user_account(self, user_id: int, raw_password: str) -> Optional[str]:
        """Permanently deletes the user account and all cascading MySQL records."""
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if not self._verify_user_password(cursor, user_id, raw_password):
                return "Incorrect password. Account deletion canceled."

            cursor.execute("SELECT workout_id, diet_id FROM Saved_plan WHERE user_id = %s", (user_id,))
            plan_links = cursor.fetchall()

            # Cascades to User_metric, Saved_plan, and Progressive_state
            cursor.execute("DELETE FROM User WHERE user_id = %s", (user_id,))

            for link in plan_links:
                cursor.execute(
                    "DELETE FROM Workout_plan WHERE workout_id = %s AND target_goal NOT LIKE 'fallback_%%'",
                    (link["workout_id"],),
                )
                cursor.execute(
                    "DELETE FROM Diet_plan WHERE diet_id = %s AND target_goal NOT LIKE 'fallback_%%'",
                    (link["diet_id"],),
                )

            conn.commit()
            return None
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()
            conn.close()


class APIService:
    """Handles external API calls, secure GIF proxying, and normalized caching for ExerciseDB & Spoonacular."""
    # Maps broad fallback routine labels to concrete ExerciseDB search terms
    ROUTINE_KEYWORD_MAP = {
        "push day": ["bench press", "push up"],
        "pull day": ["pull up", "bent over row"],
        "leg day": ["squat", "lunge"],
        "upper-body strength": ["dumbbell bench press", "shoulder press"],
        "lower-body strength": ["lunge", "squat"],
        "full-body strength": ["kettlebell swing", "squat"],
        "full-body compound lifts": ["deadlift", "squat"],
        "brisk walk or bike": ["walking", "cycling"],
        "jog or swim": ["running", "run"],
        "intervals": ["burpee", "jumping jack"],
        "light cardio": ["cycling", "stationary bike"],
        "cardio of your choice": ["jump rope", "jumping jack"],
        "long walk": ["walking", "treadmill"],
        "yoga or mobility": ["stretch", "hamstring stretch"],
        "easy walk or stretching": ["stretch", "walking"],
        "sport or hike": ["step up", "lunge"],
        "rest": ["stretch", "hamstring stretch"],
        "rest or easy walk": ["stretch", "walking"],
    }

    def __init__(self, exercisedb_key: str, spoonacular_key: str):
        self.exercisedb_key = (exercisedb_key or "").strip()
        self.spoonacular_key = (spoonacular_key or "").strip()
        self._exercise_detail_cache: Dict[str, Dict[str, Any]] = {}
        self._exercise_raw_gif_map: Dict[str, str] = {}
        self._exercise_gif_bytes_cache: Dict[str, Tuple[bytes, str]] = {}
        self._meal_detail_cache: Dict[str, Dict[str, Any]] = {}
        self._slot_pool_cache: Dict[str, List[str]] = {}
        self.gif_cache_dir = Path("storage/gif_cache")
        self.gif_cache_dir.mkdir(parents=True, exist_ok=True)

    def _exercisedb_headers(self) -> Dict[str, str]:
        return {
            "X-RapidAPI-Key": self.exercisedb_key,
            "X-RapidAPI-Host": "exercisedb.p.rapidapi.com"
        }

    SLOT_ENDPOINTS = {
        "push": "exercises/target/pectorals",
        "pull": "exercises/target/lats",
        "legs": "exercises/bodyPart/upper%20legs",
        "upper": "exercises/target/delts",
        "fullbody": "exercises/bodyPart/back",
        "hiit": "exercises/bodyPart/cardio",
    }

    def get_slot_pool(self, slot: str) -> Optional[List[str]]:
        """Exercise names for one workout slot type (cached per server run)."""
        if slot in self._slot_pool_cache:
            return self._slot_pool_cache[slot]
        path = self.SLOT_ENDPOINTS.get(slot)
        if not (self.exercisedb_key and path):
            return None
        try:
            res = requests.get(f"https://exercisedb.p.rapidapi.com/{path}",
                               headers=self._exercisedb_headers(), params={"limit": 40}, timeout=5)
            if res.status_code == 200:
                data = res.json()
                names = []
                if isinstance(data, list):
                    for item in data:
                        normalized = self._normalize_exercisedb_item(item)
                        key = self._normalize_key(item.get("name", ""))
                        if normalized and key:
                            self._exercise_detail_cache[key] = normalized
                            names.append(key)
                if names:
                    self._slot_pool_cache[slot] = names
                    return names
        except Exception as e:
            print(f"ExerciseDB pool fetch failed for '{slot}': {e}")
        return None

    def fetch_meal_pool(self, slot_label: str, params: Dict[str, Any], daily_kcal: int) -> Optional[List[Dict[str, Any]]]:
        """Candidate recipes for one meal slot, filtered by the plan's calorie/macro window."""
        if not self.spoonacular_key:
            return None
        query = {
            "apiKey": self.spoonacular_key,
            "number": 12,
            "sort": "random",
            "addRecipeInformation": True,
            "addRecipeNutrition": True,
            "fillIngredients": True,
            "instructionsRequired": True,
            **params,
        }
        try:
            res = requests.get("https://api.spoonacular.com/recipes/complexSearch", params=query, timeout=6)
            if res.status_code != 200:
                return None
            pool = []
            for r in res.json().get("results", []):
                nutrients = (r.get("nutrition") or {}).get("nutrients", [])
                kcal = next((n.get("amount") for n in nutrients if n.get("name") == "Calories"), None)
                title = str(r.get("title", "")).strip()
                if kcal is None or not r.get("id") or not title:
                    continue
                self._meal_detail_cache[self._normalize_key(title)] = self._normalize_spoonacular_recipe(r, daily_kcal)
                pool.append({"id": r["id"], "title": title, "kcal": float(kcal)})
            return pool
        except Exception as e:
            print(f"Spoonacular pool fetch failed for '{slot_label}': {e}")
            return None

    def fetch_exercises(self, goal: str):
        if not self.exercisedb_key:
            return None

        # Use valid ExerciseDB v1 bodyPart / target endpoints
        if goal == "lose":
            url = "https://exercisedb.p.rapidapi.com/exercises/bodyPart/cardio"
        elif goal == "gain":
            url = "https://exercisedb.p.rapidapi.com/exercises/target/pectorals"
        else:
            url = "https://exercisedb.p.rapidapi.com/exercises/bodyPart/upper%20legs"

        try:
            res = requests.get(url, headers=self._exercisedb_headers(), params={"limit": 7}, timeout=5)
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, list) and data:
                    for item in data:
                        normalized = self._normalize_exercisedb_item(item)
                        if normalized:
                            ex_key = self._normalize_key(item.get("name", ""))
                            if ex_key:
                                self._exercise_detail_cache[ex_key] = normalized
                    return FitAPIAdapter.adapt_exercisedb_response(data)
        except Exception as e:
            print(f"ExerciseDB connection failed: {e}")
        return None

    def fetch_meals(self, daily_kcal: int, goal: str):
        if not self.spoonacular_key:
            return None
        url = "https://api.spoonacular.com/recipes/complexSearch"
        params = {
            "apiKey": self.spoonacular_key,
            "maxCalories": int(daily_kcal * 0.35),
            "number": 4,
            "addRecipeInformation": True,
            "fillIngredients": True,
            "instructionsRequired": True
        }
        try:
            res = requests.get(url, params=params, timeout=5)
            if res.status_code == 200:
                data = res.json()
                for recipe in data.get("results", []):
                    title_key = self._normalize_key(recipe.get("title", ""))
                    if title_key:
                        self._meal_detail_cache[title_key] = self._normalize_spoonacular_recipe(recipe, daily_kcal)
                return FitAPIAdapter.adapt_spoonacular_response(data)
        except Exception as e:
            print(f"Spoonacular connection failed: {e}")
        return None

    @staticmethod
    def _normalize_key(text: str) -> str:
        return re.sub(r"\s+", " ", (text or "").strip().lower())

    def _normalize_exercisedb_item(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(item, dict):
            return None
        ex_id = str(item.get("id", "")).strip()
        raw_gif = item.get("gifUrl") or item.get("imageUrl")
        if ex_id and isinstance(raw_gif, str) and raw_gif.startswith("http"):
            self._exercise_raw_gif_map[ex_id] = raw_gif

        # Always route through backend proxy when exercise ID is present so RapidAPI /image works reliably
        if ex_id:
            image_url = f"/api/exercise-image/{quote(ex_id)}"
        elif isinstance(raw_gif, str) and raw_gif.startswith("http"):
            image_url = raw_gif
        else:
            image_url = None

        instructions = [
            str(step).strip()
            for step in (item.get("instructions") or [])
            if str(step).strip()
        ]
        secondary = [
            str(m).strip().capitalize()
            for m in (item.get("secondaryMuscles") or [])
            if str(m).strip()
        ]

        return {
            "id": ex_id,
            "api_name": str(item.get("name", "")).strip().title(),
            "image_url": image_url,
            "body_part": str(item.get("bodyPart", "Full Body")).strip().title(),
            "target": str(item.get("target", "General Conditioning")).strip().title(),
            "equipment": str(item.get("equipment", "Bodyweight")).strip().title(),
            "secondary_muscles": secondary,
            "instructions": instructions
        }

    def fetch_exercise_image_bytes(self, exercise_id: str) -> Optional[Tuple[bytes, str]]:
        """Fetches and caches animated GIF bytes from ExerciseDB's /image endpoint securely."""
        clean_id = re.sub(r"[^A-Za-z0-9_-]", "", (exercise_id or "").strip())
        if not clean_id:
            return None

        # 1. Check RAM cache first
        if clean_id in self._exercise_gif_bytes_cache:
            return self._exercise_gif_bytes_cache[clean_id]

        # 2. Check persistent disk cache ("rb" binary read)
        disk_file = self.gif_cache_dir / f"{clean_id}.gif"
        if disk_file.exists():
            with open(disk_file, mode="rb") as f:
                data = f.read()
            self._exercise_gif_bytes_cache[clean_id] = (data, "image/gif")
            return self._exercise_gif_bytes_cache[clean_id]

        # 3. Fetch from RapidAPI and save to disk ("wb" binary write)
        if self.exercisedb_key:
            for resolution in ("360", "180"):
                try:
                    res = requests.get(
                        "https://exercisedb.p.rapidapi.com/image",
                        headers=self._exercisedb_headers(),
                        params={"resolution": resolution, "exerciseId": clean_id},
                        timeout=6
                    )
                    ctype = res.headers.get("Content-Type", "")
                    if res.status_code == 200 and res.content and (
                        ctype.startswith("image/") or res.content[:6] in (b"GIF87a", b"GIF89a")
                    ):
                        mime = ctype if ctype.startswith("image/") else "image/gif"
                        with open(disk_file, mode="wb") as f:
                            f.write(res.content)
                        self._exercise_gif_bytes_cache[clean_id] = (res.content, mime)
                        return self._exercise_gif_bytes_cache[clean_id]
                    if res.status_code in (401, 403, 429):
                        break
                except Exception as e:
                    print(f"ExerciseDB /image fetch failed for ID '{clean_id}': {e}")

        # 4. Secondary fallback if a direct gifUrl was captured in the exercise metadata
        raw_gif = self._exercise_raw_gif_map.get(clean_id)
        if raw_gif:
            try:
                res = requests.get(raw_gif, timeout=6)
                ctype = res.headers.get("Content-Type", "")
                if res.status_code == 200 and res.content and ctype.startswith("image/"):
                    with open(disk_file, mode="wb") as f:
                        f.write(res.content)
                    self._exercise_gif_bytes_cache[clean_id] = (res.content, ctype)
                    return self._exercise_gif_bytes_cache[clean_id]
            except Exception as e:
                print(f"ExerciseDB raw gifUrl fallback failed for ID '{clean_id}': {e}")

        return None

    @classmethod
    def _default_prescription(cls, text: str) -> str:
        t = text.lower()
        if any(k in t for k in ("stretch", "mobility", "yoga")):
            return "20 min · hold each stretch 30 sec"
        if any(k in t for k in ("walk", "bike", "jog", "swim", "cardio", "row", "hike", "elliptical")):
            return "30-40 min · steady moderate pace"
        if "rest" in t:
            return "Active recovery · light walking"
        return "3 sets of 10-12 reps · 60 sec rest"

    @classmethod
    def parse_workout_step(cls, raw_step: str) -> Dict[str, Any]:
        """Splits a workout step into specific exercise title, category/prescription metadata, and search candidates."""
        text = (raw_step or "Active Recovery").strip()
        equipment = ""
        paren_match = re.search(r"\(([^)]+)\)", text)
        if paren_match:
            equipment = paren_match.group(1).strip().capitalize()
            text_no_parens = re.sub(r"\s*\([^)]+\)", "", text).strip()
        else:
            text_no_parens = text

        chosen, chosen_rx = "", ""
        if " \u2014 " in text_no_parens:
            text_no_parens, _, rest = text_no_parens.partition(" \u2014 ")
            chosen, _, chosen_rx = rest.partition(",")
            chosen, chosen_rx = chosen.strip(), chosen_rx.strip()

        prescription = cls._default_prescription(raw_step)
        meta_parts: List[str] = []
        if equipment:
            meta_parts.append(equipment)

        if ":" in text_no_parens:
            head, tail = text_no_parens.split(":", 1)
            category_title = head.strip()
            if tail.strip() and not chosen:
                meta_parts.append(tail.strip())
                prescription = f"Focus: {tail.strip()} · {prescription}"
        elif "," in text_no_parens:
            head, tail = text_no_parens.split(",", 1)
            category_title = head.strip()
            if tail.strip() and not chosen_rx:
                prescription = tail.strip().capitalize()
        else:
            category_title = text_no_parens

        if chosen:
            display_title = chosen[0].upper() + chosen[1:]
            if category_title:
                meta_parts.append(category_title)
            if chosen_rx:
                prescription = chosen_rx[0].upper() + chosen_rx[1:]
            meta_parts.append(prescription)
            candidates = [cls._normalize_key(chosen)]
        else:
            norm_cat = cls._normalize_key(category_title)
            mapped = cls.ROUTINE_KEYWORD_MAP.get(norm_cat)
            if mapped:
                display_title = mapped[0].title()
                meta_parts.extend([category_title, prescription])
                candidates = list(mapped)
            else:
                display_title = category_title or text
                meta_parts.append(prescription)
                candidates = [norm_cat]
                words = norm_cat.split()
                if len(words) > 1:
                    candidates.append(words[-1])

        return {
            "name": display_title,
            "meta": " · ".join(dict.fromkeys(p for p in meta_parts if p)),
            "equipment": equipment or "Bodyweight",
            "prescription": prescription,
            "candidates": candidates,
        }

    def get_exercise_details(self, parsed_workout: Dict[str, Any]) -> Dict[str, Any]:
        """Retrieves and caches ExerciseDB GIF URL + full exercise instructions & muscle metadata."""
        candidates = parsed_workout.get("candidates", ["squat"])
        primary_key = self._normalize_key(candidates[0] if candidates else "squat")

        if primary_key in self._exercise_detail_cache:
            cached = self._exercise_detail_cache[primary_key]
            return self._merge_workout_details(parsed_workout, cached)

        if self.exercisedb_key:
            seen = set()
            for candidate in candidates:
                c_key = self._normalize_key(candidate)
                if not c_key or c_key in seen:
                    continue
                seen.add(c_key)

                if c_key in self._exercise_detail_cache:
                    cached = self._exercise_detail_cache[c_key]
                    self._exercise_detail_cache[primary_key] = cached
                    return self._merge_workout_details(parsed_workout, cached)

                try:
                    url = f"https://exercisedb.p.rapidapi.com/exercises/name/{quote(c_key)}"
                    res = requests.get(url, headers=self._exercisedb_headers(), params={"limit": 3}, timeout=5)
                    if res.status_code == 200:
                        items = res.json()
                        if isinstance(items, list) and items:
                            normalized = self._normalize_exercisedb_item(items[0])
                            if normalized:
                                self._exercise_detail_cache[primary_key] = normalized
                                self._exercise_detail_cache[c_key] = normalized
                                return self._merge_workout_details(parsed_workout, normalized)
                    elif res.status_code in (401, 403, 429):
                        break
                except Exception as e:
                    print(f"ExerciseDB detail lookup failed for '{c_key}': {e}")

        # Structured offline fallback when API key is missing or rate-limited
        fallback_detail = {
            "id": "",
            "api_name": parsed_workout["name"],
            "image_url": None,
            "body_part": "Full Body",
            "target": "Strength & Conditioning",
            "equipment": parsed_workout.get("equipment", "Bodyweight"),
            "secondary_muscles": ["Core Stabilizers"],
            "instructions": [
                f"Warm up for 5 minutes with dynamic joint mobility before starting {parsed_workout['name']}.",
                f"Perform {parsed_workout['prescription']} with controlled tempo and steady breathing.",
                "Maintain neutral spine alignment throughout each repetition and rest 60–90 seconds between sets."
            ]
        }
        return self._merge_workout_details(parsed_workout, fallback_detail)

    @staticmethod
    def _merge_workout_details(parsed_workout: Dict[str, Any], api_detail: Dict[str, Any]) -> Dict[str, Any]:
        resolved_name = api_detail.get("api_name") or parsed_workout["name"]
        instructions = api_detail.get("instructions") or [
            f"Set up your stance and equipment ({api_detail.get('equipment', 'Bodyweight')}) with core braced.",
            f"Execute {parsed_workout['prescription']} through a full, pain-free range of motion.",
            "Control the lowering phase for 2 seconds and exhale during exertion."
        ]
        return {
            "name": resolved_name,
            "meta": parsed_workout["meta"],
            "image_url": api_detail.get("image_url"),
            "details": {
                "matched_exercise": resolved_name,
                "body_part": api_detail.get("body_part", "Full Body"),
                "target": api_detail.get("target", "General Conditioning"),
                "equipment": api_detail.get("equipment", parsed_workout.get("equipment", "Bodyweight")),
                "prescription": parsed_workout["prescription"],
                "secondary_muscles": api_detail.get("secondary_muscles", []),
                "instructions": instructions
            }
        }

    MEAL_SHARES = {"Breakfast": 0.25, "Lunch": 0.35, "Snack": 0.10, "Dinner": 0.30}

    @classmethod
    def parse_meal_step(cls, raw_meal: str, daily_kcal: int = 0) -> Dict[str, Any]:
        """Splits a meal string into meal title, meal-type/calorie tag, and Spoonacular query."""
        text = (raw_meal or "Balanced Whole-Food Meal").strip()
        if ":" in text:
            prefix, rest = text.split(":", 1)
            meal_type = prefix.strip().capitalize()
            meal_title = rest.strip() or text
        else:
            meal_type = "Daily Fuel"
            meal_title = text

        clean_query = re.split(r"[,;/]|\bor\b", meal_title, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        clean_query = re.sub(r"\b(a fist of|big|small|large|bowl with)\b", "", clean_query, flags=re.IGNORECASE)
        clean_query = re.sub(r"\s+", " ", clean_query).strip() or meal_title

        share = cls.MEAL_SHARES.get(meal_type, 0.30)
        est_meal_kcal = int(round((daily_kcal * share) / 10) * 10) if daily_kcal and daily_kcal > 0 else 500
        tag = f"{meal_type} · ~{est_meal_kcal:,} kcal" if daily_kcal and daily_kcal > 0 else f"{meal_type} · Balanced Macros"

        return {
            "name": meal_title[0].upper() + meal_title[1:] if meal_title else text,
            "meal_type": meal_type,
            "est_kcal": est_meal_kcal,
            "tag": tag,
            "search_keyword": clean_query.lower()
        }

    def _normalize_spoonacular_recipe(self, recipe: Dict[str, Any], daily_kcal: int = 0) -> Dict[str, Any]:
        img_url = recipe.get("image")
        image_url = img_url if isinstance(img_url, str) and img_url.startswith("http") else None

        ingredients = [
            str(ing.get("original")).strip()
            for ing in (recipe.get("extendedIngredients") or [])
            if isinstance(ing, dict) and ing.get("original")
        ]

        instructions: List[str] = []
        for group in (recipe.get("analyzedInstructions") or []):
            for step in (group.get("steps") or []):
                step_text = str(step.get("step", "")).strip()
                if step_text:
                    instructions.append(step_text)

        # If complexSearch omitted instructions/ingredients, hydrate via /recipes/{id}/information
        recipe_id = recipe.get("id")
        if recipe_id and (not ingredients or not instructions) and self.spoonacular_key:
            try:
                info_res = requests.get(
                    f"https://api.spoonacular.com/recipes/{recipe_id}/information",
                    params={"apiKey": self.spoonacular_key, "includeNutrition": False},
                    timeout=5
                )
                if info_res.status_code == 200:
                    info = info_res.json()
                    if not ingredients:
                        ingredients = [
                            str(ing.get("original")).strip()
                            for ing in (info.get("extendedIngredients") or [])
                            if isinstance(ing, dict) and ing.get("original")
                        ]
                    if not instructions:
                        for group in (info.get("analyzedInstructions") or []):
                            for step in (group.get("steps") or []):
                                step_text = str(step.get("step", "")).strip()
                                if step_text:
                                    instructions.append(step_text)
            except Exception as e:
                print(f"Spoonacular recipe info fetch failed for ID {recipe_id}: {e}")

        ready_mins = int(recipe.get("readyInMinutes") or 20)
        servings = int(recipe.get("servings") or 1)

        return {
            "title": str(recipe.get("title", "")).strip(),
            "image_url": image_url,
            "ready_in_minutes": ready_mins,
            "servings": servings,
            "ingredients": ingredients,
            "instructions": instructions
        }

    def get_meal_recipe_details(self, parsed_meal: Dict[str, Any], daily_kcal: int = 0) -> Dict[str, Any]:
        """Retrieves and caches Spoonacular dish photo + full recipe ingredients and steps."""
        key = self._normalize_key(parsed_meal["search_keyword"])
        full_name_key = self._normalize_key(parsed_meal["name"])

        for lookup_key in (full_name_key, key):
            if lookup_key in self._meal_detail_cache:
                return self._merge_meal_details(parsed_meal, self._meal_detail_cache[lookup_key])

        if self.spoonacular_key and key:
            try:
                url = "https://api.spoonacular.com/recipes/complexSearch"
                params = {
                    "apiKey": self.spoonacular_key,
                    "query": key,
                    "number": 1,
                    "addRecipeInformation": True,
                    "fillIngredients": True,
                    "instructionsRequired": True
                }
                res = requests.get(url, params=params, timeout=5)
                if res.status_code == 200:
                    results = res.json().get("results", [])
                    if results:
                        normalized = self._normalize_spoonacular_recipe(results[0], daily_kcal)
                        self._meal_detail_cache[key] = normalized
                        self._meal_detail_cache[full_name_key] = normalized
                        return self._merge_meal_details(parsed_meal, normalized)
            except Exception as e:
                print(f"Spoonacular recipe lookup failed for '{key}': {e}")

        # Structured fallback recipe derived from the meal components
        raw_parts = [p.strip() for p in re.split(r"[,;]|\bor\b", parsed_meal["name"]) if p.strip()]
        fallback_ingredients = [f"1 serving {part}" for part in raw_parts] or [f"1 portion {parsed_meal['name']}"]
        fallback_ingredients.extend([
            "1 tsp olive oil or light cooking spray",
            "Pinch of sea salt, black pepper, and herbs to taste"
        ])
        fallback_recipe = {
            "title": parsed_meal["name"],
            "image_url": None,
            "ready_in_minutes": 15,
            "servings": 1,
            "ingredients": fallback_ingredients,
            "instructions": [
                f"Prep and portion your primary ingredients ({', '.join(raw_parts) or parsed_meal['name']}).",
                "Cook lean proteins and complex carbs over medium heat until tender, keeping added oils measured.",
                f"Plate together with fresh vegetables or fruit to hit your ~{parsed_meal['est_kcal']} kcal meal target."
            ]
        }
        return self._merge_meal_details(parsed_meal, fallback_recipe)

    @staticmethod
    def _merge_meal_details(parsed_meal: Dict[str, Any], recipe_detail: Dict[str, Any]) -> Dict[str, Any]:
        ingredients = recipe_detail.get("ingredients") or [f"1 serving {parsed_meal['name']}"]
        instructions = recipe_detail.get("instructions") or [
            f"Prepare and portion {parsed_meal['name']} according to your daily calorie target.",
            "Season simply with herbs, spices, and minimal added fats, then serve warm."
        ]
        return {
            "name": parsed_meal["name"],
            "tag": parsed_meal["tag"],
            "image_url": recipe_detail.get("image_url"),
            "details": {
                "recipe_title": recipe_detail.get("title") or parsed_meal["name"],
                "meal_type": parsed_meal["meal_type"],
                "calories": parsed_meal["est_kcal"],
                "ready_in_minutes": recipe_detail.get("ready_in_minutes", 20),
                "servings": recipe_detail.get("servings", 1),
                "ingredients": ingredients,
                "instructions": instructions
            }
        }

    def build_day_snapshot(self, workout_text: str, meal_text: str, daily_kcal: int = 0) -> Dict[str, Any]:
        """Builds a complete day preview payload with cached ExerciseDB & Spoonacular visuals + specifics."""
        parsed_w = self.parse_workout_step(workout_text)
        parsed_m = self.parse_meal_step(meal_text, daily_kcal=daily_kcal)

        workout_payload = self.get_exercise_details(parsed_w)
        meal_payload = self.get_meal_recipe_details(parsed_m, daily_kcal=daily_kcal)

        return {
            "workout": workout_payload,
            "meal": meal_payload
        }
        

class FileService:
    """Handles local file exports (CSV/TXT/JSON), object serialization, and audit logging."""

    ALLOWED_FALLBACK_GOALS = {"fallback_lose", "fallback_maintain", "fallback_gain"}

    def __init__(self, db_manager: DatabaseManager, base_dir: str = "storage"):
        self.db_manager = db_manager
        self.base_path = Path(base_dir)
        self.exports_dir = self.base_path / "exports"
        self.uploads_dir = self.base_path / "uploads"
        self.logs_dir = self.base_path / "logs"

        for folder in (self.exports_dir, self.uploads_dir, self.logs_dir):
            folder.mkdir(parents=True, exist_ok=True)
    
    def log_event(self, category: str, message: str) -> Optional[str]:
        """Appends ('a' mode) timestamped events to storage/logs/workthis.log with safe error handling."""
        log_file = self.logs_dir / "workthis.log"
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            with open(log_file, mode="a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] [{category.upper()}] {message}\n")
            return None
        except PermissionError:
            return f"Permission denied writing to audit log: {log_file}"
        except OSError as e:
            return f"File system error writing audit log: {e}"

    def read_recent_logs(self, limit: int = 12) -> Tuple[List[str], Optional[str]]:
        """Reads ('r' mode) recent audit log lines and handles missing/unreadable files safely."""
        log_file = self.logs_dir / "workthis.log"
        try:
            with open(log_file, mode="r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
            return lines[-limit:][::-1], None
        except FileNotFoundError:
            return [], "Log file not found yet; it will be created automatically on the next action."
        except PermissionError:
            return [], f"Permission denied reading audit log ({log_file}). Continuing safely."
        
    def export_metrics_csv(self, user_id: int) -> Path:
        """Writes ('w' mode) a user's MySQL User_metric history to a CSV file."""
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT date_recorded, user_weight, user_height, user_age,
                       user_bmi, user_bmi_category, tdee_score
                FROM User_metric
                WHERE user_id = %s
                ORDER BY metric_id ASC
                """,
                (user_id,),
            )
            rows = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

        filepath = self.exports_dir / f"user_{user_id}_metrics.csv"
        fieldnames = [
            "date_recorded", "user_weight", "user_height",
            "user_age", "user_bmi", "user_bmi_category", "tdee_score"
        ]

        with open(filepath, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                if row.get("date_recorded"):
                    row["date_recorded"] = row["date_recorded"].strftime("%Y-%m-%d %H:%M")
                writer.writerow(row)

        return filepath

    def export_plan_txt(self, user_id: int, user_name: str, active_plan: Dict[str, Any]) -> Path:
        """Writes ('w' mode) the user's active 7-day workout and meal plan to a readable .txt file."""
        filepath = self.exports_dir / f"user_{user_id}_plan.txt"
        macros = active_plan.get("macros", {})

        with open(filepath, mode="w", encoding="utf-8") as f:
            f.write(f"WORKTHIS! FITNESS & NUTRITION PLAN — {user_name.upper()}\n")
            f.write("=" * 56 + "\n")
            f.write(f"Goal: {active_plan.get('goal_label', 'Maintenance')}\n")
            f.write(f"Daily Target: {active_plan.get('tdee', 0)} kcal\n")
            f.write(
                f"Macros: {macros.get('protein', 0)}g Protein | "
                f"{macros.get('carbs', 0)}g Carbs | {macros.get('fat', 0)}g Fat\n"
            )
            f.write(f"Coach Tip: {active_plan.get('tip', '')}\n\n")

            f.write("7-DAY WORKOUT SCHEDULE\n")
            f.write("-" * 56 + "\n")
            routines = active_plan.get("routines", [])
            for day_idx in range(7):
                day_items = routines[day_idx * 3 : (day_idx + 1) * 3]
                f.write(f"Day {day_idx + 1}: {', '.join(day_items) if day_items else 'Rest'}\n")

            f.write("\n7-DAY MEAL SCHEDULE\n")
            f.write("-" * 56 + "\n")
            meals = active_plan.get("meals", [])
            for day_idx in range(7):
                day_meals = meals[day_idx * 4 : (day_idx + 1) * 4]
                f.write(f"Day {day_idx + 1}:\n")
                for m in day_meals:
                    f.write(f"  - {m}\n")

        return filepath

    @staticmethod
    def serialize_workout_plan_obj(plan_obj: Any, workout_id: int, target_goal: str) -> Dict[str, Any]:
        """Converts an in-memory WorkoutPlan object into a JSON-safe dictionary."""
        rec = plan_obj.generate_Recommendation()
        return {
            "workout_id": int(workout_id),
            "target_goal": target_goal,
            "bmi_category": getattr(plan_obj, "bmi_category", "General"),
            "routines": list(rec.get("routines", [])),
        }

    @classmethod
    def deserialize_workout_plan_obj(cls, record: Any) -> Tuple[int, str, Any]:
        """Reconstructs and validates a WorkoutPlan domain object from a parsed JSON record."""
        if not isinstance(record, dict):
            raise ValueError("Each template entry must be a JSON object.")

        raw_goal = str(record.get("target_goal", "")).strip()
        goal_key = raw_goal if raw_goal.startswith("fallback_") else f"fallback_{raw_goal}"
        if goal_key not in cls.ALLOWED_FALLBACK_GOALS:
            raise FallbackTemplateRuleError(
                f"Invalid target_goal '{raw_goal}'. Allowed: fallback_lose, fallback_maintain, fallback_gain."
            )

        # Support both flat {"routines": [...]} and nested {"details": {"routines": [...]}} schemas
        raw_routines = record.get("routines")
        if raw_routines is None and isinstance(record.get("details"), dict):
            raw_routines = record["details"].get("routines")

        if not isinstance(raw_routines, list):
            raise ValueError(f"Record for '{goal_key}' is missing a valid 'routines' list.")

        cleaned_routines = [str(r).strip() for r in raw_routines if str(r).strip()]
        if not (3 <= len(cleaned_routines) <= 21):
            raise FallbackTemplateRuleError(
                f"Template '{goal_key}' must contain between 3 and 21 routine items (got {len(cleaned_routines)})."
            )

        workout_id = int(record.get("workout_id") or 0)
        bmi_cat = str(record.get("bmi_category") or "Normal weight").strip()
        short_goal = goal_key.replace("fallback_", "")

        # Reconstruct real WorkoutPlan object via RecPlanFactory
        restored_obj = RecPlanFactory.create_plan(
            "workout",
            workout_id,
            short_goal,
            bmi_cat,
            exercises=cleaned_routines,
        )
        # Verify reconstructed object behavior before accepting
        rebuilt = restored_obj.generate_Recommendation()
        if not rebuilt.get("routines"):
            raise ValueError(f"Reconstructed WorkoutPlan object for '{goal_key}' failed validation.")

        return workout_id, goal_key, restored_obj

    def export_fallback_templates_json(self, filename: str = "workthis_fallback_templates.json") -> Path:
        """Serializes WorkoutPlan objects from MySQL and overwrites ('w' mode) a JSON snapshot."""
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT workout_id, target_goal, workout_details FROM Workout_plan WHERE target_goal LIKE 'fallback_%' ORDER BY workout_id ASC"
            )
            rows = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

        serialized_workouts = []
        for r in rows:
            raw_data = json.loads(r["workout_details"] or "{}")
            routines = raw_data.get("routines", [])
            short_goal = r["target_goal"].replace("fallback_", "")
            plan_obj = RecPlanFactory.create_plan(
                "workout", r["workout_id"], short_goal, "Normal weight", exercises=routines
            )
            serialized_workouts.append(
                self.serialize_workout_plan_obj(plan_obj, r["workout_id"], r["target_goal"])
            )

        filepath = self.exports_dir / filename
        try:
            with open(filepath, mode="w", encoding="utf-8") as f:
                json.dump(
                    {
                        "schema_version": 1,
                        "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
                        "workouts": serialized_workouts,
                    },
                    f,
                    indent=2,
                )
        except PermissionError as e:
            raise PermissionError(f"Cannot write backup file '{filepath}': permission denied.") from e

        return filepath

    def import_fallback_templates_json(self, json_filepath: Path) -> List[Any]:
        """Reads ('r' mode) JSON, reconstructs WorkoutPlan objects, and persists valid records to MySQL."""
        try:
            with open(json_filepath, mode="r", encoding="utf-8") as f:
                payload = json.load(f)
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Template file not found: {json_filepath}") from e
        except PermissionError as e:
            raise PermissionError(f"Permission denied reading template file: {json_filepath}") from e
        except json.JSONDecodeError as e:
            raise ValueError(f"Malformed JSON syntax at line {e.lineno}, column {e.colno}: {e.msg}") from e

        if not isinstance(payload, dict) or not isinstance(payload.get("workouts"), list) or not payload["workouts"]:
            raise ValueError("Invalid template JSON format. Expected a non-empty 'workouts' list.")

        # Phase 1: Reconstruct & validate ALL objects in memory BEFORE touching MySQL (atomic state safety)
        reconstructed_items: List[Tuple[int, str, Any]] = []
        for entry in payload["workouts"]:
            reconstructed_items.append(self.deserialize_workout_plan_obj(entry))

        # Phase 2: Persist validated objects to MySQL
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        restored_objects = []
        try:
            for _wid, goal_key, plan_obj in reconstructed_items:
                rec = plan_obj.generate_Recommendation()
                details_json = json.dumps({
                    "type": "Workout",
                    "goal": goal_key,
                    "routines": rec["routines"],
                })

                cursor.execute(
                    "SELECT workout_id FROM Workout_plan WHERE target_goal = %s ORDER BY workout_id ASC LIMIT 1",
                    (goal_key,),
                )
                existing = cursor.fetchone()
                if existing:
                    cursor.execute(
                        "UPDATE Workout_plan SET workout_details = %s WHERE workout_id = %s",
                        (details_json, existing["workout_id"]),
                    )
                else:
                    cursor.execute(
                        "INSERT INTO Workout_plan (target_goal, workout_details) VALUES (%s, %s)",
                        (goal_key, details_json),
                    )
                restored_objects.append(plan_obj)
            conn.commit()
            return restored_objects
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()
    def export_audit_log_txt(self) -> Path:
        """Reads ('r' mode) workthis.log and writes ('w' mode) a downloadable .txt export."""
        log_file = self.logs_dir / "workthis.log"
        try:
            with open(log_file, mode="r", encoding="utf-8") as f:
                lines = f.readlines()
        except FileNotFoundError as e:
            raise FileNotFoundError("Audit log file does not exist yet. Perform an admin action first to generate logs.") from e
        except PermissionError as e:
            raise PermissionError(f"Permission denied reading audit log: {log_file}") from e

        export_path = self.exports_dir / "workthis_audit_log.txt"
        try:
            with open(export_path, mode="w", encoding="utf-8") as out:
                out.write("WORKTHIS! SYSTEM & ADMIN AUDIT LOG\n")
                out.write(f"Exported: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                out.write("=" * 56 + "\n\n")
                out.writelines(lines)
        except PermissionError as e:
            raise PermissionError(f"Permission denied writing log export: {export_path}") from e

        return export_path
            
class FallbackService:
    """Retrieves fallback templates from MySQL when third-party APIs are unavailable."""
    STATIC_WORKOUTS = {
        "lose": ["Brisk walk or bike, 40 min", "Full-body strength, 3 sets of 10", "Easy walk or stretching", "Intervals, 20 min", "Full-body strength, 3 sets of 10", "Long walk, 60 min", "Rest"],
        "maintain": ["Jog or swim, 30 min", "Upper-body strength", "Yoga or mobility, 30 min", "Lower-body strength", "Cardio of your choice, 30 min", "Sport or hike", "Rest"],
        "gain": ["Push day: chest, shoulders, triceps", "Pull day: back, biceps", "Rest or easy walk", "Leg day: squats, lunges", "Full-body compound lifts", "Light cardio, 20 min", "Rest"]
    }

    STATIC_MEALS = {
        "lose": ["Breakfast: eggs, oats, berries", "Lunch: grilled chicken, vegetables, a fist of rice", "Dinner: fish or tofu, big salad, small potato", "Snack: yogurt or fruit"],
        "maintain": ["Breakfast: yogurt, fruit, granola", "Lunch: balanced plate, half vegetables", "Dinner: lean protein, whole grains, greens", "Snack: nuts or fruit"],
        "gain": ["Breakfast: oats with milk, banana, peanut butter", "Lunch: large rice or pasta bowl with meat and vegetables", "Dinner: protein, starch, olive oil, vegetables", "Snack: smoothie, nuts, cheese"]
    }

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db_manager = db_manager

    def get_fallback_workout(self, goal: str) -> List[str]:
        if self.db_manager:
            conn = self.db_manager.get_connection()
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute("SELECT workout_details FROM Workout_plan WHERE target_goal = %s ORDER BY workout_id DESC LIMIT 1", (f"fallback_{goal}",))
                row = cursor.fetchone()
                if row:
                    data = json.loads(row["workout_details"])
                    if data.get("routines"):
                        return data["routines"]
            finally:
                cursor.close()
                conn.close()
        return self.STATIC_WORKOUTS.get(goal, self.STATIC_WORKOUTS["maintain"])

    def get_fallback_meals(self, goal: str) -> List[str]:
        if self.db_manager:
            conn = self.db_manager.get_connection()
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute("SELECT diet_details FROM Diet_plan WHERE target_goal = %s ORDER BY diet_id DESC LIMIT 1", (f"fallback_{goal}",))
                row = cursor.fetchone()
                if row:
                    data = json.loads(row["diet_details"])
                    if data.get("meals"):
                        return data["meals"]
            finally:
                cursor.close()
                conn.close()
        return self.STATIC_MEALS.get(goal, self.STATIC_MEALS["maintain"])


class PlanEngine:
    """Computes health metrics, builds plan previews, and persists accepted plans to MySQL."""
    COACH_TIPS = {
        ("Underweight", "lose"): "Your BMI is under 18.5, so aggressive weight loss is not advised. Focus on nutrient-dense meals and strength.",
        ("Underweight", "gain"): "Build slowly with heavy compound lifts and regular meals. Aim for about 0.25 to 0.5 kg per week.",
        ("Underweight", "maintain"): "Keep your weight steady and add strength work to build lean muscle.",
        ("Normal weight", "lose"): "You are in the normal range, so keep your deficit modest to protect muscle.",
        ("Normal weight", "gain"): "Lean gain: pair consistent lifting with a modest calorie surplus.",
        ("Normal weight", "maintain"): "A great baseline. Stay consistent and vary your training across the week.",
        ("Overweight", "lose"): "A steady calorie deficit with strength training preserves muscle while fat comes off.",
        ("Overweight", "gain"): "Aim the gain at lean muscle, keeping your daily surplus controlled.",
        ("Overweight", "maintain"): "Hold your weight while building cardiovascular endurance and strength.",
        ("Obese", "lose"): "Start with steady, joint-friendly sessions and build up gradually. Consult a clinician if needed.",
        ("Obese", "gain"): "Focus on controlled resistance movements. Consult a clinician to confirm what is safe for you.",
        ("Obese", "maintain"): "Hold your weight with consistent daily movement while establishing a sustainable routine."
    }

    def __init__(self, db_manager: DatabaseManager, api_service: APIService):
        self.db_manager = db_manager
        self.api_service = api_service
        self.fallback = FallbackService(db_manager)

    @classmethod
    def get_coach_tip(cls, category: str, goal: str) -> str:
        return cls.COACH_TIPS.get((category, goal), "Stay consistent with your check-ins and hit your daily protein target.")

    @staticmethod
    def calculate_metrics(weight_kg: float, height_cm: float, age: int, gender: str, goal: str, workout_days: int) -> Dict[str, Any]:
        metrics = UserMetrics(height_cm=height_cm, weight_kg=weight_kg)
        if age < 18 or age > 100:
            raise ValueError("[STATE REJECTED] Age must be between 18 and 100.")
        if goal not in ("lose", "maintain", "gain"):
            raise ValueError("[STATE REJECTED] Please choose a valid fitness goal.")
        if workout_days < 1 or workout_days > 7:
            raise ValueError("[STATE REJECTED] Workout days must be between 1 and 7.")

        bmi = round(metrics.weight_kg / ((metrics.height_cm / 100) ** 2), 1)
        if bmi < 18.5:
            cat = "Underweight"
        elif bmi < 25.0:
            cat = "Normal weight"
        elif bmi < 30.0:
            cat = "Overweight"
        else:
            cat = "Obese"

        bmr = 10 * metrics.weight_kg + 6.25 * metrics.height_cm - 5 * age + (5 if gender == "m" else -161)

        # True TDEE (maintenance), before any goal adjustment
        maintenance = bmr * (1.2 + 0.07 * workout_days)

        # Goal adjustment; no deficit for underweight users
        kcal_adj = {"lose": -450, "maintain": 0, "gain": 350}.get(goal, 0)
        if cat == "Underweight" and goal == "lose":
            kcal_adj = 0

        # Safety floor on daily calories
        calorie_floor = 1500 if gender == "m" else 1200
        target = max(maintenance + kcal_adj, calorie_floor)

        maintenance_kcal = int(round(maintenance / 10) * 10)
        tdee = int(round(target / 10) * 10)   # kept as "tdee" = daily calorie target

        # Protein: for obese users, base it on a BMI-25 reference weight instead of total weight
        ref_weight = metrics.weight_kg if cat != "Obese" else 25 * (metrics.height_cm / 100) ** 2
        protein = int(round(ref_weight * (1.4 if goal == "maintain" else 1.8)))
        fat = int(round((tdee * 0.27) / 9))
        carbs = max(0, int(round((tdee - (protein * 4) - (fat * 9)) / 4)))

        return {
            "bmi": bmi,
            "category": cat,
            "tdee": tdee,                         # daily calorie target
            "maintenance_kcal": maintenance_kcal, # true TDEE
            "protein": protein,
            "carbs": carbs,
            "fat": fat
        }

    def generate_preview_plan(self, weight: float, height: float, age: int, gender: str, goal: str, workout_days: int) -> Dict[str, Any]:
        """Generates a validated OOP plan preview without committing to MySQL."""
        calc = self.calculate_metrics(weight, height, age, gender, goal, workout_days)

        template = self.fallback.get_fallback_workout(goal)   # the plan skeleton
        workouts, used_ex_api = build_workout_rotation(
            template,
            self.api_service.get_slot_pool,
            days=workout_days,
            exercises_per_day=WORKOUTS_PER_DAY,
        )
        meals, used_meal_api = build_meal_rotation(
            calc, goal, APIService.MEAL_SHARES,
            lambda label, params: self.api_service.fetch_meal_pool(label, params, calc["tdee"]),
            days=MEAL_DAYS,
        )
        source = "External Fitness API" if (used_ex_api or used_meal_api) else "WorkThis! Basics"

        workout_obj = RecPlanFactory.create_plan("workout", 0, goal, calc["category"], exercises=workouts)
        diet_obj = RecPlanFactory.create_plan(
            "diet", 0, goal, calc["category"],
            daily_calories=calc["tdee"],
            macros={"protein": calc["protein"], "carbs": calc["carbs"], "fat": calc["fat"]},
            meals=meals
        )

        return {
            "inputs": {
                "w": weight,
                "h": height,
                "age": age,
                "sex": gender,
                "goal": goal,
                "days": workout_days
            },
            "metrics": calc,
            "workout_rec": workout_obj.generate_Recommendation(),
            "diet_rec": diet_obj.generate_Recommendation(),
            "tip": self.get_coach_tip(calc["category"], goal),
            "source": source
        }

    def commit_saved_plan(self, user_id: int, preview: Dict[str, Any]) -> Dict[str, Any]:
        """Persists an accepted plan preview into MySQL."""
        inp = preview["inputs"]
        calc = preview["metrics"]
        workout_rec = preview["workout_rec"]
        diet_rec = preview["diet_rec"]

        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE User SET gender = %s WHERE user_id = %s", (inp["sex"], user_id))

            cursor.execute("""
                INSERT INTO User_metric (user_id, user_weight, user_height, user_age, user_bmi, user_bmi_category, tdee_score)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (user_id, inp["w"], inp["h"], inp["age"], calc["bmi"], calc["category"], calc["maintenance_kcal"]))

            cursor.execute(
                "INSERT INTO Workout_plan (target_goal, workout_details) VALUES (%s, %s)",
                (inp["goal"], json.dumps(workout_rec))
            )
            workout_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO Diet_plan (macros_breakdown, target_goal, calories_daily, diet_details) VALUES (%s, %s, %s, %s)",
                (json.dumps(diet_rec["macros"]), inp["goal"], calc["tdee"], json.dumps(diet_rec))
            )
            diet_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO Saved_plan (user_id, workout_id, diet_id) VALUES (%s, %s, %s)",
                (user_id, workout_id, diet_id)
            )
            saved_plan_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO Progressive_state (user_id, saved_plan_id, current_meal_idx, current_workout_idx)
                VALUES (%s, %s, 0, 0)
                ON DUPLICATE KEY UPDATE saved_plan_id = VALUES(saved_plan_id), current_meal_idx = 0, current_workout_idx = 0
            """, (user_id, saved_plan_id))

            conn.commit()
            return {"status": "success", "saved_plan_id": saved_plan_id, "metrics": calc}
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()
            conn.close()

    def generate_and_save_plan(self, user_id: int, weight: float, height: float, age: int, gender: str, goal: str, workout_days: int) -> Dict[str, Any]:
        """Direct generate-and-save helper (used when logging quick weight check-ins)."""
        preview = self.generate_preview_plan(weight, height, age, gender, goal, workout_days)
        return self.commit_saved_plan(user_id, preview)
    
    def log_weight_checkin(self, user_id: int, weight: float, height: float, age: int, gender: str, goal: str, workout_days: int) -> Dict[str, Any]:
        """Logs a new User_metric entry and updates active calorie/macro targets without generating a new plan."""
        calc = self.calculate_metrics(weight, height, age, gender, goal, workout_days)

        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                INSERT INTO User_metric (user_id, user_weight, user_height, user_age, user_bmi, user_bmi_category, tdee_score)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (user_id, weight, height, age, calc["bmi"], calc["category"], calc["maintenance_kcal"]))

            # Optionally update calories & macros on the existing active Diet_plan in place
            cursor.execute("""
                SELECT dp.diet_id, dp.diet_details
                FROM Saved_plan sp
                JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
                WHERE sp.user_id = %s
                ORDER BY sp.saved_plan_id DESC LIMIT 1
            """, (user_id,))
            active_diet = cursor.fetchone()
            if active_diet:
                details = json.loads(active_diet["diet_details"] or "{}")
                macros = {"protein": calc["protein"], "carbs": calc["carbs"], "fat": calc["fat"]}
                details["calories"] = calc["tdee"]
                details["macros"] = macros
                cursor.execute(
                    "UPDATE Diet_plan SET calories_daily = %s, macros_breakdown = %s, diet_details = %s WHERE diet_id = %s",
                    (calc["tdee"], json.dumps(macros), json.dumps(details), active_diet["diet_id"])
                )

            conn.commit()
            return {"status": "success", "metrics": calc}
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            cursor.close()
            conn.close()


class ProgressiveEngine:
    """Manages progressive single-item step rendering and persistence in MySQL."""
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    def get_current_step(self, user_id: int) -> Optional[Dict[str, Any]]:
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM Progressive_state WHERE user_id = %s", (user_id,))
            state = cursor.fetchone()
            if not state:
                return None

            cursor.execute("""
                SELECT sp.saved_plan_id, wp.workout_details, dp.diet_details
                FROM Saved_plan sp
                JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
                JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
                WHERE sp.saved_plan_id = %s
            """, (state["saved_plan_id"],))
            plan = cursor.fetchone()
            if not plan:
                return None

            workouts = ensure_seven_day_workouts(json.loads(plan["workout_details"]).get("routines", []))
            meals = ensure_seven_day_meals(json.loads(plan["diet_details"]).get("meals", []))
            if not workouts or not meals:
                return None

            step_size = WORKOUTS_PER_DAY if len(workouts) % WORKOUTS_PER_DAY == 0 else 1
            total_days = max(1, len(workouts) // step_size)
            day_idx = state["current_workout_idx"] % total_days
            day_workouts = workouts[day_idx * step_size : (day_idx + 1) * step_size]
            m_idx = state["current_meal_idx"] % len(meals)
            sub_step = state["current_meal_idx"] % 4  # 0..3 across Breakfast, Lunch, Snack, Dinner

            is_rest = bool(day_workouts) and str(day_workouts[0]).lower().startswith("rest")
            parsed_exercises: List[Dict[str, Any]] = []
            category_name = "Rest Day" if is_rest else "Workout"

            if is_rest:
                recovery_phases = [
                    ("Morning Mobility", "10 min gentle joint & spine mobility"),
                    ("Midday Light Walk", "15–20 min easy-pace outdoor walk"),
                    ("Afternoon Stretch", "10 min hamstring, hip & shoulder stretch"),
                    ("Evening Wind-Down", "Deep breathing & hydration check"),
                ]
                for idx, (phase_title, phase_rx) in enumerate(recovery_phases):
                    parsed_exercises.append({
                        "title": phase_title,
                        "rx": phase_rx,
                        "done": idx < sub_step,
                        "active": idx == sub_step,
                    })
                active_title = recovery_phases[sub_step][0]
                active_rx = recovery_phases[sub_step][1]
            else:
                for idx, raw in enumerate(day_workouts):
                    text = str(raw or "").strip()
                    if " \u2014 " in text:
                        cat, _, rest = text.partition(" \u2014 ")
                        category_name = cat.strip() or category_name
                    else:
                        rest = text
                    if "," in rest:
                        ex_name, _, rx = rest.partition(",")
                        ex_name, rx = ex_name.strip(), rx.strip()
                    else:
                        ex_name, rx = rest.strip(), ""
                    if ex_name:
                        ex_name = ex_name[0].upper() + ex_name[1:]
                    parsed_exercises.append({
                        "title": ex_name,
                        "rx": rx,
                        "done": idx < sub_step,
                        "active": idx == sub_step,
                    })

                if sub_step < len(parsed_exercises):
                    active_title = parsed_exercises[sub_step]["title"]
                    active_rx = parsed_exercises[sub_step]["rx"]
                else:
                    active_title = f"All {len(parsed_exercises)} Exercises Complete"
                    active_rx = "Cool-down & evening recovery meal"

            return {
                "workout_step": {
                    "index": day_idx + 1,
                    "total": total_days,
                    "sub_index": sub_step + 1,
                    "sub_total": 4,
                    "is_rest": is_rest,
                    "category": category_name,
                    "active_title": active_title,
                    "active_rx": active_rx,
                    "exercises": parsed_exercises,
                    "item": format_day_workouts(day_workouts),
                    "items": day_workouts,
                },
                "meal_step": {"index": m_idx + 1, "total": len(meals), "item": meals[m_idx]},
                "completed_count": state["current_workout_idx"]
            }
        finally:
            cursor.close()
            conn.close()

    def advance_step(self, user_id: int):
        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE Progressive_state
                SET current_workout_idx = current_workout_idx + IF((current_meal_idx + 1) % 4 = 0, 1, 0),
                    current_meal_idx = current_meal_idx + 1
                WHERE user_id = %s
            """, (user_id,))
            conn.commit()
        finally:
            cursor.close()
            conn.close()


class FTUEService:
    """Computes and persists First-Time User Experience (FTUE) onboarding state in MySQL."""
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    def get_ftue_state(self, user_id: int, has_pending_plan: bool = False) -> Optional[Dict[str, Any]]:
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT ftue_done, role FROM User WHERE user_id = %s", (user_id,))
            user = cursor.fetchone()
            if not user or user["role"] == "admin" or user["ftue_done"]:
                return None

            cursor.execute("SELECT COUNT(*) AS cnt FROM User_metric WHERE user_id = %s", (user_id,))
            metric_count = cursor.fetchone()["cnt"]

            cursor.execute("SELECT COUNT(*) AS cnt FROM Saved_plan WHERE user_id = %s", (user_id,))
            plan_count = cursor.fetchone()["cnt"]

            cursor.execute(
                "SELECT GREATEST(current_workout_idx, current_meal_idx) AS steps FROM Progressive_state WHERE user_id = %s",
                (user_id,),
            )
            prog = cursor.fetchone()
            steps_completed = prog["steps"] if prog else 0

            if metric_count == 0 or plan_count == 0:
                if has_pending_plan:
                    return {
                        "step": 1,
                        "total": 4,
                        "pct": 35,
                        "title": "Step 1 of 4: Review & Confirm Your Plan Preview",
                        "desc": "Inspect the recommended workouts and meals below. Click 'Accept & Save Plan' to lock it into MySQL, or 'Reject Plan' to go back and adjust your inputs.",
                        "cta_label": "View Plan Preview",
                        "cta_endpoint": "plan"
                    }
                return {
                    "step": 1,
                    "total": 4,
                    "pct": 25,
                    "title": "Step 1 of 4: Calculate Your Baseline BMI & TDEE",
                    "desc": "Enter your height, weight, age, and fitness goal so WorkThis can build your tailored workout and meal plan.",
                    "cta_label": "Go to BMI Calculator",
                    "cta_endpoint": "calculator"
                }
            # Step 2: Plan created, hasn't completed first progressive step yet
            if steps_completed == 0:
                return {
                    "step": 2,
                    "total": 4,
                    "pct": 50,
                    "title": "Step 2 of 4: Complete Your First Progressive Task",
                    "desc": "Your plan is ready! Instead of overwhelming you with the whole week, WorkThis shows one workout and meal step at a time. Click 'Complete & Next Step' on your Dashboard.",
                    "cta_label": "Open Dashboard Focus",
                    "cta_endpoint": "dashboard"
                }

            # Step 3: Completed first task, hasn't logged a follow-up weight check-in yet
            if metric_count < 2:
                return {
                    "step": 3,
                    "total": 4,
                    "pct": 75,
                    "title": "Step 3 of 4: Log a Weight Check-In",
                    "desc": "Use the 'Log progress' card on your Dashboard to record a weigh-in and unlock your SVG weight trend chart.",
                    "cta_label": "Log Weight on Dashboard",
                    "cta_endpoint": "dashboard"
                }

            # Step 4: All core actions tried -> ready to finish tour
            return {
                "step": 4,
                "total": 4,
                "pct": 100,
                "title": "Step 4 of 4: You're All Set!",
                "desc": "You've calculated your BMI, advanced your progressive plan, and logged a check-in. View your full history anytime in Profile.",
                "cta_label": "Finish Tour",
                "cta_endpoint": None
            }
        finally:
            cursor.close()
            conn.close()

    def mark_complete(self, user_id: int):
        conn = self.db_manager.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE User SET ftue_done = 1 WHERE user_id = %s", (user_id,))
            conn.commit()
        finally:
            cursor.close()
            conn.close()


class AdminService:
    """Handles Admin panel operations: User Metric Logs & Fallback Template CRUD."""

    VALID_GOALS = {"fallback_lose", "fallback_maintain", "fallback_gain"}

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    def get_overview_data(self) -> Dict[str, Any]:
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT u.user_id, u.email, u.first_name, u.last_name, u.role, u.date_created,
                       (SELECT COUNT(*) FROM User_metric m WHERE m.user_id = u.user_id) AS checkin_count,
                       (SELECT COUNT(*) FROM Saved_plan s WHERE s.user_id = u.user_id) AS plan_count,
                       (SELECT user_bmi FROM User_metric m WHERE m.user_id = u.user_id ORDER BY metric_id DESC LIMIT 1) AS latest_bmi,
                       (SELECT user_bmi_category FROM User_metric m WHERE m.user_id = u.user_id ORDER BY metric_id DESC LIMIT 1) AS latest_cat
                FROM User u
                ORDER BY u.user_id DESC
            """)
            users = cursor.fetchall()

            cursor.execute("""
                SELECT u.email, u.first_name, u.last_name, um.user_weight, um.user_height, um.user_bmi, um.user_bmi_category, um.tdee_score, um.date_recorded
                FROM User_metric um
                JOIN User u ON um.user_id = u.user_id
                ORDER BY um.date_recorded DESC LIMIT 30
            """)
            logs = cursor.fetchall()

            cursor.execute("SELECT * FROM Workout_plan WHERE target_goal LIKE 'fallback_%' ORDER BY workout_id ASC")
            workout_templates = cursor.fetchall()
            for wt in workout_templates:
                wt["routines"] = json.loads(wt["workout_details"]).get("routines", [])

            cursor.execute("SELECT * FROM Diet_plan WHERE target_goal LIKE 'fallback_%' ORDER BY diet_id ASC")
            diet_templates = cursor.fetchall()
            for dt in diet_templates:
                dt["meals"] = json.loads(dt["diet_details"]).get("meals", [])

            return {
                "users": users,
                "logs": logs,
                "workout_templates": workout_templates,
                "diet_templates": diet_templates
            }
        finally:
            cursor.close()
            conn.close()

    def save_workout_template(self, workout_id: Optional[int], goal: str, routines_text: str):
        routines = [line.strip() for line in (routines_text or "").splitlines() if line.strip()]
        if not routines:
            raise ValueError("Routines cannot be empty. Enter at least 3 workout slots.")

        goal_key = goal if goal.startswith("fallback_") else f"fallback_{goal}"
        if goal_key not in self.VALID_GOALS:
            raise FallbackTemplateRuleError(f"Unsupported goal key '{goal_key}'.")

        if not (3 <= len(routines) <= 7):
            raise FallbackTemplateRuleError(
                f"Skeleton template must define 3 to 7 day slots (received {len(routines)})."
            )

        payload = json.dumps({"type": "Workout", "goal": goal_key, "routines": routines})

        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if workout_id is not None:
                cursor.execute(
                    "SELECT workout_id FROM Workout_plan WHERE workout_id = %s AND target_goal LIKE 'fallback_%'",
                    (workout_id,),
                )
                if not cursor.fetchone():
                    raise LookupError(f"Fallback template ID #{workout_id} was not found.")
                cursor.execute(
                    "UPDATE Workout_plan SET target_goal = %s, workout_details = %s WHERE workout_id = %s",
                    (goal_key, payload, workout_id),
                )
            else:
                cursor.execute(
                    "INSERT INTO Workout_plan (target_goal, workout_details) VALUES (%s, %s)",
                    (goal_key, payload),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def delete_workout_template(self, workout_id: int):
        conn = self.db_manager.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT workout_id, target_goal FROM Workout_plan WHERE workout_id = %s AND target_goal LIKE 'fallback_%'",
                (workout_id,),
            )
            target = cursor.fetchone()
            if not target:
                raise LookupError(f"Fallback template ID #{workout_id} does not exist.")

            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM Workout_plan WHERE target_goal = %s",
                (target["target_goal"],),
            )
            if cursor.fetchone()["cnt"] <= 1:
                raise FallbackTemplateRuleError(
                    f"Cannot delete the last remaining '{target['target_goal']}' template; offline fallback requires at least one."
                )

            cursor.execute(
                "DELETE FROM Workout_plan WHERE workout_id = %s AND target_goal LIKE 'fallback_%'",
                (workout_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()
