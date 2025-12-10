from typing import Any
from memory import Memory
from prompts import create_prompt
from models import User

class CreateAgent:
    def __init__(self, user: User, memory: Memory, model: Any):
        """
        :param user: Instance of User class
        :param memory: Instance of Memory class
        :param model: The LLM interface (must have .respond() method)
        """
        self.user = user 
        self.memory = memory
        self.model = model

    def create_exercise(self, subject: str, topic: str, exercises_ctxt_window: int = None) -> str:
        """
        Generate a new exercise for the user.
        """
        # 1. Generate Prompt
        prompt = create_prompt.get_exercise_prompt(
            user=self.user,
            subject=subject,
            topic=topic,
            exercices_ctxt_window=exercises_ctxt_window
        )
        
        # 2. Call LLM
        response = self.model.respond(prompt)
        
        return response.content

        