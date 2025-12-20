import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

# ==============================================================================
# 1. CONFIGURATION
# ==============================================================================
FILE_COSTS = "logs/costs.csv" 
FILE_REPORT = "evaluation/rapport_QUALITY_JUDGE_ON_CONTEXT_3_160051.csv" # Mets le bon fichier ici

# ==============================================================================
# 2. CODE D'ANALYSE
# ==============================================================================

def run_analysis():
    print(f">>> CHARGEMENT DES FICHIERS...")
    
    if not os.path.exists(FILE_REPORT):
        print(f"❌ Erreur : Le fichier rapport est introuvable : {FILE_REPORT}")
        return
    
    df_quality = pd.read_csv(FILE_REPORT)
    
    if 'scenario_id' not in df_quality.columns:
        print("❌ Erreur : La colonne 'scenario_id' est absente du rapport qualité.")
        return
        
    target_scenario_id = df_quality['scenario_id'].iloc[0]
    print(f"✅ Rapport chargé. ID Scénario détecté : {target_scenario_id}")

    if not os.path.exists(FILE_COSTS):
        print(f"❌ Erreur : Le fichier costs.csv est introuvable : {FILE_COSTS}")
        return

    df_all_costs = pd.read_csv(FILE_COSTS)
    df_costs = df_all_costs[df_all_costs['scenario_id'] == target_scenario_id].copy()
    
    if df_costs.empty:
        print(f"⚠️ Attention : Aucune donnée technique trouvée pour l'ID {target_scenario_id}.")
        return

    # ==========================================================================
    # 3. CALCULS DES MÉTRIQUES
    # ==========================================================================
    
    # Données brutes
    nb_appels = len(df_costs)
    tokens_totaux = df_costs['total_tokens'].sum()
    latence_moyenne = df_costs['latency_ms'].mean()
    
    # Nombre d'exercices dans ce scénario (pour faire la moyenne)
    nb_exercices = len(df_quality) 
    
    # Calcul de la moyenne par exercice
    tokens_par_exo = tokens_totaux / nb_exercices if nb_exercices > 0 else 0
    
    # Taux de succès
    nb_succes_api = len(df_costs[df_costs['status'] == 'success'])
    taux_succes_api = (nb_succes_api / nb_appels * 100) if nb_appels > 0 else 0
    
    nb_succes_juge = len(df_quality[df_quality['STATUT'] == 'SUCCES'])
    taux_succes_juge = (nb_succes_juge / nb_exercices * 100) if nb_exercices > 0 else 0

    # ==========================================================================
    # 4. AFFICHAGE POUR TON RAPPORT
    # ==========================================================================
    print("\n" + "="*60)
    print(f"📋 STATISTIQUES GLOBALES (Scénario de {nb_exercices} exercices)")
    print("="*60)
    print(f"Nombre total d’appels      : {nb_appels}")
    print(f"Tokens totaux consommés    : {tokens_totaux}")
    print(f"Tokens MOYENS par exercice : {tokens_par_exo:.0f}") # <--- LIGNE AJOUTÉE
    print(f"Latence moyenne (ms)       : {latence_moyenne:.0f}")
    print(f"Taux de succès API (%)     : {taux_succes_api:.2f} %")
    print(f"Taux de succès Judge (%)   : {taux_succes_juge:.2f} %")
    print("="*60)

    # ==========================================================================
    # 5. GRAPHIQUE
    # ==========================================================================
    
    plt.figure(figsize=(10, 6))
    sns.set_style("whitegrid")
    
    ax = sns.barplot(x='notes', y='total_tokens', data=df_costs, palette="viridis", errorbar=None)
    
    for container in ax.containers:
        ax.bar_label(container, fmt='%.0f', padding=3)

    plt.title(f'Consommation Moyenne de Tokens par Agent\n(Scénario: {target_scenario_id})')
    plt.xlabel('Agent')
    plt.ylabel('Moyenne des Tokens par appel')
    
    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    run_analysis()