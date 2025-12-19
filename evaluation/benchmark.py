import sys
import os
import csv
import lmstudio as lms
from datetime import datetime
import yaml

# --- CONFIGURATION CHEMINS ---
current_dir = os.path.dirname(os.path.abspath(__file__))
src_path = os.path.join(current_dir, '..', 'src', 'agents')
sys.path.append(src_path)

# --- IMPORTS ---
from create import CreateAgent
from correction import CorrectionAgent
from hints import HintsAgent
from models import User
from memory import Memory
from judge import JudgeAgent


config_path = os.path.join(src_path, 'conf.yaml')
with open(config_path, 'r') as f:
    config = yaml.safe_load(f)

# Récupère la valeur (3 si tu as mis 3 dans le yaml, sinon 0 par sécurité)
CTXT_WINDOW = config.get('create_prompt', {}).get('exercices_ctxt_window', 3)
print(f">>> Config chargée : Fenêtre de contexte = {CTXT_WINDOW}")

MODEL_AGENT_ID = config.get('model', {}).get('name',"mistralai/ministral-3-3b")


MODEL_ID = "mistralai/mistral-nemo-instruct-2407"

SEUIL_SUCCES = 17.0        # Note pondérée sur 20 nécessaire
POIDS_EXO = 0.4            # 40%
POIDS_CORR = 0.4           # 40%
POIDS_INDICE = 0.2         # 20%

def run_benchmark(nb_iter=1):
    print(">>> DÉMARRAGE DU BENCHMARK  <<<")

    try:
        model = lms.llm(MODEL_ID) 
        print(f">>> Modèle '{MODEL_ID}' connecté.")
        model_agent = lms.llm(MODEL_AGENT_ID)
        print(f">>> Modèle Agent '{MODEL_AGENT_ID}' connecté.")
    except Exception as e:
        print(f"Erreur connexion : {e}")
        return

    user = User(id=999, username="Tester", level="MP", weaknesses={})
    memory = Memory(':memory:') 
    
    creator = CreateAgent(user, memory, model_agent)
    corrector = CorrectionAgent(user, memory, model_agent)
    hinter = HintsAgent(user, memory, model_agent)
    
    # On initialise le juge avec de grosses limites pour le M3
    judge = JudgeAgent(model)
    success_count = 0
    results = []
    scenarios = [("Mathématiques", "Algèbre Linéaire"),("Mathématiques", "Analyse"),("Mathématiques", "Probabilités")]
    for i in range(nb_iter):
        subj, topic = scenarios[i % len(scenarios)]
        print(f"\n==================================================")
        print(f"   TEST {i+1}/{nb_iter} : {topic} ({subj})")
        print(f"==================================================")
        
        # A. Création
        print("1. Création de l'exercice...")
        try:
            exo_text = creator.create_exercise(subj, topic, exercises_ctxt_window=CTXT_WINDOW)
            if not exo_text or len(exo_text) < 50:
                print("ERREUR : Exercice vide généré.")
                continue
        except Exception as e:
            print(f"   Exception Création: {e}")
            continue
        
        # B. Simulation
        print("2. Simulation Élève & Correction...")
        student_msg = judge.simulate_student(exo_text)
        print(f"   L'élève dit : \"{student_msg[:]}...\"")
        
        fake_context = {"enonce": exo_text, "subject": subj, "topic": topic, "correction": None, "indications": None}
        corr_text = corrector.correct_exercise(fake_context, student_msg)
        
        # C. Indice
        print("3. Génération d'indice...")
        hint_text = hinter.provide_hint(fake_context)
        # D. Jugement
        print("4. Délibération du Juge...")
        s_exo = judge.evaluate_exercise(exo_text, subj, topic)
        s_corr = judge.evaluate_correction(exo_text, corr_text, student_msg)
        s_hint = judge.evaluate_hint(exo_text, hint_text)

        # --- AFFICHAGE CONSOLE ---
        print(f"\n    RAPPORT DE JUGEMENT DÉTAILLÉ :")
        print("   -----------------------------------")
        
        # EXERCICE
        print(f"    EXERCICE : Note {s_exo.get('note_totale')}/15")
        print(f"       Faisabilité : {s_exo.get('faisabilite')}/5")
        print(f"       Niveau      : {s_exo.get('niveau')}/5")
        print(f"       Clarté      : {s_exo.get('clarte')}/5")
        print(f"       Critique    : \"{s_exo.get('critique')}\"")

        # CORRECTION
        print(f"\n    CORRECTION DU PROF : Note {s_corr.get('score_total')}/10")
        print(f"       Exactitude  : {s_corr.get('exactitude')}/5")
        print(f"       Pédagogie   : {s_corr.get('pedagogie')}/5")
        print(f"       Critique    : \"{s_corr.get('critique')}\"")

        # INDICE
        print(f"\n    INDICE : Note {s_hint.get('score_total')}/10")
        is_spoiler = s_hint.get('is_spoiler')
        print(f"       Spoiler ?   : {'OUI' if is_spoiler else 'Non'}")
        print(f"       Critique    : \"{s_hint.get('critique')}\"")
        print("   -----------------------------------")


        raw_exo = s_exo.get('note_totale', 0)
        score_exo_20 = (raw_exo / 15) * 20
        
        # B. Conversion de la correction (Base 10 -> Base 20)
        raw_corr = s_corr.get('score_total', 0)
        score_corr_20 = (raw_corr / 10) * 20
        
        # C. Conversion de l'indice (Base 10 -> Base 20)
        raw_hint = s_hint.get('score_total', 0)
        score_hint_20 = (raw_hint / 10) * 20

        # D. Moyenne Pondérée
        moyenne_finale = (score_exo_20 * POIDS_EXO) + \
                         (score_corr_20 * POIDS_CORR) + \
                         (score_hint_20 * POIDS_INDICE)
        
        # E. Vérification Seuil
        is_success = moyenne_finale >= SEUIL_SUCCES
        if is_success: success_count += 1
        
        print(f"\n>>> NOTE FINALE PONDÉRÉE : {moyenne_finale:.2f}/20")
        print(f">>> STATUT : {'SUCCÈS' if is_success else 'ÉCHEC'} (Seuil : {SEUIL_SUCCES}/20)")

    
        # Ajout aux résultats pour le CSV
        results.append({
            "id": i+1,
            "topic": topic,
            # Exo
            "EXO_Total": s_exo.get('note_totale'),
            "EXO_Faisa": s_exo.get('faisabilite'),
            "EXO_Niveau": s_exo.get('niveau'),
            "EXO_Clarte": s_exo.get('clarte'),
            "EXO_Avis": s_exo.get('critique'),
            # Corr
            "CORR_Total": s_corr.get('score_total'),
            "CORR_Exact": s_corr.get('exactitude'),
            "CORR_Peda": s_corr.get('pedagogie'),
            "CORR_Avis": s_corr.get('critique'),
            # Hint
            "HINT_Total": s_hint.get('score_total'),
            "HINT_Spoiler": s_hint.get('is_spoiler'),
            "HINT_Avis": s_hint.get('critique'),
            # Data
            "student_msg": student_msg,
            "full_exo": exo_text[:500], # On garde un bon bout pour relire si besoin

            "NOTE_FINALE": moyenne_finale,
            "STATUT": "SUCCÈS" if is_success else "ÉCHEC"
        })

    # Sauvegarde CSV
    filename = f"rapport_complet_{datetime.now().strftime('%H%M%S')}.csv"
    filepath = os.path.join(current_dir, filename)
    
    if results:
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=results[0].keys())
            writer.writeheader()
            writer.writerows(results)
        print(f"\nRapport sauvegardé : {filename}")
    else:
        print("\n Aucun résultat.")

if __name__ == "__main__":
    run_benchmark(nb_iter=9)