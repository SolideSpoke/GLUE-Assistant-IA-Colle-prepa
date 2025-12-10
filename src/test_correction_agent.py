
import sys
import os
import json
from unittest.mock import MagicMock

base_dir = os.path.dirname(__file__)
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, 'agents'))

from agents.memory import Memory
from agents.models import User
from agents.correction import CorrectionAgent

class MockLLM:
    def __init__(self, response_text):
        self.response = response_text
        
    def respond(self, prompt):
        return self.response

def test_correction_agent_flow():
    print("Testing CorrectionAgent flow...")
    db_path = "test_agent_correction.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    
    db = Memory(db_path)
    user_id = db.add_user("TestAgentUser", "MP")
    
    db.add_weakness(user_id, "Maths", "Séries", "Confusion absolue/semi")
    
    user = User(
        id=user_id,
        username="TestAgentUser",
        level="MP",
        weaknesses={"Maths": {"Séries": ["Confusion absolue/semi"]}}
    )

    mock_response = """
    Bravo, tu as bien compris la différence. Ton raisonnement est juste.
    Attention tout de même à la rédaction.
    
    ```json
    {
        "analysis": "Bonne compréhension globale.",
        "new_weaknesses": [
            {
                "subject": "Maths",
                "topic": "Rédaction",
                "description": "Manque de quantificateurs"
            }
        ],
        "mastered_concepts": [
            {
                "subject": "Maths",
                "topic": "Séries",
                "description": "Confusion absolue/semi"
            }
        ]
    }
    ```
    """
    
    mock_model = MockLLM(mock_response)
    
    agent = CorrectionAgent(user, db, mock_model)
    
    exercise = {"enonce": "Montrer que sum(-1)^n/n converge", "correction": "Critère spécial des séries alternées"}
    answer = "C'est une série alternée, |un| décroit vers 0, donc elle converge."
    
    text_resp = agent.correct_exercise(exercise, answer)
    
    print("Agent Response Text:", text_resp[:50] + "...")
    assert "Bravo" in text_resp
    assert "```json" not in text_resp
    
    weaknesses = db.get_weaknesses(user_id)
    print("\nWeaknesses in DB after update:")
    for w in weaknesses:
        print(f"- {w['subject']}/{w['topic']}: {w['weaknesses']}")
        
    descriptions = [w['weaknesses'] for w in weaknesses]
    
    if "Confusion absolue/semi" not in descriptions:
        print("Correctly removed mastered weakness.")
    else:
        print("Failed to remove mastered weakness.")
        
    if "Manque de quantificateurs" in descriptions:
        print("Correctly added new weakness.")
    else:
        print("Failed to add new weakness.")

    db.close()
    if os.path.exists(db_path):
        os.remove(db_path)

if __name__ == "__main__":
    test_correction_agent_flow()
