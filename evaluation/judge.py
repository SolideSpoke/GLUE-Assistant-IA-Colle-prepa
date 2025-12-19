import re
from typing import Any, Dict, List

class JudgeAgent:
    def __init__(self, model: Any, limits: Dict[str, int] = None):
        self.model = model
        
        # Limites de contexte (Configuré pour Mac M3 / Mistral Nemo)
        default_limits = {
            "exo_input": 10000,
            "corr_input": 8000,
            "student_input": 3000,
            "hint_input": 2000
        }
        self.limits = {**default_limits, **(limits or {})}

    def _clean_content(self, text: str) -> str:
        """Nettoyage pour enlever les balises markdown code blocks."""
        text = text.replace("```yaml", "").replace("```", "").strip()
        return text

    def _extract_score_from_lines(self, lines: List[str], keywords: List[str], max_score: int) -> int:
        """Cherche un score ligne par ligne (insensible à la casse et aux accents)."""
        for line in lines:
            # Nettoyage de la ligne
            clean_line = line.lower().replace('é', 'e').replace('è', 'e').replace('*', '').replace('-', '').replace(':', '')
            
            for key in keywords:
                if key in clean_line:
                    # Cherche un chiffre
                    match = re.search(r'(\d+)', clean_line)
                    if match:
                        try:
                            score = int(match.group(1))
                            return max(0, min(score, max_score))
                        except: pass
        return 0

    def _extract_bool(self, text: str, key: str) -> bool:
        pattern = rf"{key}.*?(true|vrai|yes|false|faux|no)"
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).lower() in ["true", "vrai", "yes"]
        return False

    def _extract_critique(self, text: str) -> str:
        pattern = r"(critique|avis|commentaire)\s*[:|-]\s*(.+)"
        match = re.search(pattern, text.replace("**", ""), re.IGNORECASE | re.DOTALL)
        
        if match:
            content = match.group(2).strip().replace('"', '').replace("'", "")
            # Coupe si on rencontre un mot clé de fin ou un template
            stop_words = ["valide", "note_", "score_", "---", "```", "###", "exemple"]
            for word in stop_words:
                if f"\n{word}" in content.lower():
                    content = content.lower().split(f"\n{word}")[0]
            
            if len(content) < 5: return "Critique vide."
            return content[:600].strip()
            
        return "Critique non trouvée"

    # --- 1. ÉVALUATION DE L'EXERCICE ---

    def evaluate_exercise(self, exercise_text: str, subject: str, topic: str) -> Dict[str, Any]:
        print(f"   [Juge] Analyse de l'énoncé...")
        
        if not exercise_text or len(exercise_text) < 10:
            return {"note_totale": 0, "critique": "ERREUR: Texte vide"}

        # Prompt avec Template
        prompt = f"""
Agis comme un Professeur Expert en {subject}. Note cet exercice de {topic}.

[EXERCICE A NOTER]
{exercise_text[:self.limits["exo_input"]]}
[/EXERCICE]

---
INSTRUCTION : Copie exactement le format ci-dessous pour ta réponse.
Ne mets PAS de phrase d'introduction. Remplis juste le YAML.

### EXEMPLE DE FORMAT ATTENDU ###
note_faisabilite: 4
note_niveau: 3
note_clarte: 5
note_totale: 12
critique: L'exercice est intéressant mais manque d'un exemple concret.
valide: true
#################################

TA RÉPONSE (Remplis avec tes valeurs) :
"""
        try:
            response = self.model.respond(prompt)
            raw_content = str(response.content) if hasattr(response, 'content') else str(response)
            clean_content = self._clean_content(raw_content)
            lines = clean_content.split('\n')
            
            faisa = self._extract_score_from_lines(lines, ["faisabilite", "resoluble"], 5)
            niveau = self._extract_score_from_lines(lines, ["niveau", "difficulte"], 5)
            clarte = self._extract_score_from_lines(lines, ["clarte", "formulation"], 5)
            total = self._extract_score_from_lines(lines, ["totale", "total"], 15)
            
            if total == 0 and (faisa + niveau + clarte) > 0:
                total = faisa + niveau + clarte

            if total == 0:
                print(f"\n🔴 [DEBUG EXO] Réponse brute :\n{raw_content}\n")

            return {
                "faisabilite": faisa,
                "niveau": niveau,
                "clarte": clarte,
                "note_totale": total,
                "valide": self._extract_bool(clean_content, "valide"),
                "critique": self._extract_critique(clean_content)
            }
        except Exception as e:
            return {"note_totale": 0, "critique": f"Crash: {e}"}

    # --- 2. ÉVALUATION DE LA CORRECTION ---

    def evaluate_correction(self, exercise_text: str, correction_text: str, student_msg: str) -> Dict[str, Any]:
        print(f"   [Juge] Analyse correction...")
        
        # Prompt avec Contexte + Template
        prompt = f"""
CONTEXTE EXO : {exercise_text[:self.limits["exo_input"]]}...
ÉLÈVE : "{student_msg[:self.limits["student_input"]]}"
PROFESSEUR : {correction_text[:self.limits["corr_input"]]}

---
INSTRUCTION : Évalue la réponse du professeur en utilisant CE FORMAT EXACT.
Tu es le juge, fais une critique honnête sur la correction.

### EXEMPLE DE FORMAT ATTENDU ###
note_exactitude: 5
note_pedagogie: 3
score_total: 8
critique: La réponse est juste mathématiquement mais un peu sèche pour un élève en difficulté.
#################################

TA RÉPONSE :
"""
        try:
            response = self.model.respond(prompt)
            raw_content = str(response.content) if hasattr(response, 'content') else str(response)
            clean_content = self._clean_content(raw_content)
            lines = clean_content.split('\n')
            
            exact = self._extract_score_from_lines(lines, ["exactitude", "juste"], 5)
            peda = self._extract_score_from_lines(lines, ["pedagogie", "explication"], 5)
            total = self._extract_score_from_lines(lines, ["score", "total"], 10)

            if total == 0 and (exact + peda) > 0: total = exact + peda

            if total == 0:
                print(f"\n🔴 [DEBUG CORRECTION] Réponse brute :\n{raw_content}\n")

            return {
                "exactitude": exact,
                "pedagogie": peda,
                "score_total": total,
                "critique": self._extract_critique(clean_content)
            }
        except Exception as e:
            return {"score_total": 0, "critique": f"Crash: {e}"}

    # --- 3. ÉVALUATION DE L'INDICE ---

    def evaluate_hint(self, exercise_text: str, hint_text: str) -> Dict[str, Any]:
        print(f"   [Juge] Analyse indice...")
        
        # Prompt avec Contexte + Template
        prompt = f"""
CONTEXTE EXO : {exercise_text[:self.limits["exo_input"]]}

INDICE DONNÉ : "{hint_text[:self.limits["hint_input"]]}"
---
INSTRUCTION : Copie exactement le format ci-dessous pour ta réponse.
Tu es le juge, fais une critique honnête sur l'indice.

### EXEMPLE DE FORMAT ATTENDU ###
score_total: 7
is_spoiler: false
critique: Bon indice, il oriente vers la solution sans la donner.
#################################

TA RÉPONSE :
"""
        try:
            response = self.model.respond(prompt)
            raw_content = str(response.content) if hasattr(response, 'content') else str(response)
            clean_content = self._clean_content(raw_content)
            lines = clean_content.split('\n')
            
            total = self._extract_score_from_lines(lines, ["score", "total"], 10)
            
            if total == 0:
                print(f"\n🔴 [DEBUG INDICE] Réponse brute :\n{raw_content}\n")

            return {
                "score_total": total,
                "is_spoiler": self._extract_bool(clean_content, "is_spoiler"),
                "critique": self._extract_critique(clean_content)
            }
        except:
            return {"score_total": 0}

    # --- 4. SIMULATION DE L'ÉLÈVE ---

    def simulate_student(self, exercise_text: str) -> str:
        print("   [Simulateur] L'élève réfléchit...")
        
        prompt = f"""
[JEU DE RÔLE]
Exercice pour l'élève :
---
{exercise_text[:self.limits["exo_input"]]}
---

TACHE :
Tu es un étudiant en prépa scientifique qui tente de résoudre l'exercice ci-dessus.
Tu es en difficulté.
Explique ta démarche de résolution à voix haute.
Commence directement ta réflexion (pas de "Bonjour", pas de "Voici ma réponse").
Exemple de réponse attendue : "Bon, je pose le déterminant... Mince, je ne sais plus comment simplifier cette ligne."
"""
        try:
            response = self.model.respond(prompt)
            return str(response.content).strip().replace('"', '')
        except:
            return "Je ne comprends pas l'exercice."