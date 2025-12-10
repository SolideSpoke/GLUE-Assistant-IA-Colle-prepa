
from agents.models import User
from agents.prompts.create_prompt import get_relevant_exercises, get_exercise_prompt

def test_extraction():
    print("Testing get_relevant_exercises...")
    exercises = get_relevant_exercises("Mathématiques", "Série")
    print(f"Found {len(exercises)} exercises for Mathématiques/Série")
    
    if len(exercises) > 0:
        print("First exercise sample:", exercises[0]['enonce'][:50] + "...")
    else:
        print("No exercises found! Check the JSON path or logic.")

def test_prompt_generation():
    print("\nTesting get_exercise_prompt...")
    user = User(id=1, username="TestStudent", level="MPSI")
    
    prompt = get_exercise_prompt(user, subject="Mathématiques", topic="Série")
    
    print("Generated Prompt Preview:")
    print(prompt[:200] + "...")
    
    if "DONNÉES DE L'EXERCICE" in prompt and "Somme de série" in prompt or "Série" in prompt: 
        print("Prompt seems to contain an exercise.")
    else:
        print("Prompt might be missing exercise data.")

if __name__ == "__main__":
    test_extraction()
    test_prompt_generation()
