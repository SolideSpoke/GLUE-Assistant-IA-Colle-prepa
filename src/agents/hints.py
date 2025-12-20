
from typing import Any, Dict, Optional
from memory import Memory
from models import User
from prompts.hints_prompt import get_hints_prompt, get_contextual_hints_prompt


class HintsAgent:
    def __init__(self, user: User, memory: Memory, model: Any, correction_agent: Optional[Any] = None):
        """
        Initialize HintsAgent.
        
        Args:
            user: The current user
            memory: Memory instance for persistence
            model: LLM model instance
            correction_agent: Optional CorrectionAgent for inter-agent communication
        """
        self.user = user
        self.memory = memory
        if hasattr(model, "with_context"):
            self.model = model.with_context(agent_name="hints", user_id=getattr(user, "id", None))
        else:
            self.model = model
        self._correction_agent = correction_agent

    def set_correction_agent(self, correction_agent: Any) -> None:
        """Set the correction agent for inter-agent communication."""
        self._correction_agent = correction_agent

    def provide_hint(
        self,
        exercise_context: Dict[str, str],
        exercises_ctxt_window: int = None,
        student_partial_answer: str = None,
    ) -> str:
        """
        Generates a hint for the current exercise.
        
        If a CorrectionAgent is available and student has a partial answer,
        consults it for a more targeted hint based on where the student is stuck.
        """
        # Inter-agent communication: consult CorrectionAgent if available
        correction_insights = None
        if self._correction_agent is not None:
            try:
                correction_insights = self._correction_agent.analyze_student_attempt(
                    exercise_context,
                    student_partial_answer or ""
                )
                print(f"[HintsAgent] Received insights from CorrectionAgent: {correction_insights.get('suggested_hint_focus', 'N/A')}")
            except Exception as e:
                print(f"[HintsAgent] Warning: Could not get insights from CorrectionAgent: {e}")
        
        # Choose prompt based on whether we have correction insights
        if correction_insights and correction_insights.get("suggested_hint_focus"):
            prompt = get_contextual_hints_prompt(
                self.user,
                exercise_context,
                correction_insights,
                exercises_ctxt_window,
            )
        else:
            prompt = get_hints_prompt(self.user, exercise_context, exercises_ctxt_window)
        
        response = self.model.respond(prompt)
        
        # Handle LMStudio object if necessary (assuming .content attribute based on previous tasks)
        if hasattr(response, 'content'):
            return response.content
        return str(response)
