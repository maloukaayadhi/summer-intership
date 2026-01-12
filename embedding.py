import os
import pickle
from sentence_transformers import SentenceTransformer
from extract_text import load_all_pdfs
import faiss
import numpy as np

# 1. Charger le modèle d'embedding
model = SentenceTransformer("all-MiniLM-L6-v2")

# 2. Charger les documents PDF déjà extraits
documents = load_all_pdfs("data/")

# 3. Préparer les textes (tu peux ajouter un découpage plus tard)
texts = [doc["text"] for doc in documents]
metadata = [doc["file_name"] for doc in documents]

# 4. Générer les embeddings
embeddings = model.encode(texts, show_progress_bar=True)

# 5. Créer l'index FAISS
dimension = embeddings[0].shape[0]
index = faiss.IndexFlatL2(dimension)
index.add(np.array(embeddings))

# 6. Sauvegarder l’index et les métadonnées
faiss.write_index(index, "embeddings/index.faiss")
with open("embeddings/metadata.pkl", "wb") as f:
    pickle.dump(metadata, f)

print("✅ Embeddings générés et indexés avec succès.")
