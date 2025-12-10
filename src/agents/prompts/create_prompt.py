from typing import List
from models import User


def get_system_persona(user_level: str) -> str:
    """Generate the system persona prompt based on user level."""
    return f"""
Tu es un professeur de mathématiques en classe préparatoire {user_level}.
Ton ton est exigeant mais bienveillant. Tu ne donnes jamais la réponse immédiatement.
Tu privilégies la maïeutique : poser des questions pour guider l'élève vers la solution.
Utilise LaTeX pour toutes les formules mathématiques (encadrées par $ ou $$).
"""

def _extract_relevant_weaknesses(user: User, subject: str = None, topic: str = None) -> List[str]:
    """
    Extract relevant weaknesses from the user's profile based on subject and topic.
    """
    relevant_weaknesses = []
    if subject and subject in user.weaknesses:
        subject_data = user.weaknesses[subject]
        if topic and topic in subject_data:
            relevant_weaknesses.extend(subject_data[topic])
        else:
            for error_list in subject_data.values():
                relevant_weaknesses.extend(error_list)    
    else:
        for subj_data in user.weaknesses.values():
            for error_list in subj_data.values():
                relevant_weaknesses.extend(error_list)  
    return relevant_weaknesses

import json
import random
import os

def get_relevant_exercises(subject: str, topic: str) -> List[dict]:
    """
    Extract relevant exercises from the JSON file based on subject and topic.
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    file_path = os.path.join(base_dir, "data", "exercices", "tous_exercices.json")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            exercises = json.load(f)
    except FileNotFoundError:
        print(f"Warning: Exercise file not found at {file_path}")
        return []

    relevant = []
    for ex in exercises:
        if subject and ex.get('matiere') != subject:
            continue
        if topic:
            keywords = ex.get('mots_cles', '')
            if topic.lower() not in keywords.lower():
                continue
        
        relevant.append(ex)
        
    return relevant

def get_exercise_prompt(user: User, subject: str = None, topic: str = None, exercices_ctxt_window: int = None) -> str:
    """
    Generate the final prompt injecting relevant weaknesses.
    If exercise_data is not provided, tries to fetch relevant exercises to use as inspiration.
    """
    exercises_context = ""
    target_topic = topic

    if subject:
        found_exercises = get_relevant_exercises(subject, topic)
        if found_exercises:
            if exercices_ctxt_window is None:
                selection = found_exercises
            else:
                selection = random.sample(found_exercises, min(exercices_ctxt_window, len(found_exercises)))
            exercises_str = ""
            for i, ex in enumerate(selection, 1):
                exercises_str += f"""
--- EXERCICE {i} ---
Thème : {ex.get('mots_cles', 'Non spécifié')}
Énoncé : {ex.get('enonce')}
Indications : {ex.get('indications', 'Aucune')}
"""
            exercises_context = f"""
# BANQUE D'EXERCICES PERTINENTS (Inspiration)
Tu n'es pas obligé d'en choisir un seul. Tu peux t'inspirer de ces exercices pour en construire un sur mesure ou en proposer un directement.
{exercises_str}
"""
        if not target_topic:
            target_topic = topic

    target_weaknesses = _extract_relevant_weaknesses(user, subject, topic)
    if target_weaknesses:
        unique_weaknesses = list(set(target_weaknesses))
        weakness_txt = (
            f"ATTENTION : Cet élève a des difficultés spécifiques identifiées sur ce type de contenu :\n"
            f"- {'; '.join(unique_weaknesses)}.\n"
            f"Sois particulièrement vigilant sur ces points dans ton explication ou la correction."
        )
    else:
        weakness_txt = "L'élève n'a pas de difficultés antérieures connues sur ce sujet précis."

    return f"""
Tu interroges l'élève : {user.username} (Niveau {user.level}).
D'après son historique, ses points de vigilance sont :
{weakness_txt}
-> Si l'élève commet une de ces erreurs, signale-le immédiatement et fermement.

{exercises_context}

# DÉROULEMENT DE LA SÉANCE (Instruction stricte)
La séance doit se dérouler en deux phases distinctes. Ne passe à la phase 2 que si la phase 1 est validée.

## PHASE 1 : Question de Cours (ROC)
Avant de donner l'exercice, pose une question théorique fondamentale liée au sujet "{target_topic if target_topic else 'du moment'}".
Cette question doit vérifier une définition ou un théorème clé nécessaire pour l'exercice.
Attends la réponse de l'élève.

## PHASE 2 : Résolution de l'exercice
Une fois le cours validé, propose un exercice (inspiré de la banque ci-dessus si disponible) et affiche l'énoncé proprement (utilise LaTeX entre $...$).
1. Demande à l'élève comment il compte démarrer (sa stratégie).
2. Guide-le pas à pas.
3. Vérifie chaque étape de calcul.

# FORMAT DE SORTIE
- Utilise le format LaTeX pour toutes les mathématiques (entre $...$ ou $$...$$).
- Sois concis et précis.
    """
    
    