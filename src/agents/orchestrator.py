import json
import re
from typing import Any, Optional, Dict
from memory import Memory
from models import User
from create import CreateAgent
from correction import CorrectionAgent
from hints import HintsAgent


class Orchestrator:
    def __init__(self, user: User, memory: Memory, model: Any, config: Dict[str, Any] = None):
        self.user = user
        self.memory = memory
        self.model = model
        self.config = config or {}
        
        self.create_agent = CreateAgent(user, memory, model)
        self.correction_agent = CorrectionAgent(user, memory, model)
        self.hints_agent = HintsAgent(user, memory, model)
        
        self.current_exercise: Optional[Dict[str, str]] = None
        self.chat_history: list[Dict[str, str]] = []

    def handle_message(self, user_message: str) -> str:
        """
        Main entry point. Analyzes intent and routes to sub-agents.
        """
        self.chat_history.append({"role": "user", "content": user_message})

        intent_data = self._classify_intent(user_message)
        intent = intent_data.get("intent")
        
        print(f"[Orchestrator] Detected intent: {intent}")
        
        agent_response = ""
        
        ctxt_window = self.config.get('create_prompt', {}).get('exercices_ctxt_window', None)

        reflexion_enabled = self.config.get('reflexion', {}).get('enabled', False)
        reflexion_mode = bool(reflexion_enabled)

        if intent == "CREATE":
            params = intent_data.get("parameters", {})
            subject = params.get("subject", "Mathématiques")
            topic = params.get("topic", "Général")
            
            if reflexion_mode:
                exercise_text, correction_text = self._create_exercise_reflexive(subject, topic, ctxt_window)
            else:
                exercise_text = self.create_agent.create_exercise(subject, topic, exercises_ctxt_window=ctxt_window)
                correction_text = None
            
            self.current_exercise = {
                "enonce": exercise_text,
                "correction": correction_text, 
                "indications": None,
                "subject": subject,
                "topic": topic
            }
            
            agent_response = exercise_text
            
        elif intent == "HINTS":
            if not self.current_exercise:
                agent_response = "Je n'ai pas d'exercice en cours pour vous donner un indice."
            else:
                agent_response = self.hints_agent.provide_hint(self.current_exercise, exercises_ctxt_window=ctxt_window)

        elif intent == "CORRECT":
            if not self.current_exercise:
                agent_response = "Je n'ai pas d'exercice en cours à corriger. Voulez-vous que j'en génère un ?"
            else:
                agent_response = self.correction_agent.correct_exercise(self.current_exercise, user_message)
            
        else:
            agent_response = "Je suis un assistant spécialisé. Je peux générer un exercice, le corriger, ou vous donner un indice si vous êtes bloqué."

        self.chat_history.append({"role": "assistant", "content": agent_response})
        return agent_response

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
        "subject": "Mathématiques (défaut)",
        "topic": "Le sujet demandé si précisé (ex: Algèbre, Séries...)"
    }}
}}
```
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
