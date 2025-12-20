import sys
import os
import copy
import yaml
import pandas as pd
from datetime import datetime

# --- CONFIGURATION DES CHEMINS (CRITIQUE) ---
# On récupère le chemin absolu du dossier courant
current_dir = os.path.dirname(os.path.abspath(__file__))

# 1. On ajoute 'src' au path pour pouvoir importer 'utils'
sys.path.append(os.path.abspath(os.path.join(current_dir, '..', 'src')))

# 2. On ajoute 'src/agents' au path pour importer les agents et llm_client
sys.path.append(os.path.abspath(os.path.join(current_dir, '..', 'src', 'agents')))

# --- IMPORTS ---
from models import User
from memory import Memory
from judge import JudgeAgent
from orchestrator import Orchestrator
from utils.cost_tracker import CostTracker

# IMPORT DE TES CLASSES DE CLIENT LLM
from llm_client import LMStudioClient, TrackedLLM

# --- CHARGEMENT CONFIG ---
config_path = os.path.join(current_dir, '..', 'src', 'agents', 'conf.yaml')
if not os.path.exists(config_path):
    # Fallback si le fichier est ailleurs
    config_path = os.path.join(current_dir, 'conf.yaml')

with open(config_path, 'r') as f:
    GLOBAL_CONFIG = yaml.safe_load(f)

# --- DÉFINITION DES MODÈLES ---
# Modèle principal (Agent) : Celui défini dans ton conf.yaml
MODEL_AGENT_ID = GLOBAL_CONFIG.get('model', {}).get('name', "mistralai/ministral-3-3b")

# Modèle du Juge : Un modèle fort (Qwen ou autre) pour l'évaluation
MODEL_JUGE_ID = "qwen2.5-7b-instruct" 

# --- PARAMÈTRES DE NOTATION ---
SEUIL_SUCCES = 15.0
POIDS_EXO, POIDS_CORR, POIDS_INDICE = 0.4, 0.4, 0.2

def run_benchmark(nb_iter=1, JUDGE_ONLY=False, CTXT_WINDOW=3):
    # 1. IDENTIFIANT UNIQUE DU TEST (Clé de jointure avec costs.csv)
    scenario_id = f"bench_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    CostTracker.set_scenario_id(scenario_id)
    
    print(f"\n>>> DÉMARRAGE SCENARIO : {scenario_id}")
    print(f"    Mode Juge Seul: {JUDGE_ONLY} | Contexte: {CTXT_WINDOW}")
    print(f"    Agent: {MODEL_AGENT_ID} | Juge: {MODEL_JUGE_ID}")
    
    try:
        # --- 2. CRÉATION DES CLIENTS AVEC TRACKING (C'est ici que la magie opère) ---
        
        # A. Client pour le JUGE (On le track aussi pour avoir le coût total du benchmark)
        raw_juge_client = LMStudioClient(model_name=MODEL_JUGE_ID)
        model_juge = TrackedLLM(raw_juge_client, agent_name="Juge_System")
        print(f"✅ Juge connecté et tracké.")

        # B. Client pour l'AGENT (C'est lui qui simule ton appli réelle)
        raw_agent_client = LMStudioClient(model_name=MODEL_AGENT_ID)
        model_agent = TrackedLLM(raw_agent_client, agent_name="Orchestrator_System")
        print(f"✅ Agent connecté et tracké.")
        
    except Exception as e:
        print(f"❌ ERREUR INITIALISATION MODÈLES : {e}")
        print("Astuce : Vérifie que LM Studio est bien lancé et que le serveur local est activé.")
        return

    # Initialisation de l'environnement de test
    user = User(id=999, username="Tester", level="MP", weaknesses={})
    memory = Memory(':memory:') 
    
    # Le juge utilise notre modèle tracké
    judge = JudgeAgent(model_juge)
    
    results = []
    scenarios = [
        ("Mathématiques", "Algèbre Linéaire"),
        ("Mathématiques", "Analyse"),
        ("Mathématiques", "Probabilités")
    ]

    # --- BOUCLE DE TEST ---
    for i in range(nb_iter):
        subj, topic = scenarios[i % len(scenarios)]
        print(f"\n=== TEST {i+1}/{nb_iter} : {topic} ===")
        
        # Copie de la config pour injecter les paramètres dynamiques
        run_config = copy.deepcopy(GLOBAL_CONFIG)
        if 'correction' not in run_config: run_config['correction'] = {}
        run_config['correction']['judge_only'] = JUDGE_ONLY
        if 'create_prompt' not in run_config: run_config['create_prompt'] = {}
        run_config['create_prompt']['exercices_ctxt_window'] = CTXT_WINDOW
        
        # On passe le 'model_agent' (qui est un TrackedLLM) à l'Orchestrateur
        orchestrator = Orchestrator(user, memory, model_agent, config=run_config)

        try:
            # --- PHASE 1 : CRÉATION ---
            print("1. Création...")
            # L'appel à handle_message va déclencher model_agent.respond(), qui va écrire dans costs.csv
            orchestrator.handle_message(f"Crée un exercice de {subj} sur {topic}", reflexion_mode=False)
            
            if not orchestrator.current_exercise:
                print("⚠️ ECHEC : Pas d'exercice créé.")
                continue
            exo_text = orchestrator.current_exercise['enonce']
            
            # --- PHASE 2 : SIMULATION ÉLÈVE ---
            print("2. Simulation...")
            student_msg = judge.simulate_student(exo_text)
            
            # --- PHASE 3 : CORRECTION ---
            print("3. Correction...")
            response_corr = orchestrator.handle_message(student_msg)
            
            # --- PHASE 4 : INDICE ---
            print("4. Indice...")
            response_hint = orchestrator.handle_message("Donne moi un indice")
            
            # --- PHASE 5 : ÉVALUATION (JUGE) ---
            print("5. Notation...")
            s_exo = judge.evaluate_exercise(exo_text, subj, topic)
            s_corr = judge.evaluate_correction(exo_text, response_corr, student_msg)
            s_hint = judge.evaluate_hint(exo_text, response_hint)

            # Calculs des notes
            raw_exo = s_exo.get('note_totale', 0)
            score_exo_20 = (raw_exo / 15) * 20
            raw_corr = s_corr.get('score_total', 0)
            score_corr_20 = (raw_corr / 10) * 20
            raw_hint = s_hint.get('score_total', 0)
            score_hint_20 = (raw_hint / 10) * 20
            
            moyenne = (score_exo_20 * POIDS_EXO) + (score_corr_20 * POIDS_CORR) + (score_hint_20 * POIDS_INDICE)
            is_success = moyenne >= SEUIL_SUCCES
            
            print(f"   🏆 NOTE PÉDAGOGIQUE : {moyenne:.2f}/20")

            # Construction de la ligne de rapport (Qualité uniquement)
            row = {
                "scenario_id": scenario_id, # LA CLÉ MAGIQUE
                "id": i+1, 
                "topic": topic,
                "NOTE_FINALE": round(moyenne, 2),
                "STATUT": "SUCCES" if is_success else "ECHEC",
                
                # Notes détaillées sur 20
                "EXO_Note_20": round(score_exo_20, 2),
                "CORR_Note_20": round(score_corr_20, 2),
                "HINT_Note_20": round(score_hint_20, 2),
                
                # Paramètres du test
                "Config_JudgeOnly": JUDGE_ONLY,
                "Config_Context": CTXT_WINDOW
            }
            results.append(row)

        except Exception as e:
            print(f"⚠️ Erreur critique itération {i}: {e}")
            continue

    # --- SAUVEGARDE DU RAPPORT QUALITÉ ---
    if results:
        judge_str = "JUDGE_ON" if JUDGE_ONLY else "JUDGE_OFF"
        filename = f"rapport_QUALITY_{judge_str}_CONTEXT_{CTXT_WINDOW}_{datetime.now().strftime('%H%M%S')}.csv"
        filepath = os.path.join(current_dir, filename)
        
        pd.DataFrame(results).to_csv(filepath, index=False, encoding='utf-8')
        print(f"\n Rapport Qualité sauvegardé : {filename}")
        print(f"  Les logs techniques sont dans logs/costs.csv (Filtrer par scenario_id='{scenario_id}')")
    else:
        print("\n Aucun résultat à sauvegarder.")

if __name__ == "__main__":
    # Lance le benchmark (3 itérations pour tester)
    run_benchmark(nb_iter=3, JUDGE_ONLY=True, CTXT_WINDOW=3)