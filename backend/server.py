import sys
import os
import yaml
import asyncio
from flask import Flask, request, jsonify
from flask_cors import CORS
import lmstudio as lms

current_dir = os.path.dirname(os.path.abspath(__file__))
agents_path = os.path.normpath(os.path.join(current_dir, '..', 'src', 'agents'))
sys.path.append(agents_path)

from orchestrator import Orchestrator
from memory import Memory
from models import User

app = Flask(__name__)
CORS(app) # Autorise Reflex à parler à Flask

# --- INITIALISATION GLOBALE ---
config_path = os.path.join(agents_path, 'conf.yaml')
db_path = os.path.join(agents_path, 'users.db')

print(f"Chargement de la configuration : {config_path}")
with open(config_path, 'r') as f:
    config = yaml.safe_load(f)

print("Connexion à LM Studio...")
model_name = config.get('model', {}).get('name', "mistralai/ministral-3-3b") #

# On tente d'initialiser le modèle
try:
    model = lms.llm(model_name)
except Exception as e:
    print(f"⚠️ Erreur : LM Studio non détecté. Assurez-vous que le serveur local LM Studio est ON. Erreur : {e}")
    model = None

db = Memory(db_path) #

# Création d'un utilisateur par défaut
default_user = User(
    id=1,
    username="Alice",
    level="MP",
    weaknesses={}
)

# On crée une instance de l'orchestrateur
# Note : Dans une version multi-utilisateur, on en créerait un par session
orchestrator = Orchestrator(default_user, db, model, config)

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.json
    user_message = data.get('message', '')
    specialite = data.get('specialite', 'MP')
    username = data.get('username', 'Alice')
    mode_reflexion = data.get('mode_reflexion', False)

    # Mise à jour de la spécialité de l'utilisateur
    orchestrator.user.level = specialite
    orchestrator.user.username = username
    
    # Override reflexion mode in config
    if 'reflexion' not in config:
        config['reflexion'] = {}
    config['reflexion']['enabled'] = mode_reflexion

    # Construction du message final (on peut injecter le mode réflexion ici)
    final_message = user_message
    # if mode_reflexion:
    #     final_message = f"(Instruction : Réfléchis étape par étape) {user_message}"

    print(f"📩 Reçu du front : {user_message}")

    try:
        if model is None:
            return jsonify({"response": "Le serveur LM Studio n'est pas lancé. Impossible de répondre."})

        # On utilise l'orchestrateur pour générer la réponse
        response_text = orchestrator.handle_message(final_message)
        
        return jsonify({"response": response_text})

    except Exception as e:
        print(f"❌ Erreur Orchestrator : {str(e)}")
        return jsonify({"response": f"Une erreur est survenue : {str(e)}"}), 500

if __name__ == '__main__':
    print("🚀 Serveur Backend GLUE lancé sur http://localhost:8000")
    app.run(host='0.0.0.0', port=8000, debug=True)