from memory import Memory
from models import User
from orchestrator import Orchestrator
import yaml
import os

from llm_client import build_llm_from_config

def main():
    # Load Config
    with open('conf.yaml', 'r') as f:
        config = yaml.safe_load(f)

    db = Memory('users.db')
    model_name = config.get('model', {}).get('name', "mistralai/ministral-3-3b")
    model = build_llm_from_config(config)
    
    structured_weaknesses = {}
    
    user = User(
        id=1,
        username="Alice",
        level="MP",
        weaknesses=structured_weaknesses
    )
    orchestrator = Orchestrator(user, db, model, config)

    while True:
        try:
            user_msg = input("Prompt: ")
            if user_msg.lower() in ['exit', 'quit']:
                break
            response = orchestrator.handle_message(user_msg)
            print(f"{response}")
        except KeyboardInterrupt:
            break
            
def test():
    with open('conf.yaml', 'r') as f:
        config = yaml.safe_load(f)

    db = Memory('users.db')
    model = build_llm_from_config(config)
    
    db.add_user("Alice", "MP")
    
    structured_weaknesses = {}
    
    user = User(
        id=1,
        username="Alice",
        level="MP",
        weaknesses=structured_weaknesses
    )

    orchestrator = Orchestrator(user, db, model, config)

    print(f"\n=== DÉBUT DE LA SESSION AVEC {user.username} ===\n")

    conversation_steps = [
        "Bonjour, je voudrais m'entraîner sur les séries.",
        "Je pense que ça converge vers 0 car le terme général tend vers 0.", 
        "D'accord, je comprends. Merci !"
    ]

    for step, user_msg in enumerate(conversation_steps, 1):
        print(f"\n[{step}] USER: {user_msg}")
        response = orchestrator.handle_message(user_msg)
        print(f"[{step}] AGENT: {response}")
        print("-" * 50)

    print("\n=== HISTORIQUE DE CONVERSATION ENRICHIT ===")
    for msg in orchestrator.chat_history:
        print(f"{msg['role'].upper()}: {msg['content'][:50]}...")

    db.close()

if __name__ == "__main__":
    main()
