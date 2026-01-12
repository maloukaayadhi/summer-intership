import os
import faiss
import numpy as np
import pickle
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv
import requests
from pypdf import PdfReader  # déplacé ici pour plus de clarté

# 1. Charger l'index FAISS et les métadonnées
index = faiss.read_index("embeddings/index.faiss")
with open("embeddings/metadata.pkl", "rb") as f:
    metadata = pickle.load(f)

# 2. Charger le modèle d'embedding
model = SentenceTransformer("all-MiniLM-L6-v2")

# 3. Charger la clé API Groq
load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# 4. Petites phrases sociales à gérer localement
SMALL_TALKS = ["salut", "bonjour", "ça va", "merci", "hello", "hi", "yo"]

def classify_smalltalk(text):
    """Détecte les petits messages sociaux isolés (et pas intégrés dans une vraie question)."""
    text = text.lower().strip()
    greetings = ["salut", "bonjour", "bonsoir", "coucou", "hello", "hi"]
    how_are_you = ["ça va", "comment ça va", "tu vas bien", "vous allez bien"]
    thanks = ["merci", "thanks", "thank you"]
    yes_words = ["oui", "ok", "d’accord", "entendu"]

    # Seulement si le message est court (ex. : un ou deux mots)
    if len(text.split()) <= 4:
        if any(text == greet for greet in greetings):
            return "greeting"
        elif any(text == q for q in how_are_you):
            return "how_are_you"
        elif any(text == w for w in thanks):
            return "thanks"
        elif text in yes_words:
            return "passive"

    return None


# 5. Fonction principale de génération de réponse
def answer_question(question, documents):
    context = "\n\n".join(documents)

    # Prompt hybride intelligent
    prompt = f"""
Tu es un assistant conversationnel intelligent conçu pour les employés de Medianet.

Ton rôle principal est d’aider les employés à :
- comprendre les projets des clients,
- analyser les documents fournis (ex. : cahiers des charges, spécifications, échanges),
- proposer des pistes de solutions concrètes ou techniques,
- répondre aux questions internes sur le fonctionnement de Medianet.

Tu dois t’adapter automatiquement à chaque type de question posée :

🔹 Si la question est générale, informelle ou sociale (ex. : "salut", "comment vas-tu ?", "merci") :
→ Réponds de manière naturelle, humaine et amicale, sans référence aux documents internes.

🔹 Si la question concerne un projet client, une demande technique, une analyse ou un besoin exprimé dans un document :
→ Analyse le **contexte** fourni par l'utilisateur (ou extrait des documents),
→ Fournis une réponse **claire, structurée, professionnelle et directement exploitable**,
→ Donne des recommandations pratiques si c’est pertinent,
→ Utilise uniquement les documents internes disponibles pour formuler ta réponse.

📝 Les réponses liées aux projets ou aux documents doivent être formatées **en Markdown lisible**. Utilise :

- Titres (`###`) pour séparer les sections (ex. : `### Objectifs`)
- Listes à puces `-` pour les éléments clés
- Tableaux si nécessaire pour les plannings ou comparatifs (ex. : `| Phase | Durée |`)
- Gras `**` pour mettre en valeur des éléments importants

📝 **IMPORTANT** :  
Formate ta réponse avec des retours à la ligne clairs et visibles.  
Chaque nouvelle section, liste ou paragraphe doit commencer sur une nouvelle ligne.  
Assure-toi que la mise en forme Markdown soit respectée pour faciliter la lecture.

⚠️ Si tu ne trouves **aucune information pertinente** dans les documents internes, indique-le honnêtement sans inventer ni deviner la réponse.

Tu dois toujours :  
- Adapter ton **niveau de détail** à la question,  
- Éviter les hypothèses personnelles,  
- Répondre comme un véritable **assistant professionnel**, utile au quotidien chez Medianet.


Contexte :
{context}

Question : {question}
Réponse :
"""

    API_URL = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "llama3-8b-8192",
        "messages": [
            {"role": "system", "content": "Tu es un assistant utile."},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 2048  # Tu peux ajuster si tu veux plus de contenu
    }

    response = requests.post(API_URL, headers=headers, json=payload)
    response.raise_for_status()
    result = response.json()
    return result["choices"][0]["message"]["content"].strip()

# 6. Fonction principale : traitement de la question
def ask(question):
    # 💬 Détecter les small talks
    smalltalk_type = classify_smalltalk(question)

    if smalltalk_type == "greeting":
        return "👋 Bonjour ! Heureux de vous retrouver. Comment puis-je vous aider aujourd’hui ? 😊"
    elif smalltalk_type == "how_are_you":
        return "😊 Je vais bien, merci de demander ! Et vous ? Avez-vous une question en particulier ?"
    elif smalltalk_type == "thanks":
        return "🙏 Avec plaisir ! N’hésitez pas si vous avez d’autres questions."
    elif smalltalk_type == "passive":
        return "🙂 Très bien ! Si vous avez besoin d’aide, je suis là."

    # 🔎 Sinon : procéder au RAG
    query_embedding = model.encode([question])
    D, I = index.search(np.array(query_embedding), k=2)

    retrieved_docs = []
    for i in I[0]:
        file_path = f"data/{metadata[i]}"
        if os.path.exists(file_path):
            with open(file_path, "rb") as f:
                reader = PdfReader(f)
                text = ""
                for page in reader.pages:
                    content = page.extract_text()
                    if content:
                        text += content
                retrieved_docs.append(text)

    return answer_question(question, retrieved_docs)


# 7. Test rapide si exécuté seul
if __name__ == "__main__":
    question = input("❓ Pose ta question : ")
    response = ask(question)
    print(f"\n🤖 Réponse : {response}")
