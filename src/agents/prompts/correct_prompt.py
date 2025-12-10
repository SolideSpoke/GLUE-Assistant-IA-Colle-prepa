from models import User

def get_correction_prompt(user: User, exercise_data: dict, user_answer: str, user_history_weaknesses: dict = None) -> str:
    weakness_context = ""
    if user_history_weaknesses:
        weakness_context = "\n# HISTORIQUE DES FAIBLESSES (Pour potentielle suppression)\nVoici les faiblesses actuellement notées pour cet élève. Si l'une d'elles est clairement corrigée/maîtrisée dans cette réponse, cite-la dans 'mastered_concepts' (description exacte ou très proche).\n"
        for subject, topics in user_history_weaknesses.items():
            for topic, weaknesses in topics.items():
                for w in weaknesses:
                    weakness_context += f"- [{subject}/{topic}] {w}\n"

    return f"""
Tu es un professeur de mathématiques expert et bienveillant.
Tu corriges l'exercice de l'élève : {user.username} (Niveau {user.level}).

# DONNÉES DE L'EXERCICE
Énoncé : {exercise_data.get('enonce')}
Correction (ou indications) : {exercise_data.get('correction') and exercise_data.get('indications', 'Aucune correction fournie, résous-le toi-même pour vérifier')}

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