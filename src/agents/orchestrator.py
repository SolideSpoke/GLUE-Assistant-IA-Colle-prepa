import json
import re
import sys
import os
from typing import Any, Optional, Dict
from memory import Memory
from models import User
from create import CreateAgent
from correction import CorrectionAgent
from hints import HintsAgent

# Add evaluation directory to path for JudgeAgent import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'evaluation'))
try:
    from judge import JudgeAgent
    JUDGE_AVAILABLE = True
except ImportError:
    JUDGE_AVAILABLE = False
    print("[Orchestrator] Warning: JudgeAgent not available, using fallback validation")


class Orchestrator:
    def __init__(self, user: User, memory: Memory, model: Any, config: Dict[str, Any] = None, judge_model: Any = None):
        self.user = user
        self.memory = memory
        if hasattr(model, "with_context"):
            self.model = model.with_context(agent_name="orchestrator", user_id=getattr(user, "id", None))
        else:
            self.model = model
        self.config = config or {}
        
        # Initialize agents
        self.create_agent = CreateAgent(user, memory, model)
        self.correction_agent = CorrectionAgent(user, memory, model)
        # HintsAgent with reference to CorrectionAgent for inter-agent communication
        self.hints_agent = HintsAgent(user, memory, model, correction_agent=self.correction_agent)
        
        # Initialize JudgeAgent for reflexion validation (optional separate model for judge)
        self.judge_agent = None
        if JUDGE_AVAILABLE:
            judge_model_to_use = judge_model if judge_model is not None else model
            self.judge_agent = JudgeAgent(judge_model_to_use)
            print("[Orchestrator] JudgeAgent initialized for reflexion validation")
        
        self.current_exercise: Optional[Dict[str, str]] = None
        self.chat_history: list[Dict[str, str]] = []
        # Track student's partial answers for contextual hints
        self.student_partial_answer: Optional[str] = None

    def handle_message(self, user_message: str, reflexion_mode: Optional[bool] = None) -> str:
        """
        Main entry point. Analyzes intent and routes to sub-agents.
        """
        self.chat_history.append({"role": "user", "content": user_message})

        intent_data = self._classify_intent(user_message)
        intent = intent_data.get("intent")
        
        print(f"[Orchestrator] Detected intent: {intent}")
        
        agent_response = ""
        
        ctxt_window = self.config.get('create_prompt', {}).get('exercices_ctxt_window', None)
        reflexion_enabled = self.config.get("reflexion", {}).get("enabled", False)
        if reflexion_mode is None:
            reflexion_mode = bool(reflexion_enabled)

        if intent == "CREATE":
            params = intent_data.get("parameters", {})
            subject = params.get("subject")
            topic = params.get("topic", "")
            
            if not subject:
                return "Erreur : veuillez préciser la matière (ex: Mathématiques, Physique, Chimie, Informatique)."

            if reflexion_mode:
                exercise_text, correction_text = self._create_exercise_reflexive(subject, topic, ctxt_window)
                self.current_exercise = {
                    "enonce": exercise_text,
                    "correction": correction_text,
                    "indications": None,
                    "subject": subject,
                    "topic": topic,
                    "reflexion_mode": True,
                }
                agent_response = exercise_text
            else:
                exercise_text = self.create_agent.create_exercise(subject, topic, exercises_ctxt_window=ctxt_window)

                self.current_exercise = {
                    "enonce": exercise_text,
                    "correction": None,
                    "indications": None,
                    "subject": subject,
                    "topic": topic,
                    "reflexion_mode": False,
                }
                agent_response = exercise_text
            
        elif intent == "HINTS":
            if not self.current_exercise:
                agent_response = "Je n'ai pas d'exercice en cours pour vous donner un indice."
            else:
                # Pass student's partial answer for contextual hints via inter-agent communication
                agent_response = self.hints_agent.provide_hint(
                    self.current_exercise,
                    exercises_ctxt_window=ctxt_window,
                    student_partial_answer=self.student_partial_answer,
                )

        elif intent == "CORRECT":
            if not self.current_exercise:
                agent_response = "Je n'ai pas d'exercice en cours à corriger. Voulez-vous que j'en génère un ?"
            else:
                # Store student's answer for potential future hints
                self.student_partial_answer = user_message
                
                judge_only = self.config.get("correction", {}).get("judge_only", False)
                
                if judge_only:
                    # Judge mode: evaluate user's solution without generating a model correction
                    agent_response = self.correction_agent.judge_exercise(
                        self.current_exercise, user_message, exercises_ctxt_window=ctxt_window
                    )
                else:
                    # Standard mode: generate correction first (if not already present), then evaluate
                    if not self.current_exercise.get("correction"):
                        generated = self.correction_agent.generate_correction(
                            self.current_exercise, exercises_ctxt_window=ctxt_window
                        )
                        self.current_exercise["correction"] = generated

                    agent_response = self.correction_agent.correct_exercise(
                        self.current_exercise, user_message, exercises_ctxt_window=ctxt_window
                    )
            
        else:
            agent_response = "Je suis un assistant spécialisé. Je peux générer un exercice, le corriger, ou vous donner un indice si vous êtes bloqué."

        self.chat_history.append({"role": "assistant", "content": agent_response})
        return agent_response

    def _create_exercise_reflexive(self, subject: str, topic: str, ctxt_window: Optional[int]) -> tuple[str, str]:
        max_iters = int(self.config.get("reflexion", {}).get("max_iters", 3))
        last_enonce = ""
        last_correction = ""

        for iteration in range(max(1, max_iters)):
            enonce = self.create_agent.create_exercise(subject, topic, exercises_ctxt_window=ctxt_window)
            exercise_data = {
                "enonce": enonce,
                "correction": None,
                "indications": None,
                "subject": subject,
                "topic": topic,
            }
            correction = self.correction_agent.generate_correction(exercise_data, exercises_ctxt_window=ctxt_window)

            last_enonce, last_correction = enonce, correction

            # Use JudgeAgent for validation if available, otherwise fallback to basic checks
            is_valid = self._validate_exercise_with_judge(enonce, correction, subject, topic)
            print(f"[Réflexion] Iteration {iteration + 1}/{max_iters} - Valid: {is_valid}")
            
            if is_valid:
                break

        return last_enonce, last_correction

    def _validate_exercise_with_judge(self, enonce: str, correction: str, subject: str, topic: str) -> bool:
        """
        Validate exercise using JudgeAgent if available, otherwise use basic heuristics.
        
        The JudgeAgent evaluates:
        - Exercise quality (faisabilité, niveau, clarté) -> note_totale/15
        - We consider the exercise valid if note_totale >= 9/15 (60%)
        """
        # Basic sanity checks first
        if not enonce or not correction:
            return False
        if len(enonce.strip()) < 80 or len(correction.strip()) < 120:
            return False
        
        # Use JudgeAgent if available
        if self.judge_agent is not None:
            try:
                # Evaluate the exercise
                result = self.judge_agent.evaluate_exercise(enonce, subject, topic)
                note_totale = result.get('note_totale', 0)
                is_valid = result.get('valide', False)
                critique = result.get('critique', '')
                
                print(f"[JudgeAgent] Exercise score: {note_totale}/15 - Valid: {is_valid}")
                print(f"[JudgeAgent] Critique: {critique[:100]}...")
                
                # Consider valid if score >= 9/15 (60%) OR explicitly marked valid
                return note_totale >= 9 or is_valid
                
            except Exception as e:
                print(f"[JudgeAgent] Error during validation: {e}")
                # Fallback to basic checks on error
                return self._basic_reflexion_check(enonce, correction, subject, topic)
        else:
            # Fallback to basic heuristic checks
            return self._basic_reflexion_check(enonce, correction, subject, topic)
    
    @staticmethod
    def _basic_reflexion_check(enonce: str, correction: str, subject: str, topic: str) -> bool:
        """
        Basic heuristic validator for reflexion mode (fallback when JudgeAgent unavailable).
        """
        topic_l = (topic or "").lower()
        if topic_l and topic_l not in enonce.lower() and topic_l not in correction.lower():
            return False
        # Ensure correction is not just repeating the statement
        if enonce.strip()[:80].lower() in correction.lower():
            return False
        return True

    def _classify_intent(self, user_message: str) -> Dict[str, Any]:
        """
        Uses LLM to classify user message.
        """
        context_info = "AUCUN exercice en cours."
        if self.current_exercise:
            context_info = "Un exercice est en cours (l'utilisateur peut être en train d'y répondre)."

        prompt = f"""
Analyse le message de l'utilisateur et détermine son intention.
Contexte actuel : {context_info}

Les intentions possibles sont :
- CREATE : L'utilisateur veut un nouvel exercice, un problème, ou s'entraîner explicitement.
- CORRECT : L'utilisateur répond à l'exercice en cours, pose une question dessus, ou demande une correction. (Si contexte = Exercice en cours).
- HINTS : L'utilisateur demande un indice, une piste, de l'aide sans vouloir la réponse complète.
- CHIT_CHAT : Autre.

Message utilisateur : "{user_message}"

Format de sortie JSON attendu :
```json
{{
    "intent": "CREATE" | "CORRECT" | "HINTS" | "CHIT_CHAT",
    "parameters": {{
        "subject": "La matière demandée (Mathématiques, Physique, Chimie, Informatique)",
        "topic": "Le sujet demandé si précisé (ex: Algèbre, Séries...)"
    }}
}}
```
Note: subject est OBLIGATOIRE pour CREATE. Si non précisé, demande à l'utilisateur.
Renvoie UNIQUEMENT le JSON.
"""
        response = self.model.respond(prompt)
        try:
            content = response.content if hasattr(response, 'content') else str(response)
            
            json_match = re.search(r"```json\s*(\{.*?\})\s*```", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))
            json_match = re.search(r"(\{.*\})$", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            print(f"[Orchestrator] Failed to parse intent JSON: {content}")
        return {"intent": "CHIT_CHAT"}

    def _create_exercise_reflexive(self, subject: str, topic: str, ctxt_window: int = None):
        """
        Generates an exercise with reflection/correction.
        """
        # Placeholder implementation as the logic was not provided.
        # We fallback to standard creation.
        exercise_text = self.create_agent.create_exercise(subject, topic, exercises_ctxt_window=ctxt_window)
        return exercise_text, None
