import json
import mysql.connector
from mysql.connector import pooling


class DatabaseManager:
    """Manages MySQL database creation, connection pooling, and table initialization."""
    def __init__(self, db_config: dict):
        self.db_config = db_config.copy()
        self.db_name = self.db_config.pop("database", "wthis_db")

        self._ensure_database_exists()

        self.pool_config = self.db_config.copy()
        self.pool_config["database"] = self.db_name

        self.pool = mysql.connector.pooling.MySQLConnectionPool(
            pool_name="workthis_pool",
            pool_size=5,
            pool_reset_session=True,
            **self.pool_config
        )

        self._initialize_tables()
        self._seed_fallback_templates()

    def _ensure_database_exists(self):
        conn = mysql.connector.connect(**self.db_config)
        cursor = conn.cursor()
        try:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{self.db_name}`;")
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def get_connection(self):
        return self.pool.get_connection()

    def _initialize_tables(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS User (
                    user_id INT AUTO_INCREMENT PRIMARY KEY,
                    password_hash VARCHAR(255) NOT NULL,
                    first_name VARCHAR(100) NOT NULL,
                    last_name VARCHAR(100) DEFAULT '',
                    gender ENUM('m', 'f') DEFAULT NULL,
                    birth_date DATE DEFAULT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    role ENUM('user', 'admin') DEFAULT 'user',
                    date_created TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS User_metric (
                    metric_id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    user_weight DECIMAL(5,2) NOT NULL,
                    user_height DECIMAL(5,2) NOT NULL,
                    user_age INT NOT NULL,
                    user_bmi DECIMAL(4,1) NOT NULL,
                    user_bmi_category VARCHAR(50) NOT NULL,
                    tdee_score INT NOT NULL,
                    date_recorded TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES User(user_id) ON DELETE CASCADE
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Workout_plan (
                    workout_id INT AUTO_INCREMENT PRIMARY KEY,
                    target_goal VARCHAR(50) NOT NULL,
                    workout_details JSON NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Diet_plan (
                    diet_id INT AUTO_INCREMENT PRIMARY KEY,
                    macros_breakdown JSON NOT NULL,
                    target_goal VARCHAR(50) NOT NULL,
                    calories_daily INT NOT NULL,
                    diet_details JSON NOT NULL,
                    api_meal_id VARCHAR(100)
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Saved_plan (
                    saved_plan_id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    workout_id INT NOT NULL,
                    diet_id INT NOT NULL,
                    date_assigned TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    status VARCHAR(20) DEFAULT 'active',
                    FOREIGN KEY (user_id) REFERENCES User(user_id) ON DELETE CASCADE,
                    FOREIGN KEY (workout_id) REFERENCES Workout_plan(workout_id) ON DELETE CASCADE,
                    FOREIGN KEY (diet_id) REFERENCES Diet_plan(diet_id) ON DELETE CASCADE
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS Progressive_state (
                    user_id INT PRIMARY KEY,
                    saved_plan_id INT NOT NULL,
                    current_meal_idx INT DEFAULT 0,
                    current_workout_idx INT DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES User(user_id) ON DELETE CASCADE,
                    FOREIGN KEY (saved_plan_id) REFERENCES Saved_plan(saved_plan_id) ON DELETE CASCADE
                );
            """)
            cursor.execute("""
                SELECT COUNT(*) FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'User' AND COLUMN_NAME = 'ftue_done'
            """, (self.db_name,))
            if cursor.fetchone()[0] == 0:
                cursor.execute("ALTER TABLE User ADD COLUMN ftue_done TINYINT(1) DEFAULT 0")
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def _seed_fallback_templates(self):
        """Seeds initial MySQL fallback templates if none exist."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT COUNT(*) AS cnt FROM Workout_plan WHERE target_goal LIKE 'fallback_%'")
            if cursor.fetchone()["cnt"] == 0:
                defaults = {
                    "fallback_lose": ["Brisk walk or bike, 40 min", "Full-body strength, 3 sets of 10", "Easy walk or stretching", "Intervals, 20 min", "Full-body strength, 3 sets of 10", "Long walk, 60 min", "Rest"],
                    "fallback_maintain": ["Jog or swim, 30 min", "Upper-body strength", "Yoga or mobility, 30 min", "Lower-body strength", "Cardio of your choice, 30 min", "Sport or hike", "Rest"],
                    "fallback_gain": ["Push day: chest, shoulders, triceps", "Pull day: back, biceps", "Rest or easy walk", "Leg day: squats, lunges", "Full-body compound lifts", "Light cardio, 20 min", "Rest"]
                }
                for goal_key, routines in defaults.items():
                    payload = json.dumps({"type": "Workout", "goal": goal_key, "routines": routines})
                    cursor.execute("INSERT INTO Workout_plan (target_goal, workout_details) VALUES (%s, %s)", (goal_key, payload))

            cursor.execute("SELECT COUNT(*) AS cnt FROM Diet_plan WHERE target_goal LIKE 'fallback_%'")
            if cursor.fetchone()["cnt"] == 0:
                diet_defaults = {
                    "fallback_lose": (1800, {"protein": 135, "carbs": 180, "fat": 60}, ["Breakfast: eggs, oats, berries", "Lunch: grilled chicken, vegetables, a fist of rice", "Dinner: fish or tofu, big salad, small potato", "Snack: yogurt or fruit"]),
                    "fallback_maintain": (2100, {"protein": 130, "carbs": 240, "fat": 68}, ["Breakfast: yogurt, fruit, granola", "Lunch: balanced plate, half vegetables", "Dinner: lean protein, whole grains, greens", "Snack: nuts or fruit"]),
                    "fallback_gain": (2600, {"protein": 160, "carbs": 320, "fat": 75}, ["Breakfast: oats with milk, banana, peanut butter", "Lunch: large rice or pasta bowl with meat and vegetables", "Dinner: protein, starch, olive oil, vegetables", "Snack: smoothie, nuts, cheese"])
                }
                for goal_key, (kcal, macros, meals) in diet_defaults.items():
                    payload = json.dumps({"type": "Diet", "goal": goal_key, "calories": kcal, "macros": macros, "meals": meals})
                    cursor.execute(
                        "INSERT INTO Diet_plan (macros_breakdown, target_goal, calories_daily, diet_details) VALUES (%s, %s, %s, %s)",
                        (json.dumps(macros), goal_key, kcal, payload)
                    )
            conn.commit()
        finally:
            cursor.close()
            conn.close()