import json
import re
from typing import Dict, Any, Optional
from memory import Memory
from models import User
from prompts.correct_prompt import get_correction_prompt, get_solution_prompt, get_judge_prompt
# import lmstudio as lms # Removed hard dependency


class CorrectionAgent:
    def __init__(self, user: User, memory: Memory, model: Any):
        self.user = user
        self.memory = memory
        if hasattr(model, "with_context"):
            self.model = model.with_context(agent_name="correction", user_id=getattr(user, "id", None))
        else:
            self.model = model

    def correct_exercise(self, exercise_data: dict, user_answer: str, exercises_ctxt_window: int = None) -> str:
        """
        Corrects the user answer, updates memory, and returns the teacher's response.
        """
        prompt = get_correction_prompt(
            self.user,
            exercise_data,
            user_answer,
            self.user.weaknesses,
            exercices_ctxt_window=exercises_ctxt_window,
        )
        response = self.model.respond(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        json_data, text_response = self._extract_json(content)
        if json_data:
            self._update_memory(json_data)
        return text_response

    def generate_correction(self, exercise_data: dict, exercises_ctxt_window: int = None) -> str:
        """Generates a full correction for an exercise (used by reflexion mode)."""
        prompt = get_solution_prompt(
            self.user,
            exercise_data,
            exercices_ctxt_window=exercises_ctxt_window,
        )
        response = self.model.respond(prompt)
        return response.content if hasattr(response, "content") else str(response)

    def judge_exercise(self, exercise_data: dict, user_answer: str, exercises_ctxt_window: int = None) -> str:
        """
        Judge the user's solution without generating a model correction.
        The agent evaluates the answer and provides feedback based on its own reasoning.
        """
        prompt = get_judge_prompt(
            self.user,
            exercise_data,
            user_answer,
            self.user.weaknesses,
            exercices_ctxt_window=exercises_ctxt_window,
        )
        response = self.model.respond(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        json_data, text_response = self._extract_json(content)
        if json_data:
            self._update_memory(json_data)
        return text_response

    def analyze_student_attempt(self, exercise_data: dict, partial_answer: str) -> Dict[str, Any]:
        """
        Analyze a partial/incomplete student attempt to identify where they're stuck.
        This method is called by HintsAgent for inter-agent communication.
        
        Returns a dict with:
            - blocking_points: list of identified difficulties
            - relevant_weaknesses: weaknesses from memory relevant to this exercise
            - suggested_hint_focus: what the hint should focus on
        """
        subject = exercise_data.get('subject') or exercise_data.get('matiere', '')
        topic = exercise_data.get('topic') or exercise_data.get('mots_cles', '')
        
        # Retrieve relevant weaknesses from user profile
        relevant_weaknesses = []
        if subject in self.user.weaknesses:
            subject_weaknesses = self.user.weaknesses[subject]
            if topic and topic in subject_weaknesses:
                relevant_weaknesses = subject_weaknesses[topic]
            else:
                # Collect all weaknesses for this subject
                for t, w_list in subject_weaknesses.items():
                    relevant_weaknesses.extend(w_list)
        
        # Analyze the partial answer to identify blocking points
        analysis_prompt = f"""Analyse cette tentative partielle d'un élève pour identifier où il bloque.

EXERCICE:
{exercise_data.get('enonce', '')}

TENTATIVE DE L'ÉLÈVE:
{partial_answer if partial_answer else "(L'élève n'a pas encore commencé ou demande un indice sans réponse)"}

FAIBLESSES CONNUES DE L'ÉLÈVE:
{', '.join(relevant_weaknesses) if relevant_weaknesses else 'Aucune faiblesse connue'}

Réponds en JSON strict:
```json
{{
    "blocking_points": ["point1", "point2"],
    "analysis": "Brève analyse de la situation",
    "suggested_hint_focus": "Sur quoi l'indice devrait se concentrer"
}}
```"""
        
        response = self.model.respond(analysis_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        
        json_data, _ = self._extract_json(content)
        
        return {
            "blocking_points": json_data.get("blocking_points", []),
            "relevant_weaknesses": relevant_weaknesses,
            "suggested_hint_focus": json_data.get("suggested_hint_focus", ""),
            "analysis": json_data.get("analysis", ""),
            "has_correction": bool(exercise_data.get("correction")),
        }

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