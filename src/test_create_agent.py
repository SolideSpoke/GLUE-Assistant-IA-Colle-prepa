
import sys
import os
from unittest.mock import MagicMock

base_dir = os.path.dirname(__file__)
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, 'agents'))

from agents.memory import Memory
from agents.models import User
from agents.create import CreateAgent

class MockLLM:
    def __init__(self, response_text):
        self.response = response_text
        
    def respond(self, prompt):
        self.last_prompt = prompt
        return self.response

def test_create_agent_flow():
    print("Testing CreateAgent flow...")
    
    memory = MagicMock(spec=Memory)
    
    user = User(
        id=1,
        username="TestCreateUser",
        level="MP",
        weaknesses={"Maths": {"Séries": ["Convergence"]}}
    )
    
    mock_response = "Voici un exercice sur les séries..."
    mock_model = MockLLM(mock_response)
    
    agent = CreateAgent(user, memory, mock_model)
    
    result = agent.create_exercise(subject="Maths", topic="Séries")
    
    print("Agent Response Preview:", result[:30] + "...")
    assert result == mock_response
    
    prompt = mock_model.last_prompt
    assert "TestCreateUser" in prompt
    assert "Séries" in prompt
    assert "Convergence" in prompt
    
    print("CreateAgent flow verified.")

if __name__ == "__main__":
    test_create_agent_flow()
