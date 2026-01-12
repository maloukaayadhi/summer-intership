from pypdf import PdfReader
import os

def extract_text_from_pdf(file_path):
    try:
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            content = page.extract_text()
            if content:
                text += content + "\n"
        return text.strip()
    except Exception as e:
        print(f"Erreur lors de la lecture de {file_path} : {e}")
        return ""

def load_all_pdfs(folder_path="data/"):
    all_texts = []
    fichiers = os.listdir(folder_path)
    print("DEBUG - Fichiers trouvés dans le dossier :", fichiers)
    for file_name in fichiers:
        if file_name.endswith(".pdf"):
            file_path = os.path.join(folder_path, file_name)
            text = extract_text_from_pdf(file_path)
            all_texts.append({
                "file_name": file_name,
                "text": text
            })
    return all_texts

if __name__ == "__main__":
    print("Contenu du dossier data :", os.listdir(r"f:\rag_assistant\data"))
    documents = load_all_pdfs(r"f:\rag_assistant\data")
    print("Nombre de documents PDF trouvés :", len(documents))
    for doc in documents:
        print(f"\n📄 {doc['file_name']}\n{'-'*40}\n{doc['text'][:500]}...\n")
