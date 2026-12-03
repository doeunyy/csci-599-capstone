import pytest
from pydantic import ValidationError
from mealprep.models import DietaryPreference, Ingredient, Nutrition, Recipe
from mealprep.service import create_recipe, plan_daily_meals, scale_recipe


def test_regex_pattern_validation():
    valid_recipe = {
        "recipe_id": "spaghetti_carbonara_1",
        "title": "Spaghetti Carbonara",
        "servings": 2,
        "ingredients": [{"name": "pasta", "amount": 200.0, "unit": "g"}],
    }
    res = create_recipe(valid_recipe)
    assert res["recipe_id"] == "spaghetti_carbonara_1"

    invalid_recipe = {
        "recipe_id": "Spaghetti-Carbonara!",
        "title": "Spaghetti Carbonara",
        "servings": 2,
        "ingredients": [{"name": "pasta", "amount": 200.0, "unit": "g"}],
    }
    with pytest.raises(ValidationError):
        create_recipe(invalid_recipe)


def test_use_enum_values_preserves_strings():
    data = {
        "recipe_id": "greek_salad",
        "title": "Greek Salad",
        "servings": 2,
        "tags": ["vegetarian", "gluten_free"],
        "ingredients": [{"name": "cucumber", "amount": 1.0, "unit": "piece"}],
    }
    recipe = Recipe.parse_obj(data)
    assert recipe.tags == ["vegetarian", "gluten_free"]
    assert type(recipe.tags[0]) is str
    assert type(recipe.tags[1]) is str
    assert recipe.tags[0] == "vegetarian"
    assert recipe.tags[1] == "gluten_free"


def test_anystr_strip_whitespace():
    ing = Ingredient.parse_obj(
        {"name": "   chia seeds   ", "amount": 15.0, "unit": "grams"}
    )
    assert ing.name == "chia seeds"
    assert ing.unit == "g"
    assert ing.dict() == {"name": "chia seeds", "amount": 15.0, "unit": "g"}


def test_extra_forbid_nutrition():
    with pytest.raises(ValidationError):
        Nutrition.parse_obj(
            {
                "calories": 250,
                "protein_g": 12.0,
                "carbs_g": 30.0,
                "fat_g": 8.0,
                "sodium_mg": 500,
            }
        )


def test_extra_ignore_recipe():
    data = {
        "recipe_id": "fruit_snack",
        "title": "Apple Slices",
        "servings": 1,
        "ingredients": [{"name": "apple", "amount": 1.0, "unit": "piece"}],
        "unsupported_metadata": {"author": "Chef Bob", "rating": 5},
    }
    res = create_recipe(data)
    assert "unsupported_metadata" not in res
    assert res["recipe_id"] == "fruit_snack"


def test_pre_validator_and_root_validator():
    data = {
        "recipe_id": "baked_ziti",
        "title": "   hearty baked ziti   ",
        "servings": 4,
        "prep_time_minutes": 20,
        "cook_time_minutes": 45,
        "ingredients": [{"name": "ziti", "amount": 300.0, "unit": "g"}],
    }
    recipe = Recipe.parse_obj(data)
    assert recipe.title == "Hearty Baked Ziti"
    assert recipe.total_time_minutes == 65
    assert recipe.dict()["total_time_minutes"] == 65


def test_validate_assignment():
    nut = Nutrition(calories=200, protein_g=10.0, carbs_g=20.0, fat_g=5.0)
    nut.calories = 250
    assert nut.calories == 250
    with pytest.raises(ValidationError):
        nut.calories = -50


def test_model_copy_and_dict_serialization():
    data = {
        "recipe_id": "lentil_bowl",
        "title": "Lentil Bowl",
        "servings": 2,
        "prep_time_minutes": 10,
        "cook_time_minutes": 20,
        "ingredients": [
            {"name": "lentils", "amount": 100.0, "unit": "g"},
            {"name": "spinach", "amount": 50.0, "unit": "g"},
        ],
        "nutrition": {
            "calories": 400,
            "protein_g": 20.0,
            "carbs_g": 60.0,
            "fat_g": 5.0,
        },
    }
    scaled = scale_recipe(data, 4)
    assert scaled["servings"] == 4
    assert scaled["ingredients"] == [
        {"name": "lentils", "amount": 200.0, "unit": "g"},
        {"name": "spinach", "amount": 100.0, "unit": "g"},
    ]
    assert scaled["total_time_minutes"] == 30
