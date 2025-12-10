
from typing import List, Optional
from models import User
from prompts.create_prompt import get_relevant_exercises 

import random

def get_hints_prompt(user: User, exercise_context: dict, exercices_ctxt_window: int = None) -> str:
    """
    Generates a prompt to ask the LLM for a hint.
    Incorporates indications from similar exercises as inspiration.
    """
    enonce = exercise_context.get('enonce', '')
    subject = exercise_context.get('subject', 'Mathématiques')
    topic = exercise_context.get('topic', 'Général')
    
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
