from abc import ABC, abstractmethod
from typing import Dict, Any, List

#ENCAPSULATION & STATE REJECTION
class UserMetrics:
    #Encapsulates user physical metrics and enforces non-zero positive validation.
    def __init__(self, height_cm: float, weight_kg: float):
        self.height_cm = height_cm
        self.weight_kg = weight_kg

    @property
    def height_cm(self) -> float:
        return self._height_cm

    @height_cm.setter
    def height_cm(self, value: float):
        #Enforces non-zero, positive numeric input
        if not isinstance(value, (int, float)) or value <= 0:
            raise ValueError("[STATE REJECTED] Height must be a positive number greater than 0.")
        self._height_cm = float(value)

    @property
    def weight_kg(self) -> float:
        return self._weight_kg

    @weight_kg.setter
    def weight_kg(self, value: float):
        #Enforces non-zero, positive numeric input
        if not isinstance(value, (int, float)) or value <= 0:
            raise ValueError("[STATE REJECTED] Weight must be a positive number greater than 0.")
        self._weight_kg = float(value)


#ABSTRACTION
class FitnessPlan(ABC):
    #Abstract base class for workout and diet plans.
    def __init__(self, plan_id: int, target_goal: str, weight_category: str):
        self.plan_id = plan_id
        self.target_goal = target_goal
        self.weight_category = weight_category

    @abstractmethod
    def generate_Recommendation(self) -> Dict[str, Any]:
        pass


#POLYMORPHISM
class WorkoutPlan(FitnessPlan):
    def __init__(self, plan_id: int, target_goal: str, weight_category: str, exercises: List[str]):
        super().__init__(plan_id, target_goal, weight_category)
        self.exercises = exercises

    def generate_Recommendation(self) -> Dict[str, Any]:
        return {
            "type": "Workout",
            "goal": self.target_goal,
            "category": self.weight_category,
            "routines": self.exercises
        }


class DietPlan(FitnessPlan):
    def __init__(self, plan_id: int, target_goal: str, weight_category: str, daily_calories: int, macros: Dict[str, int], meals: List[str]):
        super().__init__(plan_id, target_goal, weight_category)
        self.daily_calories = daily_calories
        self.macros = macros
        self.meals = meals

    def generate_Recommendation(self) -> Dict[str, Any]:
        return {
            "type": "Diet",
            "goal": self.target_goal,
            "category": self.weight_category,
            "calories": self.daily_calories,
            "macros": self.macros,
            "meals": self.meals
        }


#STRUCTURAL ADAPTER PATTERN
class FitAPIAdapter:
    #Translates raw JSON responses from external APIs into internal object arrays.
    @staticmethod
    def adapt_exercisedb_response(raw_data: List[Dict[str, Any]]) -> List[str]:
        if not raw_data:
            return []
        return [f"{item.get('name', 'Exercise').capitalize()} ({item.get('equipment', 'bodyweight')})" for item in raw_data]

    @staticmethod
    def adapt_spoonacular_response(raw_data: Dict[str, Any]) -> List[str]:
        results = raw_data.get("results", [])
        meal_labels = ["Breakfast", "Lunch", "Snack", "Dinner"]
        adapted_meals = []
        for i, recipe in enumerate(results[:4]):
            label = meal_labels[i] if i < len(meal_labels) else f"Meal {i+1}"
            adapted_meals.append(f"{label}: {recipe.get('title', 'Healthy Option')}")
        return adapted_meals


#CREATIONAL FACTORY METHOD PATTERN 
class RecPlanFactory:
    #Centralizes creation of concrete WorkoutPlan and DietPlan objects.
    @staticmethod
    def create_plan(plan_type: str, plan_id: int, goal: str, category: str, **kwargs) -> FitnessPlan:
        plan_type_lower = plan_type.lower()
        if plan_type_lower == "workout":
            return WorkoutPlan(
                plan_id=plan_id,
                target_goal=goal,
                weight_category=category,
                exercises=kwargs.get("exercises", [])
            )
        elif plan_type_lower == "diet":
            return DietPlan(
                plan_id=plan_id,
                target_goal=goal,
                weight_category=category,
                daily_calories=kwargs.get("daily_calories", 2000),
                macros=kwargs.get("macros", {"protein": 0, "carbs": 0, "fat": 0}),
                meals=kwargs.get("meals", [])
            )
        else:
            raise ValueError(f"Unknown plan type: {plan_type}")