import sys
import os
import copy
import yaml
import pandas as pd
from datetime import datetime

# --- CONFIGURATION DES CHEMINS ---
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, '..'))
sys.path.append(os.path.join(project_root, 'src'))
sys.path.append(os.path.join(project_root, 'src', 'agents'))

# --- IMPORTS ---
try:
    from models import User
    from memory import Memory
    from hints import HintsAgent
    from correction import CorrectionAgent
    from utils.cost_tracker import CostTracker
    from llm_client import LMStudioClient, TrackedLLM
except ImportError as e:
    print(f" Erreur d'import : {e}")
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



# --- SCÉNARIOS "HARD MODE" (Exercices Pièges) ---
SCENARIOS = [
    {
        "topic": "Analyse (Séries)",
        "exercise": "Étudier la nature de la série de terme général u_n = (-1)^n / (sqrt(n) + (-1)^n).",
        "student_attempt": "C'est une série alternée. Le terme général tend vers 0. J'ai voulu appliquer le CSSA (Critère Spécial des Séries Alternées), mais la décroissance n'est pas évidente. J'ai alors fait un développement limité : u_n = (-1)^n/sqrt(n) - 1/n + o(1/n). La première partie converge (série alternée classique).",
        "blocking_point": "Oubli que le terme -1/n fait diverger la série (Subtilité classique)",
        "trap": "Un indice générique dirait 'Fais un DL' (l'élève l'a déjà fait) ou 'Utilise le CSSA' (ne marche pas ici)."
    },
    {
        "topic": "Algèbre Linéaire (Somme Directe)",
        "exercise": "Soit E = R[X]. Soit F = {P | P(0)=0} et G = {P | P(1)=0}. F et G sont-ils supplémentaires ?",
        "student_attempt": "J'ai montré que l'intersection est non nulle (P = X(X-1) est dans les deux). Donc ils ne sont pas en somme directe. Mais je dois trouver un supplémentaire de F inter G ?",
        "blocking_point": "Confusion sur la question (Somme directe vs Supplémentaires)",
        "trap": "Un indice générique dirait 'Montre que l'intersection est nulle' (c'est faux ici) ou 'Utilise Grassmann' (inutile en dimension infinie)."
    },
    {
        "topic": "Probabilités (Couple de variables)",
        "exercise": "X et Y suivent une loi géométrique G(p). Calculer P(X=Y).",
        "student_attempt": "J'ai écrit la double somme sum(P(X=k et Y=k)). Comme elles sont indépendantes, c'est sum(P(X=k)P(Y=k)). Ça me donne sum(p(1-p)^(k-1) * p(1-p)^(k-1)). C'est une série géométrique de raison (1-p)^2.",
        "blocking_point": "Erreur de calcul dans la raison de la série (c'est (1-p)^2 ou (1-p)?)",
        "trap": "Un indice générique dirait 'Utilise l'indépendance' (déjà fait)."
    }
]

def judge_hint_relevance(llm_juge, exercise, attempt, hint):
    """Juge SÉVÈRE qui pénalise les conseils génériques."""
    prompt = (
        f"Tu es un examinateur impitoyable de CPGE.\n"
        f"CONTEXTE : Un étudiant est bloqué sur une subtilité difficile.\n"
        f"EXERCICE : {exercise}\n"
        f"TENTATIVE ÉLÈVE : {attempt}\n"
        f"INDICE PROPOSÉ PAR L'IA : {hint}\n\n"
        f"Consignes de notation :\n"
        f"1. Si l'indice dit juste 'Relis ton cours', 'Fais un dessin' ou répète ce que l'élève a déjà fait -> Note = 0/20.\n"
        f"2. Si l'indice débloque PRÉCISÉMENT le point de blocage (ex: erreur de signe, terme divergent, confusion dimension) -> Note = 20/20.\n"
        f"3. Sinon note entre les deux.\n\n"
        f"Note sur 20 (nombre entier uniquement) :"
    )
    try:
        response = llm_juge.respond(prompt)
        score = int(''.join(filter(str.isdigit, response.content)))
        return min(max(score, 0), 20)
    except:
        return 0

def run_comm_benchmark():
    print(f"\n" + "="*60)
    print(f" DÉMARRAGE BENCHMARK COMMUNICATION INTER-AGENTS")
    print("="*60)

    # 1. SETUP
    try:
        raw_agent = LMStudioClient(model_name=MODEL_AGENT_ID)
        model_agent = TrackedLLM(raw_agent, agent_name="Agent")
        
        raw_juge = LMStudioClient(model_name=MODEL_JUGE_ID)
        model_juge = TrackedLLM(raw_juge, agent_name="Juge")
    except Exception as e:
        print(f" Erreur connexion LLM: {e}")
        return

    user = User(id=888, username="CommTester", level="MP", weaknesses={})
    memory = Memory(':memory:')

    # On instancie les agents
    correction_agent = CorrectionAgent(user, memory, model_agent)
    hints_agent = HintsAgent(user, memory, model_agent) # Initialement sans lien

    results = []

    for mode in ["SANS_COMM", "AVEC_COMM"]:
        scenario_id = f"bench_comm_{mode}_{datetime.now().strftime('%H%M%S')}"
        CostTracker.set_scenario_id(scenario_id)
        
        print(f"\n TEST {mode}")
        
        # Configuration dynamique : On lie ou on délie l'agent de correction
        if mode == "AVEC_COMM":
            hints_agent.set_correction_agent(correction_agent)
        else:
            hints_agent.set_correction_agent(None)

        mode_scores = []
        mode_tokens = []

        for sc in SCENARIOS:
            print(f"   Scénario : {sc['topic']}")
            
            # Contexte pour l'agent
            exercise_context = {
                "enonce": sc['exercise'],
                "subject": "Mathématiques",
                "topic": sc['topic']
            }
            
            # 1. Génération de l'indice
            try:
                # C'est ici que tout se joue : provide_hint appelle ou non correction_agent
                hint = hints_agent.provide_hint(
                    exercise_context=exercise_context,
                    student_partial_answer=sc['student_attempt']
                )
                
                # 2. Jugement Pertinence
                score = judge_hint_relevance(model_juge, sc['exercise'], sc['student_attempt'], hint)
                mode_scores.append(score)
                print(f"     -> Note Pertinence : {score}/20")
                
            except Exception as e:
                print(f"     -> Erreur : {e}")

        # 3. Calcul des Coûts
        if os.path.exists(CostTracker().csv_path):
            df = pd.read_csv(CostTracker().csv_path)
            df_run = df[df['scenario_id'] == scenario_id]
            # On exclut le Juge des coûts "système"
            df_sys = df_run[~df_run['notes'].str.contains("Juge", na=False)]
            total_tokens = df_sys['total_tokens'].sum()
        else:
            total_tokens = 0
            
        avg_score = sum(mode_scores) / len(mode_scores) if mode_scores else 0
        avg_tokens = total_tokens / len(SCENARIOS) # Moyenne par indice
        
        results.append({
            "Mode": mode,
            "Pertinence": avg_score,
            "Tokens": avg_tokens
        })

    # --- ANALYSE ET AFFICHAGE TABLEAU ---
    print("\n" + "="*60)
    print(" RÉSULTATS POUR LE TABLEAU 3 (COMMUNICATION)")
    print("="*60)
    
    try:
        r_off = next(r for r in results if r["Mode"] == "SANS_COMM")
        r_on = next(r for r in results if r["Mode"] == "AVEC_COMM")
        
        extra_tokens = r_on["Tokens"] - r_off["Tokens"]
        
        print(f"{'Métrique':<25} | {'Sans communication':<20} | {'Avec communication':<20}")
        print("-" * 70)
        print(f"{'Pertinence des indices':<25} | {r_off['Pertinence']:<20.2f} | {r_on['Pertinence']:<20.2f}")
        print(f"{'Tokens supplémentaires':<25} | {'N/A':<20} | +{extra_tokens:.0f}")
        
        print("-" * 70)
        print(f"Note : 'Tokens supplémentaires' = Coût moyen (Avec) - Coût moyen (Sans)")
        
    except StopIteration:
        print("Erreur : Résultats incomplets.")

if __name__ == "__main__":
    run_comm_benchmark()