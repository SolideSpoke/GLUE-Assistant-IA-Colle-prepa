import sys
import os
import copy
import yaml
import pandas as pd
from datetime import datetime

# --- CONFIGURATION DES CHEMINS ---
current_dir = os.path.dirname(os.path.abspath(__file__))
# On remonte d'un cran pour atteindre la racine du projet, puis src
project_root = os.path.abspath(os.path.join(current_dir, '..'))
sys.path.append(os.path.join(project_root, 'src'))
sys.path.append(os.path.join(project_root, 'src', 'agents'))

# --- IMPORTS ---
try:
    from models import User
    from memory import Memory
    from judge import JudgeAgent
    from orchestrator import Orchestrator
    from utils.cost_tracker import CostTracker
    from llm_client import LMStudioClient, TrackedLLM
except ImportError as e:
    print(f" Erreur d'import : {e}")
    print(f"   PYTHONPATH actuel : {sys.path}")
    sys.exit(1)

# --- CHARGEMENT CONFIG ---
possible_paths = [
    os.path.join(project_root, 'src', 'agents', 'conf.yaml'),
    os.path.join(current_dir, 'conf.yaml'),
    'src/agents/conf.yaml'
]
config_path = next((p for p in possible_paths if os.path.exists(p)), None)
if config_path:
    with open(config_path, 'r') as f:
        GLOBAL_CONFIG = yaml.safe_load(f)
else:
    GLOBAL_CONFIG = {'model': {'name': 'mistralai/ministral-3-3b'}}

MODEL_AGENT_ID = GLOBAL_CONFIG.get('model', {}).get('name', "mistralai/ministral-3-3b")
MODEL_JUGE_ID = "qwen2.5-7b-instruct"

def run_memory_benchmark(nb_iter=3):
    print(f"\n" + "="*60)
    print(f"🧠 DÉMARRAGE BENCHMARK MÉMOIRE (RAG)")
    print(f"   On compare : Sans Contexte (0) vs Avec Contexte (3)")
    print("="*60)

    # 1. SETUP CLIENTS
    try:
        raw_client = LMStudioClient(model_name=MODEL_AGENT_ID)
        model_agent = TrackedLLM(raw_client, agent_name="Orchestrator")
        
        raw_juge = LMStudioClient(model_name=MODEL_JUGE_ID)
        model_juge = TrackedLLM(raw_juge, agent_name="Juge")
        
    except Exception as e:
        print(f" Erreur connexion LLM: {e}")
        return

    # 2. SETUP ENVIRONNEMENT
    # CORRECTION ICI : Structure imbriquée conforme à models.py
    user = User(
        id=777, 
        username="MemTester", 
        level="MP", 
        weaknesses={"Mathématiques": {"Algèbre": ["Matrices mal conditionnées"]}}
    )
    
    memory = Memory(':memory:') 
    judge = JudgeAgent(model_juge)

    # --- PHASE 0 : WARMUP ---
    print("\n PHASE 1 : WARMUP (Peuplement de la mémoire)...")
    
    warmup_topics = ["Matrices", "Déterminants"]
    warmup_config = copy.deepcopy(GLOBAL_CONFIG)
    warmup_config['create_prompt'] = {'exercices_ctxt_window': 0}
    
    orch_warmup = Orchestrator(user, memory, model_agent, config=warmup_config)
    
    for topic in warmup_topics:
        print(f"   -> Génération {topic}...")
        try:
            orch_warmup.handle_message(f"Crée un exercice sur {topic}")
        except Exception as e:
            print(f"      (Ignoré) {e}")

    print("   Mémoire peuplée.")

    # --- PHASE 2 : LE DUEL ---
    scenarios_test = ["Diagonalisation", "Applications Linéaires", "Polynômes"]
    results = []

    for mode in ["SANS_MEMOIRE", "AVEC_MEMOIRE"]:
        ctxt_size = 0 if mode == "SANS_MEMOIRE" else 6
        scenario_id = f"bench_mem_{mode}_{datetime.now().strftime('%H%M%S')}"
        CostTracker.set_scenario_id(scenario_id)
        
        print(f"\n🔹 TEST {mode} (Context Window = {ctxt_size})")
        
        run_config = copy.deepcopy(GLOBAL_CONFIG)
        if 'create_prompt' not in run_config: run_config['create_prompt'] = {}
        run_config['create_prompt']['exercices_ctxt_window'] = ctxt_size
        
        orchestrator = Orchestrator(user, memory, model_agent, config=run_config)
        
        current_scores = []
        
        for topic in scenarios_test[:nb_iter]:
            print(f"   Topic: {topic}")
            try:
                # Génération
                orchestrator.handle_message(f"Crée un exercice difficile sur {topic}")
                if not orchestrator.current_exercise: continue
                
                exo_text = orchestrator.current_exercise['enonce']
                
                # Évaluation
                s_exo = judge.evaluate_exercise(exo_text, "Algèbre", topic)
                note_raw = s_exo.get('note_totale', 0)
                # Normalisation sur 20 (souvent la note est sur 15 ou 20 selon le prompt)
                # On assume ici que le juge renvoie une note sur 15 (comme dans tes prompts habituels)
                note_20 = (note_raw / 15) * 20 if note_raw <= 15 else note_raw
                # Petit clamp pour éviter les notes > 20 si le juge s'emballe
                note_20 = min(note_20, 20)
                
                current_scores.append(note_20)
                print(f"     -> Note Pertinence: {note_20:.2f}/20")
                
            except Exception as e:
                print(f"     -> Erreur: {e}")

        # Calculs Moyennes
        if os.path.exists(CostTracker().csv_path):
            df = pd.read_csv(CostTracker().csv_path)
            df_run = df[df['scenario_id'] == scenario_id]
            total_tokens = df_run['total_tokens'].sum()
            avg_tokens = total_tokens / len(scenarios_test[:nb_iter]) if len(scenarios_test[:nb_iter]) > 0 else 0
        else:
            avg_tokens = 0
            
        avg_note = sum(current_scores) / len(current_scores) if current_scores else 0
        
        results.append({
            "Mode": "Sans mémoire" if ctxt_size == 0 else "Avec mémoire",
            "Pertinence": avg_note,
            "Tokens": avg_tokens
        })

    # --- TABLEAU FINAL ---
    print("\n" + "="*60)
    print(" RÉSULTATS POUR LE TABLEAU 2 (MÉMOIRE)")
    print("="*60)
    print(f"{'Métrique':<25} | {'Sans mémoire':<15} | {'Avec mémoire':<15}")
    print("-" * 60)
    
    try:
        row_sans = next(r for r in results if r["Mode"] == "Sans mémoire")
        row_avec = next(r for r in results if r["Mode"] == "Avec mémoire")
        
        print(f"{'Pertinence des exercices':<25} | {row_sans['Pertinence']:<15.2f} | {row_avec['Pertinence']:<15.2f}")
        print(f"{'Tokens par session':<25} | {row_sans['Tokens']:<15.0f} | {row_avec['Tokens']:<15.0f}")
    except StopIteration:
        print("Erreur : Impossible de récupérer les deux modes.")
    print("-" * 60)

if __name__ == "__main__":
    run_memory_benchmark(nb_iter=3)