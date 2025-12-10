import json
import re
from typing import Dict, Any
from memory import Memory
from models import User
from prompts.correct_prompt import get_correction_prompt
# import lmstudio as lms # Removed hard dependency

class CorrectionAgent:
    def __init__(self, user: User, memory: Memory, model: Any):
        self.user = user
        self.memory = memory
        self.model = model

    def correct_exercise(self, exercise_data: dict, user_answer: str) -> str:
        """
        Corrects the user answer, updates memory, and returns the teacher's response.
        """
        prompt = get_correction_prompt(self.user, exercise_data, user_answer, self.user.weaknesses)
        response = self.model.respond(prompt)
        json_data, text_response = self._extract_json(response.content) 
        if json_data:
            self._update_memory(json_data)
        return text_response

    def _extract_json(self, response: str) -> tuple[dict, str]:
        """
        Extracts JSON block from the response. 
        Returns (json_dict, cleaned_text_response).
        """
        json_match = re.search(r"```json\s*(\{.*?\})\s*```", response, re.DOTALL)
        if not json_match:
             json_match = re.search(r"(\{.*\})$", response, re.DOTALL)

        if json_match:
            json_str = json_match.group(1)
            try:
                data = json.loads(json_str)
                clean_text = response.replace(json_match.group(0), "").strip()
                if clean_text.endswith("```"):
                     clean_text = clean_text[:-3].strip()
                return data, clean_text
            except json.JSONDecodeError:
                print("Error decoding JSON from correction response.")
                return {}, response
        
        return {}, response

    def _update_memory(self, data: dict):
        """Update memory based on analysis."""
        user_id = self.user.id
        for w in data.get('new_weaknesses', []):
            subject = w.get('subject')
            topic = w.get('topic', 'Général')
            desc = w.get('description')
            if subject and desc:
                print(f"[Memory] Adding weakness: {subject}/{topic} - {desc}")
                self.memory.add_weakness(user_id, subject, topic, desc)
        
        for m in data.get('mastered_concepts', []):
            subject = m.get('subject')
            topic = m.get('topic', 'Général')
            desc = m.get('description')
            if subject and desc:
                print(f"[Memory] Removing mastered: {subject}/{topic} - {desc}")
                success = self.memory.remove_weakness(user_id, subject, topic, desc)
                if not success:
                    print(f"[Memory] Warning: Could not remove weakness '{desc}' (not found/mismatch).")