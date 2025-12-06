import requests
from bs4 import BeautifulSoup
import json
import time
import html
import re
import os

class BeosPrepasScraper:
    def __init__(self):
        self.base_url = "https://beos.prepas.org"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8',
            'Referer': 'https://beos.prepas.org/index.php'
        })
    
    def analyze_form(self):
        """Analyse le formulaire de recherche/pagination"""
        try:
            url = f"{self.base_url}/index.php"
            response = self.session.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            print("🔍 Analyse du formulaire...")
            
            # Trouver le formulaire
            forms = soup.find_all('form')
            for i, form in enumerate(forms):
                print(f"\n📋 Formulaire {i+1}:")
                print(f"   Action: {form.get('action', 'N/A')}")
                print(f"   Method: {form.get('method', 'GET').upper()}")
                
                # Lister tous les champs
                inputs = form.find_all(['input', 'select', 'button'])
                print(f"   Champs ({len(inputs)}):")
                for inp in inputs:
                    name = inp.get('name', 'N/A')
                    input_type = inp.get('type', inp.name)
                    value = inp.get('value', '')
                    print(f"      - {name} ({input_type}): '{value}'")
            
            return forms
            
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return []
    
    def get_all_exercise_ids_scroll(self):
        """Essaie de récupérer tous les IDs en scrollant/cliquant sur 'Voir plus'"""
        try:
            url = f"{self.base_url}/index.php"
            response = self.session.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Récupérer tous les exercices visibles
            links = soup.find_all('a', href=lambda x: x and 'sujet.php?id=' in x)
            exercise_ids = []
            
            for link in links:
                exercise_id = link['href'].split('id=')[1].split('&')[0]
                if exercise_id not in exercise_ids and exercise_id.isdigit():
                    exercise_ids.append(exercise_id)
            
            print(f"📄 Exercices visibles sur la page d'accueil: {len(exercise_ids)}")
            
            # Chercher un bouton "Voir plus" ou "Charger plus"
            load_more = soup.find(['button', 'a'], string=re.compile(r'voir plus|charger|load more', re.I))
            if load_more:
                print(f"⚠️  Bouton 'Voir plus' détecté - nécessite Selenium pour le JavaScript")
            
            return exercise_ids
            
        except Exception as e:
            print(f"❌ Erreur: {e}")
            return []
    
    def get_all_exercise_ids_sequential(self, start_id=1, max_attempts=100):
        """Récupère les exercices en testant les IDs séquentiellement"""
        print(f"\n🔢 Méthode séquentielle: Test des IDs d'exercices...")
        print(f"   (Recherche des exercices existants de {start_id} à {start_id + max_attempts})")
        
        exercise_ids = []
        consecutive_failures = 0
        max_consecutive_failures = 50  # Arrêt après 50 échecs consécutifs
        
        current_id = start_id
        
        while consecutive_failures < max_consecutive_failures:
            url = f"{self.base_url}/sujet.php?id={current_id}"
            
            try:
                response = self.session.get(url, timeout=5)
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Vérifier si l'exercice existe (présence du titre)
                title = soup.find('h2')
                if title and 'Epreuve Orale' in title.get_text():
                    exercise_ids.append(str(current_id))
                    consecutive_failures = 0
                    print(f"✓ ID {current_id} existe ({len(exercise_ids)} trouvés)")
                else:
                    consecutive_failures += 1
                    if consecutive_failures % 10 == 0:
                        print(f"⏩ Recherche... ({consecutive_failures} échecs consécutifs)")
                
                current_id += 1
                time.sleep(0.3)  # Pause courte
                
            except Exception as e:
                consecutive_failures += 1
                current_id += 1
        
        print(f"\n✓ Recherche séquentielle terminée: {len(exercise_ids)} exercices trouvés")
        return exercise_ids
    
    def find_max_exercise_id(self):
        """Trouve l'ID maximum en faisant une recherche dichotomique"""
        print("\n🔍 Recherche de l'ID maximum...")
        
        # Tester quelques IDs récents pour avoir une idée
        test_ids = [9000, 8900, 8800, 8700, 8600]
        max_found = 0
        
        for test_id in test_ids:
            try:
                url = f"{self.base_url}/sujet.php?id={test_id}"
                response = self.session.get(url, timeout=5)
                soup = BeautifulSoup(response.text, 'html.parser')
                
                title = soup.find('h2')
                if title and 'Epreuve Orale' in title.get_text():
                    max_found = max(max_found, test_id)
                    print(f"✓ ID {test_id} existe")
                    break
                else:
                    print(f"✗ ID {test_id} n'existe pas")
                    
            except:
                pass
        
        return max_found if max_found > 0 else 8925
    
    def get_all_exercise_ids_reverse(self, start_id=None, min_id=1):
        """Récupère tous les exercices en partant du plus récent vers le plus ancien"""
        if start_id is None:
            start_id = self.find_max_exercise_id()
        
        print(f"\n⬇️  Extraction en ordre inverse (de {start_id} à {min_id})...")
        
        exercise_ids = []
        consecutive_failures = 0
        max_consecutive_failures = 100
        
        current_id = start_id
        
        while current_id >= min_id and consecutive_failures < max_consecutive_failures:
            url = f"{self.base_url}/sujet.php?id={current_id}"
            
            try:
                response = self.session.get(url, timeout=5)
                soup = BeautifulSoup(response.text, 'html.parser')
                
                title = soup.find('h2')
                if title and 'Epreuve Orale' in title.get_text():
                    exercise_ids.append(str(current_id))
                    consecutive_failures = 0
                    
                    if len(exercise_ids) % 50 == 0:
                        print(f"📊 {len(exercise_ids)} exercices trouvés (ID actuel: {current_id})")
                else:
                    consecutive_failures += 1
                
                current_id -= 1
                time.sleep(0.5)
                
            except Exception as e:
                consecutive_failures += 1
                current_id -= 1
        
        print(f"\n✓ {len(exercise_ids)} exercices trouvés (de {start_id} à {current_id + 1})")
        return exercise_ids
    
    def clean_latex_text(self, text):
        text = html.unescape(text)
        text = ' '.join(text.split())
        return text.strip()
    
    def get_exercise_details(self, exercise_id):
        """Récupère les détails d'un exercice"""
        url = f"{self.base_url}/sujet.php?id={exercise_id}"
        
        try:
            response = self.session.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            exercise_data = {
                'id': exercise_id,
                'url': url,
                'annee': '',
                'filiere': '',
                'concours': '',
                'matiere': '',
                'type': '',
                'mots_cles': '',
                'enonce': '',
                'indications': '',
                'commentaires': '',
                'correction': ''
            }
            
            # Métadonnées
            info_card = soup.find('div', class_='card')
            if info_card:
                for p in info_card.find_all('p'):
                    text = p.get_text()
                    b_tag = p.find('b')
                    if b_tag and b_tag.next_sibling:
                        value = b_tag.next_sibling.strip()
                        if 'Année' in text:
                            exercise_data['annee'] = value
                        elif 'Filière' in text:
                            exercise_data['filiere'] = value
                        elif 'Concours' in text:
                            exercise_data['concours'] = value
                        elif 'Matière(s)' in text:
                            exercise_data['matiere'] = value
                        elif 'Type(s)' in text:
                            exercise_data['type'] = value
                        elif 'Mots-clés' in text:
                            exercise_data['mots_cles'] = value
            
            # Contenu
            latex_div = soup.find('div', class_='latex')
            if latex_div:
                current_section = None
                enonce_parts = []
                indications_parts = []
                commentaires_parts = []
                
                for p in latex_div.find_all('p'):
                    text = self.clean_latex_text(p.get_text(separator=' ', strip=True))
                    
                    if 'Énoncé(s) donné(s)' in text:
                        current_section = 'enonce'
                        continue
                    elif 'Indication(s) fournie(s)' in text:
                        current_section = 'indications'
                        continue
                    elif 'Commentaires divers' in text:
                        current_section = 'commentaires'
                        continue
                    
                    if current_section == 'enonce' and text:
                        enonce_parts.append(text)
                    elif current_section == 'indications' and text:
                        indications_parts.append(text)
                    elif current_section == 'commentaires' and text:
                        commentaires_parts.append(text)
                
                exercise_data['enonce'] = '\n\n'.join(enonce_parts)
                exercise_data['indications'] = '\n\n'.join(indications_parts)
                exercise_data['commentaires'] = '\n\n'.join(commentaires_parts)
            
            # Correction
            for card in soup.find_all('div', class_='card'):
                h3 = card.find('h3')
                if h3 and 'Correction' in h3.get_text():
                    correction_div = card.find('div', class_='latex')
                    if correction_div:
                        exercise_data['correction'] = self.clean_latex_text(
                            correction_div.get_text(separator='\n', strip=True)
                        )
            
            return exercise_data
            
        except Exception as e:
            return None
    
    def scrape_all_exercises(self, output_dir="exercices_colles", 
                            save_frequency=50, separate_files=True,
                            start_id=None, min_id=1):
        """Scrape tous les exercices avec méthode séquentielle"""
        print(f"{'='*70}")
        print(f"🚀 EXTRACTION PAR IDs SÉQUENTIELS")
        print(f"{'='*70}\n")
        
        # Analyser le formulaire (pour info)
        self.analyze_form()
        
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # Récupérer tous les IDs en mode inverse
        exercise_ids = self.get_all_exercise_ids_reverse(start_id, min_id)
        
        print(f"\n{'='*70}")
        print(f"✓ {len(exercise_ids)} exercices à extraire")
        print(f"{'='*70}\n")
        
        if not exercise_ids:
            print("❌ Aucun exercice trouvé")
            return []
        
        all_exercises = []
        exercises_by_subject = {}
        start_time = time.time()
        
        for i, ex_id in enumerate(exercise_ids, 1):
            print(f"[{i}/{len(exercise_ids)}] ID: {ex_id}", end=' ')
            exercise_data = self.get_exercise_details(ex_id)
            
            if exercise_data and exercise_data['enonce']:
                matiere = exercise_data['matiere'] or "Inconnu"
                all_exercises.append(exercise_data)
                
                if matiere not in exercises_by_subject:
                    exercises_by_subject[matiere] = []
                exercises_by_subject[matiere].append(exercise_data)
                
                print(f"✓ [{matiere}]")
            else:
                print("✗")
            
            if i % save_frequency == 0:
                if separate_files:
                    for subject, exos in exercises_by_subject.items():
                        filename = f"{output_dir}/{subject.replace('/', '-')}_temp.json"
                        with open(filename, 'w', encoding='utf-8') as f:
                            json.dump(exos, f, ensure_ascii=False, indent=2)
                
                elapsed = time.time() - start_time
                avg_time = elapsed / i
                remaining = (len(exercise_ids) - i) * avg_time
                print(f"💾 Sauvegarde | ⏱️  {elapsed/60:.1f}min | ~{remaining/60:.1f}min restantes")
        
        # Sauvegarde finale
        if separate_files:
            for subject, exos in exercises_by_subject.items():
                filename = f"{output_dir}/{subject.replace('/', '-')}.json"
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(exos, f, ensure_ascii=False, indent=2)
            
            global_file = f"{output_dir}/tous_exercices.json"
            with open(global_file, 'w', encoding='utf-8') as f:
                json.dump(all_exercises, f, ensure_ascii=False, indent=2)
        
        total_time = time.time() - start_time
        print(f"\n{'='*70}")
        print(f"✅ EXTRACTION TERMINÉE")
        print(f"{'='*70}")
        print(f"📊 Statistiques par matière:")
        for subject, exos in sorted(exercises_by_subject.items()):
            print(f"   - {subject}: {len(exos)} exercices")
        print(f"\n📈 Total: {len(all_exercises)} exercices")
        print(f"⏱️  Temps: {total_time/60:.1f} min ({total_time/3600:.1f}h)")
        print(f"📁 Dossier: {output_dir}/")
        print(f"{'='*70}")
        
        return all_exercises

# UTILISATION
if __name__ == "__main__":
    scraper = BeosPrepasScraper()
    
    # Extraction par IDs séquentiels (du plus récent au plus ancien)
    exercices = scraper.scrape_all_exercises(
        output_dir="exercices",
        save_frequency=2,
        separate_files=True,
        start_id=None,  # None = détection automatique du dernier ID
        min_id=1  # Aller jusqu'à l'ID 1
    )
