"""
Test d'intégration avec HuggingFace Inference API.
Teste la création d'exercices avec et sans mode réflexion.

Prérequis:
  - Variable d'environnement HF_API_TOKEN définie
  - conf.yaml configuré avec inference_library: huggingface
"""

import sys
import os
import yaml
from unittest.mock import MagicMock

base_dir = os.path.dirname(__file__)
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, 'agents'))

from agents.memory import Memory
from agents.models import User
from agents.create import CreateAgent
from agents.orchestrator import Orchestrator
from agents.llm_client import build_llm_from_config


def load_config() -> dict:
    """Charge la configuration depuis conf.yaml et override le modèle pour ce test."""
    config_path = os.path.join(base_dir, 'agents', 'conf.yaml')
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    # Override du modèle pour ce test d'intégration
    config['model']['name'] = 'meta-llama/Llama-3.2-1B-Instruct'
    config['model']['inference_library'] = 'huggingface'
    
    return config


def create_test_user() -> User:
    """Crée un utilisateur de test."""
    return User(
        id=1,
        username="TestHuggingFace",
        level="MP",
        weaknesses={"Mathématiques": {"Séries": ["Convergence", "Séries entières"]}}
    )


def test_create_exercise_without_reflexion():
    """
    Test 1: Création d'exercice SANS mode réflexion.
    L'énoncé est généré, mais pas la correction.
    """
    print("\n" + "=" * 60)
    print("TEST 1: Création d'exercice SANS réflexion")
    print("=" * 60)

    config = load_config()
    model = build_llm_from_config(config)
    user = create_test_user()
    memory = MagicMock(spec=Memory)

    orchestrator = Orchestrator(user, memory, model, config)

    # Demande de création d'exercice - message plus explicite
    response = orchestrator.handle_message(
        "Crée un exercice de mathématiques sur les séries",
        reflexion_mode=False
    )

    print("\n--- Réponse de l'agent ---")
    print(response[:500] + "..." if len(response) > 500 else response)

    # Vérifications
    assert response, "La réponse ne doit pas être vide"
    assert orchestrator.current_exercise is not None, "current_exercise doit être défini"
    assert orchestrator.current_exercise.get("enonce"), "L'énoncé doit être présent"
    assert orchestrator.current_exercise.get("correction") is None, "La correction ne doit PAS être générée sans réflexion"
    assert orchestrator.current_exercise.get("reflexion_mode") is False

    print("\n✅ Test SANS réflexion réussi!")
    print(f"   - Énoncé généré: {len(orchestrator.current_exercise['enonce'])} caractères")
    print(f"   - Correction: Non générée (attendu)")

    return orchestrator


def test_create_exercise_with_reflexion():
    """
    Test 2: Création d'exercice AVEC mode réflexion.
    L'énoncé ET la correction sont générés ensemble.
    """
    print("\n" + "=" * 60)
    print("TEST 2: Création d'exercice AVEC réflexion")
    print("=" * 60)

    config = load_config()
    model = build_llm_from_config(config)
    user = create_test_user()
    memory = MagicMock(spec=Memory)

    orchestrator = Orchestrator(user, memory, model, config)

    # Demande de création d'exercice avec réflexion - message plus explicite
    response = orchestrator.handle_message(
        "Crée un exercice de mathématiques sur les intégrales",
        reflexion_mode=True
    )

    print("\n--- Énoncé généré ---")
    print(response[:500] + "..." if len(response) > 500 else response)

    # Vérifications
    assert response, "La réponse ne doit pas être vide"
    assert orchestrator.current_exercise is not None, "current_exercise doit être défini"
    assert orchestrator.current_exercise.get("enonce"), "L'énoncé doit être présent"
    assert orchestrator.current_exercise.get("correction"), "La correction DOIT être générée avec réflexion"
    assert orchestrator.current_exercise.get("reflexion_mode") is True

    print("\n--- Correction pré-générée ---")
    correction = orchestrator.current_exercise["correction"]
    print(correction[:500] + "..." if len(correction) > 500 else correction)

    print("\n✅ Test AVEC réflexion réussi!")
    print(f"   - Énoncé généré: {len(orchestrator.current_exercise['enonce'])} caractères")
    print(f"   - Correction générée: {len(correction)} caractères")

    return orchestrator


def test_correction_retrieval_after_reflexion():
    """
    Test 3: Vérifie que la correction est récupérée depuis current_exercise
    lorsque l'utilisateur demande une correction après création en mode réflexion.
    """
    print("\n" + "=" * 60)
    print("TEST 3: Récupération de correction après réflexion")
    print("=" * 60)

    config = load_config()
    model = build_llm_from_config(config)
    user = create_test_user()
    memory = MagicMock(spec=Memory)

    orchestrator = Orchestrator(user, memory, model, config)

    # Étape 1: Créer un exercice avec réflexion
    print("\n[Étape 1] Création de l'exercice avec réflexion...")
    orchestrator.handle_message(
        "Crée un exercice de physique sur la mécanique",
        reflexion_mode=True
    )

    stored_correction = orchestrator.current_exercise.get("correction")
    assert stored_correction, "La correction doit être stockée après création"
    print(f"   Correction stockée: {len(stored_correction)} caractères")

    # Étape 2: Demander la correction (doit utiliser celle déjà générée)
    print("\n[Étape 2] Demande de correction...")
    correction_response = orchestrator.handle_message(
        "Peux-tu me donner la correction de cet exercice ?"
    )

    print("\n--- Réponse à la demande de correction ---")
    print(correction_response[:500] + "..." if len(correction_response) > 500 else correction_response)

    # La correction dans current_exercise ne doit pas avoir changé
    assert orchestrator.current_exercise["correction"] == stored_correction, \
        "La correction ne doit pas être regénérée, elle est déjà présente"

    print("\n✅ Test récupération correction réussi!")

    return orchestrator


def test_correction_generation_without_reflexion():
    """
    Test 4: Vérifie que la correction est générée à la demande
    lorsque l'exercice a été créé SANS mode réflexion.
    """
    print("\n" + "=" * 60)
    print("TEST 4: Génération de correction à la demande (sans réflexion)")
    print("=" * 60)

    config = load_config()
    model = build_llm_from_config(config)
    user = create_test_user()
    memory = MagicMock(spec=Memory)

    orchestrator = Orchestrator(user, memory, model, config)

    # Étape 1: Créer un exercice SANS réflexion
    print("\n[Étape 1] Création de l'exercice SANS réflexion...")
    orchestrator.handle_message(
        "Crée un exercice de chimie sur les réactions acido-basiques",
        reflexion_mode=False
    )

    assert orchestrator.current_exercise.get("correction") is None, \
        "La correction ne doit pas exister avant la demande"
    print("   Correction: Non présente (attendu)")

    # Étape 2: Demander la correction (doit être générée maintenant)
    print("\n[Étape 2] Demande de correction (génération à la volée)...")
    correction_response = orchestrator.handle_message(
        "Corrige cet exercice"
    )

    print("\n--- Réponse de correction ---")
    print(correction_response[:500] + "..." if len(correction_response) > 500 else correction_response)

    # La correction doit maintenant être présente
    assert orchestrator.current_exercise.get("correction"), \
        "La correction doit être générée après la demande"

    print("\n✅ Test génération correction à la demande réussi!")
    print(f"   - Correction générée: {len(orchestrator.current_exercise['correction'])} caractères")

    return orchestrator


def main():
    """Exécute tous les tests."""
    print("\n" + "#" * 60)
    print("# TESTS D'INTÉGRATION HUGGINGFACE")
    print("#" * 60)

    # Vérifier que le token HF est présent
    hf_token = os.getenv("HF_API_TOKEN") or os.getenv("HF_TOKEN")
    if not hf_token:
        print("\n❌ ERREUR: Variable HF_API_TOKEN non définie!")
        print("   Exécute: source llm.sh (ou export HF_API_TOKEN=...)")
        sys.exit(1)

    print(f"\n✓ Token HuggingFace détecté ({hf_token[:10]}...)")

    config = load_config()
    print(f"✓ Modèle: {config.get('model', {}).get('name', 'non spécifié')}")
    print(f"✓ Inference library: {config.get('model', {}).get('inference_library', 'non spécifié')}")

    tests = [
        ("Sans réflexion", test_create_exercise_without_reflexion),
        ("Avec réflexion", test_create_exercise_with_reflexion),
        ("Récupération correction", test_correction_retrieval_after_reflexion),
        ("Génération correction à la demande", test_correction_generation_without_reflexion),
    ]

    results = []
    for name, test_fn in tests:
        try:
            test_fn()
            results.append((name, True, None))
        except Exception as e:
            print(f"\n❌ Test '{name}' échoué: {e}")
            results.append((name, False, str(e)))

    # Résumé
    print("\n" + "#" * 60)
    print("# RÉSUMÉ DES TESTS")
    print("#" * 60)

    passed = sum(1 for _, success, _ in results if success)
    total = len(results)

    for name, success, error in results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"  {status}: {name}")
        if error:
            print(f"         └─ {error[:80]}")

    print(f"\nRésultat: {passed}/{total} tests réussis")

    if passed == total:
        print("\n🎉 Tous les tests sont passés!")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
