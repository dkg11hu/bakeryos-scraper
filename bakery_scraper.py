import requests
from bs4 import BeautifulSoup
import json
import os

# --- CONFIGURATION ---
API_KEY = os.getenv("OPENAI_API_KEY") 

# Paths relative to the script execution
DATA_DIR = "data"
RECIPES_FILE = os.path.join(DATA_DIR, "bakery_recipes.json")
CATEGORIES_FILE = os.path.join(DATA_DIR, "bakery_categories.json")
WORKFLOWS_FILE = os.path.join(DATA_DIR, "bakery_complex_workflows.json")

# Load Context to help the AI map correctly
try:
    with open(CATEGORIES_FILE, 'r') as f: TAXONOMY = json.load(f)
    with open(WORKFLOWS_FILE, 'r') as f: WORKFLOWS = json.load(f)
except FileNotFoundError:
    print(f"Warning: Context files not found in {DATA_DIR}/. Please copy them from your frontend project.")
    TAXONOMY = []
    WORKFLOWS = []

class RecipeHunter:
    def __init__(self):
        self.headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

    def fetch(self, url):
        print(f"Hunting recipe at: {url}...")
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, 'html.parser')
            
            title = soup.find('h1').text.strip() if soup.find('h1') else "Unknown Recipe"
            
            # Simple heuristic to grab ingredient list items
            ingredients = []
            for li in soup.find_all('li'):
                text = li.text.strip()
                # Filter for lines that look like measurements
                if len(text) < 150 and any(x in text.lower() for x in ['gram', 'cup', 'tsp', 'tbsp', 'oz', 'ml', 'flour', 'sugar', 'salt']):
                    ingredients.append(text)
            
            return {
                "url": url,
                "title": title,
                "raw_text": f"Title: {title}\nIngredients:\n" + "\n".join(ingredients[:25])
            }
        except Exception as e:
            print(f"Error scraping: {e}")
            return None

class RecipeTranslator:
    def __init__(self, api_key):
        self.api_key = api_key

    def translate_to_bakeryos(self, raw_data):
        workflow_ids = [w['workflow_id'] for w in WORKFLOWS] if WORKFLOWS else "['flow_baguette', 'flow_croissant']"
        
        system_prompt = f"""
        You are a Data Architect for BakeryOS. Convert raw recipe text into strict JSON.
        
        RULES:
        1. Convert ALL amounts to GRAMS (Mass). Total dough mass typically 1000g-2000g.
        2. 'categories' must use valid IDs from context if possible (e.g. 'geo_fr', 'tech_lean').
        3. 'workflow_id' must be the SINGLE closest match from: {workflow_ids}.
        4. 'sensory' must be integer estimates (0-10).
        
        TARGET JSON STRUCTURE:
        {{
            "recipe_id": "rcp_slug_name",
            "name": "String Title",
            "categories": ["cat_id", ...],
            "workflow_id": "flow_id",
            "description": "Short summary",
            "appearance": {{ "icon": "fas fa-bread-slice", "color": "#hex" }},
            "stats": {{ "complexity": 0-100, "labor": minutes, "time": total_minutes }},
            "batch_data": {{ "total_mass": grams, "unit_weight": grams, "hydration_percent": number }},
            "sensory": {{ "sweet": 0-10, "sour": 0-10, "salt": 0-10, "thick": 0-10 }},
            "base_ingredients": {{ "Ingredient Name": weight_grams, ... }},
            "parameters": {{ "mix_time": mins, "bake_temp": celsius }},
            "reference": "{raw_data['url']}"
        }}
        """

        if not self.api_key:
            print("\n[!] No OpenAI API Key found. Outputting prompt for manual use:")
            print("-" * 20)
            print(system_prompt + "\n\nUSER DATA:\n" + json.dumps(raw_data))
            print("-" * 20)
            return None

        try:
            import openai
            client = openai.OpenAI(api_key=self.api_key)
            response = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(raw_data)}
                ],
                response_format={ "type": "json_object" }
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            print(f"AI Translation Error: {e}")
            return None

if __name__ == "__main__":
    hunter = RecipeHunter()
    translator = RecipeTranslator(API_KEY)

    print("--- BakeryOS Recipe Hunter ---")
    url = input("Enter recipe URL: ")
    if not url: url = "https://www.kingarthurbaking.com/recipes/classic-baguettes-recipe"

    raw_data = hunter.fetch(url)
    
    if raw_data:
        print(f"\nFound: {raw_data['title']}")
        json_recipe = translator.translate_to_bakeryos(raw_data)
        
        if json_recipe:
            print("\n--- GENERATED JSON ---")
            print(json.dumps(json_recipe, indent=2))
            
            if os.path.exists(RECIPES_FILE):
                save = input(f"\nAppend to {RECIPES_FILE}? (y/n): ")
                if save.lower() == 'y':
                    try:
                        with open(RECIPES_FILE, 'r+') as f:
                            data = json.load(f)
                            data.append(json_recipe)
                            f.seek(0)
                            json.dump(data, f, indent=2)
                        print("Saved!")
                    except Exception as e:
                        print(f"Error saving: {e}")
            else:
                print(f"\n[!] {RECIPES_FILE} not found. Creating it...")
                with open(RECIPES_FILE, 'w') as f:
                    json.dump([json_recipe], f, indent=2)
                print("File created and recipe saved.")
