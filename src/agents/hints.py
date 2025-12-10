
from typing import Any, Dict
from memory import Memory
from models import User
from prompts.hints_prompt import get_hints_prompt

class HintsAgent:
    def __init__(self, user: User, memory: Memory, model: Any):
        self.user = user
        self.memory = memory
        self.model = model

    def provide_hint(self, exercise_context: Dict[str, str], exercises_ctxt_window: int = None) -> str:
        """
        Generates a hint for the current exercise.
        """
        prompt = get_hints_prompt(self.user, exercise_context, exercises_ctxt_window)
        response = self.model.respond(prompt)
        
        # Handle LMStudio object if necessary (assuming .content attribute based on previous tasks)
        if hasattr(response, 'content'):
            return response.content
        return str(response)
