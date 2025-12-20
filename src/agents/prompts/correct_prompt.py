try:
    from agents.models import User
except Exception:  # pragma: no cover
    from models import User

try:
    from agents.rag_exercises import retrieve_exercises
except Exception:  # pragma: no cover
    from rag_exercises import retrieve_exercises


def _examples_context(subject: str, topic: str, exercices_ctxt_window: int = None) -> str:
    query = topic or subject or ""
    if not query:
        return ""
    k = exercices_ctxt_window if exercices_ctxt_window is not None else 5
    examples = retrieve_exercises(query=query, subject=subject, k=max(0, int(k)))
    if not examples:
        return ""

    chunks = []
    for i, ex in enumerate(examples, 1):
        chunks.append(
            f"""\
--- EXEMPLE {i} ---
Thème : {ex.get('mots_cles', 'Non spécifié')}
Énoncé : {ex.get('enonce', '')}
Indications : {ex.get('indications', 'Aucune')}
"""
        )
    return "\n# BANQUE D'EXEMPLES (RAG)\n" + "\n".join(chunks)

def get_correction_prompt(
    user: User,
    exercise_data: dict,
    user_answer: str,
    user_history_weaknesses: dict = None,
    *,
    exercices_ctxt_window: int = None,
) -> str:
    weakness_context = ""
    if user_history_weaknesses:
        weakness_context = "\n# HISTORIQUE DES FAIBLESSES (Pour potentielle suppression)\nVoici les faiblesses actuellement notées pour cet élève. Si l'une d'elles est clairement corrigée/maîtrisée dans cette réponse, cite-la dans 'mastered_concepts' (description exacte ou très proche).\n"
        for subject, topics in user_history_weaknesses.items():
            for topic, weaknesses in topics.items():
                for w in weaknesses:
                    weakness_context += f"- [{subject}/{topic}] {w}\n"

    subject = exercise_data.get('subject') or exercise_data.get('matiere')
    if not subject:
        raise ValueError("exercise_data must contain 'subject' or 'matiere' - no default allowed")
    topic = exercise_data.get('topic') or exercise_data.get('mots_cles') or "Général"
    rag_context = _examples_context(subject, topic, exercices_ctxt_window)

    supplied_correction = exercise_data.get('correction')
    supplied_indications = exercise_data.get('indications')
    correction_or_indications = supplied_correction if supplied_correction else (supplied_indications or "Aucune correction fournie, résous-le toi-même pour vérifier")

    return f"""
Tu es un professeur de {subject} expert et bienveillant.
Tu corriges l'exercice de l'élève : {user.username} (Niveau {user.level}).

# DONNÉES DE L'EXERCICE
Énoncé : {exercise_data.get('enonce')}
Correction (ou indications) : {correction_or_indications}

{rag_context}

# RÉPONSE DE L'ÉLÈVE
{user_answer}
{weakness_context}
# TA MISSION
1. Analyse la réponse de l'élève en détail.
2. Explique les erreurs éventuelles ou félicite la réussite.
3. Sois pédagogique : donne des conseils pour ne plus reproduire les erreurs.
4. **CRITIQUE** : Identifie formellement les concepts mal compris (faiblesses à ajouter) ou les concepts parfaitement maîtrisés (faiblesses potentielles à retirer).

# FORMAT DE SORTIE
Commence par ta réponse naturelle à l'élève (Correction détaillée).
Ensuite, termine OBLIGATOIREMENT par un bloc JSON strict (sans texte autour, ou bien délimité) pour mettre à jour le profil de l'élève.

Structure du JSON attendu :
```json
{{
    "analysis": "Résumé concis de l'analyse (pour logs interne)",
    "new_weaknesses": [
        {{
            "subject": "La matière (ex: Mathématiques)",
            "topic": "Le thème précis (ex: Algèbre linéaire, Séries...)",
            "description": "Description courte et précise de la lacune (ex: Erreur de signe systématique, Confusion noyau/image)"
        }}
    ],
    "mastered_concepts": [
        {{
            "subject": "La matière",
            "topic": "Le thème",
            "description": "Description du concept validé (doit correspondre à une faiblesse de l'historique ci-dessus si elle existe)"
        }}
    ]
}}
```
Si aucune nouvelle faiblesse ou aucun concept maîtrisé n'est identifié, laisse les listes vides.
"""


def get_judge_prompt(
    user: User,
    exercise_data: dict,
    user_answer: str,
    user_history_weaknesses: dict = None,
    *,
    exercices_ctxt_window: int = None,
) -> str:
    """
    Prompt for judge_only mode: evaluate the user's solution without providing a model correction.
    The agent judges whether the answer is correct and provides feedback.
    """
    weakness_context = ""
    if user_history_weaknesses:
        weakness_context = "\n# HISTORIQUE DES FAIBLESSES\nVoici les faiblesses actuellement notées pour cet élève. Si l'une d'elles est clairement corrigée/maîtrisée dans cette réponse, cite-la dans 'mastered_concepts'.\n"
        for subj, topics in user_history_weaknesses.items():
            for top, weaknesses in topics.items():
                for w in weaknesses:
                    weakness_context += f"- [{subj}/{top}] {w}\n"

    subject = exercise_data.get('subject') or exercise_data.get('matiere')
    if not subject:
        raise ValueError("exercise_data must contain 'subject' or 'matiere' - no default allowed")
    topic = exercise_data.get('topic') or exercise_data.get('mots_cles') or "Général"
    rag_context = _examples_context(subject, topic, exercices_ctxt_window)

    supplied_indications = exercise_data.get('indications')
    indications_section = f"Indications : {supplied_indications}" if supplied_indications else ""

    return f"""
Tu es un professeur de {subject} expert et bienveillant.
Tu évalues la réponse de l'élève : {user.username} (Niveau {user.level}).

# DONNÉES DE L'EXERCICE
Énoncé : {exercise_data.get('enonce')}
{indications_section}

{rag_context}

# RÉPONSE DE L'ÉLÈVE
{user_answer}
{weakness_context}
# TA MISSION (MODE JUGE)
ATTENTION : Tu n'as PAS de correction modèle. Tu dois évaluer la solution de l'élève par toi-même.

1. Analyse la réponse de l'élève en détail.
2. Détermine si la réponse est correcte, partiellement correcte, ou incorrecte.
3. Explique ton raisonnement : pourquoi c'est juste ou faux.
4. Si incorrect, donne des pistes sans révéler la solution complète.
5. Identifie les concepts mal compris (faiblesses) ou parfaitement maîtrisés.

# FORMAT DE SORTIE
Commence par ton évaluation naturelle à l'élève.
Termine OBLIGATOIREMENT par un bloc JSON strict :

```json
{{
    "verdict": "correct" | "partial" | "incorrect",
    "analysis": "Résumé concis de l'analyse",
    "new_weaknesses": [
        {{
            "subject": "La matière",
            "topic": "Le thème précis",
            "description": "Description courte de la lacune"
        }}
    ],
    "mastered_concepts": [
        {{
            "subject": "La matière",
            "topic": "Le thème",
            "description": "Description du concept validé"
        }}
    ]
}}
```
Si aucune nouvelle faiblesse ou aucun concept maîtrisé n'est identifié, laisse les listes vides.
"""


def get_solution_prompt(
    user: User,
    exercise_data: dict,
    *,
    exercices_ctxt_window: int = None,
) -> str:
    subject = exercise_data.get('subject') or exercise_data.get('matiere')
    if not subject:
        raise ValueError("exercise_data must contain 'subject' or 'matiere' - no default allowed")
    topic = exercise_data.get('topic') or exercise_data.get('mots_cles') or "Général"
    rag_context = _examples_context(subject, topic, exercices_ctxt_window)

    return f"""
Tu es un professeur de {subject} en CPGE.
Ton style est clair, rigoureux, et en français.

# EXERCICE À CORRIGER
Thème demandé : {topic}
Énoncé :
{exercise_data.get('enonce')}

{rag_context}

# TA MISSION
Rédige une correction complète, structurée, et pédagogique.
- Donne les étapes, justifie les passages clés.
- Utilise LaTeX pour les formules ($...$ ou $$...$$).
- Ne fais pas référence aux exemples RAG explicitement.

Réponds uniquement avec la correction (pas de JSON).
"""