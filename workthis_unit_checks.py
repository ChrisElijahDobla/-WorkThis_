"""
Unit run U — Standalone unit checks for WorkThis! (Appendix B).
Covers Testing Matrix A (A-01 to A-07) and Testing Matrix B (B-01 to B-10, B-16)
without requiring a live MySQL connection.
"""

import json
import random
from Models import UserMetrics, FitnessPlan, RecPlanFactory, FitAPIAdapter
from Services import AuthService, PlanEngine, FileService, FallbackService
from FetchVar import build_workout_rotation, WORKOUTS_PER_DAY, REST_DAY_ITEM


def run_check(label, fn):
    try:
        res = fn()
        print(f"[{label}] RESULT: {res}")
    except Exception as e:
        print(f"[{label}] EXCEPTION: {type(e).__name__}: {e}")


def main():
    print("== Unit run U (Appendix B) ==")

    # Matrix B: B-01, B-02, B-03
    print("== Encapsulation")
    run_check("T1 height=0", lambda: UserMetrics(0, 70))
    run_check("T2 weight=-5", lambda: UserMetrics(170, -5))
    run_check("T3 height='abc'", lambda: UserMetrics("abc", 70))
    run_check("T4 valid", lambda: (UserMetrics(170, 70).height_cm, UserMetrics(170, 70).weight_kg))

    # Matrix B: B-09
    print("== Abstraction")
    run_check("A1 FitnessPlan()", lambda: FitnessPlan(1, "lose", "Normal weight"))

    # Matrix A: A-05 | Matrix B: B-10
    print("== Factory")
    w = RecPlanFactory.create_plan("workout", 1, "lose", "Normal weight", exercises=["a", "b", "c"])
    d = RecPlanFactory.create_plan(
        "diet",
        2,
        "gain",
        "Underweight",
        daily_calories=2500,
        macros={"protein": 150, "carbs": 300, "fat": 70},
        meals=["Breakfast: x"],
    )
    run_check("F1 workout", lambda: w.generate_Recommendation())
    run_check("F2 diet", lambda: d.generate_Recommendation())
    run_check("F3 unknown", lambda: RecPlanFactory.create_plan("sleep", 3, "lose", "Normal weight"))

    # Matrix A: A-05
    print("== Polymorphism")
    print([plan.generate_Recommendation()["type"] for plan in (w, d)])

    print("== Adapter")
    print(FitAPIAdapter.adapt_exercisedb_response([
        {"name": "push-up", "equipment": "body weight"},
        {"name": "squat"},
    ]))
    print(FitAPIAdapter.adapt_spoonacular_response({
        "results": [{"title": "Oatmeal"}, {"title": "Chicken Salad"}]
    }))
    print(FitAPIAdapter.adapt_exercisedb_response([]))

    # Matrix A: A-01 to A-04 | Matrix B: B-01, B-04 to B-06
    print("== calculate_metrics")
    run_check("M1 70kg 170cm 20y m maintain 4d", lambda: PlanEngine.calculate_metrics(70, 170, 20, "m", "maintain", 4))
    run_check("M2 90kg 165cm 30y f lose 3d", lambda: PlanEngine.calculate_metrics(90, 165, 30, "f", "lose", 3))
    run_check("M3 48kg 170cm 22y f lose 3d (underweight)", lambda: PlanEngine.calculate_metrics(48, 170, 22, "f", "lose", 3))
    run_check("M4 60kg 175cm 25y m gain 5d", lambda: PlanEngine.calculate_metrics(60, 175, 25, "m", "gain", 5))
    run_check("M5 height 0", lambda: PlanEngine.calculate_metrics(70, 0, 20, "m", "maintain", 4))
    run_check("M6 age 10", lambda: PlanEngine.calculate_metrics(70, 170, 10, "m", "maintain", 4))
    run_check("M7 goal bulk", lambda: PlanEngine.calculate_metrics(70, 170, 20, "m", "bulk", 4))
    run_check("M8 days 9", lambda: PlanEngine.calculate_metrics(70, 170, 20, "m", "maintain", 9))

    # Matrix A: A-07 | Matrix B: B-07, B-08
    print("== Password")
    run_check("P1 weak", lambda: AuthService.validate_password_strength("abc", "abc"))
    run_check("P2 mismatch", lambda: AuthService.validate_password_strength("Abcdef1!", "Abcdef1?"))
    run_check("P3 valid", lambda: AuthService.validate_password_strength("Abcdef1!x", "Abcdef1!x"))

    # Matrix A: A-06
    print("== Workout rotation (offline)")
    routines, used_api = build_workout_rotation(
        FallbackService.STATIC_WORKOUTS["gain"],
        lambda _: None,
        days=4,
        exercises_per_day=WORKOUTS_PER_DAY,
        rng=random.Random(42),
    )
    rest_days = sum(
        1 for d_idx in range(7) if routines[d_idx * WORKOUTS_PER_DAY] == REST_DAY_ITEM
    )
    print(len(routines), used_api, f"{rest_days} rest days")
    for d_idx in range(7):
        print(d_idx + 1, routines[d_idx * WORKOUTS_PER_DAY])

    # Matrix B: B-16
    print("== Serialization")
    valid_record = {
        "workout_id": 3,
        "target_goal": "fallback_gain",
        "routines": ["Push day: chest", "Pull day: back", "Leg day: squats"],
    }
    wid, goal_key, restored_obj = FileService.deserialize_workout_plan_obj(valid_record)
    run_check("S1 valid", lambda: (wid, goal_key, restored_obj.generate_Recommendation()))
    run_check(
        "S2 bad goal",
        lambda: FileService.deserialize_workout_plan_obj(
            {"workout_id": 3, "target_goal": "fallback_bulk", "routines": ["a", "b", "c"]}
        ),
    )
    run_check(
        "S3 2 routines",
        lambda: FileService.deserialize_workout_plan_obj(
            {"workout_id": 3, "target_goal": "fallback_gain", "routines": ["a", "b"]}
        ),
    )
    run_check(
        "S4 22 routines",
        lambda: FileService.deserialize_workout_plan_obj(
            {"workout_id": 3, "target_goal": "fallback_gain", "routines": ["a"] * 22}
        ),
    )
    run_check("S5 not dict", lambda: FileService.deserialize_workout_plan_obj("invalid"))
    run_check(
        "S6 missing routines",
        lambda: FileService.deserialize_workout_plan_obj({"workout_id": 3, "target_goal": "fallback_gain"}),
    )
    serialized = FileService.serialize_workout_plan_obj(restored_obj, 3, "fallback_gain")
    run_check("S7 serialize", lambda: serialized)
    _, _, roundtrip_obj = FileService.deserialize_workout_plan_obj(serialized)
    run_check(
        "S8 roundtrip",
        lambda: roundtrip_obj.generate_Recommendation()["routines"]
        == restored_obj.generate_Recommendation()["routines"],
    )

    print("== malformed JSON")
    try:
        json.loads('{"workouts": [{"target_goal": "lose", broken}]}')
    except json.JSONDecodeError as e:
        print(type(e).__name__, e.lineno, e.colno, e.msg)


if __name__ == "__main__":
    main()