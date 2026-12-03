from typing import Any, Dict, List
from mealprep.models import DailyMealPlan, DietaryPreference, Recipe


def create_recipe(recipe_data: Dict[str, Any]) -> Dict[str, Any]:
    recipe = Recipe.parse_obj(recipe_data)
    return recipe.dict()


def scale_recipe(recipe_data: Dict[str, Any], target_servings: int) -> Dict[str, Any]:
    if target_servings < 1:
        raise ValueError("Target servings must be at least 1")
    recipe = Recipe.parse_obj(recipe_data)
    ratio = target_servings / recipe.servings

    scaled_ingredients = []
    for ing in recipe.ingredients:
        scaled_ingredients.append(
            ing.copy(update={"amount": round(ing.amount * ratio, 2)})
        )

    updated_recipe = recipe.copy(
        update={"servings": target_servings, "ingredients": scaled_ingredients}
    )
    return updated_recipe.dict()


def plan_daily_meals(plan_data: Dict[str, Any]) -> Dict[str, Any]:
    plan = DailyMealPlan.parse_obj(plan_data)
    total_calories = 0
    total_protein = 0.0
    total_carbs = 0.0
    total_fat = 0.0

    for meal in plan.meals.values():
        if meal.nutrition:
            total_calories += meal.nutrition.calories
            total_protein += meal.nutrition.protein_g
            total_carbs += meal.nutrition.carbs_g
            total_fat += meal.nutrition.fat_g

    cal_diff = None
    if plan.target_calories is not None:
        cal_diff = total_calories - plan.target_calories

    return {
        "day": plan.day,
        "meal_count": len(plan.meals),
        "recipe_ids": [recipe.recipe_id for recipe in plan.meals.values()],
        "total_nutrition": {
            "calories": total_calories,
            "protein_g": round(total_protein, 1),
            "carbs_g": round(total_carbs, 1),
            "fat_g": round(total_fat, 1),
        },
        "target_calories": plan.target_calories,
        "calorie_difference": cal_diff,
    }


def generate_shopping_list(recipes_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    recipes = [Recipe.parse_obj(r) for r in recipes_data]
    totals = {}

    for recipe in recipes:
        for ing in recipe.ingredients:
            key = (ing.name.lower(), ing.unit)
            totals[key] = totals.get(key, 0.0) + ing.amount

    shopping_list = [
        {"name": name, "amount": round(amount, 2), "unit": unit}
        for (name, unit), amount in sorted(totals.items(), key=lambda x: (x[0][0], x[0][1]))
    ]
    return shopping_list


def filter_recipes_by_preference(
    recipes_data: List[Dict[str, Any]], required_tags: List[str]
) -> List[Dict[str, Any]]:
    valid_tags = {DietaryPreference(tag).value for tag in required_tags}
    matching = []
    for r_dict in recipes_data:
        recipe = Recipe.parse_obj(r_dict)
        recipe_tag_set = set(recipe.tags)
        if valid_tags.issubset(recipe_tag_set):
            matching.append(recipe.dict())
    return matching
