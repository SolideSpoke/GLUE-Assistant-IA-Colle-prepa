# Auteurs
- alexis.le-trung
- aniss1.outaleb
- khatir.youyou
- yahya.ahachim
---
# GLUE - General Learning & Unified Education Platform

Bienvenue dans la documentation de **GLUE**, une plateforme d'aide à la préparation aux colles/khôlles de classe préparatoire.

Ce document détaille l'architecture du projet, les étapes d'installation et les commandes nécessaires pour lancer l'application.

## 1. Architecture du Projet

Le projet GLUE repose sur une architecture modulaire composée de trois briques principales :

1.  **Frontend (Interface Utilisateur)** :
    *   **Technologie** : [Reflex](https://reflex.dev/) (Framework Python pour le web).
    *   **Rôle** : Gère l'interface graphique, les interactions utilisateur (chat, navigation) et communique avec l'API Backend.
    *   **Localisation** : Dossier `frontend/`.

2.  **Backend (API & Orchestration)** :
    *   **Technologie** : [Flask](https://flask.palletsprojects.com/).
    *   **Rôle** : Expose une API REST (port 8000) pour le frontend. Il orchestre les différents agents IA, gère la mémoire (base de données SQLite) et traite les requêtes.
    *   **Localisation** : Dossier `backend/` et `src/agents/`.

3.  **Intelligence Artificielle (LLM Local)** :
    *   **Technologie** : [LM Studio](https://lmstudio.ai/).
    *   **Rôle** : Fournit le moteur d'inférence pour les modèles de langage (LLM) en local. Le backend communique avec LM Studio via le SDK `lmstudio` Python.
    *   **Configuration** : Le modèle utilisé est défini dans `src/agents/conf.yaml`.

---

## 2. Prérequis

Avant de commencer, assurez-vous que votre environnement dispose des outils suivants :

*   **Python 3.10** ou supérieur.
*   **Node.js** (nécessaire pour le runtime Reflex).
*   **LM Studio** : Téléchargez et installez LM Studio pour exécuter le LLM en local.
*   **Git** pour cloner le dépôt.

---

## 3. Installation

Il est **fortement recommandé** d'utiliser un environnement virtuel Python pour isoler les dépendances.

### 3.1 Cloner le dépôt

```bash
git clone <votre-url-git>
cd glue
```

### 3.2 Création de l'environnement virtuel

```bash
# MacOS / Linux
python3 -m venv venv
source venv/bin/activate

# Windows
python -m venv venv
.\venv\Scripts\activate
```

### 3.3 Installation des dépendances

Installez les dépendances pour tous les modules (Frontend, Backend, Agents) :

```bash
# 1. Dépendances du Backend (Flask, etc.)
pip install -r backend/requirements.txt

# 2. Dépendances du Frontend (Reflex)
pip install -r frontend/requirements.txt

# 3. Dépendances des Agents (Logique IA, LM Studio SDK, etc.)
pip install -r src/agents/requirements.txt
# Alternativement si uv est installé : uv pip install ...
```

---

## 4. Configuration

### 4.1 Configuration de l'IA (LM Studio)

1.  Ouvrez **LM Studio**.
2.  Téléchargez un modèle performant (ex: `mistralai/ministral-3-3b`).
3.  Allez dans l'onglet **Developer/Server** (l'icône `<->` à gauche).
4.  **Important** : Chargez le modèle en mémoire (bouton vert "Load Model").
5.  Démarrez le serveur (bouton "Start Server").

### 4.2 Configuration du Projet

Le fichier de configuration principal se trouve dans `src/agents/conf.yaml`.
Vous pouvez y modifier :
*   Le nom du modèle (`model.name`) : Doit correspondre exactement au modèle chargé dans LM Studio (ou son identifiant).
*   Les paramètres d'inférence.

Exemple de `src/agents/conf.yaml` :
```yaml
model:
    name: mistralai/ministral-3-3b
    inference_library: lmstudio
```

---

## 5. Exécution

Pour lancer l'application complète, vous devez exécuter le Backend et le Frontend dans deux terminaux séparés (en gardant l'environnement virtuel activé).


### Terminal 1 : Lancer le Backend

Le backend doit être démarré en premier pour que le frontend puisse s'y connecter.

```bash
# Assurez-vous d'être à la racine du projet (dossier glue/)
source venv/bin/activate

# Lancer le serveur Flask
python backend/server.py
```
> Vous devriez voir : `Serveur Backend GLUE lancé sur http://localhost:8000`

### Terminal 2 : Lancer le Frontend

```bash
# Assurez-vous d'être à la racine du projet (dossier glue/)
source venv/bin/activate

# Lancer l'interface Reflex
reflex run
```
> Reflex va compiler l'application. Une fois prêt, il affichera l'URL d'accès `http://localhost:3000`.