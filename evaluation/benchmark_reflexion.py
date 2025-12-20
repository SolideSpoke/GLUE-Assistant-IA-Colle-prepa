import sys
import os
import copy
import yaml
import pandas as pd
from datetime import datetime

# --- CONFIGURATION DES CHEMINS (CRITIQUE) ---
# On récupère le chemin absolu du dossier courant
current_dir = os.path.dirname(os.path.abspath(__file__))


sys.path.append(os.path.abspath(os.path.join(current_dir, '..', 'src')))

sys.path.append(os.path.abspath(os.path.join(current_dir, '..', 'src', 'agents')))  


# --- IMPORTS ---
from models import User
from memory import Memory
from judge import JudgeAgent
from orchestrator import Orchestrator
from utils.cost_tracker import CostTracker
from llm_client import LMStudioClient, TrackedLLM


possible_paths = [
    os.path.join(current_dir, 'src', 'agents', 'conf.yaml'),
    os.path.join(current_dir, 'conf.yaml'),
    'src/agents/conf.yaml'
]
config_path = next((p for p in possible_paths if os.path.exists(p)), None)

if config_path:
    with open(config_path, 'r') as f:
        GLOBAL_CONFIG = yaml.safe_load(f)
else:
    # Config par défaut si fichier non trouvé
    GLOBAL_CONFIG = {'model': {'name': 'mistralai/ministral-3-3b'}}

MODEL_AGENT_ID = GLOBAL_CONFIG.get('model', {}).get('name', "mistralai/ministral-3-3b")
# Tu peux changer le modèle du juge ici si besoin
MODEL_JUGE_ID = "qwen2.5-7b-instruct" 

def run_benchmark(nb_iter=1, JUDGE_ONLY=False, CTXT_WINDOW=3, REFLEXION=False):
    # 1. SCENARIO ID
    mode_str = "AVEC_REFLEXION" if REFLEXION else "SANS_REFLEXION"
    scenario_id = f"bench_{mode_str}_{datetime.now().strftime('%H%M%S')}"
    CostTracker.set_scenario_id(scenario_id)
    
    print(f"\n" + "="*60)
    print(f"  DÉMARRAGE BENCHMARK : {mode_str}")
    print(f"   ID: {scenario_id}")
    print(f"   Reflexion: {REFLEXION} | Context: {CTXT_WINDOW} | Iterations: {nb_iter}")
    print("="*60)
    
    try:
        # 2. CLIENTS TRACKÉS
        # Juge
        raw_juge = LMStudioClient(model_name=MODEL_JUGE_ID)
        model_juge = TrackedLLM(raw_juge, agent_name="Juge_System")
        
        # Agent
        raw_agent = LMStudioClient(model_name=MODEL_AGENT_ID)
        model_agent = TrackedLLM(raw_agent, agent_name="Orchestrator_System")
        
    except Exception as e:
        print(f" Erreur connexion LLM: {e}")
        return

    # 3. ENVIRONNEMENT
    user = User(id=999, username="Tester", level="MP", weaknesses={})
    memory = Memory(':memory:')
    judge = JudgeAgent(model_juge)
    
    results = []
    scenarios = [
        ("Mathématiques", "Algèbre Linéaire"),
        ("Mathématiques", "Analyse Réelle"),
        ("Mathématiques", "Probabilités")
    ]

    # --- BOUCLE PRINCIPALE ---
    for i in range(nb_iter):
        subj, topic = scenarios[i % len(scenarios)]
        print(f"\n Exercice {i+1}/{nb_iter} : {topic}")
        
        # Config dynamique
        run_config = copy.deepcopy(GLOBAL_CONFIG)
        if 'correction' not in run_config: run_config['correction'] = {}
        run_config['correction']['judge_only'] = JUDGE_ONLY
        if 'create_prompt' not in run_config: run_config['create_prompt'] = {}
        run_config['create_prompt']['exercices_ctxt_window'] = CTXT_WINDOW
        
        orchestrator = Orchestrator(user, memory, model_agent, config=run_config)

        try:
            # 1. Création (C'est ici que la RÉFLEXION joue)
            print(f"   Generating prompt (Reflexion={REFLEXION})...")
            orchestrator.handle_message(
                f"Crée un exercice de {subj} sur {topic}", 
                reflexion_mode=REFLEXION 
            )
            
            if not orchestrator.current_exercise:
                print("    Echec création")
                continue
                
            exo_text = orchestrator.current_exercise['enonce']
            
            # 2. Simulation & Correction (Workflow standard)
            # On le fait pour avoir une cohérence complète, 
            # mais pour le tableau "Reflexion", c'est surtout la création qui compte.
            print("   Simulating student & Correcting...")
            student_msg = judge.simulate_student(exo_text)
            orchestrator.handle_message(student_msg)
            
            # 3. Notation (Cohérence)
            print("   Judging coherence...")
            s_exo = judge.evaluate_exercise(exo_text, subj, topic)
            
            # Note sur 20
            raw_exo = s_exo.get('note_totale', 0)
            score_exo_20 = (raw_exo / 15) * 20
            
            print(f"    Note Cohérence: {score_exo_20:.2f}/20")
            
            results.append({
                "Note": score_exo_20,
                "Topic": topic
            })

        except Exception as e:
            print(f"    Erreur iter {i}: {e}")

    # --- ANALYSE FINALE (POUR TON TABLEAU) ---
    print("\n" + "="*60)
    print("📊 ANALYSE DES RÉSULTATS")
    print("="*60)
    
    # Lecture des coûts depuis le CSV généré
    csv_path = CostTracker().csv_path
    if os.path.exists(csv_path) and results:
        df = pd.read_csv(csv_path)
        # On filtre sur NOTRE scenario_id
        df_run = df[df['scenario_id'] == scenario_id]
        
        # Calculs
        total_tokens = df_run['total_tokens'].sum()
        avg_tokens = total_tokens / len(results) # Moyenne par exercice
        
        avg_latency_ms = df_run['latency_ms'].mean()
        avg_latency_s = avg_latency_ms / 1000.0
        
        avg_note = sum(r['Note'] for r in results) / len(results)
        
        print(f"Configuration : {'Avec réflexion' if REFLEXION else 'Sans réflexion'}")
        print("-" * 40)
        print(f"Tokens moyens : {avg_tokens:.0f}")
        print(f"Latence (s)   : {avg_latency_s:.2f}")
        print(f"Cohérence     : {avg_note:.2f}/20")
        print("-" * 40)
        
        # Format CSV pour copier-coller facile
        print("\nLigne pour ton rapport (CSV format):")
        print(f"{'Avec' if REFLEXION else 'Sans'} réflexion,{avg_tokens:.0f},{avg_latency_s:.2f},{avg_note:.2f}")

    else:
        print("Pas de résultats ou fichier de logs introuvable.")

if __name__ == "__main__":
    # 1. Lance d'abord SANS réflexion
    run_benchmark(nb_iter=3, REFLEXION=False)
    
    # 2. Lance ensuite AVEC réflexion
    run_benchmark(nb_iter=3, REFLEXION=True)