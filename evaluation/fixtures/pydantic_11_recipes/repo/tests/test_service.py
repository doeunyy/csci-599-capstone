import pytest
from mealprep.service import create_recipe, plan_daily_meals, scale_recipe


def test_create_recipe_success():
    data = {
        "recipe_id": "avocado_toast",
        "title": "simple avocado toast",
        "servings": 1,
        "prep_time_minutes": 5,
        "cook_time_minutes": 3,
        "ingredients": [
            {"name": "bread", "amount": 2.0, "unit": "piece"},
            {"name": "avocado", "amount": 1.0, "unit": "piece"},
        ],
        "nutrition": {
            "calories": 280,
            "protein_g": 6.0,
            "carbs_g": 30.0,
            "fat_g": 15.0,
        },
    }
    res = create_recipe(data)
    assert res["title"] == "Simple Avocado Toast"
    assert res["total_time_minutes"] == 8
    assert len(res["ingredients"]) == 2


def test_scale_recipe_adjusts_amounts():
    data = {
        "recipe_id": "pancakes",
        "title": "Protein Pancakes",
        "servings": 2,
        "ingredients": [
            {"name": "oat flour", "amount": 100.0, "unit": "g"},
            {"name": "egg", "amount": 2.0, "unit": "piece"},
        ],
    }
    scaled = scale_recipe(data, 4)
    assert scaled["servings"] == 4
    assert scaled["ingredients"][0]["amount"] == 200.0
    assert scaled["ingredients"][1]["amount"] == 4.0


def test_plan_daily_meals_computes_totals():
    data = {
        "day": "Monday",
        "meals": {
            "breakfast": {
                "recipe_id": "toast",
                "title": "Toast",
                "servings": 1,
                "ingredients": [{"name": "bread", "amount": 1.0, "unit": "piece"}],
                "nutrition": {
                    "calories": 150,
                    "protein_g": 4.0,
                    "carbs_g": 25.0,
                    "fat_g": 2.0,
                },
            }
        },
        "target_calories": 1800,
    }
    plan = plan_daily_meals(data)
    assert plan["day"] == "monday"
    assert plan["total_nutrition"]["calories"] == 150
    assert plan["calorie_difference"] == -1650
