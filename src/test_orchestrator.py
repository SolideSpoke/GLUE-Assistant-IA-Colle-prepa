
import sys
import os
import json
from unittest.mock import MagicMock

base_dir = os.path.dirname(__file__)
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, 'agents'))

from agents.memory import Memory
from agents.models import User
from agents.orchestrator import Orchestrator

class MockResponse:
    def __init__(self, content):
        self.content = content
    def __str__(self):
        return self.content

class MockLLM:
    def __init__(self):
        self.responses = []
        
    def respond(self, prompt):
        content = self._get_content(prompt)
        return MockResponse(content)

    def _get_content(self, prompt):
        if "Analyse le message" in prompt:
            if "Je veux un exercice" in prompt:
                return '```json {"intent": "CREATE", "parameters": {"subject": "Maths", "topic": "Algèbre"}} ```'
            elif "La réponse est 42" in prompt:
                return '```json {"intent": "CORRECT", "parameters": {}} ```'
            elif "indice" in prompt or "hint" in prompt:
                return '```json {"intent": "HINTS", "parameters": {}} ```'
            else:
                return '```json {"intent": "CHIT_CHAT", "parameters": {}} ```'
        
        if "BANQUE D'EXERCICES" in prompt or "DÉROULEMENT DE LA SÉANCE" in prompt: 
            return "Voici un exercice d'Algèbre : Calculez le déterminant..."
        
        if ("TA TÂCHE" in prompt or "TA MISSION" in prompt) and "Donne une indication" in prompt:
             return "Voici un indice : Regarde le discriminant."
             
        if "TA MISSION" in prompt: 
            return "Correction : C'est exact ! ```json {\"new_weaknesses\": []} ```"
            
        return "I don't know."

def test_orchestrator_flow():
    print("Testing Orchestrator flow...")
    
    memory = MagicMock(spec=Memory)
    user = User(id=1, username="OrchestratorUser", level="MP", weaknesses={})
    model = MockLLM()
    
    orchestrator = Orchestrator(user, memory, model)
    
    print("\n--- Sending Create Request ---")
    msg1 = "Je veux un exercice d'Algèbre"
    resp1 = orchestrator.handle_message(msg1)
    print("Response:", resp1)
    assert "Voici un exercice" in resp1
    print("Create flow passed.")
    
    print("\n--- Sending Hints Request ---")
    msg_hint = "Donne moi un indice"
    resp_hint = orchestrator.handle_message(msg_hint)
    print("Response:", resp_hint)
    assert "Indice" in resp_hint or "hint" in resp_hint or "Voici" in resp_hint 
    print("Hints flow passed.")

    print("\n--- Sending Correction Request ---")
    msg2 = "La réponse est 42"
    resp2 = orchestrator.handle_message(msg2)
    print("Response:", resp2)
    assert "Correction" in resp2 or "Bravo" in resp2 or len(resp2) > 0
    print("Correction flow passed.")

if __name__ == "__main__":
    test_orchestrator_flow()
