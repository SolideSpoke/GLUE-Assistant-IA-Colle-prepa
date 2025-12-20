
from typing import List, Optional

try:
    from agents.models import User
except Exception:  # pragma: no cover
    from models import User

try:
    from agents.prompts.create_prompt import get_relevant_exercises
except Exception:  # pragma: no cover
    from prompts.create_prompt import get_relevant_exercises

import random

def get_hints_prompt(user: User, exercise_context: dict, exercices_ctxt_window: int = None) -> str:
    """
    Generates a prompt to ask the LLM for a hint.
    Incorporates indications from similar exercises as inspiration.
    """
    enonce = exercise_context.get('enonce', '')
    subject = exercise_context.get('subject')
    topic = exercise_context.get('topic', '')
    
    if not subject:
        raise ValueError("subject is required in exercise_context for hints prompt")
    
    similar_exercises = get_relevant_exercises(subject, topic)
    indications_context = ""
    
    if similar_exercises:
        examples = [ex for ex in similar_exercises if ex.get('indications')]
        if exercices_ctxt_window is None:
             selection = examples
        else:
             selection = random.sample(examples, min(exercices_ctxt_window, len(examples)))
        
        examples = selection
        
        if examples:
            indications_context = "\n# EXEMPLES D'INDICATIONS (Style attendu)\n"
            for ex in examples:
                indications_context += f"- Pour l'exo '{ex.get('enonce')[:50]}...' -> Indication : {ex.get('indications')}\n"

    return f"""
Tu es un professeur de {subject} bienveillant.
L'élève ({user.username}) est bloqué sur l'exercice suivant et demande un indice.

# ÉNONCÉ DE L'EXERCICE
{enonce}

{indications_context}

# TA TÂCHE
Donne une indication (un indice) pour aider l'élève à démarrer ou à débloquer la situation, SANS donner la solution complète.
Sers-toi des exemples ci-dessus pour voir le niveau de détail attendu (ni trop vague, ni trop explicite).
L'indication doit être progressive. Si c'est la première demande, donne un indice léger.

Réponds directement à l'élève.
"""


def get_contextual_hints_prompt(
    user: User,
    exercise_context: dict,
    correction_insights: dict,
    exercices_ctxt_window: int = None,
) -> str:
    """
    Generates a contextual hint prompt using insights from CorrectionAgent.
    This enables inter-agent communication for more targeted hints.
    """
    enonce = exercise_context.get('enonce', '')
    subject = exercise_context.get('subject')
    topic = exercise_context.get('topic', '')
    
    if not subject:
        raise ValueError("subject is required in exercise_context for contextual hints prompt")
    
    # Extract insights from CorrectionAgent
    blocking_points = correction_insights.get('blocking_points', [])
    relevant_weaknesses = correction_insights.get('relevant_weaknesses', [])
    suggested_focus = correction_insights.get('suggested_hint_focus', '')
    analysis = correction_insights.get('analysis', '')
    
    blocking_section = ""
    if blocking_points:
        blocking_section = "# POINTS DE BLOCAGE IDENTIFIÉS (analyse de l'agent de correction)\n"
        for bp in blocking_points:
            blocking_section += f"- {bp}\n"
    
    weaknesses_section = ""
    if relevant_weaknesses:
        weaknesses_section = "# FAIBLESSES CONNUES DE L'ÉLÈVE\n"
        for w in relevant_weaknesses:
            weaknesses_section += f"- {w}\n"
    
    focus_section = ""
    if suggested_focus:
        focus_section = f"# FOCUS SUGGÉRÉ PAR L'AGENT DE CORRECTION\n{suggested_focus}\n"
    
    # Also get similar exercises for style reference
    similar_exercises = get_relevant_exercises(subject, topic)
    indications_context = ""
    if similar_exercises:
        examples = [ex for ex in similar_exercises if ex.get('indications')]
        if exercices_ctxt_window is not None:
            examples = random.sample(examples, min(exercices_ctxt_window, len(examples)))
        if examples:
            indications_context = "\n# EXEMPLES D'INDICATIONS (Style attendu)\n"
            for ex in examples[:3]:  # Limit to 3 examples
                indications_context += f"- Indication : {ex.get('indications')}\n"

    return f"""
Tu es un professeur de {subject} bienveillant.
L'élève ({user.username}) est bloqué sur l'exercice suivant et demande un indice.

# ÉNONCÉ DE L'EXERCICE
{enonce}

{blocking_section}
{weaknesses_section}
{focus_section}
{indications_context}

# TA TÂCHE (INDICE CIBLÉ)
L'agent de correction a analysé la situation de l'élève. Utilise ces informations pour donner un indice CIBLÉ qui:
1. Adresse spécifiquement le point de blocage identifié
2. Tient compte des faiblesses connues de l'élève
3. Ne révèle PAS la solution complète

Réponds directement à l'élève avec un indice adapté à SA situation.
"""
